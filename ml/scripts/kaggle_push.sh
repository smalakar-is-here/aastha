#!/usr/bin/env bash
# Push a Kaggle kernel from ml/experiments/kaggle/<slug> using the local Kaggle CLI (network I/O only; compute runs on Kaggle).
# usage: bash ml/scripts/kaggle_push.sh <slug> <probe|full> <token_line> [accelerator]
# Stamps MODE + CODE_VERSION (sha1 of run.py) and the account username; never prints tokens.
set -uo pipefail
SLUG=$1; MODE=$2; TOK=$3; ACC=${4:-NvidiaTeslaT4}
HERE="$(cd "$(dirname "$0")/.." && pwd)"
SRC="$HERE/experiments/kaggle/$SLUG"
TOKENS="/c/Users/HP/OneDrive - bscse.uiu.ac.bd/#Research/kaggle_access_tokens.txt"
export KAGGLE_API_TOKEN=$(sed -n "${TOK}p" "$TOKENS" | tr -d '\r')
USER_=$(kaggle config view 2>/dev/null | awk '/username/{print $NF}' | tr -d '\r')
[ -n "$USER_" ] || { echo "could not resolve username for token $TOK"; exit 1; }
STAGE=$(mktemp -d); VER=$(sha1sum "$SRC/run.py" | cut -c1-8)
sed -e "s/^MODE = \"probe\"/MODE = \"$MODE\"/" -e "s/^CODE_VERSION = \"dev\"/CODE_VERSION = \"$VER\"/" "$SRC/run.py" > "$STAGE/run.py"
sed "s/__USER__/$USER_/" "$SRC/kernel-metadata.json" > "$STAGE/kernel-metadata.json"
out=$(kaggle kernels push -p "$STAGE" --accelerator "$ACC" 2>&1 | grep -v outdated); rm -rf "$STAGE"
echo "$out" | tail -2
echo "$out" | grep -qi error && { echo "PUSH FAILED ($USER_)"; exit 1; }
echo "pushed $USER_/aastha-$SLUG mode=$MODE code=$VER acc=$ACC"
