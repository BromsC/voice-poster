# Voice Poster → TouchDesigner: research + build spec

Written 2026-12-03. This is the plan for porting the web tool (`docs/index.html`, v11) to a separate TouchDesigner
project, with much more accurate, reliable audio analysis. The web version stays as it is; nothing in `docs/` changes.

---

## 0. Hard rule: fully offline

The TouchDesigner project makes **no network calls and uses no external services or APIs**: no HTTP, OSC/WebSocket to
other machines, cloud models, Hugging Face downloads, telemetry, or fetching code from GitHub at runtime.
Everything it needs is inside the `.toe` / the build script. The build script itself contains no `urllib`/`requests`/socket code.
Caspar downloads `td/build_voice_poster.py` from GitHub in his browser, drags it into TD and runs it. That's the only transfer.
(Local audio devices and local files are fine. Optional local plugins like EssentiaTD are fine, because they make no network calls.)

## 1. Target environment (verified Dec 2026)

- **TouchDesigner 2025 Official** (current builds are 2025.33xxx). Ships **Python 3.11** with **numpy** bundled.
  Don't upgrade TD's own numpy (palette tools depend on it). Extra packages go through the palette's **TDPyEnvManager**,
  but **the core must not need any**: numpy only.
- **POPs** (Point Operators, GPU point family, new in 2025) handle millions of points. That's an option for later
  (section 6), not required for v1.
- Owner's machines: MacBook Pro M3 Max (Apple Silicon) and a Windows desktop. Everything must run on both.
- The owner does not give Claude access to his computer. Claude can't run TD, so any code that can be tested
  outside TD **must** be tested outside TD (section 7). TD-only glue is kept thin.

## 2. What's wrong with the web analysis (why it feels "untrue")

From `analyse()` in `docs/index.html`:

| Feature | Web version | Problem |
|---|---|---|
| Sample rate | resampled to 16 kHz | Nothing above 8 kHz, so sibilants (s, sh, f) and breath are lost or blunted |
| Loudness | RMS dB, mapped to a 40 dB window under the recording's own 98th percentile | **Relative per recording**: a whisper and a shout fill the same range. Not perceptual (no K/A weighting) |
| Silence | loudness < 0.22 of that relative scale | Depends on the normalisation. No noise-floor estimate, no hysteresis |
| Pitch | normalised autocorrelation on 40 ms, accept if peak > 0.5, first peak ≥ 0.85 × best | Binary voiced/unvoiced, no confidence, octave errors on creaky or breathy voice, no tracking |
| Onsets / syllables | peaks of smoothed loudness > 0.35, ≥ 120 ms apart | Misses consonant onsets and soft syllables; depends on the relative loudness again |
| Spectrum | 48 log bands, 80–7000 Hz, 50 dB window under 99.5th percentile | Relative again; capped at 7 kHz |
| Smoothing | symmetric box filters | Fine offline, but **non-causal**: impossible live |

Live (v3 `liveStep`) is worse: `getFloatFrequencyData` with smoothing, a decaying adaptive top dB, and analysis
tied to the screen frame rate, so the features change when the frame rate drops.

## 3. Analysis engine design ("reads the sound true")

Principles:
1. **Absolute, calibrated levels.** Work in dBFS and LUFS. Map to 0..1 with an explicit, user-set window (e.g. −60 → −12 dBFS),
   plus a *measured* room noise floor. Optional slow AGC (time constant ≥ 10 s) as a toggle, never by default.
2. **Fixed internal hop, independent of TD frame rate.** The analyser keeps a ring buffer and processes audio in fixed hops
   (48 kHz, hop 480 = 10 ms = 100 analysis frames/s). Each TD cook consumes however many samples arrived and runs 0..n hops.
   Output = the latest frame, plus **event counters** (onsets since last cook) so no event is lost when TD drops a frame.
3. **Every feature carries a confidence.** Pitch has voicing probability, onsets have strength, VAD has SNR.
4. **Causal smoothing with known lag.** One Euro filter (Casiez et al. 2012) per feature: low jitter when steady, fast when moving.
   TD's Filter CHOP also has a One Euro type, but implement it in the core so offline tests and TD behave identically.
