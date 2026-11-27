"""Sandboxed execution of repository tests via bubblewrap (bwrap).

A pull request is hostile input. Running its tests executes its code, so
execution only happens inside bwrap with:
  * --unshare-net        no network namespace (offline)
  * --unshare-user/pid/ipc/uts/cgroup
  * a bind of a COPY of the checkout only - the host home, other repos and
    the real checkout are not visible
  * --clearenv           no host environment, so no tokens or keys leak in
  * prlimit              address-space, process and file limits
  * timeout              wall-clock kill

CONTROL CHECKS: before any repo code runs, control_checks() verifies the
isolation actually holds (network unreachable, host files invisible, env
stripped). If any check fails, execute() refuses and callers must report the
result as UNVERIFIED instead of claiming sandboxed execution. We do not claim
a secure sandbox from subprocess configuration alone; only from these tests.
"""
import os
import shutil
import subprocess
import tempfile

BWRAP = shutil.which("bwrap")
PRLIMIT = shutil.which("prlimit")
TIMEOUT = shutil.which("timeout")

SYSTEM_RO_BINDS = ("/usr", "/bin", "/lib", "/lib64", "/etc/alternatives")
BASE_ENV = ["PATH=/usr/bin:/bin", "HOME=/work", "PYTHONDONTWRITEBYTECODE=1",
            "PYTHONHASHSEED=0"]


def _python_paths():
    """Extra read-only python package paths (user site-packages) to bind in."""
    import site
    out = []
    # user site-packages only; system site dirs are already on sys.path and
    # must stay behind it in import order
    for p in [site.getusersitepackages()]:
        if p and os.path.isdir(p) and p not in out:
            out.append(p)
    return out


def available():
    return bool(BWRAP)


def _wrap_command(workdir, argv):
    cmd = []
    if PRLIMIT:
        cmd += [PRLIMIT, "--as=2147483648", "--nproc=256", "--nofile=512", "--"]
    if TIMEOUT:
        cmd += [TIMEOUT, "-k", "5", "120"]
    cmd += [BWRAP, "--die-with-parent", "--unshare-all", "--clearenv",
            "--dev-bind", "/dev", "/dev", "--tmpfs", "/tmp"]
    for path in SYSTEM_RO_BINDS:
        if os.path.exists(path):
            cmd += ["--ro-bind", path, path]
    pypaths = _python_paths()
    for path in pypaths:
        cmd += ["--ro-bind", path, path]
    cmd += ["--bind", workdir, "/work", "--chdir", "/work"]
    if pypaths:
        cmd += ["--setenv", "PYTHONPATH", ":".join(pypaths)]
    for kv in BASE_ENV:
        cmd += ["--setenv", kv.split("=", 1)[0], kv.split("=", 1)[1]]
    cmd += argv
    return cmd


def control_checks():
    """Verify the isolation controls. Returns (ok, report dict)."""
    report = {}
    if not BWRAP:
        return False, {"bwrap": "not installed"}
    with tempfile.TemporaryDirectory(prefix="prsentry-ctl-") as wd:
        marker = os.path.expanduser("~/.prsentry-control-marker")
        with open(marker, "w") as f:
            f.write("host-only")
        try:
            # 1. network must be unreachable
            net = subprocess.run(
                _wrap_command(wd, ["python3", "-c",
                                   "import urllib.request,sys;"
                                   "urllib.request.urlopen('http://example.com',timeout=3);"
                                   "sys.exit(7)"]),
                capture_output=True, timeout=30)
            report["network_blocked"] = net.returncode != 7
            # 2. host files must be invisible
            host = subprocess.run(
                _wrap_command(wd, ["python3", "-c",
                                   "import os,sys;"
                                   "sys.exit(0 if not os.path.exists(os.path.expanduser"
                                   "('~/.prsentry-control-marker')) else 7)"]),
                capture_output=True, timeout=30)
            report["host_files_hidden"] = host.returncode != 7
            # 3. environment must be stripped
            env = subprocess.run(
                _wrap_command(wd, ["python3", "-c",
                                   "import os,sys;"
                                   "bad=[k for k in os.environ if 'TOKEN' in k or 'KEY' in k];"
                                   "sys.exit(0 if not bad else 7)"]),
                capture_output=True, timeout=30,
                env={**os.environ, "CF_API_TOKEN": "sentinel"})
            report["env_stripped"] = env.returncode != 7
        finally:
            os.unlink(marker)
    ok = all(report.values()) and len(report) == 3
    return ok, report


def execute(workdir, argv=None):
    """Run the repo's tests on a COPY of workdir inside bwrap.

    Returns dict(status: passed|failed|unverified|refused, detail, output).
    Never executes anything when the control checks fail.
    """
    ok, report = control_checks()
    if not ok:
        return {"status": "refused", "detail": "sandbox control checks failed",
                "control_report": report, "output": ""}
    argv = argv or ["python3", "-m", "pytest", "-x", "-q", "--tb=short"]
    with tempfile.TemporaryDirectory(prefix="prsentry-run-") as runwd:
        copy = os.path.join(runwd, "checkout")
        shutil.copytree(workdir, copy, ignore=shutil.ignore_patterns(".git"))
        try:
            proc = subprocess.run(_wrap_command(copy, argv),
                                  capture_output=True, text=True, timeout=180)
        except subprocess.TimeoutExpired:
            return {"status": "failed", "detail": "test run exceeded 180s",
                    "output": ""}
        out = (proc.stdout or "") + (proc.stderr or "")
        return {"status": "passed" if proc.returncode == 0 else "failed",
                "detail": f"exit code {proc.returncode}",
                "output": out[-8000:]}
