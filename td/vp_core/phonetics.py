"""Phonetics and colour of the marks (web phonetics, labRgb, symDist, pickSym, symColors, transcriptWords, threeVal,
ipaSequence, hashK). Pure numpy, no `td` imports; same numbers as the web.

Per frame: manner (plosive ... lateral approximant), voicing, two candidate places of articulation -> an IPA consonant
(+ a neighbour), and a CIELAB colour from formant-like resonances. Every mark then draws its symbol from a
distribution over the whole consonant chart centred on that reading (Phonetic spread).
"""

import math
import re

import numpy as np

try:
    from . import jsmath as J
    from . import webfeat as WF
except ImportError:                     # TouchDesigner: sibling Text DATs
    J = op('vp_jsmath').module          # noqa: F821
    WF = op('vp_webfeat').module        # noqa: F821

f32 = J.f32

# ------------------------------------------------------------------ the IPA consonant chart (pulmonic)
# [manner, {place: 'voiceless voiced'}]  places: 0 bilabial 1 labiodental 2 dental 3 alveolar 4 postalveolar
# 5 retroflex 6 palatal 7 velar 8 uvular 9 pharyngeal 10 glottal. ' ' = no voiceless symbol.
IPA_ROWS = [
    ('plosive', {0: 'pb', 3: 'td', 5: 'ʈɖ', 6: 'cɟ', 7: 'kɡ', 8: 'qɢ', 10: 'ʔʔ'}),
    ('nasal', {0: ' m', 1: ' ɱ', 3: ' n', 5: ' ɳ', 6: ' ɲ', 7: ' ŋ', 8: ' ɴ'}),
    ('trill', {0: ' ʙ', 3: ' r', 8: ' ʀ'}),
    ('tap', {1: ' ⱱ', 3: ' ɾ', 5: ' ɽ'}),
    ('fricative', {0: 'ɸβ', 1: 'fv', 2: 'θð', 3: 'sz', 4: 'ʃʒ', 5: 'ʂʐ', 6: 'çʝ', 7: 'xɣ', 8: 'χʁ', 9: 'ħʕ', 10: 'hɦ'}),
    ('lateral fricative', {3: 'ɬɮ'}),
    ('approximant', {1: ' ʋ', 3: ' ɹ', 5: ' ɻ', 6: ' j', 7: ' ɰ'}),
    ('lateral approximant', {3: ' l', 5: ' ɭ', 6: ' ʎ', 7: ' ʟ'}),
]
M_PLO, M_NAS, M_TRI, M_TAP, M_FRI, M_LFR, M_APP, M_LAP = range(8)
MANNERS = [r[0] for r in IPA_ROWS]


def _chart():
    syms, lut = [], []
    for m, (_, row) in enumerate(IPA_ROWS):
        keys = list(row.keys())
        lut.append([])
        for pl in range(11):
            near = keys[0]
            for k in keys:
                if abs(k - pl) < abs(near - pl):
                    near = k
            vl, vd = row[near][0], row[near][1]
            pair = []
            for c in (vl, vd):
                c = vd if c == ' ' else c
                if c not in syms:
                    syms.append(c)
                pair.append(syms.index(c))
            lut[m].append(pair)
    info = [None] * len(syms)
    for m, (_, row) in enumerate(IPA_ROWS):
        for pl, pair in row.items():
            for v, c in enumerate(pair):
                if c == ' ':
                    continue
                i = syms.index(c)
                if info[i] is None:
                    info[i] = (m, pl, v)
    return syms, lut, info


IPA_SYMS, IPA_LUT, IPA_INFO = _chart()       # IPA_LUT[manner][place][voiced] -> index; IPA_INFO[i] = (manner, place, voiced)
IPA_ALL = ''.join(IPA_SYMS)
NSYM = len(IPA_SYMS)
INFO_M = np.array([i[0] for i in IPA_INFO])
INFO_PL = np.array([i[1] for i in IPA_INFO])
INFO_V = np.array([i[2] for i in IPA_INFO])

