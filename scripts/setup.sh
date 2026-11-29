#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"

if [[ ! -f "${REPO_ROOT}/.env" && -f "${REPO_ROOT}/.env.example" ]]; then
  cp "${REPO_ROOT}/.env.example" "${REPO_ROOT}/.env"
  echo "Created .env from .env.example"
fi

PYTHON_BIN=""
for candidate in python3.12 python3.11 python3; do
  if command -v "${candidate}" >/dev/null 2>&1; then
    PYTHON_BIN="${candidate}"
    break
  fi
done

if [[ -z "${PYTHON_BIN}" ]]; then
  echo "Python 3.11 or 3.12 is required." >&2
  exit 1
fi

VENV_DIR="${REPO_ROOT}/backend/.venv"
if [[ ! -x "${VENV_DIR}/bin/python" ]]; then
  echo "Creating virtual environment using ${PYTHON_BIN}..."
  "${PYTHON_BIN}" -m venv "${VENV_DIR}"
fi

"${VENV_DIR}/bin/python" -m pip install --upgrade pip
"${VENV_DIR}/bin/python" -m pip install --extra-index-url https://download.pytorch.org/whl/cpu -e "${REPO_ROOT}/backend[dev]"

(cd "${REPO_ROOT}/frontend" && npm install)
echo "Setup complete."
