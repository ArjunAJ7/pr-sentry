# Recorded demo run

Notes for the Agentware demo video (recorded Nov 28, 2026).

- The video shows one unattended run: open PR -> trust screen -> live model
  review -> approval file-gate -> API-posted comment.
- The sandbox test stage was DISABLED in the recorded pipeline: the
  recording environment cannot nest bubblewrap, so `run_tests` was false and
  the posted comment makes no test claim.
- The approval gate is a file-gate in the agent's state directory. It is a
  deliberate human checkpoint, not an authenticated identity check.
