# Connecting the website to the ML service

For the backend and frontend of [mahmudul286/Aastha](https://github.com/mahmudul286/Aastha). Service version 0.5.0.

**Already connected to 0.3.0?** Requests and answers are the same. Set `aastha.ml.api-key`, copy the Java files again, and drop your own PDF conversion and the resending of campaigns after a restart. **From 0.4.0:** only the version changes; more campaigns are `review_required` now, for example every one without documents.

```
Next.js  ->  Spring Boot (:8080)  ->  ML service (:8000)
```

The browser never calls the ML service. Spring Boot sends the campaign, stores the answer, and shows it to the verifier.

## 1. Start the service

You need Docker. No clone and no login:

```bash
docker run -d --name aastha-ml -p 8000:8000 -e AASTHA_HMAC_KEY=choose-a-long-secret ghcr.io/smalakar-is-here/aastha-ml:0.5.0
```

Starting takes 1 to 3 minutes. Then open http://localhost:8000/docs (try every request there) or http://localhost:8000/demo.

This includes risk score, links between campaigns and reading of printed Bangla and English documents. Two more models (Bangla names in free text, handwritten prescriptions) are separate files of about 800 MB:

```bash
git lfs install
git clone https://github.com/smalakar-is-here/aastha.git && cd aastha
docker run -d --name aastha-ml -p 8000:8000 -v "$PWD/ml/models:/models:ro" -e AASTHA_HMAC_KEY=choose-a-long-secret ghcr.io/smalakar-is-here/aastha-ml:0.5.0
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

## 2. Backend

1. Copy the folder [`backend/src/main/java/com/aastha/backend/ml/`](../backend/src/main/java/com/aastha/backend/ml/) into your backend at the same path. It needs no new dependency.
2. Add under the existing `aastha:` in `application.yml`:

   ```yaml
   aastha:
     ml:
       base-url: ${ML_SERVICE_URL:http://localhost:8000}
       api-key: ${ML_SERVICE_API_KEY:}
       read-timeout-seconds: 120
   ```

3. Call it when the evidence of a campaign has been uploaded:

   ```java
   CampaignInput input = new CampaignInput(
           campaign.getId().toString(),
           MlModels.category(campaign.getCategory().name()),   // MEDICAL, DISASTER, EMERGENCY
           campaign.getTitle() + "\n" + campaign.getSummary(),
           campaign.getBeneficiaryName(),
           campaign.getInstitutionName(),
           campaign.getGoalAmountBdt().doubleValue(),
           bkashOrNagadNumber,                                 // or null
           List.of(DocumentInput.ofFile(doc.getId().toString(), doc.getDocumentType(), fileBytes)), // PNG, JPG, WebP, PDF
           null);                                              // Base64 photos of the appeal, or null

   Optional<AnalysisResult> result = mlClient.analyzeCampaign(input);
   ```

   The getters are examples; use the names of your `Campaign` entity.

4. Store `riskLevel`, `riskScore`, `signals` and `caseMatches` with the campaign, and return them only to the verifier and auditor.

### Rules

- **The answer is advice.** A verifier decides. Never approve or reject a campaign from `risk_level` alone.
- **Empty result:** the service was not reachable. Show "not analyzed" and leave the campaign in `PENDING_VERIFICATION`.
- **Run it in the background** (`@Async`). Reading a scanned page took 29 seconds for the first page on 2 CPU cores, so do not let the fundraiser wait for it.
- **PDF files are read** (since 0.4.0), the first 5 pages. A longer file gives the signal `DOC_PARTLY_READ`, a damaged or password-protected one `DOC_UNREADABLE`. Photos of the appeal must be pictures. Several long scans can take longer than the 120 seconds the client waits; raise `read-timeout-seconds` if that happens.
- **Send the payment number when there is one.** Two of the four kinds of links depend on it. `CreateCampaignPayload` has no such field yet.
- **Send the whole appeal** (title, summary and full story), so that the illness can be read and copies are recognised. An appeal with the same words as another one but a different payment number is never `low_concern` (since 0.4.0).
- **After a restart** a service with `AASTHA_DATABASE_URL` still knows all campaigns. Without it they are forgotten: send them again, oldest first. Sending the same `campaign_id` again is safe and replaces the old version.
- **503 means not saved.** The database was not reachable. The client returns an empty result; send the campaign again later.
- **Erasure:** when a campaign or account is deleted, call `mlClient.eraseCampaign(id)`.
- **Several instances** are possible with one PostgreSQL database (not with SQLite on different computers, and not without a database). The request limit counts for each instance.
- **Send the campaign again when its payment number is added or changed.** Copies with another number are only found when the number is known.
- **Who did what:** `GET /v1/audit?campaign_id=...` lists every analysis and erasure. Monitoring: `/health`, and `/metrics` for Prometheus (`Authorization: Bearer <API key>`).

## 3. Frontend

Copy [`frontend/mlAnalysis.ts`](frontend/mlAnalysis.ts) to `frontend/src/types/`. On the verifier page show, next to each pending campaign:

- `risk_level` as a badge, with `disclaimer` below it
- `signals`: `message_en` or `message_bn`, highest `severity` first (already sorted)
- `case_matches`: link to the other campaign, with `relation`

| `risk_level` | Meaning for the verifier |
|---|---|
| `low_concern` | Nothing suspicious found. Still check the documents. |
| `review_required` | Something is unclear. Read the signals. |
| `high_concern` | Strong contradictions or a suspicious link. Look at it first. |

| Signal or relation | Meaning |
|---|---|
| `HOSPITAL_MISMATCH`, `PATIENT_NAME_MISMATCH`, `DIAGNOSIS_MISMATCH` | The campaign and its document disagree |
| `AMOUNT_EXCEEDS_EVIDENCE` | More money is asked for than the documents show |
| `NO_EVIDENCE`, `NOTHING_FOUND_IN_DOCS` | No document, or none in which something was found. Never `low_concern` (since 0.5.0) |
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

[`examples/`](examples/) has real requests and answers of the service: an honest campaign, false claims, a copied appeal with another payment number, a shared payment number, a damaged PDF, and a campaign without documents. The exact description of all endpoints is [`api-contracts/openapi-live.json`](api-contracts/openapi-live.json), written by the running service.

| Endpoint | Use |
|---|---|
| `POST /v1/analyze/campaign` | A campaign of the platform. Is remembered |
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
