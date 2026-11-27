# Landing page design notes: "Engraved Identity"

Route `/` (public). Code: `src/pages/Landing.jsx`, `src/components/landing/*`, `src/motion.js`,
`src/landing.css`. The applicant flow moved to `/verify` (still behind applicant sign-in).

## Concept

Identity as security engraving. The hero is a banknote plate: a portrait made of fine
horizontal lines is scanned by a teal beam, lifts into relief, is measured with amber ticks and
sealed with a guilloche rosette. The same renderer turns the visitor's own camera into that
engraving ("Scan me", the Live Mirror). That runs only in the browser and is always labelled
**Demo scan**.

## Step 0: the plan, its critique and the revision

**Palette (first draft)**

| Name | Hex | Role |
|---|---|---|
| Paper mist | `#EEF2F3` | The plate and page ground |
| Intaglio ink | `#12202B` | Lines, type, primary button |
| Lagoon teal | `#0D6E7A` | Scan beam, focus ring, slider |
| Measure amber | `#B06C12` | Ticks and leaders (graphics only, never text) |
| Seal green | `#1F7A4A` | The verified state only (seal ring, stamp, Approved check) |
| Ink 2 | `#3C4B56` | Secondary text (8.3:1 on paper) |

**Type (first draft):** a display serif in the Didone style for banknote lettering, with the system UI sans for body text.

**Type scale:** 13 / 17 / 21 / clamp(28–44) / clamp(42–96) px. Micro 10 px for the plate caption.

**Motion language:** three easings and four durations, defined once in `motion.js` and mirrored as CSS variables.

- Easings:
  - `out` (expo.out): things arriving.
  - `move` (power2.inOut): the beam and the morphs.
  - `land` (back.out 1.2): the ink stamp and the line lift only.
- Durations: 120 ms tap, 320 ms UI, 700 ms reveal, 2200 ms sweep.

**Wireframes**

```
HERO (desktop)                                              SCENE 2 "What we look at" (pinned)
+--[hairline frame]-------------------------------------+   +--------------------------------------+
| ≋ Veridion        How it checks  Outcomes  Q  [Start] |   | What we look at   +----------------+ |
|                                       ___             |V  |  ● Face           | ≡≡≡ lines ≡≡≡  | |
| PROVE IT'S YOU.  ≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡ /   \ ≡≡ caption  |E  |  ○ ID             | morph: face -> | |
| IN ABOUT TWO     ≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡ | o o |-- Depth   |R  |  ○ Device         | ID -> phone    | |
| MINUTES.         ≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡ |  ^  |-- Blink   |I  |                   | (scroll-scrub) | |
| one plain sentence ≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡ | \_/ |-- Match   |D  |  captions step    +----------------+ |
| [Start verification] [Scan me]     ≡ \___/ ≡≡         |I  |  with progress                       |
| privacy note       ≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡≡ (seal)     |O  +--------------------------------------+
| Skip intro (Esc)                                      |N
+-------------------------------------------------------+
```

**Critique against the anti-generic rules, and what changed**

1. A Didone display on a pale ground is one step from the "cream and high-contrast serif"
   cliché. I replaced it with **Archivo (variable, width 112–125%)**, an expanded grotesque in
   the register of banknote denominations and ID-card headers. Body text is **Atkinson
   Hyperlegible**, designed for low vision, which suits applicants on small, dim phone screens.
   That gives two distinct faces, both self-hosted with fontsource.
2. The draft had an "Identity check" eyebrow above the headline, which the rules ban. It is now
   the plate's own caption beside the engraving ("Identity check · illustration"), like the
   microprint next to a banknote portrait.
3. The draft numbered the scroll scenes 01–04. The numbers carry no meaning, so I removed them.
4. In the draft the stamp read "Verified", which is fine on the synthetic portrait but becomes a
   real-sounding approval in the Live Mirror. In the demo the stamp, ring and callouts are
   replaced: "Demo scan", "Frames sent 0", "Frames stored 0", "Processed on: This device", and
   no percentage.
5. I considered three outcome cards in boxes and dropped them. The four outcomes form a strip
   separated by hairlines, each with its own engraved illustration, and no cards or shadows.

## Tokens (CSS variables on `.landing`)

- Colour:
  - `--l-paper`, `--l-paper-2`, `--l-ink`, `--l-ink-2`, `--l-ink-3`
  - `--l-teal`, `--l-amber`, `--l-seal`
  - `--l-hair`, `--l-hair-strong`
