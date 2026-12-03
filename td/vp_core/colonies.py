"""Organism COLONIES (web simBloom): each phrase is a cell that blooms outward; the ring is the spectrum.
Plus the v3 live colonies: the microphone grows a main colony per speaker and a satellite cell per phrase.

The recorded colonies use the web's random numbers in the web's order (identical dots). The live colonies follow
docs/v3-live.html (liveStep / depositRing / pitchOf, the AnalyserNode emulated with numpy); a live microphone is
never reproducible, so there is nothing to compare bit for bit.
"""

import math

import numpy as np

try:
    from . import jsmath as J
    from . import simcore as S
    from . import webfeat as WF
except ImportError:                     # TouchDesigner: sibling Text DATs
    J = op('vp_jsmath').module          # noqa: F821
    S = op('vp_simcore').module         # noqa: F821
    WF = op('vp_webfeat').module        # noqa: F821

AR = J.AR
BANDS = 48
NL = 6
PI = math.pi


def phrases(F):
    """Voiced runs, merging gaps up to 8 frames, at least 4 frames long."""
    N = F.N
    silent = F.silent.tolist()
    out = []
    s0, gap = -1, 0
    for i in range(N + 1):
        sil = i == N or silent[i]
        if not sil:
            if s0 < 0:
                s0 = i
            gap = 0
        elif s0 >= 0:
            gap += 1
            if gap > 8 or i == N:
                e = i - gap + 1
                if e - s0 >= 4:
                    out.append((s0, e))
                s0, gap = -1, 0
    return out


def sim(F, seed, budget, dots, P):
    rng = J.Mulberry32(seed)
    N = F.N
    occ = S.Occ()
    nuclei = []
    for a, b in phrases(F):
        R = J.clamp(math.sqrt((b - a) / N) * 0.42 * P['growth'], 0.03, 0.6)
        pos = occ.emptiest(rng, 60)
        occ.add(pos[0], pos[1], 20)
        edge = min(pos[0], 1 - pos[0], pos[1], AR - pos[1])
        rot = rng() * PI * 2
        dx = rng() - 0.5
        dy = rng() - 0.5
        nuclei.append({'a': a, 'b': b, 'R': min(R, edge + 0.02), 'x': pos[0], 'y': pos[1], 'rot': rot, 'dx': dx,
                       'dy': dy})

    silent = F.silent.tolist()
    loud = F.loud.astype(np.float64).tolist()
    pN = F.pitchN.astype(np.float64).tolist()
    flat = F.flat.astype(np.float64).tolist()
    pa, ch, wt = P['pitchAmp'], P['chaos'], P['weight']
    st = []                                     # stamps: i, cx, cy, r, dr, k, u
    for k, n in enumerate(nuclei):
        ln = n['b'] - n['a']
        dr = n['R'] / ln
        for i in range(n['a'], n['b']):
            if silent[i]:
                continue
            u = (i - n['a']) / ln
            r = n['R'] * (0.06 + 0.94 * u ** 0.65) * (0.75 + 0.5 * loud[i])
            cx = n['x'] + n['dx'] * pN[i] * 0.05 * pa * ch
            cy = n['y'] + n['dy'] * pN[i] * 0.05 * pa * ch
            st.append((i, cx, cy, r, dr * (0.4 + loud[i] * wt), k, u))
    if not st:
        return
    E = S.energy_all(F, P['contrast'])
    esum = np.cumsum(E, axis=1)[:, -1].tolist()            # bands summed in order
    total = 0.0
    for s in st:
        total += esum[s[0]] * s[3] * s[4]
    K = budget / total if total > 0 else 0
    A = np.array(st)
    fi = A[:, 0].astype(np.int64)
    r, dr = A[:, 3], A[:, 4]
    Eb = E[fi]                                              # (stamps, bands)
    c = K * Eb * r[:, None] * dr[:, None]
    q, V = S.count_walk(rng, c, 5)
    si, b = q // BANDS, q % BANDS
    e = Eb.ravel()[q]
    sgn = np.where(V[:, 0] < 0.5, -1.0, 1.0)
    phi = sgn * (b + V[:, 1]) / BANDS * PI
    kk = A[si, 5]
    u = A[si, 6]
    pn = np.array(pN)[fi[si]]
    j = np.array(flat)[fi[si]] * P['rough']
    warp = 1 + (J.vnoise(np.abs(phi) * 1.6 + u * ch * 2.5 + kk * 9.1, seed) - 0.5) * ch * 0.55 \
        + np.sin(phi * 3 + kk) * pn * 0.08 * pa
    rr = r[si] * warp + V[:, 2] * dr[si] * 2 + (V[:, 3] - 0.5) * j * dr[si] * 10
    rot = np.array([n['rot'] for n in nuclei])[kk.astype(np.int64)]
    th = rot + phi
    x = A[si, 1] + np.cos(th) * rr
    y = A[si, 2] + np.sin(th) * rr
    size = 0.0011 * P['dot'] * (0.5 + V[:, 4])
    dots.push_arrays(x, y, size, fi[si] / N, e)


