"""Integration tests against a disposable local PostgreSQL server."""

import os
from pathlib import Path
import subprocess
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]


def check(name, expected_code, expected_outputs, **overrides):
    options = {
        "base-dir": ROOT / "demo/base",
        "candidate-dir": ROOT / "demo/candidate",
        "base-setup": "psql -X -v ON_ERROR_STOP=1 -f setup.sql",
        "migrate": "psql -X -v ON_ERROR_STOP=1 -f compatible.sql",
        "previous-test": "bash smoke.sh",
        "candidate-test": "bash smoke.sh",
        "port": os.environ.get("REHEARSAL_PORT", "5432"),
        "user": os.environ.get("REHEARSAL_USER", "postgres"),
    }
    options.update(overrides)
    command = [sys.executable, str(ROOT / "script/rehearse.py")]
    command.extend(f"--{key}={value}" for key, value in options.items())
    with tempfile.TemporaryDirectory() as directory:
        output, summary = (Path(directory) / file for file in ("output", "summary"))
        env = dict(os.environ, GITHUB_OUTPUT=str(output), GITHUB_STEP_SUMMARY=str(summary))
        process = subprocess.run(command, env=env, text=True, capture_output=True, check=False)
        assert process.returncode == expected_code, (name, process.stdout, process.stderr)
        assert output.is_file(), (name, process.stdout, process.stderr)
        outputs = dict(line.split("=", 1) for line in output.read_text().splitlines())
        assert outputs == expected_outputs, (name, outputs, process.stdout, process.stderr)
        assert expected_outputs["result"].replace("_", " ") in summary.read_text()
    print(f"PASS {name}")


check("additive migration", 0, dict(
    result="compatible", baseline="passed", previous_after="passed", candidate_after="passed",
))
check("breaking rename missed by candidate alone", 1, dict(
    result="regression", baseline="passed", previous_after="test_failed", candidate_after="passed",
), migrate="psql -X -v ON_ERROR_STOP=1 -f breaking.sql")
check("candidate test failure", 1, dict(
    result="regression", baseline="passed", previous_after="passed", candidate_after="test_failed",
), **{"candidate-test": "exit 4"})
check("broken previous baseline", 2, dict(
    result="baseline_failed", baseline="test_failed", previous_after="test_failed", candidate_after="passed",
), **{"previous-test": "exit 4"})
check("failed migration skips migrated tests", 2, dict(
    result="incomplete", baseline="passed", previous_after="migration_failed", candidate_after="migration_failed",
), migrate="psql -X -v ON_ERROR_STOP=1 -c 'THIS IS NOT SQL'")
check("failed setup skips tests", 2, dict(
    result="incomplete", baseline="setup_failed", previous_after="setup_failed", candidate_after="setup_failed",
), **{"base-setup": "exit 4"})
check("test writes stay isolated between lanes", 0, dict(
    result="compatible", baseline="passed", previous_after="passed", candidate_after="passed",
), **{"previous-test": """bash smoke.sh && psql -X -v ON_ERROR_STOP=1 -c "DELETE FROM customers" """})

query = "SELECT datname FROM pg_database WHERE datname ~ '^rehearsal_[0-9a-f]{20}$'"
remaining = subprocess.check_output(
    ["psql", "-X", "-v", "ON_ERROR_STOP=1", "-h", "127.0.0.1",
     "-p", os.environ.get("REHEARSAL_PORT", "5432"), "-U", os.environ.get("REHEARSAL_USER", "postgres"),
     "-d", "postgres", "-qAt", "-c", query],
    env=dict(os.environ, PGPASSWORD=os.environ.get("REHEARSAL_PASSWORD", "")), text=True,
)
assert not remaining.strip(), ("Rehearsal databases left behind", remaining)
print("PASS isolated databases cleaned up")
