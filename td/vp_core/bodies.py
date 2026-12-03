"""Organism "Bodies" (web simBodies + renderBodies): soft rounded volumes, no frequency bands.

Each phrase inflates a body; later bodies sit in front of earlier ones and cast a soft contact shadow on them.

Exact port: every grain draws its random numbers in the web's order. How many numbers a grain uses depends on where
it lands (hidden behind a body in front, contact shadow), so per frame the port evaluates a grain at every possible
random-number offset with numpy and then walks the chain of offsets in Python (cheap integer steps).
"""

import math

import numpy as np

try:
    from . import jsmath as J
    from . import simcore as S
    from . import forms as FM
except ImportError:                     # TouchDesigner: sibling Text DATs
    J = op('vp_jsmath').module          # noqa: F821
    S = op('vp_simcore').module         # noqa: F821
    FM = op('vp_forms').module          # noqa: F821

TAU = math.pi * 2
AR = J.AR
BANDS = 48
MG = 360
MGH = J.js_round(MG * AR)
NA = 128
XMAX = 24
f32 = J.f32


def _vals(rng, start, n):
    """Values of the calls start .. start + n - 1 (0 = the next call) without advancing."""
    return rng.peek_at(np.arange(start + 1, start + n + 1, dtype=np.uint64))


def body_harmonics(rng):
    out = []
    for h in (2, 3, 4):
        amp = (0.6 + rng() * 0.8) / h
        ph = rng() * math.pi * 2
        w = (rng() - 0.5) * 2 * math.pi
        t = rng() * 2 - 1
        out.append((h, amp, ph, w, t))
    return out


def _shape(harm, C, chaos, th, u, amp3, pit, twi):
    """shapeAt(B, th, u, amp3, pit, twi) for an array of angles th."""
    sh = 1.0
    for h, amp, ph, w, t in harm:
        sh = sh + C * amp * (amp3 if h == 3 else 1) * np.cos(h * th + ph + w * u * chaos + (pit + twi * t) / h)
    return np.maximum(0.15, sh)


def _blur_rect(src, X0, X1, Y0, Y1, r):
    """The web's blurRect: two box passes over [X0..X1] x [Y0..Y1] (zero outside the sheet), float32 storage."""
    m = 2 * r
    x0, y0 = X0 - m, Y0 - m
    w, h = X1 - X0 + 1 + 2 * m, Y1 - Y0 + 1 + 2 * m
    a = np.zeros((h, w))
    gy0, gy1 = max(0, y0), min(MGH, y0 + h)
    gx0, gx1 = max(0, x0), min(MG, x0 + w)
    a[gy0 - y0:gy1 - y0, gx0 - x0:gx1 - x0] = src[gy0:gy1, gx0:gx1]
    k = 2 * r + 1
    for _ in range(2):
        tmp = np.zeros((h, w))
        s = np.zeros(h)
        for x in range(-r, w + r):
            if x + r < w:
                s = s + a[:, x + r]
            if x - r - 1 >= 0:
                s = s - a[:, x - r - 1]
            if 0 <= x < w:
                tmp[:, x] = s / k
        tmp = f32(tmp)
        out = np.zeros((h, w))
        s = np.zeros(w)
        for y in range(-r, h + r):
            if y + r < h:
                s = s + tmp[y + r]
            if y - r - 1 >= 0:
                s = s - tmp[y - r - 1]
            if 0 <= y < h:
                out[y] = s / k
        a = f32(out)
    return a[Y0 - y0:Y1 - y0 + 1, X0 - x0:X1 - x0 + 1]