# ====================================================================== live colonies (v3)
FFT = 4096
_BLACKMAN = None


def _blackman():
    global _BLACKMAN
    if _BLACKMAN is None:
        n = np.arange(FFT)
        _BLACKMAN = 0.42 - 0.5 * np.cos(2 * PI * n / FFT) + 0.08 * np.cos(4 * PI * n / FFT)
    return _BLACKMAN


def live_bands(sr, n=FFT):
    """Band -> FFT bin ranges (liveBands)."""
    FMIN, FMAX = 80.0, 7000.0
    lo, hi = [], []
    for b in range(BANDS):
        f0 = FMIN * (FMAX / FMIN) ** (b / BANDS)
        f1 = FMIN * (FMAX / FMIN) ** ((b + 1) / BANDS)
        lo.append(max(1, math.floor(f0 * n / sr)))
        hi.append(max(math.floor(f0 * n / sr) + 1, math.ceil(f1 * n / sr)))
    return lo, hi


def pitch_of(td, sr):
    """Autocorrelation pitch on a decimated (~16 kHz) copy (pitchOf); 0 = none."""
    dec = max(1, J.js_round(sr / 16000))
    dsr = sr / dec
    x = np.asarray(td, np.float64)[::dec]
    n = x.size
    minLag, maxLag = math.floor(dsr / 500), math.ceil(dsr / 70)
    AC = min(640, n - maxLag - 2)
    if AC <= 0:
        return 0.0
    a = x[:AC]
    e0 = float(a @ a)
    if e0 < 1e-7:
        return 0.0
    lags = np.arange(minLag, maxLag + 1)
    idx = lags[:, None] + np.arange(AC)[None, :]
    B = x[idx]
    c = B @ a
    e1 = np.einsum('ij,ij->i', B, B)
    r = np.zeros(maxLag + 2)
    r[minLag:maxLag + 1] = c / np.sqrt(e0 * e1 + 1e-12)
    best = max(0.0, float(r[minLag:maxLag + 1].max()))
    if best < 0.5:
        return 0.0
    for Lg in range(minLag + 1, maxLag):
        if r[Lg] >= 0.85 * best and r[Lg] >= r[Lg - 1] and r[Lg] >= r[Lg + 1]:
            p, q, s = r[Lg - 1], r[Lg], r[Lg + 1]
            d = p - 2 * q + s
            return dsr / (Lg + (0.5 * (p - s) / d if d != 0 else 0))
    return 0.0


