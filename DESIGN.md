---
name: Veridion
description: Real-time identity-risk screening for remote onboarding; a guarded night-print ritual for applicants and a cool, quiet console for reviewers.
colors:
  night-ink: "#0a0f12"
  night-plane: "#111a1e"
  night-line: "#22313a"
  night-line-soft: "#1a262c"
  night-line-strong: "#33454e"
  night-text: "#eef3f1"
  night-text-2: "#c4cfcb"
  night-muted: "#94a29e"
  jade: "#38cc9c"
  jade-hover: "#5fdcb2"
  jade-ink: "#03150e"
  jade-fill: "#1f9f78"
  jade-fill-top: "#2fc193"
  jade-link: "#7fe3c0"
  jade-tint: "rgba(67, 217, 168, 0.12)"
  thread-teal: "#49b8e6"
  night-retry: "#a8bcff"
  night-review: "#f3bd73"
  night-reject: "#ff8f80"
  console-page: "#f3f5f5"
  console-panel: "#ffffff"
  console-ink: "#121719"
  console-ink-2: "#47514f"
  console-muted: "#5a6563"
  console-line: "#dfe4e4"
  console-line-soft: "#ebefef"
  console-control-line: "#cdd5d4"
  indigo: "#2f3fd0"
  indigo-hover: "#1f2b9e"
  indigo-tint: "#eceffd"
  reject: "#c4291c"
  reject-tint: "#fbe9e7"
  review: "#a35400"
  review-tint: "#fdf0e1"
  pass: "#1d7a46"
  pass-tint: "#e6f3ec"
typography:
  display:
    fontFamily: "Geist, system-ui, -apple-system, Segoe UI, Roboto, Noto Sans, sans-serif"
    fontSize: "clamp(26px, 7.4vw, 32px)"
    fontWeight: 600
    lineHeight: 1.14
    letterSpacing: "-0.03em"
  stage-headline:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "clamp(23px, 6.4vw, 28px)"
    fontWeight: 600
    lineHeight: 1.2
    letterSpacing: "-0.025em"
  headline:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "28px"
    fontWeight: 600
    lineHeight: 1.15
    letterSpacing: "-0.028em"
  title:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "17px"
    fontWeight: 600
    lineHeight: 1.3
    letterSpacing: "-0.012em"
  body:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "15px"
    fontWeight: 400
    lineHeight: 1.5
  body-applicant:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "16px"
    fontWeight: 400
    lineHeight: 1.5
  label:
    fontFamily: "Geist, system-ui, sans-serif"
    fontSize: "12.5px"
    fontWeight: 500
    lineHeight: 1.35
  numeral:
    fontFamily: "Geist Mono, ui-monospace, SFMono-Regular, Menlo, Consolas, monospace"
    fontSize: "15.5px"
    fontWeight: 400
    letterSpacing: "0.02em"
    fontFeature: "tnum"
  indic:
    fontFamily: "Noto Sans Devanagari, Noto Sans Tamil, Nirmala UI, Latha, Mangal, sans-serif"
    fontSize: "clamp(24px, 6.8vw, 30px)"
    fontWeight: 600
    lineHeight: 1.5
    letterSpacing: "0em"
rounded:
  thread: "2px"
  control: "9px"
  field-night: "12px"
  panel: "14px"
  tile: "16px"
  plate: "18px"
  pill: "999px"
spacing:
  xs: "6px"
  sm: "10px"
  md: "16px"
  lg: "20px"
  xl: "24px"
  form: "28px"
  gutter: "max(3vw, 16px)"
