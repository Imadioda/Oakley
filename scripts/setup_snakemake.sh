#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ! -x .oakley/snakemake/bin/python ]]; then
    .venv/bin/python -m venv .oakley/snakemake
fi
.oakley/snakemake/bin/python -m pip install --no-cache-dir --disable-pip-version-check snakemake==9.27.2
.oakley/snakemake/bin/python -m pip check
.oakley/snakemake/bin/snakemake --version

