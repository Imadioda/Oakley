#!/usr/bin/env bash
# MultiQC reste dans un environnement séparé du code d'Oakley.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -x .oakley/multiqc/bin/python ]]; then
    .venv/bin/python -m venv .oakley/multiqc
fi
.oakley/multiqc/bin/python -m pip install --no-cache-dir --disable-pip-version-check \
    --only-binary=:all: -r workflows/qc/multiqc-requirements.txt
.oakley/multiqc/bin/python -m pip check
.venv/bin/python -c 'from oakley.qc import qc_environment, tool_versions; print(tool_versions(qc_environment(), True))'
