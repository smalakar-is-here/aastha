"""Gradio demo for the Aastha ML service (for the team, supervisors and the SE Lab presentation).

Run standalone:   python -m aastha_ml.demo.app            (http://localhost:7860)
Or mounted in the API at /demo when AASTHA_DEMO=1 (see api/app.py).

The demo keeps its own in-memory case registry, pre-loaded with synthetic past campaigns, so that
cross-case linking (document reuse, shared payment numbers, re-posts) can be shown without real data.
"""
from __future__ import annotations

import base64
import io
import json
import os
import shutil
import tempfile
from pathlib import Path

# no usage analytics/telemetry: privacy, and the call hangs behind the university firewall
os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")
os.environ.setdefault("HF_HUB_DISABLE_TELEMETRY", "1")
import gradio as gr  # noqa: E402
from PIL import Image

from ..common.schemas import CampaignIn, DocumentIn
from ..document_ai import handwriting, ocr
from ..document_ai.extract import extract_fields
from ..pipeline import MODEL_VERSIONS, Analyzer
from ..synth.generator import Generator

LEVEL_STYLE = {
    "low_concern": ("#1b7f3b", "Low concern", "কম ঝুঁকি"),
    "review_required": ("#b26a00", "Review required", "পর্যালোচনা প্রয়োজন"),
    "high_concern": ("#b3261e", "High concern", "উচ্চ ঝুঁকি"),
}
N_HISTORY = int(os.environ.get("AASTHA_DEMO_HISTORY", 40))


def _build_demo_state() -> tuple[Analyzer, dict]:
    """Registry pre-loaded with synthetic history + held-out example campaigns to analyze."""
    camps = Generator(seed=11).dataset(N_HISTORY + 30)
    an = Analyzer()
    for c in camps[:N_HISTORY]:
        an.analyze(CampaignIn(**c.to_api()), register=True)
    examples = {}
    history = {c.campaign_id for c in camps[:N_HISTORY]}
    for c in camps[N_HISTORY:]:
        if not set(c.linked_to) <= history:  # its linked campaign is not in the registry: nothing to link to
            continue
        tag = ", ".join(c.faults) if c.faults else (c.link_type or "clean")
        examples[f"{c.campaign_id} [{c.language}] - {tag}"] = c
    return an, examples


ANALYZER, EXAMPLES = _build_demo_state()


def _b64(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="JPEG", quality=90)
    return base64.b64encode(buf.getvalue()).decode()


def _badge(level: str, score: float) -> str:
    color, en, bn = LEVEL_STYLE[level]
    return (f"<div style='padding:14px;border-radius:10px;background:{color};color:white;font-size:20px'>"
            f"<b>{en}</b> · {bn} &nbsp; <span style='opacity:.85'>risk {score:.2f}</span></div>"
            "<p style='font-size:12px;opacity:.7'>AI-assisted signals only. A human reviewer makes the final decision.</p>")


def analyze(text, payment, files, store, example_key):
    if not (text or "").strip():
        hint = ("<div style='padding:14px;border-radius:10px;background:#fff4e5;color:#7a4b00'>"
                "<b>Paste the appeal text first.</b> This tab compares an appeal (the campaign's story) with its bills: "
                "pick a test scenario below or a synthetic example above. To read a single bill or a handwritten "
                "medicine name, use the <i>Read a document</i> or <i>Handwritten prescription</i> tab.</div>")
        return hint, [], [], {}
    docs = []
    if example_key and example_key in EXAMPLES and not files:
        ex = EXAMPLES[example_key]
        # synthetic document images use a tiny bitmap font that OCR cannot read reliably, so examples
        # send their text (as a client with pre-extracted text would); the image is still used for reuse hashing
        docs = [DocumentIn(doc_id=d.doc_id, doc_type=d.doc_type, image_b64=d.image_b64, text=d.text)
                for d in ex.documents]
    for i, f in enumerate(files or []):
        docs.append(DocumentIn(doc_id=f"upload{i + 1}", doc_type="other", image_b64=_b64(Image.open(f))))
    cid = f"demo-{len(ANALYZER.registry.cases) + 1}"
    res = ANALYZER.analyze(CampaignIn(campaign_id=cid, source="aastha", text=text, payment_number=payment or None,
                                      documents=docs), register=bool(store))
    signals = [[s.code, round(s.severity, 2), s.message_en, s.message_bn] for s in res.signals]
    matches = [[m.campaign_id, m.relation, round(m.score, 2), ", ".join(m.shared), "; ".join(m.reasons)]
               for m in res.case_matches]
    fields = {"appeal": res.claim_fields.model_dump(exclude_none=True),
              "documents": [{"doc_id": d.doc_id, **d.fields.model_dump(exclude_none=True),
                             "ocr_confidence": d.ocr_confidence} for d in res.documents]}
    return _badge(res.risk_level.value, res.risk_score), signals, matches, fields


def load_example(key):
    if not key:
        return "", "", [], {}
    ex = EXAMPLES[key]
    imgs = [Image.open(io.BytesIO(base64.b64decode(d.image_b64))) for d in ex.documents]
    truth = {"injected_faults": ex.faults, "link_type": ex.link_type, "linked_to": ex.linked_to}
    return ex.text, ex.payment_number, imgs, truth


def read_document(img):
    if img is None:
        gr.Warning("Upload a bill / estimate photo first (or click a test bill below).")
        return "", {}, None
    if not ocr.ocr_available():
        raise gr.Error("OCR is disabled on this server (AASTHA_OCR_BACKEND=none).")
    text, conf = ocr.ocr_image(img)
    return text, extract_fields(text).model_dump(exclude_none=True), conf


