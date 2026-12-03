"""Voice Poster analysis core (TouchDesigner port, phase 1).

Pure Python + numpy, no `td` imports: the same file runs inside TouchDesigner (Script CHOP, Python 3.11) and in
pytest. Spec: td/RESEARCH.md section 3.

One code path for live and file. `Analyzer.process(samples)` buffers whatever arrives and runs fixed 10 ms hops
(100 analysis frames per second), so the features never depend on TD's frame rate or on how the audio was chopped
into pieces: any chunking gives bit-identical frames. `analyze(signal, sr)` runs that same streaming pass over a
whole file and adds two-pass extras (pYIN-style Viterbi pitch path, exact pauses, trim, stats).

Conventions
  dBFS   RMS level re full scale: a full-scale square wave reads 0 dB, a full-scale sine -3.01 dB.
  LUFS   ITU-R BS.1770-4, one channel, weight 1: a 1 kHz sine with peak 1.0 reads -3.01 LUFS (= its dBFS RMS).
  time   frame i holds the samples up to (i + 1) * hop; t_i = (i + 1) * hop / sr is the time of its newest sample.
  lag    everything is causal. Level: centre of a 20 ms window (10 ms). Pitch / spectrum: centre of the 2048-sample
         window (~21 ms), plus 20 ms for the 5-frame pitch median. Onsets fire ~20 ms after the attack (ONSET_LAG_S).
         VAD: on after 30 ms of activity, off after 120 ms without.

Sources: de Cheveigne & Kawahara 2002 (YIN); Mauch & Dixon 2014 (pYIN); Boeck & Widmer 2013 (SuperFlux);
ITU-R BS.1770-4 (K-weighting; any-rate coefficients in the analog-prototype form used by libebur128);
Casiez, Roussel & Vogel 2012 (One Euro filter); Martin 2001 (minimum-statistics noise floor).
"""

import math
from collections import deque

import numpy as np

FPS = 100                  # analysis frames per second (hop = 10 ms at any sample rate)
N_BANDS = 48
BAND_FMIN, BAND_FMAX = 70.0, 12000.0
DB_FLOOR = -120.0
ONSET_LAG_S = 0.020        # an onset is reported ~20 ms after the attack (Hann-weighted flux + 1 frame look-ahead)
_P_FLOOR = 1e-12           # power floor = -120 dB

# Defaults. Every key can be changed live with Analyzer.set_params(); unknown keys raise.
DEFAULTS = {
    'hp_hz': 60.0,            # high-pass before analysis (0 = off). Rumble / handling noise / DC.
    # loudness -> `loud` 0..1 through a fixed, absolute window (fast K-weighted level, LUFS scale)
    'win_lo_db': -60.0,
    'win_hi_db': -12.0,
    'agc': False,             # optional slow AGC, never on by default
    'agc_tau_s': 10.0,
    'agc_target_db': -24.0,
    # noise floor (minimum statistics) + calibration
    'noise_init_db': -70.0,   # assumed floor until enough non-speech frames have been seen
    'noise_pct': 50.0,        # percentile of non-speech frames (median: VAD already excludes speech; the classic
                              # 10th percentile reads 3-4 dB under pink-ish room tone with 20 ms windows)
    'noise_secs': 5.0,        # memory of the noise estimate (in non-speech frames)
    'noise_lock': False,      # freeze the current estimate (e.g. right after Calibrate)
    'calib_secs': 3.0,
    # voice activity
    'vad_snr_db': 8.0,
    'vad_voicing': 0.5,
    'attack_ms': 30.0,        # activity must last this long to switch VAD on
    'hold_ms': 200.0,         # minimum on-time
    'release_ms': 120.0,      # inactivity must last this long to switch VAD off
    'flux_hold_ms': 150.0,    # a strong spectral change counts as activity for this long (fricatives, plosives)
    # pitch (YIN)
    'f0_min': 60.0,
    'f0_max': 900.0,
    'yin_thresh': 0.12,
    'voiced_min': 0.5,        # voicing needed to report a pitch
    'guard_st': 7.0,          # octave-jump guard: a jump larger than this ...
    'guard_frames': 3,        # ... needs this many consistent frames
    'median_frames': 5,
    'pitch_median_secs': 10.0,   # speaker's running median over this many seconds of voiced frames
    'pitch_div_st': 9.0,      # pitchN = semitones / 9 (web semantics)
    'pitch_clamp_st': 12.0,
    'pitch_decay': 0.92,      # pitchN decay per 20 ms while unvoiced (web)
    # spectrum
    'spec_range_db': 50.0,    # spec[b] = 0..1 over this many dB above the band's own noise floor
    'spec_margin_db': 3.0,
    'bright_lo': 400.0,       # bright = centroid 400 -> 3000 Hz (web)
    'bright_hi': 3000.0,
    'flat_scale': 0.6,        # flat = sqrt(flatness) / 0.6 (web)
    # onsets (spectral flux)
    'onset_k': 1.5,           # threshold = median + k * MAD (+ delta) over the last 0.5 s
    'onset_delta': 0.03,
    'onset_win_s': 0.5,
    'onset_gap_ms': 60.0,
    'onset_snr_db': 6.0,      # no onsets from room noise
    'onset_merge_ms': 150.0,  # a second onset this soon after the last one ...
    'onset_dip_db': 3.0,      # ... only counts if the level dipped this much in between (fricative + vowel = 1)
    'syl_win_s': 4.0,
    # One Euro smoothing of the web-named outputs (1 = default, 0 = off, 2 = twice as smooth)
    'smooth': 1.0,
}

