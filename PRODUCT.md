# Product

<!-- impeccable:product-schema 1 -->

> Interview was skipped by the user ("continue"); facts below come from the hackathon brief and the agreed build plan. Items marked (inferred) are not yet confirmed.

## Platform

web

## Stack
React (Vite) frontend, Python FastAPI backend: set by the hackathon track ("Selected Stack: react.js, python").

## Users
- Primary (inferred): bank onboarding reviewers and fraud analysts who do the RBI-mandated concurrent audit of video-KYC sessions, working through a queue at a desk for long stretches.
- Secondary: applicants opening a bank account, loan, wallet or SIM remotely, often on low-end Android phones in variable light, across India.
- Evaluators: Hexaware hackathon judges (Track 2).

## Product Purpose
Veridion screens every remote onboarding session in real time, fuses liveness, deepfake/replay, document, device/velocity and link-analysis signals into one calibrated identity-risk score, and routes each session to approve, re-capture, live agent call, or reject, with an explainable, audit-ready report and a reviewer queue. Success: fraud caught at onboarding while genuine users are not over-rejected.

## Positioning
Veridion checks the face and the camera behind it. Its signature check, flash-response timing, flashes a random colour sequence on the applicant's screen and times how the skin reflects it: live face-swaps lag, replays never respond. It runs on-prem with Gemma, so no customer data leaves the bank.

## Operating Context
RBI V-CIP (video KYC) rules: live session, liveness and spoof detection, randomised questions, concurrent audit by a second official before activation, recorded sessions. DPDP Act 2023 data minimisation. Mule-account rings reuse devices, phones and document templates across applications.

## Capabilities and Constraints
- Minimum demo scope: deepfake/replay score; document tampering and cross-check with typed details; combined risk score with decision and driving signals; reviewer queue with side-by-side evidence and approve/reject.
- Bonus: randomised challenge agent; ring graph of linked applications.
- Gemma explains and coordinates; it never decides whether a face is fake. Detection = dedicated models; score = XGBoost + SHAP, calibrated.
- Lab hardware: CPU-only Xeon, 16 GB RAM, no GPU.

## Brand Commitments
Name: Veridion (renamed from KAVACH ID, 2026-11-27).

## Evidence on Hand
No real applicant data. All screens use sample/specimen data, labelled as such. Performance numbers must come from the team's own ~150-clip attack set; none are measured yet, so none may be presented as results.

## Product Principles
1. Friction for fraudsters, not for customers: uncertain capture becomes re-capture, not reject.
2. Many weak signals, shown openly: no single model decides.
3. Every decision carries its evidence and its reason, ready for an auditor.
4. Customer data stays inside the bank.

## Accessibility & Inclusion (inferred)
Applicant flow must work on low-end phones, in poor light, and in Indian languages (Hindi, Tamil prompts). Reviewer UI meets WCAG AA contrast.
