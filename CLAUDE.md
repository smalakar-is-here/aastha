# Project AASTHA: workspace guide

Aastha is an AI-assisted fundraising verification and blockchain accountability platform (UIU SE Lab, Group 7). It covers medical (primary), disaster and personal-emergency fundraising.
**The user is Swagotam Malakar (ID 0112231068) and owns the ML portion:** medical evidence intelligence, cross-source case linking, and hybrid risk scoring with SHAP. Teammates own the backend (Spring Boot), frontend (Next.js), and blockchain (Hyperledger Fabric).

This folder is the central workspace: every file for the project lives here.

Read first: [docs/project-brief.md](docs/project-brief.md) (deck analysis) and [ml/STATE.md](ml/STATE.md) (current ML status; read it at the start of ML work and update it at the end).

## Layout
- `docs/`: the presentation (`docs/presentation/`), project brief, references, meeting notes
- `research/`: literature (`papers/` PDFs, `raw/` sources, `wiki/` compiled notes, karpathy-llm-wiki style)
- `ml/`: all ML code, data, experiments and results (see [ml/README.md](ml/README.md))
- `integration/`: API contracts and JSON schemas shared with the backend, frontend and blockchain teams
- `.claude/`: project-local copy of the research skill pack (skills, feynman agents, feynman conventions)

## Nature of the project
This is a **software product on a tight deadline, not a research paper.** Reuse pretrained models and existing libraries, and fine-tune only where it pays off. The value is a better integration for Bangla/BD fundraising. Skip literature reviews, novelty checks and the paper and review-loop workflow unless the user asks for them.

## Compute: NEVER on the local PC
- **H200 VM:** `"C:\Program Files\PuTTY\plink.exe" -batch -load "University Server - suza" "<cmd>"`. The project directory is `/home/suza/AASTHA/` (data, experiments, checkpoints, logs, results, scripts) and the env goes in `/home/suza/AASTHA/.venv`.
  - The VM is a shared MIG 1g.18gb slice (≈7–9 GB free), with 16 CPUs that are often overloaded and no sudo.
  - Check `nvidia-smi` before every launch. Run long jobs in tmux.
  - Never kill or touch other projects' processes (CARBONLGMH, FedC3R, ROGII, SWARABYANJAN and others). Never delete or overwrite without asking.
- **CPU VM `uiu`** (8 CPUs, 31 GB, no GPU): `mdsu@10.100.110.16` via the H200 as jump host (see memory `compute-rules` for the ssh command and the sudo-password file). The project directory is `~/AASTHA`. Leave 2 cores free for CarbonLGMH. Docker is installed there; build the AASTHA image there, never on the local PC.
- **Both VMs:** the Fortinet firewall blocks PyPI, Docker Hub, GitHub, Hugging Face and Kaggle. apt over HTTP works. Relay wheels and models through workspace `tmp/`.
- **Kaggle:** 10 authorized accounts. Tokens are in `C:\Users\HP\OneDrive - bscse.uiu.ac.bd\#Research\kaggle_access_tokens.txt` (one per line). Never print them. Use the `kaggle-run` skill.
- **Network:** the VM can't reach Hugging Face, GitHub or Google Cloud Storage (so no Kaggle file downloads either). Use `bash ml/scripts/relay_to_vm.sh kaggle|url <src> <name>`, where the PC only moves bytes. Mendeley files need a manual browser download.
- **Scripts:** `push_to_vm.sh` (code → VM, run before any remote job), `sync_from_vm.sh` (VM project mirror → workspace), `sync_data_from_vm.sh` (datasets → workspace).
- The local PC only edits files and issues commands. Code and docs live in this Drive folder, which is the source of truth. The VM holds runs and checkpoints, and results come back to `ml/results/`.

## Always sync the workspace (after EVERY task)
This folder must reflect all work, wherever it ran. Before finishing any task:
1. Pull VM outputs: `bash ml/scripts/sync_from_vm.sh`. It mirrors the VM project (results, logs, checkpoints → `ml/checkpoints/`, staged models → `ml/models/`) incrementally. Only `.venv`, installed tool binaries, `code/` and `.secrets/` stay VM-only. Mirror new datasets with `bash ml/scripts/sync_data_from_vm.sh`. The checkpoint index is kept in `ml/results/vm_checkpoints.txt`. Put Kaggle outputs in `ml/results/kaggle/<run>/`.
2. Code that ran remotely must also exist here; this folder is the source of truth.
3. Update [ml/STATE.md](ml/STATE.md) (status and decisions).
4. Add an entry at the top of [docs/WORKLOG.md](docs/WORKLOG.md) (date, what, where it ran, outputs).

## Files live here, never on C:
This Drive folder is the central repo. Use `tmp/` in the workspace (gitignored) for intermediate files. Never use C: or E: (no scratchpad, `%TEMP%` or local Docker). If anything did land on C: during a task, move what's worth keeping into the workspace and delete the C: copy before finishing.

## Conventions
- Python package: `ml/src/aastha_ml`. Serving with FastAPI.
- No PII in the repo: beneficiary IDs are pseudonymous and payment IDs are keyed-HMAC.
- Model outputs are review signals for human verifiers and never auto-reject a case.

## Useful skills
`kaggle-run` (training on Kaggle) · `feynman-recipe` (pick a model or fine-tune recipe) · `diagrams` (architecture figures) · `pptx`/`academic-pptx` (slides) · `docx`/`paper-writing` (project report) · `llm-council` (hard trade-offs only).
