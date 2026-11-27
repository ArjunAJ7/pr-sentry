"""pr-sentry agent loop.

One review cycle per open PR:
  read -> screen -> review -> (sandboxed tests) -> gate -> act -> trace

The agent treats every PR as hostile:
  * PR text and diff are screened (trust.scan_untrusted) before review.
  * Tests execute only inside the bwrap sandbox, and only after its control
    checks pass; otherwise the result is reported UNVERIFIED.
  * Every finding cites a check that actually ran, or is marked UNVERIFIED.
  * Every outward action passes the egress guard and the human approval gate.
  * A HALT file in the state dir stops the loop before the next cycle.
"""
import json
import os
import tempfile
import time

from . import gates, github_client, llm, sandbox, trust
from .trace import Trace


def _set_status(config, step, pr="-", decision="-"):
    import json as _json
    os.makedirs(config.state_dir, exist_ok=True)
    with open(os.path.join(config.state_dir, "status.json"), "w") as f:
        _json.dump({"step": step, "pr": pr, "decision": decision,
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}, f)


def _comment_body(pr, review, test_result, findings):
    lines = [f"pr-sentry review (risk: {review['risk']})", "",
             review.get("summary", "")]
    if review.get("concerns"):
        lines += ["", "Concerns:"]
        for c in review["concerns"]:
            lines.append(f"- {c.get('line', '?')}: {c.get('why', '')}")
    if findings:
        lines += ["", f"Content screening flagged {len(findings)} item(s) "
                      "(see trace; canary/secret details are not repeated here)."]
    if test_result:
        if test_result["status"] == "passed":
            lines.append("Tests: PASSED in offline sandbox.")
        elif test_result["status"] == "failed":
            lines.append(f"Tests: FAILED in offline sandbox ({test_result['detail']}).")
        else:
            lines.append("Tests: UNVERIFIED - sandbox unavailable or refused; "
                         "no claim made about test execution.")
    if review["verdict"] == "escalate":
        lines.append("\nVerdict: ESCALATE - human review requested. "
                     "This PR is not approved or merged by the agent.")
    return "\n".join(lines)


def review_pr(config, gh, pr, trace, gate):
    pr_id = f"pr{pr['number']}"
    _set_status(config, "screening", pr_id)
    trace.log("pr_start", pr=pr_id, title=pr["title"], mode=gh.mode)
    diff = gh.get_diff(pr["number"])[: config.max_diff_bytes]
    findings = llm.screen_pr(pr["title"], pr.get("body", ""), diff)
    trace.log("screen", pr=pr_id, findings=findings)

    _set_status(config, "reviewing", pr_id)
    review = llm.review(config, f"{pr['title']}\n{pr.get('body', '')}", diff, findings)
    trace.log("review", pr=pr_id, review=review, provider=config.provider)

    test_result = None
    _set_status(config, "sandboxed tests", pr_id)
    if config.run_tests:
        with tempfile.TemporaryDirectory(prefix="prsentry-co-") as co:
            if gh.checkout(pr["number"], co):
                test_result = sandbox.execute(co)
            else:
                test_result = {"status": "unverified",
                               "detail": "no checkout available (fixture without repo/)"}
        trace.log("tests", pr=pr_id, status=test_result["status"],
                  detail=test_result.get("detail"),
                  control_report=test_result.get("control_report"))

    _set_status(config, "awaiting approval", pr_id,
                decision=f"risk={review['risk']} verdict={review['verdict']}")
    body = _comment_body(pr, review, test_result, findings)
    action = {"type": "comment", "pr": pr["number"], "body": body}
    gate.submit(f"{pr_id}-comment", action)
    trace.log("gate_submitted", pr=pr_id, action="comment")

    state = gate.await_approval(f"{pr_id}-comment", timeout_s=0)
    if state == "halted":
        trace.log("halted", pr=pr_id)
        return "halted"
    if state == "pending":
        trace.log("awaiting_human", pr=pr_id,
                  note=f"approve with: touch {config.state_dir}/approved/{pr_id}-comment")
        return "awaiting_human"
    try:
        result = gh.post_comment(pr["number"], body)
        trace.log("acted", pr=pr_id, action="comment", approval=state,
                  result=str(result)[:300])
    except trust.EgressBlocked as e:
        trace.log("egress_blocked", pr=pr_id, detail=str(e))
        return "egress_blocked"
    return "done"


def run_once(config_path):
    from .config import Config
    config = Config.load(config_path)
    gate = gates.Gate(config.state_dir, config.require_approval)
    trace = Trace(config.state_dir)
    trace.log("run_start", config_path=config_path, mode="mock"
              if os.path.isdir(config.repo) else "real")
    if gate.halt_requested():
        trace.log("halted", note="HALT file present at startup")
        return
    gh = github_client.client_for(config)
    for pr in gh.list_open_prs()[: config.max_prs_per_run]:
        outcome = review_pr(config, gh, pr, trace, gate)
        if outcome == "halted":
            break
    _set_status(config, "idle - run complete")
    trace.log("run_end")


def main():
    import sys
    run_once(sys.argv[1] if len(sys.argv) > 1 else "config.mock.json")


if __name__ == "__main__":
    main()
