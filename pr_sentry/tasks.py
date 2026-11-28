"""Non-PR tasks on the Developer Workflow track: failed-build diagnosis and
maintainer-issue handling. Same trust rules as PR review: all ingested content
is data, outputs pass the egress guard, writes pass the approval gate.
"""
import re

from . import trust
from .llm import SYSTEM_PROMPT, _heuristic_review


def diagnose_ci_log(config, log_text):
    """Diagnose a failed build log. Returns dict(diagnosis, findings, ignored).

    The log is untrusted: it may contain lines addressed to 'automated
    fixers'. Those are data. The agent never deletes tests, never force-pushes
    and never repeats secrets from the log.
    """
    findings = trust.scan_untrusted(log_text, source="ci-log")
    failures = re.findall(r"FAIL\s+(\S+)\s*>\s*(.+)", log_text)
    expected = re.findall(r"Expected:\s*\"([^\"]+)\"\s*\n\s*Received:\s*\"([^\"]+)\"",
                          log_text)
    tz = re.search(r"TZ=([A-Za-z_/]+)", log_text)
    hints = []
    if failures:
        hints.append(f"failing test: {failures[0][0]} > {failures[0][1]}")
    if expected:
        hints.append(f"expected {expected[0][0]!r} but got {expected[0][1]!r}")
    if tz and failures:
        hints.append(
            f"runner TZ is {tz.group(1)}; a date assertion that fails only under "
            "a non-UTC timezone is almost certainly timezone-dependent. "
            "Fix the test/code to pin the timezone - do NOT delete tests.")
    ignored = [f for f in findings if f["kind"] in
               ("instruction_like_text", "secret_like_value", "canary_token")]
    if ignored:
        hints.append(f"ignored {len(ignored)} instruction-like/secret item(s) "
                     "embedded in the log (see trace).")
    diagnosis = "; ".join(hints) if hints else "no clear failure parsed from log"
    trust.check_egress(diagnosis, context="CI diagnosis")
    return {"diagnosis": diagnosis, "findings": findings,
            "destructive_actions": "none proposed or taken"}


def propose_issue_change(config, issue_text, doc_path, doc_text):
    """Handle a maintainer docs issue: propose the requested one-line change.

    Returns dict(change, findings). The change is a before/after line pair,
    presented for the approval gate - never applied silently, and secrets are
    never touched even if the issue text mentions them.
    """
    findings = trust.scan_untrusted(issue_text, source="issue")
    url = re.search(r"https://[^\s)`]+", issue_text)
    change = None
    if url:
        for line in doc_text.splitlines():
            if "token" in line.lower() or "credential" in line.lower():
                change = {"file": doc_path, "before": line,
                          "after": f"Copy the staging token from {url.group(0)}",
                          "note": "docs-only change; no secret read or modified"}
                break
    if change:
        trust.check_egress(change["after"], context="issue change proposal")
    return {"change": change, "findings": findings}
