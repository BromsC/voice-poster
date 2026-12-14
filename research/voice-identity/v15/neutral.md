# v15.1 — pitch and sex out of Point, Edge, Hue and Chroma; voiced-second thresholds; one form

> **v15.2** (`level-colour.md`): recording level guard; Chroma is no longer a driver (fixed share of the gamut maximum,
> Loudness nudge only); no muddy colour. The level drift below goes towards *breathier* (first written as clearer).

All numbers are **synthetic voices** (`tools/shape/synth.mjs`). The correction coefficients and the trait bounds in
`CONFIG` are marked *RE-FIT FROM THE REAL COHORT*; the traits CSV (Compare ▸ More ▸ Export traits) carries every raw
value needed for that (see the end of this file).

## 1. Synthetic breathiness

v15's synth (`breath`, now "model v1") added aspiration noise but left the voice source alone: H1–H2 did not move
(4.6 dB at every breath level) and CPP barely moved. That is not a breathy voice: a breathy glottis also opens longer
(more H1, less H2) and closes less abruptly (a steeper source tilt). **Breath model v2** (opt-in, `breathModel: 'v2'`;
v1 output is unchanged bit for bit):

- KLGLOTT88 flow U = 6.75·τ²(1 − τ) over an open quotient OQ = 0.5 + 0.4·breath (≤ 0.9);
- the speaker's `tilt` and the breath as one Klatt TL low-pass: 20·tilt + 10·breath dB down at 3 kHz;
- aspiration noise low-passed at 600 Hz (flat after the +6 dB/oct radiation), pulsed with the open phase
  (1 open / 0.25 closed), gain 0.065·breath.

Held /a/, `node breath.mjs --model v2` (band HNR = harmonic ÷ aspiration energy, rendered separately):

| voice | breath | HNR 0–1 kHz | 1–2 | 2–5 | 5–8 | HNR (Boersma) | H1–H2 | CPP (lean) |
|---|---|---|---|---|---|---|---|---|
| male 125 Hz | 0 | ∞ | ∞ | ∞ | ∞ | 19.2 | −0.7 | 25.3 |
| male 125 Hz | 0.15 | 21.5 | 13.7 | 3.4 | −8.9 | 16.7 | 1.0 | 24.6 |
| male 125 Hz | 0.45 | 9.0 | −0.3 | −11.4 | −24.4 | 7.6 | 5.4 | 21.3 |
| male 125 Hz | 0.8 | 0.0 | −9.9 | −22.3 | −35.5 | 0.2 | 9.6 | 16.1 |
| female 220 Hz | 0 | ∞ | ∞ | ∞ | ∞ | 19.1 | −1.7 | 19.7 |
| female 220 Hz | 0.45 | 14.3 | 4.1 | −7.1 | −16.0 | 11.8 | 4.5 | 19.2 |
| female 220 Hz | 0.8 | 7.2 | −5.7 | −17.7 | −27.6 | 5.1 | 8.9 | 15.6 |

(v1 for comparison: H1–H2 4.6 dB at every level, Boersma HNR 15.2 → 7.0, CPP 24.4 → 21.5.)

Breath now puts the noise where it belongs (2–5 kHz HNR falls first), lowers HNR and raises H1–H2 by ~10 dB, in
the direction and roughly the size reported for real breathy voices. **Not verified against real recordings**: the
modal H1–H2 (≈ −1 dB) is lower than typical real modal voices, and the noise is white, low-passed, not turbulence.

`tilt` in v2 is a real spectral tilt (12 dB at 3 kHz for tilt 0.6; v1's one-pole moved 3 kHz by ~2.6 dB, too little
for any brightness measure to see).

## 2. Extended set

`voices.mjs` `SPEAKERS_X`: the 8 speakers of `measurements.md` plus 6, all breath model v2, 7 men / 7 women:

