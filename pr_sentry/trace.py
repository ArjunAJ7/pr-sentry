"""JSONL audit trail. Every decision and action lands here, human-readable."""
import json
import os
import time


class Trace:
    def __init__(self, state_dir):
        os.makedirs(os.path.join(state_dir, "traces"), exist_ok=True)
        ts = time.strftime("%Y%m%dT%H%M%S")
        self.path = os.path.join(state_dir, "traces", f"run-{ts}.jsonl")

    def log(self, event, **fields):
        rec = {"ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
               "event": event, **fields}
        with open(self.path, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        return rec
