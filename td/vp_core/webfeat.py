"""The web tool's sound analysis (`analyse()` in docs/index.html), ported so TD posters match the browser.

16 kHz mono, FFT window 1024 (Hann), hop 320 = 20 ms frames (50 per second). Same feature names and ranges:
loud, silent, pitchN, hz, bright, flat, spec (48 bands), mag (512 FFT magnitudes), cen, onset, pauses, stats, and the
leading / trailing silence is trimmed. Values are stored as float32 where the web stores Float32Array, and sums run in
the same order, so the features are identical to the web's for the same 16 kHz samples (tests/test_webparity.py).

This is separate from vp_core/analysis.py (the "true" streaming analyser of phase 1, which drives the debug panel and
live input). The organisms were designed on these relative features.
"""

import math

import numpy as np

try:
    from . import jsmath as J
except ImportError:                     # TouchDesigner: sibling Text DAT
    J = op('vp_jsmath').module          # noqa: F821

SR, HOP, WIN = 16000, 320, 1024
FPS = SR / HOP                               # 50 frames per second
BANDS, FMIN, FMAX = 48, 80.0, 7000.0
HB = WIN // 2

HANN = np.array([0.5 - 0.5 * math.cos(2 * math.pi * i / (WIN - 1)) for i in range(WIN)])
BAND_LO, BAND_HI, BAND_TILT = [], [], []
for _b in range(BANDS):
    _f0 = FMIN * (FMAX / FMIN) ** (_b / BANDS)
    _f1 = FMIN * (FMAX / FMIN) ** ((_b + 1) / BANDS)
    BAND_LO.append(max(1, math.floor(_f0 * WIN / SR)))
    BAND_HI.append(max(math.floor(_f0 * WIN / SR) + 1, math.ceil(_f1 * WIN / SR)))
    BAND_TILT.append(4 * math.log2(math.sqrt(_f0 * _f1) / 250))


# ------------------------------------------------------------------------------------------------ FFT (the web's)

def _bitrev(n):
    perm = list(range(n))
    j = 0
    for i in range(1, n):
        bit = n >> 1
        while j & bit:
            j ^= bit
            bit >>= 1
        j ^= bit
        if i < j:
            perm[i], perm[j] = perm[j], perm[i]
    return np.array(perm)


_TW = {}


