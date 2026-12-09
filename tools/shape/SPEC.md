# Voice Shape: spec (source of truth)

Tool at `docs/shape/` → https://bromsc.github.io/voice-poster/shape/ (calibration: `.../shape/calibrate.html`).
Separate from the v<N> chain. Sections 0–9 are the brief as agreed with Caspar; **section 10 lists every place the
implementation differs from it and why** (keep it updated). All constants live in `docs/shape/config.js`.

Tests: `node --test tools/shape/` (all must pass before every push).

---

## 0. What it is (decided with Caspar)
- **Layout:** a 2D point cloud on light paper. Each point is a solid-colour "highlight" rectangle with one typed glyph inside, in a contrasting colour.
- **Glyph toggle:** IPA / Geometric / None. Glyphs must be real font characters, never drawn shapes.
- **Input:** two modes, live mic and voice file, sharing one analysis pipeline.
- **Uniqueness is layered:**
  - The speaker's stable voice fingerprint sets the BASE FORM, so the same person gives a related shape every time.
  - Pitch, absolute loudness and onsets MOVE the points.
  - Vowel quality COLOURS the highlights.
- **Over time:** it animates with the audio, then settles into a still that exports as PNG and SVG.
- **Core principle:** every visual parameter is driven by one named voice feature, mapped against FIXED absolute bounds.
  - No per-clip normalisation (no percentiles).
  - No `Math.random` and no seeded RNG anywhere.
  - No presets.

## Files
```
docs/shape/index.html          UI, p5 instance mode, rendering, export
docs/shape/config.js           every constant (CONFIG)                          [added, see 10]
docs/shape/dsp.js              pure ES module: FFT, analyseFrame(), fingerprint accumulator (no DOM, no Web Audio)
docs/shape/form.js             pure: fingerprint -> body + Chladni field + homes; physics step; settle
docs/shape/look.js             pure: OKLab/OKLCH <-> sRGB, gamut clip, highlight colour, glyph colour, sound class -> glyph
docs/shape/frames-worklet.js   AudioWorklet that only forwards samples to the main thread
docs/shape/calibrate.html      calibration + uniqueness page (section 8)
docs/shape/fonts/              self-hosted woff2 (+ OFL licences)
tools/shape/SPEC.md            this file
tools/shape/synth.mjs          synthetic voice generator for tests
tools/shape/*.test.mjs         node --test tools/shape/   (tools/shape/index.js makes the directory form work)
tools/shape/render.js          Playwright contact sheets (dev only)
```
Libraries: p5.js 1.11.1 from cdnjs in instance mode; no other runtime libraries. Drawing goes through p5's
`drawingContext` (native `fillRect` / `fillText`, batched by colour). Target ≥ 50 fps with 1000 points.

## 1. Analysis contract (identical for live and file)
**Framing**
- Use `new AudioContext({sampleRate: 48000})` and mix down to mono.
- Frames are 2048 samples with a Hann window, and the hop is 480 samples (10 ms).
- One pure function, `analyseFrame(frame, state)`, returns the features.
- The simulation steps ONCE per analysis frame (dt = 0.01 s), never per draw frame. Same file in → bit-identical still out.

**Live mode**
- Call `getUserMedia({audio: {echoCancellation: false, noiseSuppression: false, autoGainControl: false}})`.
- The worklet posts sample blocks to a ring buffer on the main thread.
- Every 480 new samples, run `analyseFrame` on the last 2048.

**File mode**
- Load the file by drop or picker (wav/mp3/m4a/ogg) and run `decodeAudioData`.
- Walk the decoded buffer at the same hop through the same `analyseFrame`. Do this in chunks with a progress bar so the UI stays responsive.
- Then play it with an `AudioBufferSourceNode`. The visual reads the frame index from the audio clock.

**Features per frame**
- **Level:** L = 20·log10(RMS) in dBFS.
  - Noise floor: the median level of the first 0.5 s (live) or the file's 10th percentile.
  - The floor is device calibration for GATING ONLY. Never scale by it.