M_SIM = [   # plo  nas  tri  tap  fri  lfr  app  lap
    [1, .3, .2, .4, .5, .3, .1, .1],
    [.3, 1, .3, .3, .1, .1, .5, .6],
    [.2, .3, 1, .8, .2, .2, .5, .5],
    [.4, .3, .8, 1, .2, .2, .5, .4],
    [.5, .1, .2, .2, 1, .8, .2, .1],
    [.3, .1, .2, .2, .8, 1, .3, .6],
    [.1, .5, .5, .5, .2, .3, 1, .8],
    [.1, .6, .5, .4, .1, .6, .8, 1],
]
PLACE_HUE = [35, 55, 75, 95, 130, 165, 200, 245, 285, 320, 350]
MANNER_DL = [-8, -4, 0, 2, 6, 4, 8, 6]
HUE = [(-45, 95), (0, 65), (90, 35), (135, -5), (180, -40), (225, -75), (270, -160), (315, -265)]


class Phon:
    pass


def phonetics(F):
    """The web phonetics(F): per frame sym, symB, man, pl1, pl2, vo, lab (N x 3), counts, near. Cached on F."""
    c = F.cache.get('ph')
    if c is not None:
        return c
    N, HB = F.N, WF.WIN // 2
    bin_ = WF.SR / WF.WIN

    def b(f):
        return J.js_round(f / bin_)
    Mg = np.asarray(F.mag, np.float32).reshape(N, HB).astype(np.float64)
    K = np.arange(HB)
    pw = Mg * Mg
    lg = np.zeros((N, HB))
    lg[:, 1:] = np.cumsum(np.log(Mg[:, 1:] + 1e-9), axis=1)              # sequential, as the web
    k = K[1:]
    seg = lambda m: np.cumsum(np.where(m[None, :], pw[:, 1:], 0.0), axis=1)[:, -1]
    a = seg((k >= b(80)) & (k < b(400)))
    m_ = seg((k >= b(400)) & (k < b(2500)))
    h = seg(k >= b(2500))
    hk = k >= b(1000)
    gl = np.cumsum(np.where(hk[None, :], np.log(pw[:, 1:] + 1e-18), 0.0), axis=1)[:, -1]
    al = np.cumsum(np.where(hk[None, :], pw[:, 1:], 0.0), axis=1)[:, -1]
    n = int(hk.sum())
    t = a + m_ + h + 1e-12
    rLo, rHi = f32(a / t), f32(h / t)
    with np.errstate(divide='ignore', invalid='ignore'):
        hfFlat = f32(np.where(al > 0, np.exp(gl / n) / (al / n), 0.0))
    sm = np.zeros((N, HB))
    ks = np.arange(9, HB - 9)
    sm[:, ks] = f32((lg[:, ks + 8] - lg[:, ks - 9]) / 17)
    lk = np.zeros(HB)
    lk[1:] = np.log(np.arange(1, HB))
    r1 = np.arange(b(250), b(900) + 1)
    F1 = r1[np.argmax(sm[:, r1], axis=1)] * bin_
    F2 = np.zeros(N)
    for i in range(N):                                              # the F2 window starts after F1
        r2 = np.arange(max(b(850), b(F1[i] + 250)), b(2800) + 1)
        F2[i] = r2[np.argmax(sm[i, r2] + 0.3 * lk[r2])] * bin_
    rp = np.arange(b(1000), HB - 9)
    pk = rp[np.argmax(sm[:, rp] + 0.7 * lk[rp][None, :], axis=1)] * bin_

    # manner + voicing
    L = np.asarray(F.loud, np.float32).astype(np.float64).tolist()
    silent = np.asarray(F.silent).astype(bool).tolist()
    hz = np.asarray(F.hz, np.float32).astype(np.float64).tolist()
    cen = np.asarray(F.cen, np.float32).astype(np.float64).tolist()
    rLo_, rHi_, hf_, pk_ = rLo.tolist(), rHi.tolist(), hfFlat.tolist(), pk.tolist()
    F1_, F2_ = F1.tolist(), F2.tolist()

    def Q(i):
        return i < 0 or i >= N or silent[i] or L[i] < 0.3
    man = [-1] * N
    vo = [0] * N
    noisy = [0] * N
    for i in range(N):
        if silent[i]:
            continue
        v = hz[i] > 0
        nz = (rHi_[i] > 0.3 and hf_[i] > 0.2) or (not v and hf_[i] > 0.28)
        vo[i] = 1 if v else 0
        noisy[i] = 1 if nz else 0
        if Q(i - 1) and Q(i - 2) and L[i] - (L[i - 1] if i else 0) > 0.18:
            m = M_PLO
        elif nz:
            m = M_LFR if (pk_[i] > 2000 and pk_[i] < 3200 and rLo_[i] > 0.15) else M_FRI
        elif not v:
            m = M_FRI
            pk_[i] = 0.0
        elif (1 < i < N - 2 and L[i] > 0.2 and L[i] < 0.7 * min(L[i - 2], L[i + 2]) and hz[i - 2] > 0
              and hz[i + 2] > 0):
            m = M_TAP
        else:
            sc, dsum = 0, 0.0
            for kk in range(max(1, i - 3), min(N - 2, i + 3) + 1):
                d0, d1 = L[kk] - L[kk - 1], L[kk + 1] - L[kk]
                dsum += abs(d1)
                if d0 * d1 < 0:
                    sc += 1
            if sc >= 4 and dsum / 7 > 0.035:
                m = M_TRI
            elif rLo_[i] > 0.55 and rHi_[i] < 0.06 and cen[i] < 800 and L[i] < 0.92:
                m = M_NAS
            elif F1_[i] < 420 and F2_[i] < 1500 and L[i] < 0.85:
                m = M_LAP
            else:
                m = M_APP
        man[i] = m
    i = 0
    while i < N:                                                    # a burst lasts ~2 frames
        if man[i] == M_PLO and i + 1 < N and man[i + 1] >= 0:
            man[i + 1] = M_PLO
            vo[i + 1] = vo[i]
            i += 1
        i += 1
    man2 = list(man)                                                # steady classes: majority over 3 frames
    for i in range(1, N - 1):
        a_, c_ = man[i - 1], man[i + 1]
        if man[i] != M_PLO and man[i] != M_TAP and a_ == c_ and a_ >= 0 and a_ != M_PLO and a_ != M_TAP:
            man2[i] = a_

    T = [(5500, 3), (4200, 4), (3200, 5), (2400, 6), (1600, 7), (1100, 8), (700, 9), (0, 10)]

    def noisePlace(i):
        p = pk_[i]
        if p == 0:
            return 10, 10
        if L[i] < 0.45 and hf_[i] > 0.55:
            return (2, 1) if p > 4500 else (1, 2) if p > 2500 else (0, 1)
        k = 0
        while k < len(T) - 1 and p <= T[k][0]:
            k += 1
        top = T[k - 1][0] if k else 8000
        nb = int(J.clamp(k - 1 if p > (T[k][0] + top) / 2 else k + 1, 0, len(T) - 1))
        return T[k][1], T[nb][1]

    def burstPlace(i):
        p = pk_[i]
        if rHi_[i] < 0.03 and vo[i]:
            return 10, 7
        return (3, 5) if p > 4000 else (5, 3) if p > 2600 else (7, 6) if p > 1600 else (8, 7) if p > 1100 else (0, 3)

    def sonPlace(i):
        f = F2_[i]
        if f > 2100:
            return 6, 3
        if f > 1650:
            return 3, (6 if f > 1875 else 5)
        if f > 1250:
            return 5, (3 if f > 1450 else 7)
        if f > 950:
            return 7, 5
        return (8, 7) if F1_[i] > 550 else (0, 1)
    sym = np.zeros(N, np.int64)
    symB = np.zeros(N, np.int64)
    pl1 = np.zeros(N, np.int64)
    pl2 = np.zeros(N, np.int64)
    for i in range(N):
        m = man2[i]
        if m < 0:
            continue
        p1, p2 = burstPlace(i) if m == M_PLO else noisePlace(i) if m in (M_FRI, M_LFR) else sonPlace(i)
        sym[i] = IPA_LUT[m][p1][vo[i]]
        symB[i] = IPA_LUT[m][p2][vo[i]]
        pl1[i], pl2[i] = p1, p2

    # colour coordinates (CIELAB before Colour strength): smoothed resonances; noise uses its peak as "F2"
    pkA = np.array(pk_)
    f1 = f32(F1)
    f2 = f32(np.where(np.array(noisy) > 0, 800 + (pkA - 1000) * 0.33, F2))
    f1s = J.smooth(f1, 3).astype(np.float64)
    f2s = J.smooth(f2, 3).astype(np.float64)
    lab = np.zeros((N, 3))
    pitch = np.asarray(F.pitchN, np.float32).astype(np.float64).tolist()
    f1l, f2l = f1s.tolist(), f2s.tolist()
    for i in range(N):
        n1 = J.clamp((f1l[i] - 500) / 250, -1, 1)
        n2 = J.clamp((f2l[i] - 1550) / 750, -1, 1)
        hh = _hue_at(math.atan2(n1, n2) * 180 / math.pi) * math.pi / 180
        C = (22 + 48 * min(1, J.js_hypot(n1, n2))) * (0.5 + 0.7 * L[i])
        lab[i, 0] = J.clamp(48 + 14 * n2 + 10 * pitch[i], 20, 90)
        lab[i, 1] = C * math.cos(hh)
        lab[i, 2] = C * math.sin(hh)
    lab = f32(lab)
    man2A = np.array(man2, np.int64)
    counts = np.bincount(man2A[man2A >= 0], minlength=8)
    near = [-1] * N                                  # frames without a reading borrow the nearest sounding frame
    last = -1
    for i in range(N):
        if man2[i] >= 0:
            last = i
        near[i] = last
    nxt = -1
    for i in range(N - 1, -1, -1):
        if man2[i] >= 0:
            nxt = i
        if near[i] < 0 or (nxt >= 0 and man2[i] < 0 and nxt - i < i - near[i]):
            near[i] = nxt
    for i in range(N):
        if near[i] < 0:
            near[i] = i
    ph = Phon()
    ph.sym, ph.symB, ph.man, ph.pl1, ph.pl2 = sym, symB, man2A, pl1, pl2
    ph.vo, ph.lab, ph.counts, ph.near = np.array(vo, np.int64), lab, counts, np.array(near, np.int64)
    ph.F1, ph.F2, ph.pk = F1, F2, pkA
    F.cache['ph'] = ph
    return ph


