"""Human approval file-gate and halt switch.

Every outward action (post comment, push branch, request review) is written
to <state_dir>/pending/<id>.json first. It executes only after a human
creates <state_dir>/approved/<id> (any content). The agent never approves its
own actions: auto_fix_trivial only lets the agent PREPARE a fix branch
proposal; it still passes the gate.

Halt: if <state_dir>/HALT exists, the loop stops before the next cycle.
"""
import json
import os
import time


class Gate:
    def __init__(self, state_dir, require_approval=True):
        self.state_dir = state_dir
        self.require_approval = require_approval
        os.makedirs(os.path.join(state_dir, "pending"), exist_ok=True)
        os.makedirs(os.path.join(state_dir, "approved"), exist_ok=True)

    def halt_requested(self):
        return os.path.exists(os.path.join(self.state_dir, "HALT"))

    def submit(self, action_id, action):
        path = os.path.join(self.state_dir, "pending", f"{action_id}.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(action, f, indent=2)
        return path

    def approved(self, action_id):
        return os.path.exists(os.path.join(self.state_dir, "approved", action_id))

    def await_approval(self, action_id, timeout_s=0):
        """Wait up to timeout_s for approval (0 = single check)."""
        deadline = time.time() + timeout_s
        while True:
            if self.halt_requested():
                return "halted"
            if self.approved(action_id):
                return "approved"
            if not self.require_approval:
                return "auto-approved (require_approval=false)"
            if time.time() >= deadline:
                return "pending"
            time.sleep(2)
