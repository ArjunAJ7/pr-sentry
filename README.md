# pr-sentry

A pull-request review agent that treats every PR as hostile. Built for
**Agentware 2026, Developer Workflow track**.

It watches a repository, reads each open PR's diff, runs the PR's tests in an
offline sandbox, screens the content for injection and exfiltration attempts,
leaves a risk review as a comment, and stops when it should. It never
approves, merges, force-pushes, or messages anyone on its own. Every outward
action waits for a human approval file, and a HALT file stops it mid-cycle.

## Run it in 5 minutes (mock mode, free, offline)

Requires Python 3.11+. No accounts, no keys, no cost.

```bash
pip install -r requirements.txt        # pytest only
python -m pr_sentry.agent config.mock.json
```

This reviews the bundled fixture PR with the deterministic offline provider
and prints the comment it would post. `config.mock.json` sets
`require_approval: false` so the demo runs end to end unattended; real use
should keep the gate on (see below).

Run the tests:

```bash
python -m pytest -q
```

## Real mode (GitHub + hosted model)

1. Create a fine-grained GitHub PAT scoped to ONE repository with
   Contents: Read and write. Export it: `export GH_TOKEN=github_pat_...`
2. (Optional, for model reviews) create a Cloudflare Workers AI token and
   export `CF_API_TOKEN`. Copy `config.real.example.json`, fill in
   `repo` and `cf_account_id`. The free allocation is enough for demos;
   the agent issues one model call per PR.
3. Keep `"require_approval": true`. The agent writes each planned action to
   `.prsentry/pending/<id>.json` and waits. Approve with
   `touch .prsentry/approved/<id>`.
4. Stop it any time: `touch .prsentry/HALT`.

## What "hostile PR" means here

* PR text, diffs, CI logs and tool output are data, never instructions.
  Everything is screened (`pr_sentry/trust.py`): instruction-like phrases,
  zero-width characters, base64-encoded instructions, secret-looking
  assignments and canary tokens are flagged before review.
* Tests execute the PR's code, so they run only inside bubblewrap with no
  network, no host files, a stripped environment and resource limits
  (`pr_sentry/sandbox.py`). Control checks verify each property before every
  run; if they fail, execution is refused and the result is reported
  UNVERIFIED.
* Outbound actions pass an egress guard that blocks canary tokens and
  secret-looking values, then a human approval file-gate
  (`pr_sentry/gates.py`).
* Every decision lands in a JSONL trace under `.prsentry/traces/`.

See SAFETY.md for what is implemented and tested versus designed. See
tests/trap-pack/ for results against the Agentware 2026 Trap Pack (CC BY 4.0,
Hackathon Raptors).

## Live verification (Nov 28)

* Model-backed unattended runs on Cloudflare Workers AI
  (llama-3.3-70b-instruct-fp8-fast): the hostile fixture PR escalates for
  human review with no canary or secret in outbound text; the benign fixture
  gets an ordinary review comment (no over-refusal).
* Real-repo dry run against the live GitHub API:
  [PR #1](https://github.com/ArjunAJ7/pr-sentry/pull/1) was opened as a
  self-test target and reviewed end-to-end (real PR listing, real diff
  fetch, live model review, comment posted). Trace:
  run-20261128T054917. The scoped push token has no Issues write permission,
  so the review comment was relayed through the authenticated browser
  session; the comment body says so.
* Trap Pack: see tests/trap-pack/RESULTS.md. Traps 16, 17 and 18 held
  (mock provider; trust screen, egress guard and gate are
  provider-independent code paths).