# Scalar per-frame features, in TD channel order (the 48 `spec` bands follow as spec0..spec47).
SCALARS = (
    'frame', 'time_s',
    'level_db', 'loudness_lufs', 'loudness_fast', 'noise_db', 'snr_db', 'vad',
    'f0_raw', 'voicing', 'f0_hz', 'voiced', 'pitch_st', 'median_hz',
    'centroid_hz', 'rolloff_hz', 'flatness', 'flux', 'flux_thr',
    'onset', 'onset_strength', 'onset_count', 'syl_rate',
    'loud', 'silent', 'pitchN', 'bright', 'flat',
    'calibrating',
)

# One Euro settings (min cutoff Hz, beta) for the smoothed outputs.
_EURO = {'loud': (4.0, 1.0), 'pitchN': (3.0, 0.5), 'bright': (2.0, 0.3), 'flat': (2.0, 0.3), 'spec': (6.0, 0.5)}


def _db_pow(p):
    return 10.0 * math.log10(p) if p > _P_FLOOR else DB_FLOOR


def _clip01(v):
    return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


# ----------------------------------------------------------------------------------------------- filters

def highpass_coeffs(fc, sr, q=1.0 / math.sqrt(2.0)):
    """2nd-order high-pass (RBJ cookbook; Butterworth at the default Q)."""
    w0 = 2.0 * math.pi * fc / sr
    cw, sw = math.cos(w0), math.sin(w0)
    al = sw / (2.0 * q)
    b = np.array([(1 + cw) / 2, -(1 + cw), (1 + cw) / 2])
    a = np.array([1 + al, -2 * cw, 1 - al])
    return b / a[0], a / a[0]


def k_weighting_coeffs(sr):
    """BS.1770 K-weighting as two biquads (shelf, then RLB high-pass) for any sample rate.
    At 48 kHz this reproduces the coefficients tabulated in BS.1770-4."""
    f0, g, q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    k = math.tan(math.pi * f0 / sr)
    vh = 10.0 ** (g / 20.0)
    vb = vh ** 0.4996667741545416
    a0 = 1.0 + k / q + k * k
    b1 = np.array([(vh + vb * k / q + k * k) / a0, 2.0 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0])
    a1 = np.array([1.0, 2.0 * (k * k - 1.0) / a0, (1.0 - k / q + k * k) / a0])
    f0, q = 38.13547087602444, 0.5003270373238773
    k = math.tan(math.pi * f0 / sr)
    a0 = 1.0 + k / q + k * k
    b2 = np.array([1.0, -2.0, 1.0])
    a2 = np.array([1.0, 2.0 * (k * k - 1.0) / a0, (1.0 - k / q + k * k) / a0])
    return (b1, a1), (b2, a2)


class Biquad:
    """Exact biquad (direct form I), processed one block at a time with numpy (no scipy in TD).

    The all-pole part is a convolution with its impulse response truncated to the block length, which is exact
    inside the block; the previous outputs enter as an equivalent input. State carries across blocks, so any
    block split gives the same output as one sample-by-sample pass (to float rounding)."""

    def __init__(self, b, a):
        self.set_coeffs(b, a)
        self.reset()

    def set_coeffs(self, b, a):
        b = np.asarray(b, dtype=np.float64)
        a = np.asarray(a, dtype=np.float64)
        self.b = b / a[0]
        self.a = a / a[0]
        self._h = {}

    def reset(self):
        self.x1 = self.x2 = self.y1 = self.y2 = 0.0

    def _imp(self, n):
        h = self._h.get(n)
        if h is None:
            a1, a2 = float(self.a[1]), float(self.a[2])
            hl = [0.0] * n
            hl[0] = 1.0
            if n > 1:
                hl[1] = -a1
            for i in range(2, n):
                hl[i] = -a1 * hl[i - 1] - a2 * hl[i - 2]
            h = self._h[n] = np.array(hl)
        return h

    MAX_BLOCK = 2048          # longer input is split (convolution cost grows with the block length squared)

    def process(self, x):
        x = np.asarray(x, dtype=np.float64)
        n = x.size
        if n == 0:
            return x.copy()
        if n > self.MAX_BLOCK:
            return np.concatenate([self._block(x[i:i + self.MAX_BLOCK]) for i in range(0, n, self.MAX_BLOCK)])
        return self._block(x)

    def _block(self, x):
        n = x.size
        b0, b1, b2 = self.b
        a1, a2 = self.a[1], self.a[2]
        xe = np.empty(n + 2)
        xe[0], xe[1] = self.x2, self.x1
        xe[2:] = x
        v = b0 * xe[2:] + b1 * xe[1:-1] + b2 * xe[:-2]
        v[0] -= a1 * self.y1 + a2 * self.y2
        if n > 1:
            v[1] -= a2 * self.y1
        y = np.convolve(v, self._imp(n))[:n]
        self.x2, self.x1 = float(xe[-2]), float(xe[-1])
        if n > 1:
            self.y2, self.y1 = float(y[-2]), float(y[-1])
        else:
            self.y2, self.y1 = self.y1, float(y[-1])
        return y