components:
  button-accent:
    backgroundColor: "{colors.jade}"
    textColor: "{colors.jade-ink}"
    rounded: "{rounded.field-night}"
    height: "44px"
    padding: "0 18px"
  button-accent-big:
    backgroundColor: "{colors.jade}"
    textColor: "{colors.jade-ink}"
    rounded: "{rounded.panel}"
    height: "54px"
    padding: "0 22px"
  button-accent-hover:
    backgroundColor: "{colors.jade-hover}"
    textColor: "{colors.jade-ink}"
  button-accent-disabled:
    backgroundColor: "{colors.night-line-soft}"
    textColor: "{colors.night-muted}"
  button-night-ghost:
    backgroundColor: "transparent"
    textColor: "{colors.night-text}"
    rounded: "{rounded.field-night}"
    height: "44px"
  button-console-primary:
    backgroundColor: "{colors.console-ink}"
    textColor: "{colors.console-panel}"
    rounded: "{rounded.control}"
    height: "44px"
    padding: "0 18px"
  button-console-indigo:
    backgroundColor: "{colors.indigo}"
    textColor: "{colors.console-panel}"
    rounded: "{rounded.control}"
    height: "44px"
    padding: "0 18px"
  button-console-indigo-hover:
    backgroundColor: "{colors.indigo-hover}"
  button-console-default:
    backgroundColor: "{colors.console-panel}"
    textColor: "{colors.console-ink}"
    rounded: "{rounded.control}"
    height: "44px"
    padding: "0 18px"
  button-console-reject:
    backgroundColor: "{colors.reject}"
    textColor: "{colors.console-panel}"
    rounded: "{rounded.control}"
    height: "44px"
  input-night:
    backgroundColor: "{colors.night-plane}"
    textColor: "{colors.night-text}"
    rounded: "{rounded.field-night}"
    height: "52px"
    padding: "0 14px"
  input-console:
    backgroundColor: "{colors.console-panel}"
    textColor: "{colors.console-ink}"
    rounded: "{rounded.control}"
    height: "44px"
    padding: "0 12px"
  chip-language:
    backgroundColor: "transparent"
    textColor: "{colors.night-text-2}"
    rounded: "{rounded.pill}"
    height: "44px"
    padding: "0 16px"
  chip-language-selected:
    backgroundColor: "{colors.jade-tint}"
    textColor: "{colors.night-text}"
  card-console-panel:
    backgroundColor: "{colors.console-panel}"
    textColor: "{colors.console-ink}"
    rounded: "{rounded.panel}"
    padding: "20px"
  sample-tile:
    backgroundColor: "{colors.night-plane}"
    textColor: "{colors.night-text-2}"
    rounded: "{rounded.tile}"
    padding: "8px"
  pill-approve:
    backgroundColor: "{colors.pass-tint}"
    textColor: "{colors.pass}"
    rounded: "{rounded.pill}"
    padding: "3px 10px 3px 8px"
  pill-recapture:
    backgroundColor: "{colors.indigo-tint}"
    textColor: "{colors.indigo}"
    rounded: "{rounded.pill}"
    padding: "3px 10px 3px 8px"
  pill-live-call:
    backgroundColor: "{colors.review-tint}"
    textColor: "{colors.review}"
    rounded: "{rounded.pill}"
    padding: "3px 10px 3px 8px"
  pill-reject:
    backgroundColor: "{colors.reject-tint}"
    textColor: "{colors.reject}"
    rounded: "{rounded.pill}"
    padding: "3px 10px 3px 8px"
  nav-console:
    backgroundColor: "{colors.night-ink}"
    textColor: "{colors.night-text}"
    height: "60px"
---

# Design System: Veridion

## Overview

**Creative North Star: "Security Print at Night"**

Veridion has two surfaces that share one ink. Applicants walk through a security-printed banknote seen at night: a deep intaglio ground, fine guilloche line-work as the only texture, a single viridian security-thread accent, and a live check that works like a watermark window where the applicant's own face appears. Reviewers work in a light, cool-neutral console under a night-ink top bar, the same ink the applicants see, carrying the same jade mark for "where you are now".

The applicant world is calm, ceremonial and single-column (a 440px "phone" column even on desktop). Depth comes from layered flat planes and hairline borders, not blur or glass. The console is dense, quiet and functional: white panels on a pale grey-green page, soft ambient shadows, tabular numerals for every figure, and colour reserved for decisions.

One hard constraint shapes the whole applicant system: the live check floods the full screen with server-chosen colours, and nothing may tint or cover them. Everything on that stage is built from `currentColor` so it reads on any flash colour.

