#!/usr/bin/env bash
# Open the AASTHA service running on the uiu VM at http://localhost:${1:-8000} on this PC.
# (The container listens on uiu's 127.0.0.1:8000 only; this forwards it through the H200 jump host.)
# Keep this window open while using the demo: http://localhost:8000/demo , API docs: /docs
PORT=${1:-8000}
exec "/c/Windows/System32/OpenSSH/ssh.exe" -i "C:/Users/HP/.ssh/carbonlgmh_uiu_ed25519" -o BatchMode=yes \
  -o ExitOnForwardFailure=yes -o ServerAliveInterval=30 -N -L "$PORT:127.0.0.1:8000" \
  -o "ProxyCommand=\"C:\Program Files\PuTTY\plink.exe\" -batch -load \"University Server - suza\" -nc %h:%p" \
  mdsu@10.100.110.16