- Type: `--l-display`, `--l-text`, `--l-step--1` … `--l-step-3`, `--l-micro`.
- Motion: `--ease-out`, `--ease-move`, `--ease-land`, `--dur-tap`, `--dur-ui`, `--dur-reveal`,
  `--dur-sweep`. The same values in JS are `EASE`, `DUR`, `SPRING` and `INTRO` in `src/motion.js`.
- Depth comes from hairline inner borders (`.hero-frame` plus its inset second line), never from
  drop shadows. The only glow is the beam's leading edge, because the brief asks for it.

## Hero master timeline (`INTRO` in motion.js)

| Time | What happens |
|---|---|
| 0.0–1.0 s | Flat lines drift. Tone already shows the face as a latent watermark. The plate caption fades in. |
| 1.0–3.2 s | The beam sweeps top to bottom. Each line lifts after the beam passes, with a small overshoot and settle. Each headline word is revealed by a mask when the beam's y passes it (wide layouts only; on phones the headline sits above the art and renders at once). |
| 3.2–4.6 s | Six amber ticks with leaders and callouts appear. Values count up, and text-scramble runs on the values only. |
| 4.6–5.6 s | Three epitrochoid curves draw stroke by stroke, the ring fills to 96% and the "Verified" stamp settles. |
| 5.6 s and after | Idle: breathing (±1.5%), cursor parallax by depth, and cursor push. All idle effects are fine-pointer only. |

The intro plays once per session (`sessionStorage`). Skip, Esc and Replay are available, and
reduced motion shows the final state statically.

## Renderer (`engraving.js`, `EngravedFace.jsx`)

- **Grid.** 110×180 on desktop, 64×100 on mobile, and 72×120 in "low" quality. Buffers are
  preallocated `Float32Array`s, and nothing is allocated per frame.
- **Drawing order.** Lines are drawn from top (farthest) to bottom (nearest). Each line first
  erases everything below its top edge (`destination-out`), which gives hidden-line occlusion on
  a transparent canvas. The line is then filled as a ribbon whose width follows tone (T), as in
  intaglio, where tone is carried by line weight. Depth (H) moves the line up.
- **Beam tint.** The beam recolours ink inside its band with `source-atop`. The DOM beam (glow,
  leading edge, faint grid) is moved by the same loop, so the two never drift apart.
- **Performance.** DPR is capped at 2. There is one rAF loop. It pauses when the canvas is off
  screen (IntersectionObserver) or the tab is hidden, and skips the redraw when nothing changed.
  After 60 frames over 22 ms the quality drops to "low".

### Tunable constants (top of `src/components/landing/engraving.js`)

- `GRID`: lines × samples for desktop, mobile and low quality.
- `LINE`:
  - `minWidth`, `maxWidthOfSpacing`: the hairline and the heaviest line.
  - `amplitudeOfHeight`: the relief.
  - `breath`, `breathPeriod`.
  - `parallaxShift`, `pushRadius`, `pushStrength`.
  - `liftSoftness`, `liftOvershoot`: the beam lift.
  - `leftFade`: how far line weight fades in under the headline.
- `FACE`:
  - Head ellipse.
  - Features, as Gaussians `[cx, cy, sx, sy, height, tone]` for brows, eye sockets, eyeballs,
    irises, lid creases, nose bridge and tip, nostrils, cheekbones, lips, mouth line, chin and
    under-chin shadow.
  - Hair cap and sides.
  - Neck and shoulders.
  - Light direction and shading strength.
- `DEPTH_MAP_URL`: `null` by default. Set it to `'/face-depth.png'` after adding a greyscale
  height map. It is off by default because probing a missing file would put a 404 in the console.
- `faceFrame()`: where the face sits on wide and on narrow canvases.

## Live Mirror (`useLiveMirror.js`)

- **State machine.** An explicit reducer with a transition table:
  `idle → requesting → live → scanning → result → idle`, plus `error(reason)`. Illegal
  transitions are ignored.
- **Pipeline.** The mirrored video is drawn into a 160×120 canvas at about 24 fps. Then:
  luminance, a 2nd–98th percentile stretch, a separable [1 2 1] blur, a soft elliptical mask,
  and a temporal lerp of 0.35 into depth and tone maps. The renderer resamples these onto its grid.
- **Hints.** "Move closer to light" comes from mean and contrast. "Center your face" comes from
  the centroid of detail energy and its coverage of the oval. "Hold still" comes from frame
  difference. "Looks good" is held for 2 s before the scan starts on its own.
