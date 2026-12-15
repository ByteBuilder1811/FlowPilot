"""Secret redaction applied before anything is persisted or returned by the API."""
import re
from typing import Any

from backend.ablation import ablated

SENSITIVE_KEY = re.compile(r"(authorization|api[_-]?key|apikey|password|passwd|secret|token|cookie|credential|private[_-]?key|x-api)", re.I)
SENSITIVE_VALUE = [
    re.compile(r"sk-[A-Za-z0-9_\-]{16,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._\-]{8,}", re.I),
    re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    re.compile(r"ghp_[A-Za-z0-9]{20,}"),
    re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{5,}"),
]
# Credentials embedded in free text. A keyword must not run into a lowercase word ("author", "secretary"); camelCase (passwordHash) is fine.
# `token(?!s)` keeps LLM parameters like max_tokens=1000 readable. The key suffix is length-bounded: an unbounded one is quadratic on
# input like "passwordpassword..." (each keyword occurrence would rescan the tail).
_CRED = r"(?:password|passwd|pwd|secret|token(?!s)|api[_-]?key|apikey|access[_-]?key|client[_-]?secret|authorization|auth|private[_-]?key|session[_-]?id)(?-i:(?![a-z]))"
KEY_VALUE = re.compile(rf"({_CRED}[A-Za-z0-9_.\-]{{0,40}}=)([^&\s\"';#]+)", re.I)          # URL query strings and form-encoded bodies: ?api_key=abc&password=abc
JSON_KEY_VALUE = re.compile(rf'("[^"\\]{{0,60}}?{_CRED}[^"\\]{{0,60}}?"\s*:\s*)"([^"\\]*)"', re.I)   # serialized JSON inside strings: "password": "abc"
REDACTED = "[REDACTED]"
MAX_STR = 20_000


def redact_text(s: str) -> str:
    if ablated("redaction"):  # lab-only
        return s
    for rx in SENSITIVE_VALUE:
        s = rx.sub(REDACTED, s)
    s = KEY_VALUE.sub(lambda m: m.group(1) + REDACTED, s)
    s = JSON_KEY_VALUE.sub(lambda m: m.group(1) + f'"{REDACTED}"', s)
    return s if len(s) <= MAX_STR else s[:MAX_STR] + f"…[truncated {len(s) - MAX_STR} chars]"


def redact(obj: Any, _depth: int = 0) -> Any:
    """Return a deep-copied structure with sensitive keys/values masked."""
    if ablated("redaction"):  # lab-only
        return obj
    if _depth > 12:
        return "[max-depth]"
    if isinstance(obj, dict):
        out = {}
        for k, v in obj.items():
            out[k] = REDACTED if isinstance(k, str) and SENSITIVE_KEY.search(k) and v not in (None, "", False) else redact(v, _depth + 1)
        return out
    if isinstance(obj, (list, tuple)):
        return [redact(v, _depth + 1) for v in obj[:500]]
    if isinstance(obj, str):
        return redact_text(obj)
    return obj
