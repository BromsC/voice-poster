"""Deterministic synthetic test signals (numpy only). No audio files are committed."""

import math

import numpy as np

from vp_core.analysis import Biquad, highpass_coeffs

SR = 48000


def db_to_rms(db):
    return 10.0 ** (db / 20.0)


def sine(f, dur, sr=SR, rms_db=-20.0, phase=0.0):
    t = np.arange(int(round(dur * sr))) / sr
    return math.sqrt(2.0) * db_to_rms(rms_db) * np.sin(2 * math.pi * f * t + phase)


def harmonic(f0, harmonics, dur, sr=SR, rms_db=-20.0, seed=0):
    rng = np.random.default_rng(seed)
    t = np.arange(int(round(dur * sr))) / sr
    x = sum(np.sin(2 * math.pi * f0 * h * t + rng.uniform(0, 2 * math.pi)) for h in harmonics)
    return set_rms(x, rms_db)


def glide(f_start, f_end, dur, sr=SR, rms_db=-20.0, harmonics=(1,)):
    """Exponential (log-frequency) glide. Returns (signal, instantaneous f0 per sample)."""
    n = int(round(dur * sr))
    t = np.arange(n) / sr
    r = f_end / f_start
    f = f_start * r ** (t / dur)
    ph = 2 * math.pi * f_start * dur / math.log(r) * (r ** (t / dur) - 1.0)
    x = sum(np.sin(h * ph) / h for h in harmonics)
    return set_rms(x, rms_db), f


def set_rms(x, rms_db):
    r = math.sqrt(float(np.mean(x * x)))
    return x * (db_to_rms(rms_db) / r) if r > 0 else x


def white(dur, sr=SR, rms_db=-20.0, seed=1):
    rng = np.random.default_rng(seed)
    return set_rms(rng.standard_normal(int(round(dur * sr))), rms_db)


def pink(dur, sr=SR, rms_db=-20.0, seed=2):
    """1/f power noise by spectral shaping."""
    rng = np.random.default_rng(seed)
    n = int(round(dur * sr))
    X = np.fft.rfft(rng.standard_normal(n))
    f = np.fft.rfftfreq(n, 1 / sr)
    f[0] = f[1]
    X /= np.sqrt(f)
    X[0] = 0
    return set_rms(np.fft.irfft(X, n), rms_db)


def _filt(x, b, a, block=480):
    bq = Biquad(b, a)
    return np.concatenate([bq.process(x[i:i + block]) for i in range(0, x.size, block)]) if x.size else x


def resonator(x, freq, bw, sr=SR):
    """Klatt formant resonator (unity gain at DC)."""
    r = math.exp(-math.pi * bw / sr)
    B = 2 * r * math.cos(2 * math.pi * freq / sr)
    C = -r * r
    A = 1 - B - C
    return _filt(x, [A, 0.0, 0.0], [1.0, -B, -C])


VOWELS = {  # F1..F4 (Hz) with bandwidths, adult male-ish (Peterson & Barney / Klatt)
    'a': [(730, 90), (1090, 110), (2440, 140), (3400, 200)],
    'i': [(270, 60), (2290, 100), (3010, 150), (3500, 200)],
    'u': [(300, 70), (870, 90), (2240, 140), (3400, 200)],
    'e': [(530, 80), (1840, 100), (2480, 140), (3500, 200)],
    'o': [(570, 80), (840, 100), (2410, 140), (3400, 200)],
}


def glottal_pulses(f0, dur, sr=SR, jitter=0.01, shimmer=0.05, seed=3, f0_contour=None):
    """Rosenberg glottal flow derivative pulse train with jitter (period) and shimmer (amplitude).
    f0 may be a constant or f0_contour(t) -> Hz. Returns (signal, per-sample actual f0 = 1 / jittered period)."""
    rng = np.random.default_rng(seed)
    n = int(round(dur * sr))
    g = np.zeros(n + 4000)
    fnom = np.zeros(n)
    pos = 0.0
    while pos < n:
        fc = f0_contour(pos / sr) if f0_contour else f0
        T0 = sr / fc * (1.0 + jitter * rng.standard_normal())
        amp = 1.0 + shimmer * rng.standard_normal()
        tp, tn = 0.40 * T0, 0.16 * T0
        k = np.arange(int(math.ceil(tp + tn)))
        pulse = np.where(k < tp, 0.5 * (1 - np.cos(math.pi * k / tp)),
                         np.where(k < tp + tn, np.cos(math.pi * (k - tp) / (2 * tn)), 0.0))
        i0 = int(pos)
        g[i0:i0 + k.size] += amp * pulse
        fnom[i0:min(n, int(pos + T0))] = sr / T0
        pos += T0
    dg = np.diff(g[:n + 1])                      # radiation: flow derivative
    return dg, fnom