5. **One code path for live and file.** The same `Analyzer` class runs live (streaming) and on a whole file (batch). Batch mode adds
   two-pass extras: global median pitch, exact pauses, a better pitch path (Viterbi). That's how the posters match the web version.

Input chain (TD): Audio Device In CHOP (mic) **or** Audio File In CHOP → Switch → Math CHOP (average to mono) →
Resample to 48 kHz if needed → Script CHOP `analyzer` (numpy core) → feature channels.
Audio Device In: keep Buffer Length small (≈ 0.05 s). The doc says larger buffers mean more latency.
On Mac, set the interface to 48 kHz in Audio MIDI Setup and disable OS voice processing / AGC where possible.

### Features (all per 10 ms hop, 48 kHz mono)

| Feature | Method | Notes / defaults |
|---|---|---|
| `level_db` | RMS over 20 ms, dBFS | fast meter |
| `loudness_lufs` | ITU-R BS.1770 K-weighting (2 biquads), 400 ms momentary | perceptual loudness; drives "size/weight" |
| `noise_db` | minimum statistics: 10th percentile of `level_db` over the last 5 s (only frames where VAD is off once learned) + a **Calibrate** pulse that records 3 s of room tone | |
| `snr_db` | `level_db − noise_db` | |
| `vad` | SNR > 8 dB **and** (voicing > 0.5 **or** flux strong); hysteresis: attack 30 ms, hold 200 ms, release 120 ms | replaces "silent" |
| `f0_hz`, `voicing` | **YIN** (de Cheveigné & Kawahara 2002): difference function → CMNDF → absolute threshold 0.12 → parabolic interpolation. Window 2048 (42.7 ms ≥ 2 periods of 50 Hz), range 60–900 Hz. `voicing = 1 − d′(τ)` clamped | numpy-vectorised via FFT autocorrelation for speed |
| pitch post-processing | octave-jump guard against a running median (±7 semitones jump needs 3 consecutive frames), 5-frame median, hold last value when unvoiced (decay like web) | batch mode: pYIN-style Viterbi over candidates instead |
| `pitch_st` | semitones relative to the speaker's running median (rolling 10 s of voiced frames), clamp ±12 → `pitchN` −1..1 like the web | the web's `pitchN` semantics are kept |
| `bands[48]` | Hann 2048 FFT, power summed into 48 log-spaced bands 70 Hz–12 kHz, dB, optional A-weighting / the web's `BAND_TILT`, mapped with a fixed dB window above `noise_db` | full bandwidth, no 8 kHz cap |
| `centroid_hz`, `rolloff_hz` | standard | `bright` 0..1 as in web (400–3000 Hz) |
| `flatness` | geometric/arithmetic mean of power, 100 Hz–6 kHz | `flat` (noisiness) |
| `flux`, `onset` | log-magnitude spectral flux, half-wave rectified, SuperFlux-style 3-bin max filter (Böck & Widmer 2013) on 1024 window; adaptive threshold = median + 1.5 × MAD over 0.5 s; min gap 60 ms | proper consonant/syllable onsets |
| `syl_rate` | onsets during VAD per voiced second, rolling 4 s | replaces the web's `rate` |
| later (IPA/formants) | LPC order ~12 on a 16 kHz copy → F1/F2 | phase 4, not v1 |

Output channels must keep the **web feature names** where they exist (`loud`, `silent` (= 1 − vad), `pitchN`, `bright`, `flat`,
`onset`, `spec[b]`), so organism code ports 1:1.

### Optional cross-check: EssentiaTD

**EssentiaTD v2.0** (Darien Brito, July 2026) offers native C++ CHOPs for Windows x64 and macOS Apple Silicon:
- Essentia Tonal: YinFFT pitch, HPCP, key
- Essentia Rhythm: onsets, BPM
- Essentia Loudness: EBU R128
- Essentia Spectral: MFCC, centroid, flux, mel bands

