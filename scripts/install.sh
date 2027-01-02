#!/usr/bin/env bash
# Run from a writable checkout. Keep runtimes and tools private to this copy.
set -euo pipefail
cd "$(dirname "$0")/.."
case "$(uname -s)-$(uname -m)" in
  Darwin-x86_64) platform=osx-64; sha=a3b4390290481d5ea22fe8014cb99c857117013beea05ad95fd9268239e04a26 ;;
  Darwin-arm64) platform=osx-arm64; sha=1fb6b0c237ac6fa07b3d33baa56c08f51316564cd5cfa536d5ff5ecf114efadb ;;
  Linux-x86_64) platform=linux-64; sha=4ae6e5cdff233616c94d4bb69cf77a572d67b0b227073de12c3aa0ff23795ded ;;
  Linux-aarch64) platform=linux-aarch64; sha=cbe498d65b4173d68875634985cad1b7f2561d4bee58126d084899d3ba3d9cd8 ;;
  *) echo "Unsupported platform" >&2; exit 1 ;;
esac
repair=false
if [[ "${1:-}" == "--repair" ]]; then
    repair=true
    shift
    if [[ ! -f .oakley/runtime/conda-meta/history ]]; then
        echo "Repair requires a managed Oakley runtime. Run setup scripts individually for custom environments." >&2
        exit 1
    fi
    if [[ "$#" -gt 1 || ( "$#" -eq 1 && "$1" != "--dry-run" ) ]]; then
        echo "Usage: bash scripts/install.sh --repair [--dry-run]" >&2
        exit 1
    fi
    export OAKLEY_REPAIR=1
fi
export MAMBA_ROOT_PREFIX="$PWD/.oakley/mamba"
runtime="$PWD/.oakley/runtime"
mkdir -p .oakley/bin
mamba="$PWD/.oakley/bin/micromamba"
if [[ ! -x "$mamba" ]]; then
    tmp="$(mktemp -d .oakley/bootstrap.XXXXXXXX)"
    trap 'rm -rf "$tmp"' EXIT
    curl -fsSL --retry 2 --max-time 180 "https://conda.anaconda.org/conda-forge/$platform/micromamba-2.5.0-1.tar.bz2" -o "$tmp/package"
    if command -v shasum >/dev/null; then
        printf '%s  %s\n' "$sha" "$tmp/package" | shasum -a 256 -c -
    else
        printf '%s  %s\n' "$sha" "$tmp/package" | sha256sum -c -
    fi
    tar -xjf "$tmp/package" -C "$tmp" bin/micromamba
    mv "$tmp/bin/micromamba" "$mamba"
fi
packages=(python=3.13 git openjdk=21 r-base fastqc fastp star samtools subread salmon
  bioconductor-deseq2 bioconductor-edger bioconductor-limma bioconductor-tximport
  bioconductor-fgsea r-jsonlite r-statmod r-wgcna)
if "$repair"; then
    "$mamba" install --no-rc --yes --strict-channel-priority -c conda-forge -c bioconda \
        -p "$runtime" "${packages[@]}" "$@"
elif [[ ! -f "$runtime/conda-meta/history" ]]; then
    "$mamba" create --no-rc --yes --strict-channel-priority -c conda-forge -c bioconda \
        -p "$runtime" "${packages[@]}" "$@"
fi
if [[ " $* " == *" --dry-run "* ]]; then exit 0; fi
export PATH="$runtime/bin:$PATH"
bash scripts/setup.sh
bash scripts/setup_qc.sh
bash scripts/setup_snakemake.sh
Rscript -e 'for(p in c("DESeq2","edgeR","limma","fgsea","tximport","WGCNA")) print(packageVersion(p))'
touch .oakley/ready
if [[ "$(uname -s)" == Darwin ]] && xcrun --find swiftc >/dev/null 2>&1; then
    bash scripts/build_mac.sh
else
    printf 'Ready. Run ./scripts/start.sh\n'
fi