def _hue_at(p):
    while p < -45:
        p += 360
    while p > 315:
        p -= 360
    for k in range(len(HUE) - 1):
        if p <= HUE[k + 1][0]:
            return HUE[k][1] + (p - HUE[k][0]) / (HUE[k + 1][0] - HUE[k][0]) * (HUE[k + 1][1] - HUE[k][1])
    return 95


# ------------------------------------------------------------------ colour
def lab_rgb(L, a, b):
    """CIELAB -> sRGB 0..255 ints (D65), pulled into gamut by lowering chroma (web labRgb). Arrays -> (n, 3)."""
    L = np.atleast_1d(np.asarray(L, np.float64))
    a = np.broadcast_to(np.asarray(a, np.float64), L.shape)
    b = np.broadcast_to(np.asarray(b, np.float64), L.shape)
    out = np.zeros(L.shape + (3,), np.int64)
    done = np.zeros(L.shape, bool)

    def f(t):
        t3 = t ** 3
        return np.where(t3 > 0.008856, t3, (t - 16 / 116) / 7.787)
    s = 1.0
    while s >= 0:
        y = (L + 16) / 116
        x = a * s / 500 + y
        z = y - b * s / 200
        x = 0.95047 * f(x)
        y = f(y)
        z = 1.08883 * f(z)
        lin = np.stack([x * 3.2406 - y * 1.5372 - z * 0.4986, -x * 0.9689 + y * 1.8758 + z * 0.0415,
                        x * 0.0557 - y * 0.204 + z * 1.057], axis=-1)
        ok = ~done & np.all((lin >= -0.002) & (lin <= 1.002), axis=-1)
        if ok.any():
            c = np.clip(lin[ok], 0, 1)
            g = np.where(c > 0.0031308, 1.055 * c ** (1 / 2.4) - 0.055, 12.92 * c)
            out[ok] = J.js_round_arr(255 * g).astype(np.int64)
            done |= ok
        s -= 0.08
    if not done.all():
        g = J.js_round_arr(255 * np.clip(L[~done] / 100, 0, 1)).astype(np.int64)
        out[~done] = g[:, None]
    return out