class Live:
    """L in v3-live.html: the mic analysis, the cells, and every dot with its birth time (for fade and export)."""

    def __init__(self, seed=None):
        self.clear(seed)

    def clear(self, seed=None):
        if seed is None:
            seed = int.from_bytes(np.random.bytes(4), 'little') % 1000000000
        self.store = [[] for _ in range(NL)]        # per level: list of (n, 4) arrays x, y, size, birth time
        self.cells = []
        self.speaker = self.phrase = None
        self.occ = S.Occ()
        self.rng = J.Mulberry32(seed)
        self.seed = seed
        self.time = 0.0
        self.silentFor = 99.0
        self.cellCount = 0
        self.spec = np.zeros(BANDS)
        self.loud = 0.0
        self.pulseV = 0.0
        self.pitchN = 0.0
        self.flat = 0.0
        self.med = 150.0
        self.hzHist = []
        self.topDb = -50.0
        self.specTop = -60.0
        self.frame = 0
        self.lastPrune = 0.0
        self.buf = np.zeros(FFT)
        self.sr = None
        self.fsm = np.zeros(FFT // 2)               # the analyser's smoothed magnitudes
        self.bands = None
        self.fresh_n = 0
        self.cleared = True                          # tells the view to clear its layer

    # ---------------------------------------------------------------- input
    def feed(self, x, sr):
        """Microphone samples (mono or (channels, n)); keeps the last 4096."""
        x = np.asarray(x, np.float64)
        if x.ndim > 1:
            x = x.mean(axis=0)
        if sr != self.sr:
            self.sr = float(sr)
            self.bands = live_bands(self.sr)
        if x.size >= FFT:
            self.buf = x[-FFT:].copy()
        elif x.size:
            self.buf = np.concatenate([self.buf[x.size:], x])

    def _analyser(self):
        """AnalyserNode getFloatFrequencyData (Blackman window, |X|/N, smoothing 0.2) -> linear magnitudes."""
        X = np.fft.rfft(self.buf * _blackman())[:FFT // 2]
        self.fsm = 0.2 * self.fsm + 0.8 * (np.abs(X) / FFT)
        db = (20 * np.log10(np.maximum(self.fsm, 1e-30))).astype(np.float32)
        return 10 ** (db.astype(np.float64) / 20)

    # ---------------------------------------------------------------- growth
    def _cell(self, pos, R, tau, main):
        edge = min(pos[0], 1 - pos[0], pos[1], AR - pos[1])
        c = {'x': pos[0], 'y': pos[1], 'R': min(R, edge + 0.02), 'tau': tau, 't': 0.0, 'r': 0.0, 'rPrev': 0.0,
             'main': main, 'last': self.time}
        c['rot'] = self.rng() * PI * 2
        c['dx'] = self.rng() - 0.5
        c['dy'] = self.rng() - 0.5
        c['k'] = self.cellCount
        self.cellCount += 1
        return c

    def step(self, dt, P):
        """One analysis + growth step (liveStep). Returns the dots born now: per level (n, 3) x, y, size."""
        self.time += dt
        fresh = [np.zeros((0, 3)) for _ in range(NL)]
        if self.sr is None:
            return fresh
        td = self.buf
        m = self._analyser()
        self.frame += 1
        db = 10 * math.log10(float(td @ td) / td.size + 1e-12)
        self.topDb = max(db, self.topDb - dt * 2, -50)
        loudRaw = J.clamp((db - (self.topDb - 40)) / 40, 0, 1)
        self.loud = self.loud * 0.5 + loudRaw * 0.5
        sens = P['sens']
        gate = 0.45 - sens * 0.35
        absFloor = -75 + (1 - sens) * 25
        silent = self.loud < gate or db < absFloor
        lo, hi = self.bands
        bdb = np.empty(BANDS)
        for b in range(BANDS):
            seg = m[lo[b]:min(hi[b], m.size)]
            bdb[b] = 20 * math.log10(float(seg.sum()) / max(1, seg.size) + 1e-12) + float(WF.BAND_TILT[b])
        self.specTop = max(float(bdb.max()), self.specTop - dt * 2, -60)
        self.spec = self.spec * 0.4 + np.clip((bdb - (self.specTop - 50)) / 50, 0, 1) * 0.6
        kMax = math.floor(4000 * m.size * 2 / self.sr)
        mm = m[2:kMax]
        if mm.size:
            g = math.exp(float(np.log(mm + 1e-12).mean()))
            self.flat = self.flat * 0.7 + J.clamp(math.sqrt(g / (float(mm.mean()) + 1e-12)) / 0.6, 0, 1) * 0.3
        if not silent:
            hz = pitch_of(td, self.sr)
            if 60 < hz < 600:
                self.hzHist.append(hz)
                if len(self.hzHist) > 300:
                    self.hzHist.pop(0)
                if self.frame % 15 == 0:
                    self.med = J.percentile(self.hzHist, 0.5)
                self.pitchN = self.pitchN * 0.7 + J.clamp(12 * math.log2(hz / self.med) / 9, -1, 1) * 0.3
            else:
                self.pitchN *= 0.92
        else:
            self.pitchN *= 0.92
        self.pulseV = self.pulseV * 0.7 + (0 if silent else self.loud) * 0.3
        if silent:
            self.silentFor += dt
            if self.silentFor > 0.24:
                self.phrase = None
            if self.silentFor > P['speakerGap']:
                self.speaker = None
            return fresh
        self.silentFor = 0.0
        if self.speaker is None:
            pos = self.occ.emptiest(self.rng, 60)
            self.occ.add(pos[0], pos[1], 25)
            self.speaker = self._cell(pos, 0.2 * P['mainSize'] * P['growth'], P['mainTau'], True)
            self.cells.append(self.speaker)
            self.phrase = self.speaker
        if self.phrase is None:
            sp = self.speaker
            a = self.rng() * PI * 2
            d = max(sp['r'], sp['R'] * 0.3) * (1 + self.rng() * 0.6 * P['satSpread']) + 0.03 * P['satSpread']
            pos = [J.clamp(sp['x'] + math.cos(a) * d, 0.05, 0.95), J.clamp(sp['y'] + math.sin(a) * d, 0.05, AR - 0.05)]
            self.occ.add(pos[0], pos[1], 8)
            self.phrase = self._cell(pos, (0.04 + self.rng() * 0.05) * P['satSize'] * P['growth'], 2.5, False)
            self.cells.append(self.phrase)
        parts = []
        for c in ([self.speaker] if self.phrase is self.speaker else [self.speaker, self.phrase]):
            c['t'] += dt
            c['last'] = self.time
            c['r'] = c['R'] * (0.06 + 0.94 * (1 - math.exp(-c['t'] / c['tau'])))
            parts.append(self._ring(c, dt, P))
        for L in range(NL):
            rows = [p[L] for p in parts if len(p[L])]
            if rows:
                fresh[L] = np.concatenate(rows)
                self.store[L].append(np.column_stack([fresh[L], np.full(len(fresh[L]), self.time)]))
        self.fresh_n = sum(len(a) for a in fresh)
        return fresh

    def _ring(self, c, dt, P):
        """depositRing: the same ring geometry as the recorded colonies."""
        dr = max(c['r'] - c['rPrev'], c['R'] * 0.004)
        c['rPrev'] = c['r']
        pa, ch = P['pitchAmp'], P['chaos']
        cx = c['x'] + c['dx'] * self.pitchN * 0.05 * pa * ch
        cy = c['y'] + c['dy'] * self.pitchN * 0.05 * pa * ch
        u = c['t'] / c['tau']
        j = self.flat * P['rough']
        A = 8000 * P['density'] * dt * c['r'] * (0.4 + self.loud * P['weight'])
        e = self.spec ** P['contrast']
        q, V = S.count_walk(self.rng, A * e / BANDS * 30, 5)
        out = [np.zeros((0, 3)) for _ in range(NL)]
        if not q.size:
            return out
        eb = e[q]
        phi = np.where(V[:, 0] < 0.5, -1.0, 1.0) * (q + V[:, 1]) / BANDS * PI
        warp = 1 + (J.vnoise(np.abs(phi) * 1.6 + u * ch * 2.5 + c['k'] * 9.1, 4242) - 0.5) * ch * 0.55 \
            + np.sin(phi * 3 + c['k']) * self.pitchN * 0.08 * pa
        rr = c['r'] * warp + V[:, 2] * dr * 2 + (V[:, 3] - 0.5) * j * dr * 10
        th = c['rot'] + phi
        x = cx + np.cos(th) * rr
        y = cy + np.sin(th) * rr
        sz = 0.0011 * P['dot'] * (0.5 + V[:, 4])
        lv = np.clip(np.floor(((1 - P['depth'] * (1 - eb)) - 0.2) / 0.8 * NL), 0, NL - 1).astype(np.int64)
        for L in range(NL):
            mk = lv == L
            if mk.any():
                out[L] = np.column_stack([x[mk], y[mk], sz[mk]])
        return out

    def prune(self, P):
        """pruneStore(): drop faded dots and cells, decay the occupancy grid (every ~1.2 s)."""
        keep = 1 - P['liveFade']
        total = 0
        for L in range(NL):
            if not self.store[L]:
                continue
            a = np.concatenate(self.store[L])
            if P['liveFade'] > 0:
                a = a[keep ** (self.time - a[:, 3]) >= 0.03]
            self.store[L] = [a] if len(a) else []
            total += len(a)
        if total > 1.6e6:
            for L in range(NL):
                if self.store[L]:
                    a = self.store[L][0]
                    self.store[L] = [a[len(a) // 40:]]
        self.cells = [c for c in self.cells if c is self.speaker or c is self.phrase or
                      keep ** (self.time - c['last']) > 0.03]
        self.occ.decay(keep ** (self.time - self.lastPrune))
        self.lastPrune = self.time

    def levels(self, P, now=None):
        """All stored dots per level with their faded alpha: [(xyz (n, 3), alpha (n,)), ...]."""
        now = self.time if now is None else now
        keep = 1 - P['liveFade']
        out = []
        for L in range(NL):
            if not self.store[L]:
                out.append((np.zeros((0, 3)), np.zeros(0)))
                continue
            a = np.concatenate(self.store[L])
            al = J.ALPHA[L] * (keep ** (now - a[:, 3]) if P['liveFade'] > 0 else np.ones(len(a)))
            out.append((a[:, :3], al))
        return out

    def count(self):
        return sum(sum(len(a) for a in s) for s in self.store)

    def data_text(self):
        """drawLiveData: the two halves of the live data line."""
        mins, secs = int(self.time // 60), int(self.time % 60)
        left = 'live   %02d:%02d' % (mins, secs)
        right = '%s Hz   %d voices   %d cells' % (J.to_fixed(self.med, 0), sum(1 for c in self.cells if c['main']),
                                                   len(self.cells))
        return left, right

    def status(self):
        bars = ('#' * J.js_round(self.loud * 12)).ljust(12, '.')
        return '%s  %s  %d cells' % ('hearing' if self.silentFor == 0 else 'listening', bars, len(self.cells))