- **F0 by YIN**, run on a 16 kHz decimated copy (with an anti-alias FIR).
  - Threshold 0.10, parabolic interpolation, range 60–500 Hz.
  - conf = 1 − d′(τ*).
  - Octave guard against the running median.
  - st = 12·log2(F0/100).
- **Voiced** = conf > 0.8 && L > floor + 12 dB, with 3-frame hysteresis.
- **Onsets:** log-magnitude spectral flux SF.
  - An onset needs SF > median(SF over ±250 ms) + δ, a local maximum, and L > floor + 10 dB.
  - prominence = SF − threshold.
  - A steady vowel must give 0 onsets.
- **Formants F1–F4 by LPC**, on voiced frames only (otherwise null).
  - Input: a 12 kHz decimated copy with pre-emphasis 0.97.
  - Order 14, autocorrelation + Levinson–Durbin.
  - Find formants from the roots (or by peak-picking the envelope). Keep bandwidth < 400 Hz.
- **Spectral features:**
  - flatness (power spectrum, 0–1);
  - centroid in Bark;
  - MFCC c1–c4 (26 mel bands, 50–8000 Hz, log, DCT-II);
  - alpha ratio (dB energy in 1–5 kHz minus 50 Hz–1 kHz);
  - CPP (cepstral peak in the 2–16.7 ms quefrency band above a linear regression line, in dB).
- **Bark** = 26.81·f / (1960 + f) − 0.53.

## 2. Fingerprint (sets the base form)
**Accumulation**
- Accumulate over voiced frames only.
- Use a Welford running mean and variance, and a 0.25-semitone histogram for F0.

**Normalisation**
- Absolute features: u = clamp((x − lo)/(hi − lo), 0, 1).
- Cohort features: u = ½(1 + tanh(z/2)), with z = (x − μ)/σ taken from `CONFIG.COHORT`.

| key | raw feature | bounds → u |
|---|---|---|
| f0 | median F0 | 60–500 Hz (in semitones) |
| f0iqr | IQR of F0 | 1–8 st |
| dF | formant dispersion, median of (F4 − F1)/3 over frames with 4 valid formants | 875–1350 Hz |
| tilt | mean alpha ratio | −30 to −5 dB |
| cpp | mean CPP | cohort z |
| mfcc1..4 | mean c1..c4 | cohort z |
| cent | mean centroid | 8–15 Bark |
| rate | prominent onsets per second of voiced/VAD time | 2–7 /s |

**Blending and easing**
- Prior blend: f̂ = (n₀·prior + n·run)/(n₀ + n), where n is the number of voiced frames, n₀ = 300 and prior = u 0.5.
- The drawn fingerprint F eases toward f̂ with τ = 3 s.
- The UI says "provisional" until 15 s of voiced speech has been heard.

**Live mode**
- Use exponential forgetting with a 60 s half-life, so a new speaker re-converges.
- **Freeze** locks it.

**File mode**
- Use the same progressive fingerprint during playback, so the form grows into the speaker.
- The still uses the fingerprint at the end of the file.

## 3. Form: fingerprint → base shape (every mapping continuous)
| fingerprint | visual parameter | formula |
|---|---|---|
| dF (vocal-tract length) | superformula symmetry m | 4 + 6u; compute r at the two nearest EVEN m and lerp by the fraction |
| tilt | n1 | 12 − 10u |
| cpp | n2 = n3 | 1.5 + 4.5u |
| f0 | aspect (y scale) | 0.75 + 0.6u (higher voice → taller) |
| mfcc1..4 | silhouette wobble | R·(1 + 0.12·Σ_k (2u_k − 1)·cos(kθ + φ_k)), with fixed constants φ_k |
| cent | Chladni mode index μ | 2.5 + 4.5u |
| f0iqr | secondary-mode weight w2 | 0.1 + 0.4u |
| rate | point budget N | round(density · (250 + 100·rate)) |