def read_handwriting(img, mode):
    if img is None:
        gr.Warning("Upload a prescription photo or a word crop first (or click a test image below).")
        return "", [], []
    try:
        out = handwriting.read(img, mode)
    except RuntimeError as e:
        raise gr.Error(str(e)) from e
    meds = out.get("medicines") or out.get("medicine_candidates") or []
    table = [[m["name"], m.get("generic"), m["prob"]] for m in meds]
    words = [[w["text"], w.get("confidence"), w.get("lexicon_match")] for w in out.get("words", [])]
    if out.get("mode") == "word":
        words = [[out.get("text"), out.get("confidence"), out.get("lexicon_match")]]
    return out.get("text") or "", table, words


SAMPLES = Path(__file__).parent / "samples"
PACK = json.loads((SAMPLES / "manifest.json").read_text(encoding="utf-8")) if (SAMPLES / "manifest.json").exists() else None


def _pack_zip() -> str | None:
    if not PACK:
        return None
    base = Path(tempfile.gettempdir()) / "aastha_test_files"
    return shutil.make_archive(str(base), "zip", SAMPLES)


def build() -> gr.Blocks:
    with gr.Blocks(title="Aastha ML demo") as demo:
        gr.Markdown("## Aastha: AI-assisted campaign verification\n"
                    "Bangla / English / Banglish appeals, medical documents, cross-case linking. "
                    f"Models: `{MODEL_VERSIONS}`. Past cases in the demo registry: {len(ANALYZER.registry.cases)} (synthetic).")
        with gr.Tab("Analyze a campaign"):
            with gr.Row():
                with gr.Column():
                    ex = gr.Dropdown(list(EXAMPLES), value=None, label="Load a synthetic example (optional)",
                                     info="Pick one to fill the form, then press Analyze")
                    text = gr.Textbox(lines=6, label="Appeal text")
                    pay = gr.Textbox(label="bKash / Nagad number (hashed, never stored raw)")
                    files = gr.File(file_count="multiple", file_types=["image"], label="Document photos (bill, estimate, report)")
                    gallery = gr.Gallery(label="Example documents", height=220)
                    store = gr.Checkbox(label="Register this campaign (later campaigns are compared against it)")
                    btn = gr.Button("Analyze", variant="primary")
                    truth = gr.JSON(label="Ground truth for the synthetic example")
                with gr.Column():
                    badge = gr.HTML()
                    sig = gr.Dataframe(headers=["signal", "severity", "reason (EN)", "কারণ (BN)"], wrap=True, label="Signals")
                    mt = gr.Dataframe(headers=["campaign", "relation", "score", "shared facts", "why (SHAP)"], wrap=True,
                                      label="Linked campaigns")
                    fl = gr.JSON(label="Extracted fields")
            if PACK:
                gr.Examples([[sc["text"], sc["payment"], [str(SAMPLES / sc["bill"])]] for sc in PACK["scenarios"]],
                            [text, pay, files], label="Test scenarios: appeal + bill photo (click one, then Analyze). "
                            + " | ".join(sc["name"] for sc in PACK["scenarios"]))
            ex.change(load_example, ex, [text, pay, gallery, truth])
            btn.click(analyze, [text, pay, files, store, ex], [badge, sig, mt, fl])
        with gr.Tab("Read a document (OCR)"):
            with gr.Row():
                img = gr.Image(type="pil", label="Bill / estimate / report photo")
                with gr.Column():
                    out_text = gr.Textbox(lines=12, label="OCR text")
                    out_fields = gr.JSON(label="Fields")
                    out_conf = gr.Number(label="OCR confidence")
            gr.Button("Read", variant="primary").click(read_document, img, [out_text, out_fields, out_conf])
            if PACK:
                gr.Examples([str(SAMPLES / b["file"]) for b in PACK["bills"]], img,
                            label="Test bills (click one, then Read). Expected: " + "; ".join(
                                f"{Path(b['file']).stem}: {b['expected']['hospital']}, Tk {b['expected']['amount']:,}"
                                for b in PACK["bills"]))
        with gr.Tab("Handwritten prescription"):
            gr.Markdown("Fine-tuned on Bangladeshi doctors' handwriting: medicine-name classifier (78 brands, "
                        "test top-1 0.925) and TrOCR word reader (RxHandBD, CER 0.24). Readings are approximate; "
                        "a reviewer checks medicine names.")
            with gr.Row():
                himg = gr.Image(type="pil", label="Prescription page or one word crop")
                with gr.Column():
                    hmode = gr.Radio(["auto", "page", "word", "medicine"], value="auto", label="Mode")
                    htext = gr.Textbox(lines=4, label="Text read")
                    hmeds = gr.Dataframe(headers=["medicine (brand)", "generic", "probability"], label="Medicines")
                    hwords = gr.Dataframe(headers=["word", "confidence", "lexicon match"], label="Words")
            gr.Button("Read handwriting", variant="primary").click(read_handwriting, [himg, hmode], [htext, hmeds, hwords])
            if PACK:
                gr.Examples([[str(SAMPLES / x["file"]), x["mode"]] for x in PACK["medicine_crops"] + PACK["word_crops"]],
                            [himg, hmode], label="Real test-set handwriting (the file name is the right answer)")
        with gr.Tab("Test files"):
            gr.Markdown("Download these files to test the service yourself: upload them in the tabs above or send "
                        "them to the API at `/docs`. `README.md` inside the zip lists what each file should return.")
            if PACK:
                gr.File(value=_pack_zip(), label="aastha_test_files.zip", interactive=False)
                gr.Markdown((SAMPLES / "README.md").read_text(encoding="utf-8"))
    return demo


demo = build()

if __name__ == "__main__":
    demo.launch(server_name=os.environ.get("AASTHA_HOST", "0.0.0.0"), server_port=int(os.environ.get("PORT", 7860)))