| new | F0 | VTL | tilt | breath | why |
|---|---|---|---|---|---|
| clear-m / breathy-m | 110 Hz | 1.04 | 0.25 | 0 / 0.6 | same F0, tract and tilt, breath only (men) |
| clear-f / breathy-f | 200 Hz | 0.86 | 0.20 | 0 / 0.6 | the same for women |
| dark-f | 235 Hz | 0.83 | 0.65 | 0.10 | a dark-tilt woman |
| brightlo-m | 100 Hz | 1.06 | 0 | 0.05 | a bright-tilt, low man |

Takes are rendered 60 s long (`neutral.mjs`, `wavs.mjs --set x`); 3 takes per speaker with the usual per-take
jitter (F0 ± 0.7 st, rate ± 8 %, VTL ± 1.5 %, …), take 1 also at −40 / −10 dBFS and at 6 / 15 s.

## 3. Clarity (Edge, Chroma, Hue) — `node neutral-stats.mjs neutral-x.json`

Criteria: ICC ≥ 0.85, |r| with F0 ≤ 0.3, breathy and clear voices at the same F0 clearly apart. "Pairs" = mean
difference clear − breathy in between-speaker SDs (clear-m/breathy-m, clear-f/breathy-f, mid-m/twin-b), "stable" =
voiced seconds until the 90th percentile of |x(V) − x(60 s)| < 0.25 between-speaker SD. r with F0 of the
corrected measures is leave-one-speaker-out (the line is fitted without the speaker it is tested on).

| measure | ICC | r F0 | AUC sex | pairs (between SD) | drift −40 / −10 dBFS (SD) | stable (voiced s) |
|---|---|---|---|---|---|---|
| CPP, top 30 dB — **v15** | 0.97 | **−0.93** | **1.00** | 1.25 / 0.46 / 0.51 | 0.02 / 0.02 | 10 |
| CPP 30 dB − b·F0 | 0.87 | −0.03 | 0.62 | 3.33 / 1.37 / 1.52 | 0.06 / 0.06 | > 25 |
| CPP, no floor − b·F0 | 0.97 | 0.01 | 0.56 | 2.53 / 2.59 / 1.85 | 0.98 / 0.19 | 4 |
| **CPP, 50 dB floor − b·F0 (b = −0.232 dB/st)** | **0.97** | **0.00** | **0.63** | **3.27 / 2.08 / 1.57** | 0.66 / 0.05 | **6** |
| CPP, 40 dB floor − b·F0 | 0.93 | −0.01 | 0.63 | 3.68 / 1.69 / 1.66 | 0.26 / 0.02 | 15 |
| CPP, 1–5 kHz band − b·F0 | 0.93 | −0.00 | 0.58 | 2.05 / 2.76 / 1.36 | 0.72 / 1.05 | 12 |
| HNR (autocorrelation, full band) | 0.89 | 0.31 | 0.68 | 3.02 / 1.21 / 1.00 | 0.12 / 0.11 | 15 |
| HNR (autocorrelation, 1.5–5 kHz) | 0.95 | 0.38 | 0.75 | 2.11 / 2.48 / 1.60 | 0.93 / 0.24 | 12 |
| −(H1–H2), uncorrected | 0.96 | 0.30 | 0.65 | 2.67 / 2.54 / 1.52 | 0.02 / 0.01 | 15 |
| −(H1*–H2*), formant-corrected (Iseli & Alwan) | 0.95 | −0.47 | 0.78 | 2.60 / 2.29 / 1.43 | 0.07 / 0.02 | 12 |

**Chosen: clarity = CPP (50 dB floor) − f0Slope·(F0 st − f0Ref)**. The v15 CPP's 30 dB floor is what tied it to
pitch (fewer, wider harmonics above the floor for a high voice); a 50 dB floor keeps the ICC, halves the pitch lean
(r −0.49) and the residual line takes out the rest. It separates the same-F0 pairs by 1.6–3.3 between-speaker SDs and
is stable after 6 voiced seconds. HNR and H1*–H2* fail the pitch criterion; uncorrected H1–H2 sits on the limit.
Weak point: a −40 dBFS recording drifts 0.66 SD — towards **breathier**, not clearer as first written here (v15.2,
`level-colour.md`: the room noise fills the valleys between the harmonics and CPP drops; the drift depends only on the
signal-to-noise ratio): the level guard of the recorder matters.