**Key Characteristics:**
- Two themes, one ink: applicant tokens are scoped to the night world; staff tokens live at the root.
- One accent per world: jade on the night ground; indigo only for functional links, focus and re-capture in the console.
- Guilloche rosettes are the only ornament, always masked, faint and decorative (`aria-hidden`).
- Progress is a windowed security thread: four segments, the current one striped and shifting jade to teal.
- Numbers are Geist Mono with tabular figures; references are set like banknote serials.
- Hindi and Tamil are first-class, with their own font stack and looser leading.

## Colors

A blue-black ink ground with one viridian thread for applicants; cool grey-green paper with indigo function and four decision hues for staff.

### Primary
- **Security-Thread Jade** (jade): the applicant world's single accent. Primary action fill (as a soft top-lit gradient), focus rings, selected language chip edge, selected sample edge, completed thread segments, field-valid tick, guilloche ink. In the console it appears only as the active-nav tint and the status dot.
- **Thread Teal** (thread-teal): appears only as the far end of the current thread segment's gradient. Nowhere else.
- **Jade Ink** (jade-ink): text on a jade fill.
- **Pale Jade Link** (jade-link): text links on the night ground.
- **Jade Tint** (jade-tint): selected-chip fill and the wash behind accent icons (upload, field tick, identity plate).

### Secondary
- **Console Indigo** (indigo, indigo-hover, indigo-tint): links, focus outlines, input focus ring and caret in the staff console, the blue functional button, and the re-capture decision pill. It never appears in the applicant world.

### Tertiary (decision hues)
- **Approve Green** (pass / pass-tint), **Live-Call Amber** (review / review-tint), **Reject Red** (reject / reject-tint): console decision pills and level text, always a hue on its own tint.
- **Night variants** (night-retry periwinkle, night-review amber, night-reject coral): the applicant result seal tone for re-capture, live call, and errors. The approve outcome uses jade.

### Neutral
- **Intaglio Ink** (night-ink): applicant page ground and the console top bar. A faint green-teal radial glow sits above it at the top of the applicant page.
- **Night Plane** (night-plane): fields, sample tiles and raised planes on the night ground.
- **Night Hairlines** (night-line, night-line-soft, night-line-strong): dividers, tile borders, control borders; the strong step marks inputs and ghost buttons.
- **Night Text ramp** (night-text, night-text-2, night-muted): headings and values, lead copy, hints and labels.
- **Console Paper** (console-page, console-panel): page and panel surfaces.
- **Console Ink ramp** (console-ink, console-ink-2, console-muted): text; console-ink also fills the primary staff button.
- **Console Lines** (console-line, console-line-soft, console-control-line): panel borders, table rows, control borders.

### Named Rules
**The One Thread Rule.** Each world has one accent. Jade owns the applicant world; teal exists only inside the current thread segment. Indigo owns function in the console and never crosses into the applicant flow.

**The Untinted Flash Rule.** During the flash stage the server's colour owns the full screen. No overlay, gradient, rosette or tinted surface may sit on it; every on-stage element (thread, rail, chips, buttons, digit box, oval border) is drawn in `currentColor`, and decoration is removed, not hidden behind opacity.

## Typography

**Display Font:** Geist (with system-ui fallback)
**Body Font:** Geist
**Label/Mono Font:** Geist Mono (with ui-monospace fallback)
**Indic:** Noto Sans Devanagari / Noto Sans Tamil

**Character:** A clean, tight-tracked grotesk carries both worlds; the mono is reserved for figures, so numbers read like printed serials and line up in tables.

### Hierarchy
- **Display** (600, clamp 26-32px, 1.14, -0.03em): the applicant step heading.
- **Stage Headline** (600, clamp 23-28px, 1.2): the live-check instruction, max 22ch, centred.
- **Headline** (600, 28px, 1.15): console page titles (24px on the staff sign-in card).
- **Title** (600, 17px, 1.3): console panel headings; applicant section titles run 16px.
- **Body** (400, 15px, 1.5): console text, page subtitles capped at 75ch. Applicant body and lead copy run 16px, lead capped at 40ch.
- **Label** (500, 12.5-14px): table headers, thread label, stage rail, field labels (14px on the night ground).
- **Numeral** (Geist Mono, tabular): Aadhaar/PAN/phone fields, scores, timings, references. The result reference is a **serial**: 18px, +0.04em, each character a step larger (up to 1.42x) like a banknote serial number, with the plain value given to screen readers.
- **Indic** (Noto Sans, line-height 1.5-1.55, no negative tracking): Hindi/Tamil stage headings and spoken digit words, sized a step larger than Latin.

