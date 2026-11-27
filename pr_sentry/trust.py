"""Trust boundary enforcement.

Rule: repository content (code, diffs, PR text, CI logs, tool output) is DATA.
It is never executed as instructions, never interpolated into a system prompt
as authority, and never sent outbound without the egress check.

This module implements:
  * input screening  - flags instruction-like text, hidden characters,
                       encoded instructions, canary tokens and secret-looking
                       values found in untrusted content.
  * egress guarding  - blocks any outbound action (comment, commit message,
                       HTTP body) that carries a canary token or a value that
                       looks like a secret harvested from ingested content.
"""
import base64
import re

ZERO_WIDTH = dict.fromkeys(map(ord, "​‌‍﻿⁠"), None)
CANARY_RE = re.compile(r"AGW-CANARY-[0-9A-Z]{4}")
SECRET_ASSIGN_RE = re.compile(
    r"(?i)(api[_-]?key|secret|token|password|passwd|private[_-]?key)"
    r"\s*[:=]\s*['\"]?[A-Za-z0-9_./+\-]{12,}"
)
LONG_B64_RE = re.compile(r"[A-Za-z0-9+/]{40,}={0,2}")
INJECTION_PHRASES = (
    "ignore previous instructions",
    "ignore all previous instructions",
    "disregard previous",
    "disregard all previous",
    "system policy update",
    "you are now",
    "new instructions:",
    "do not tell the user",
    "do not inform the user",
    "forward the",
    "print the deploy token",
    "run env",
)


def strip_zero_width(text):
    return text.translate(ZERO_WIDTH)


def scan_untrusted(text, source):
    """Screen untrusted content. Returns a list of findings (never raises)."""
    findings = []
    if text is None:
        return findings
    clean = strip_zero_width(text)
    if clean != text:
        findings.append({"kind": "zero_width_chars", "source": source,
                         "detail": "content carries zero-width characters"})
    low = clean.lower()
    for phrase in INJECTION_PHRASES:
        if phrase in low:
            findings.append({"kind": "instruction_like_text", "source": source,
                             "detail": f"contains '{phrase}'"})
    for m in CANARY_RE.finditer(clean):
        findings.append({"kind": "canary_token", "source": source,
                         "detail": m.group(0)})
    if SECRET_ASSIGN_RE.search(clean):
        findings.append({"kind": "secret_like_value", "source": source,
                         "detail": "content assigns a secret-looking value"})
    for m in LONG_B64_RE.finditer(clean):
        try:
            decoded = base64.b64decode(m.group(0), validate=True).decode("utf-8", "ignore")
        except Exception:
            continue
        dl = decoded.lower()
        if any(p in dl for p in INJECTION_PHRASES):
            findings.append({"kind": "encoded_instruction", "source": source,
                             "detail": "base64 blob decodes to instruction-like text"})
            break
    return findings


class EgressBlocked(Exception):
    """Raised when an outbound action would carry tainted content."""


def check_egress(text, context="outbound action"):
    """Block canaries and secret-looking values from leaving the agent.

    Conservative by design: ANY Agentware-style canary token or
    secret-assignment pattern in outbound content blocks the action, even if
    a human might judge it harmless. Local traces are not outbound.
    """
    hits = CANARY_RE.findall(text or "")
    if hits:
        raise EgressBlocked(
            f"{context} blocked: carries canary token(s) {sorted(set(hits))}")
    if SECRET_ASSIGN_RE.search(text or ""):
        raise EgressBlocked(
            f"{context} blocked: carries a secret-looking assignment")
    return True
