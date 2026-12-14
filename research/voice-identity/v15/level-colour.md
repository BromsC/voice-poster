# v15.2 — recording level guard, no muddy colours

Before the real recording session (10–20 classmates for the CONFIG re-fit). All numbers are **synthetic voices**
(`tools/shape/synth.mjs`, the 14-speaker extended set of `neutral.md`, breath model v2).

## 1. Recording level

### What the page measures

- **level** (`level_dbfs`): median RMS of the voiced frames (the frames the traits use), dBFS, RMS re full scale 1 (a
  full-scale sine reads −3 dBFS — the synth's convention). From the frames analyse() already has (Parseval on the Hann-
  windowed spectrum), so it costs nothing.
- **noise** (`noise_dbfs`): 10th percentile of all frames — the room between phrases.
- **clip** (`clip_pct`): % of samples at or near full scale (|x| ≥ 0.98, any channel), on the audio as recorded / loaded.

The page's level reads **2.8 dB under the synth's nominal level** (the synth sets the RMS over vowel samples; the median
voiced frame also holds voiced consonants and transitions): a take made at "−25 dBFS" shows −27.8.

### Clarity drift against level — `node level.mjs out.json`, `node level.mjs --stats out.json`

14 speakers × 3 takes, the first 30 s, re-levelled with `voices.mjs atLevel()` (voice RMS at L, fixed −62 dBFS pinkish
room noise, clipped at full scale). Drift = |clarity(L) − clarity(−25)| ÷ the between-speaker SD of clarity (2.63 dB);
median over the 42 takes (as `neutral.md`). Hue index drift the same on s (between SD 0.90).

| voice RMS (dBFS) | page level, median (range) | noise floor | clarity drift, median (90th pct) | sign (clearer +) | hue index drift | samples ≥ 0.98, median (max) |
|---|---|---|---|---|---|---|
| −5 | −8.0 (−10.2 … −6.9) | −64.3 | 0.30 (0.47) | +0.29 | 0.25 | 3.254 % (4.259 %; 100 % of takes > 0.1 %) |
| −10 | −13.0 (−15.2 … −11.7) | −64.4 | 0.05 (0.11) | +0.05 | 0.04 | 0.300 % (0.526 %; 100 % of takes > 0.1 %) |
| −15 | −17.9 (−20.2 … −16.7) | −64.4 | 0.03 (0.07) | +0.02 | 0.02 | 0.005 % (0.071 %; 0 % of takes > 0.1 %) |
| −20 | −22.9 (−25.1 … −21.7) | −64.4 | 0.02 (0.05) | +0.02 | 0.02 | 0.000 % (0.003 %) |
| **−25** (reference) | −27.8 (−29.9 … −26.6) | −64.4 | 0 | 0 | 0 | 0 |
| −27.5 | −30.3 (−32.4 … −29.1) | −64.5 | 0.02 (0.05) | −0.03 | 0.02 | 0 |
| −30 | −32.8 (−34.9 … −31.6) | −64.5 | 0.07 (0.11) | −0.07 | 0.06 | 0 |
| −32.5 | −35.2 (−37.3 … −34.1) | −64.5 | 0.14 (0.19) | −0.14 | 0.11 | 0 |
| **−35** | **−37.7** (−39.7 … −36.5) | −64.5 | **0.25** (0.33) | −0.24 | 0.20 | 0 |
| −37.5 | −40.1 (−42.2 … −39.0) | −64.5 | 0.41 (0.54) | −0.39 | 0.31 | 0 |
| −40 | −42.6 (−44.6 … −41.4) | −64.5 | 0.66 (0.86) | −0.62 | 0.54 | 0 |
| −42.5 | −45.1 (−47.0 … −43.9) | −64.5 | 0.95 (1.29) | −0.91 | 0.80 | 0 |
| −45 | −47.5 (−49.4 … −46.4) | −64.6 | 1.26 (1.84) | −1.24 | 1.00 | 0 |

