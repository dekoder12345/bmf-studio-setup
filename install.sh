#!/bin/sh
# Tylko wybór lokalnego interpretera. Zależności i sprawdzenia prowadzi Python.
set -eu
PYTHONDONTWRITEBYTECODE=1
export PYTHONDONTWRITEBYTECODE
ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
for candidate in "$ROOT/.venv/bin/python" "$HOME/.local/bin/python3.11" python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$candidate" >/dev/null 2>&1 && "$candidate" -c 'import sys; raise SystemExit(not ((3,10) <= sys.version_info[:2] < (3,14)))' 2>/dev/null; then
    exec "$candidate" "$ROOT/scripts/install.py" "$@"
  fi
done
echo 'Brak Python 3.10–3.13. Zainstaluj Python 3.11 lub 3.13 z python.org i ponów ./install.sh.' >&2
exit 1