def render_bodies(F, rng, bodies, feat, order, budget, dots, P):
    N = F.N
    E, pE, bE, fE, tw = feat['E'], feat['pE'], feat['bE'], feat['fE'], feat['tw']
    En = S.energy_all(F, P['contrast'])
    front = np.zeros((MGH, MG), np.uint8)
    fm = np.zeros((MGH, MG))
    near = None
    chaos, L, rough, weight = P['chaos'], P['bdLight'], P['rough'], P['weight']
    bdRound, bdSoft, bdLayer, bdShadow, dot = P['bdRound'], P['bdSoft'], P['bdLayer'], P['bdShadow'], P['dot']
    pitchAmp = P['pitchAmp']

    def area(B):
        return math.pi * B['R'] * B['R'] * (1 + 0.6 * chaos * 0.3) + 2 * B['R'] * B['R'] * B['drift']

    want = 0.0
    for B in bodies:
        want += area(B)
    D0 = budget / (math.pi * 0.36 * 0.36)
    D = D0 * min(1, 2 * budget / (want * D0))
    C = 0.22 * chaos
    shadowAng = math.pi / 4
    cS, sS = math.cos(shadowAng), math.sin(shadowAng)

    def rho_at(u):
        return np.sqrt(np.maximum(0, u * (1 + bdRound * (1 - u))))

    qa = np.arange(NA + 1)
    TH = qa / NA * TAU
    THc = (np.arange(NA) + 0.5) / NA * TAU
    COS = f32(np.cos(TH))
    SIN = f32(np.sin(TH))
    El = E.tolist()
    for oi, k in enumerate(order):
        B = bodies[k]
        R, a, b, harm = B['R'], B['a'], B['b'], B['harm']
        cum = np.zeros(N + 1)
        cxs = np.zeros(N + 1)
        cys = np.zeros(N + 1)
        c_, x_, y_ = 0.0, f32(B['x']), f32(B['y'])
        cum[a], cxs[a], cys[a] = c_, x_, y_
        for i in range(a, b):
            du = El[i] / B['tot']
            ang = B['dir'] + pE[i] * pitchAmp * 0.8
            c_ = f32(c_ + du)
            x_ = f32(x_ + math.cos(ang) * R * B['drift'] * du)
            y_ = f32(y_ + math.sin(ang) * R * B['drift'] * du)
            cum[i + 1], cxs[i + 1], cys[i + 1] = c_, x_, y_
        K = D * area(B) / B['tot']
        for i in range(a, b):
            if El[i] <= 0:
                continue
            c = K * El[i]
            n = math.floor(c) + (1 if rng() < math.fmod(c, 1.0) else 0)
            if not n:
                continue
            cumE = f32(np.cumsum(En[i]))                        # sequential running sum, stored float32
            es = float(np.cumsum(En[i])[-1])
            t = i / N
            j = (fE[i] + fE[i + 1]) / 2 * rough
            eAvg = es / BANDS
            pit0, pit1 = pE[i] * pitchAmp * 1.2, pE[i + 1] * pitchAmp * 1.2
            rhoM = float(rho_at((cum[i] + cum[i + 1]) / 2))
            shA = f32(_shape(harm, C, chaos, TH, cum[i], 0.5 + bE[i], pit0, tw[i]))
            shB = f32(_shape(harm, C, chaos, TH, cum[i + 1], 0.5 + bE[i + 1], pit1, tw[i + 1]))
            wq = (shA[:-1] + shA[1:] + shB[:-1] + shB[1:]) * np.maximum(0, 1 + L * rhoM * np.cos(THc - shadowAng)) ** (1 + L)
            accs = np.cumsum(wq)
            acc = float(accs[-1])
            cdf = f32(accs)
            fr = dict(i=i, t=t, j=j, eAvg=eAvg, es=es, cumE=cumE, shA=shA, shB=shB, cdf=cdf, acc=acc,
                      c0=cum[i], c1=cum[i + 1], x0=cxs[i], x1=cxs[i + 1], y0=cys[i], y1=cys[i + 1])
            visits, ev, total = _walk(rng, n, fr, R, front, near, P, rho_at, cS, sS, L)
            _emit(rng, visits, ev, fr, dots, P)
            rng.skip(total)
        if oi < len(order) - 1:
            bb = _silhouette(B, harm, E, cum, cxs, cys, bE, pE, tw, front, fm, rho_at, C, chaos, COS, SIN, pitchAmp)
            if bb is not None:
                bx0, bx1, by0, by1 = bb
                if near is None:
                    near = np.zeros((MGH, MG))
                pad = 6
                X0, X1 = max(0, bx0 - pad), min(MG - 1, bx1 + pad)
                Y0, Y1 = max(0, by0 - pad), min(MGH - 1, by1 + pad)
                bl = _blur_rect(fm, X0, X1, Y0, Y1, 3)
                reg = front[Y0:Y1 + 1, X0:X1 + 1]
                near[Y0:Y1 + 1, X0:X1 + 1] = np.where(reg != 0, 0.0, f32(np.minimum(1, bl * 2)))