Each has Realtime and Batch modes. Caveats: it's AGPL-3.0 (fine for a school/art project, it only matters if you distribute it),
the plugins are unsigned (Gatekeeper/SmartScreen will prompt), and it's mono only (average stereo first).
Use it **only as an optional A/B reference**. The build script detects the operators; if they're missing, it skips this
step without failing. The core does not depend on it.

## 4. Architecture

```
td/
  RESEARCH.md              this file
  HANDOFF.md               written by the web-tool Claude Code session: what every organism/setting does, what Caspar liked
  vp_core/                 pure Python + numpy. No `td` imports. Runs in TD and in plain Python (tests).
    analysis.py            Analyzer (streaming + batch), OneEuro, YIN, K-weighting, flux onsets, VAD
    organisms/forms.py     port of simForms + render3D (one class per organism; colonies.py, bodies.py, … later)
    organisms/...          growth, spectro, bodies, fungus, shell, forms, chladni (later phases)
    render_math.py         shared helpers (mulberry32, vnoise, hashStr ported bit-for-bit from the JS)
  tests/                   pytest: synthetic signals → assert accuracy (section 7)
  tools/bundle.py          inlines vp_core into one build script
  build_voice_poster.py    GENERATED single file, run inside TD. Do not hand-edit; edit vp_core/ and re-bundle.
```

Organism interface (every organism the same):
```python
class Organism:
    def __init__(self, params: dict, seed: int): ...
    def step(self, feat: dict, dt: float) -> np.ndarray:   # new dots this frame, float32 (n, 4): x, y, size, alpha
    def reset(self): ...
```
Coordinates stay as in the web: x 0..1, y 0..√2 (poster 1:√2), size in poster widths.

### Inside TouchDesigner (what the build script creates)

