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
| Chladni secondary mode | w2·w_{a+1,a+2} | w2·[(1 − fr)·w_{a+1,a+2} + fr·w_{a+2,a+3}] | the spec's secondary term jumps when ⌊μ⌋ changes; lerping it like the primary keeps μ continuous |
| homes | at most every 100 ms | rebuilt every 10 frames, and only if some u moved > 0.002 (`HOME_EPS`) | saves work once the fingerprint has settled |
| memory | m ← m + λ((x − h) − m)dt, target = Rot(φ)(h) + m | m kept in polar form (angle offset + radius offset vs the home); while active target = Rot(φ)·h (no + m); after that target = h turned by m_angle at radius ‖h‖ + m_radius | with + m inside the active target, m chases its own output and drifts; a vector m stores the chord of a rotation, so stills of pitch-moved points shrank toward the centre |
| swirl | φ = SWIRL·(π/12)·Δst | SWIRL = 0.3, Δst clamped to ±12 st, φ held on unvoiced frames | 1.0 smeared the nodal lines and halved the speaker separation (SW ratio 0.52 → 0.38) |
| hop | σ0, value noise, radial bias | σ0 = 3.0, bias 0.7 × σ0 outward, noise changes every 120 ms (`HOP_NOISE_T` = 12 frames), integer hash (no RNG) | values unspecified; chosen so −10 dBFS scatters clearly and −45 dBFS stays crisp |
| onset impulse | Δv = J·prom·unit(x) | J = 0.02; points born up to 50 ms after the onset get it too | J unspecified; prominence runs to 60 |
| emission | K_v·voiced + K_o·prom | K_o/K_v = 0.0025 s per unit prominence; file: K = N / (total weight); live: K = N / 17 s | ≈ N points per 20 s of speech with pauses |
| live reuse | slot i mod N reused | indices keep counting (home(i)); points beyond the last N retire and fade out over 1 s; new points fade in over 150 ms | N follows the live fingerprint, so i mod N would jump slots whenever N changes; any window of N consecutive golden-angle / radical-inverse indices is evenly spread |
| file still | fingerprint at the end of the file | + exactly N points: after the last frame the remaining fraction of a point is emitted with the last frame's sound | float rounding of K |
| live settle | Freeze → settle | the settle runs on the wall clock (100 steps/s), also when the mic is stopped | |
| HUE_ROT | art direction | −0.70 rad (≈ −40°): /i/ pink #ff7a8f, /a/ blue #70b7c9, /u/ gold #cca700 | three highlighter colours, glyph colours pass 4.5:1 |
| triad chroma | anchor colour | anchor hue, chroma from the frame's flatness | fricatives stay muted in triad mode too |
| glyph colour | move L until ≥ 4.5 | steps of 0.02 L; contrast measured on the 8-bit sRGB values that are drawn | |
| other-voiced glyph | (i·φ + fingerprint) | OTHER[frac(i·0.618… + u_f0 + u_dF)·28] | |
| voiceless fricative bins | by centroid bin | 3–6 kHz: 3 equal bins → ʃ ɕ ç; < 3 kHz: 8 Bark bins over 600 Hz–3 kHz (ħ χ x h ɸ f θ ɬ) | |
| plosive glyph | low/mid/high burst centroid | < 1.8 kHz p b; < 2.6 q ɢ; < 3.5 k g; < 4.3 ʈ ɖ; < 5.5 t d; else c ɟ; voicing from the following frames | |
| tofu | drop missing glyphs | a missing glyph is replaced by the nearest covered glyph of the same list (and reported in the debug panel) | keeps every class drawable; with the bundled fonts all 105 glyphs are covered |
| box | advance + padding, 1.45 em | width = (advance + 0.28) em; each glyph centred on its own ink box; None mode uses the IPA glyph's box | |
| CPP band | cepstrum of the dB spectrum | dB spectrum 0–12 kHz only (`CPP_FMAX`, 512 bins, even extension, 1024-point FFT) | the live/file parity test showed Chrome's capture path cuts everything above ~20 kHz (as many mics do); the full-band CPP moved 0.36 dB (0.11 u) with that roll-off. Now 0.001 u |
| level-free timbre | — | centroid (fingerprint), MFCC and CPP see only the top 30 dB of each frame's spectrum (`SPEC_RANGE_DB`): mel bands / dB bins further down are clamped there, centroid bins further down are left out | upper bands of voiced speech sit near the noise floor even at −25 dBFS, so c1–c4, centroid and CPP followed the SNR, not the speaker: the same take at −45 vs −25 dBFS moved mfcc1–3 by 0.3–0.4 u and cent by 0.3 u. With the 30 dB range: ≤ 0.05 u, and speaker/take separation improved (0.38 → 0.28). 40 dB: 0.08 u; 50 dB: 0.22 u |
| cent bounds | 8–15 Bark | 4.5–10.5 Bark | the top-30-dB centroid of voiced frames reads 4.8–7.7 Bark on the synthetic voices (the full-band one 6.4–10.2), so 8–15 put every speaker at u = 0. Re-check on real recordings in calibrate.html (it lists raw ranges against the bounds) |
| COHORT | provisional | recomputed after the two changes above (cpp 19.12 ± 1.98, mfcc1 7.95 ± 1.13, mfcc2 2.70 ± 1.32, mfcc3 0.91 ± 0.98, mfcc4 −0.29 ± 1.04) | |
| PNG export | 300 dpi | redrawn at the format's pixel size, plus a `pHYs` chunk (11811 px/m) so print software reads 300 dpi | |
| SVG export | rects + text, base64 @font-face | width/height in mm, viewBox in the 300 dpi pixels (same numbers as the PNG); boxes then glyphs, grouped by colour; only the font files whose glyphs are used are embedded | |
| preview | portrait A-format | 1 : √2 at screen size (A4/A3/A2 differ by < 0.03 %) | |
| live/file parity test | features match | compares the F0 median of voiced frames and the fingerprint u's before the prior blend (`run`) | |
| contact sheet | whisper / normal / shout | the same synthetic take at −45 / −25 / −10 dBFS (voiced throughout; the synth has no true whisper) | |
| calibrate: cohort | μ/σ for c1–c4 and CPP | μ/σ over speakers: each speaker's takes are averaged first (per file if there is only one speaker); σ ≥ 0.01 | σ should be the spread between people, not between takes; many takes of one person shouldn't outweigh others |
| calibrate: stills | final still per file | by default the stills use the cohort measured from the dropped files (switch to `CONFIG.COHORT` in the page) | the ratio and ρ should describe the cohort you are about to paste |
| calibrate: fingerprint distance | — | Euclidean distance between the 11 u's that formed each still (after the prior blend) | |
| calibrate: extra | — | min / median / max of every raw feature against its fixed bound, and how many files clamp at 0 or 1; a distance matrix; report JSON download | to see whether a bound fits real voices (e.g. `cent`) |
| tests | — | `pages.test.mjs`: the poster page loads with fresh, saved and broken settings, renders a still and exports; calibrate.html runs on 3 speakers × 2 takes. `browser.mjs`: shared Playwright + static-server helper | "must load headlessly with no page errors" as a test |
