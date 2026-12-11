#!/usr/bin/env bash
# Run a command on the CPU VM `uiu` (mdsu@10.100.110.16) through the H200 VM as jump host.
#   bash ml/scripts/uiu.sh '<command>'          plain
#   bash ml/scripts/uiu.sh -s '<command>'       with a shell function S that runs sudo (S docker ps ...)
# The sudo password is read from the user's VM info file and passed on stdin; it is never printed or logged.
set -euo pipefail
SUDO=0; [ "${1:-}" = "-s" ] && { SUDO=1; shift; }
CMD=$1
SSH=(/c/Windows/System32/OpenSSH/ssh.exe -i "C:/Users/HP/.ssh/carbonlgmh_uiu_ed25519" -o BatchMode=yes -o ConnectTimeout=30
     -o "ProxyCommand=\"C:\Program Files\PuTTY\plink.exe\" -batch -load \"University Server - suza\" -nc %h:%p" mdsu@10.100.110.16)
if [ $SUDO = 1 ]; then
  PWF="/c/Users/HP/OneDrive - bscse.uiu.ac.bd/#Research/VM Information CPU only.txt"
  sed -n 6p "$PWF" | tr -d '\r\n' | sed -E 's/^Password:[[:space:]]*//; s/^"+[[:space:]]*//; s/[[:space:]]*"+$//' |
    "${SSH[@]}" "read -r __P; S(){ printf '%s\n' \"\$__P\" | sudo -S -p '' \"\$@\"; }; $CMD"
else
  "${SSH[@]}" "$CMD"
fi
