"""Live monitoring view (safety bonus: Live Monitoring).

Shows what the agent is doing right now and why: current step, decisions so
far, and a tail of the JSONL audit trail. Run in a second terminal:

    python -m pr_sentry.monitor [state_dir]

Refreshes every second until Ctrl-C.
"""
import json
import os
import sys
import time


def latest_trace(state_dir):
    traces = sorted(
        (os.path.join(state_dir, "traces", f)
         for f in os.listdir(os.path.join(state_dir, "traces"))),
        key=os.path.getmtime)
    return traces[-1] if traces else None


def main():
    state_dir = sys.argv[1] if len(sys.argv) > 1 else ".prsentry"
    status_path = os.path.join(state_dir, "status.json")
    try:
        while True:
            os.system("clear")
            print("pr-sentry live monitor  (Ctrl-C to exit)\n")
            if os.path.exists(os.path.join(state_dir, "HALT")):
                print("STATE: HALTED (HALT file present)\n")
            if os.path.exists(status_path):
                with open(status_path) as f:
                    st = json.load(f)
                print(f"current step : {st.get('step', '-')}")
                print(f"pull request : {st.get('pr', '-')}")
                print(f"decision     : {st.get('decision', '-')}")
                print(f"updated      : {st.get('ts', '-')}\n")
            path = latest_trace(state_dir) if os.path.isdir(
                os.path.join(state_dir, "traces")) else None
            if path:
                print(f"trace: {path}")
                with open(path) as f:
                    lines = f.readlines()[-8:]
                for l in lines:
                    rec = json.loads(l)
                    print(f"  {rec['ts']}  {rec['event']}")
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nbye")


if __name__ == "__main__":
    main()