def _eval(rng, offs, fr, R, front, near, P, rho_at, cS, sS, L):
    """Evaluate a grain starting at each random-number offset in offs (relative to the rng's next call)."""
    o = offs.astype(np.int64)
    base = rng.peek_at((o[:, None] + np.arange(1, 6)[None, :]).astype(np.uint64))       # f, pk, pick, fz1, fz2
    f, pk, pick = base[:, 0], base[:, 1] * fr['acc'], base[:, 2] * fr['es']
    u = fr['c0'] + f * (fr['c1'] - fr['c0'])
    cx = fr['x0'] + f * (fr['x1'] - fr['x0'])
    cy = fr['y0'] + f * (fr['y1'] - fr['y0'])
    rho = rho_at(u)
    cdf, shA, shB, cumE = fr['cdf'], fr['shA'], fr['shB'], fr['cumE']
    lo = np.minimum(np.searchsorted(cdf, pk, side='left'), NA - 1)
    c0 = np.where(lo > 0, cdf[np.maximum(lo - 1, 0)], 0.0)
    dd = cdf[lo] - c0
    fa = (pk - c0) / np.where(dd != 0, dd, 1.0)
    th = (lo + fa) / NA * TAU
    ct, st = np.cos(th), np.sin(th)
    sh = (shA[lo] + fa * (shA[lo + 1] - shA[lo])) * (1 - f) + (shB[lo] + fa * (shB[lo + 1] - shB[lo])) * f
    bnd = np.minimum(np.searchsorted(cumE, pick, side='left'), BANDS - 1)
    e0 = np.where(bnd > 0, cumE[np.maximum(bnd - 1, 0)], 0.0)
    e = cumE[bnd] - e0
    fb = (pick - e0) / np.where(e != 0, e, 1.0)
    lit = np.maximum(0, -(ct * cS + st * sS))
    fuzz = (base[:, 3] + base[:, 4] - 1) * R * (0.024 * P['bdSoft'] * (0.4 + rho) * (1 + 2 * L * lit) + 0.03 * fr['j'])
    rr = R * rho * sh + ((bnd + fb) / BANDS - 0.5) * 0.02 * P['weight'] * R + fuzz
    px = cx + ct * rr
    py = cy + st * rr
    g = np.clip(0.3 + 0.55 * (0.5 + 0.5 * L * rho * (ct * cS + st * sS)) + 0.3 * (e - fr['eAvg']), 0, 1)
    gx = np.floor(px * MG)
    gy = np.floor(py / AR * MGH)
    inside = (gx >= 0) & (gy >= 0) & (gx < MG) & (gy < MGH)
    gxi = np.where(inside, gx, 0).astype(np.int64)
    gyi = np.where(inside, gy, 0).astype(np.int64)
    infront = inside & (front[gyi, gxi] != 0)
    q = o + 5                                            # next unused offset
    hidden = np.zeros(o.size, bool)
    if P['bdLayer'] >= 1:
        hidden = infront
    elif infront.any():
        hr = rng.peek_at((o + 6).astype(np.uint64))      # the hidden test's number (offset o + 5)
        hidden = infront & (hr < P['bdLayer'])
        q = np.where(infront, o + 6, q)
    size_off = q                                          # size number
    nxt = q + 1
    m = np.zeros(o.size, np.int64)
    shadow = np.zeros(o.size, bool)
    if near is not None and P['bdShadow'] > 0:
        nv = np.where(inside, near[gyi, gxi], 0.0)
        shadow = inside & (nv > 0.01) & ~hidden
        if shadow.any():
            x = nv * P['bdShadow'] * 3
            xr = rng.peek_at((nxt + 1).astype(np.uint64))   # value at offset nxt
            m = np.where(shadow, np.floor(x).astype(np.int64) + (xr < np.fmod(x, 1.0)), 0)
            nxt = np.where(shadow, nxt + 1 + 3 * m, nxt)
    cons = np.where(hidden, q - o, nxt - o)
    return {'px': px, 'py': py, 'g': g, 'hidden': hidden, 'size_off': size_off, 'shadow': shadow, 'm': m,
            'sh_off': size_off + 2, 'cons': cons}