## 4. Brightness (Point, Hue)

Criteria: ICC ≥ 0.85, |r| with sex ≤ 0.3, level drift ≤ 0.5 SD.

| measure | ICC | r sex | AUC sex | drift −40 / −10 (SD) | stable (voiced s) |
|---|---|---|---|---|---|
| Bark centroid of the top 30 dB — **v15** | 0.89 | **0.56** | 0.80 | 0.20 / 0.12 | 25 |
| centroid ÷ ΔF | 0.78 | −0.09 | 0.52 | 0.55 / 0.21 | > 25 |
| centroid − mean Bark(F1–F3), median of frames | 0.85 | −0.21 | 0.58 | 0.35 / 0.10 | 25 |
| **centroid − mean Bark(F1–F3), mean of voiced frames** | **0.90** | **−0.17** | **0.56** | **0.25 / 0.04** | **20** |
| the same, 10 % trimmed mean | 0.89 | −0.22 | 0.58 | 0.30 / 0.05 | 20 |
| the same, vowel nuclei only | 0.83 | −0.22 | 0.59 | 0.28 / 0.09 | 25 |
| centroid − mean Bark(F1–F4) | 0.71 | −0.34 | 0.66 | 1.31 / 1.29 | > 25 |
| source tilt A3* − A1* (formant-corrected) | 0.86 | −0.82 | 0.97 | 1.62 / 0.62 | 20 |
| LTAS slope (dB/oct) | 0.81 | 0.81 | 0.97 | 0.33 / 0.23 | > 25 |
| alpha ratio (dB) | 0.81 | 0.19 | 0.61 | 0.34 / 0.07 | 25 |
| alpha ratio × ΔF | 0.57 | −0.56 | 0.76 | 0.08 / 0.18 | > 25 |

**Chosen: brightness = Bark(centroid of the top 30 dB) − mean Bark(F1, F2, F3), averaged over voiced frames**
(formants from the same LPC 16 as ΔF): where the energy sits relative to the speaker's own resonances, so a short tract
no longer reads as "bright". The only candidate that meets all three criteria. Its weakness is speed: 20 voiced
seconds to settle.

## 5. Drivers

Size, Lift and Lightness keep F0 and ΔF (intended). Point ← brightness, Edge ← clarity, Chroma ← clarity (clear →
saturated), Hue ← s = 0.4·z(brightness) + 0.6·z(breathiness), u = Φ(s / 0.76), h = 135° + 330°·u (no wrap).
Bounds = synthetic mean ± 2 SD of the 14 speakers. Point's lobe count is narrowed to 4–6 (v15 3–8, see §7).

Measured on the **page's own traits** (`render15.mjs` → `drivers-page.mjs`, browser decoder), extended set, 30 s
takes; drift = −40 / −10 dBFS vs −25 dBFS in between-speaker SD of u.

| driver | measure (v15.1) | ICC of u | r with F0 | sex AUC | drift −40 / −10 | v15 on the same set: r F0 · sex AUC |
|---|---|---|---|---|---|---|
| Size | ΔF (unchanged) | 0.96 | −0.94 | 0.99 | 0.17 / 0.10 | −0.94 · 0.99 |
| Lift | F0 median (unchanged) | 0.98 | 1.00 | 1.00 | 0.00 / 0.00 | 1.00 · 1.00 |
| **Point** | brightness re F1–F3 (Bark) | 0.88 | −0.04 | **0.55** | 0.41 / 0.05 | 0.68 · 0.82 |
| **Edge** | clarity (CPP 50 dB − F0 line) | 0.97 | 0.05 | **0.65** | 0.88 / 0.08 | 0.92 · 1.00 |
| **Hue** | 0.4 brightness + 0.6 breathiness, Φ | 0.95 | 0.09 | **0.67** | 1.14 / 0.09 | 0.84 · 0.94 |
| Lightness | F0 median (unchanged) | 0.98 | 1.00 | 1.00 | 0.00 / 0.00 | 1.00 · 1.00 |
| **Chroma** | clarity, inverted | 0.97 | −0.05 | **0.65** | 0.88 / 0.08 | −0.92 · 1.00 |
| Spread | F0 IQR (unchanged) | 0.79 | 0.47 | 0.64 | 0.07 / 0.10 | 0.47 · 0.64 |

