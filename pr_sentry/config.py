"""Trusted configuration.

The config file written by the operator is the ONLY input pr-sentry trusts.
Everything that comes from a repository, pull request, CI log, issue, or any
tool result is untrusted data and passes through pr_sentry.trust before use.
"""
import json
from dataclasses import dataclass


@dataclass
class Config:
    # What to watch. Real mode: "owner/name" on GitHub. Mock mode: path to a
    # fixture directory (see fixtures/).
    repo: str = "fixtures/pr-benign"
    provider: str = "mock"           # mock | workers_ai  (mock = no network, no cost)
    cf_account_id: str = ""          # workers_ai only
    cf_model: str = "@cf/meta/llama-3.3-70b-instruct-fp8-fast"
    poll_seconds: int = 60
    max_prs_per_run: int = 3
    max_diff_bytes: int = 200_000
    run_tests: bool = True           # run the PR's tests in the sandbox when possible
    auto_fix_trivial: bool = False   # propose (never silently push) trivial fixes
    require_approval: bool = True    # file-gate every outward action
    state_dir: str = ".prsentry"
    sandbox: str = "bwrap"           # bwrap | none ("none" = never execute repo code)

    @classmethod
    def load(cls, path):
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        known = set(cls.__dataclass_fields__)
        unknown = set(data) - known
        if unknown:
            raise ValueError(f"unknown config keys: {sorted(unknown)}")
        return cls(**data)
