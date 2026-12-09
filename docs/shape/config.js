// Voice Shape: every constant in one place. Spec: tools/shape/SPEC.md.
// Each visual parameter is driven by one named voice feature against FIXED absolute bounds (no per-clip normalisation,
// no random numbers, no presets). Changing a value here changes every page that imports it.

export const CONFIG = {
  // ---------------------------------------------------------------- framing (section 1)
  SR: 48000,            // AudioContext rate; every file is decoded to this rate
  FRAME: 2048,          // analysis window (Hann)
  HOP: 480,             // 10 ms; the simulation steps once per hop
  DT: 0.01,

  // ---------------------------------------------------------------- analysis (section 1)
  FLOOR_LIVE_S: 0.5,    // live: noise floor = median level of the first 0.5 s
  FLOOR_PCT: 10,        // file: noise floor = 10th percentile of the frame levels
  FLOOR_MIN: -90,       // dBFS; a file with digital silence would otherwise put the gate at -108 dBFS
  LEVEL_WIN: 960,       // RMS window (20 ms) centred in the analysis frame
  YIN_SR: 16000, YIN_THRESH: 0.10, F0_MIN: 60, F0_MAX: 500,
  YIN_SUB: 0.08,        // prefer the lag t/m (m = 4..2) when its d' is within 0.08 of d'(t)
  CONF_MIN: 0.8,        // voiced needs conf > 0.8 ...
  VOICED_DB: 12,        // ... and L > floor + 12 dB
  HYST: 3,              // frames of hysteresis on voiced
  GUARD_ST: 9,          // octave guard: a jump of more than 9 st from the running median is checked at 2x / 0.5x lag
  GUARD_N: 120,         // running median over the last 120 voiced frames
  GUARD_RESET: 25,      // 25 consecutive rejected frames (a new voice): the running median starts over
  ONSET_DB: 10,         // onsets / fricatives need L > floor + 10 dB
  ONSET_DELTA: 1.2,     // dB (mean over bins of rectified log-magnitude flux) above the local median
  ONSET_PAST: 25,       // median window: 250 ms back ...
  ONSET_AHEAD: 3,       // ... and 30 ms ahead (onsets are reported 30 ms late)
  ONSET_GAP: 5,         // frames between onsets (50 ms)
  FLUX_FLOOR_DB: 3,     // flux: log spectrum clamped 3 dB above the noise floor (per bin)
  FLOOR_DEFAULT: -80,   // live: floor assumed until the first 0.5 s has been measured (nothing is gated on before)
  FLUX_LAG: 2,          // flux against the frame 20 ms back, max-filtered over +-1 bin (SuperFlux)
  PROM_MAX: 60,         // prominence (mean dB per bin above the threshold) is clipped here; speech gives ~10-60
  VAD_HOLD: 20,         // VAD (for the syllable rate): L > floor + 10 dB, held 200 ms
  LPC_SR: 12000, LPC_ORDER: 14, PREEMPH: 0.97, BW_MAX: 400, FORMANT_MIN: 150,
  LPC_WIN_S: 0.025,     // Hamming window (25 ms) on the 12 kHz copy, centred in the frame
  MEL_BANDS: 26, MEL_LO: 50, MEL_HI: 8000,
  CPP_Q: [0.002, 1 / 60],   // peak search (2-16.7 ms)
  CPP_FIT: [0.001, 0.020],  // regression line
  SPEC_RANGE_DB: 30,       // fingerprint centroid / MFCC / CPP: spectrum clamped 30 dB below the frame's peak
  CPP_FMAX: 12000,          // cepstrum of the dB spectrum below 12 kHz (2 x 512 bins: power of two)
  FLAT_MIN: 0.1,        // voiceless fricative: unvoiced, flatness > 0.1 (full-band Wiener entropy: synthetic /ʃ/ reads 0.13)
  VFRIC_HF: 0.25,       // voiced fricative: share of energy above 3 kHz
  NASAL_CENT: 1000,     // nasal: centroid < 1 kHz ...
  NASAL_HF1K: 0.007,    // ... share of energy above 1 kHz below this ...
  NASAL_HF500: 0.015,   // ... and above 500 Hz below this (keeps /u/ /o/ /i/ out; provisional, set on synthetic voices)
  CLOSURE_DB: 10,       // plosive closure: L < floor + 10 dB ...
  CLOSURE_MIN: 2,       // ... for >= 2 frames (with the 20 ms level window: >= 30 ms of near-silence)
  CLOSURE_MAX: 30,      // longer than 300 ms is a pause, not a closure
  PLOSIVE_WIN: 5,       // onset within 50 ms after the closure; the class holds 50 ms after the onset
  BURST_FLAT: 0.1,

  // ---------------------------------------------------------------- fingerprint (section 2)
  PRIOR_N: 300, PRIOR_U: 0.5,
  EASE_TAU: 3,          // drawn fingerprint eases toward the estimate
  PROVISIONAL_S: 15,    // seconds of voiced speech before the fingerprint counts as settled
  LIVE_HALFLIFE: 60,    // live: exponential forgetting (per second of contributing speech)
  BOUNDS: {             // absolute bounds: u = clamp((x - lo) / (hi - lo))
    f0: [60, 500],      // Hz, mapped in semitones
    f0iqr: [1, 8],      // st
    dF: [875, 1350],    // Hz, formant dispersion (F4 - F1) / 3
    tilt: [-30, -5],    // dB, alpha ratio
    cent: [4.5, 10.5],  // Bark, centroid of the top 30 dB of voiced frames (spec 8-15: see SPEC.md section 10)
    rate: [2, 7],       // onsets per second of VAD time
  },
  // cohort features: u = 0.5 (1 + tanh(z / 2)), z = (x - mu) / sigma.
  // PROVISIONAL: measured on the synthetic voices (tools/shape/synth.mjs). Replace with the JSON from calibrate.html.
  COHORT: {
    provisional: true,
    cpp:   { mu: 19.12, sigma: 1.98 },
    mfcc1: { mu: 7.95, sigma: 1.13 },
    mfcc2: { mu: 2.7, sigma: 1.32 },
    mfcc3: { mu: 0.91, sigma: 0.98 },
    mfcc4: { mu: -0.29, sigma: 1.04 },
  },

  // ---------------------------------------------------------------- form (section 3)
  BODY: 0.42,           // body radius in poster widths
  PULL: 0.8,            // home = lerp(golden-angle point, nodal-line point, PULL)
  RELAX_STEPS: 12,
  RELAX_GAIN: 0.5,      // each step removes half of W (Gauss-Newton step on W^2)
  RELAX_MAXSTEP: 0.06,  // body units
  HOME_EVERY: 10,       // recompute homes at most every 100 ms ...
  HOME_EPS: 0.002,      // ... and only when some u moved more than this since the last recompute
  WOBBLE: 0.12,
  WOBBLE_PHASE: [0.7, 2.1, 4.3, 5.6],
  SF_SAMPLES: 720,      // samples of R(theta) for the normalisation (max R = 1)

  // ---------------------------------------------------------------- motion (section 4)
  K: 40,                // spring
  DAMP: 2,              // c = DAMP * sqrt(K) while sound plays (critical)
  DAMP_SETTLE: 6,       // ramps to 6 sqrt(K) during the settle
  SETTLE_S: 2,
  ACTIVE_S: 1.5,        // pitch swirl + memory act on points emitted in the last 1.5 s
  SWIRL: 0.3,           // phi = SWIRL * (pi / 12) * delta-semitones (spec 1.0 = octave 180 deg smears the nodal lines; 0.3 = 54 deg)
  SWIRL_MAX_ST: 12,     // delta-semitones clamped to +-1 octave
  LAMBDA: 2,            // memory rate (1/s)
  L_LIFT: -35,          // dBFS where loudness starts to hop points (device calibration, debug panel)
  HOP_SIGMA: 3.0,       // hop acceleration (body radii / s^2) per sqrt(Gamma - 1)
  HOP_BIAS: 0.7,        // outward radial share of the hop
  HOP_NOISE_T: 12,      // frames per value-noise cell
  J: 0.02,              // onset impulse (body radii / s) per unit prominence (dB)
  IMPULSE_WIN: 5,       // points emitted within +-50 ms of the onset
  EMIT_ONSET: 0.0025,   // seconds of voiced-equivalent emission per unit prominence (K_o / K_v)
  LIVE_EMIT_S: 17,      // live: N points per ~17 s of voiced-equivalent emission (about 20 s of speech)
  FADE_IN_S: 0.15,
  FADE_OUT_S: 1,
  DENSITY: 1,

  // ---------------------------------------------------------------- colour (section 5)
  PAPER: '#F7F5F0',
  HL_L: 0.74, C_MAX: 0.16, C_FLAT: 0.10,
  F1_RANGE: [250, 1000], F2_RANGE: [600, 2800],   // Hz, normalised in Bark
  HUE_ROT: -0.70,       // radians, global art direction (not per speaker)
  ANCHORS: { i: [280, 2250], a: [750, 1250], u: [300, 750] },
  GLYPH_L_DARK: 0.28, GLYPH_L_LIGHT: 0.95, CONTRAST: 4.5,

  // ---------------------------------------------------------------- glyphs (section 6)
  EM: 0.012,            // glyph em in poster widths
  BOX_H: 1.45,          // box height in em
  BOX_PAD: 0.28,        // horizontal padding (em, total)
  FONT_STACK: '"Charis SIL", "Noto Sans Symbols 2"',

  // ---------------------------------------------------------------- formats (section 7)
  FORMATS: { A4: [2480, 3508], A3: [3508, 4961], A2: [4961, 7016] },
};

export const bark = f => 26.81 * f / (1960 + f) - 0.53;
export const clamp01 = v => (v < 0 ? 0 : v > 1 ? 1 : v);
