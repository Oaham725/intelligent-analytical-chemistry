#!/bin/bash
# Download the minimal GSE96583 inputs used by g12_case_analysis.py.
# Usage: bash download_kang2018.sh [target_dir]
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
TARGET="${1:-$HERE/data/raw}"
BASE="https://ftp.ncbi.nlm.nih.gov/geo/series/GSE96nnn/GSE96583/suppl"
mkdir -p "$TARGET/raw_extracted"
for f in GSE96583_RAW.tar GSE96583_batch1.genes.tsv.gz GSE96583_batch1.total.tsne.df.tsv.gz GSE96583_batch2.genes.tsv.gz GSE96583_batch2.total.tsne.df.tsv.gz; do
  if [ ! -s "$TARGET/$f" ]; then
    echo "Downloading $f ..."
    curl --http1.1 -fL --retry 3 --retry-delay 3 --connect-timeout 15 --max-time 1800 "$BASE/$f" -o "$TARGET/$f"
  fi
done
if [ ! -s "$TARGET/raw_extracted/GSM2560248_2.1.mtx.gz" ]; then
  tar -xf "$TARGET/GSE96583_RAW.tar" -C "$TARGET/raw_extracted"
fi
echo "Done. Run: python g12_case_analysis.py --data-dir '$TARGET' --out outputs"
