"""Limits and policies for the localhost-only workspace."""

import ipaddress
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field


class ImportRejected(ValueError):
    """An import error safe to return to the caller."""


class LimitExceeded(ImportRejected):
    """An input exceeded a resource budget."""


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


LIMITS = load_limits()
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
HOSTNAME = re.compile(r"(?=.{1,253}$)[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?(?:\.[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?)*", re.ASCII)


def pg_destinations(value):
    destinations = {}
    if not value.strip():
        return destinations
    for entry in value.split(","):
        name, separator, address = (part.strip() for part in entry.partition("="))
        name = name.lower()
        try:
            ip = ipaddress.ip_address(address)
            if not separator or "%" in address or name in LOCAL_HOSTS or name in destinations:
                raise ValueError
            if name != str(ip) and not HOSTNAME.fullmatch(name):
                raise ValueError
            if (ip.is_unspecified or ip.is_multicast or ip.is_link_local or ip.is_reserved
                    or ip.is_loopback or getattr(ip, "ipv4_mapped", None) is not None):
                raise ValueError
        except ValueError:
            raise RuntimeError("Invalid DATAVION_PG_DESTINATIONS entry") from None
        destinations[name] = str(ip)
    return destinations


DESTINATIONS = pg_destinations(os.getenv("DATAVION_PG_DESTINATIONS", ""))


def postgres_target(host):
    """Return the validated address and TLS policy. No DNS lookup is permitted."""
    name = host.lower()
    if name == "localhost":
        return "127.0.0.1", "prefer"
    if name in LOCAL_HOSTS:
        return name, "prefer"
    if name in DESTINATIONS:
        return DESTINATIONS[name], "verify-full"
    raise ImportRejected("PostgreSQL destination is not approved.")


def archive_executable(value):
    if not value:
        return None
    path = Path(value)
    if not path.is_absolute() or path.name.lower() not in {"pg_restore", "pg_restore.exe"}:
        raise RuntimeError("DATAVION_PG_RESTORE must be an absolute pg_restore executable path")
    return path


PG_RESTORE = archive_executable(os.getenv("DATAVION_PG_RESTORE", ""))


def local_authority(value):
    match = re.fullmatch(r"(localhost|127\.0\.0\.1|\[::1\])(?::([0-9]{1,5}))?", value or "", re.IGNORECASE)
    if not match:
        return None
    host, port = match.groups()
    if port is not None and not 1 <= int(port) <= 65535:
        return None
    return host.strip("[]").lower(), int(port) if port else None


def local_origin(value, authority, scheme):
    try:
        origin = urlsplit(value)
    except ValueError:
        return False
    if origin.scheme != scheme or origin.path or origin.query or origin.fragment:
        return False
    destination = local_authority(origin.netloc)
    default_port = 443 if scheme == "https" else 80
    return destination is not None and (destination[0], destination[1] or default_port) == (
        authority[0], authority[1] or default_port,
    )


SECRET = re.compile(
    r"(?i)\b(?:sk-(?:ant-|proj-)?[a-z0-9_-]{12,}|gh[pousr]_[a-z0-9_]{15,}|"
    r"github_pat_[a-z0-9_]{15,}|AKIA[A-Z0-9]{16})\b"
    r"|(?i:postgres(?:ql)?|mysql)://[^\s/@]+:[^\s/@]+@"
    r"|(?is:-----BEGIN [A-Z ]*PRIVATE KEY-----.*?-----END [A-Z ]*PRIVATE KEY-----)"
    r"""|(?i:\b(?:password|passwd|api[_ -]?key|secret|token)\s*[:=]\s*(?:'[^']*'|"[^"]*"|[^\s,;]+))"""
)
SQL_PRIVATE = re.compile(
    r"""(?s)'(?:''|\\.|[^'\\])*(?:'|\\?$)|"(?:""|\\.|[^"\\])*(?:"|\\?$)|"""
    r"\$(\w*)\$.*?(?:\$\1\$|$)|/\*.*?(?:\*/|$)|--[^\r\n]*|\#[^\r\n]*|(?<![\w$])\d+(?:\.\d+)?(?![\w$])"
)


def redact_secrets(value):
    for name in ("ANTHROPIC_API_KEY", "OPENAI_API_KEY"):
        configured = os.getenv(name, "")
        if len(configured) >= 8:
            value = value.replace(configured, "[redacted]")
    return SECRET.sub("[redacted]", value)


def external_sql(value, max_chars):
    # Look past the outbound boundary so a partial literal is never emitted.
    return redact_secrets(SQL_PRIVATE.sub("[redacted]", value[:max_chars + 512]))[:max_chars]
