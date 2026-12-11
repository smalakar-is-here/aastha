#!/usr/bin/env bash
# Relay downloads to the VM for hosts the VM cannot reach (Kaggle file storage, Hugging Face, GitHub, Mendeley files).
# The local PC only moves bytes (network I/O, no compute): download to a temp dir -> pscp to VM -> unzip on VM -> delete local copy.
#
# Usage (workspace root, Git Bash):
#   bash ml/scripts/relay_to_vm.sh kaggle <owner/dataset> <dest_name> [token_line]
#   bash ml/scripts/relay_to_vm.sh url    <https://...file.zip> <dest_name>
set -euo pipefail
MODE=$1; SRC=$2; NAME=$3; TOKLINE=${4:-1}
PSCP="/c/Program Files/PuTTY/pscp.exe"; PLINK="/c/Program Files/PuTTY/plink.exe"
SESSION="University Server - suza"; HOST="suza@103.109.52.109"
TOKENS="/c/Users/HP/OneDrive - bscse.uiu.ac.bd/#Research/kaggle_access_tokens.txt"
TMP="$(mktemp -d)"; trap 'rm -rf "$TMP"' EXIT
F="$TMP/$NAME.zip"

if [ "$MODE" = kaggle ]; then
  T=$(sed -n "${TOKLINE}p" "$TOKENS" | tr -d '\r')
  code=$(curl -sS -L -H "Authorization: Bearer $T" -o "$F" -w "%{http_code}" "https://www.kaggle.com/api/v1/datasets/download/$SRC")
  unset T
else
  code=$(curl -sS -L -A "Mozilla/5.0" -o "$F" -w "%{http_code}" "$SRC")
fi
[ "$code" = 200 ] || { echo "download failed: HTTP $code for $SRC"; exit 1; }
echo "downloaded $(du -h "$F" | cut -f1) from $SRC"

"$PLINK" -batch -load "$SESSION" "mkdir -p ~/AASTHA/data/external/$NAME"
"$PSCP" -batch -q -load "$SESSION" "$F" "$HOST:/home/suza/AASTHA/data/external/$NAME/"
"$PLINK" -batch -load "$SESSION" "cd ~/AASTHA/data/external/$NAME && (unzip -q -o $NAME.zip -d extracted && rm $NAME.zip || echo 'kept (not a zip)') && echo '$SRC' > SOURCE.txt && touch .done && echo ok $NAME: \$(du -sh . | cut -f1)"
