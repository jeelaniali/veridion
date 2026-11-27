---
version: 1
slug: "frontend-src-pages-applicant-jsx"
primary_target: "frontend/src/pages/Applicant.jsx"
related_targets: ["frontend/src/pages/Login.jsx","frontend/src/components/applicant"]
---

# Applicant video-KYC flow

Scope: /login (applicant), / (details, document, live check, result, case status). Mode: Experience (the applicant is inside a guided ritual; the camera moment is the work).
Audience: applicants opening an account on low-end Android phones across India, Hindi/Tamil/English. Job: finish KYC in a few minutes and feel safe doing it. Constraints: flash test floods the full screen with server colours, untinted; face centred (x 35-65%, y 30-70%); no logic changes in capture/telemetry; AA contrast, 44px targets, no blocking motion.
Decision substitution: run as a subagent on a brief that pins "premium, web3-like, dark rich ground, single accent, bank-trustworthy"; no user to answer the decision page, so the assigned grounded direction was built, translated into the pinned brief.

## Direction contract

THESIS: The KYC flow is a security-printed banknote seen at night: every screen is guarded paper, and the live check is the watermark window the applicant's own face appears in. Refuses the category default of a white form card with a blue button.

OWN-WORLD: Deep intaglio ink ground (blue-black, faint green), fine guilloche line-work as the only texture, one accent: viridian security-thread green, shifting toward teal only on the thread itself. Hairline borders lit from above, layered planes, no glass. Geist type, tabular Geist Mono for numbers.

STORY: The applicant sees a calm, bank-grade sequence, knows exactly which of four steps they are on, fills fields that confirm themselves, picks a document, then is staged for a live check that feels like a ceremony, and lands on an outcome that tells them what happens next.

FIRST VIEWPORT: Phone width: slim top bar, a windowed security-thread progress rail (four segments, label and step name), a large confident heading, then the first fields; primary action full-width jade at the end of the form. Desktop: same column centred on the ink ground with a guilloche rosette behind it.

FORM: Banknote security features (thread, watermark window, guilloche, serial numerals), candidate 4 of 7, seed:4b0d7b0a0646d957. Raises: axial symmetry and sequenced reveal for the live stage (from Versailles); depth by layered flat planes, not blur (papercut); a chase light that always shows "now" during the flash (step row); one strict selection grammar, check plus accent edge (one-bit desktop); fixed regions that never shift between stages (PC-98).

FINISH: unreviewed and undocumented is unfinished; this build ends with the finish review, the verdict, DESIGN.md, and every shipping raster carrying its provenance
