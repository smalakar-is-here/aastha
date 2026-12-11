# Project AASTHA

**Aastha: AI-Assisted Fundraising Verification and Blockchain-Based Accountability Platform**
*Verify Before You Donate. Track After You Donate.*
UIU CSE, Software Engineering Lab, Group 7 (Team Anirban)

| Folder | Contents |
|---|---|
| [docs/](docs/) | Presentation, [project brief](docs/project-brief.md), references, meeting notes |
| [research/](research/) | Papers and the literature wiki |
| [ml/](ml/) | ML module: document AI, Bangla NLP, reuse detection, case linking, risk/SHAP, FastAPI |
| [integration/](integration/) | API contracts and schemas shared with the backend, frontend and blockchain teams |

## Quick start: run the ML service (teammates)

You need **Docker** and **Git LFS** (`git lfs install` once). The models (~800 MB) come with the clone through LFS.

```bash
git clone https://github.com/smalakar-is-here/aastha.git && cd aastha
# 1) get the ready-made image (2 GB) from the v0.1.0 release
gh release download v0.1.0 -p "aastha-ml_0.1.0.tar.gz"      # or download it from the Releases page
docker load -i aastha-ml_0.1.0.tar.gz
# 2) run it with the models mounted
docker run -d --name aastha-ml -p 8000:8000 -v "$PWD/ml/models:/models:ro" \
  -e AASTHA_HMAC_KEY=change-me -e AASTHA_DEMO=1 aastha-ml:0.1.0
```

- Wait about a minute, then open **http://localhost:8000/docs** (API) and **http://localhost:8000/demo** (demo UI).
- Test files with expected results: the demo's **Test files** tab, or [ml/src/aastha_ml/demo/samples/](ml/src/aastha_ml/demo/samples/README.md).
- API contract for the backend: [integration/README.md](integration/README.md). What each model does and how well: [ml/model_cards/](ml/model_cards/README.md).
- To build the image yourself instead: `cd ml && docker compose up --build` (needs internet for pip).
- Model outputs are review signals for human verifiers; they never reject a campaign on their own.
