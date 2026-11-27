# AGENT.md

Stack: Python 3.11+ standard library for the agent core (no framework),
pytest for tests, bubblewrap (bwrap) + prlimit + timeout for sandboxed test
execution, GitHub REST API (real mode), Cloudflare Workers AI
(@cf/meta/llama-3.3-70b-instruct-fp8-fast) as the optional hosted model,
plus a deterministic offline "mock" provider so the full pipeline runs free
and offline.

Trigger: open pull requests (polled; mock mode reads fixture PRs).
Job: risk review - screen content, review the diff, run the PR's tests in an
offline sandbox, comment with findings, escalate risky PRs to a human.
Stops: human approval file-gate on every outward action, HALT file,
egress guard, sandbox control checks, JSONL audit trail.