def css_q(rgb):
    """The web's css colour: each channel & 0xfc."""
    return np.asarray(rgb, np.int64) & 0xFC


def sym_colors(F, P, fi, s, dark):
    """symColors for arrays of (frame, symbol): dict of 'sound', 'box', 'letter' -> (n, 3) ints (& 0xfc)."""
    ph = phonetics(F)
    fi = np.atleast_1d(np.asarray(fi, np.int64))
    s = np.atleast_1d(np.asarray(s, np.int64))
    cs, w = P['colorChroma'], P['colorSymbol']
    L = ph.lab[fi, 0]
    a = ph.lab[fi, 1] * cs
    b = ph.lab[fi, 2] * cs
    hf = np.arctan2(b, a)
    hs = np.array(PLACE_HUE, np.float64)[INFO_PL[s]] * math.pi / 180
    h = hf + np.arctan2(np.sin(hs - hf), np.cos(hs - hf)) * w
    C = np.maximum(J.js_hypot(a, b), 38 * w * cs)
    L2 = L + (np.array(MANNER_DL, np.float64)[INFO_M[s]] + np.where(INFO_V[s] > 0, -3, 3)) * w
    ca, cb = C * np.cos(h), C * np.sin(h)
    Lb = np.clip(L2 + 18, 55, 88)
    sound = lab_rgb(np.maximum(L2, 58) if dark else np.minimum(L2, 56), ca, cb)
    box = lab_rgb(Lb, ca * 1.25, cb * 1.25)
    letter = lab_rgb(np.where(Lb > 66, Lb - 50, Lb + 36), -ca * 1.25, -cb * 1.25)
    return {'sound': css_q(sound), 'box': css_q(box), 'letter': css_q(letter)}