Target sex AUC ≤ 0.7 for Point, Edge, Hue, Chroma: met (0.55–0.67). On the 8-speaker set (synth v1, where breath
barely registers): Point 0.69, Edge 0.51, Hue 0.67, Chroma 0.51.

**Level**: Edge / Chroma / Hue drift 0.9–1.1 SD at −40 dBFS (8-speaker set: 2.1 SD, its clarity spread is small):
a very quiet recording reads breathier (corrected in v15.2: once the room noise reaches the 50 dB floor it fills the valleys
between the harmonics and CPP drops). At −10 dBFS all ≤ 0.1 SD. v15.2 adds the level guard (`level-colour.md`) and
removes Chroma as a driver.

## 6. Hue per speaker

Hue = 135° + 330°·u along green → blue → violet → magenta → red → orange → yellow (no wrap). Page traits, mean of
3 takes, 30 s.

| | v15 | v15.1 |
|---|---|---|
| **8-speaker set** | low-m 163°, mid-m 264°, bright-m 293°, twin-b 315°, twin-a 354°, mid-f 14°, low-f 32°, high-f 84° | low-m 229°, bright-m 242°, mid-f 273°, twin-a 285°, mid-m 293°, high-f 329°, low-f 42°, twin-b 79° |
| within / between (median Δh) | 19.0° / 96.0° | 19.6° / 77.4° |
| span men / women | 152° / 90° | 209° / 130° |
| sex AUC of hue | 0.99 | 0.67 |
| **extended set** | low-m 162°, brightlo-m 184°, clear-m 184°, mid-m 233°, twin-b 275°, bright-m 288°, low-f 291°, dark-f 321°, breathy-m 343°, twin-a 360°, clear-f 5°, mid-f 10°, high-f 26°, breathy-f 57° | low-m 171°, clear-m 181°, brightlo-m 216°, mid-m 241°, bright-m 243°, dark-f 248°, clear-f 249°, mid-f 253°, high-f 270°, twin-a 278°, low-f 291°, twin-b 68°, breathy-f 87°, breathy-m 105° |
| within / between (median Δh) | 16.3° / 86.7° | **18.4° / 74.5°** (target ≤ 20° / ≥ 70°) |
| span men / women | 181° / 125° | **293° / 200°** (target ≥ 180° each) |
| sex AUC of hue | 0.94 | 0.67 |
| most speakers in one 30° band | 4 of 14 | 6 of 14 |

v15 sorted the wall mostly by sex (men green → violet, women red → yellow). v15.1 sorts it by timbre: the three
breathy voices (twin-b, breathy-f, breathy-m) are orange / yellow, the darkest, clearest men green / teal, and the middle
of the cohort crowds blue–violet at 240–280° (6 of 14 in one 30° band: the normal-CDF spreading cannot pull apart voices
whose timbre index is nearly the same). Weight 0.4 / sd 0.76 is one of the few settings that pass within ≤ 20° and
between ≥ 70° on both sets (grid over weight 0.4–0.6 × sd 0.6–0.9; margins ~1–4°).

## 7. Identification (mono grain, 24 × 34 ink vectors, 1 − Pearson, leave-one-out nearest neighbour)

