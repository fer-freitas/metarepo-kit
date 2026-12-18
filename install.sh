#!/bin/sh
# Instalador do metarepo (Git Bash / Linux / macOS). Pode rodar de novo quando quiser.
cd "$(dirname "$0")" || exit 1
PY="$(command -v python3 || command -v python)"
[ -z "$PY" ] && { echo "[metarepo] Python 3.11+ não encontrado"; exit 1; }
exec "$PY" tools/run.py setup "$@"