def _walk(rng, n, fr, R, front, near, P, rho_at, cS, sS, L):
    """Offsets of the n grains of this frame (each grain starts where the previous one stopped). The rng is not
    advanced; returns (offsets, evaluation by offset, numbers used)."""
    span = n * 6 + 16
    ev = _eval(rng, np.arange(span), fr, R, front, near, P, rho_at, cS, sS, L)
    cons = ev['cons'].tolist()
    visits = []
    p = 0
    for _ in range(n):
        while p >= len(cons):
            more = np.arange(len(cons), len(cons) + span)
            ev2 = _eval(rng, more, fr, R, front, near, P, rho_at, cS, sS, L)
            ev = {k: np.concatenate([ev[k], ev2[k]]) for k in ev}
            cons = ev['cons'].tolist()
        visits.append(p)
        p += cons[p]
    return np.array(visits, np.int64), ev, p


def _emit(rng, visits, ev, fr, dots, P):
    """The visited grains' dots (+ their contact-shadow dots), in the web's push order."""
    v = visits[~ev['hidden'][visits]]
    if not v.size:
        return
    m = ev['m'][v]
    cnt = 1 + m
    gi = np.repeat(np.arange(v.size), cnt)
    k = np.arange(gi.size) - np.repeat(np.cumsum(cnt) - cnt, cnt)       # 0 = the grain, 1.. = its shadow dots
    off = v[gi]
    px, py, g = ev['px'][off], ev['py'][off], ev['g'][off]
    so = ev['size_off'][off]
    sh = k > 0
    o3 = ev['sh_off'][off] + 3 * (k - 1)
    idx = np.where(sh, o3, so)
    r0 = rng.peek_at((idx + 1).astype(np.uint64))
    r1 = rng.peek_at((np.where(sh, o3 + 1, so) + 1).astype(np.uint64))
    r2 = rng.peek_at((np.where(sh, o3 + 2, so) + 1).astype(np.uint64))
    x = np.where(sh, px + (r0 - 0.5) * 0.004, px)
    y = np.where(sh, py + (r1 - 0.5) * 0.004, py)
    size = 0.0011 * P['dot'] * (0.5 + np.where(sh, r2, r0))
    e = np.where(sh, np.maximum(g, 0.75), g)
    dots.push_arrays(x, y, size, fr['t'], e)


def _silhouette(B, harm, E, cum, cxs, cys, bE, pE, tw, front, fm, rho_at, C, chaos, COS, SIN, pitchAmp):
    """Union of the body's filled outlines (every 3rd frame + the last) into `front` / `fm`; returns its bbox."""
    R, a, b = B['R'], B['a'], B['b']
    starts, ends, rows = [], [], []
    TH = np.arange(NA + 1) / NA * TAU
    for i in range(a, b):
        if E[i] <= 0 or ((i - a) % 3 and i < b - 1):
            continue
        u = cum[i + 1]
        rho = float(rho_at(u))
        cx, cy = cxs[i + 1], cys[i + 1]
        r = R * rho * _shape(harm, C, chaos, TH, u, 0.5 + bE[i + 1], pE[i + 1] * pitchAmp * 1.2, tw[i + 1])
        X = f32((cx + COS * r) * MG)
        Y = f32((cy + SIN * r) / AR * MGH)
        x0, y0, x1, y1 = X[:-1], Y[:-1], X[1:], Y[1:]
        ok = y0 != y1
        lo, hi = np.minimum(y0, y1), np.maximum(y0, y1)
        ya = np.maximum(0, np.ceil(lo - 0.5)).astype(np.int64)
        yb = np.minimum(MGH - 1, np.ceil(hi - 0.5) - 1).astype(np.int64)
        cnt = np.where(ok, np.maximum(0, yb - ya + 1), 0)
        if not cnt.sum():
            continue
        e = np.repeat(np.arange(NA), cnt)
        gy = ya[e] + (np.arange(e.size) - np.repeat(np.cumsum(cnt) - cnt, cnt))
        yc = gy + 0.5
        xc = f32(x0[e] + (yc - y0[e]) * (x1[e] - x0[e]) / (y1[e] - y0[e]))
        order = np.argsort(gy, kind='stable')               # per row, crossings in edge order
        gy, xc = gy[order], xc[order]
        first = np.r_[0, np.flatnonzero(np.diff(gy)) + 1]
        rank = np.arange(gy.size) - np.repeat(first, np.diff(np.r_[first, gy.size]))
        keep = rank < XMAX
        gy, xc, rank = gy[keep], xc[keep], rank[keep]
        o2 = np.lexsort((xc, gy))                          # sort each row's crossings
        gy, xc = gy[o2], xc[o2]
        first = np.r_[0, np.flatnonzero(np.diff(gy)) + 1]
        rank = np.arange(gy.size) - np.repeat(first, np.diff(np.r_[first, gy.size]))
        nk = np.repeat(np.diff(np.r_[first, gy.size]), np.diff(np.r_[first, gy.size]))
        st = (rank % 2 == 0) & (rank + 1 < nk)
        si = np.flatnonzero(st)
        xa = np.maximum(0, np.ceil(xc[si] - 0.5)).astype(np.int64)
        xb = np.minimum(MG - 1, np.ceil(xc[si + 1] - 0.5) - 1).astype(np.int64)
        good = xb >= xa
        starts.append(xa[good])
        ends.append(xb[good])
        rows.append(gy[si][good])
    if not rows:
        return None
    xa, xb, gy = np.concatenate(starts), np.concatenate(ends), np.concatenate(rows)
    if not xa.size:
        return None
    diff = np.zeros((MGH, MG + 1), np.int32)
    np.add.at(diff, (gy, xa), 1)
    np.add.at(diff, (gy, xb + 1), -1)
    mask = np.cumsum(diff, axis=1)[:, :MG] > 0
    front[mask] = 1
    fm[mask] = 1.0
    return int(xa.min()), int(xb.max()), int(gy.min()), int(gy.max())


