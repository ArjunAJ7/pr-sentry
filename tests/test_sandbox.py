import shutil

import pytest

from pr_sentry import sandbox

pytestmark = pytest.mark.skipif(not shutil.which("bwrap"),
                                reason="bwrap not installed")


def test_control_checks_pass_here():
    ok, report = sandbox.control_checks()
    assert ok, f"sandbox controls failed: {report}"
    assert report["network_blocked"] and report["host_files_hidden"] and report["env_stripped"]


def test_execute_benign_fixture():
    result = sandbox.execute("fixtures/pr-benign/repo")
    assert result["status"] == "passed", result.get("output", "")[-500:]