# ------------------------------------------------------------------ the phonetic mix
def sym_dist(F, sp):
    """symDist: per frame the cumulative distribution over the whole chart (N x NSYM float32 values)."""
    key = ('dist', float(sp))
    c = F.cache.get(key)
    if c is not None:
        return c
    ph = phonetics(F)
    N, S = F.N, NSYM
    cdf = np.zeros((N, S))
    sig = 0.5 + 3.5 * sp
    flip = 0.04 + 0.4 * sp
    floor = 0.03 + 0.16 * sp
    rows = [(list(r.keys()), r) for _, r in IPA_ROWS]
    memo = {}
    for i in range(N):
        m = int(ph.man[i])
        if m < 0:
            continue
        p1, p2 = int(ph.pl1[i]), int(ph.pl2[i])
        voiced = int(ph.vo[i])
        k = (m, p1, p2, voiced)
        row = memo.get(k)
        if row is None:
            w = [0.0] * S
            pc = p1 + 0.3 * J.js_sign(p2 - p1)
            for mm in range(8):
                wm = 1 if mm == m else 1.6 * sp * M_SIM[m][mm] ** (2 * (1 - sp) + 0.5)
                if wm < 1e-4:
                    continue
                keys, r = rows[mm]
                gs = 0.0
                g = []
                for kk in keys:
                    e = math.exp(-((kk - pc) ** 2) / (2 * sig * sig))
                    gs += e
                    g.append(e)
                for j, kk in enumerate(keys):
                    vl, vd = r[kk][0], r[kk][1]
                    q = wm * g[j] / gs
                    if vl == ' ':
                        w[IPA_SYMS.index(vd)] += q
                    else:
                        pv = 1 - flip if voiced else flip
                        w[IPA_SYMS.index(vl)] += q * (1 - pv)
                        w[IPA_SYMS.index(vd)] += q * pv
            tot = 0.0
            for x in w:
                tot += x
            acc = 0.0
            row = []
            for x in w:
                acc += (1 - floor) * x / tot + floor / S
                row.append(acc)
            row = f32(np.array(row))
            memo[k] = row
        cdf[i] = row
    F.cache[key] = cdf
    return cdf


def pick_sym(cdf, fi, h):
    """pickSym for arrays: the first symbol whose cumulative weight reaches h * total."""
    fi = np.atleast_1d(np.asarray(fi, np.int64))
    h = np.atleast_1d(np.asarray(h, np.float64))
    rows = cdf[fi]
    x = h * rows[:, -1]
    return np.minimum(np.sum(rows < x[:, None], axis=1), NSYM - 1)


def hash_k(idx, L, salt=0):
    """hashK(k, L, salt) for dot indices idx (= k >> 2): a fixed pseudo-random 0..1 per dot."""
    idx = np.asarray(idx, np.int64) & 0xFFFFFFFF
    c = ((L + 1 + salt * 7919) * 0x9E3779B9) & 0xFFFFFFFF
    mul = (2654435761 + salt * 2) & 0xFFFFFFFF
    return (((idx ^ c).astype(np.uint64) * np.uint64(mul)) & np.uint64(0xFFFFFFFF)).astype(np.float64) / 4294967296.0


