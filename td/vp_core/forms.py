"""Organism "Forms" (web simForms): abstract soft 3D bodies travelling away through space.

Each phrase becomes a thick, soft, rounded body (a superellipsoid "pillow"), tilted toward the light; every next
phrase travels further into space and tucks in behind the one before. Rendered by the shared 3D stipple renderer.
"""

import math

import numpy as np

try:
    from . import jsmath as J
    from . import simcore as S
except ImportError:                     # TouchDesigner: sibling Text DATs
    J = op('vp_jsmath').module          # noqa: F821
    S = op('vp_simcore').module         # noqa: F821

TAU = math.pi * 2


def phrase_runs(F, scatter):
    N = F.N
    gapMax = J.js_round(6 + (1 - scatter) ** 2 * 100)
    maxLen = J.js_round(60 + (1 - scatter) * 200)
    runs = []
    s0, gap = -1, 0
    silent = F.silent.tolist()
    for i in range(N + 1):
        sil = i == N or silent[i]
        if not sil:
            if s0 < 0:
                s0 = i
            gap = 0
            if i - s0 >= maxLen:
                runs.append([s0, i])
                s0 = i
        elif s0 >= 0:
            gap += 1
            if gap > gapMax or i == N:
                e = i - gap + 1
                if e - s0 >= 6 or not runs:
                    runs.append([s0, e])
                else:
                    runs[-1][1] = e
                s0, gap = -1, 0
    return runs


def sim(F, seed, budget, dots, P):
    rng = J.Mulberry32(seed)
    N = F.N
    runs = phrase_runs(F, P['scatter'])
    feat = S.body_features(F, rng, P)
    E, pE, bE, fE = feat['E'].tolist(), feat['pE'].tolist(), feat['bE'].tolist(), feat['fE'].tolist()
    parts = []
    for a, b in runs:
        e = p = br = fl = 0.0
        for i in range(a, b):
            e += E[i]
            p += pE[i] * E[i]
            br += bE[i] * E[i]
            fl += fE[i] * E[i]
        if e > 0:
            parts.append({'a': a, 'b': b, 'e': e, 'p': p / e, 'br': br / e, 'fl': fl / e})
    while len(parts) > 12:                       # at most 12 bodies: merge the weakest neighbours
        best = 0
        for k in range(1, len(parts) - 1):
            if parts[k]['e'] + parts[k + 1]['e'] < parts[best]['e'] + parts[best + 1]['e']:
                best = k
        x, y = parts[best], parts[best + 1]
        e = x['e'] + y['e']
        parts[best:best + 2] = [{'a': x['a'], 'b': y['b'], 'e': e, 'p': (x['p'] * x['e'] + y['p'] * y['e']) / e,
                                 'br': (x['br'] * x['e'] + y['br'] * y['e']) / e,
                                 'fl': (x['fl'] * x['e'] + y['fl'] * y['e']) / e}]
    if not parts:
        return
    eMax = max(q['e'] for q in parts)
    ROWS, COLS = 40, 96
    e1 = P['fmRound']
    meshes = []
    px = py = pz = 0.0
    ang = rng() * TAU
    prevR = prevP = extent = 0.0
    r_ = np.arange(ROWS)
    v = math.pi / 2 - math.pi * r_ / (ROWS - 1)
    cv0, sv0 = np.cos(v), np.sin(v)
    cv = np.sign(cv0) * np.abs(cv0) ** e1
    sv = np.sign(sv0) * np.abs(sv0) ** e1
    u = np.arange(COLS + 1) / COLS * TAU
    cu, su = np.cos(u), np.sin(u)
    for k, q in enumerate(parts):
        R = (q['e'] / eMax) ** 0.4
        th = R * P['fmThick'] * (1.25 - 0.5 * q['br'])
        ky = 0.8 + 0.35 * rng()
        if k:
            ang += (q['p'] - prevP) * P['pitchAmp'] * 1.5 + (rng() - 0.5) * 0.7       # the melody turns the path
            s = P['fmSpread']
            dx, dy, dz = math.cos(ang) * s, math.sin(ang) * s, -(1 - s) - 0.12
            ln = J.js_hypot(dx, dy, dz)
            step = (prevR + R) * P['fmSpace']
            px += dx / ln * step
            py += dy / ln * step
            pz += dz / ln * step
            extent += step
        prevR, prevP = R, q['p']
        psi = rng() * TAU
        tl = J.clamp(P['fmTilt'] + (rng() - 0.5) * 24, 0, 89) * math.pi / 180
        be = (225 + (rng() - 0.5) * 60) * math.pi / 180
        cps, sps, ct, st, cb, sb = math.cos(psi), math.sin(psi), math.cos(tl), math.sin(tl), math.cos(be), math.sin(be)
        lob = 0.1 * P['chaos'] * (0.6 + q['fl'])
        harm = []
        for h in (2, 3):
            amp = (0.5 + rng()) / h
            harm.append((h, amp, rng() * TAU))
        wedge = 0.25 * P['chaos'] * rng()
        wph = rng() * TAU
        m = np.ones(COLS + 1)
        for h, amp, ph in harm:
            m = m + lob * amp * np.cos(h * u + ph)
        T = (q['a'] + (q['b'] - q['a']) * r_ / (ROWS - 1)) / N
        x = R * cv[:, None] * cu[None, :] * m[None, :]
        y = R * ky * cv[:, None] * su[None, :] * m[None, :]
        z = th * sv[:, None] * (1 + wedge * np.cos(u - wph))[None, :]
        x1 = x * cps - y * sps
        y1 = x * sps + y * cps
        x2 = x1 * ct + z * st
        z2 = -x1 * st + z * ct
        x3 = x2 * cb - y1 * sb
        y3 = x2 * sb + y1 * cb
        meshes.append(S.Mesh(ROWS, COLS, px + x3, py + y3, pz + z2, T,
                             np.full(ROWS, px), np.full(ROWS, py), np.full(ROWS, pz)))
    persp = (1 + extent) * (1.3 + 6 * (1 - P['fmPersp']))           # camera distance: small = strong perspective
    S.render3d(F, rng, meshes, budget, dots,
               {'persp': persp, 'light': P['fmLight'], 'ao': P['fmAO'], 'margin': 0.08, 'growth': P['growth'],
                'floor': 0.1, 'gamma': 1.5, 'soft': P['fmSoft']}, P)