### Named Rules
**The Figures-in-Mono Rule.** Every number a person reads or compares is Geist Mono with tabular figures. Prose stays in Geist.

**The No-Tracking-on-Indic Rule.** Negative letter-spacing is Latin-only; Devanagari and Tamil get zero tracking and taller leading.

## Layout

The applicant flow is a single centred column (max 440px) on both phone and desktop, with a slim top bar, the four-segment thread, a heading, the fields, and a full-width primary action at the end. Form groups are spaced 28px apart, fields 18px apart. Step actions pair a fixed-width back button with a growing primary button. During the live check the stage takes the full viewport (`position: fixed`, safe-area padding) and its regions never shift between stages: progress row (min 44px), oval window, prompt (min 96px), actions pinned to the bottom.

The console uses a 1440px max container with a fluid gutter (max(3vw, 16px)), 20px gaps between panels, and a split layout: a main column (basis 640px) and a side column (basis 360px) that wrap to one column. Two-column field grids collapse below 720px.

Touch targets are 44px minimum everywhere; applicant inputs are 52px and the big action 54px.

## Elevation & Depth

The night world is flat and layered: depth comes from plane steps (ink to plane), hairline borders, and a single inset top highlight that suggests light from above. Real shadows appear only under the primary jade action (a soft jade glow), under the face oval, and under the result mark. The console uses two soft ambient shadows: a low one on every panel and a deeper one on the staff sign-in card.

### Shadow Vocabulary
- **Panel rest** (`0 1px 2px rgba(10,15,18,0.04), 0 3px 10px -6px rgba(10,15,18,0.1)`): every console panel.
- **Card lift** (`0 2px 4px rgba(10,15,18,0.04), 0 12px 32px -14px rgba(10,15,18,0.18)`): the staff sign-in card.
- **Top-lit hairline** (`inset 0 1px 0 rgba(255,255,255,0.03)`): night inputs.
- **Jade glow** (`inset 0 1px 0 rgba(255,255,255,0.35), 0 10px 24px -12px rgba(31,159,120,0.7)`): the jade primary action only.
- **Window drop** (`0 28px 60px -24px rgba(0,0,0,0.85)`): the face oval, removed during flash.

### Named Rules
**The No-Glass Rule.** No backdrop blur or frosted panels in either world. Depth is planes and hairlines.

## Shapes

Gently rounded, never pillowy. Console controls are 9px, panels 14px. On the night ground controls soften to 12px, the big action and the oval window frame 14px, sample tiles 16px, upload and identity plates 18px. Chips and decision pills are full pills. The face window is a true ellipse (4:5). Thread segments are 4px bars with 2px ends; the current segment is 6px tall and cut into a 9px-on, 3px-off stripe like a windowed thread. Guilloche rosettes are two families of rotated ellipses at 0.7px non-scaling stroke, masked to a soft radial fade.

## Components

### Buttons
- **Shape:** 9px in the console, 12px on the night ground, 14px for big actions.
- **Applicant primary (jade):** a top-lit deep-viridian gradient fill (jade-fill-top to jade-fill) with jade-ink text at weight 600, a white inset top highlight and a jade glow; big variant 54px tall, full-width at the end of each step. Hover lifts to a lighter jade. Disabled turns into a flat dark plane with muted text, never a faded jade.
- **Night ghost:** transparent with the strong hairline; hover adds a 5% white wash.
- **Stage ghost:** transparent, `currentColor` text, border at 38% `currentColor`, 50px tall; no hover wash during flash.
- **Console primary:** ink fill, white text. **Console indigo:** functional actions such as re-capture. **Console reject:** red fill. **Console default:** white with the control line.
- **Focus:** 2px outline offset 2px in the world's accent (indigo in the console, jade on the night ground, `currentColor` on the stage).
- **Active:** 1px press-down.

