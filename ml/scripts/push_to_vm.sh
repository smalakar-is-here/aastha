#!/usr/bin/env bash
# Push ML code from this workspace (source of truth) to the VM: ~/AASTHA/code/
# Usage (workspace root, Git Bash):  bash ml/scripts/push_to_vm.sh
set -euo pipefail
PSCP="/c/Program Files/PuTTY/pscp.exe"
PLINK="/c/Program Files/PuTTY/plink.exe"
SESSION="University Server - suza"
HOST="suza@103.109.52.109"
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"

"$PLINK" -batch -load "$SESSION" "rm -rf ~/AASTHA/code.new && mkdir -p ~/AASTHA/code.new"
for item in src tests scripts configs pyproject.toml; do
  [ -e "$ROOT/ml/$item" ] && "$PSCP" -batch -q -r -load "$SESSION" "$ROOT/ml/$item" "$HOST:/home/suza/AASTHA/code.new/"
done
# swap atomically; keep previous version as code.prev
"$PLINK" -batch -load "$SESSION" "cd ~/AASTHA && rm -rf code.prev && { [ -d code ] && mv code code.prev || true; } && mv code.new code && find code -name __pycache__ -prune -exec rm -rf {} + ; echo pushed: \$(find code -name '*.py' | wc -l) py files"
