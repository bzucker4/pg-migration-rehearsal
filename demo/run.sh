#!/usr/bin/env bash
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
case "${1:-}" in
  breaking|compatible) migration="$1" ;;
  *) echo "Usage: bash demo/run.sh {breaking|compatible}" >&2; exit 2 ;;
esac

exec python3 "$root/script/rehearse.py" \
  --base-dir="$root/demo/base" --candidate-dir="$root/demo/candidate" \
  --base-setup="psql -X -v ON_ERROR_STOP=1 -f setup.sql" \
  --migrate="psql -X -v ON_ERROR_STOP=1 -f $migration.sql" \
  --previous-test="bash smoke.sh" --candidate-test="bash smoke.sh" \
  --port="${REHEARSAL_PORT:-5432}" --user="${REHEARSAL_USER:-postgres}"