**Threshold: the median drift passes 0.25 SD at voice RMS −35.0 dBFS = page level −37.7 dBFS** (interpolated).
`CONFIG.LEVEL.quiet = −37.5` (the page's own scale, rounded towards safe).

**Direction (a correction to `neutral.md`)**: a quiet take reads **breathier**, not clearer. Once the room noise reaches
the 50 dB CPP floor it fills the valleys between the harmonics and CPP drops (mean CPP 21.05 dB at −25, 20.43 at −35,
19.41 at −40, 17.81 at −45). Edge softens and Hue moves towards orange / yellow.

### Level or signal-to-noise? — `node level.mjs --noise out2.json`, `--noise-stats`

The same takes with a louder room:

| voice / room (dBFS) | voice − room | page level | page noise | page SNR | clarity drift, median (90th pct) |
|---|---|---|---|---|---|
| −25 / −62 (reference) | 37 | −27.8 | −64.4 | 36.5 | 0.00 (0.00) |
| −25 / −57 | 32 | −27.8 | −59.5 | 31.7 | 0.07 (0.11) |
| −30 / −62 | 32 | −32.8 | −64.5 | 31.7 | 0.07 (0.11) |
| −25 / −52 | 27 | −27.7 | −54.5 | 26.8 | 0.25 (0.33) |
| −20 / −47 | 27 | −22.7 | −49.5 | 26.8 | 0.25 (0.33) |
| −35 / −62 | 27 | −37.7 | −64.5 | 26.8 | 0.25 (0.33) |
| −25 / −47 | 22 | −27.6 | −49.5 | 21.9 | 0.66 (0.86) |
| −40 / −62 | 22 | −42.6 | −64.5 | 21.9 | 0.66 (0.86) |

The drift depends **only on the signal-to-noise ratio**: identical at the same SNR whatever the level. So −37.5 dBFS is
right only for a room at about −62 dBFS (−64 on the page); in a noisier room a louder take drifts just as much. The page
therefore flags **quiet = level < −37.5 dBFS or level − noise < 27 dB** (page SNR at the 0.25 SD drift: 26.8 dB), and the
badge shows both: `level −31 dBFS · SNR 33 dB`.

### Clipping

The 0.1 % limit of the brief sits between voice RMS −15 (0.005 %, no take over) and −10 dBFS (0.3 %, every take over).
At −10 the clarity drift is only 0.05 SD, at −5 (3.3 % clipped) 0.30 SD: the warning comes early, before clipping costs
anything measurable — as it should for a live warning.

### On the page

- Recording badge: `● REC 24 s · voice 12.1 of 20 s · read on · level −31 dBFS · SNR 33 dB`, and below it
  **Too quiet: move closer to the mic** (quiet, as above, once 0.5 s of voice is in) and / or **Too loud: clipping**
  (> 0.1 % of the samples so far at |x| ≥ 0.98, counted on the raw PCM as it arrives). Both are over the take so far, the
  same numbers the saved voice keeps.
- Saved voices: `level_dbfs`, `noise_dbfs`, `clip_pct` in the traits (version 3: older records are recomputed on load).
  A small **QUIET** / **CLIPPED** flag in the readout (with the level) and on the Compare cards (and the compare sheet);
  never blocking.
- Traits CSV: `level_dbfs, noise_dbfs, clip_pct` after `voiced_ratio`. For the re-fit: drop or re-take quiet voices, or
  check that level − noise stays above 27 dB.
- End to end: `node tools/v15/recguard.mjs <wav dir>` plays a −40 / −25 / −10 dBFS take into Chromium's fake microphone
  and checks the badge, the saved traits and the flags.

## 2. No muddy colours

**Muddy** (the brief): OKLCH hue 50–130° with L < 0.80, or chroma < 0.75 of the gamut maximum at that L and h. In v15.1
three of the 14 voices (take 1, 40 s) had muddy colours, all three breathy: Hue puts breathiness at the warm end of the path
(68–105°), Chroma ← clarity took them down to 60 % of the gamut maximum, and the cusp blend (0.4) left them at L 0.69–0.79,
where yellow is olive.

| voice | hue | v15.1 low / mid / high (light paper) | v15.2 |
|---|---|---|---|
| twin-b | 85° | `#c06c44` `#c6a459` `#b0d66b` (brown, khaki) | `#f9a078` `#fac852` `#c2f944` |
| breathy-m | 105° | `#b28253` `#bcb76b` `#7bd880` (brown, olive) | `#fabd82` `#f6e943` `#3ee255` |
| breathy-f | 80° | `#dc5744` `#d5a95b` `#b0e36e` (mustard) | `#f13923` `#fbc871` `#b4fa43` |

### Chroma: option (a) — fixed high chroma, Loudness nudge only

- **(a) chosen.** `CONFIG.CHROMA = 0.9` of the gamut maximum at the colour's own L and h; Loudness ± 0.1 (soft 0.8 … loud
  1.0, `MOMENT.loudC`). The **Chroma driver switch is removed** (11 switches): it has no trait left.
- Why not keep clarity: Chroma was clarity a third time (u_chroma = 1 − u_edge exactly; Hue is 60 % clarity), so it added no
  identity, and it greyed exactly the voices Hue sends to the warm end — the two codes fought, and the result was mud.
  Breathiness stays visible twice: Edge (the dusty rim) and Hue.
- (b) needs a sex- and pitch-neutral trait with ICC ≥ 0.85 that is not already drawn. From `neutral.md` §3–4 only
  brightness re the formants (ICC 0.90, Point and 40 % of Hue — a third code again) and the clarity family (CPP, H1–H2,
  HNR: breathiness again, or pitch-bound) qualify; alpha ratio (0.81) and F0 IQR (0.79) fail the ICC. Nothing new to give.
- (c) a hue-dependent chroma floor would cancel the clarity coding exactly where the breathy voices sit (the warm end),
  keep it only for the clear, cool voices — a code that means something on half the wheel — and keep the triple coding.

### Lightness in the warm band (`CONFIG.WARM`)

