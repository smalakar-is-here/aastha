# Connecting the website to the ML service

For the backend and frontend of [mahmudul286/Aastha](https://github.com/mahmudul286/Aastha). Service version 0.6.0.

**What you still have to write: one small class** (section 2, step 3). Queue, repeating after failures, storage of the results, access rules and the panel for the verifier are ready to copy and are tested together on every change.

**Already connected?** Requests and answers of `/v1/analyze/*` are the same since 0.3.0. Copy the Java folder again; `MlAnalysisService` replaces your own calls of `mlClient`.

```
Next.js  ->  Spring Boot (:8080)  ->  ML service (:8000)
```

The browser never calls the ML service. Spring Boot sends the campaign, stores the answer, and shows it to the verifier.

## 1. Start the service

You need Docker. No clone and no login:

```bash
docker run -d --name aastha-ml -p 8000:8000 -e AASTHA_HMAC_KEY=choose-a-long-secret ghcr.io/smalakar-is-here/aastha-ml:0.6.0
```

Starting takes 1 to 3 minutes. Then open http://localhost:8000/docs (try every request there) or http://localhost:8000/demo.

This includes risk score, links between campaigns and reading of printed Bangla and English documents. Two more models (Bangla names in free text, handwritten prescriptions) are separate files of about 800 MB:

```bash
git lfs install
git clone https://github.com/smalakar-is-here/aastha.git && cd aastha
docker run -d --name aastha-ml -p 8000:8000 -v "$PWD/ml/models:/models:ro" -e AASTHA_HMAC_KEY=choose-a-long-secret ghcr.io/smalakar-is-here/aastha-ml:0.6.0
```

`GET /health` shows what is active. Keep the same `AASTHA_HMAC_KEY` on every start.

To check a running service: `python integration/tests/check_ml_service.py` (with `--key` if it needs one).

### With database, API key and backup

```bash
cd ml
cp .env.example .env       # fill in the three secrets, each from: openssl rand -hex 24
docker compose pull        # the published image; or build it yourself: docker compose build
docker compose up -d
```

This starts the service, its own PostgreSQL and a daily backup (the last 14 are kept; copy them to another computer, too). Campaigns survive a restart, and requests need the header `X-API-Key`.

If the backend runs on another computer, set `AASTHA_DOMAIN` in `.env` and add HTTPS: `docker compose --profile https up -d`. The certificate comes by itself if the name is public and ports 80 and 443 are open. To restore a backup, see the comment in `docker-compose.yml`.

| Variable | Meaning |
|---|---|
| `AASTHA_DATABASE_URL` | `postgresql://user:password@host:5432/name` (not `jdbc:`) or `sqlite:////data/cases.db`. Empty: memory only |
| `AASTHA_API_KEYS` | One key, or two separated by a comma while you change it. Empty: open to everybody, and only then `/demo` exists |
| `AASTHA_HMAC_KEY` | Hides payment numbers. The service refuses to start if it does not fit the database |
| `AASTHA_ENV=production` | Refuses to start without API key and HMAC key |
| `AASTHA_RATE_PER_MINUTE` | Requests a minute for each key, default 120, then 429 |
| `AASTHA_MAX_BODY_MB` | Largest request, default 40, then 413. Base64 makes files a third larger |
| `AASTHA_MAX_PDF_PAGES` | Pages read of each PDF, default 5 |
| `AASTHA_WORKERS` | Campaigns analyzed at the same time in the background, default 1 |
| `AASTHA_MAX_JOBS`, `AASTHA_MAX_JOBS_MB` | Longest queue, default 500 campaigns or 2000 MB, then 503 |
| `AASTHA_JOB_KEEP_DAYS` | How long the answer of a job can be fetched, default 7 |

**Alarms:** `docker compose --profile monitoring up -d` starts Prometheus at http://localhost:9090/alerts, on that computer only. It warns when the service is down, requests fail, campaigns wait too long, or the quality changes (section 5).

## 2. Backend

1. Copy the folder [`backend/src/main/java/com/aastha/backend/ml/`](../backend/src/main/java/com/aastha/backend/ml/) into your backend at the same path. It needs no new dependency, uses your `ApiException`, and creates its own table `ml_analyses`. Your campaign entity stays as it is.
2. Add under the existing `aastha:` in `application.yml`:

   ```yaml
   aastha:
     ml:
       base-url: ${ML_SERVICE_URL:http://localhost:8000}
       api-key: ${ML_SERVICE_API_KEY:}
       read-timeout-seconds: 120
       poll-seconds: 5
   ```

3. Write the one class that knows your campaigns. The getters are examples; use the names of your `Campaign` entity:

   ```java
   @Component
   @RequiredArgsConstructor   // or write the constructor
   class StoredCampaignEvidence implements CampaignEvidence {
       private final CampaignRepository campaigns;

       @Override
       @Transactional(readOnly = true)
       public Optional<CampaignInput> load(String campaignId) {
           return campaigns.findById(UUID.fromString(campaignId)).map(c -> new CampaignInput(
                   campaignId,
                   MlModels.category(c.getCategory().name()),           // MEDICAL, DISASTER, EMERGENCY
                   c.getTitle() + "\n" + c.getSummary() + "\n" + c.getStory(),
                   c.getBeneficiaryName(),
                   c.getInstitutionName(),
                   c.getGoalAmountBdt().doubleValue(),
                   c.getPaymentNumber(),                                // bKash or Nagad, or null
                   c.getDocuments().stream().map(d -> DocumentInput.ofFile(
                           d.getId().toString(), d.getDocumentType().name(), readFile(d))).toList(),  // PNG, JPG, WebP, PDF
                   null));                                              // Base64 photos of the appeal, or null
       }
   }
   ```

4. Call the service in two places:

   ```java
   mlAnalyses.request(campaign.getId().toString());   // evidence uploaded, or campaign or payment number changed
   mlAnalyses.erase(campaign.getId().toString());     // campaign or account deleted
   ```

   Both return at once. Inside a transaction the work starts after its commit.

| Your new endpoints | Who | |
|---|---|---|
| `GET /api/v1/campaigns/{id}/analysis` | `VERIFIER`, `AUDITOR` | `state`: `NONE`, `WAITING`, `RUNNING`, `DONE`, `FAILED`; then `result` and `decision` |
| `GET /api/v1/analyses?campaignId=a&campaignId=b` | `VERIFIER`, `AUDITOR` | The same for a list, at most 50 |
| `POST /api/v1/campaigns/{id}/analysis` | `VERIFIER` | Analyze again |
| `PUT /api/v1/campaigns/{id}/analysis/decision` | `VERIFIER` | `{"outcome": "genuine", "wrong_signals": []}`, or `faulty`, `unsure` |

The roles are the authorities `ROLE_VERIFIER` and `ROLE_AUDITOR`, as in your login.

### Rules

- **The answer is advice.** A verifier decides. Never approve or reject a campaign from `risk_level` alone.
- **Donors and fundraisers never see it.** Do not add `result` to the public campaign.
- **`WAITING` for long** means that the ML service cannot be reached. Nothing is lost: the backend tries again, at most every 10 minutes. A campaign can always be reviewed without the analysis.
- **`FAILED`** says why in `error`, for example that the files are too large. After a correction call `request` again.
- **PDF files are read**, the first 5 pages. A longer file gives the signal `DOC_PARTLY_READ`, a damaged or password-protected one `DOC_UNREADABLE`. Photos of the appeal must be pictures.
- **Send the payment number when there is one**, and `request` again when it changes. Two of the four kinds of links depend on it. `CreateCampaignPayload` has no such field yet.
- **Send the whole appeal** (title, summary and full story), so that the illness can be read and copies are recognised.
- **After a restart** a service with `AASTHA_DATABASE_URL` still knows all campaigns and its queue. Without it they are forgotten; the backend sends the ones that were waiting again, but not the finished ones.
- **Several instances** of the ML service are possible with one PostgreSQL database (not with SQLite on different computers, and not without a database). The request limit counts for each instance.
- **Who did what:** `GET /v1/audit?campaign_id=...` of the ML service lists every analysis, decision and erasure.

Without the module, `mlClient.analyzeCampaign(input)` still answers directly. It can take minutes for scanned documents, so never let a user wait for it.

## 3. Frontend

Copy these files to the same paths, and export `requestJson` in `frontend/src/lib/campaignApi.ts`:

- [`src/components/verifier/MlAnalysisPanel.tsx`](../frontend/src/components/verifier/MlAnalysisPanel.tsx): the panel, English and Bangla
- [`src/lib/mlApi.ts`](../frontend/src/lib/mlApi.ts) and [`src/types/mlAnalysis.ts`](../frontend/src/types/mlAnalysis.ts)

Then put it into each card of the verifier page, between the documents and the note ([done here](../frontend/src/app/dashboard/verifier/page.tsx)):

```tsx
{token && (
  <MlAnalysisPanel campaignId={campaign.id} token={token}
    titleOf={(id) => allList.find((c) => c.id === id)?.title} />
)}
```

It shows the level, the reasons, linked appeals, and asks the verifier "What did you find out?". Approving and rejecting work with or without it.

| `risk_level` | Meaning for the verifier |
|---|---|
| `low_concern` | Nothing suspicious found. Still check the documents. |
| `review_required` | Something is unclear. Read the signals. |
| `high_concern` | Strong contradictions or a suspicious link. Look at it first. |

| Signal or relation | Meaning |
|---|---|
| `HOSPITAL_MISMATCH`, `PATIENT_NAME_MISMATCH`, `DIAGNOSIS_MISMATCH` | The campaign and its document disagree |
| `AMOUNT_EXCEEDS_EVIDENCE` | More money is asked for than the documents show |
| `NO_EVIDENCE`, `NOTHING_FOUND_IN_DOCS` | No document, or none in which something was found. Never `low_concern` |
| `NO_COST_DOCUMENT` | No document with a cost. **The level can still be `low_concern`**, so show this signal clearly |
| `DOC_EDITED` | The file says that a program such as Photoshop saved it. No proof: compare it with the original. A missing signal proves nothing either |
| `DOC_UNREADABLE`, `PHOTO_UNREADABLE` | A file could not be read |
| `DOC_PARTLY_READ` | Only the first pages of a long PDF were checked |
| `COPIED_APPEAL` | Nearly the same words as another campaign, but another payment number or patient |
| `document_reuse` | The same document was used for another patient |
| `payment_shared` | One payment number for different patients |
| `payment_redirect` | The same patient, but another payment number: possibly a copied appeal |
| `similar_text` | The same words as the other campaign |
| `same_case_consistent` | The same patient again, without contradiction. Usually harmless |

## 4. Examples

[`examples/`](examples/) has real requests and answers of the service: an honest campaign, false claims, a copied appeal with another payment number, a shared payment number, a damaged PDF, a campaign without documents, a background job, and a decision with the quality report. The exact description of all endpoints is [`api-contracts/openapi-live.json`](api-contracts/openapi-live.json), written by the running service.

| Endpoint | Use |
|---|---|
| `POST /v1/jobs` | A campaign of the platform, analyzed in the background. Is remembered |
| `GET /v1/jobs?id=...&id=...` | State and result of up to 50 jobs |
| `POST /v1/cases/{campaign_id}/decision` | What the verifier found out |
| `GET /v1/quality` | How often the verifiers agreed, and alarms |
| `GET /v1/decisions` | All decisions with the inputs of the scorer, without IDs and names, for training later |
| `POST /v1/analyze/campaign` | A campaign of the platform, answered directly. Is remembered |
| `POST /v1/analyze/external-post` | A Facebook post. Is compared, not remembered |
| `POST /v1/documents/extract` | Name, hospital, amount of one document |
| `POST /v1/documents/handwriting` | A handwritten prescription (needs the extra models) |
| `GET /v1/cases/{campaign_id}/graph` | Links around a campaign, for a drawing |
| `DELETE /v1/cases/{campaign_id}` | Forget a campaign |
| `GET /v1/audit` | Who analyzed or erased which campaign |

**Do not build on `/v2/*`, `openapi-v0.2.0.yaml`, the Postman collection, `backend/spring-boot-gateway/` or `frontend/web-portal/`.** They describe requests that the service does not understand. Until version 0.3.0 a whole campaign sent to `/v2/triage/monce-tri` was answered with `AUTO_APPROVE` without being read; now it is refused with 422.

## 5. How good is it?

Measured on 10,000 generated campaigns, because no labelled Bangladeshi fraud data exists. **Its quality on real appeals is unknown.**

- At 5% false alarms it finds 66.8% of the faulty campaigns (the scorer of version 0.2: 38.1%).
- Links between campaigns: macro F1 0.902 (hand-written rules: 0.821).
- The score is not the probability of fraud.

Two ways to find out about real ones:

- **While the website is used:** every decision of a verifier counts. `GET /v1/quality` shows faults found and missed, false alarms and signals that were marked as wrong, with their uncertainty. Its `alarms` say when the share of `high_concern` jumps, documents stop being readable, or faulty campaigns had `low_concern`. The verifiers know the answer of the service, so the numbers are a little too good.
- **Before:** the [test on real appeals](../ml/pilot/README.md), where two people judge without knowing the answer.