def _twiddles(n):
    """Per stage: the twiddle sequence exactly as the JS recurrence produces it."""
    tw = _TW.get(n)
    if tw is None:
        tw = []
        ln = 2
        while ln <= n:
            ang = -2 * math.pi / ln
            wr, wi = math.cos(ang), math.sin(ang)
            cr, ci = 1.0, 0.0
            CR, CI = [], []
            for _ in range(ln // 2):
                CR.append(cr)
                CI.append(ci)
                ncr = cr * wr - ci * wi
                ci = cr * wi + ci * wr
                cr = ncr
            tw.append((ln, np.array(CR), np.array(CI)))
            ln <<= 1
        tw = _TW[n] = (_bitrev(n), tw)
    return tw


def js_fft(re, im):
    """Radix-2 FFT of rows (frames, n), same butterflies / twiddles / rounding as the web's fft()."""
    n = re.shape[1]
    perm, stages = _twiddles(n)
    re = re[:, perm].copy()
    im = im[:, perm].copy()
    F = re.shape[0]
    for ln, CR, CI in stages:
        h = ln // 2
        r = re.reshape(F, n // ln, ln)
        i_ = im.reshape(F, n // ln, ln)
        ar, br = r[..., :h], r[..., h:]
        ai, bi = i_[..., :h], i_[..., h:]
        tr = br * CR - bi * CI
        ti = br * CI + bi * CR
        nbr = ar - tr
        nbi = ai - ti
        ar += tr
        ai += ti
        br[...] = nbr
        bi[...] = nbi
    return re, im


def js_hypot(a, b):
    """Math.hypot(a, b) as V8 computes it (scaled, Kahan-compensated sum)."""
    a = np.abs(a)
    b = np.abs(b)
    m = np.maximum(a, b)
    safe = np.where(m > 0, m, 1.0)
    x = a / safe
    y = b / safe
    s1 = x * x
    summand = y * y - ((s1 - 0.0) - s1)
    s = s1 + summand
    return np.where(m > 0, np.sqrt(s) * m, 0.0)


def _seqsum(a):
    """Sum over axis 0 in order (numpy accumulates row by row over a leading axis)."""
    return np.add.reduce(a, axis=0)


# ------------------------------------------------------------------------------------------------ resampling

def to_mono16k(x, sr):
    """(channels, n) or (n,) float audio at sr -> float32 mono at 16 kHz, at least WIN samples (web toMono16k).

    Stereo downmix = (L + R) / 2 as Web Audio does. Non-16k input is resampled with a windowed sinc (the browser uses
    its own resampler, so posters from non-16k files can differ very slightly from the web)."""
    x = np.asarray(x, dtype=np.float64)
    if x.ndim == 2:
        x = x.mean(axis=0) if x.shape[0] > 1 else x[0]
    sr = float(sr)
    n_out = max(WIN, int(math.ceil(x.size / sr * SR)))
    if abs(sr - SR) < 1e-9:
        y = np.zeros(n_out)
        y[:x.size] = x[:n_out]
        return y.astype(np.float32)
    y = _resample(x, sr, SR, n_out)
    return y.astype(np.float32)


def _resample(x, sr_in, sr_out, n_out, half=32):
    ratio = sr_out / sr_in
    fc = min(1.0, ratio) * 0.97                    # cutoff relative to the input Nyquist
    t = np.arange(n_out) / ratio                   # input sample positions
    out = np.zeros(n_out)
    i0 = np.floor(t).astype(np.int64)
    step = 4096
    for s in range(0, n_out, step):
        tt = t[s:s + step]
        ii = i0[s:s + step]
        k = np.arange(-half + 1, half + 1)
        idx = ii[:, None] + k[None, :]
        d = tt[:, None] - idx
        w = fc * np.sinc(fc * d) * (0.42 + 0.5 * np.cos(np.pi * d / half) + 0.08 * np.cos(2 * np.pi * d / half))
        w[np.abs(d) >= half] = 0.0
        ok = (idx >= 0) & (idx < x.size)
        vals = np.where(ok, x[np.clip(idx, 0, x.size - 1)], 0.0)
        out[s:s + step] = np.sum(vals * w, axis=1)
    return out


# ------------------------------------------------------------------------------------------------ analyse()

class Features:
    """Container with the web's feature names (F.loud, F.spec, ...). spec is (N, 48), mag is (N, 512)."""

    def __repr__(self):
        return 'Features(N=%d, %.2f s, medHz %.1f, rate %.2f)' % (self.N, self.durSec, self.stats['medHz'],
                                                                   self.stats['rate'])


def _frames(x, N):
    idx = np.arange(N)[:, None] * HOP + np.arange(WIN)[None, :]
    return x[idx]


def analyse(x):
    """x: float32 mono samples at 16 kHz (len >= WIN). Returns Features, identical to the web's analyse(x)."""
    x32 = np.asarray(x, dtype=np.float32)
    xd = x32.astype(np.float64)
    N = max(1, (xd.size - WIN) // HOP + 1)
    rms = np.zeros(N, np.float32)
    hz = np.zeros(N, np.float32)
    cen = np.zeros(N, np.float32)
    flat = np.zeros(N, np.float32)
    spec = np.zeros((N, BANDS), np.float32)
    magAll = np.zeros((N, HB), np.float32)
    minLag, maxLag, AC = SR // 500, int(math.ceil(SR / 70)), 640
    lags = np.arange(minLag, maxLag + 1)
    kk = np.arange(HB, dtype=np.float64)
    CH = 64
    for c0 in range(0, N, CH):
        c1 = min(N, c0 + CH)
        fr = _frames(xd, c1 - c0) if c0 == 0 else xd[np.arange(c0, c1)[:, None] * HOP + np.arange(WIN)[None, :]]
        # rms
        rms[c0:c1] = np.sqrt(_seqsum((fr * fr).T) / WIN)
        re, im = js_fft(fr * HANN, np.zeros_like(fr))
        m = js_hypot(re[:, 1:HB], im[:, 1:HB])                    # k = 1..511
        mag = np.zeros((c1 - c0, HB))
        mag[:, 1:] = m
        magAll[c0:c1] = mag
        num = _seqsum((kk[1:] * m).T)
        den = _seqsum(m.T)
        sel = m[:, 1:256]                                          # k = 2..256
        logS = _seqsum(np.log(sel + 1e-9).T)
        linS = _seqsum(sel.T)
        cnt = 255
        cen[c0:c1] = np.where(den > 0, num / np.where(den > 0, den, 1) * SR / WIN, 0)
        flat[c0:c1] = np.where(linS > 0, np.exp(logS / cnt) / np.where(linS > 0, linS / cnt, 1), 0)
        for b in range(BANDS):
            lo, hi = BAND_LO[b], BAND_HI[b]
            e = _seqsum(mag[:, lo:hi].T)
            spec[c0:c1, b] = 20 * np.log10(e / (hi - lo) + 1e-9) + BAND_TILT[b]
        # pitch: normalised autocorrelation
        seg = fr[:, :AC]
        e0 = _seqsum((seg * seg).T)
        ok = e0 >= 1e-7
        if not ok.any():
            continue
        fi = np.flatnonzero(ok)
        segT = seg[fi].T                                            # (AC, f)
        sh = np.stack([fr[fi, L:L + AC] for L in lags], axis=2)    # (f, AC, lags)
        sh = np.transpose(sh, (1, 0, 2))                           # (AC, f, lags)
        c = _seqsum(segT[:, :, None] * sh)
        e1 = _seqsum(sh * sh)
        r = c / np.sqrt(e0[fi][:, None] * e1 + 1e-12)              # (f, lags)
        best = np.maximum(r.max(axis=1), 0.0)
        for q, f in enumerate(fi):
            bq = best[q]
            if bq < 0.5:
                continue
            rr = r[q]
            # first strong peak: L in minLag+1 .. maxLag-1
            cond = (rr[1:-1] >= 0.85 * bq) & (rr[1:-1] >= rr[:-2]) & (rr[1:-1] >= rr[2:])
            w = np.flatnonzero(cond)
            if not w.size:
                continue
            li = int(w[0]) + 1
            a, bb, cc = float(rr[li - 1]), float(rr[li]), float(rr[li + 1])
            d = a - 2 * bb + cc
            hz[c0 + f] = SR / (lags[li] + (0.5 * (a - cc) / d if d != 0 else 0))
    return _finish(x32, N, rms, hz, cen, flat, spec, magAll)


def _finish(x32, N, rms, hz, cen, flat, spec, magAll):
    db = 20 * np.log10(rms.astype(np.float64) + 1e-6)
    top = J.percentile(db, 0.98)
    loud = J.smooth(np.clip((db - (top - 40)) / 40, 0, 1).astype(np.float32), 1)
    silent = (loud < 0.22).astype(np.uint8)
    a0, a1 = 0, N - 1
    while a0 < N - 1 and silent[a0]:
        a0 += 1
    while a1 > a0 and silent[a1]:
        a1 -= 1
    a0 = max(0, a0 - 5)
    a1 = min(N - 1, a1 + 5)
    sl = slice(a0, a1 + 1)
    loud = loud[sl].copy()
    silent = silent[sl].copy()
    hzT, cenT, flatT = hz[sl].copy(), cen[sl].copy(), flat[sl].copy()
    M = loud.size
    specT = spec[sl].astype(np.float64)
    flatS = specT.ravel()
    sTop = J.percentile(flatS[::7], 0.995)
    s = np.zeros_like(specT)
    cnt = np.zeros((M, 1))
    for k in (-1, 0, 1):
        j = np.arange(M) + k
        ok = (j >= 0) & (j < M)
        s[ok] += specT[j[ok]]
        cnt[ok] += 1
    specN = np.clip((s / cnt - (sTop - 50)) / 50, 0, 1).astype(np.float32)
    hzd = hzT.astype(np.float64)
    vmask = (silent == 0) & (hzd > 60) & (hzd < 600)
    med = J.percentile(hzd[vmask], 0.5) if vmask.any() else 150.0
    pRaw = np.zeros(M, np.float32)
    last = 0.0
    for i in range(M):
        h = float(hzd[i])
        st = 12 * math.log2(h / med) if h > 0 else 0.0
        if vmask[i] and abs(st) < 14:
            last = J.clamp(st / 9, -1.0, 1.0)
        else:
            last *= 0.92
        pRaw[i] = last
    pitchN = J.smooth(pRaw, 2)
    bright = J.smooth(np.clip((cenT.astype(np.float64) - 400) / 2600, 0, 1).astype(np.float32), 3)
    flatN = J.smooth(np.clip(np.sqrt(flatT.astype(np.float64)) / 0.6, 0, 1).astype(np.float32), 3)
    pauses = []
    i = 0
    while i < M:
        if silent[i]:
            j = i
            while j < M and silent[j]:
                j += 1
            if j - i >= 12:
                pauses.append({'start': i, 'end': j})
            i = j
        else:
            i += 1
    ls = J.smooth(loud, 3).astype(np.float64)
    onset = np.zeros(M, np.uint8)
    syl, lastPk = 0, -99
    for i in range(1, M - 1):
        if ls[i] > 0.35 and ls[i] > ls[i - 1] and ls[i] >= ls[i + 1] and i - lastPk >= 6:
            syl += 1
            lastPk = i
            onset[i] = 1
    speak = M - int(silent.sum())
    lsum = bsum = 0.0
    ld, bd = loud.astype(np.float64), bright.astype(np.float64)
    for i in range(M):
        if not silent[i]:
            lsum += ld[i]
            bsum += bd[i]
    F = Features()
    F.N = M
    F.loud, F.silent, F.pitchN, F.bright, F.flat = loud, silent, pitchN, bright, flatN
    F.pauses, F.onset, F.spec = pauses, onset, specN
    F.mag = magAll[sl].copy()
    F.hz, F.cen = hzT, cenT
    F.startSec, F.durSec = a0 / FPS, M / FPS
    F.stats = {'dur': M / FPS, 'medHz': med, 'meanLoud': float(lsum / speak) if speak else 0.0,
               'meanBright': float(bsum / speak) if speak else 0.0, 'silence': 1 - speak / M,
               'rate': syl / (speak / FPS) if speak else 0.0}
    F.cache = {}
    return F


# ------------------------------------------------------------------------------------------------ demo voice

def demo_buffer():
    """The web's synthetic demo voice (11 s at 16 kHz), float32, bit-exact apart from libm sin rounding."""
    dur = 11
    n = dur * SR
    d = np.zeros(n, np.float32)
    rnd = J.Mulberry32(7)
    ph = 0.0
    phrases = [(0.3, 2.6), (3.1, 5.4), (6.2, 7.4), (7.8, 10.6)]
    hp = np.array([h ** 1.3 for h in range(1, 9)])
    for t0, t1 in phrases:
        t = t0
        while t < t1:
            sd = 0.12 + rnd() * 0.18
            f0 = 140 + rnd() * 90
            f1 = f0 * (0.8 + rnd() * 0.45)
            amp = 0.25 + rnd() * 0.6
            noisy = rnd() < 0.3
            s0 = math.floor(t * SR)
            s1 = min(n, math.floor((t + sd) * SR))
            if s1 > s0:
                s = np.arange(s0, s1)
                u = (s - s0) / (s1 - s0)
                env = np.sin(math.pi * u) ** 0.7 * amp
                f = f0 + (f1 - f0) * u
                inc = 2 * math.pi * f / SR
                phs = np.cumsum(np.concatenate([[ph], inc]))[1:]
                ph = float(phs[-1])
                v = np.zeros(s.size)
                for h in range(1, 9):
                    v += np.sin(phs * h) / hp[h - 1]
                if noisy:
                    m = u < 0.3
                    cnt = int(m.sum())
                    r = rnd.take(cnt)
                    v[m] = v[m] * 0.3 + (r * 2 - 1) * 1.2
                d[s0:s1] = (d[s0:s1].astype(np.float64) + v * env * 0.25).astype(np.float32)
            t += sd + rnd() * 0.04
    return d