**Superformula**
- r(θ) = (|cos(mθ/4)|^n2 + |sin(mθ/4)|^n3)^(−1/n1), with a = b = 1.
- Normalise so that max R = 1. Body radius = `CONFIG.BODY` (0.42 × poster width), centred on the poster.

**Chladni field** (in body coordinates x, y ∈ [−1, 1], before the aspect scale)
- w_{n,k}(x, y) = cos(nπx)·cos(kπy) − cos(kπx)·cos(nπy).
- Let a = ⌊μ⌋ and fr = μ − a. Then:
  W = (1 − w2)·[(1 − fr)·w_{a,a+2} + fr·w_{a+1,a+3}] + w2·w_{a+1,a+2}

**Homes** (no RNG, append-only)
- For point i: θ_i = i · 2.39996323 rad (golden angle) and ρ_i = sqrt(radicalInverse₂(i + 1)).
  - This fills the body evenly from the first points, rather than growing outward from the centre.
- p_i = ρ_i·R(θ_i)·(cos θ_i, sin θ_i).
- Run 12 gradient-descent steps on W² from p_i, clamped inside the body.
- h_i = lerp(p_i, relaxed, `CONFIG.PULL` = 0.8).
- N is NOT part of the home formula: emitting a new point never moves earlier ones.
- Recompute the homes at most every 100 ms while F eases. Points follow by springs.

## 4. Motion (moment to moment)
**Emission**
- Points appear in index order. Rate = K_v·voiced + K_o·prominence at onsets.
- File mode: choose K from the pre-analysis so the whole file emits exactly N points.
- Live mode: use a default K (about N points per 20 s of speech). Once N is reached, slot i mod N is reused and the old point fades out over 1 s.
- A point's colour and glyph are fixed at its emission frame, by the sound of that moment.

