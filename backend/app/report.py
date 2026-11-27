"""A4 audit report (ReportLab) for one session: decision, score, signals, explanation, evidence hashes."""
from __future__ import annotations

import io
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app import risk
from app.util import iso_now

INK = colors.HexColor("#1b2430")
MUTED = colors.HexColor("#5b6675")
LINE = colors.HexColor("#d5dbe3")
DEC_COLOR = {"reject": colors.HexColor("#b3261e"), "live_call": colors.HexColor("#a15c00"),
             "recapture": colors.HexColor("#2f5aa8"), "approve": colors.HexColor("#1e7a43")}
DEC_LABEL = {"reject": "REJECT", "live_call": "LIVE AGENT CALL", "recapture": "RE-CAPTURE", "approve": "APPROVE"}


def _p(text, style):
    return Paragraph(escape(str(text if text is not None else "")), style)


def build_pdf(session: dict) -> bytes:
    r = session.get("result") or {}
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm,
                            bottomMargin=14 * mm, title=f"Veridion audit report {session['id']}", author="Veridion")
    ss = getSampleStyleSheet()
    body = ParagraphStyle("b", parent=ss["BodyText"], fontSize=9, leading=12, textColor=INK)
    small = ParagraphStyle("s", parent=body, fontSize=7.5, leading=9.5, textColor=MUTED)
    mono = ParagraphStyle("m", parent=small, fontName="Courier", fontSize=6.8, leading=8.5)
    h1 = ParagraphStyle("h1", parent=ss["Heading1"], fontSize=16, leading=19, textColor=INK, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontSize=11, leading=14, textColor=INK, spaceBefore=8, spaceAfter=4)
    cell = ParagraphStyle("c", parent=body, fontSize=8, leading=10)
    W = A4[0] - 32 * mm
    story = []

    rec = r.get("recommendation") or {}
    dec = rec.get("decision", "live_call")
    report_id = f"VR-{session['id']}-{iso_now()[:10].replace('-', '')}"
    story.append(_p("Veridion: video-KYC identity-risk audit report", h1))
    story.append(_p(f"Report {report_id} | Session {session['id']} | Created {session.get('created_at', '')} | "
                    f"Generated {iso_now()}" + (f" | Demo scenario: {session['scenario']}" if session.get("scenario") else ""), small))
    story.append(Spacer(1, 6))

    # Decision box
    iv = rec.get("interval") or [0, 0]
    final = session.get("decision") or r.get("decision")
    box = [[_p("System recommendation", small), _p("Risk score (calibrated)", small), _p("Interval (5th-95th)", small),
            _p("Confidence", small)],
           [Paragraph(f"<b>{DEC_LABEL.get(dec, dec)}</b>", ParagraphStyle("d", parent=body, fontSize=13, leading=16,
                                                                        textColor=DEC_COLOR.get(dec, INK))),
            Paragraph(f"<b>{rec.get('score', 0):.2f}</b>", ParagraphStyle("d2", parent=body, fontSize=13, leading=16)),
            _p(f"{iv[0]:.2f} - {iv[1]:.2f}", body), _p(f"{rec.get('confidence', 0):.2f}", body)],
           [_p(f"Reason: {rec.get('reason', '')}", cell), "", "", ""]]
    t = Table(box, colWidths=[W * .34, W * .24, W * .22, W * .20])
    t.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 1.2, DEC_COLOR.get(dec, INK)), ("SPAN", (0, 2), (-1, 2)),
                           ("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 4),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f4f6f9"))]))
    story.append(t)

    # Applicant
    a = r.get("applicant") or session.get("applicant") or {}
    story.append(_p("Applicant", h2))
    rows = [["Name", a.get("name", ""), "Product", a.get("product", session.get("product", ""))],
            ["Date of birth", a.get("dob", ""), "Aadhaar (masked)", a.get("aadhaar", "")],
            ["Phone", a.get("phone", ""), "Language", a.get("language", "")],
            ["Address", a.get("address", ""), "Status", session.get("status", "")]]
    t = Table([[_p(c, cell if i % 2 else small) for i, c in enumerate(row)] for row in rows],
              colWidths=[W * .14, W * .40, W * .16, W * .30])
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP")]))
    story.append(t)
    if r.get("cluster"):
        c = r["cluster"]
        story.append(Spacer(1, 3))
        story.append(_p(f"Linked cluster {c['id']}: {c['size']} applications, cluster risk {c['risk']:.2f}.", body))

    # Signals
    story.append(_p("Signals", h2))
    contrib = {c["feature"]: c["value"] for c in (r.get("contributions") or [])}
    hdr = ["ID", "Agent", "Finding", "Risk", "Conf.", "Effect on score", "Method"]
    data = [[_p(h, small) for h in hdr]]
    for s in r.get("signals") or []:
        eff = sum(contrib.get(f, 0.0) for f in (s.get("features") or {}))
        data.append([_p(s["id"], cell), _p(s["name"], cell),
                     _p(s["summary"] + (" [simulated]" if s.get("simulated") else ""), cell),
                     _p(f"{s['score']:.2f}", cell), _p(f"{s['confidence']:.2f}", cell),
                     _p(f"{eff:+.2f}" if abs(eff) >= 0.005 else "~0", cell), _p(s.get("method", ""), small)])
    t = Table(data, colWidths=[W * .05, W * .14, W * .31, W * .07, W * .07, W * .10, W * .26], repeatRows=1)
    t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                           ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#f4f6f9"))]))
    story.append(t)
    story.append(_p("Effect = probability points this signal's features added to (+) or removed from (-) the "
                    "score relative to the model's base rate, from exact TreeSHAP values.", small))

    # Explanation
    e = r.get("explanation") or {}
    story.append(_p("Explanation", h2))
    story.append(_p(e.get("text", ""), body))
    if e.get("counterfactual"):
        story.append(Spacer(1, 3))
        story.append(_p("Counterfactual: " + e["counterfactual"], body))
    story.append(_p(f"Source: {e.get('source', 'template')} (the explanation never decides; the policy table does)", small))

    # Evidence hashes
    story.append(_p("Evidence integrity (SHA-256)", h2))
    hs = r.get("evidence_hashes") or []
    if hs:
        t = Table([[_p(h["item"], cell), _p(h["sha256"], mono)] for h in hs], colWidths=[W * .25, W * .75])
        t.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -1), 0.3, LINE)]))
        story.append(t)
    else:
        story.append(_p("No raw media stored for this record (seeded or simulated session).", body))

    # Models
    story.append(_p("Models and methods", h2))
    mi = risk.MODEL_INFO
    story.append(_p(f"Risk fusion: {mi['name']}, {mi['trees']} trees, depth {mi['depth']}, monotone; "
                    f"{mi['calibration']}; interval from {mi['interval']}. {mi['note']}", body))
    story.append(_p("Signals marked [simulated] were computed on synthetic demo telemetry, not a live capture. "
                    "Detection is done by dedicated analysers; the language model only writes the explanation.", small))

    # Data handling
    story.append(_p("Data handling", h2))
    story.append(_p("Processed on-premises: no applicant data leaves the bank's environment (local models, local LLM). "
                    "Aadhaar is stored masked (last 4 digits only), in line with DPDP Act 2023 data minimisation. "
                    "Session record, evidence hashes and decision are retained for PMLA record-keeping and RBI V-CIP "
                    "concurrent audit. Specimen documents are labelled SPECIMEN and are not real identity documents.", body))

    # Sign-off
    story.append(_p("Reviewer sign-off (concurrent audit)", h2))
    if final:
        story.append(_p(f"Decision: {DEC_LABEL.get(final.get('decision'), final.get('decision'))} | Reviewer: "
                        f"{final.get('reviewer', '')} | At: {final.get('at', '')} | Signed: "
                        f"{'yes' if final.get('signed') else 'no'}", body))
        if final.get("note"):
            story.append(_p("Note: " + final["note"], body))
    else:
        story.append(_p("Pending: awaiting a second official's decision.", body))
        story.append(Spacer(1, 14))
        story.append(_p("Reviewer name: ______________________   Signature: ______________________   Date: __________", body))
    doc.build(story)
    return buf.getvalue()