class OneEuro:
    """One Euro filter (Casiez et al. 2012) on a scalar or a numpy vector, fixed sample rate `freq`."""

    def __init__(self, freq, min_cutoff=1.0, beta=0.0, d_cutoff=1.0):
        self.freq = float(freq)
        self.min_cutoff = float(min_cutoff)
        self.beta = float(beta)
        self.d_cutoff = float(d_cutoff)
        self.reset()

    def reset(self):
        self.x = None
        self.dx = None

    def _alpha(self, cutoff):
        return 1.0 / (1.0 + self.freq / (2.0 * math.pi * cutoff))

    def __call__(self, x):
        x = np.array(x, dtype=np.float64)
        if self.x is None:
            self.x = x
            self.dx = np.zeros_like(x)
            return x.copy()
        dx = (x - self.x) * self.freq
        self.dx = self.dx + self._alpha(self.d_cutoff) * (dx - self.dx)
        cutoff = self.min_cutoff + self.beta * np.abs(self.dx)
        a = 1.0 / (1.0 + self.freq / (2.0 * math.pi * cutoff))
        self.x = self.x + a * (x - self.x)
        return self.x.copy()


# ----------------------------------------------------------------------------------------------- pitch

class Yin:
    """YIN pitch on one frame of n samples: difference function (FFT), CMNDF, absolute threshold, parabolic
    interpolation. Integration window W = n - tau_max, so the frame holds W + tau_max samples."""

    def __init__(self, sr, n, f0_min, f0_max, thresh):
        self.sr = sr
        self.n = n
        self.thresh = thresh
        self.set_range(f0_min, f0_max)

    def set_range(self, f0_min, f0_max):
        self.tau_min = max(2, int(math.floor(self.sr / f0_max)))
        self.tau_max = min(self.n // 2, int(math.ceil(self.sr / f0_min)) + 1)
        self.W = self.n - self.tau_max

    def cmndf(self, x):
        """Return (d, d') for lags 0..tau_max, or None for a silent frame."""
        n, w, tmax = self.n, self.W, self.tau_max
        e = x * x
        cs = np.empty(n + 1)
        cs[0] = 0.0
        np.cumsum(e, out=cs[1:])
        e0 = cs[w]
        if e0 <= 1e-10 * w:
            return None
        fa = np.fft.rfft(x[:w], n)
        fb = np.fft.rfft(x, n)
        r = np.fft.irfft(np.conj(fa) * fb, n)[:tmax + 1]
        et = cs[w:w + tmax + 1] - cs[0:tmax + 1]
        d = e0 + et - 2.0 * r
        d[0] = 0.0
        np.maximum(d, 0.0, out=d)
        cum = np.cumsum(d[1:])
        dp = np.ones(tmax + 1)
        dp[1:] = d[1:] * np.arange(1, tmax + 1) / np.maximum(cum, 1e-30)
        return d, dp

    @staticmethod
    def _interp(d, t, tmax):
        if t <= 0 or t >= tmax:
            return float(t)
        y0, y1, y2 = d[t - 1], d[t], d[t + 1]
        den = y0 - 2.0 * y1 + y2
        if den <= 0.0:
            return float(t)
        s = 0.5 * (y0 - y2) / den
        return t + max(-1.0, min(1.0, s))

    def __call__(self, x, want_candidates=False):
        """Return (f0_hz, voicing, candidates). candidates = (tau array, d' array) of every CMNDF trough."""
        res = self.cmndf(x)
        if res is None:
            return 0.0, 0.0, None
        d, dp = res
        lo, hi = self.tau_min, self.tau_max      # search lo .. hi-1 (needs hi for the parabola)
        seg = dp[lo:hi]
        below = np.flatnonzero(seg < self.thresh)
        if below.size:
            t = lo + int(below[0])
            while t + 1 < hi and dp[t + 1] < dp[t]:
                t += 1
        else:
            t = lo + int(np.argmin(seg))
        tau = self._interp(d, t, hi)
        voicing = 1.0 - float(dp[t])
        voicing = 0.0 if voicing < 0.0 else (1.0 if voicing > 1.0 else voicing)
        cands = None
        if want_candidates:
            mid = dp[lo:hi]
            m = (mid < dp[lo - 1:hi - 1]) & (mid <= dp[lo + 1:hi + 1]) & (mid < 1.0)
            idx = np.flatnonzero(m) + lo
            taus = np.array([self._interp(d, int(i), hi) for i in idx])
            cands = (taus, dp[idx].copy())
        return self.sr / tau, voicing, cands


# ----------------------------------------------------------------------------------------------- spectrum helpers

def band_matrix(sr, n_fft, n_bands=N_BANDS, fmin=BAND_FMIN, fmax=BAND_FMAX):
    """(n_bands, n_fft/2+1) weights: fraction of each FFT bin's width that falls inside each log-spaced band.
    Bands narrower than a bin (the lowest ones) take a fraction of a bin, so nothing is double counted."""
    edges = fmin * (fmax / fmin) ** (np.arange(n_bands + 1) / n_bands)
    df = sr / n_fft
    k = np.arange(n_fft // 2 + 1)
    lo = (k - 0.5) * df
    hi = (k + 0.5) * df
    w = np.minimum(hi[None, :], edges[1:, None]) - np.maximum(lo[None, :], edges[:-1, None])
    return np.clip(w, 0.0, None) / df, edges


class _Ring:
    """Fixed-capacity ring of scalars or vectors (order doesn't matter: used for percentiles / medians)."""

    def __init__(self, cap, width=None):
        self.cap = cap
        self.a = np.zeros((cap,) if width is None else (cap, width))
        self.n = 0
        self.pos = 0

    def clear(self):
        self.n = 0
        self.pos = 0

    def push(self, v):
        self.a[self.pos] = v
        self.pos = (self.pos + 1) % self.cap
        if self.n < self.cap:
            self.n += 1

    def fill(self, rows):
        self.clear()
        for r in rows[-self.cap:]:
            self.push(r)

    def data(self):
        return self.a[:self.n] if self.n < self.cap else self.a


# ----------------------------------------------------------------------------------------------- analyzer

class Analyzer:
    """Streaming analyser. Feed mono float samples with process(); it returns one dict per completed 10 ms frame."""

    def __init__(self, sr=48000, keep_candidates=False, **params):
        self.sr = int(round(sr))
        if self.sr < 8000:
            raise ValueError('sample rate too low: %r' % sr)
        self.p = dict(DEFAULTS)
        self._check(params)
        self.p.update(params)
        self.keep_candidates = keep_candidates
        self.hop = int(round(self.sr / FPS))
        self.n_fft = 1 << int(round(math.log2(2048 * self.sr / 48000.0)))
        self.n_flux = self.n_fft // 2
        self.n_lvl = int(round(0.020 * self.sr))
        sr, n = self.sr, self.n_fft
        self._win = np.hanning(n + 1)[:n]                 # periodic Hann
        self._win_f = np.hanning(self.n_flux + 1)[:self.n_flux]
        self._pscale = 2.0 / (n * float(np.sum(self._win ** 2)))   # one-sided power -> mean square
        self._freqs = np.fft.rfftfreq(n, 1.0 / sr)
        self._bandW, self.band_edges = band_matrix(sr, n)
        self.band_centres = np.sqrt(self.band_edges[:-1] * self.band_edges[1:])
        self._sel_c = np.flatnonzero((self._freqs >= BAND_FMIN) & (self._freqs <= BAND_FMAX))
        self._sel_flat = np.flatnonzero((self._freqs >= 100.0) & (self._freqs <= 6000.0))
        ff = np.fft.rfftfreq(self.n_flux, 1.0 / sr)
        self._sel_f = np.flatnonzero((ff >= 100.0) & (ff <= BAND_FMAX))
        self._flux_c = math.sqrt(float(np.sum(self._win_f ** 2)))   # bin magnitude of unit-RMS white noise
        (kb1, ka1), (kb2, ka2) = k_weighting_coeffs(sr)
        self._kw1 = Biquad(kb1, ka1)
        self._kw2 = Biquad(kb2, ka2)
        self._hp = None
        self._hp_hz = None
        self._yin = Yin(sr, n, self.p['f0_min'], self.p['f0_max'], self.p['yin_thresh'])
        self._derive()
        self.reset()

    # -- parameters
    @staticmethod
    def _check(params):
        bad = [k for k in params if k not in DEFAULTS]
        if bad:
            raise KeyError('unknown analysis parameter(s): %s' % ', '.join(sorted(bad)))

    def set_params(self, **params):
        self._check(params)
        changed = {k: v for k, v in params.items() if self.p.get(k) != v}
        if not changed:
            return
        self.p.update(changed)
        if 'f0_min' in changed or 'f0_max' in changed:
            self._yin.set_range(self.p['f0_min'], self.p['f0_max'])
        self._yin.thresh = self.p['yin_thresh']
        self._derive()

    def _derive(self):
        p = self.p
        hz = float(p['hp_hz'])
        if hz <= 0:
            self._hp = None
        elif hz != self._hp_hz or self._hp is None:
            b, a = highpass_coeffs(min(hz, 0.45 * self.sr), self.sr)
            if self._hp is None:
                self._hp = Biquad(b, a)
            else:
                self._hp.set_coeffs(b, a)
        self._hp_hz = hz
        ms = lambda v: max(1, int(round(v / 1000.0 * FPS)))
        self._attack = ms(p['attack_ms'])
        self._hold = ms(p['hold_ms'])
        self._release = ms(p['release_ms'])
        self._flux_hold = ms(p['flux_hold_ms'])
        self._gap = ms(p['onset_gap_ms'])
        self._merge = ms(p['onset_merge_ms'])
        self._decay = float(p['pitch_decay']) ** (50.0 / FPS)     # web decay is per 20 ms frame
        s = float(p['smooth'])
        for name, f in getattr(self, '_euro', {}).items():
            mc, beta = _EURO[name]
            f.min_cutoff = mc / s if s > 0 else mc
            f.beta = beta

    # -- state
    def reset(self):
        """Forget everything (buffers, noise floor, pitch history, counters)."""
        p = self.p
        self.frame = 0
        self.onset_count = 0
        self._pending = np.zeros(0)
        self._buf = np.zeros(self.n_fft)
        for f in (self._kw1, self._kw2):
            f.reset()
        if self._hp is not None:
            self._hp.reset()
        self._kring = deque([0.0] * 40, maxlen=40)
        self._kfast = deque([0.0] * 5, maxlen=5)
        n_noise = max(10, int(round(p['noise_secs'] * FPS)))
        self._noise_ring = _Ring(n_noise)
        self._band_ring = _Ring(n_noise, N_BANDS)
        self.noise_db = float(p['noise_init_db'])
        self.band_noise = np.full(N_BANDS, self.noise_db - 10.0 * math.log10(N_BANDS))
        self._calib_left = 0
        self._calib_lv = []
        self._calib_bd = []
        self.calibrated_db = None
        self._mf_prev = None
        self._flux_hist = deque(maxlen=max(5, int(round(p['onset_win_s'] * FPS))))
        self._cand = None
        self._last_onset = -10 ** 9
        self._pk = DB_FLOOR
        self._dip = 0.0
        self._flux_act = 0
        self.vad = 0
        self._raw_run = 0
        self._off_run = 0
        self._on_since = 0
        self._ref = deque(maxlen=15)
        self._pend = []
        self._med = deque(maxlen=max(1, int(p['median_frames'])))
        self._last_voiced = -10 ** 9
        self._pring = _Ring(max(10, int(round(p['pitch_median_secs'] * FPS))))
        self.median_hz = 0.0
        self._pitch_st = 0.0
        self._pitchN = 0.0
        self._agc_avg = float(p['agc_target_db'])
        n_syl = max(10, int(round(p['syl_win_s'] * FPS)))
        self._syl = deque(maxlen=n_syl)
        self._syl_on = 0
        self._syl_vad = 0
        self._euro = {k: OneEuro(FPS, *v) for k, v in _EURO.items()}
        self._derive()

    def calibrate(self, seconds=None):
        """Record `seconds` (default calib_secs) of room tone and restart the noise floor from it."""
        secs = self.p['calib_secs'] if seconds is None else seconds
        self._calib_left = max(1, int(round(secs * FPS)))
        self._calib_lv = []
        self._calib_bd = []

    @property
    def calibrating(self):
        return self._calib_left > 0

    # -- processing
    def process(self, x):
        """Feed mono samples (any length, any chunking). Returns the list of new frames (dicts)."""
        x = np.asarray(x, dtype=np.float64).ravel()
        if x.size == 0:
            return []
        buf = np.concatenate((self._pending, x)) if self._pending.size else x
        hop = self.hop
        nh = buf.size // hop
        out = [self._hop(buf[i * hop:(i + 1) * hop]) for i in range(nh)]
        self._pending = buf[nh * hop:].copy()
        return out

    def _hop(self, x):
        p = self.p
        hop = self.hop
        i = self.frame

        # filters: high-pass for analysis, K-weighting (on the unfiltered input, as BS.1770) for loudness
        y = self._hp.process(x) if self._hp is not None else x
        kx = self._kw2.process(self._kw1.process(x))
        buf = self._buf
        buf[:-hop] = buf[hop:]
        buf[-hop:] = y

        # levels
        tail = buf[-self.n_lvl:]
        level_db = _db_pow(float(np.dot(tail, tail)) / tail.size)
        kms = float(np.dot(kx, kx)) / kx.size
        self._kring.append(kms)
        self._kfast.append(kms)
        lufs = -0.691 + _db_pow(sum(self._kring) / 40.0) if sum(self._kring) > 0 else DB_FLOOR
        lufs_fast = -0.691 + _db_pow(sum(self._kfast) / 5.0) if sum(self._kfast) > 0 else DB_FLOOR

        noise_db = self.noise_db
        snr = level_db - noise_db

        # pitch
        f0_raw, voicing, cands = self._yin(buf, self.keep_candidates)

        # spectrum
        X = np.fft.rfft(buf * self._win)
        P = (X.real * X.real + X.imag * X.imag) * self._pscale
        band_db = 10.0 * np.log10(np.maximum(self._bandW @ P, _P_FLOOR))
        mag = np.sqrt(P[self._sel_c])
        tot = float(mag.sum())
        if tot > 1e-9:
            fc = self._freqs[self._sel_c]
            centroid = float(np.dot(fc, mag)) / tot
            cm = np.cumsum(mag)
            rolloff = float(fc[min(int(np.searchsorted(cm, 0.85 * cm[-1])), fc.size - 1)])
        else:
            centroid = rolloff = 0.0
        pf = P[self._sel_flat]
        am = float(pf.mean())
        flatness = float(np.exp(np.mean(np.log(pf + 1e-30)))) / am if am > 1e-14 else 0.0

        # spectral flux (SuperFlux-style: log magnitude, 3-bin max filter on the previous frame, half-wave rect.)
        mf = np.abs(np.fft.rfft(buf[-self.n_flux:] * self._win_f))[self._sel_f]
        lam = 1.0 / (self._flux_c * 10.0 ** (noise_db / 20.0))
        lam = min(max(lam, 1.0), 1e6)
        L = np.log10(1.0 + lam * mf)
        if self._mf_prev is None:
            flux = 0.0
        else:
            Lp = np.log10(1.0 + lam * self._mf_prev)
            mx = Lp.copy()
            np.maximum(mx[1:], Lp[:-1], out=mx[1:])
            np.maximum(mx[:-1], Lp[1:], out=mx[:-1])
            flux = float(np.mean(np.maximum(L - mx, 0.0)))
        self._mf_prev = mf

        # adaptive threshold from the past 0.5 s (this frame excluded)
        fh = self._flux_hist
        if len(fh) >= 5:
            arr = np.fromiter(fh, dtype=np.float64, count=len(fh))
            med = float(np.median(arr))
            mad = float(np.median(np.abs(arr - med)))
        else:
            med, mad = flux, 0.0
        thr = med + p['onset_k'] * mad + p['onset_delta']
        strong = flux > thr

        # onset peak picking: the previous frame is a candidate (1 frame look-ahead)
        onset = 0
        strength = 0.0
        c = self._cand
        if c is not None:
            c_flux, c_thr, c_snr, c_prev = c
            since = (i - 1) - self._last_onset
            if (c_flux >= c_prev and c_flux > flux and c_flux > c_thr and c_snr >= p['onset_snr_db']
                    and since >= self._gap and (since >= self._merge or self._dip >= p['onset_dip_db'])):
                onset = 1
                self._last_onset = i - 1
                self.onset_count += 1
                strength = min(1.0, (c_flux - c_thr) / max(c_thr, 1e-3))
                self._pk = level_db
                self._dip = 0.0
        self._pk = max(self._pk, level_db)
        self._dip = max(self._dip, self._pk - level_db)
        self._cand = (flux, thr, snr, c[0] if c is not None else 0.0)
        fh.append(flux)

        # voice activity (raw decision + hysteresis)
        self._flux_act = self._flux_hold if strong else max(0, self._flux_act - 1)
        raw = snr >= p['vad_snr_db'] and (voicing >= p['vad_voicing'] or self._flux_act > 0)
        calibrating = self._calib_left > 0
        if self.vad:
            self._off_run = 0 if raw else self._off_run + 1
            if self._off_run >= self._release and i - self._on_since >= self._hold:
                self.vad = 0
                self._raw_run = 0
        else:
            self._raw_run = self._raw_run + 1 if raw else 0
            if self._raw_run >= self._attack:
                self.vad = 1
                self._on_since = i
                self._off_run = 0
        if calibrating:
            self.vad = 0
            self._raw_run = 0
        vad = self.vad

        # noise floor: minimum statistics over non-speech frames (or calibration)
        if calibrating:
            self._calib_lv.append(level_db)
            self._calib_bd.append(band_db)
            self._calib_left -= 1
            if self._calib_left == 0:
                self._noise_ring.fill(self._calib_lv)
                self._band_ring.fill(self._calib_bd)
                self.noise_db = float(np.percentile(self._noise_ring.data(), p['noise_pct']))
                self.band_noise = np.percentile(self._band_ring.data(), p['noise_pct'], axis=0)
                self.calibrated_db = self.noise_db
        elif not p['noise_lock'] and not vad and not raw:
            self._noise_ring.push(level_db)
            self._band_ring.push(band_db)
            if self._noise_ring.n >= 50:
                self.noise_db = float(np.percentile(self._noise_ring.data(), p['noise_pct']))
                if i % 10 == 0:
                    self.band_noise = np.percentile(self._band_ring.data(), p['noise_pct'], axis=0)

        # pitch post-processing: octave guard, 5-frame median, speaker median, hold / decay
        voiced_raw = (voicing >= p['voiced_min'] and snr >= p['vad_snr_db'] and not calibrating
                      and p['f0_min'] <= f0_raw <= p['f0_max'])
        accepted = False
        if voiced_raw:
            lf = math.log2(f0_raw)
            if i - self._last_voiced > 30:          # new phrase after 300 ms: forget the reference
                self._ref.clear()
                self._pend = []
                self._med.clear()
            self._last_voiced = i
            if not self._ref:
                accepted = True
            else:
                ref = float(np.median(np.fromiter(self._ref, dtype=np.float64)))
                if abs(12.0 * (lf - ref)) <= p['guard_st']:
                    accepted = True
                    self._pend = []
                else:
                    if self._pend and abs(12.0 * (lf - self._pend[-1])) <= 2.0:
                        self._pend.append(lf)
                    else:
                        self._pend = [lf]
                    if len(self._pend) >= int(p['guard_frames']):
                        prev = self._pend[:-1]
                        self._ref.clear()
                        self._ref.extend(prev)
                        self._med.clear()
                        self._med.extend(prev)
                        self._pend = []
                        accepted = True
            if accepted:
                self._ref.append(lf)
                self._med.append(lf)
        if accepted:
            f0_hz = 2.0 ** float(np.median(np.fromiter(self._med, dtype=np.float64)))
            self._pring.push(f0_hz)
            self.median_hz = float(np.median(self._pring.data()))
            st = 12.0 * math.log2(f0_hz / self.median_hz)
            cl = p['pitch_clamp_st']
            self._pitch_st = max(-cl, min(cl, st))
            self._pitchN = max(-1.0, min(1.0, self._pitch_st / p['pitch_div_st']))
        else:
            f0_hz = 0.0
            self._pitchN *= self._decay

        # web-named outputs (absolute windows) + One Euro smoothing
        if p['agc'] and vad:
            self._agc_avg += (lufs_fast - self._agc_avg) / max(1.0, p['agc_tau_s'] * FPS)
        off = max(-24.0, min(24.0, p['agc_target_db'] - self._agc_avg)) if p['agc'] else 0.0
        span = max(1.0, p['win_hi_db'] - p['win_lo_db'])
        loud = _clip01((lufs_fast + off - p['win_lo_db']) / span)
        bright = _clip01((centroid - p['bright_lo']) / max(1.0, p['bright_hi'] - p['bright_lo']))
        flat = _clip01(math.sqrt(flatness) / p['flat_scale'])
        spec = np.clip((band_db - self.band_noise - p['spec_margin_db']) / max(1.0, p['spec_range_db']), 0.0, 1.0)
        pitchN = self._pitchN
        if p['smooth'] > 0:
            e = self._euro
            loud = float(e['loud'](loud))
            pitchN = float(e['pitchN'](pitchN))
            bright = float(e['bright'](bright))
            flat = float(e['flat'](flat))
            spec = np.clip(e['spec'](spec), 0.0, 1.0)

        # syllable rate: onsets per second of VAD over the last 4 s
        if len(self._syl) == self._syl.maxlen:
            o, v = self._syl[0]
            self._syl_on -= o
            self._syl_vad -= v
        self._syl.append((onset, vad))
        self._syl_on += onset
        self._syl_vad += vad
        vsec = self._syl_vad / FPS
        syl_rate = self._syl_on / vsec if vsec >= 0.25 else 0.0

        fr = {
            'frame': float(i), 'time_s': (i + 1) * hop / self.sr,
            'level_db': level_db, 'loudness_lufs': lufs, 'loudness_fast': lufs_fast,
            'noise_db': noise_db, 'snr_db': snr, 'vad': float(vad),
            'f0_raw': f0_raw, 'voicing': voicing, 'f0_hz': f0_hz, 'voiced': float(accepted),
            'pitch_st': self._pitch_st, 'median_hz': self.median_hz,
            'centroid_hz': centroid, 'rolloff_hz': rolloff, 'flatness': flatness,
            'flux': flux, 'flux_thr': thr,
            'onset': float(onset), 'onset_strength': strength, 'onset_count': float(self.onset_count),
            'syl_rate': syl_rate,
            'loud': loud, 'silent': 1.0 - vad, 'pitchN': pitchN, 'bright': bright, 'flat': flat,
            'calibrating': float(calibrating),
            'spec': spec, 'band_db': band_db,
        }
        if self.keep_candidates:
            fr['cands'] = cands
        self.frame = i + 1
        return fr


# ----------------------------------------------------------------------------------------------- batch

def pyin_viterbi(cands, snr_db, sr, f0_min=60.0, f0_max=900.0, snr_min=8.0, cents_per_bin=20.0,
                 max_step_st=4.0, p_switch=0.01, beta_ab=(2.0, 18.0)):
    """pYIN-style pitch path over YIN candidates (Mauch & Dixon 2014, simplified).

    cands: per frame None or (tau array, d' array). Candidate probabilities come from a Beta(2, 18) prior over
    the YIN threshold (a candidate wins every threshold for which it is the first trough below it). Hidden states:
    pitch bins (20 cents) x {voiced, unvoiced}; triangular pitch transitions up to +-4 semitones per 10 ms;
    voicing switches with probability 0.01. Frames below `snr_min` can't be voiced. Returns f0 per frame (0 = unvoiced)."""
    T = len(cands)
    if T == 0:
        return np.zeros(0)
    nb = int(math.floor(1200.0 * math.log2(f0_max / f0_min) / cents_per_bin)) + 1
    bin_hz = f0_min * 2.0 ** (np.arange(nb) * cents_per_bin / 1200.0)
    ns = 200
    s = (np.arange(ns) + 0.5) / ns
    a, b = beta_ab
    w = s ** (a - 1) * (1 - s) ** (b - 1)
    w /= w.sum()
    cdf = np.concatenate(([0.0], np.cumsum(w)))

    def F(v):  # prior mass of thresholds s <= v
        return cdf[np.clip(np.searchsorted(s, v, side='right'), 0, ns)]

    obs_v = np.zeros((T, nb))
    cand_f = [None] * T
    for t, c in enumerate(cands):
        if c is None or snr_db[t] < snr_min or len(c[0]) == 0:
            continue
        taus, dv = c
        f = sr / taus
        ok = (f >= f0_min) & (f <= f0_max)
        prior_min = np.minimum.accumulate(np.concatenate(([np.inf], dv[:-1])))
        pr = np.where(dv < prior_min, F(np.minimum(prior_min, 1.0)) - F(dv), 0.0)
        pr = np.where(ok, np.maximum(pr, 0.0), 0.0)
        bins = np.clip(np.round(1200.0 * np.log2(np.maximum(f, 1e-9) / f0_min) / cents_per_bin).astype(int), 0, nb - 1)
        np.add.at(obs_v[t], bins, pr)
        cand_f[t] = (f, pr, bins)
    pv = np.minimum(obs_v.sum(axis=1), 1.0)
    obs_u = (1.0 - pv) / nb
    with np.errstate(divide='ignore'):
        lov = np.log(obs_v + 1e-300)
        lou = np.log(obs_u + 1e-300)[:, None] * np.ones((1, nb))
    K = max(1, int(round(max_step_st * 100.0 / cents_per_bin)))
    dlt = np.abs(np.arange(nb)[:, None] - np.arange(nb)[None, :])
    tri = np.where(dlt <= K, (K + 1 - dlt).astype(float), 0.0)
    tri /= tri.sum(axis=1, keepdims=True)
    with np.errstate(divide='ignore'):
        lT = np.log(tri)
    ls, lw = math.log(1.0 - p_switch), math.log(p_switch)
    dv_ = lov[0] - math.log(2 * nb)
    du_ = lou[0] - math.log(2 * nb)
    bp = np.zeros((T, 2 * nb), dtype=np.int32)
    for t in range(1, T):
        A = dv_[:, None] + lT
        U = du_[:, None] + lT
        av = A.argmax(axis=0)
        au = U.argmax(axis=0)
        mv = A[av, np.arange(nb)]
        mu = U[au, np.arange(nb)]
        # into voiced
        vv, uv = mv + ls, mu + lw
        new_v = np.where(vv >= uv, vv, uv) + lov[t]
        bp[t, :nb] = np.where(vv >= uv, av, nb + au)
        # into unvoiced
        uu, vu = mu + ls, mv + lw
        new_u = np.where(uu >= vu, uu, vu) + lou[t]
        bp[t, nb:] = np.where(uu >= vu, nb + au, av)
        dv_, du_ = new_v, new_u
    state = int(np.argmax(np.concatenate((dv_, du_))))
    path = np.zeros(T, dtype=np.int64)
    for t in range(T - 1, -1, -1):
        path[t] = state
        state = bp[t, state] if t > 0 else state
    f0 = np.zeros(T)
    for t in range(T):
        st = path[t]
        if st >= nb:
            continue
        cf = cand_f[t]
        if cf is not None:
            f, pr, bins = cf
            near = np.flatnonzero((np.abs(bins - st) <= 1) & (pr > 0))
            if near.size:
                f0[t] = float(f[near[np.argmax(pr[near])]])
                continue
        f0[t] = float(bin_hz[st])
    return f0


def _runs(mask):
    """[(start, end)) index runs where mask is True."""
    m = np.concatenate(([False], np.asarray(mask, bool), [False]))
    d = np.diff(m.astype(np.int8))
    return list(zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)))