**Physics** (per point, semi-implicit Euler, dt = 0.01)
- a = k·(target − x) − c·v + F_hop + F_onset, with k = 40 and c = 2√k while sound is playing.
- **Pitch → angle** (octave = 180°):
  - For points ACTIVE in the last 1.5 s, target = centre + Rot(φ)·(h − centre) + m.
  - φ = `CONFIG.SWIRL`·(π/12)·Δst, where Δst = st − (the speaker's own median st). Voiced frames only.
  - Rising pitch turns counter-clockwise.
- **Loudness → hop:**
  - Γ = 10^((L − L_lift)/20), with L_lift = −35 dBFS (device calibration, set in the debug panel).
  - F_hop = σ0·sqrt(max(0, Γ − 1))·(smooth hash value-noise of (i, frame), plus an outward radial bias).
  - A whisper (Γ < 1) gives crisp nodal lines. A shout scatters points outward. Loudness changes FORM, not just timing.
- **Onset → impulse:** Δv = J·prominence·unit(x − centre), for points emitted within ±50 ms of the onset.
- **Memory:**
  - While active: m ← m + λ·((x − h) − m)·dt, with λ = 2/s. After that, m is frozen.
  - The still therefore keeps how each moment was said.

**Settle**
- Triggered at the end of the file, or by Freeze in live mode.
- Switch off the audio forces and ramp c from 2√k to 6√k over 2 s.
- Then snap to h + m and mark the still.
- "Render still" (the whole file through the sim with no playback) must give the IDENTICAL still.

## 5. Colour (highlights)
**Vowel colour**
- For a voiced frame with valid F1/F2:
  - u1 = Bark F1, normalised over 250–1000 Hz.
  - u2 = Bark F2, normalised over 600–2800 Hz.
- In Oklab: a = C·(2u2 − 1) and b = C·(1 − 2u1), rotated by a global `HUE_ROT`.
  - L = 0.74.
  - C = 0.16 − 0.10·clamp(flatness/0.5) (fricatives come out muted).
- On unvoiced frames, or when formants are missing: use the (a, b) of the last valid vowel, with C still from flatness.

**Modes**
- **Vowel triad** (default): three anchors, which are the formula evaluated at /i/ (F1 280, F2 2250), /a/ (750, 1250) and /u/ (300, 750). Each point takes the anchor of the nearest corner (argmax of the barycentric weight).
- **Continuous:** the formula used directly.

**Gamut and art direction**
- Gamut: lower C until the colour is inside sRGB.
- `HUE_ROT` is one global art-direction constant, not per speaker. Pick a default that makes the three anchors read as three distinct highlighter colours on paper.

**Glyph colour**
- Start from the Oklab complement (−a, −b) and flip L: if the highlight has L ≥ 0.6, the glyph gets L 0.28, otherwise 0.95.
- Move L further away until the WCAG 2 contrast ratio is ≥ 4.5. Implement the ratio yourself; don't use an APCA library.

**Paper:** `#F7F5F0` (in CONFIG).

## 6. Glyphs (toggle: IPA / Geometric / None)
The sound class is decided per emission frame, with no ASR.

| class | detection | IPA symbols |
|---|---|---|
| vowel | voiced, conf > 0.8, F1/F2 valid | nearest IPA vowel in (Bark F1, Bark F2) from a cardinal-vowel target table covering the whole chart: i y ɨ ʉ ɯ u ɪ ʏ ʊ e ø ɘ ɵ ɤ o ə ɛ œ ɜ ɞ ʌ ɔ æ ɐ a ɶ ɑ ɒ |
| voiceless fricative | unvoiced, flatness > 0.3, L > floor + 10 dB | centroid > 6 kHz → s; 3–6 kHz → ʃ ɕ ç; otherwise f θ h x χ ħ ɬ ɸ (by centroid bin) |
| voiced fricative | voiced, plus a high-band (> 3 kHz) energy ratio above a threshold | z ʒ v ð ʝ ɣ ʁ ʕ ɦ ɮ β |
| nasal | voiced, centroid < 1 kHz, weak above 1 kHz | m n ŋ ɲ ɳ ɴ ɱ (chosen by F2) |
| plosive | onset within 50 ms after a near-floor closure of ≥ 30 ms | burst centroid low → p b; mid → k g q ɢ; high → t d ʈ ɖ c ɟ; no burst → ʔ |
| other voiced | none of the above | chosen deterministically by (i·φ + fingerprint) so the whole chart appears: ɹ ɾ ʀ r l ʎ ʟ j w ɰ ɺ ɽ ʋ ɻ ʘ ǀ ǃ ǂ ǁ ɓ ɗ ʄ ɠ ʛ ʙ ʜ ʢ ʡ |

- **Geometric mode** uses the same classes: vowel ●, voiceless fricative △, voiced fricative ▲, nasal ■, plosive ◆, other ○. All are real Unicode characters.
- **None mode** shows blank highlights of the same box size.
- **Box size:** the glyph em = 1.2% of poster width. Box = glyph advance + padding, with height ≈ 1.45 em and square corners, as in the reference.

**Fonts**
- Use Charis SIL, self-hosted woff2 in `docs/shape/fonts/`. Fetch it via jsdelivr (`@fontsource/charis-sil`, every subset that exists: latin, latin-ext, greek if present). θ, β and χ are Greek code points.
- For ● ■ ▲ ◆ ○ △, add a fallback to Noto Sans Symbols 2 (`@fontsource/noto-sans-symbols-2`).
- At startup, render every glyph offscreen and compare it against a known-missing code point. Drop any glyph that falls back to tofu.
- Report which glyphs are covered.

## 7. UI
Layout: a left panel, with the poster on the right (portrait A-format aspect, paper background).

**Source**
- Live mic: Start/Stop, Freeze (settle into the still), Clear.
- File: drop or pick a file, Play, Render still.

**Options**
- Glyphs: IPA | Geometric | None.
- Colour: Vowel triad | Continuous.
- Density: 0.25–2, default 1.
- Format: A4 | A3 | A2.

**Export**
- PNG at 300 dpi: A4 2480×3508, A3 3508×4961, A2 4961×7016. REDRAW at that size; don't upscale.
- SVG: rects + `<text>`, with the font embedded as a base64 `@font-face`.

**Debug panel** (toggle, default on). This is the "what drives what" view: every row reads feature → value → u → visual parameter.
- Live readouts: L dBFS, floor, Γ, F0 Hz / st / conf, voiced, onset + prominence, F1–F4, flatness, centroid, class + glyph.
- A fingerprint table: each raw value, its u, and the visual parameter it currently sets (m, n1, n2, aspect, wobble, μ, w2, N).
- Seconds of voiced speech, and provisional / settled.
- "uncalibrated" while `CONFIG.COHORT` is provisional.
- The L_lift device calibration lives here only.

**Storage:** persist only UI settings, in the localStorage key `voice-shape:settings` (separate from the voice-poster keys).

## 8. Calibration and uniqueness page: `docs/shape/calibrate.html`
1. Drop many files, named `speaker_take.ext`.
2. For each file, compute the fingerprint and the final still (headless sim).
3. Output μ/σ for MFCC c1–4 and CPP as JSON, ready to paste into `CONFIG.COHORT`.
4. Compute the pairwise sliced Wasserstein distance (64 projections) between the final point clouds.
5. Report:
   - the ratio of median within-speaker distance to median between-speaker distance (target < 0.5);
   - Spearman ρ between fingerprint distance and shape distance (target > 0.6).

Until Caspar calibrates on about 30 student recordings, `CONFIG.COHORT` uses provisional values measured on the synthetic voices.

## 9. Tests (`node --test tools/shape/`): all must pass before every push
**Synthetic voices** (`tools/shape/synth.mjs`)
- Ingredients: a glottal pulse train (F0 contour, 1% jitter), 4 formant resonators scaled by a VTL factor, spectral tilt, fricative noise, plosive closures, pauses, and a target level in dBFS.
- A "speaker" is (F0 median, VTL factor, tilt, breathiness).
- A "take" is a different phone sequence and rhythm from the same speaker.

**Required checks**
- **YIN:** sines and synthetic voices at 70–400 Hz within 1%. Noise → unvoiced.
- **LPC:** synthetic /i a u/ give F1 and F2 within 10%.
- **Onsets:** a steady vowel with 0.03 dB ripple → 0. A synthetic 4 syllables/s → 4 ± 1.
- **Flatness:** white noise > 0.4, vowel < 0.1.
- **Determinism:**
  - The same input twice gives an identical still (hash).
  - "Render still" equals playback to the end.
  - A grep test confirms there is no `Math.random` in `docs/shape/`.
- **Append-only and continuity:**
  - Emitting point N+1 leaves h_0..h_N unchanged.
  - Perturbing every u by 0.01 moves the mean home by < 1% of body size.
- **Absolute level:** the same take at −45, −25 and −10 dBFS gives strictly increasing radial dispersion of the still, and the −45 still has about zero hop displacement.
- **Speaker vs take:** 6 synthetic speakers × 3 takes give a within/between sliced Wasserstein ratio < 0.5.
- **Convergence:** the fingerprint after 15 s is within 0.05 u of its value at 30 s.
- **Live/file parity:**
  - Run Playwright Chromium with `--use-fake-ui-for-media-stream --use-fake-device-for-media-stream --use-file-for-fake-audio-capture=<tmp synthetic wav>`.
  - Live features must match file features: F0 median within 0.5 st, fingerprint u within 0.05.
- **Performance:** `analyseFrame` averages < 2 ms in Node.

**Visual check**
- Render a contact sheet with `tools/shape/render.js`: the 6 synthetic speakers × whisper / normal / shout.
- Look at it and report what differs.
- Don't commit PNG or audio files.

---

## 10. Implementation notes and deviations (keep updated)

Every change from sections 0–9, with the reason. Constants are in `docs/shape/config.js`.

| where | spec | implemented | why |
|---|---|---|---|
| files | — | `docs/shape/config.js` holds every constant | one place to tune; dsp/form/look/pages all import it |
| fonts | `@fontsource/charis-sil` latin, latin-ext, greek | latin + latin-ext from fontsource; **greek cut from the full Charis SIL** (`google/fonts` via jsdelivr, `pyftsubset U+0370-03FF`) | fontsource has no greek subset, so θ β χ would have fallen back to another font |
| fonts | Noto Sans Symbols 2 | only U+25A0–25FF (Geometric Shapes) cut from the fontsource `symbols` subset | 6 KB instead of 382 KB (it is also embedded in every SVG) |
| level window | L = 20·log10(RMS) | RMS over the central 20 ms (960 samples) of the frame | aligned with the FFT features; short enough to see a 30 ms plosive closure |
| noise floor | median / 10th percentile | also clamped to ≥ −90 dBFS (`FLOOR_MIN`) | a file with digital-silence pauses would put the gate at −108 dBFS |
| onset window | median over ±250 ms | median over −250 … +30 ms; local max over ±30 ms; onsets reported 30 ms late; min gap 50 ms | a centred window delays every onset by 250 ms in live mode |
| onset δ, flux | — | SF = mean over bins (50 Hz–12 kHz) of rectified dB rise vs the frame 20 ms back, max-filtered ±1 bin (SuperFlux); δ = 1.2 dB; prominence clipped at 60 | δ unspecified; lag-2 + max filter keeps jitter/vibrato out of the flux |
| YIN | threshold 0.10, octave guard | + sub-multiple check: prefer lag t/m (m = 4,3,2) when d′ there is within 0.08 of d′(t); guard = ±9 st vs the median of the last 120 voiced frames; pitch held through the 3-frame voiced hysteresis | with 1% jitter or breath noise d′(T) often misses 0.10 while d′(2T) passes → octave-low errors (60 Hz for a 120 Hz /a/) |
| LPC | order 14, autocorrelation | + 25 ms Hamming window centred in the frame, roots by Aberth–Ehrlich, formants 150 Hz – 5.9 kHz | window length unspecified |
| LPC accuracy | F1/F2 within 10% | holds for F0 ≤ ~200 Hz; at 220 Hz synthetic /u/ F1 reads +11%, at 270 Hz F1 reads −12% | LPC snaps F1 to a harmonic when harmonics are sparse (Burg and lag windows tried, no better). Test uses speakers at 95–185 Hz |
| flatness | power spectrum 0–1 | full-band Wiener entropy 50 Hz – 12 kHz | (as spec) |
| voiceless fricative | flatness > 0.3 | flatness > 0.1 (`FLAT_MIN`), burst flatness > 0.1 | full-band flatness of synthetic /ʃ/ is 0.13, /s/ 0.39, vowels < 0.001 |
| nasal | centroid < 1 kHz, weak above 1 kHz | + share above 1 kHz < 0.7 % and share above 500 Hz < 1.5 % | otherwise /u/ /o/ (also weak above 1 kHz) read as nasal. Provisional, set on synthetic voices |
| class priority | — | plosive > voiceless fric > voiced fric (share > 3 kHz above 25 %) > nasal > vowel > other | the table rows overlap |
| plosive closure | near-floor ≥ 30 ms | L < floor + 10 dB for ≥ 2 frames (with the 20 ms window ≈ ≥ 30 ms) and ≤ 300 ms; onset within −20 … +50 ms of the closure end | longer silences are pauses, not closures |
| VAD | — | L > floor + 10 dB, held 200 ms | denominator of the syllable rate (articulation rate excludes pauses) |
| centroid | in Bark | magnitude-weighted 50 Hz – 12 kHz, then Bark | power weighting puts every vowel at F1 (< 8 Bark) |
| CPP | — | cepstrum of the dB power spectrum, regression over 1–20 ms quefrency | |
| fingerprint | Welford | exponentially weighted Welford/histograms; in live mode forgetting is per contributing frame (60 s of speech), so silence doesn't erase the speaker; n for the prior blend is per feature (voiced frames; frames with 4 formants for dF; VAD frames for rate) | |
| COHORT | provisional | μ/σ of the per-take means of 6 synthetic speakers × 3 takes | until calibrate.html is run on real recordings |