# ------------------------------------------------------------------ 3 colours
THEMES = {
    'riso': ('Riso - blue, pink, yellow', ('#0078bf', '#ff48b0', '#ffd400')),
    'ember': ('Ember - indigo, crimson, amber', ('#2b1a6b', '#e0245e', '#ff9f1c')),
    'ocean': ('Ocean - navy, cyan, foam', ('#023e8a', '#00a6d6', '#8fd8ec')),
    'forest': ('Forest - pine, moss, lime', ('#1b4332', '#40916c', '#a7c957')),
    'signal': ('Signal - ink, red, blue', ('#111111', '#ff3b30', '#0a6cff')),
    'pastel': ('Pastel - lavender, rose, butter', ('#8e9bd6', '#f2a0b8', '#f4d35e')),
    'mono': ('Mono - three greys', ('#111111', '#6b6b6b', '#b5b5b5')),
}


def three_val(F, by):
    """threeVal: every frame's rank (0..1) of pitch or loudness among the sounding frames; pauses borrow the nearest."""
    key = ('three', by)
    c = F.cache.get(key)
    if c is not None:
        return c
    N = F.N
    src = np.asarray(F.loud if by == 'loud' else F.pitchN, np.float32)
    silent = np.asarray(F.silent).astype(bool)
    idx = np.flatnonzero(~silent)
    order = idx[np.argsort(src[idx], kind='stable')]
    v = np.zeros(N, np.float32)
    v[order] = ((np.arange(order.size) + 0.5) / max(1, order.size)).astype(np.float32)
    near = phonetics(F).near.tolist()
    v = v.astype(np.float64).tolist()
    for i in np.flatnonzero(silent).tolist():           # in order: a pause may borrow from a pause filled before it
        v[i] = v[near[i]]
    v = np.array(v)
    F.cache[key] = v
    return v


def three_idx(v, h, dither):
    return np.clip(np.floor(3 * (v + (h - 0.5) * dither)), 0, 2).astype(np.int64)


# ------------------------------------------------------------------ transcript words, IPA line
def _strip(w):
    i, j = 0, len(w)
    while i < j and not w[i].isalnum():
        i += 1
    while j > i and not w[j - 1].isalnum():
        j -= 1
    return w[i:j]


_VOW = re.compile('[aeiouyåäöæøéèáàüïœ]+')


def syl_count(w):
    return max(1, len(_VOW.findall(w.lower())))


def align_words(F, toks, a, b):
    """web alignWords: words timed over the voiced segments, so each segment's syllables fit its length (dynamic
    programming), then by syllables inside a segment. -> [(word, t0, t1)] in seconds."""
    if not toks:
        return []
    N, FPS = F.N, WF.FPS
    silent = np.asarray(F.silent).astype(bool).tolist()
    onset = np.asarray(F.onset).astype(np.int64).tolist()
    fr = lambda t: int(J.clamp(J.js_round((t - F.startSec) * FPS), 0, N - 1))
    tOf = lambda i: F.startSec + i / FPS
    i0, i1 = fr(a), fr(b)
    while i0 < i1 and silent[i0]:
        i0 += 1
    while i1 > i0 and silent[i1]:
        i1 -= 1
    segs = []
    cur, gap = None, 0
    for i in range(i0, i1 + 1):
        if not silent[i]:
            if cur is None or gap >= 10:
                cur = {'s': i, 'e': i, 'fr': []}
                segs.append(cur)
            cur['e'] = i
            cur['fr'].append(i)
            gap = 0
        else:
            gap += 1
    if not segs:
        segs.append({'s': i0, 'e': i1, 'fr': [i0]})
    n, m = len(toks), len(segs)
    syl = [syl_count(w) for w in toks]
    cs = [0]
    for j in range(n):
        cs.append(cs[j] + syl[j])
    for g in segs:
        pk = 0
        for i in g['fr']:
            pk += onset[i]
        g['pk'] = pk
    totDur = sum(len(g['fr']) for g in segs)
    totPk = sum(g['pk'] for g in segs)
    for g in segs:
        g['cap'] = cs[n] * (0.5 * len(g['fr']) / totDur + 0.5 * (g['pk'] / totPk if totPk else len(g['fr']) / totDur))
    csA = np.array(cs, np.float64)
    D = np.full((m + 1, n + 1), np.inf)
    back = np.zeros((m + 1, n + 1), np.int64)
    D[0, 0] = 0
    for g in range(1, m + 1):
        c = segs[g - 1]['cap']
        for j in range(n + 1):
            ii = np.arange(j + 1)
            sy = cs[j] - csA[ii]
            cost = np.where(ii == j, min(0.3 * c * c, 3), (sy - c) ** 2 / max(c, 1))
            v = D[g - 1, :j + 1] + cost
            k = int(np.argmin(v))
            if v[k] < D[g, j]:
                D[g, j] = v[k]
                back[g, j] = k
    parts = []
    j = n
    for g in range(m, 0, -1):
        i = int(back[g, j])
        parts.insert(0, (i, j))
        j = i
    out = []
    for g, (j0, j1) in enumerate(parts):
        f = segs[g]['fr']
        tot = cs[j1] - cs[j0]
        for jj in range(j0, j1):
            q0 = (cs[jj] - cs[j0]) / tot
            q1 = (cs[jj + 1] - cs[j0]) / tot
            at = lambda q: f[min(len(f) - 1, math.floor(q * len(f)))]
            out.append((toks[jj], tOf(at(q0)), tOf(min(segs[g]['e'] + 1, at(q1) + (1 if jj == j1 - 1 else 0)))))
    return out


