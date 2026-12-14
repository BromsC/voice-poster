# v15 "Voice" — measurements

> **v15.2** (`level-colour.md`): the recorder shows the level (median of the voiced frames, dBFS) and the SNR and warns
> "Too quiet" / "Too loud: clipping"; `level_dbfs`, `noise_dbfs`, `clip_pct` are stored with the traits and exported in the
> CSV; quiet / clipped voices are flagged in the readout and Compare. **Chroma is no longer a driver** (11 switches): a
> fixed 90 % of the gamut maximum, Loudness ± 10 %. No muddy colour: hue 50–130° is lifted to its cusp.

> **v15.1** (`neutral.md`): Point, Edge, Hue and Chroma now use pitch- and size-neutral measures (brightness re the
> formants, CPP with the pitch line taken out), Point's lobe count is 4–6, thresholds are in seconds of voice, and
> **Pillows and Star are removed** (Cell is the only Voice body; Chladni stays). The phase-1 tables below are v15 as
> measured then; the driver table is updated to v15.1.

Synthetic set from `research/voice-identity/tools/wavs.mjs` (8 speakers × 3 takes at −25 dBFS / 30 s, plus take 1 at
6 s, 15 s, −40 and −10 dBFS). Rendered with the page's own code (`tools/v15/render15.mjs`, mono grain, 24 × 34 ink
vectors), scored with `tools/v15/idstats15.mjs` (1 − Pearson, leave-one-out nearest neighbour). Checks:
`tools/v15/tests.mjs`, `tools/v15/smoke.mjs`. **All numbers are synthetic voices** — calibrate on real recordings
(Compare ▸ More ▸ Export traits (CSV)) before trusting the bounds.

## Form candidates (phase 1)

| mode | still ID (chance 9 %) | same-sex ID men / women / all (chance 18 %) | W/B | early ID 25 % | 50 % | 75 % | robust |
|---|---|---|---|---|---|---|---|
| **Cell 50/50 (default)** | **83 %** | **75 % / 92 % / 83 %** | 0.25 | 54 % | 50 % | 54 % | 81 % |
| Cell 70/30 | 83 % | 75 % / 92 % / 83 % | 0.26 | 46 % | 42 % | 42 % | 81 % |
| Star 50/50 | 79 % | 83 % / 83 % / 83 % | 0.27 | 58 % | 54 % | 71 % | 75 % |
| Star 70/30 | 79 % | 83 % / 83 % / 83 % | 0.28 | 54 % | 46 % | 50 % | 75 % |
| Pillows 50/50 | 63 % | 42 % / 83 % / 63 % | 0.25 | 54 % | 67 % | 79 % | 63 % |
| Pillows 70/30 | 63 % | 42 % / 83 % / 63 % | 0.25 | 50 % | 58 % | 75 % | 63 % |
| Chladni, tuned to the voice (default) | 67 % | 42 % / 92 % / 67 % | 0.31 | 71 % | 75 % | 75 % | 69 % |
| Chladni, fixed 60 Hz | 50 % | 33 % / 67 % / 50 % | 0.45 | 50 % | 58 % | 63 % | 47 % |

- **Default form: Cell** — best still ID, meets the same-sex targets (≥ 60 % per group, ≥ 70 % overall) and is the
  folded, soft, crescent-shaded one. Star is within 10 points; Pillows misses the men's target. (v15: both stayed selectable
  under Shape ▸ More ▸ Form, marked "candidate"; v15.1 removes them.)
- **Growth 50/50** (front / anywhere): same still ID as 70/30, earlier ID (+8–12 points at 25–75 %) → default 0.5.
- **Chladni tuned to the speaker's median F0** (5th resonance) beats a fixed plate by 17 points → default.

## Colour

Hue from a timbre index s = ⅔·brightness + ⅓·breathiness (no pitch / sex term), h = 135° + 330°·u (no wrap → no seam).

| | measured | target |
|---|---|---|
| within-speaker median Δh (takes 1–3) | 19.0° | ≤ 20° |
| between-speaker median Δh | 89.6° | ≥ 70° |
| most speakers in one 30° band | 2 of 8 | ≤ 2 |
| take 1 at 6 s / 15 s / −40 / −10 dBFS vs 30 s | median 9°, max 30° | — |
| lowest letter-on-box contrast (56 clips × light / dark / 4 custom papers × 75 moment colours) | 4.56 : 1 | ≥ 4.5 |

Speaker hues: low-m 163°, mid-m 264°, bright-m 293°, twin-b 315°, twin-a 354°, mid-f 14°, low-f 32°, high-f 84°.

## Other checks

