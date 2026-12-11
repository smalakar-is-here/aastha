#!/usr/bin/env bash
# Mirror the H200 VM project (~/AASTHA) into this workspace, which is the central repo.
#   results/        -> ml/results/vm/results/      logs/ -> ml/results/vm/logs/
#   kaggle_kernels/ -> ml/results/vm/kaggle_kernels/ (stamped copies of ml/experiments/kaggle)
#   checkpoints/    -> ml/checkpoints/              (fine-tunes + relayed base weights; gitignored)
#   models/         -> ml/models/                   (staged serving models; gitignored)
#   tools/tessdata_best -> ml/checkpoints/tessdata_best
# Not mirrored: .venv and tools/ binaries (rebuildable installs), code/ (this workspace is the source),
# .secrets/ (tokens), data/ (use sync_data_from_vm.sh).
# Incremental: only files whose size differs or that are missing locally are transferred (one tar per run).
# Usage (workspace root, Git Bash):  bash ml/scripts/sync_from_vm.sh
set -euo pipefail
PSCP="/c/Program Files/PuTTY/pscp.exe"; PLINK="/c/Program Files/PuTTY/plink.exe"
SESSION="University Server - suza"; HOST="suza@103.109.52.109"; REMOTE="/home/suza/AASTHA"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TMP="$ROOT/tmp"; mkdir -p "$TMP"   # workspace temp dir (never C:)

# remote path -> local dir (relative to ROOT)
declare -A MAP=(
  [results]="ml/results/vm/results" [logs]="ml/results/vm/logs" [kaggle_kernels]="ml/results/vm/kaggle_kernels"
  [checkpoints]="ml/checkpoints" [models]="ml/models" [tools/tessdata_best]="ml/checkpoints/tessdata_best"
)

need="$TMP/vm_need.txt"; : > "$need"
for src in "${!MAP[@]}"; do
  dst="$ROOT/${MAP[$src]}"
  while IFS=' ' read -r size rel; do
    [ -z "${rel:-}" ] && continue
    rel=${rel%$'\r'}
    lf="$dst/$rel"
    if [ ! -f "$lf" ] || [ "$(stat -c %s "$lf")" != "$size" ]; then echo "$src/$rel" >> "$need"; fi
  done < <("$PLINK" -batch -load "$SESSION" "cd $REMOTE/$src 2>/dev/null && find . -type f -printf '%s %P\n'")
done

n=$(wc -l < "$need")
if [ "$n" -gt 0 ]; then
  echo "transferring $n new/changed files"
  "$PSCP" -batch -q -load "$SESSION" "$need" "$HOST:/tmp/aastha_need.txt"
  "$PLINK" -batch -load "$SESSION" "cd $REMOTE && tr -d '\r' < /tmp/aastha_need.txt > /tmp/aastha_need2.txt && tar -cf /tmp/aastha_vm_sync.tar -T /tmp/aastha_need2.txt"
  for i in 1 2 3 4; do "$PSCP" -batch -q -load "$SESSION" "$HOST:/tmp/aastha_vm_sync.tar" "$TMP/" && break; sleep 20; done
  "$PLINK" -batch -load "$SESSION" "rm -f /tmp/aastha_vm_sync.tar /tmp/aastha_need.txt /tmp/aastha_need2.txt"
  mkdir -p "$TMP/vm_unpack" && tar --force-local -xf "$TMP/aastha_vm_sync.tar" -C "$TMP/vm_unpack"
  for src in "${!MAP[@]}"; do
    [ -d "$TMP/vm_unpack/$src" ] || continue
    mkdir -p "$ROOT/${MAP[$src]}"
    cp -r "$TMP/vm_unpack/$src/." "$ROOT/${MAP[$src]}/"
  done
  rm -rf "$TMP/vm_unpack" "$TMP/aastha_vm_sync.tar"
fi
rm -f "$need"
"$PLINK" -batch -load "$SESSION" "find $REMOTE/checkpoints -type f -printf '%TY-%Tm-%Td %s %p\n' 2>/dev/null | sort" \
  > "$ROOT/ml/results/vm_checkpoints.txt"
echo "Synced VM -> workspace ($n files, $(date))"
