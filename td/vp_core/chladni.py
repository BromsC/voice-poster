"""Organism CHLADNI (web simChladni): a free-edged plate (Rayleigh-Ritz modes), the voice's harmonics excite its
resonances, sand hops off the moving parts and settles on the nodal lines.

Plate modes, resonance groups, the voice's excitation, the ring-down and the motion field follow the web. The sand
itself is simulated with numpy, all grains at once, with the same physics and its own random numbers (the web walks
the grains one by one and each hop draws a data-dependent count of random numbers): the figures are the same, the
exact grain positions are not. Like the web, a grain that creeps past the top or left edge (with "falls off the edges"
off) turns into NaN and is no longer drawn. The eigen-decomposition uses numpy (the web: cyclic Jacobi); modes that share a
frequency are combined into one resonance (as in the web), which makes the result independent of how a solver
orients degenerate modes.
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
f32 = J.f32
BEAM_ROOTS = [4.730040745, 7.853204624, 10.995607838, 14.137165491, 17.278759657, 20.420352245, 23.561944902,
              26.703537555, 29.845130209, 32.986722863, 36.128315516, 39.269908170]
MATERIALS = {'brass': 0.34, 'steel': 0.29, 'aluminium': 0.33, 'glass': 0.22}


def beam_fn(n, x):
    """Free-free beam function n and its two derivatives at x (array) in [0, 1]."""
    x = np.asarray(x, np.float64)
    if n == 0:
        return np.ones_like(x), np.zeros_like(x), np.zeros_like(x)
    if n == 1:
        return math.sqrt(3) * (2 * x - 1), np.full_like(x, 2 * math.sqrt(3)), np.zeros_like(x)
    b = BEAM_ROOTS[n - 2]
    sb, cb, eb = math.sin(b), math.cos(b), math.exp(-b)
    den = (1 - eb * eb) / 2 - sb * eb
    sig = ((1 + eb * eb) / 2 - cb * eb) / den
    ep = (cb - sb - eb) * np.exp(b * (x - 1)) / den
    em = np.exp(-b * x) * (1 + sig)
    c, s = np.cos(b * x), np.sin(b * x)
    return (c - sig * s + (em + ep) / 2, b * (-s - sig * c + (-em + ep) / 2), b * b * (-c + sig * s + (em + ep) / 2))


class Plate:
    def __init__(self, asp, GX, GY, modes):
        self.asp, self.GX, self.GY, self.modes = asp, GX, GY, modes
        self.groups = {}


_PLATES = {}


def chladni_plate(asp, nu):
    """Plate 1 x asp: its elastic modes (lam, shape scaled to +-1, mx) on a GX x GY grid (cached)."""
    key = (J.to_fixed(asp, 4), nu)
    if key in _PLATES:
        return _PLATES[key]
    NB, S = 12, 3000
    h = 1 / S
    x = np.arange(S + 1) * h
    wt = np.ones(S + 1)
    wt[0] = wt[-1] = 0.5
    X = []
    for i in range(NB):
        f, d1, d2 = beam_fn(i, x)
        nr = math.sqrt(float(np.sum(f * f * wt)) * h)
        X.append((f / nr, d1 / nr, d2 / nr))

    def M(a, b2):
        A = np.array([X[i][a] for i in range(NB)])
        B = np.array([X[i][b2] for i in range(NB)])
        return (A * wt) @ B.T * h
    I00, I11, I22, I02 = M(0, 0), M(1, 1), M(2, 2), M(0, 2)
    b = asp
    ik = (slice(None), None, slice(None), None)       # [i, j, k, l] from an (i, k) matrix
    jl = (None, slice(None), None, slice(None))       # ... from a (j, l) matrix
    K = (I22[ik] * I00[jl] + I00[ik] * I22[jl] / b ** 4
         + nu * (I02[ik] * I02.T[jl] + I02.T[ik] * I02[jl]) / b ** 2
         + 2 * (1 - nu) * I11[ik] * I11[jl] / b ** 2).reshape(NB * NB, NB * NB)
    val, vec = np.linalg.eigh((K + K.T) / 2)
    order = np.argsort(val, kind='stable')[3:3 + 90]             # drop the 3 rigid-body modes
    GX = 112
    GY = J.js_round(GX * asp)
    bx = np.array([beam_fn(i, (np.arange(GX) + 0.5) / GX)[0] for i in range(NB)])
    by = np.array([beam_fn(i, (np.arange(GY) + 0.5) / GY)[0] for i in range(NB)])
    scale = np.array([1 / math.sqrt(float(np.sum(X[i][0] ** 2 * wt)) * h) for i in range(NB)])
    modes = []
    for col in order:
        C = vec[:, col].reshape(NB, NB) * scale[:, None] * scale[None, :]
        T = C @ by                                                # (NB, GY)
        shape = T.T @ bx                                          # (GY, GX)
        mx = float(np.abs(shape).max())
        sh = f32(f32(shape.ravel()) / mx)
        modes.append({'lam': math.sqrt(max(0.0, float(val[col]))), 'shape': sh, 'mx': mx})
    p = _PLATES[key] = Plate(asp, GX, GY, modes)
    return p


def chladni_groups(plate, dp):
    """Resonances: modes with the same frequency combined, psi = sum phi_k(drive) phi_k(x), as the web."""
    key = tuple(dp)
    if key in plate.groups:
        return plate.groups[key]
    GX, GY, modes, asp = plate.GX, plate.GY, plate.modes, plate.asp
    G = GX * GY

    def at(sh, u, v):
        gx = J.clamp(u * GX - 0.5, 0, GX - 1.001)
        gy = J.clamp(v / asp * GY - 0.5, 0, GY - 1.001)
        x0, y0 = math.floor(gx), math.floor(gy)
        fx, fy = gx - x0, gy - y0
        o = y0 * GX + x0
        return (sh[o] * (1 - fx) + sh[o + 1] * fx) * (1 - fy) + (sh[o + GX] * (1 - fx) + sh[o + GX + 1] * fx) * fy
    out = []
    k = 0
    while k < len(modes):
        j = k + 1
        while j < len(modes) and (modes[j]['lam'] - modes[k]['lam']) / modes[k]['lam'] < 0.004:
            j += 1
        psi = np.zeros(G)
        lam = 0.0
        for m in range(k, j):
            md = modes[m]
            c = at(md['shape'], dp[0], dp[1] * asp) * md['mx'] * md['mx']
            lam += md['lam'] / (j - k)
            psi = f32(psi + c * md['shape'])
        mx = float(np.abs(psi).max())
        out.append({'lam': lam, 'psi': psi, 'psi2': f32(psi * psi), 'mx': mx, 'n': j - k})
        k = j
    top = max(g['mx'] for g in out)
    res = plate.groups[key] = [g for g in out if g['mx'] > top * 0.02]
    return res


def excitation(F, groups, fk, bwk):
    """ex[i, k]: how strongly frame i excites resonance k (voiced: harmonic series; unvoiced: noise), float32."""
    N, NG = F.N, len(groups)
    HB, binHz = WF.WIN // 2, WF.SR / WF.WIN
    Mg = np.asarray(F.mag, np.float32).reshape(N, HB).astype(np.float64)
    hz = np.asarray(F.hz, np.float64)
    ex = np.zeros((N, NG))
    on = ~np.asarray(F.silent, bool)
    vi = np.flatnonzero(on & (hz > 0))
    ui = np.flatnonzero(on & ~(hz > 0))
    f0 = hz[vi]
    for k in range(NG):
        if fk[k] > 7600:
            continue
        if vi.size:
            h0 = np.maximum(1, np.floor((fk[k] - 6 * bwk[k]) / f0))
            h1 = np.ceil((fk[k] + 6 * bwk[k]) / f0)
            nh = (h1 - h0 + 1).astype(np.int64)
            e = np.zeros(vi.size)
            for s in range(int(nh.max()) if nh.size else 0):
                live = s < nh
                h = h0 + s
                f = h * f0
                d = (f - fk[k]) / bwk[k]
                jb = np.floor(f / binHz).astype(np.int64)
                ok = live & (jb >= 1) & (jb < HB - 1)
                jj = np.clip(jb, 1, HB - 2)
                m = np.maximum(np.maximum(Mg[vi, jj - 1], Mg[vi, jj]), Mg[vi, jj + 1])
                m = np.where(ok, m, 0.0)
                e = np.where(live, e + m * m / (1 + d * d), e)
            ex[vi, k] = e
        if ui.size:
            m = Mg[ui, J.js_round(fk[k] / binHz)]
            ex[ui, k] = m * m * min(1, math.pi * bwk[k] / binHz)
    return f32(ex)


def _trunc(v):
    """JS `v | 0` for the grid lookups: toward zero, NaN -> 0."""
    v = np.where(np.isfinite(v), v, 0.0)
    return np.trunc(v).astype(np.int64)


def sim(F, seed, budget, dots, P, play=None):
    rng = J.Mulberry32(seed)
    N = F.N
    DT = 1 / WF.FPS
    asp = AR if P['chPlate'] == 'poster' else 1
    plate = chladni_plate(asp, MATERIALS.get(P['chMaterial'], 0.3))
    GX, GY = plate.GX, plate.GY
    dp = [0.5, 0.015] if P['chDrive'] == 'edge' else [0.015, 0.015] if P['chDrive'] == 'corner' else [0.5, 0.5]
    groups = chladni_groups(plate, dp)
    NG = len(groups)
    f1, Q = P['chF1'], P['chQ']
    lam1 = plate.modes[0]['lam']
    fk = [f1 * g['lam'] / lam1 for g in groups]
    bwk = [f / (2 * Q) for f in fk]
    exKey = ('chex', J.to_fixed(asp, 4), P['chMaterial'], tuple(dp), f1, Q)
    ex = F.cache.get(exKey)
    if ex is None:
        ex = F.cache[exKey] = excitation(F, groups, fk, bwk)
    maxRes = max(1, J.js_round(P['chRes']))
    live = P['chMemory'] == 'live'
    dec = np.array([math.exp(-DT * 2 * math.pi * f / Q) for f in fk])
    gmx2 = np.array([g['mx'] ** 2 for g in groups])
    FS = 2
    FX, FY = GX * FS, GY * FS
    PSI2 = np.array([g['psi2'] for g in groups])
    gxs = np.clip((np.arange(FX) + 0.5) / FS - 0.5, 0, GX - 1.001)
    ux0 = np.floor(gxs).astype(np.int64)
    ufx = f32(gxs - ux0)
    gys = np.clip((np.arange(FY) + 0.5) / FS - 0.5, 0, GY - 1.001)
    uy0 = np.floor(gys).astype(np.int64)
    ufy = f32(gys - uy0)
    st = {'fine': np.zeros(FX * FY), 'dirX': np.zeros(GX * GY), 'dirY': np.zeros(GX * GY)}

    def build(w):
        w = np.asarray(w, np.float64)
        wmax = max(0.0, float(w.max())) if w.size else 0.0
        act = np.flatnonzero(w > wmax * 2e-3)
        act = act[np.argsort(-w[act], kind='stable')][:maxRes]
        field = np.zeros(GX * GY)
        for k in act:
            field = f32(field + w[k] * PSI2[k])
        v = np.sqrt(field)
        mx = float(v.max()) if v.size else 0.0
        fl = f32(v).reshape(GY, GX)
        a = fl[uy0][:, ux0]
        b = fl[uy0][:, ux0 + 1]
        c = fl[uy0 + 1][:, ux0]
        d = fl[uy0 + 1][:, ux0 + 1]
        fx, fy = ufx[None, :], ufy[:, None]
        st['fine'] = f32(((a + (b - a) * fx) * (1 - fy) + (c + (d - c) * fx) * fy).ravel())
        xr = np.arange(GX)
        yr = np.arange(GY)
        A = fl[:, np.minimum(xr + 1, GX - 1)] - fl[:, np.maximum(xr - 1, 0)]
        B = fl[np.minimum(yr + 1, GY - 1), :] - fl[np.maximum(yr - 1, 0), :]
        l2 = A * A + B * B
        inv = np.where(l2 > 0, 1 / np.sqrt(np.where(l2 > 0, l2, 1)), 0)
        st['dirX'] = f32((A * inv).ravel())
        st['dirY'] = f32((B * inv).ravel())
        return mx

    # the loud moments set the scale (Volume = peak acceleration in g)
    peaks = []
    Es = np.zeros(NG)
    for i in range(N):
        Es = f32(Es * dec + ex[i] * (1 - dec))
        pk = float(np.cumsum(Es * gmx2)[-1]) if NG else 0.0
        if pk > 0:
            peaks.append(math.sqrt(pk))
    if live:
        ref = J.percentile(peaks, 0.85) or 1
    else:
        avg = np.zeros(NG)
        for i in range(N):
            avg = f32(avg + ex[i] / N)
        ref = build(avg) or 1
    lvl = f32(np.sqrt(np.cumsum(ex, axis=1)[:, -1])) if NG else np.zeros(N)
    pos = lvl[lvl > 0]
    r = (J.percentile(pos.tolist(), 0.85) if pos.size else 0) or 1
    lvl = f32(np.minimum(1.5, lvl / r))

    # sand
    nP = J.js_round(J.clamp(P['chSand'] * 1000, 2000, 250000))
    V = rng.take(2 * nP).reshape(nP, 2)
    px = f32(V[:, 0])
    py = f32(V[:, 1] * asp)
    if S.STIPPLE_SALT:                   # tests: an independent draw of the sand (its own noise)
        rng = J.Mulberry32((seed ^ S.STIPPLE_SALT) & 0xFFFFFFFF)
    alive = np.ones(nP, bool)
    stuck = np.zeros(nP, bool)
    last = np.zeros(nP)
    H = 0.008 * P['chHop']
    gain = P['chGain']
    hops = max(1, J.js_round(P['chHops']))
    powder = bool(P['chPowder'])
    FSTEP = max(3, math.ceil(N / 240))
    lastW = np.zeros(NG)
    lastSum = lastN2 = 0.0
    Wd = min(0.86, (AR - 0.22) / asp) * P['growth']
    Hh = Wd * asp
    ox, oy = 0.5 - Wd / 2, AR / 2 - Hh / 2
    longExp = P['chExposure'] == 'long'
    dur = F.durSec
    nStrong = sum(1 for i in range(FSTEP - 1, N, FSTEP) if lvl[i] > 0.3)
    pSnap = J.clamp(budget * 0.7 / (nP * max(1, nStrong) * 0.08), 0, 1) if longExp else 0
    fresh = 0.8 / dur
    bias = 0.55 * P['chDrift'] * (-1 if powder else 1)
    creep = 0.25 * P['chCreep'] * H
    sg = -1 if powder else 1
    dot = P['dot']
    E = np.zeros(NG)
    mplay = min(nP, 7000)
    kplay = np.arange(mplay)
    splay = 0.0011 * dot * (0.7 + 0.5 * np.fmod(kplay * 0.618, 1))
    for i in range(N):
        if live:
            E = f32(E * dec + ex[i] * (1 - dec))
        if i % FSTEP != FSTEP - 1:
            continue
        if live:
            cs = np.cumsum(np.stack([E, E * lastW, E * E]), axis=1)[:, -1] if NG else np.zeros(3)
            sm, dt_, n2 = float(cs[0]), float(cs[1]), float(cs[2])
            if sm <= 0:
                continue
            if lastSum > 0 and dt_ / math.sqrt(n2 * lastN2) > 0.995:
                scale = gain / ref * math.sqrt(sm / lastSum)
            else:
                if build(E) <= 0:
                    continue
                lastW = E.copy()
                lastSum, lastN2 = sm, n2
                scale = gain / ref
        else:
            if lvl[i] <= 0.02:
                continue
            scale = gain * float(lvl[i]) / ref
        t = (i + 1) / N
        fine, dirX, dirY = st['fine'], st['dirX'], st['dirY']
        idx = np.flatnonzero(alive & ~stuck)
        x, y = px[idx], py[idx]
        moving = np.ones(idx.size, bool)
        for s2 in range(hops):
            sub = np.flatnonzero(moving)
            if not sub.size:
                break
            xs, ys = x[sub], y[sub]
            q = np.minimum(FY - 1, _trunc(ys / asp * FY)) * FX + np.minimum(FX - 1, _trunc(xs * FX))
            ok = q >= 0                    # the web reads past the start of the grid there: undefined -> NaN
            qv = np.where(ok, q, 0)
            acc = np.where(ok, fine[qv] * scale, np.nan)
            qc = ((qv // FX) >> 1) * GX + ((qv % FX) >> 1)
            rest = acc <= 1
            if rest.any():
                rs = sub[rest]
                ar = acc[rest]
                qr = qc[rest]
                if pSnap and s2 == 0 and lvl[i] > 0.3:
                    lk = last[idx[rs]]
                    el = (ar < 0.6) & (lk > 0) & (t - lk > fresh * 0.25) & (t - lk < fresh)
                    if el.any():
                        e_ = rs[el]
                        hit = e_[rng.take(e_.size) < pSnap]
                        if hit.size:
                            U = rng.take(2 * hit.size).reshape(hit.size, 2)
                            dots.push_arrays(ox + x[hit] * Wd, oy + y[hit] * Wd, 0.0011 * dot * (0.6 + 0.6 * U[:, 0]), t,
                                             0.35 + 0.35 * U[:, 1])
                cm = (ar > 0.02) if creep > 0 else np.zeros(ar.size, bool)
                if cm.any():
                    c_ = rs[cm]
                    rr = rng.take(c_.size)
                    m = np.minimum(1.2 / FX, creep * ar[cm] * hops) * (0.5 + rr)
                    jj = (np.fmod(rr * 7.31, 1) - 0.5) * m
                    dX, dY = dirX[qr[cm]], dirY[qr[cm]]
                    x[c_] -= dX * sg * m - dY * jj
                    y[c_] -= dY * sg * m + dX * jj
                if not live and lvl[i] >= 1:
                    stuck[idx[rs[~cm]]] = True
                moving[rs] = False
            hp = ~rest
            if hp.any():
                hs = sub[hp]
                L = H * np.minimum(acc[hp] - 1, 4)
                U = rng.take(2 * hs.size).reshape(hs.size, 2)
                okh = ok[hp]
                x[hs] += ((U[:, 0] - 0.5) * 2 - np.where(okh, dirX[qc[hp]], np.nan) * bias) * L
                y[hs] += ((U[:, 1] - 0.5) * 2 - np.where(okh, dirY[qc[hp]], np.nan) * bias) * L
                last[idx[hs]] = f32(t)
                out = (x[hs] < 0) | (x[hs] > 1) | (y[hs] < 0) | (y[hs] > asp)
                if out.any():
                    o_ = hs[out]
                    if P['chFall']:
                        alive[idx[o_]] = False
                        moving[o_] = False
                    else:
                        x[o_] = np.clip(x[o_], 0, 1 - 1e-6)
                        y[o_] = np.clip(y[o_], 0, asp - 1e-6)
        px[idx] = f32(x)
        py[idx] = f32(y)
        if play is not None:
            a = alive[:mplay]
            play.push_arrays(ox + px[:mplay][a] * Wd, oy + py[:mplay][a] * Wd, splay[a], t, 0.8)

    # the sand left on the plate at the end; a grain appears when it came to rest
    ka = np.flatnonzero(alive)
    nAlive = ka.size
    per = int(J.clamp(J.js_round(budget * (0.25 if longExp else 0.5) / max(1, nAlive)), 1, 4))
    js = 0.0025 / math.sqrt(P['chSand'] / 45)
    if nAlive:
        k = np.repeat(ka, per)
        rr = np.tile(np.arange(per), nAlive)
        U = rng.take(4 * k.size).reshape(k.size, 4)
        on = (rr > 0).astype(np.float64)
        dots.push_arrays(ox + (px[k] + (U[:, 0] - 0.5) * js * on) * Wd, oy + (py[k] + (U[:, 1] - 0.5) * js * on) * Wd,
                         0.0011 * dot * (0.6 + 0.6 * U[:, 2]), np.maximum(1e-4, last[k]), 0.6 + 0.4 * U[:, 3])
    if P['chEdge']:                                               # the plate's edge, faint
        perim = 2 * (Wd + Hh)
        m = J.js_round(perim * 2500)
        U = rng.take(3 * m).reshape(m, 3)
        d = U[:, 0] * perim
        x = np.where(d < Wd, ox + d, 0.0)
        y = np.where(d < Wd, oy, 0.0)
        d2 = d - Wd
        s = (d >= Wd) & (d2 < Hh)
        x, y = np.where(s, ox + Wd, x), np.where(s, oy + d2, y)
        d3 = d2 - Hh
        s = (d2 >= Hh) & (d3 < Wd)
        x, y = np.where(s, ox + Wd - d3, x), np.where(s, oy + Hh, y)
        d4 = d3 - Wd
        s = d3 >= Wd
        x, y = np.where(s, ox, x), np.where(s, oy + Hh - d4, y)
        dots.push_arrays(x + (U[:, 1] - 0.5) * 0.0015, y + (U[:, 2] - 0.5) * 0.0015, 0.0009 * dot, 1e-4, 0.25)
