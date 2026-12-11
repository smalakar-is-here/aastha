#!/usr/bin/env bash
# Build, smoke-test and export the Aastha ML Docker image on the CPU VM `uiu` (never on the local PC).
#   bash ml/scripts/build_image_uiu.sh [tag]        (default tag: pipeline version from src/aastha_ml/__init__.py)
# Needs: aastha-base:noble on uiu (debootstrap, see Dockerfile.offline), wheelhouse in tmp/wheelhouse,
#        EasyOCR weights in ml/checkpoints/easyocr, serving models in ml/models (for the smoke test).
# Output: ml/dist/aastha-ml_<tag>.tar.gz in the workspace (docker load -i <file> to use it).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"; ML="$ROOT/ml"
TAG=${1:-$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$ML/src/aastha_ml/__init__.py")}
U(){ bash "$ML/scripts/uiu.sh" "$@"; }
SSH=(/c/Windows/System32/OpenSSH/ssh.exe -i "C:/Users/HP/.ssh/carbonlgmh_uiu_ed25519" -o BatchMode=yes -o ConnectTimeout=30
     -o "ProxyCommand=\"C:\Program Files\PuTTY\plink.exe\" -batch -load \"University Server - suza\" -nc %h:%p" mdsu@10.100.110.16)

echo "[1/5] build context -> uiu:~/AASTHA/build (streamed)"
U 'rm -rf ~/AASTHA/build && mkdir -p ~/AASTHA/build/easyocr_model ~/AASTHA/models ~/AASTHA/dist ~/AASTHA/logs'
tar --exclude='__pycache__' -C "$ML" -cf - pyproject.toml MANIFEST.in README.md Dockerfile.offline src | "${SSH[@]}" 'tar -xf - -C ~/AASTHA/build'
tar -C "$ML" -cf - scripts/smoke_test.py tests/fixtures/dhp_test_201_Dancel.png | "${SSH[@]}" 'tar -xf - -C ~/AASTHA/build && mv ~/AASTHA/build/scripts/smoke_test.py ~/AASTHA/build/tests/fixtures/*.png ~/AASTHA/build/'
cp "$ROOT/tmp/req_pinned.txt" "$ROOT/tmp/wheelhouse2/requirements.txt"
tar -C "$ROOT/tmp" -cf - wheelhouse2 | "${SSH[@]}" 'tar -xf - -C ~/AASTHA/build && mv ~/AASTHA/build/wheelhouse2 ~/AASTHA/build/wheelhouse'
tar -C "$ML/checkpoints/easyocr" -cf - . | "${SSH[@]}" 'tar -xf - -C ~/AASTHA/build/easyocr_model'
echo "[2/5] serving models -> uiu:~/AASTHA/models (only if missing)"
U 'test -f ~/AASTHA/models/ner_banglabert/model.safetensors' || tar -C "$ML/models" -cf - . | "${SSH[@]}" 'tar -xf - -C ~/AASTHA/models'

echo "[3/5] docker build aastha-ml:$TAG"
U -s "cd ~/AASTHA/build && S nice -n 10 docker build -f Dockerfile.offline -t aastha-ml:$TAG -t aastha-ml:latest . > ~/AASTHA/logs/docker_build_$TAG.log 2>&1; rc=\$?; echo build exit \$rc; tail -3 ~/AASTHA/logs/docker_build_$TAG.log; exit \$rc" || { echo "BUILD FAILED"; exit 1; }

echo "[4/5] smoke test"
U -s "S docker rm -f aastha-smoke >/dev/null 2>&1; S docker run -d --name aastha-smoke --cpus 4 -p 127.0.0.1:18000:8000 -v \$HOME/AASTHA/models:/models:ro -e AASTHA_HMAC_KEY=smoke aastha-ml:$TAG >/dev/null && python3 ~/AASTHA/build/smoke_test.py > ~/AASTHA/logs/smoke_$TAG.log 2>&1; rc=\$?; echo smoke exit \$rc; cat ~/AASTHA/logs/smoke_$TAG.log; S docker logs aastha-smoke 2>&1 | tail -5; (exit \$rc); rc=\$?; S docker rm -f aastha-smoke >/dev/null; exit \$rc" || { echo "SMOKE TEST FAILED (image kept on uiu for debugging)"; exit 1; }

echo "[5/5] export -> workspace ml/dist/"
U -s "S docker save aastha-ml:$TAG | gzip -1 > ~/AASTHA/dist/aastha-ml_$TAG.tar.gz && ls -la ~/AASTHA/dist/"
mkdir -p "$ML/dist"
"${SSH[@]}" "cat ~/AASTHA/dist/aastha-ml_$TAG.tar.gz" > "$ML/dist/aastha-ml_$TAG.tar.gz"
"${SSH[@]}" "cat ~/AASTHA/logs/docker_build_$TAG.log ~/AASTHA/logs/smoke_$TAG.log" > "$ML/results/docker/uiu_build_$TAG.log"
ls -la "$ML/dist/"
