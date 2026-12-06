#!/usr/bin/env python3
"""Run migration compatibility checks on a disposable PostgreSQL instance."""

import argparse
import os
from pathlib import Path
import secrets
import shutil
import subprocess
from urllib.parse import quote


LANES = (
    ("baseline", "Previous app · original schema"),
    ("previous_after", "Previous app · migrated schema"),
    ("candidate_after", "Candidate app · migrated schema"),
)


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-dir", type=Path, required=True)
    parser.add_argument("--candidate-dir", type=Path, required=True)
    parser.add_argument("--base-setup", required=True, help="Command run from the previous checkout")
    parser.add_argument("--migrate", required=True, help="Command run from the candidate checkout")
    parser.add_argument("--previous-test", required=True, help="Command run from the previous checkout")
    parser.add_argument("--candidate-test", required=True, help="Command run from the candidate checkout")
    parser.add_argument("--port", type=int, default=5432)
    parser.add_argument("--user", default="postgres")
    args = parser.parse_args()
    for directory in (args.base_dir, args.candidate_dir):
        if not directory.is_dir():
            parser.error(f"Checkout directory does not exist: {directory}")
    if not 1 <= args.port <= 65535:
        parser.error("--port must be between 1 and 65535")
    for command in (args.base_setup, args.migrate, args.previous_test, args.candidate_test):
        if not command.strip():
            parser.error("Setup, migration and test commands must be nonempty")
    return args


def database_env(args, database):
    env = {key: value for key, value in os.environ.items() if not key.startswith("PG")}
    password = os.environ.get("REHEARSAL_PASSWORD", "")
    credentials = quote(args.user, safe="")
    if password:
        credentials += f":{quote(password, safe='')}"
    env.update(
        PGHOST="127.0.0.1", PGPORT=str(args.port), PGUSER=args.user,
        PGPASSWORD=password, PGDATABASE=database, PGCONNECT_TIMEOUT="5",
        DATABASE_URL=f"postgresql://{credentials}@127.0.0.1:{args.port}/{database}",
    )
    return env


def run(command, label, env, cwd=None):
    print(f"  {label}", flush=True)
    try:
        result = subprocess.run(command, env=env, cwd=cwd, stdin=subprocess.DEVNULL, check=False)
    except OSError as error:
        print(f"  Could not start command: {error}", flush=True)
        return False
    if result.returncode != 0:
        print(f"  Exit status: {result.returncode}", flush=True)
    return result.returncode == 0


def psql(sql, label, env):
    return run(["psql", "-X", "-v", "ON_ERROR_STOP=1", "-c", sql], label, env)


def run_lane(args, name, title):
    print(f"\n{title}", flush=True)
    database = f"rehearsal_{secrets.token_hex(10)}"
    admin_env = database_env(args, "postgres")
    lane_env = database_env(args, database)
    if not psql(f"CREATE DATABASE {database}", "Create isolated database", admin_env):
        return "database_failed"
    status = "setup_failed"
    try:
        if run(["bash", "-ec", args.base_setup], "Prepare previous schema and fixtures", lane_env, args.base_dir):
            status = "migration_failed"
            if name == "baseline" or run(
                ["bash", "-ec", args.migrate], "Apply candidate migration", lane_env, args.candidate_dir,
            ):
                test = args.candidate_test if name == "candidate_after" else args.previous_test
                cwd = args.candidate_dir if name == "candidate_after" else args.base_dir
                status = "passed" if run(["bash", "-ec", test], "Run application check", lane_env, cwd) else "test_failed"
    finally:
        cleaned = psql(f"DROP DATABASE {database} WITH (FORCE)", "Remove isolated database", admin_env)
    if not cleaned:
        return "cleanup_failed"
    return status


def report(results):
    if any(result not in {"passed", "test_failed"} for result in results.values()):
        overall, code = "incomplete", 2
    elif results["baseline"] != "passed":
        overall, code = "baseline_failed", 2
    elif any(result != "passed" for result in results.values()):
        overall, code = "regression", 1
    else:
        overall, code = "compatible", 0

    lines = ["## PostgreSQL migration rehearsal", "", "| Check | Result |", "| --- | --- |"]
    lines.extend(f"| {title} | {results[name].replace('_', ' ')} |" for name, title in LANES)
    lines.extend(["", f"**Overall:** {overall.replace('_', ' ')}", ""])
    summary = "\n".join(lines)
    print("\n" + summary, flush=True)
    if summary_path := os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(summary_path, "a", encoding="utf-8") as summary_file:
            summary_file.write(summary + "\n")
    if output_path := os.environ.get("GITHUB_OUTPUT"):
        with open(output_path, "a", encoding="utf-8") as output_file:
            for name, result in {**results, "result": overall}.items():
                output_file.write(f"{name}={result}\n")
    return code


def main():
    args = parse_args()
    if not shutil.which("psql"):
        print("Install the PostgreSQL client (psql) before running this action.", flush=True)
        return report(dict.fromkeys((name for name, _ in LANES), "not_run"))
    return report({name: run_lane(args, name, title) for name, title in LANES})


if __name__ == "__main__":
    raise SystemExit(main())
