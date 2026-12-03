"""Local access, PostgreSQL destination and outbound text policies."""

import ipaddress
import re
from pathlib import Path
from urllib.parse import urlsplit

from .errors import ImportRejected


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


def postgres_target(host, destinations):
    """Return the validated address and TLS policy. No DNS lookup is permitted."""
    name = host.lower()
    if name == "localhost":
        return "127.0.0.1", "prefer"
    if name in LOCAL_HOSTS:
        return name, "prefer"
    if name in destinations:
        return destinations[name], "verify-full"
    raise ImportRejected("PostgreSQL destination is not approved.")


def archive_executable(value):
    if not value:
        return None
    path = Path(value)
    if not path.is_absolute() or path.name.lower() not in {"pg_restore", "pg_restore.exe"}:
        raise RuntimeError("DATAVION_PG_RESTORE must be an absolute pg_restore executable path")
    return path


def archive_sandbox_executable(value):
    """Require an explicit absolute bubblewrap location; do not search PATH."""
    if not value:
        return None
    path = Path(value)
    if not path.is_absolute() or path.name != "bwrap":
        raise RuntimeError("DATAVION_BWRAP must be an absolute bwrap executable path")
    return path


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


def redact_secrets(value, configured_keys=()):
    for configured in configured_keys:
        if len(configured) >= 8:
            value = value.replace(configured, "[redacted]")
    return SECRET.sub("[redacted]", value)


def external_sql(value, max_chars, configured_keys=()):
    # Look past the outbound boundary so a partial literal is never emitted.
    return redact_secrets(SQL_PRIVATE.sub("[redacted]", value[:max_chars + 512]), configured_keys)[:max_chars]
