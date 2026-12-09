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
