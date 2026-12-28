# Test on real appeals

The models learned from generated campaigns only. This kit measures how good the service is on real ones: 50 to 100 appeals, judged by two people who do not see its answers. You need Python 3.10 or later, Docker, and nothing else.

**First ask:** your supervisor or ethics board whether the study is allowed, and the people behind the appeals for permission to use text and documents. Real appeals contain health data. Everything stays in `work/` on one computer; Git ignores that folder.

| Step | Who | What |
|---|---|---|
| 1. `python pilot.py template` | You | Creates `work/appeals.csv` and `work/files/` |
| 2. Fill in the table | You | One line for each appeal, documents into `files/`. Take at least 30 genuine and 30 faulty ones if you can. `other_names`: every other name in the text, separated by commas |
| 3. `python pilot.py score` | You | Asks the service. The answers go to `work/private/`; nobody opens them yet |
| 4. `python pilot.py sheets` | You | Writes one sheet for each reviewer. **Read them first:** names you did not list are still there |
| 5. Judge | Two reviewers, separately | Column `verdict`: `genuine`, `faulty` or `unsure`; column `reason`. Check with the hospital where possible |
| 6. `python pilot.py report` | You | Writes `disagreements.csv` if they differ |
| 7. Settle | Both together | Column `agreed` |
| 8. `python pilot.py report` | You | Writes `report.md`: agreement of the reviewers, faults found and missed, false alarms, each with its uncertainty |

For step 3 start a fresh service without a database:

```bash
docker run --rm -p 8000:8000 -e AASTHA_HMAC_KEY=only-for-this-test ghcr.io/smalakar-is-here/aastha-ml:0.6.0
```

- `documents` looks like `estimate.jpg:cost_estimate; report.pdf:diagnostic_report`. Kinds: `cost_estimate`, `diagnostic_report`, `prescription`, `invoice`, `id_document`, `other`.
- The documents themselves are not hidden. Show them to the reviewers on your computer (`private/documents.csv` says which file is which) and do not send them.
- The two people should not be the ones who built the service. A verdict means: is this appeal true? It does not mean: would I donate?
- Do not change the service because of these appeals and then report the same appeals as a test.
- Delete `work/` when the study is over. `report.md` contains no names and no text.
