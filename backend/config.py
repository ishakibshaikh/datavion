"""Load validated process configuration and explicitly supply it to services."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from .security import archive_executable, archive_sandbox_executable, pg_destinations

ROOT = Path(__file__).resolve().parents[1]


class Limits(BaseModel):
    model_config = ConfigDict(frozen=True)
    upload_bytes: int = Field(512 << 20, ge=1, le=512 << 20)
    expanded_bytes: int = Field(512 << 20, ge=1, le=512 << 20)
    statement_bytes: int = Field(24 << 20, ge=1, le=24 << 20)
    metadata_bytes: int = Field(64 << 20, ge=1, le=128 << 20)
    statements: int = Field(20_000, ge=1, le=20_000)
    objects: int = Field(10_000, ge=1, le=10_000)
    parse_seconds: int = Field(30, ge=1, le=120)
    archive_seconds: int = Field(60, ge=1, le=120)
    archive_bytes: int = Field(64 << 20, ge=1, le=128 << 20)
    connect_seconds: int = Field(8, ge=2, le=15)
    connect_statement_ms: int = Field(5_000, ge=100, le=15_000)
    catalog_rows: int = Field(10_000, ge=1, le=20_000)
    import_job_capacity: int = Field(16, ge=1, le=64)
    import_job_retention: int = Field(300, ge=1, le=3600)
    evidence_count: int = Field(8, ge=1, le=8)
    evidence_chars: int = Field(6_000, ge=1, le=6_000)
    ai_seconds: int = Field(30, ge=1, le=60)
    ai_answer_chars: int = Field(12_000, ge=1, le=24_000)


def load_limits():
    inputs = {name: os.environ[f"DATAVION_{name.upper()}"]
              for name in Limits.model_fields if f"DATAVION_{name.upper()}" in os.environ}
    try:
        return Limits.model_validate(inputs)
    except ValueError as error:
        names = ", ".join(f"DATAVION_{item['loc'][0].upper()}" for item in error.errors())
        raise RuntimeError(f"Invalid Datavion limit configuration: {names}") from None


@dataclass(frozen=True)
class ProviderSettings:
    anthropic_key: str = field(repr=False)
    anthropic_model: str | None
    openai_key: str = field(repr=False)
    openai_model: str | None

    @classmethod
    def from_environment(cls):
        return cls(
            os.getenv("ANTHROPIC_API_KEY", ""), os.getenv("ANTHROPIC_MODEL"),
            os.getenv("OPENAI_API_KEY", ""), os.getenv("OPENAI_MODEL"),
        )

    @property
    def configured_keys(self) -> tuple[str, str]:
        return self.anthropic_key, self.openai_key


@dataclass
class Configuration:
    data_directory: Path
    limits: Limits = field(default_factory=Limits)
    archive_tool: Path | None = None
    archive_sandbox: Path | None = None
    postgres_destinations: dict[str, str] = field(default_factory=dict)
    auth_required: bool = False
    bootstrap_token: str = field(default="",repr=False)
    frontend_directory: Path = ROOT / "frontend" / "dist"
    airline_sample: Path = ROOT / "samples" / "airline.sql"

    @classmethod
    def from_environment(cls):
        return cls(
            data_directory=Path(os.getenv("DATAVION_DATA", str(ROOT / "data"))),
            auth_required=_auth_flag(os.getenv("DATAVION_AUTH_REQUIRED", "0")),
            bootstrap_token=os.getenv("DATAVION_BOOTSTRAP_TOKEN", ""),
            limits=load_limits(),
            archive_tool=archive_executable(os.getenv("DATAVION_PG_RESTORE", "")),
            archive_sandbox=archive_sandbox_executable(os.getenv("DATAVION_BWRAP", "")),
            postgres_destinations=pg_destinations(os.getenv("DATAVION_PG_DESTINATIONS", "")),
        )


def _auth_flag(value: str) -> bool:
    if value not in {"0","1"}:
        raise RuntimeError("DATAVION_AUTH_REQUIRED must be 0 or 1.")
    return value == "1"