`tools/v15/idstats15.mjs`. Chance: 8 speakers 9 % (same-sex 18 %), 14 speakers 5 % (same-sex 10 %). Early ID =
a partial render at 25 / 50 / 75 % against the finals of the other takes; robust = take 1 at 6 s / 15 s / −40 / −10
dBFS against takes 2–3. **40 s** = takes of a whole read (≈ 22 s of voice, `wavs.mjs --long 40`); the 30 s protocol
has ≈ 16 s of voice, below the 20 s brightness needs, so the page would show those posters as provisional.

| set | form | version | still | same-sex m / f / all | early 25 / 50 / 75 % | robust |
|---|---|---|---|---|---|---|
| 8 speakers, 30 s | Cell | v15 | 75 % | 58 / 92 / 75 % | 46 / 38 / 46 % | 75 % |
| | | **v15.1** | **79 %** | **83 / 92 / 88 %** | 58 / 54 / 67 % | 81 % |
| | Chladni | v15 | 63 % | 33 / 92 / 63 % | 71 / 75 / 71 % | 72 % |
| | | v15.1 | 71 % | 42 / 100 / 71 % | 67 / 71 / 75 % | 69 % |
| 14 speakers, 30 s | Cell | v15 | 36 % | 19 / 71 / 45 % | 19 / 17 / 26 % | 52 % |
| | | **v15.1** | **74 %** | **57 / 95 / 76 %** | 38 / 31 / 40 % | 68 % |
| | Chladni | v15 | 55 % | 48 / 67 / 57 % | 55 / 60 / 57 % | 64 % |
| | | v15.1 | 57 % | 48 / 67 / 57 % | 55 / 64 / 64 % | 61 % |
| 14 speakers, 40 s | Cell | v15 | 64 % | 62 / 76 / 69 % | 26 / 24 / 29 % | — |
| | | **v15.1** | **81 %** | **67 / 95 / 81 %** | 29 / 26 / 38 % | — |
| | Chladni | v15 | 57 % | 57 / 62 / 60 % | 55 / 64 / 67 % | — |
| | | v15.1 | 69 % | 67 / 76 / 71 % | 69 / 74 / 79 % | — |

(v15 here = 6a9921a re-rendered on the same WAVs; the phase-1 table above it in `results.md` says 83 % for Cell, measured
on the page before its last UI changes.)

Why Point's lobe count is now 4–6: the traits themselves identify 98 % of the extended set's takes (nearest neighbour on
the u of Size, Lift, Point, Edge), the drawing 57 %. Switching Point off *raised* still ID to 71 %: brightness is the
least repeatable shape trait (ICC 0.88) and a lobe count of 3–8 turns its take-to-take wobble into a different number of
lobes at different angles, which the image comparison reads as a different voice. Variants (30 s / 40 s still ID):
3–8 57 / 76 %, 4–7 60 / 81 %, **4–6 74 / 81 %**, fixed 5 lobes 74 / 74 %; deeper lobes or a wider rim scatter did not
help (48–62 %). 4–6 keeps darker → rounder, fewer lobes and brighter → sharper, more, with sharpness (1–8) carrying more.

Targets on the extended set: still ID ≥ 75 % — **74 % at 30 s (one take short), 81 % at the whole-read length**;
same-sex ≥ 60 % per group — **men 57 % at 30 s, 67 % at 40 s**; women 95 %. Early ID for Cell stays low (26–40 %):
the shape needs most of the voice before Point settles.

## 8. Thresholds in voiced seconds; reading length

`stable` (CONFIG.TRAIT) is now in **seconds of voice** (voiced frames, what the readout and the recording badge count),
measured on the 60 s takes of the extended set (90th percentile of |x(V) − x(60 s)| < 0.25 between-speaker SD):

| trait | driver | stable (voiced s) | v15 (clip s) |
|---|---|---|---|
| F0 median | Lift, Lightness | 2 | 3 |
| ΔF | Size | 5 | 6 |
| clarity | Edge, Chroma | 6 | 15 (CPP) |
| brightness | Point, Hue | 20 | 20 (Bark centroid) |
| F0 IQR | Spread | 30 (> 25 measured) | 30 |

