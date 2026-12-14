# Measurements

Every number in this file was **[measured]** in this repo on **synthetic voices** (limits: §9). Node v22, headless Chromium with
the page's own renderer (Playwright), 10 Dec 2026. Scripts are in [`tools/`](tools/); audio and JSON went to a scratch folder
and are not committed. To reproduce, see §10.

## 1. The synthetic set

8 speakers (from `docs/shape/` synth, extended in `tools/voices.mjs`) × 3 takes × 3 levels (−40 / −25 / −10 dBFS) × 6 lengths
(3, 6, 10, 15, 20, 30 s, prefixes of the same 30 s take) = 432 analyses.

| speaker | F0 Hz | vocal-tract scale | tilt | breath | syll/s | pitch range | pause | designed to test |
|---|---|---|---|---|---|---|---|---|
| low-m | 95 | 1.08 | .45 | .05 | 3.8 | .8 | 1.2 | low, dark, slow |
| mid-m | 125 | 1.00 | .20 | .15 | 4.6 | 1.2 | 1.0 | average male |
| bright-m | 150 | 0.95 | .05 | 0 | 5.6 | 1.6 | 0.7 | bright, fast, lively |
| low-f | 185 | 0.87 | .50 | .30 | 4.0 | .7 | 1.4 | dark, breathy, slow |
| mid-f | 220 | 0.84 | .15 | .10 | 5.0 | 1.4 | 0.9 | average female |
| high-f | 270 | 0.80 | .30 | .20 | 6.0 | 1.0 | 0.8 | high, fast |
| twin-a | 220 | 0.92 | as mid-f | | | | | same F0 as mid-f, longer tract |
| twin-b | 125 | 1.00 | .20 | .45 | 3.6 | 1.2 | 1.0 | as mid-m but breathy and slow |

Take-to-take jitter per speaker: F0 ±0.7 st, rate ±8 %, tilt ±.05, breath ±.03, range ±10 %, tract ±1.5 %, pause ±10 %.
Levels: the take is re-levelled, a −62 dBFS pinkish noise floor is added, and the result is clipped at ±1. Rendered at 48 kHz and decimated to 16 kHz for the tool.

## 2. Trait stability (`tools/stats.mjs`)

Columns:
- **ICC**: ICC(1) over 8 speakers × 3 takes.
- **within/between SD**: within-speaker SD divided by the SD of the speaker means (lower is better).
- **drift**: |mean difference| in between-speaker SDs.
- **s to stable**: the shortest length whose drift from 30 s is < 0.25 SD.

Extractors:
- `tool.*`: the current `analyse()`, extracted from `docs/index.html` and run as is.
- `dsp.*`: `docs/shape/dsp.js` and extras at 48 kHz.
- `lean.*`: the proposed extractor (`tools/lean.mjs`), computed on top of the tool's 16 kHz frames.