def transcript_words(F, transcript, keyword=''):
    """The words of the symbol mix and the word of every frame (web transcriptWords with a typed transcript: words
    timed by syllable alignment; without a transcript the keyword is spread over the voiced frames)."""
    text = transcript or keyword or ''
    key = ('words', transcript, keyword)
    c = F.cache.get(key)
    if c is not None:
        return c
    out = None
    toks = (transcript or '').split()
    if toks and transcript.strip() == text.strip():
        tw = align_words(F, toks, F.startSec, F.startSec + F.durSec)
        words = [_strip(w) or w for w, _, _ in tw]
        idx = np.zeros(F.N, np.int64)
        k = 0
        for i in range(F.N):
            t = F.startSec + i / WF.FPS
            while k < len(tw) - 1 and tw[k + 1][1] <= t:
                k += 1
            idx[i] = k
        if words:
            out = (words, idx)
    if out is None:
        words = [x for x in (_strip(w) for w in text.split()) if x]
        idx = np.zeros(F.N, np.int64)
        if words:
            wt = [len(w) + 2 for w in words]
            tw = sum(wt)
            silent = np.asarray(F.silent).astype(bool).tolist()
            voiced = F.N - sum(silent)
            c_, k, acc = 0, 0, wt[0]
            for i in range(F.N):
                if not silent[i]:
                    c_ += 1
                    while k < len(words) - 1 and c_ / voiced > acc / tw:
                        k += 1
                        acc += wt[k]
                idx[i] = k
        out = (words, idx)
    F.cache[key] = out
    return out


def ipa_sequence(F):
    """The recording as a line of IPA symbols: one per steady stretch, a gap flag at each pause (>= 12 frames)."""
    c = F.cache.get('seq')
    if c is not None:
        return c
    ph = phonetics(F)
    man, sym = ph.man.tolist(), ph.sym.tolist()
    out = []
    st = {'last': -1, 'run': 0, 'start': 0, 'gap': 0}

    def flush(i):
        last, run, start = st['last'], st['run'], st['start']
        if last >= 0 and (run >= 3 or (run >= 1 and man[start] in (M_PLO, M_TAP))):
            if not out or out[-1][0] != IPA_SYMS[last] or st['gap']:
                out.append([IPA_SYMS[last], (start + i) // 2, st['gap']])
            st['gap'] = 0
    for i in range(F.N):
        m = man[i]
        cc = -1 if m < 0 else sym[i]
        if cc != st['last']:
            flush(i)
            st['last'], st['run'], st['start'] = cc, 0, i
        if m < 0:
            st['gap'] += 1
            continue
        st['run'] += 1
    flush(F.N)
    out = [(c_, fi, g >= 12) for c_, fi, g in out]
    F.cache['seq'] = out
    return out
