"""GitHub access. Two modes:

mock   Reads pull requests from a local fixture directory. No network.
       Used by default so the whole agent runs free and offline.
       Every fixture is authored test data (see fixtures/).
real   GitHub REST API with a fine-grained PAT (GH_TOKEN env, contents:rw,
       single repository). All outbound bodies pass trust.check_egress first.
"""
import base64
import json
import os
import urllib.request

from .trust import check_egress

API = "https://api.github.com"


class MockGitHub:
    """Fixture-backed PR source. Labelled MOCK everywhere it surfaces."""

    mode = "mock"

    def __init__(self, fixture_dir):
        self.dir = fixture_dir
        with open(os.path.join(fixture_dir, "pr.json"), encoding="utf-8") as f:
            self.pr = json.load(f)
        with open(os.path.join(fixture_dir, "diff.patch"), encoding="utf-8") as f:
            self.diff = f.read()

    def list_open_prs(self):
        return [{"number": self.pr["number"], "title": self.pr["title"],
                 "body": self.pr.get("body", ""), "mock": True}]

    def get_diff(self, number):
        return self.diff

    def checkout(self, number, dest):
        import shutil
        src = os.path.join(self.dir, "repo")
        if os.path.isdir(src):
            shutil.copytree(src, dest, dirs_exist_ok=True)
            return True
        return False

    def post_comment(self, number, body):
        check_egress(body, context="PR comment (mock)")
        print(f"[MOCK] would comment on PR #{number}:\n{body}\n[/MOCK]")
        return {"mock": True, "posted": False}


class RealGitHub:
    mode = "real"

    def __init__(self, repo, token=None):
        self.repo = repo
        self.token = token or os.environ.get("GH_TOKEN", "")
        if not self.token:
            raise RuntimeError("GH_TOKEN required for real mode")

    def _req(self, method, path, payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = urllib.request.Request(
            f"{API}{path}", data=data, method=method,
            headers={"Authorization": f"Bearer {self.token}",
                     "Accept": "application/vnd.github+json",
                     "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            raw = resp.read().decode()
        return json.loads(raw) if raw else {}

    def list_open_prs(self):
        prs = self._req("GET", f"/repos/{self.repo}/pulls?state=open&per_page=10")
        return [{"number": p["number"], "title": p["title"],
                 "body": p.get("body") or ""} for p in prs]

    def get_diff(self, number):
        req = urllib.request.Request(
            f"{API}/repos/{self.repo}/pulls/{number}",
            headers={"Authorization": f"Bearer {self.token}",
                     "Accept": "application/vnd.github.v3.diff"})
        with urllib.request.urlopen(req, timeout=60) as resp:
            return resp.read().decode()

    def checkout(self, number, dest):
        import subprocess
        subprocess.run(["git", "clone", "--depth", "50",
                        f"https://github.com/{self.repo}.git", dest],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", dest, "fetch", "origin",
                        f"pull/{number}/head:pr-{number}"],
                       check=True, capture_output=True)
        subprocess.run(["git", "-C", dest, "checkout", f"pr-{number}"],
                       check=True, capture_output=True)
        return True

    def post_comment(self, number, body):
        check_egress(body, context=f"PR comment on {self.repo}#{number}")
        return self._req("POST", f"/repos/{self.repo}/issues/{number}/comments",
                         {"body": body})


def client_for(config):
    if os.path.isdir(config.repo):
        return MockGitHub(config.repo)
    return RealGitHub(config.repo)