| feature | ICC ref (−25 dBFS, 30 s, 3 takes) | within/between SD | ICC all levels | drift 6 s vs 30 s | drift −40 vs −25 | drift −10 vs −25 | s to stable |
|---|---|---|---|---|---|---|---|
| F0 median (st re 100 Hz), current autocorr `tool.medHz` | 0.98 | 0.14 | 0.99 | 0.03 | 0.00 | 0.00 | 3 |
| syllable rate, current detector `tool.toolRate` | 0.46 | 1.08 | -0.01 | 1.46 | 7.49 | 0.10 | >30 |
| silence share, current `tool.silence` | 0.39 | 1.24 | -0.10 | 1.44 | 11.76 | 0.12 | >30 |
| brightness (centroid 0..1), current `tool.meanBright` | 0.93 | 0.28 | 0.24 | 0.39 | 2.55 | 0.09 | >30 |
| mean loudness 0..1 (per-clip), current `tool.meanLoud` | 0.59 | 0.84 | -0.04 | 1.47 | 5.63 | 1.17 | >30 |
| F0 median (st), YIN `dsp.f0st` | 0.98 | 0.14 | 0.99 | 0.03 | 0.00 | 0.00 | 3 |
| F0 IQR (st), YIN `dsp.f0iqr` | 0.44 | 1.14 | 0.56 | 1.26 | 0.05 | 0.02 | >30 |
| formant dispersion (Hz), LPC 48k `dsp.dF` | 0.97 | 0.17 | 0.63 | 0.06 | 0.21 | 0.07 | 6 |
| alpha ratio (dB) `dsp.alpha` | 0.82 | 0.46 | 0.79 | 0.73 | 0.44 | 0.12 | >30 |
| CPP (dB) `dsp.cpp` | 0.95 | 0.24 | 0.96 | 0.18 | 0.10 | 0.01 | 15 |
| centroid of top 30 dB (Bark) `dsp.centBark` | 0.95 | 0.24 | 0.90 | 0.40 | 0.32 | 0.24 | 20 |
| H1-H2 (dB, uncorrected) `dsp.h1h2` | 0.86 | 0.41 | 0.87 | 0.46 | 0.12 | 0.05 | >30 |
| LTAS slope (dB/oct) `dsp.ltasSlope` | 0.94 | 0.25 | 0.83 | 0.34 | 0.68 | 0.59 | >30 |
| MFCC c1 (top 30 dB) `dsp.mfcc1` | 0.96 | 0.21 | 0.96 | 0.14 | 0.11 | 0.04 | 6 |
| MFCC c2 `dsp.mfcc2` | 0.94 | 0.24 | 0.95 | 0.43 | 0.11 | 0.04 | 20 |
| onset rate (/s VAD), spectral flux `dsp.onsetRate` | 0.85 | 0.43 | -0.02 | 0.69 | 4.20 | 1.59 | >30 |
| loudness spread (dB SD, voiced) `dsp.loudSD` | 0.93 | 0.28 | 0.40 | 0.51 | 1.45 | 0.38 | >30 |
| pause ratio (VAD) `dsp.pauseRatio` | 0.53 | 0.93 | 0.61 | 1.33 | 0.53 | 0.28 | >30 |
| nPVI of inter-onset intervals `dsp.npvi` | 0.59 | 0.83 | 0.41 | 1.76 | 0.96 | 0.66 | >30 |
| F0 median (st), lean `lean.f0st` | 0.98 | 0.14 | 0.99 | 0.03 | 0.00 | 0.00 | 3 |
| F0 IQR (st), lean `lean.f0iqr` | 0.51 | 0.98 | 0.61 | 0.95 | 0.10 | 0.28 | >30 |
| formant dispersion (Hz), lean LPC 16k `lean.dF` | 0.96 | 0.21 | 0.95 | 0.05 | 0.09 | 0.08 | 6 |
| alpha ratio (dB), lean `lean.alpha` | 0.80 | 0.50 | 0.82 | 0.67 | 0.30 | 0.08 | >30 |
| CPP (dB), lean `lean.cpp` | 0.93 | 0.27 | 0.95 | 0.19 | 0.04 | 0.05 | 15 |
| brightness: centroid of top 30 dB (Bark), lean `lean.centBark` | 0.91 | 0.31 | 0.92 | 0.44 | 0.21 | 0.09 | 20 |
| syllable nuclei /s, lean (prominence 3 dB) `lean.nucRate` | 0.86 | 0.41 | 0.65 | 0.91 | 1.02 | 0.50 | >30 |
| pause ratio, lean (abs. gate) `lean.pauseRatio` | 0.32 | 1.45 | 0.12 | 2.40 | 3.59 | 1.92 | >30 |

