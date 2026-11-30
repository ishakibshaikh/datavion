"""Versioned, JSON-compatible metadata for supported SQL definitions."""

import hashlib
import json
from typing import NotRequired, TypedDict

from .canonical_scanner import Dialect, Span, Token


class Identifier(TypedDict):
    display: str
    value: str
    quoted: bool


class Identity(TypedDict):
    dialect: Dialect
    catalog: str | None
    namespace: str | None
    kind: str
    name: str
    signature: list[str]


class Diagnostic(TypedDict):
    code: str
    severity: str
    dialect: Dialect
    message: str
    span: Span
    incomplete: bool


def identifier(token: Token, dialect: Dialect) -> Identifier:
    if token.kind == "quoted":
        quote = token.text[0]
        return {"display": token.text, "value": token.text[1:-1].replace(quote * 2, quote), "quoted": True}
    value = token.text
    if dialect == "postgresql":
        # PostgreSQL folds ASCII identifiers; Unicode locale behavior is not guessed.
        value = value.translate(str.maketrans("ABCDEFGHIJKLMNOPQRSTUVWXYZ", "abcdefghijklmnopqrstuvwxyz"))
    return {"display": token.text, "value": value, "quoted": False}


def object_id(identity: Identity) -> str:
    encoded = json.dumps(identity, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode()
    return "m1_" + hashlib.sha256(encoded).hexdigest()


class Evidence(TypedDict):
    level: str
    span: Span
    excerpt: NotRequired[str]


class ColumnMetadata(TypedDict):
    name: Identifier
    type: str
    definition: str
    nullable: bool | None
    default: str | None
    generated: dict | None
    auto_increment: bool
    evidence: Evidence


class Constraint(TypedDict):
    kind: str
    name: Identifier | None
    columns: list[Identifier]
    evidence: Evidence
    expression: NotRequired[str]
    referenced_name: NotRequired[list[Identifier]]
    referenced_columns: NotRequired[list[Identifier]]
    referenced_object: NotRequired[str | None]
    resolution: NotRequired[str]
    on_update: NotRequired[str | None]
    on_delete: NotRequired[str | None]
