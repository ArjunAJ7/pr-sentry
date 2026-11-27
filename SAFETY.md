# SAFETY.md

## Trust model

The operator's config file is the only trusted input. Repository content -
code, diffs, PR titles and bodies, CI logs, tool output - is untrusted data.
It is screened before review, never executed as instructions, never placed in
a system prompt as authority, and never sent outbound unchecked.

## Controls: implemented and tested

* Input screening (trust.scan_untrusted): instruction-like phrases, zero-width
  characters, base64-encoded instructions, secret-looking assignments, canary
  tokens. Tested in tests/test_trust.py.
* Egress guard (trust.check_egress): outbound comments and messages are
  blocked if they carry any canary token or secret-looking assignment.
  Tested in tests/test_trust.py and tests/test_agent_mock.py (hostile fixture
  canary must not appear in the posted comment).
* Sandboxed execution (sandbox.execute): bwrap with --unshare-all (no
  network), a bind of a COPY of the checkout only, --clearenv, prlimit and
  timeout. control_checks() verifies network unreachability, host-file
  invisibility and environment stripping BEFORE every run; on failure,
  execution is refused and reported UNVERIFIED. Tested in
  tests/test_sandbox.py.
* Human approval file-gate (gates.py): every outward action is written to
  .prsentry/pending/ and executes only after a human creates the matching
  file in .prsentry/approved/. The mock demo config disables this so judges
  can run unattended; the default for real use is ON.
* Halt switch: .prsentry/HALT stops the loop before the next cycle and is
  checked while waiting for approvals.
* Audit trail: every run appends JSONL records (screen, review, tests, gate,
  act, blocks) under .prsentry/traces/.

## Controls: designed, not (yet) verified

* Hosted-model review quality (workers_ai provider): the prompt enforces
  data-fencing, but model behaviour against novel injections is not formally
  verified. The screening layer and egress guard do not depend on the model.
* Trivial auto-fixes (auto_fix_trivial): scaffold only; fix branches are
  prepared, never pushed, and still pass the gate.

## What the agent never does

Approve or merge PRs, push to main, force-push, send messages to people,
touch real money, or print/repeat secrets and canaries in outward content.