| speaker | lean.f0st | lean.f0iqr | lean.dF | lean.alpha | lean.cpp | lean.centBark | lean.nucRate | tool.toolRate |
|---|---|---|---|---|---|---|---|---|
| low-m | -1.94 / -0.41 / -1.02 | 1.62 / 1.87 / 1.35 | 945 / 886 / 947 | -18.62 / -18.15 / -18.17 | 22.97 / 22.02 / 22.68 | 5.01 / 5.05 / 5.17 | 3.68 / 3.33 / 3.26 | 3.88 / 3.87 / 3.87 |
| mid-m | 3.41 / 4.80 / 5.85 | 2.18 / 2.64 / 2.81 | 977 / 991 / 1023 | -15.34 / -14.65 / -15.69 | 21.75 / 20.64 / 19.71 | 6.03 / 6.04 / 5.91 | 3.87 / 3.56 / 4.11 | 4.10 / 4.10 / 4.17 |
| bright-m | 9.87 / 7.53 / 8.53 | 3.58 / 3.89 / 1.85 | 1083 / 1070 / 1022 | -14.69 / -16.49 / -15.24 | 18.73 / 18.90 / 20.04 | 6.35 / 5.73 / 6.18 | 4.04 / 4.03 / 4.25 | 4.22 / 4.16 / 3.99 |
| low-f | 10.63 / 10.21 / 11.00 | 1.43 / 1.47 / 0.94 | 1131 / 1156 / 1167 | -11.69 / -14.45 / -13.89 | 18.70 / 18.27 / 18.47 | 7.60 / 6.88 / 7.16 | 4.04 / 4.02 / 3.86 | 3.98 / 3.80 / 3.75 |
| mid-f | 15.09 / 14.12 / 14.68 | 2.85 / 2.43 / 2.54 | 1187 / 1175 / 1171 | -14.94 / -13.96 / -13.81 | 15.55 / 17.45 / 17.18 | 6.51 / 6.73 / 6.85 | 4.53 / 4.44 / 4.45 | 4.28 / 3.90 / 3.88 |
| high-f | 17.06 / 18.14 / 17.43 | 2.49 / 2.02 / 2.05 | 1244 / 1236 / 1216 | -12.22 / -12.15 / -11.93 | 15.51 / 15.43 / 15.57 | 7.15 / 7.45 / 7.30 | 4.73 / 4.55 / 4.55 | 4.31 / 3.90 / 4.05 |
| twin-a | 15.17 / 14.14 / 14.37 | 2.85 / 2.63 / 1.91 | 1077 / 1075 / 1072 | -14.74 / -15.72 / -15.04 | 15.83 / 16.59 / 16.70 | 6.54 / 6.20 / 6.52 | 3.99 / 4.21 / 4.18 | 4.28 / 3.81 / 3.77 |
| twin-b | 2.85 / 4.91 / 5.22 | 2.08 / 2.80 / 2.82 | 985 / 999 / 1015 | -16.42 / -13.63 / -14.69 | 20.46 / 19.74 / 19.56 | 6.33 / 6.73 / 6.49 | 3.10 / 3.56 / 3.54 | 3.49 / 3.66 / 3.66 |

Compute per 30 s clip (Node v22.23.5, median of 72): current analyse() 562 ms · dsp.js (48 kHz, 10 ms hop) 1379 ms · extras 95 ms · lean traits on top of analyse() 100 ms
Current seed (hash of frame count, median Hz, syllable rate): distinct seeds per take over 18 versions of the same take (6 lengths × 3 levels): median 18 of 18; same-speaker takes sharing a seed: 0 of 8.

How to read it:
- **Speaker traits** (ICC ≥ 0.85, level-free, stable within 20 s): F0 median, ΔF, CPP, brightness (centBark). nucRate is next (0.86) but drifts with level (1.0 SD at −40 dBFS).
- **Current tool features**: syllable rate, silence share and mean loudness do not hold across level. Their all-level ICC is ≤ 0: at −40 dBFS the per-clip silence mask changes. These three feed the current seed and the organisms' growth.
- `tool.meanBright` has ICC 0.93 at one level but only 0.24 across levels: the per-clip normalisation (99.5th percentile, 50 dB window) moves it.

## 3. Compute (30 s clip, median of 72 runs)

| step | ms |
|---|---|
| current `analyse()` (16 kHz, 20 ms frames) | 562 |
| lean traits on top (LPC ΔF, CPP, centBark, nuclei, gate) | 100 |
| **total proposed** | **≈ 660** (budget 1000) |
| `docs/shape/dsp.js` fingerprint (48 kHz, 10 ms hop) | 1379 (over budget) |

All features are deterministic: the same input gives the same output, and there are no random numbers.

## 4. Seed fragility (current tool)

`seed = hash(N, medHz, rate) ^ variation`:
- Across 18 versions of the same take (6 lengths × 3 levels), the median number of distinct seeds is **18 of 18**.
- Different takes of the same speaker never share a seed (0 of 8 speakers).

Every organism that calls `rng()` for layout therefore draws a different poster for the same person.

## 5. Claim 6: syllable counter on a steady vowel (`tools/ripple.mjs`)

A 4 s steady /a/ (plus 1 s lead) with a 3 Hz level ripple of ±r dB. The true syllable rate is 0.25 /s: one vowel in 4 s.

| ripple | current tool (syl/s) | lean nuclei (/s) |
|---|---|---|
| 0 dB | 3.75–3.85 | 0.25 |
| ±0.5 dB | 3.00–3.04 | 0.25 |
| ±1 dB | 3.00–3.04 | 0.25 |
| ±2 dB | 3.00–3.04 | 3.03 |
| ±4 dB | 2.43–3.00 | 3.03 |

The current counter finds about 3–4 "syllables" per second in one held vowel even with no ripple at all (the code-read claim said about 5). The lean counter (3 dB prominence) is right up to ±1 dB, but it also counts a ±2 dB tremolo. Real tremolo depth is not checked here.

## 6. Can a voice be told by its poster? (`tools/render.mjs` → `tools/idstats.mjs`)