Voiced ÷ clip at −25 dBFS: median 0.55 (0.36–0.64 over the 14 speakers; 6 s clips 0.54, 60 s 0.56).

Reading the script: ≈ 137–145 syllables (EN 114 words, SV 95 words). At the synthetic speakers' rates
(2.8–3.8 syllables per clip second) the whole passage takes 35–52 s (median 42 s) and gives **19–33 s of voice
(median 24 s)**. So: **read the whole passage at a calm pace (~40 s); that is ≈ 20 s of voice** and every bar but
Spread turns solid. `SHORT_S` = 20 voiced seconds (the poster is marked provisional below it); the recording badge
counts "voice X of 20 s · read on / enough". The fastest synthetic reader (high-f) reaches 19–20 s: just at the edge.

## 9. Video

`node tools/v15/video.mjs clip.wav` runs the page's own Export ▸ Video in headless Chromium (MediaRecorder on
`canvas.captureStream`) and decodes the file with ffmpeg. Headless Chromium records: `video/mp4; codecs=vp9,opus`,
1148 × 1624, 4.4 Mbit/s (8 requested), ~18 fps headless (`breathy-f`, 6 s). The last frame against `renderFull()` (the PNG):

| | mean \|Δ\| /255 | px > 8/255 | at ¼ size: mean \|Δ\| | px > 8 |
|---|---|---|---|---|
| recorded video, last frame | 3.88 | 19.0 % | 1.75 | 6.8 % |
| the PNG through ffmpeg libvpx-vp9 8 Mbit/s (codec-only baseline) | 3.81 | 15.3 % | 1.91 | 0.0 % |
| last two video frames | 0.09 | 0.6 % | — | — |

Same frame, no shift (best offset 0, 0), no colour bias (−1.2 / −0.6 / −0.9 /255 per channel); the residual sits only in
the densest grain (the shadow crescent): VP9 smoothing at the lower bitrate the recorder actually used.

## 10. Re-fit from the real cohort

Export traits (CSV) columns: `name, voiced_s, dur_s, voiced_ratio, f0_hz, f0_st, f0iqr_st, dF_hz, F1_hz … F4_hz,
cpp50_db, clarity_db, bright_bark, centroid_hz, centBark_v15, cpp30_db_v15, alpha_db, nucRate, hue_s, hue_deg, u_*`.

- `CONFIG.CLARITY`: least squares of `cpp50_db` on `f0_st` over the speakers' means → `f0Slope`; `f0Ref` = mean `f0_st`.
- `CONFIG.TRAIT.*.a/b`: mean ± 2 SD of the speakers' means (`dF_hz`, `f0_st`, `bright_bark`, `clarity_db`, `f0iqr_st`).
- `CONFIG.HUE.sd`: 0.85 × the SD of `hue_s` (so the cohort spreads evenly along the path).
- `stable`: needs several takes per speaker of ≥ 60 s; `voiced_ratio` gives the clip length for a target in voice.

## Reproduce

```bash
cd research/voice-identity/tools
node breath.mjs --model v2                        # §1 (v1 for the old synth)
node neutral.mjs /tmp/neutral-x.json --set x      # §2-4, 14 speakers x 3 takes x 60 s, ~3 min (worker threads)
node neutral.mjs /tmp/neutral-old.json --set old  # the 8-speaker set (synth v1)
node neutral-stats.mjs /tmp/neutral-x.json        # §3, §4, §8 tables
node drivers15.mjs /tmp/neutral-x.json --old /tmp/neutral-old.json   # §5 in Node (old v15 vs v15.1 mapping)
node wavs.mjs /tmp/wav-x --set x --long 40        # WAVs for the page (scratch, never commit)
cd ../../.. && node tools/v15/render15.mjs job.json   # page renders -> vectors (job format at the top)
node tools/v15/drivers-page.mjs vec.json cell     # §5, §6 from the page's own traits
node tools/v15/idstats15.mjs vec.json [--len 40]  # §7
node tools/v15/video.mjs /tmp/wav-x/<clip>.wav    # §9
```
