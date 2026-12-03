"""Organism FUNGUS / FLOWER (web simFungus): a colony growing out of a clear centre.

The rim is a rose curve plus slow travelling waves; every syllable raises a lobe at the next golden-angle position;
grain is laid between successive rims; pauses leave a growth ring. Same random numbers in the same order as the web
(each grain uses a fixed count of them, so a whole frame is drawn with numpy at once).
"""

import math

import numpy as np

try:
    from . import jsmath as J
    from . import simcore as S
except ImportError:                     # TouchDesigner: sibling Text DATs
    J = op('vp_jsmath').module          # noqa: F821
    S = op('vp_simcore').module         # noqa: F821

AR = J.AR
BANDS = 48
NA = 256
f32 = J.f32


def sim(F, seed, budget, dots, P):
    rng = J.Mulberry32(seed)
    N = F.N
    TAU = math.pi * 2
    GOLD = math.pi * (3 - math.sqrt(5))
    feat = S.body_features(F, rng, P)
    E = np.asarray(feat['E'], np.float64)
    pE, bE, fE = (np.asarray(feat[k], np.float64) for k in ('pE', 'bE', 'fE'))
    El = E.tolist()
    tot = 0.0
    for v in El:
        tot += v
    if not tot > 0:
        return
    cum = np.zeros(N + 1, np.float32)
    c = np.float32(0)
    for i in range(N):
        c = np.float32(float(c) + El[i] / tot)
        cum[i + 1] = c
    cum = cum.astype(np.float64)
    wind = np.zeros(N + 1, np.float32)
    w = np.float32(0)
    pl = pE.tolist()
    for i in range(N):
        w = np.float32(float(w) + abs(pl[i + 1] - pl[i]))
        wind[i + 1] = w
    wind = wind.astype(np.float64)

    thL = rng() * TAU
    RISE = 0.08
    lobes = []                                   # (u, th, a)
    onset = F.onset.tolist()
    for i in range(N):
        if onset[i] and El[i] > 0:
            lobes.append((float(cum[i]), thL + len(lobes) * GOLD, P['fsLobes'] * 0.18 * (0.6 + 0.8 * rng())))
    harm = []
    for h in (1, 2, 3):
        amp = (0.6 + 0.8 * rng()) / math.sqrt(h)
        ph = rng() * TAU
        sg = -1 if rng() < 0.5 else 1
        harm.append((h, amp, ph, sg * (0.25 + 0.5 * rng()) * TAU))
    R = 0.34 * P['growth']
    c0 = P['fsCenter']
    k = J.js_round(P['fsPetals'])
    ph0 = rng() * TAU
    pw = 0.8 / (1 + 0.6 * P['fsRim'])
    cx = 0.5 + (rng() - 0.5) * 0.08
    cy = AR * 0.5 + (rng() - 0.5) * 0.1
    L = P['fsLight']
    shadowAng = math.pi / 4
    cS, sS = math.cos(shadowAng), math.sin(shadowAng)
    qq = np.arange(NA + 1, dtype=np.float64)

    def trig(h):
        a = h * qq / NA * TAU
        return f32(np.cos(a)), f32(np.sin(a))
    TK = trig(k) if k else None
    T9 = trig(9)
    TH = [trig(hh[0]) for hh in harm]
    LOBE = f32(np.exp(3 * (np.cos(np.arange(NA) / NA * TAU) - 1)))
    lobe_idx = [J.js_round(l[1] / TAU * NA) for l in lobes]
    qi = np.arange(NA + 1)
    twist, chaos, pamp, depth = P['fsTwist'], P['chaos'], P['pitchAmp'], P['fsDepth']
    sgn_tw = -1 if twist < 0 else 1

    def rim(u, wnd, bright):
        base = R * (c0 + (1 - c0) * u ** pw)
        phi = ph0 + twist * math.pi * u + sgn_tw * wnd * pamp * 1.5
        ruff = 0.015 * chaos * (0.5 + bright)
        act = []
        lsum = 0.0
        for n_, l in enumerate(lobes):
            d = u - l[0]
            if d <= 0:
                break
            a = l[2] * ((d / RISE) ** 2 * (3 - 2 * d / RISE) if d < RISE else 1)
            act.append((a, lobe_idx[n_]))
            lsum += a
        norm = 1 / (1 + 0.243 * lsum)
        pk = 0.5 * depth if k else 0
        pc, ps = pk * math.cos(k * phi), pk * math.sin(k * phi)
        a9 = 2 * u * TAU + ph0
        rc, rs = ruff * math.cos(a9), ruff * math.sin(a9)
        s = 1 + rc * T9[0] - rs * T9[1]
        if k:
            s = s + (pc * TK[0] + ps * TK[1])
        for (h, amp, ph, ww), tr in zip(harm, TH):
            hc = 0.2 * chaos * amp * math.cos(ph + ww * u)
            hs = 0.2 * chaos * amp * math.sin(ph + ww * u)
            s = s + (hc * tr[0] - hs * tr[1])
        for a, li in act:
            s = s + a * LOBE[(qi - li) % NA]
        return f32(base * np.maximum(0.08, s * norm))

    D0 = budget / (math.pi * 0.36 * 0.36)
    K = min(D0 * math.pi * R * R * 1.2, 2 * budget) / tot
    rA = rim(0.0, 0.0, float(bE[0]))
    lastOn, ringDone = -1, True
    Eall = S.energy_all(F, P['contrast'])
    R2 = TAU / NA
    th_mid = (np.arange(NA) + 0.5) * R2
    shade = np.maximum(0, 1 + L * np.cos(th_mid - shadowAng)) ** (1 + L)
    dot, soft, rough, rings = P['dot'], P['fsSoft'], P['rough'], P['fsRings']
    for i in range(N):
        if El[i] <= 0:
            if not ringDone and i - lastOn > 12 and rings > 0:
                ringDone = True
                h = J.js_hypot(rA[1:] - rA[:-1], rA[:-1] * TAU / NA)
                per = 0.0
                for v in h.tolist():
                    per += v
                m = J.js_round(per * D0 * 0.01 * rings)
                if m > 0:
                    V = rng.take(4 * m).reshape(m, 4)
                    a = V[:, 0] * NA
                    q = np.floor(a).astype(np.int64)
                    th = a / NA * TAU
                    r = rA[q] + (a - q) * (rA[q + 1] - rA[q]) - V[:, 1] * V[:, 2] * R * 0.05 * (1 + soft)
                    dots.push_arrays(cx + np.cos(th) * r, cy + np.sin(th) * r, 0.0011 * dot * (0.5 + V[:, 3]),
                                     i / N, 0.8)
            continue
        lastOn, ringDone = i, False
        rB = rim(float(cum[i + 1]), float(wind[i + 1]), float(bE[i + 1]))
        c = K * El[i]
        n = math.floor(c) + (1 if rng() < c % 1 else 0)
        if n:
            eb = Eall[i]
            cumE = np.cumsum(eb)                       # sequential double sums
            es = float(cumE[-1])
            cumE = f32(cumE)                           # stored in a Float32Array
            eAvg = es / BANDS
            j = (fE[i] + fE[i + 1]) / 2 * rough
            t = i / N
            r0 = (rA[:-1] + rB[:-1]) / 2
            r1 = (rA[1:] + rB[1:]) / 2
            seg = J.js_hypot(r1 - r0, (r0 + r1) / 2 * R2) * shade
            acc = float(np.cumsum(seg)[-1])
            cdf = f32(np.cumsum(seg))
            V = rng.take(6 * n).reshape(n, 6)
            f, pk = V[:, 0], V[:, 1] * acc
            lo = np.minimum(np.searchsorted(cdf, pk, side='left'), NA - 1)
            cl = np.where(lo > 0, cdf[np.maximum(lo - 1, 0)], 0.0)
            den = cdf[lo] - cl
            fa = (pk - cl) / np.where(den != 0, den, 1)
            th = (lo + fa) * R2
            ra = rA[lo] + fa * (rA[lo + 1] - rA[lo])
            rb = rB[lo] + fa * (rB[lo + 1] - rB[lo])
            ct, st = np.cos(th), np.sin(th)
            lit = np.maximum(0, -(ct * cS + st * sS))
            r = ra + f * (rb - ra) + (V[:, 2] + V[:, 3] - 1) * R * (0.012 * soft * (1 + 2 * L * lit) + 0.02 * j)
            pick = V[:, 4] * es
            b = np.minimum(np.searchsorted(cumE, pick, side='left'), BANDS - 1)
            e = cumE[b] - np.where(b > 0, cumE[np.maximum(b - 1, 0)], 0.0)
            g = np.clip(0.3 + 0.55 * (0.5 + 0.5 * L * (ct * cS + st * sS)) + 0.3 * (e - eAvg), 0, 1)
            dots.push_arrays(cx + ct * r, cy + st * r, 0.0011 * dot * (0.5 + V[:, 5]), t, g)
        rA = rB