def vowel(f0, dur, vowel_name='a', sr=SR, rms_db=-20.0, jitter=0.01, shimmer=0.05, aspiration_db=-30.0,
          seed=3, f0_contour=None):
    """Synthetic vowel: glottal pulses through formant resonators + a little aspiration noise.
    Returns (signal, per-sample actual f0)."""
    src, fnom = glottal_pulses(f0, dur, sr, jitter, shimmer, seed, f0_contour)
    src = set_rms(src, 0.0)
    if aspiration_db is not None:
        src = src + white(dur, sr, aspiration_db, seed + 100)[:src.size]
    y = src
    for fr, bw in VOWELS[vowel_name]:
        y = resonator(y, fr, bw, sr)
    return set_rms(y, rms_db), fnom


def fricative(dur, sr=SR, rms_db=-26.0, centre=5000.0, bw=3000.0, seed=7):
    """Band of noise like /s/ (centre ~5-7 kHz) or /f/ (broad)."""
    x = white(dur, sr, 0.0, seed)
    b, a = highpass_coeffs(0.6 * centre, sr)
    y = _filt(_filt(x, b, a), b, a)               # 4th-order high-pass, then a broad resonance
    y = resonator(y, centre, bw, sr)
    return set_rms(y, rms_db)


def fade(x, sr=SR, ms=8.0):
    n = min(x.size // 2, int(sr * ms / 1000))
    if n > 0:
        w = 0.5 - 0.5 * np.cos(np.linspace(0, math.pi, n))
        x = x.copy()
        x[:n] *= w
        x[-n:] *= w[::-1]
    return x


def click_train(rate_hz, dur, snr_db, sr=SR, noise_db=-40.0, click_ms=10.0, seed=11):
    """Clicks (decaying noise bursts, `click_ms` long) at `rate_hz` on a white-noise bed.
    SNR = click RMS over its length vs the noise bed RMS. Returns (signal, click times in s)."""
    rng = np.random.default_rng(seed)
    n = int(round(dur * sr))
    x = white(dur, sr, noise_db, seed)
    L = int(sr * click_ms / 1000)
    env = np.exp(-np.arange(L) / (L / 4.0))
    times = np.arange(0.5, dur - 0.25, 1.0 / rate_hz) + rng.uniform(0, 0.01, int(math.ceil((dur - 0.75) * rate_hz)))[:len(np.arange(0.5, dur - 0.25, 1.0 / rate_hz))]
    for t0 in times:
        b = rng.standard_normal(L) * env
        b = set_rms(b, noise_db + snr_db)
        i = int(round(t0 * sr))
        x[i:i + L] += b
    return x, times


def speech_bursts(sr=SR, seed=21, n_bursts=8, room_db=-55.0, speech_db=-20.0):
    """Room tone (pink noise) + bursts of synthetic syllables (optional fricative + vowel with an f0 contour).

    Returns dict: x, mask (per sample, True inside bursts), onsets (syllable start times), bursts [(t0, t1)],
    voiced (per-sample nominal f0 or 0)."""
    rng = np.random.default_rng(seed)
    segs = []
    t = 1.5                                    # leading room tone
    bursts, onsets = [], []
    for b in range(n_bursts):
        t0 = t
        nsyl = int(rng.integers(2, 6))
        for s in range(nsyl):
            syl = []
            dur_v = float(rng.uniform(0.12, 0.26))
            onsets.append(t)
            if rng.random() < 0.4:
                fd = float(rng.uniform(0.06, 0.12))
                syl.append(('fric', t, fd))
                t += fd - 0.015                 # vowel overlaps the consonant tail (coarticulation)
            syl.append(('vowel', t, dur_v))
            t += dur_v
            segs.extend(syl)
            if s < nsyl - 1:
                t += float(rng.uniform(0.03, 0.08))     # short dip between syllables
        bursts.append((t0, t))
        t += float(rng.uniform(0.6, 1.3))           # pause between bursts
    total = t + 1.0
    n = int(round(total * sr))
    x = pink(total, sr, room_db, seed + 1)
    mask = np.zeros(n, bool)
    f0n = np.zeros(n)
    vnames = list(VOWELS)
    for kind, t0, d in segs:
        i0 = int(round(t0 * sr))
        if kind == 'fric':
            y = fade(fricative(d, sr, speech_db - 6.0, centre=float(rng.uniform(3500, 7000)),
                               seed=int(rng.integers(1e6))), sr, 5)
        else:
            f0 = float(rng.uniform(95, 230))
            slope = float(rng.uniform(-0.25, 0.25))
            y, fn = vowel(f0, d, vnames[int(rng.integers(len(vnames)))], sr, speech_db,
                          seed=int(rng.integers(1e6)), f0_contour=lambda tt, f0=f0, slope=slope, d=d: f0 * (1 + slope * tt / d))
            y = fade(y, sr, 15)
            f0n[i0:i0 + fn.size] = fn
        x[i0:i0 + y.size] += y
    for t0, t1 in bursts:
        mask[int(round(t0 * sr)):int(round(t1 * sr))] = True
    return {'x': x, 'mask': mask, 'onsets': np.array(onsets), 'bursts': bursts, 'f0': f0n, 'sr': sr}
