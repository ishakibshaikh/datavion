"""Compatibility imports for the standalone DV-102 parser callers."""

from .analysis import impact
from .ingestion import read_file
from .parser import analyze
from .scanner import statements

__all__ = ["analyze", "impact", "read_file", "statements"]