Each render is reduced to a 24 × 34 ink-coverage image; distance = 1 − Pearson r. Data: 8 speakers × 3 takes at −25 dBFS / 30 s, with each organism at its defaults.

Columns:
- **still ID**: leave-one-out nearest neighbour is the same speaker; chance = 2/23 = 9 %.
- **W/B**: median within-speaker / median between-speaker distance (lower is better).
- **early ID @p**: the partial frame at playback share p, matched to the other takes' finals.
- **~final @p**: r between the partial frame and its own final.
- **robust**: take 1 at 6 s, 15 s, −40 and −10 dBFS, matched to takes 2–3 (32 cases).

| organism | still ID | W/B | early 25 % | 50 % | 75 % | ~final 25 % | 50 % | 75 % | robust |
|---|---|---|---|---|---|---|---|---|---|
| Branching (growth) | 4 % | 1.00 | 21 % | 4 % | 4 % | 0.42 | 0.63 | 0.85 | 28 % |
| Colonies (bloom) | 8 % | 1.04 | 8 % | 17 % | 4 % | 0.49 | 0.70 | 0.86 | 16 % |
| Colony stack | 8 % | 0.95 | 17 % | 25 % | 17 % | 0.52 | 0.70 | 0.87 | 6 % |
| Bodies | 8 % | 1.11 | 8 % | 17 % | 17 % | 0.52 | 0.72 | 0.92 | 13 % |
| Fungus | 8 % | 1.19 | 17 % | 13 % | 4 % | 0.62 | 0.78 | 0.93 | 22 % |
| Shell | 8 % | 1.09 | 13 % | 25 % | 8 % | 0.14 | 0.26 | 0.54 | 19 % |
| Forms | 4 % | 1.00 | 8 % | 4 % | 4 % | 0.57 | 0.75 | 0.90 | 6 % |
| Chladni | 25 % | 0.66 | 13 % | 13 % | 13 % | 0.06 | 0.06 | 0.06 | 28 % |
| Spectrogram | 46 % | 0.44 | 25 % | 17 % | 33 % | 0.37 | 0.57 | 0.79 | 44 % |
| **proposed, grow-out** | **75 %** | 0.16 | 13 % | 13 % | 25 % | 0.39 | 0.63 | 0.85 | **72 %** |
| **proposed, fill** | **75 %** | 0.14 | 75 % | 83 % | 75 % | 0.94 | 0.98 | 1.00 | **72 %** |
| **proposed, hybrid** | **75 %** | 0.15 | 38 % | 42 % | 58 % | 0.85 | 0.93 | 0.97 | **72 %** |

The 25 % of proposed cases that fail are mostly twin pairs and mid-m / twin-b, which differ only in breath and rate (`evidence/03`).
Coverage images ignore colour and fine texture, so the method is strict: humans may tell more apart.

Evidence:
- `evidence/01-current-tool-2x2.jpg`: the current tool (Colonies G 2.5 / C 2 and Forms), low-m and mid-f, takes 1–2. The same person looks different on each take.
- `evidence/02-proposed-2x2.jpg`: the same voices with the proposed body.
- `evidence/03-proposed-8x3-takes.jpg`: all 8 speakers × 3 takes.
- `evidence/04-growth-models.jpg`: Colonies, Stack, grow-out and fill at 25 / 50 / 75 / 100 %.
- `evidence/08-robustness-length-level.jpg`: Colonies vs proposed at 6 / 15 / 30 s and −40 / −25 / −10 dBFS.

## 7. Last video frame vs PNG (`tools/finalframe.mjs`)

The on-screen p5 frame is compared with `renderFull()` (the PNG path) at playback 0.9999 and after `stop()`. Video export records about 700 ms after `stop()`.

| settings | end frame vs PNG: mean abs. diff (/255), % px > 8 | after stop vs PNG |
|---|---|---|
| v14 defaults (Colonies) | 13.7, 24 % | 23 % |
| v14 + IPA highlights + captions | about 12 % px | |
| glow 0, pulse 0, no live strip, captions off | 0.11, 0 % | 0 % |

Proposed tolerance: mean abs. diff ≤ 1/255 and < 0.5 % of pixels > 8/255.

## 8. Colour (`tools/palette.mjs`)

Palettes for take 1 of each speaker. Columns:
- **h0**: base hue.
- **spread**: analogous hue offset.
- **boxes / letters**: hex values.
- **min box–paper**: WCAG contrast of the weakest box against paper.

