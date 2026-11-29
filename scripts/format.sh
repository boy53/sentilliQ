#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="${REPO_ROOT}/backend"
VENV_PYTHON="${BACKEND_DIR}/.venv/bin/python"

if [[ ! -x "${VENV_PYTHON}" ]]; then
  echo "Backend virtual environment not found. Run scripts/setup.sh first." >&2
  exit 1
fi

"${VENV_PYTHON}" -m ruff check --config "${BACKEND_DIR}/pyproject.toml" --fix \
  "${BACKEND_DIR}/app" "${BACKEND_DIR}/tests" "${REPO_ROOT}/shared" "${REPO_ROOT}/ai" "${REPO_ROOT}/tests"
"${VENV_PYTHON}" -m ruff format --config "${BACKEND_DIR}/pyproject.toml" \
  "${BACKEND_DIR}/app" "${BACKEND_DIR}/tests" "${REPO_ROOT}/shared" "${REPO_ROOT}/ai" "${REPO_ROOT}/tests"

(cd "${REPO_ROOT}/frontend" && npm run format)
