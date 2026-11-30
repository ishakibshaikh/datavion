"""Identifier matching shared by the legacy parser and analysis."""

import re

IDENT=r'(?:"(?:[^"]|"")+"|`[^`]+`|\[[^\]]+\]|[\w$]+)(?:\s*\.\s*(?:"[^"]+"|`[^`]+`|\[[^\]]+\]|[\w$]+))*'
def norm(s): return re.sub(r'\s*\.\s*','.',s).replace('"','').replace('`','').replace('[','').replace(']','').lower()