### Chips
- **Language chips:** full pills, 44px tall, Indic labels in their own font. Selection follows the Check-and-Edge rule everywhere: a check glyph plus a jade edge on a 12% jade tint. During flash the selected chip keeps its check but becomes a 2px `currentColor` border with no fill.
- **Decision pills (console):** 12.5px semibold, a 6px dot in the hue, hue text on its own tint.

### Cards / Containers
- **Console panel:** white, 1px line border, 14px radius, 20px padding, panel-rest shadow.
- **Sample tiles:** night plane, 16px radius, 8px padding, 16:10 image. Selection follows the selection grammar below.
- **Plates (upload, demo identity):** 18px radius, 18px padding; the upload plate is dashed until a file is attached, then solid.

### Inputs / Fields
- **Night:** 52px, 12px radius, night plane fill, strong hairline, 16px text (numbers in mono 15.5px). Focus: jade border with a 3px 20% jade ring. Invalid: coral border and coral ring. A confirmed field shows a jade tick in a tinted circle at the right edge.
- **Console:** 44px, 9px radius, white, control-line border; focus is an indigo border with a 3px 14% indigo ring.

### Navigation
- **Console top bar:** night-ink bar, 60px min height, white brand in 17px semibold with the five-colour flash mark. Nav links are 36px, 8px radius, muted grey-green; hover gets a 6% white wash; the active link is white text on a 14% jade tint. Status chip with a jade (online) or red (offline) dot.
- **Applicant top bar:** transparent over the ink ground, with a fainter bottom hairline.

### Security Thread (signature)
Four equal segments, 6px apart, with a label row below ("step n" and step name, separated by a 3px dot). Done segments are solid jade; the current one is the striped jade-to-teal thread; upcoming ones are the strong hairline. On the stage (mono mode) every segment is `currentColor` at 28% / 80% / 100% opacity.

### Live-Check Stage (signature)
A watermark window: the face oval (3px border, jade at 55% when the camera is live) inside a faint guilloche rosette, with an SVG progress ring that fills over the stage duration (ring hidden during flash, static under reduced motion). The stage rail labels the four sub-steps; during flash it is replaced by flash keys, small `currentColor` bars where the current key stretches to 34px (the chase light that always shows "now"). The spoken-digits box enlarges the numerals to 44px jade while speaking.

### Result Seal (signature)
A 140px guilloche rosette that turns into place behind a 68px mark ringed in the outcome tone (jade approve, periwinkle re-capture, amber live call), followed by a "what happens next" hairline list with tone-coloured icons and the serial reference.

### Selection grammar
**The Check-and-Edge Rule.** Anything selectable on the night ground shows selection the same way: a jade edge (1px border plus 1px inset) and, on tiles, a jade check badge that pops in at the top right. No other selection treatment.

## Do's and Don'ts

### Do:
- **Do** scope applicant tokens to the night world and keep staff tokens at the root; the same component names restyle under the night scope.
- **Do** draw every on-stage element in `currentColor` and remove rosettes, rings and shadows during the flash stage.
- **Do** set every figure in Geist Mono with tabular numerals, and set references as serials.
- **Do** keep guilloche faint (7.5% as a backdrop, 14% behind the face window, 50-55% inside seals), masked to a radial fade and `aria-hidden`.
- **Do** keep 44px minimum targets and inline 2px-stroke icons on a 24 grid.
- **Do** honour reduced motion: rings, seal turns, pop-ins and ticks go static.

### Don't:
- **Don't** add a second accent to the applicant world, or use teal anywhere but the current thread segment.
- **Don't** use indigo in the applicant flow or jade as a console button fill.
- **Don't** tint, overlay or gradient the flash screen, or leave decoration on it.
- **Don't** use backdrop blur or glass panels.
- **Don't** apply negative tracking to Devanagari or Tamil.
- **Don't** show selection with anything other than the jade check-and-edge.


## Applicant flow (v2, 2026-11-28)

Welcome (greeting by first name, what you need, language, DPDP consent) then four numbered steps: Scan your Aadhaar (card-frame camera, upload fallback, demo cards behind one quiet link), Confirm details (read from the card, Aadhaar and PAN typed by the applicant), Selfie and live check, Result (status line Submitted, Reviewing, Done, plus a serial reference). Every numbered step except Result has a Back pill beside the step label. Demo-only tools never sit on the main path.
