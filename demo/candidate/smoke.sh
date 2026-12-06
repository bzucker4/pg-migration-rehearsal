#!/usr/bin/env bash
set -euo pipefail

psql -X -v ON_ERROR_STOP=1 -qAt -c \
  "SELECT display_name FROM customers WHERE id = 1" | grep -Fxq "Demo Customer"
