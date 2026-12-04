"""Types describing the existing JSON and request contracts."""

from typing import Literal, NotRequired, TypedDict

from .canonical_models import CatalogEvidence, ColumnMetadata, Constraint, Diagnostic, Identifier, Identity

from pydantic import BaseModel, Field, SecretStr


class Column(TypedDict):
    name: str
    definition: str


class DatabaseObject(TypedDict):
    id: str
    name: str
    kind: str
    sql: str
    columns: list[Column]
    identity: NotRequired[Identity]
    identifiers: NotRequired[list[Identifier]]
    display_name: NotRequired[str]
    column_metadata: NotRequired[list[ColumnMetadata]]
    constraints: NotRequired[list[Constraint]]
    evidence: NotRequired[CatalogEvidence]
    attributes: NotRequired[dict]


class Edge(TypedDict):
    source: str
    target: str
    type: str
    evidence: str
    source_evidence: NotRequired[CatalogEvidence | list[CatalogEvidence]]


class RuleCandidate(TypedDict):
    object: str
    evidence: str
    type: str


class AnalysisResult(TypedDict):
    objects: list[DatabaseObject]
    edges: list[Edge]
    rules: list[RuleCandidate]
    warnings: list[str]
    catalog_evidence: NotRequired[CatalogEvidence]
    server_version: NotRequired[str]
    mysql_identifier_case_mode: NotRequired[str]
    metadata_schema_version: NotRequired[int]
    dialect: NotRequired[str]
    partial_analysis: NotRequired[bool]
    diagnostics: NotRequired[list[Diagnostic]]


class Project(AnalysisResult):
    id: str
    name: str


class ProjectSummary(TypedDict):
    id: str
    name: str
    created: float


class ImpactResult(TypedDict):
    object: str
    distance: int


class Evidence(TypedDict):
    id: str
    sql: str


class AssistantResponse(TypedDict):
    mode: str
    answer: str
    evidence: list[Evidence]
    claims: NotRequired[list[dict]]
    citations: NotRequired[list[dict]]
    retrieval: NotRequired[list[dict]]


class Connection(BaseModel):
    engine: Literal["postgresql", "mysql"] = "postgresql"
    metadata_format: Literal["legacy", "canonical"] = "legacy"
    host: str = Field(default="localhost", min_length=1, max_length=253)
    port: int = Field(default=5432, ge=1, le=65535)
    database: str = Field(min_length=1, max_length=128, pattern=r"^[^\x00-\x1f\x7f]+$")
    user: str = Field(min_length=1, max_length=128, pattern=r"^[^\x00-\x1f\x7f]+$")
    password: SecretStr = Field(max_length=1024)
    schema_name: str = Field(default="public", min_length=1, max_length=128, pattern=r"^[^\x00-\x1f\x7f]+$")


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    use_ai: bool = False


class ModernizationReview(BaseModel):
    candidate_id: str = Field(min_length=1, max_length=256)
    state: Literal["confirmed", "rejected", "unreviewed"]
    meaning: str | None = Field(default=None, max_length=500)


class ChangeScenario(BaseModel):
    operation: Literal["drop_object", "drop_column", "change_column_type", "add_column"]
    object_id: str = Field(min_length=1, max_length=256)
    column: str | None = Field(default=None, max_length=128)
    new_type: str | None = Field(default=None, max_length=128)


class KnowledgeReview(BaseModel):
    kind: Literal["domain", "glossary", "rule", "workflow"]
    candidate_id: str = Field(min_length=1, max_length=256)
    state: Literal["confirmed", "rejected", "unreviewed"]
    meaning: str | None = Field(default=None, max_length=500)
