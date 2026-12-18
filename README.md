# PostgreSQL Migration Rehearsal

[![Sponsor](https://img.shields.io/badge/Sponsor-GitHub%20Sponsors-ea4aaa)](https://github.com/sponsors/bzucker4)

Can the app currently serving traffic still query the database after your migration runs? This CLI and GitHub Action run smoke tests from two app versions against fresh PostgreSQL databases built from the same fixtures.

[Run the local demo](#run-the-demo-locally) to see a column rename break the old app even when the new one passes. Then [add the check to GitHub Actions](#run-it-in-github-actions).

**Will the previous app still work?**

![Example for PostgreSQL Migration Rehearsal. Previous app before rename, Pass. Previous app after rename, Fail. New app after rename, Pass.](docs/atlas-example.png)

Renaming `full_name` to `display_name` breaks the previous reader. Keep the old read path until that version retires.

| Check | What it tells you |
| --- | --- |
| Previous app on original schema | The existing app and fixtures establish a working baseline. |
| Previous app on migrated schema | The old app can still read or write data after the migration, within the behavior the tests cover. |
| Candidate app on migrated schema | The new app can use the migrated schema. |

The demo renames `customers.full_name` to `display_name`. The candidate can still fetch a customer, but the previous app's query fails. The compatible example adds a generated column and retains the original read path. Its tests cover reads.

## Run the demo locally

Requires Python 3.9+, Bash, the PostgreSQL client (`psql`), and a disposable local PostgreSQL 13+ server. This example uses Docker for the server.

```sh
docker run --rm -d --name rehearsal-demo \
  -e POSTGRES_PASSWORD=rehearsal-demo -p 127.0.0.1:55432:5432 postgres:17
export REHEARSAL_PORT=55432 REHEARSAL_PASSWORD=rehearsal-demo
```

Once the server is ready, run each command separately.

```sh
bash demo/run.sh breaking    # exit 1, previous app breaks after migration
bash demo/run.sh compatible  # exit 0, all three checks pass
python3 tests/integration.py
docker stop rehearsal-demo
```

## Run it in GitHub Actions

The included [.github/workflows/demo.yml](.github/workflows/demo.yml) runs the demo after you put this project in a repository. To use it in an application repo, copy that job's PostgreSQL service and use two checkouts and your own database commands. Replace `OWNER/pg-migration-rehearsal@FULL_COMMIT_SHA` with a pinned commit from where you publish the action.

```yaml
# Steps in a Linux pull_request workflow with contents: read.
# Copy services.postgres, including its password, from the demo workflow.
steps:
  - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262  # v4
    with:
      ref: ${{ github.event.pull_request.base.sha }}
      path: previous
      persist-credentials: false
  - uses: actions/checkout@11d5960a326750d5838078e36cf38b85af677262  # v4
    with:
      ref: ${{ github.event.pull_request.head.sha }}
      path: candidate
      persist-credentials: false
  - uses: OWNER/pg-migration-rehearsal@FULL_COMMIT_SHA
    with:
      base-dir: previous
      candidate-dir: candidate
      base-setup: psql -X -v ON_ERROR_STOP=1 -f db/test-baseline.sql
      migrate: bash scripts/migrate-test-db.sh
      previous-test: bash scripts/smoke-test.sh
      candidate-test: bash scripts/smoke-test.sh
      postgres-port: ${{ job.services.postgres.ports['5432'] }}
      postgres-password: rehearsal-demo
```

Use the deployed tag or commit as the previous checkout if the PR base is ahead of production. Install any application dependencies in both checkouts before calling the action. The action executes the four commands you supply in their corresponding checkout. Each receives `DATABASE_URL` and PostgreSQL client variables pointing to its isolated database. Your setup command should build the previous schema, load deterministic fixtures and, if your migrator uses one, initialize its migration history. Use your migration tool's actual apply command. Have the smoke scripts exit nonzero when an assertion fails.

On Ubuntu runners with no `psql` installed, add an installation step for the PostgreSQL client. Use a disposable service, synthetic fixtures, a job timeout, and no production credentials. Run PR code with the `pull_request` event and a read-only token. On a normal exit, each database is dropped after its lane. Runner cancellation can interrupt process cleanup, so the demo uses a PostgreSQL instance scoped to the job.

## Results

The CLI prints a Markdown table. GitHub Actions sees the same table in the job summary and exposes `result`, `baseline`, `previous_after` and `candidate_after` as action outputs.

| Exit code | Meaning |
| --- | --- |
| 0 | All three checks passed. |
| 1 | Baseline passed and an application check failed after migration. |
| 2 | Baseline failed, or setup, migration, database creation or cleanup prevented a complete result. |

The checks cover your fixtures and assertions. For a deployment where both app versions serve writes at the same time, include both versions' write paths in the smoke tests. Lock durations under traffic and mixed-version concurrency require separate testing.

For direct CLI use, run `python3 script/rehearse.py --help`.

## Support maintenance

[Sponsor Atlas Creative](https://github.com/sponsors/bzucker4) to help expand migration fixtures and test compatibility across PostgreSQL versions.