One container `/project1/voice_poster` (the script deletes and rebuilds it, so it's **idempotent**):
- **Custom parameters** on the container, pages Input / Analysis / Organism / Grain / Output (mirroring the web panel, **no Looks/presets**).
- `in_mic` Audio Device In, `in_file` Audio File In, `in_switch`, `mono` Math CHOP, `hp` Audio Filter CHOP (high-pass 60 Hz).
- `analyzer` Script CHOP → feature channels. `organism` Script CHOP → new dots per frame (channels tx, ty, scale, alpha).
- `dots_geo` Geo COMP instancing a small rectangle from the `organism` CHOP. Orthographic camera, Render TOP, transparent background.
- **Accumulation**: Feedback TOP + Composite (over). Only *new* dots are drawn each frame, so millions of total dots cost nothing.
  "Trail fade" = multiply the feedback slightly below 1. Clear = pulse.
- Poster composite: background tone, grain, title/data text (Text TOP), at two resolutions: preview (≈ 1080 × 1527) and export (A3 300 dpi 3508 × 4961).
- `debug` panel: meters (level, LUFS, noise floor, SNR, VAD), pitch trail with voicing, onset flashes, 48-band bars, `syl_rate`.
  **Build this first**, because it's how Caspar verifies the analysis is "true".
- Output: Movie File Out TOP (PNG still, video with audio).

The modules are embedded as Text DATs inside the container, and Script CHOPs import them with `op('vp_analysis').module`
or `mod('vp_analysis')`, so the saved `.toe` is self-contained.

TD Python facts the script relies on (verify names with `op.pars()` in the Textport if something fails):
- `parent.create(audiodeviceinCHOP, 'in_mic')`, `a.outputConnectors[0].connect(b)` (or `b.inputConnectors[0].connect(a)`), `o.nodeX/nodeY` for layout.
- `o.par.<name> = value`. `comp.appendCustomPage('Analysis').appendFloat('Gatedb', label='Gate (dB)')`.
- Script CHOP: `onCook(scriptOp)`; read input with `scriptOp.inputs[0].numpyArray()`; write with
  `scriptOp.copyNumpyArray(arr)` where **arr is float32, shape (numChannels, numSamples)**, `baseName` names channels;
  rename with `scriptOp.chans()`/`appendChan`. Keep state (ring buffer, Analyzer instance) in `scriptOp.storage` or a module-level dict.
- Audio Device In always outputs time-sliced audio, so each cook only sees the new samples. Make sure the Script CHOP
  is time-sliced and cooks every frame.

## 5. Phases

1. **Analysis + debug view** (no visuals yet). Built Dec 2026 (see section 8); waiting for Caspar's check in TD. Done when the tests pass and Caspar confirms in TD that the meters behave: quiet room means VAD off,
   speaking means VAD on, pitch follows a sung scale, every syllable flashes once.
2. **Renderer + Forms (live and file).** Grain accumulation, poster composite, PNG export. Forms comes first because
   HANDOFF §5 shows it's closest to the target look (soft folded 3D bodies, no frequency bands), and it needs the 3D
   renderer that Bodies and Shell reuse.
3. Port the other organisms one by one, in order of how close they are to the target look: Bodies, Colonies, Fungus, Chladni, Spectrogram, Branching, Shell.
4. Optional: IPA marks / formants (fully local DSP). Captions/transcription only with a model that's bundled locally and runs offline,
   if ever. Never a download at runtime.

Not ported: Looks/presets, voicestore/IndexedDB library, Whisper/Hugging Face, web UI.

## 6. Performance notes

- numpy YIN on 2048 samples with FFT-based autocorrelation: ~0.2 ms; 100 hops/s is cheap. Avoid Python loops over samples.
- The organisms emit ~5–30k dots per frame. That's a small numpy array → CHOP → instancing, which is fine at 60 fps.
- If a later organism needs > ~200k new points per frame, move it to POPs/GLSL (POPs run fully on the GPU).

## 7. Validation (how "accurate" is proven, not claimed)

pytest in `td/tests/`, all synthetic, deterministic, no audio files committed:

| Test | Pass criterion |
|---|---|
| Sines 82, 110, 220, 440, 880 Hz | f0 within ±0.5 %, voicing > 0.9 |
| Harmonic complex with **missing fundamental** (150 Hz, harmonics 2–8) | f0 = 150 Hz (not 300) |
| Glide 100 → 400 Hz over 2 s | no octave jumps, error < 1 % |
| Synthetic vowel (glottal pulse train through formant filters, jitter/shimmer) at 90 / 220 Hz | f0 ± 1 %, voicing > 0.7 |
| White / pink noise | voicing < 0.3, pitch not reported |
| Click train 4 Hz + noise bed at SNR 10 dB | onset recall ≥ 0.95, false onsets ≤ 1 per 10 s, timing ± 15 ms |
| Level steps −50 / −30 / −10 dBFS | `level_db` ± 0.5 dB; K-weighted LUFS on 1 kHz sine = level (dBFS RMS) ± 0.2 (BS.1770; the earlier "− 0.7 dB" was wrong, see section 8) |
| Room tone + speech bursts | VAD matches the burst mask ≥ 95 % of frames, no chatter (≤ 2 toggles per burst) |
| Streaming vs batch | identical features for the same signal (± 1e-5), with random chunk sizes 64–2048 (simulates TD frame jitter) |

If `librosa` installs in the cloud environment, also compare f0 against `librosa.pyin` on the synthetic vowels (median cent error < 20).

In TD (Caspar): the debug panel plus a "test signal" switch (Audio Oscillator CHOP sine/sweep) that feeds the analyser, so he can
see a known input give the right numbers.

## 8. Phase 1 as built (where it differs from the spec above)

Files: `vp_core/analysis.py` (Analyzer + batch `analyze()`), `vp_core/debugview.py` (numpy panel),
`vp_core/runtime.py` (state behind the TD callbacks, custom parameter list), `tdscripts/*.py` (thin TD glue + build
template), `tools/bundle.py` → `build_voice_poster.py`. Tests: `tests/test_analysis.py` (DSP accuracy),
`tests/test_td_build.py` (runs the generated build script against `tests/fake_td.py`, a fake of the TD Python API).
Results table: `tests/RESULTS.md` (`VP_RESULTS=tests/RESULTS.md python -m pytest tests`).
The suite also passes on Python 3.11 + numpy 1.26.4 (TD-like stack; the librosa cross-check is skipped there).

Deviations, all deliberate:
- **Mono mix and the 60 Hz high-pass run in numpy inside the analyser**, not as Math / Audio Filter CHOPs: one less place
  for TD parameter names to be wrong, and streaming == batch stays bit-identical. The network is
  `in_mic / in_file / in_test → in_switch → analyzer (Script CHOP) → features (Null)`, plus `monitor` (Audio Device Out, off by default).
- **Script CHOP output** uses `clear()` / `appendChan(name)[0] = v` (one sample per channel: the newest 10 ms frame), not
  `copyNumpyArray`; channel names come out right without `baseName` tricks. 78 channels: 29 scalars, `onsets_new`, `spec0..47`.
  `onset` = 1 if any onset happened since the previous TD frame and `onsets_new` counts them, so no event is lost at 60 fps.
- The analyser is cooked from an Execute DAT (`onFrameStart` → `cook(force=True)`) and feeds each time slice exactly once
  (guarded by `absTime.frame`), so it never skips or double-counts audio, viewed or not. A slice longer than 1 s (TD stalled) keeps its newest second.
- **LUFS**: per BS.1770 a 1 kHz sine reads LUFS = dBFS RMS (full-scale sine = −3.01 LUFS); the "level − 0.7 dB" in section 7 was wrong.
  All levels are dBFS RMS (full-scale sine = −3.01 dBFS).
- **Noise floor** = median (not 10th percentile) of the non-speech frames over 5 s: with VAD already excluding speech, the 10th
  percentile sat 2–3 dB under the real room level and made VAD too eager. Calibrate reseeds it, Noise lock freezes it.
- **Spectrum** `spec` is relative to a per-band noise floor (0..50 dB above it), so room tone reads ~0 in every band whatever its tilt.
- **Onsets**: SuperFlux-style flux with a merge rule: a second onset within 150 ms only counts after a level dip ≥ 3 dB
  (otherwise a fricative + vowel flashed twice). A constant 20 ms latency is subtracted from onset times.
- **VAD hysteresis**: attack = 30 ms on-delay, hold = 200 ms minimum on-time, release = 120 ms off-delay.
- **Pink-noise voicing**: p95 is 0.26 and max 0.39 (white noise max 0.14), so the test checks p95 < 0.3 and that no pitch is
  reported (pitch needs voicing ≥ 0.5). A plain "< 0.3 every frame" is not met by YIN on 1/f noise.
- One Euro is tested as a property (quieter than the input when steady, faster than a fixed low-pass on a step), not with arbitrary thresholds.
- Batch `analyze()` adds a pYIN-style Viterbi path and exact (non-causal) pauses / trim / stats for files.

Unverified until Caspar runs it (no TD here, docs.derivative.ca was not reachable): the built-in parameter names
`bufferlength`, `active`, `file`, `play`, `playmode`, `cuepulse`, `wavetype`, `frequency`, `amp`, `rate`, `volume`,
`callbacks`, `top`, `framestart`, `op`, `pars`, `onpulse`, `valuechange`, and that a Script TOP takes a uint8 RGBA array
(it falls back to float32). The build script never stops on a wrong name: it prints a warning with the closest real names.

## Sources
- TouchDesigner release notes and Python docs (derivative.ca): Python 3.11, numpy bundled, TDPyEnvManager, POPs in 2025 Official.
- Audio Device In / Out CHOP docs: buffer length vs latency; Script CHOP class: `copyNumpyArray` shape and dtype.
- Filter CHOP docs: One Euro type (Casiez, Roussel, Vogel 2012).
- EssentiaTD v2.0 asset page (derivative.ca community, July 2026).
- de Cheveigné & Kawahara 2002 (YIN); Mauch & Dixon 2014 (pYIN); Böck & Widmer 2013 (SuperFlux); ITU-R BS.1770 / EBU R128.
