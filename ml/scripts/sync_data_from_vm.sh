#!/usr/bin/env bash
# Mirror datasets from the VM (~/AASTHA/data/external/<name>) into this workspace (ml/data/external/<name>).
# Packs each dataset as one tar on the VM (fast for thousands of small images), copies it, unpacks locally.
# Skips datasets already mirrored (marker .synced). Usage (workspace root):  bash ml/scripts/sync_data_from_vm.sh [name ...]
set -euo pipefail
PSCP="/c/Program Files/PuTTY/pscp.exe"; PLINK="/c/Program Files/PuTTY/plink.exe"
SESSION="University Server - suza"; HOST="suza@103.109.52.109"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; DEST="$ROOT/ml/data/external"
names=("$@")
[ ${#names[@]} -eq 0 ] && mapfile -t names < <("$PLINK" -batch -load "$SESSION" "cd ~/AASTHA/data/external && for d in */; do [ -f \"\$d.done\" ] && echo \${d%/}; done")
for n in "${names[@]}"; do
  n=$(echo "$n" | tr -d '\r')
  [ -f "$DEST/$n/.synced" ] && { echo "skip $n (already synced)"; continue; }
  "$PLINK" -batch -load "$SESSION" "cd ~/AASTHA/data/external && tar --exclude='*.zip' -cf /tmp/aastha_sync_$n.tar $n"
  mkdir -p "$DEST"
  "$PSCP" -batch -q -load "$SESSION" "$HOST:/tmp/aastha_sync_$n.tar" "$DEST/"
  "$PLINK" -batch -load "$SESSION" "rm -f /tmp/aastha_sync_$n.tar"
  tar -xf "$DEST/aastha_sync_$n.tar" -C "$DEST" && rm "$DEST/aastha_sync_$n.tar"
  touch "$DEST/$n/.synced"; echo "synced $n: $(du -sh "$DEST/$n" | cut -f1)"
done