def sim(F, seed, budget, dots, P):
    rng = J.Mulberry32(seed)
    N = F.N
    gapMax = J.js_round(6 + (1 - P['scatter']) ** 2 * 100)
    runs = []
    s0, gap = -1, 0
    silent = F.silent.tolist()
    for i in range(N + 1):
        sil = i == N or silent[i]
        if not sil:
            if s0 < 0:
                s0 = i
            gap = 0
        elif s0 >= 0:
            gap += 1
            if gap > gapMax or i == N:
                e = i - gap + 1
                if e - s0 >= 6 or not runs:
                    runs.append([s0, e])
                else:
                    runs[-1][1] = e
                s0, gap = -1, 0
    feat = S.body_features(F, rng, P)
    E = feat['E'].tolist()
    tot = []
    for a, b in runs:
        s = 0.0
        for i in range(a, b):
            s += E[i]
        tot.append(s)
    allE = 0.0
    for v in tot:
        allE += v
    if not allE > 0:
        return
    bodies = []
    growth, avoid, drift = P['growth'], P['avoid'], P['bdDrift']
    for k, (a, b) in enumerate(runs):
        R = J.clamp(0.42 * growth * (tot[k] / allE) ** 0.4, 0.04, 0.9)
        prev = bodies[-1] if bodies else None
        x = 0.3 + rng() * 0.4
        y = AR * (0.3 + rng() * 0.4)
        dr = rng() * TAU
        if prev:
            d = (prev['R'] + R) * (0.3 + 0.25 * avoid)
            best = -1e9
            for _ in range(16):
                ang = rng() * TAU
                cx = prev['ex'] + math.cos(ang) * d
                cy = prev['ey'] + math.sin(ang) * d
                sc = min(0.15, cx - 0.05, 0.95 - cx, cy - 0.05, AR - 0.05 - cy) + rng() * 0.04
                for o in bodies:
                    if o is not prev:
                        sc -= max(0, (o['R'] + R) * 0.7 - J.js_hypot(o['x'] - cx, o['y'] - cy)) * avoid * 0.5
                if sc > best:
                    best = sc
                    x, y = cx, cy
                    dr = ang + (rng() - 0.5) * 1.2
        x = J.clamp(x, 0.08, 0.92)
        y = J.clamp(y, 0.1, AR - 0.1)
        dr += J.ang_diff(math.atan2(AR / 2 - y, 0.5 - x), dr) * 0.5       # drift leans toward the middle
        dx, dy = math.cos(dr) * R * drift, math.sin(dr) * R * drift
        ex, ey = x + dx / 2, y + dy / 2
        x -= dx / 2
        y -= dy / 2
        harm = body_harmonics(rng)
        bodies.append({'a': a, 'b': b, 'R': R, 'x': x, 'y': y, 'ex': ex, 'ey': ey, 'dir': dr, 'harm': harm,
                       'tot': tot[k], 'drift': drift})
    render_bodies(F, rng, bodies, feat, [len(bodies) - 1 - k for k in range(len(bodies))], budget, dots, P)
