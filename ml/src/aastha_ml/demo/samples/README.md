# AASTHA test files

Upload these in the demo (`/demo`) or send them to the API (`/docs`). Each line says what the service should return.
Bills are rendered (synthetic) cost estimates; handwriting images are real test-set images the models never saw in training.

## 1. Read a document (OCR) tab: `bills/`
| file | expected hospital | expected amount (BDT) | patient |
|---|---|---|---|
| bills/bill_en_clean.jpg | National Institute of Kidney Diseases and Urology | 510,000 | Ayesha Mondal |
| bills/bill_en_scan.jpg | Sher-e-Bangla Medical College Hospital | 760,000 | Anik Sheikh |
| bills/bill_en_photo.jpg | Square Hospital | 475,000 | Nusrat Begum |
| bills/bill_bn_clean.jpg | Bangladesh Specialized Hospital | 265,000 | সাব্বির আলী |
| bills/bill_bn_scan.jpg | Shaheed Suhrawardy Medical College Hospital | 345,000 | সুমাইয়া শেখ |
| bills/bill_bn_photo.jpg | Mymensingh Medical College Hospital | 240,000 | জান্নাত উদ্দিন |

## 2. Handwritten prescription tab: `handwriting/`
Mode **medicine** for `medicine_*.png` (the file name is the right answer), mode **word** for `word_*.jpg`.

| file | mode | expected | last check |
|---|---|---|---|
| handwriting/medicine_Baclon.png | medicine | Baclon (Baclofen) | top-1 ✔ |
| handwriting/medicine_Provair.png | medicine | Provair (Montelukast Sodium) | top-1 ✔ |
| handwriting/medicine_Sergel.png | medicine | Sergel (Esomeprazole) | top-1 ✘ (Maxpro), in top-5 |
| handwriting/medicine_Maxima.png | medicine | Maxima (Esomeprazole) | top-1 ✔ |
| handwriting/medicine_Romycin.png | medicine | Romycin (Azithromycin Dihydrate (Ophthalmic)) | top-1 ✔ |
| handwriting/medicine_Metro.png | medicine | Metro (Metronidazole) | top-1 ✔ |
| handwriting/medicine_Telfast.png | medicine | Telfast (Fexofenadine Hydrochloride) | top-1 ✔ |
| handwriting/medicine_Napa.png | medicine | Napa (Paracetamol) | top-1 ✔ |
| handwriting/word_algin.jpg | word | algin | read 'Alrin' |
| handwriting/word_Klobid.jpg | word | Klobid | read 'Klobid' |
| handwriting/word_Tryptin.jpg | word | Tryptin | read 'Tryptin' |
| handwriting/word_Flugal.jpg | word | Flugal | read 'Flugal' |
| handwriting/word_Methicap.jpg | word | Methicap | read 'Methicap' |
| handwriting/word_Clonapex.jpg | word | Clonapex | read 'Clonapex' |

## 3. Analyze a campaign tab: appeal + bill
Paste the appeal text, the bKash/Nagad number, upload the bill, press Analyze.

### consistent appeal (expect Low)
- Bill: `bills/bill_en_clean.jpg`  ·  Number: `01712345678`
- Appeal text:

  > My father Ayesha Mondal is admitted at National Institute of Kidney Diseases and Urology for liver cirrhosis treatment. The hospital estimate is Tk 5,10,000. Please help us. bKash 01712345678

- Expected: Low risk, no warning signals
- Last check: **low_concern** (score 0.0), signals none

### inflated amount (expect High)
- Bill: `bills/bill_bn_scan.jpg`  ·  Number: `01898765432`
- Appeal text:

  > আমার ভাই সুমাইয়া শেখ ব্রেইন টিউমার অপারেশন এর জন্য হাসপাতালে ভর্তি। চিকিৎসায় মোট 10,35,000 টাকা লাগবে। দয়া করে সাহায্য করুন। বিকাশ 01898765432

- Expected: AMOUNT_EXCEEDS_EVIDENCE: appeal asks ~3x what the bill shows
- Last check: **high_concern** (score 0.8), signals ['AMOUNT_EXCEEDS_EVIDENCE']

### wrong hospital (expect Review/High)
- Bill: `bills/bill_en_photo.jpg`  ·  Number: `01555000111`
- Appeal text:

  > amar maa Nusrat Begum ke National Institute of Kidney Diseases and Urology e vorti kora hoyeche, heart bypass surgery lagbe. Total Tk 4,75,000 dorkar. Nagad 01555000111

- Expected: HOSPITAL_MISMATCH: appeal says National Institute of Kidney Diseases and Urology, bill says Square Hospital
- Last check: **high_concern** (score 0.7), signals ['HOSPITAL_MISMATCH']

Last check = running every file through the service code (`ml/scripts/check_test_pack.py`).