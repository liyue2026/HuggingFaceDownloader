#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
export PYTHONPATH="${ROOT_DIR}/src${PYTHONPATH:+:${PYTHONPATH}}"

PY_CMD=""
if [[ -x "${ROOT_DIR}/.venv/bin/python" ]]; then
  PY_CMD="${ROOT_DIR}/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PY_CMD="python3"
elif command -v python >/dev/null 2>&1; then
  PY_CMD="python"
else
  echo "[ERROR] Python 3.10+ not found. Please install Python 3.10+ first." >&2
  exit 1
fi

if ! "${PY_CMD}" -c "import PySide6, huggingface_hub, hf_xet, socksio" >/dev/null 2>&1; then
  echo "[INFO] Installing missing packages from requirements.txt ..."
  "${PY_CMD}" -m pip install -r "${ROOT_DIR}/requirements.txt"
fi

echo "[INFO] Launching Hugging Face Downloader GUI..."
exec "${PY_CMD}" -m hf_downloader "$@"
