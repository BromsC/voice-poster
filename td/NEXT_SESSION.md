# Next session: handoff + Caspar's notes

**Caspar:** write your thoughts in the sections marked **Your notes** (anything goes: half sentences, screenshots
described in words, "more like the web", "less of X"). Edit the file on GitHub
(https://github.com/BromsC/voice-poster/edit/main/td/NEXT_SESSION.md → Commit changes), or paste your notes into the
first message of the new session.

**New session (Claude):** read `CLAUDE.md`, then this file, then `td/PORT_STATUS.md`. Caspar's notes below outrank
the plan in this file. Ask him before you guess at anything he wrote that is unclear. The rules in CLAUDE.md still
apply: fully offline, core logic in `td/vp_core/` (pure numpy, pytest), never hand-edit `build_voice_poster.py`
(`python3 td/tools/bundle.py`), push to `main`, and after each push give exact TouchDesigner steps.

---

## Where things stand (2026-12-04)

- The TD port has all 8 organisms, marks (dots / IPA symbols), colour modes + themes, poster type, animation, and PNG export
  in A-formats. The checklist is in `td/PORT_STATUS.md`. 118 tests pass (`td/tests/RESULTS.md`); posters are compared
  with the web tool dot by dot where the web is deterministic.
- Latest commits: `f8600d7` marks / colour / type, `bde5f94` wiring fix (the Over TOP `compose` and the Switch CHOP
  `in_switch` only got one input each in real TD; now every wire names its input connector).
- Caspar runs it in a fresh TD 2025 project (macOS): drag `td/build_voice_poster.py` into /project1 → Run Script →
  Voices → Add demo voice.
- **Not yet confirmed in real TD:** the wiring fix, the `glyph_text` Text TOP (symbols + type), video export with
  audio, live mode (below).
- 2026-12-04: live mode for every organism (Live page, `out_live`), mic checks.

## Open issue 1: live mode (built 2026-12-04, not yet tested in TD)

Caspar (2026-12-04): live mic input didn't work; wants a clear live mode where the mic drives the shapes, with a clean
output. Decided with him: **Live mode menu Rolling + Session**, output = **a clean TOP** (`out_live`), mic not tested yet.

Built (`vp_core/livepost.py`, Live page, see PORT_STATUS "6b. Live"):
- Go live works for **every organism**. Colonies keep their per-frame v3 growth; the others are recomputed from the
  recent mic audio in a background thread (0.3-2 s each) and blended in (Grow / Crossfade).
- Rolling = last N s, keeps reshaping; Session = grows one poster, stops itself after N s of silence → Save live audio
  as a voice → normal poster / PNG.
- Container shows `out_live` while live. Meter + status line bottom left (Show mic meter).
- Mic checks: in_mic device printed on Go live; `MIC SENDS SILENCE` after 3 s of zeros (macOS permission);
  recorder no longer takes the same time slice twice in a frame.

Unknown until tested in TD: does the background thread keep TD's frame rate smooth (Python GIL)? If it stutters, next
step is a separate worker process (still offline). Does Audio Device In deliver gap-free slices to the recorder?

**Your notes (live):**
- Mic works (meter moves / MIC SENDS SILENCE)?:
- Rolling with Forms / Bodies / Shell / Chladni: what you saw, frame rate, update speed:
- Session: grows as expected? stops after silence?:
- What should change (update speed, transition, window, what the output shows):
- Textport lines:

## Open issue 2: things to confirm in TD

- [ ] Rebuild shows `built /project1/voice_poster (0 warnings)`; no red node inside
- [ ] Poster visible after Add demo voice; `compose` has two inputs (overlay over camera)
- [ ] Marks = IPA symbols: letters render correctly (no boxes or squares, right size, sitting on the right line)
- [ ] Title / info / keyword / data line visible; Typeface menu changes the type (fonts installed?)
- [ ] Export PNG (A3 300 dpi) writes a file with the type in it
- [ ] Export video + audio writes a movie with sound
- [ ] Source = Mic: the debug panel reacts to your voice
- [ ] Live page → Go live: meter moves, organism appears in `out_live` and follows the voice

**Your notes (results of the checks above):**
-

## To port from web v13 (Caspar, 2026-12-09)

Built in the web tool first (`docs/v13-outline.html`); port to TD when the live mode works. Caspar's words: "when a
sound has finished playing, or a pause is detected in live mode, draw a white semi-thick line around the shape it has
created … smooth, sampling each outer point".

- **Outline** (web: `outlineLoops`, `drawOutline`, `outlineProgress`): visible marks (non-dust grain, or the IPA marks
  actually drawn, at their grid cells; Chladni plate edge excluded) → count raster, 300 cells across, padded → drop
  lone grain (±6-cell neighbourhood below Stray × 0.3 × median) → exact EDT, grow by Distance + Smoothness radius,
  shrink by Smoothness (closing) → fill holes, drop islands < Stray × 0.12 × largest → binomial blur → marching
  squares at 0.5 → Taubin smoothing → clockwise loops starting at the newest mark. Params: width, distance,
  smoothness, stray, trace time, colour (default white). Pure numpy fits `vp_core/` (scipy not needed: the EDT is
  Felzenszwalb, ~40 lines).
  - Poster / PNG: always the full line. Playback: traced (ease in-out) after the natural end; video keeps recording
    for the trace time.
  - **TD live**: trace it when a pause is detected. Session: when the session stops after silence. Rolling: on each
    pause longer than ~0.6 s (VAD), around the shape as it is at that moment; the line fades / is redrawn when the
    voice starts again.
- **3 colours as highlights** (`threeBox`, web `boxColors`): box in the theme colour, symbol in its complement
  (CIELAB opposite hue, lightness flipped: L > 58 → L − 56, else L + 54).
- **Gradient highlights** (`gradBox`, `gradSpan` s, `gradAngle` °): every box a 2-point linear gradient from its
  moment's box colour to the box colour `gradSpan` s later (before, at the end). 3 colours: the later moment's theme
  colour, or the neighbouring one the value is heading for when it is the same.

## Also from web v14 (Caspar, 2026-12-09)

`docs/v14-stack.html`. Port together with the v13 outline above.
- **Custom background colour** (`tone` = custom, `bgColor`, ink auto black / white by CIELAB L < 55, or `inkColor`).
- **Outline live** while playing: recomputed from the marks drawn so far (web: `outlineShapes(prog)`, marks counting-
  sorted by time so "drawn so far" is a prefix; finished groups cached at 300 cells across, the growing one at 200).
  In TD live mode this is the natural fit: recompute on the rolling marks a few times a second (thread / every N frames).
- **Per phrase** outlines (`outlineSplit`; auto = per colony in Colony stack) and **line through the centres of the
  outer boxes** for highlights / grid (`outlineFit`: D = 0 instead of distance + half a mark).
- **Simplify** (`outlineRound`): resample by arc length, keep Fourier harmonics |k| ≤ 48 (1 − s)²; s = 1 → centre +
  the stronger of k = ±1 = a circle.
- **Fill** (solid / two colours / voice colours = CIELAB averaged over 4 quarters of the phrase / 3-colour theme;
  linear at an angle or radial centre → edge) with **boolean Exclude** = clip to the even-odd area of all shapes, then
  fill each in time order; Stack = plain fills. **Marks only inside the shape**: background painted over the outside.
- **Colony stack** organism (`simBloom(..., stack=true)` + `stackNuclei`): Colonies' cells, each placed on a ring
  around the previous one at (R₁ + R₂)(1 − Overlap), best of 48 spots by score (on the sheet, not burying older
  colonies, toward the voice: higher phrase → up / brighter → right, × Wander; balanced around the middle × (1 −
  Wander)); sizes √length × loudness, spread, scaled to fit; the finished stack is centred.

## Caspar's ideas: what should change

**Visuals / organisms** (per organism: what you like, what's off, what you want more of):
- Forms:
- Bodies:
- Colonies:
- Fungus:
- Chladni:
- Spectrogram:
- Branching:
- Shell:

**Marks, colour, type:**
-

**Animation / live / performance in TD** (speed, frame rate, what happens on stage or in the exhibition):
-

**Output** (formats, print, video, projection):
-

**Workflow in TouchDesigner** (parameters, layout of the network, things that are annoying):
-

**Anything else / new ideas:**
-

## Priority

Caspar: number what matters most (1 = first).
-
