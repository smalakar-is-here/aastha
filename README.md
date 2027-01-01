<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/smalakar-is-here/smalakar-is-here/main/assets/repo-aastha-dark.svg"><img alt="AASTHA: Helping people check fundraising appeals in Bangla and English" src="https://raw.githubusercontent.com/smalakar-is-here/smalakar-is-here/main/assets/repo-aastha-light.svg" width="100%"></picture>

[Research profile](https://github.com/smalakar-is-here) &emsp; [Website](https://smalakar-is-here.github.io/)

</div>

# Project AASTHA

[![Release](https://img.shields.io/github/v/release/smalakar-is-here/aastha?label=release)](https://github.com/smalakar-is-here/aastha/releases)
[![Tests](https://github.com/smalakar-is-here/aastha/actions/workflows/ci-ml-pytest.yml/badge.svg?branch=main)](https://github.com/smalakar-is-here/aastha/actions/workflows/ci-ml-pytest.yml)
[![Integration](https://github.com/smalakar-is-here/aastha/actions/workflows/ci-integration.yml/badge.svg?branch=main)](https://github.com/smalakar-is-here/aastha/actions/workflows/ci-integration.yml)
[![Security](https://github.com/smalakar-is-here/aastha/actions/workflows/security.yml/badge.svg?branch=main)](https://github.com/smalakar-is-here/aastha/actions/workflows/security.yml)

**AI-assisted fundraising verification and blockchain-based accountability platform**
*Verify Before You Donate. Track After You Donate.*
UIU CSE, Software Engineering Lab, Group 7 (Team Anirban)

AASTHA helps a human verifier check medical, disaster and emergency appeals in Bangla and English. The ML service reads the documents, compares them with the appeal, looks for links to other campaigns, and returns a risk level with its reasons. **It gives advice only: a person decides every case.**

| At a glance | |
|:--|:--|
| **Purpose** | Helps a human verifier check medical, disaster and emergency appeals in Bangla and English |
| **Measured** | Finds 66.8% of faulty campaigns at 5% false alarms, on generated campaigns. The quality on real appeals is unknown |
| **Status** | Course project, Software Engineering Lab, UIU. ML service 0.6.0 is published |

## Start the ML service

```bash
docker run -d --name aastha-ml -p 8000:8000 -e AASTHA_HMAC_KEY=choose-a-long-secret -e AASTHA_DEMO=1 ghcr.io/smalakar-is-here/aastha-ml:0.6.0
```

After 1 to 3 minutes open http://localhost:8000/docs (all requests) or http://localhost:8000/demo (try it with [sample files](ml/src/aastha_ml/demo/samples/README.md)).

- **Connecting the website:** follow [integration/ML_INTEGRATION_GUIDE.md](integration/ML_INTEGRATION_GUIDE.md) (module for Spring Boot, panel for the verifier page, real examples).
- **With PostgreSQL, API key, daily backup and HTTPS:** `cd ml && cp .env.example .env`, fill in the secrets, then `docker compose pull && docker compose up -d`.
- **Bangla names and handwriting:** these two models are extra files (about 800 MB, Git LFS). The guide shows how to add them. Without them the service runs and says so in `/health`.

## What works today

| Part | Status |
|---|---|
| [ml/](ml/) | **ML service 0.6.0, published and tested.** What changed: [CHANGELOG.md](CHANGELOG.md) |
| [integration/](integration/) | Guide, examples and checks for connecting the service |
| [backend/src/](backend/src/), [frontend/src/](frontend/src/) | Copy of the team's website (Spring Boot, Next.js) from [mahmudul286/Aastha](https://github.com/mahmudul286/Aastha), plus the connection to the ML service: [background module](backend/src/main/java/com/aastha/backend/ml/) and [panel for the verifier](frontend/src/components/verifier/MlAnalysisPanel.tsx), both tested. Still missing in the website: campaigns in the backend, and one small class that hands them over (guide, section 2) |
| [blockchain/](blockchain/) | Solidity contract for payments in milestones, with tests. Not deployed on a public network by this repository |
| [docs/](docs/) | [Project brief](docs/project-brief.md), requirements and design of 0.2.0, [demo page](docs/demo/aastha_v020_live_dashboard.html) |
| [backend/spring-boot-gateway/](backend/spring-boot-gateway/), [frontend/web-portal/](frontend/web-portal/), [mobile/](mobile/), [infra/](infra/), [database/](database/) | **Prototypes of 0.2.0. Do not build on them:** they do not fit the current service and website |

## How good is it?

| Measurement | Result |
|---|---|
| Faulty campaigns found, at 5% false alarms | 66.8% (version 0.2: 38.1%) |
| Faulty campaigns that still get `low_concern` | 5.6% (227 of 4,069) |
| Links between campaigns, macro F1 | 0.902 (hand-written rules: 0.821) |
| Handwritten medicine names, 78 brands (DHP-BD) | 92.5% right |
| Names, places and organisations in Bangla text (B-NER) | micro F1 0.858 |

The first three come from 10,000 **generated** campaigns, because no labelled Bangladeshi fraud data exists. **The quality on real appeals is unknown.** Higher values of release 0.2.0 were wrong and are withdrawn: [corrections](docs/CORRECTIONS_2026-12-26.md).

## Before real use

- Test it on 50 to 100 real appeals. The kit for this is ready: [ml/pilot/](ml/pilot/README.md).
- Have someone outside the team test its security.
- Let a verifier decide every case, also those with `low_concern`.

## Development

Python 3.11 or 3.12: `cd ml && pip install -e ".[dev,serve]" && pytest -q`. Every push runs the tests with PostgreSQL, the Docker image with two instances, a restore of a backup and a restart during an analysis, the backend module with PostgreSQL and the ML service, the panel in a browser, and a scan for known vulnerabilities. Status and decisions: [ml/STATE.md](ml/STATE.md).
