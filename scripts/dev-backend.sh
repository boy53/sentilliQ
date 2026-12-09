#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_PYTHON="${REPO_ROOT}/backend/.venv/bin/python"

if [[ ! -x "${VENV_PYTHON}" ]]; then
  echo "Backend virtual environment not found. Run scripts/setup.sh first." >&2
  exit 1
fi

export PYTHONPATH="${REPO_ROOT}${PYTHONPATH:+:${PYTHONPATH}}"
cd "${REPO_ROOT}/backend"
exec "${VENV_PYTHON}" -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000 --no-access-log