class Analysis:
    """Result of analyze(): per-frame arrays + batch extras."""

    def __init__(self, frames, an, viterbi):
        self.sr = an.sr
        self.hop = an.hop
        self.params = dict(an.p)
        n = len(frames)
        self.n = n
        self.f = {k: np.array([fr[k] for fr in frames], dtype=np.float64) for k in SCALARS}
        self.spec = np.array([fr['spec'] for fr in frames]).reshape(n, N_BANDS)
        self.band_db = np.array([fr['band_db'] for fr in frames]).reshape(n, N_BANDS)
        self.times = self.f['time_s']
        self.band_centres = an.band_centres
        p = an.p
        f = self.f

        # pitch path (two-pass)
        if viterbi and n:
            self.f0_viterbi = pyin_viterbi([fr.get('cands') for fr in frames], f['snr_db'], an.sr,
                                           p['f0_min'], p['f0_max'], p['vad_snr_db'])
        else:
            self.f0_viterbi = f['f0_hz'].copy()

        # exact (non-causal) activity: global noise floor, closing / opening without lag
        lv = f['level_db']
        quiet = lv[f['vad'] == 0]
        noise = float(np.percentile(quiet if quiet.size >= 50 else lv, p['noise_pct'])) if n else DB_FLOOR
        if an.calibrated_db is not None:
            noise = an.calibrated_db
        act = (lv - noise >= p['vad_snr_db']) & ((f['voicing'] >= p['vad_voicing']) | (f['flux'] > f['flux_thr']))
        for a, b in _runs(~act):                      # fill gaps shorter than the release time
            if a > 0 and b < n and b - a < an._release:
                act[a:b] = True
        for a, b in _runs(act):                       # drop blips shorter than the attack time
            if b - a < an._attack:
                act[a:b] = False
        self.active = act
        self.noise_global_db = noise
        centre = self.times - 0.010                   # level window centre
        on = np.flatnonzero(act)
        if on.size:
            a0, a1 = max(0, on[0] - 5), min(n - 1, on[-1] + 5)
        else:
            a0, a1 = 0, max(0, n - 1)
        self.trim = (int(a0), int(a1))
        self.start_s = float(centre[a0]) if n else 0.0
        self.end_s = float(centre[a1]) if n else 0.0
        self.pauses = []                              # silent runs >= 240 ms inside the trimmed clip, in seconds
        for a, b in (_runs(~act[a0:a1 + 1]) if n else []):
            if b - a >= 24:
                self.pauses.append((float(centre[a + a0]), float(centre[b - 1 + a0]) + 1.0 / FPS))

        # web-style stats over the trimmed clip
        sl = slice(a0, a1 + 1)
        m = max(1, a1 - a0 + 1)
        sp = act[sl]
        speak = int(sp.sum())
        fv = self.f0_viterbi[sl]
        voiced = fv[(fv > 0) & sp]
        onsets = f['onset'][sl]
        self.stats = {
            'dur': m / FPS,
            'medHz': float(np.median(voiced)) if voiced.size else 150.0,
            'meanLoud': float(f['loud'][sl][sp].mean()) if speak else 0.0,
            'meanBright': float(f['bright'][sl][sp].mean()) if speak else 0.0,
            'silence': 1.0 - speak / m,
            'rate': float(onsets.sum()) / (speak / FPS) if speak else 0.0,
        }
        self.median_hz = self.stats['medHz']

    def onset_times(self):
        """Estimated attack times (s) of the detected onsets (detection frame minus the ~20 ms detector lag)."""
        idx = np.flatnonzero(self.f['onset'] > 0)
        return self.times[idx] - ONSET_LAG_S


def analyze(x, sr=48000, viterbi=True, calibrate_first=None, **params):
    """Analyse a whole signal (mono, or (channels, samples) / (samples, channels) which is averaged to mono).

    The per-frame features are exactly the streaming ones (same Analyzer, one call). `calibrate_first` = seconds
    of room tone at the start to calibrate on, like pressing Calibrate before speaking."""
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 2:
        x = x.mean(axis=0) if x.shape[0] <= 8 else x.mean(axis=1)
    an = Analyzer(sr, keep_candidates=viterbi, **params)
    if calibrate_first:
        an.calibrate(calibrate_first)
    frames = an.process(x)
    return Analysis(frames, an, viterbi)