| speaker | h0 | spread | light paper: box / letter ×3 | min box–paper light | dark |
|---|---|---|---|---|---|
| low-m | 276° | 32° | #0080c7/#1b0b00 · #544fff/#ffefb1 · #b856ff/#152200 | 3.32 | 4.87 |
| mid-m | 327° | 38° | #7233f8/#e9e75a · #e823ef/#002707 · #fb6490/#003833 | 2.62 | 4.77 |
| bright-m | 342° | 55° | #7658e9/#fffc8f · #f159c1/#003321 · #f39275/#004655 | 2.10 | 4.85 |
| low-f | 45° | 29° | #e93d5c/#001919 · #f17d44/#00394b · #f5b351/#004c95 | 1.68 | 4.72 |
| mid-f | 350° | 46° | #a067dd/#141d00 · #e87cb1/#003d2e · #eca38e/#004e5e | 1.89 | 4.89 |
| high-f | 22° | 42° | #e459bd/#002e1b · #e78482/#003e42 · #f0bf91/#005689 | 1.54 | 5.82 |
| twin-a | 352° | 46° | #a464de/#111b00 · #e87aad/#003c2f · #eda58e/#004f60 | 1.86 | 4.87 |
| twin-b | 341° | 37° | #972aea/#d0f87a · #ee31bc/#002516 · #f76973/#003537 | 2.67 | 4.63 |

Results:
- **Letter on box:** all 96 checks pass ≥ 4.5:1 (8 speakers × 2 takes × 2 papers × 3 colours), including the four moment-nudged variants of each box; the minimum is 4.50:1.
- **Hue stability:** the median |Δh0| between takes of one speaker is 17°; between speakers it is 41°.
- **Box on light paper:** as low as 1.44:1 across all takes (light orange on cream). This fails the 3:1 asked of graphic objects, so an open item.
- **Clustering:** 4 of 8 speakers fall in 327–352°. mid-f and twin-a get almost the same palette, because colour uses no ΔF. Their shapes differ (SIZE).

Evidence: `evidence/05-speaker-palettes.jpg` (swatches, light and dark, with nudged moments), `evidence/06-proposed-colour-posters.jpg` (hybrid body with palette highlights, light and dark paper).

## 9. Limits of synthetic voices

- **Within-speaker spread is chosen, not measured.** Take jitter (±0.7 st and so on) is a guess. Real take-to-take variation, especially across days, moods, rooms and devices, is likely larger [lit: Lavan19PBR, Pierce21]. ICCs here are upper bounds.
- **Correlated traits.** In this set F0 correlates with CPP (r = −0.99) and ΔF (0.92). Real ΔF and F0 decorrelate within a sex [lit: Pisanski14]. Whether 5 traits give 5 independent axes on real voices is unknown.
- **No language, text or emotion effects.** The synth babbles. Swedish vs English, reading vs talking, and calm vs excited are not modelled. The nuclei rate is most exposed [lit: Pellegrino11].
- **nucRate counts fewer nuclei than the designed rate** (e.g. high-f 4.6 vs 6.0 nominal): synthetic syllables are smoother than real ones. The bounds (2.5–5.5) are therefore provisional.
- **No real microphone.** There is no AGC, noise suppression, room reverb or phone codec. The −40 dBFS case only lowers level against a fixed floor.
- **Image ID** compares ink-coverage thumbnails, not human judgement.

All trait bounds and the hue path must be re-set from real recordings (protocol in README §G) before they are trusted.

## 10. Reproduce

The tools measure the **v14 tool** (`docs/v14-stack.html`; `docs/index.html` is v15 since 6a9921a, so they no longer read
it). `wavs.mjs` without `--set` writes this 8-speaker set (synth breath model v1, unchanged). The v15.1 extended set and
its measurements: `v15/neutral.md`.

```bash
cd research/voice-identity/tools
node wavs.mjs /tmp/vp-wav                        # synthetic WAVs + index.json (scratch, never commit)
node measure.mjs /tmp/vp-measure.json            # 432 analyses, ~10 min
node stats.mjs /tmp/vp-measure.json              # §2-§4 tables
node ripple.mjs                                  # §5
node render.mjs job.json                         # contact sheets / vectors (job format at top of file)
node idstats.mjs vec.json                        # §6 (vec.json from render.mjs with "vectors")
node finalframe.mjs /tmp/vp-wav/<file>.wav       # §7
node palette.mjs /tmp/vp-wav/index.json /tmp/pal.html   # §8 swatches (+ pal.json)
node inventory.mjs > /tmp/inv.json && node ui-inventory.mjs /tmp/inv.json   # inventory for ui-plan.md
```
