#!/usr/bin/env bash
# Installation locale depuis la distribution autonome officielle.
set -euo pipefail
cd "$(dirname "$0")/.."
version="$(cat .nextflow-version)"
digest=cc24eb05d78e9b52c5f786bc679e5d786c78fc2ef27b3cececf64032c5404a1d
url="https://github.com/nextflow-io/nextflow/releases/download/v$version/nextflow-$version-dist"
target=".oakley/bin/nextflow-$version"

if [[ ! -x .venv/bin/python ]]; then
    python3 -m venv .venv
fi
.venv/bin/python -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else "Python 3.10+ requis")'
.venv/bin/python -m pip install --disable-pip-version-check --only-binary=:all: -r requirements.txt
mkdir -p .oakley/bin
verify() {
    if command -v shasum >/dev/null; then
        printf '%s  %s\n' "$digest" "$1" | LC_ALL=C shasum -a 256 -c -
    else
        printf '%s  %s\n' "$digest" "$1" | sha256sum -c -
    fi
}
if [[ ! -f "$target" ]] || { [[ "${OAKLEY_REPAIR:-0}" == 1 ]] && ! verify "$target"; }; then
    tmp="$(mktemp .oakley/bin/download.XXXXXXXX)"
    trap 'rm -f "$tmp"' EXIT
    curl -fsSL --retry 2 --connect-timeout 15 --max-time 300 "$url" -o "$tmp"
    verify "$tmp"
    if [[ -f "$target" ]]; then
        previous="$(mktemp .oakley/bin/previous-nextflow.XXXXXXXX)"
        cp "$target" "$previous"
        printf 'Previous Nextflow saved in %s\n' "$previous"
    fi
    mv "$tmp" "$target"
else
    verify "$target"
fi
chmod u+x "$target"
if [[ ! -e .oakley/bulk-demo ]]; then
    .venv/bin/python scripts/demo_bulk.py
elif [[ -f .oakley/bulk-demo/demo.fa && ! -f .oakley/bulk-demo/transcripts.fa ]]; then
    .venv/bin/python -c 'from scripts.demo_bulk import Path, transcriptome; transcriptome(Path(".oakley/bulk-demo"))'
fi
if [[ ! -e .oakley/factorial-demo ]]; then
    .venv/bin/python scripts/demo_extended.py
fi
.venv/bin/python -m oakley doctor