- **Exit paths.** The camera stops on Stop, Esc, leaving the hero (IntersectionObserver), the tab
  hidden for more than 10 s, `pagehide`, route change and unmount, and when the scan finishes.
  The result stays on screen with the camera off.
- **Privacy.**
  - Frames exist only in typed arrays in memory.
  - Save as image is a local `toBlob` download. The image carries a "Veridion demo scan.
    Illustrative only, not an identity check." caption.
  - `networkGuard.js` wraps `fetch`, `XMLHttpRequest` and `sendBeacon` while the camera is on.
    Any call is refused and recorded in `window.__veridionMirrorGuard`.
  - Unit test: `npm test` runs `tests/networkGuard.test.mjs`, three cases, all passing.
- **MediaPipe.** Skipped for disk space and weight. Callouts use fixed positions on the oval guide.

## Scroll scenes (`Scenes.jsx`, ScrollTrigger + Lenis)

1. **Peel.** Full-bleed. The relief flattens, lines spread outward, and every eighth line
   survives as a page-wide hairline. Pinned for 110%.
2. **Morph.** Three sampled fields: face → ID card (photo window with a small face, data lines,
   microtext band) → phone. Lines relax mid-morph, then re-form, and the captions step.
   Pinned for 200% with snap points.
3. **Bad light.** A before/after canvas: dim and muddy as captured, versus enhanced. It is
   scroll-scrubbed while pinned, and can also be dragged or moved with the arrow keys (a
   `role="slider"` handle).
4. **Outcomes.** Approved, Retake, Extra review, Human check. Each engraved line field bends
   around one motif and draws in order while pinned for 80%.

Below 900 px wide, and with reduced motion, nothing pins, the scenes stack, and each scene
draws a settled frame or animates once in view. Lenis runs only on fine pointers without
reduced motion.

## Bundle size (gzip, production build)

| | Before (old `/` = applicant flow) | After (new `/` landing) |
|---|---|---|
| Shared app entry (`index.js`) | 90.5 kB | 93.6 kB (grew with parallel app changes, not the landing) |
| Landing route chunk (copy, nav, framer-motion) | n/a | 37.8 kB JS + 6.0 kB CSS |
| Hero chunk + GSAP core (lazy, requested on mount) | n/a | 10.9 + 30.3 kB |
| Scenes + ScrollTrigger + Lenis (idle or first scroll) | n/a | 28.9 kB |
| Closing (CTA, FAQ, footer) | n/a | 3.1 kB |
| Fonts | Google Fonts (Geist, from index.html) | Archivo latin variable 90 kB + Atkinson 400/700 2×17 kB, self-hosted |

## Lighthouse (local build on :8000, Lighthouse 12, headless Chrome)

| Preset | Performance | Accessibility | Best practices | Detail |
|---|---|---|---|---|
| Desktop | 97 | 100 | 100 | LCP 1.1 s, CLS 0.013, TBT 0 ms |
| Mobile (simulated slow 4G) | 68 | 100 | 100 | FCP 5.0 s, LCP 5.3 s |

On mobile, the shared app entry, which contains every staff screen, loads before the landing chunk.

There is no "before" Lighthouse result for the landing page, because it did not exist: the old
`/` redirected signed-out visitors to `/login`.

## Self-critique

**Cut for restraint**

1. MediaPipe FaceLandmarker. Fixed landmarks on the oval guide are honest enough for a demo,
   and they keep about 10 MB of wasm and model out of the repo.
2. Any score or "Verified" wording in the Live Mirror. The demo says what it can prove: frames
   sent 0, stored 0, processed on this device.
3. Section numbers, an eyebrow label, and stats or logos. Only the engraving is bold; the
   chrome is hairlines and two typefaces.

**Known gaps**

1. Mobile Lighthouse performance is 68. FCP waits for the shared entry bundle, which carries
   every staff page. Route-level `lazy()` for the staff pages in `App.jsx` would fix this; I
   left it alone while another agent edits those pages.
2. The quality hints are heuristics, not face detection. They can say "Looks good" for a
   well-lit non-face. They were verified only with Chrome's fake camera, not with a real face on
   a low-end Android phone.
3. The automatic quality drop and the frame budget were exercised only in headless Chrome. The
   claim of under 22 ms per frame on a mid-range laptop is not measured. A small CLS (0.013)
   remains from the space text nodes between masked headline words when the web font swaps in.