| check | result |
|---|---|
| determinism: same file twice / after reload → PNG hash (5 looks) | identical |
| final frame vs PNG after playback (3 clips, glow + pulse + zoom + strip + captions + outline on) | mean \|Δ\| 0.000 / 255, 0 % pixels > 8/255 |
| page `leanTraits()` vs `lean.mjs` on the same frames (56 clips) | identical (0.0000 %) |
| traits vs `index.json` (Node resampler instead of the browser decoder) | ≤ 3.9 % (ΔF) — a resampling difference, not the port |
| compute per 30 s clip: analyse (v14, unchanged) + traits | ≈ 390 + 95 ms median, ≤ 825 ms worst |
| each driver off changes only its own property, and the poster | 12 / 12 (v15.2: 11 / 11, no Chroma) (Chladni: Size, Lift, Point, Edge change the plate) |

## Drivers

| driver | measure | bounds (u = 0 → 1) | property | what you see | off |
|---|---|---|---|---|---|
| Size | ΔF = (F4 − F1)/3, LPC 16 | 1300 → 875 Hz | body radius 0.26–0.34 of the width (× Size); Chladni plate width | longer vocal tract → bigger body | u 0.5: radius 0.30 |
| Lift | F0 median | 80 → 300 Hz | aspect 0.88–1.14 + centre ±0.035 W; Chladni: plate tuning + height | higher voice → taller, sits higher | aspect 1.01, centred; plate tuned to 155 Hz |
| Point | brightness re the formants: Bark centroid of the top 30 dB − mean Bark(F1–F3), mean of voiced frames (v15.1) | −5.72 → −3.47 Bark | lobes 4–6 + sharpness 1–8; Chladni resonance Q 30–120 | darker → few round lobes, brighter → more, sharper points | 5 lobes, p 4.5; Q 60 |
| Edge | clarity: CPP (50 dB floor) + 0.232·(F0 st − 8.8) (v15.1) | 26.3 → 15.9 dB | rim scatter 0.004–0.074 W; Chladni sand scatter | breathy → soft, dusty rim; clear → crisp | scatter ≈ 0.030 W |
| Hue | s = 0.4·z(brightness) + 0.6·z(breathiness), u = Φ(s / 0.76) (v15.1) | z from the bounds above | h = 135° + 330°·u | dark, clear → green / blue; bright, breathy → red / orange / yellow | 300° (violet); Theme mode: the picked hue |
| Lightness | F0 median | 80 → 300 Hz | L 0.63–0.745 (thirds ± 0.1, 40 % pull to the hue's cusp; v15.2: hue 50–130° lifted to ≥ max(0.81, cusp − 0.04)) | higher voice → lighter | L 0.69 |
| ~~Chroma~~ | v15.2: removed (was clarity a third time) | — | fixed 90 % of the gamut maximum at the colour's own L and h | — | — |
| Spread | F0 IQR (weak trait) | 0.8 → 4 st | ±22–60° between the three colours | wider pitch range → colours further apart | ±41° |
| Loudness | dB re the speaker's median voiced level | ±(analyse loudness × 40 dB) | grain weight ×0.3–2.2 per moment; chroma share 0.9 ± 0.1 (v15.2; v15.1: × (1 ± 0.25)) | louder moments → heavier grain, more saturated | 0 dB: weight 1, chroma 0.9 |
| Melody | st re the speaker's median (pitchN × 9) | ±9 st | front leans (0.25), lobes wind 0.1 rad/st, colour third (±1 st) | rising pitch leans the front, winds the lobes, picks the colour | 0 st: no lean, no winding, middle colour |
| Rhythm | syllable nuclei (≥ 3 dB band-energy prominence, voiced) | — | a faint growth ring per nucleus | faster talker → finer, denser rings | even rings, 4 per voiced second |
| Sound | IPA class per frame, vowel F2 | F2 1550 ± 750 Hz | mark symbol from the moment's mix; front vowels L + 0.05 | marks follow what was said | symbols from the voice's overall mix, no nudge |

Chladni: Loudness, Melody and Sound act only on colour and marks; Rhythm does nothing there.

Changes against the brief, and why:
- Hue from timbre (brightness + breathiness) rather than any pitch / ΔF term: the only combination that reached
  within ≤ 20° and between ≥ 70° on the set (single traits: within 13–28°, and pitch alone sorts by sex).
- Point and Edge bounds = synthetic mean ± 2 SD (5.0–7.8 Bark, 23.3–14.1 dB) — narrower than the research ranges, so
  the shapes use the full range.
- Growth 50/50, Chladni tuned: measured above.
- Letter contrast is searched at 4.65 : 1 so hex rounding never drops it below 4.5.

## Images

1–3 `*-8x3.jpg`: each form, 8 speakers (men left, women right) × 3 takes. 4–5: Cell build-up at 25 / 50 / 75 / 100 %,
50/50 and 70/30. 6: Cell in colour, light and dark paper.
