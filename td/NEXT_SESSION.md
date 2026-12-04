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
  in A-formats. The checklist is in `td/PORT_STATUS.md`. 110 tests pass (`td/tests/RESULTS.md`); posters are compared
  with the web tool dot by dot where the web is deterministic.
- Latest commits: `f8600d7` marks / colour / type, `bde5f94` wiring fix (the Over TOP `compose` and the Switch CHOP
  `in_switch` only got one input each in real TD; now every wire names its input connector).
- Caspar runs it in a fresh TD 2025 project (macOS): drag `td/build_voice_poster.py` into /project1 → Run Script →
  Voices → Add demo voice.
- **Not yet confirmed in real TD:** the wiring fix, the `glyph_text` Text TOP (symbols + type), video export with
  audio, live mic input (below).

## Open issue 1: live mic input doesn't work

Caspar (2026-12-04): "it doesnt work live mic input mode, i want it to do that too."

What exists now (the same as the web v11):
- **Source = Mic** (Input page): the analyser and the debug panel (Output > Container shows = Analysis debug panel)
  read the microphone. Before `bde5f94`, `in_switch` only had the test oscillator connected, so Mic / Audio file
  silently analysed the test tone. This should work now, but it hasn't been tested in TD.
- **Live colonies**: Organism = Colonies → Live on. The mic turns on (`in_mic.active` expression via `live_flag`), the
  `recorder` Script CHOP is force-cooked every frame and feeds `Studio.live_feed()`, and colonies grow while you
  speak. Liveclear empties the poster, Liveexit leaves live view. **Only Colonies has a live mode**, as on the web.
- **Record** (Voices page): mic → new WAV in the voices folder, then the poster is drawn from it.

Suspects, roughly in order:
1. macOS microphone permission for TouchDesigner (System Settings → Privacy & Security → Microphone). Without it
   the Audio Device In CHOP delivers silence and no error.
2. The `in_mic` device (Audio Device In CHOP: device menu, driver, sample rate). Check that its viewer shows a waveform.
3. The live data path in real TD: `glue.cook_recorder` reads `scriptOp.inputs[0].numpyArray()` once per frame. Check
   that a time-sliced Audio Device In delivers each frame's new samples there (no gaps, no repeats), and that the
   Script CHOP really cooks every frame.
4. What "live mode" should mean. If Caspar wants every organism to grow live from the mic (not just Colonies),
   that is new work: the web has no live mode for the other organisms. Design it with him first (see questions below).

What the next session needs from Caspar (fill in below): what you did, what you expected, what you saw, and any
Textport lines.

**Your notes (live mic):**
- What I did:
- What I expected:
- What I saw / Textport:
- Which organisms should work live, and what should happen while I speak? (grow in real time like the
  colonies? fill the poster over N seconds? restart after a pause? keep everything or let old growth fade?)
- How it should end (stop button, silence, fixed duration) and what to do with the result (export PNG / video,
  save the voice):
-

## Open issue 2: things to confirm in TD

- [ ] Rebuild shows `built /project1/voice_poster (0 warnings)`; no red node inside
- [ ] Poster visible after Add demo voice; `compose` has two inputs (overlay over camera)
- [ ] Marks = IPA symbols: letters render correctly (no boxes or squares, right size, sitting on the right line)
- [ ] Title / info / keyword / data line visible; Typeface menu changes the type (fonts installed?)
- [ ] Export PNG (A3 300 dpi) writes a file with the type in it
- [ ] Export video + audio writes a movie with sound
- [ ] Source = Mic: the debug panel reacts to your voice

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