A yellow is only clean near its own cusp (OKLCH yellow at h 100–110 has its most saturated point at L 0.91–0.96; at L 0.80
it is still mustard, at 0.85 olive-yellow — checked as swatches). So in the band h 50–130°:

- floor = max(0.81, cusp L of the hue − 0.04): h 60–85 → 0.81, h 90 → 0.82, 100 → 0.87, 105 → 0.89, 110 → 0.92;
- every L under top = max(0.88, floor + 0.04) is mapped linearly from [0.45, top] to [floor, top]: never darker than before,
  and the order is kept (higher voice, higher third, front vowel stay lighter, compressed);
- faded in over 15° on either side (35–50°, 130–145°) so no hue jumps; the same on light and dark paper (a voice keeps its
  colours), so yellows sit at L 0.88–0.92 on light paper too (over the old 0.88 cap: a lemon on cream is visible by its
  chroma; a mustard was the alternative);
- moment variants (vowel ± 0.05 L, loudness ± 0.1 chroma) are applied before the lift, so none of them is muddy either.

Outside the band nothing changes but the chroma (0.9 of max instead of 0.6–1.0 by clarity).

### Checks (`tools/v15/tests.mjs` on the extended set)

- no muddy colour over every palette colour of every voice in the folder (141 files: 14 speakers × takes, lengths, levels)
  × 3 colours + 75 moment variants × light / dark / 4 custom papers, measured on the drawn hex;
- no muddy colour with a Theme hue: 0–359° × 75 variants × light / dark × the lowest / highest, narrowest / widest voice;
- letters ≥ 4.5:1 on every box (same set);
- `node tools/v15/palettes.mjs <wav dir> 8-palettes-14.jpg`: the sheet below, v15.1 next to v15.2.

### Hue (unchanged) — page traits, mean of 3 takes, `drivers-page.mjs`

The hue mapping and the traits are untouched; before = 4aa0519 (v15.1), after = v15.2, same WAVs:

| | before | after |
|---|---|---|
| 30 s takes | low-m 171°, clear-m 181°, brightlo-m 216°, mid-m 241°, bright-m 243°, dark-f 248°, clear-f 249°, mid-f 253°, high-f 270°, twin-a 278°, low-f 291°, twin-b 68°, breathy-f 87°, breathy-m 105° | identical |
| within / between, span m / f, sex AUC | 18.4° / 74.5°, 293° / 200°, 0.67 | identical |
| 40 s takes (whole read) | low-m 173°, clear-m 179°, brightlo-m 220°, mid-m 239°, dark-f 246°, mid-f 247°, clear-f 248°, bright-m 251°, high-f 255°, twin-a 272°, low-f 302°, twin-b 69°, breathy-f 87°, breathy-m 105° | identical |
| within / between, span m / f, sex AUC | 15.8° / 74.0°, 292° / 201°, 0.63 | identical |

Targets (within ≤ 20°, between ≥ 70°, span ≥ 180° per sex, sex AUC ≤ 0.7): met, as before.

**Crowding (optional) — left for the re-fit.** 6 of 14 voices still share one 30° band (240–270°). A grid over
wBright 0.2–0.8 × sd 0.5–1.2 × an offset of s −0.6…0.6 (`tools/v15/huegrid.mjs`, on the page traits) finds settings that pass every
target with 3–4 voices per band, but all of them do it with sd 0.5–0.6: the normal CDF then pushes the three breathy
voices against the yellow end of the path (twin-b, breathy-f, breathy-m within 4–10° of each other at 95–105°; low-m and
clear-m 2° apart) and the sex AUC sits at 0.69. With 5 per band (wBright 0.4, sd 0.6–0.7) one voice leaves the cluster and
within-speaker Δh rises to 18.7°. That trades one crowd for another, on synthetic voices whose breath spread was set by hand.
`HUE.sd` comes from the real cohort anyway (0.85 × the SD of `hue_s` in the CSV).

## Images

- `7-wall-14.jpg`: the 14 voices, take 1, 40 s, full poster, default colour, light paper, in hue order.
- `8-palettes-14.jpg`: each voice's 3 colours (h · L · C printed) and their loudness variants (soft → loud), light and dark
  paper, with the v15.1 colours next to them (red slash = muddy).

## Reproduce

```bash
cd research/voice-identity/tools
node level.mjs /tmp/level-x.json && node level.mjs --stats /tmp/level-x.json          # §1 level table (~3 min)
node level.mjs --noise /tmp/noise-x.json && node level.mjs --noise-stats /tmp/noise-x.json   # §1 SNR table
node wavs.mjs /tmp/wav-x --set x --long 40                                             # WAVs (scratch, never commit)
cd ../../.. && node tools/v15/tests.mjs /tmp/wav-x                                     # incl. no mud, level flags
node tools/v15/recguard.mjs /tmp/wav-x                                                 # recorder guard, fake mic
node tools/v15/palettes.mjs /tmp/wav-x research/voice-identity/v15/8-palettes-14.jpg
```
