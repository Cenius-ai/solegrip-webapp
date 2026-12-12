#!/usr/bin/env bash
# SoleGrip install - project-level dependencies only, then it exits.
# No sudo, no system packages, nothing to migrate: the tool is one Python file
# and it creates its JSON store the first time you write something.
set -euo pipefail
cd "$(dirname "$0")"

PY="${PYTHON:-python3}"

if ! command -v "$PY" >/dev/null 2>&1; then
    echo "error: $PY not found - SoleGrip needs Python 3.9 or newer" >&2
    exit 1
fi

"$PY" - <<'CHECK'
import sys
if sys.version_info < (3, 9):
    sys.exit("error: Python 3.9 or newer is required, found %s" % sys.version.split()[0])
CHECK

# Refresh the packaging tools (a stale pip silently fails modern installs).
# This is best effort: SoleGrip itself needs nothing from the network.
"$PY" -m pip install --upgrade pip setuptools wheel --quiet \
    || echo "warning: could not refresh pip/setuptools/wheel (offline?) - continuing" >&2

"$PY" -m pip install -r requirements.txt

# Fail here, loudly, if the file cannot be imported - never at the bench.
"$PY" -c "import solegrip"

printf '\nSoleGrip is installed.\n'
printf 'Try:      %s solegrip.py --help\n' "$PY"
printf 'Full demo: bash demo.sh\n'
printf 'Tests:     %s -m pytest -q\n' "$PY"
