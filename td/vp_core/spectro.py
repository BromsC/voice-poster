"""Organism SPECTROGRAM (web simSpectro): frequency across, time along; layouts linear / rows / polar, mark styles
grain / lines / halftone, log / mel / linear frequency scale, rotate, flip, mirror, pauses removed, smoothing, tone
mapping, warps. Same random numbers in the same order as the web (identical dots).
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


def mel(f):
    return 2595 * math.log10(1 + f / 700)


def imel(m):
    return 700 * (10 ** (m / 2595) - 1)


def sim(F, seed, budget, dots, P):
    rng = J.Mulberry32(seed)
    N = F.N
    NB = J.js_round(P['sgBands'])
    HB, binHz = WF.WIN // 2, WF.SR / WF.WIN
    fmax = P['sgFmax']
    fmin = min(P['sgFmin'], fmax - 100)
    scale = P['sgScale']

    def fAt(u):
        if scale == 'linear':
            return fmin + u * (fmax - fmin)
        if scale == 'mel':
            return imel(mel(fmin) + u * (mel(fmax) - mel(fmin)))
        return fmin * (fmax / fmin) ** u
    lo, hi, tilt = [], [], []
    for b in range(NB):
        f0, f1 = fAt(b / NB), fAt((b + 1) / NB)
        a = int(J.clamp(math.floor(f0 / binHz), 1, HB - 1))
        lo.append(a)
        hi.append(int(J.clamp(math.ceil(f1 / binHz), a + 1, HB)))
        tilt.append(P['sgTilt'] * math.log2(math.sqrt(f0 * f1) / 250))

    # 1. frames -> time columns (dB per band)
    silent = np.asarray(F.silent, bool)
    frames = np.flatnonzero(~silent) if P['sgSkipSilence'] else np.arange(N)
    nf = frames.size
    if not nf:
        return
    C = int(J.clamp(J.js_round(P['sgCols']), 1, nf))
    q0 = np.array([math.floor(c * nf / C) for c in range(C)], np.int64)
    q1 = np.maximum(q0 + 1, np.array([math.floor((c + 1) * nf / C) for c in range(C)], np.int64))
    cnt = q1 - q0
    cFrame = frames[q0]
    mq = int(cnt.max())
    qq = q0[:, None] + np.arange(mq)[None, :]
    inq = np.arange(mq)[None, :] < cnt[:, None]
    fr = frames[np.minimum(qq, nf - 1)]                      # (C, mq) frame per slot
    loud, pitch, flat = (np.asarray(getattr(F, k), np.float32).astype(np.float64) for k in ('loud', 'pitchN', 'flat'))
    cLoud, cPitch, cFlat = np.zeros(C), np.zeros(C), np.zeros(C)
    for s in range(mq):                                      # += into a Float32Array, in frame order
        m = inq[:, s]
        i = fr[:, s]
        cLoud = np.where(m, f32(cLoud + loud[i]), cLoud)
        cPitch = np.where(m, f32(cPitch + pitch[i]), cPitch)
        cFlat = np.where(m, f32(cFlat + flat[i]), cFlat)
    cLoud, cPitch, cFlat = f32(cLoud / cnt), f32(cPitch / cnt), f32(cFlat / cnt)
    Mg = np.asarray(F.mag, np.float32).reshape(N, HB).astype(np.float64)
    G = np.zeros((C, NB))
    Mf = Mg[fr] ** 2 * inq[:, :, None]                         # (C, mq, HB): m * m of every slot (0 = no frame)
    for b in range(NB):
        w = hi[b] - lo[b]
        sq = Mf[:, :, lo[b]:hi[b]]                                  # sum q outer, k inner
        pw = np.cumsum(sq.reshape(C, -1), axis=1)[:, -1]
        G[:, b] = 10 * np.log10(pw / (cnt * w) + 1e-18) + tilt[b]
    G = f32(G)

    # 2. smoothing (box blur in time and frequency)
    def blur(G, rad, along_time):
        if rad < 1:
            return G
        sm = np.zeros_like(G)
        n = np.zeros_like(G)
        for d in range(-rad, rad + 1):
            sh = np.zeros_like(G)
            ok = np.zeros(G.shape, bool)
            if along_time:
                if d >= 0:
                    sh[:C - d] = G[d:]
                    ok[:C - d] = True
                else:
                    sh[-d:] = G[:C + d]
                    ok[-d:] = True
            else:
                if d >= 0:
                    sh[:, :NB - d] = G[:, d:]
                    ok[:, :NB - d] = True
                else:
                    sh[:, -d:] = G[:, :NB + d]
                    ok[:, -d:] = True
            sm = sm + np.where(ok, sh, 0.0)
            n = n + ok
        return f32(sm / n)
    G = blur(G, J.js_round(P['sgTSmooth']), True)
    G = blur(G, J.js_round(P['sgFSmooth']), False)

    # 3. tone mapping: dB window -> threshold -> gamma
    Gf = G.ravel()
    step = max(1, math.floor(Gf.size / 20000))
    top = J.percentile(Gf[::step].tolist(), 0.995)
    rg, th, gm = P['sgRange'], P['sgThresh'], P['sgGamma']
    v = np.clip((Gf - (top - rg)) / rg, 0, 1)
    v = np.where(v <= th, 0.0, np.maximum(0.0, (v - th) / (1 - th)) ** gm)
    total = float(np.cumsum(v)[-1])
    V = f32(v).reshape(C, NB)

    # 4. geometry
    layout, rot = P['sgLayout'], bool(P['sgRotate'])
    h = (AR - 0.32) * P['sgSize']
    ax, aw = P['sgMargin'], 1 - 2 * P['sgMargin']
    ay = J.clamp(AR / 2 - h / 2 + P['sgOffsetY'] * (AR - h), 0, AR - h)
    ah = h
    rows = J.js_round(P['sgRows']) if layout == 'rows' else 1
    gap = P['sgGap']
    Lext, Aext = (ah, aw) if rot else (aw, ah)
    lane = Aext / rows
    laneUse = lane * (1 - P['sgRowGap']) if rows > 1 else lane
    R = min(aw, ah) / 2
    a0 = (P['sgStart'] - 90) * math.pi / 180
    sweep = P['sgSweep'] * math.pi / 180
    inner = P['sgInner']

    def place(tu, fu):
        if layout == 'polar':
            r = R * (inner + (1 - inner) * fu)
            a = a0 + tu * sweep
            return 0.5 + np.cos(a) * r, ay + ah / 2 + np.sin(a) * r
        r = np.minimum(rows - 1, np.floor(tu * rows))
        u = tu * rows - r
        along = u * Lext
        across = (((r if rot else rows - 1 - r) * lane + (lane - laneUse) / 2) if rows > 1 else 0) + fu * laneUse
        return (ax + across, ay + along) if rot else (ax + along, ay + ah - across)
    warp, wf = P['sgWarpNoise'] * 0.06, P['sgWarpFreq']

    def emit(tu, fu, s, t, e, c):
        fu = fu * (1 - P['sgLoud'] + P['sgLoud'] * cLoud[c])
        fu = fu + cPitch[c] * 0.12 * P['sgWarpPitch']
        if P['sgFlip']:
            fu = 1 - fu
        fus = [0.5 + fu / 2, 0.5 - fu / 2] if P['sgMirror'] else [fu]
        xs, ys = [], []
        for f in fus:
            x, y = place(tu, f)
            if warp > 0:
                x = x + (J.vnoise(tu * wf + f * 1.3, seed) - 0.5) * warp
                y = y + (J.vnoise(tu * wf * 0.9 + f * 1.7 + 50, seed) - 0.5) * warp
            xs.append(np.broadcast_to(x, tu.shape))
            ys.append(np.broadcast_to(y, tu.shape))
        k = len(fus)                                          # mirrored: the two dots of a grain one after the other
        X = np.stack(xs, axis=1).ravel()
        Y = np.stack(ys, axis=1).ravel()
        rep = (lambda a: np.repeat(np.broadcast_to(a, tu.shape), k))
        dots.push_arrays(X, Y, rep(s), rep(t), rep(e))

    # 5. marks
    style = P['sgStyle']
    K = budget / total / (2 if P['sgMirror'] else 1) if total > 0 else 0
    cc, bb = np.nonzero(V > 0)                                # column-major walk: c outer, b inner
    if not cc.size:
        return
    vv = V[cc, bb]
    t_c = cFrame / N
    j_c = cFlat * P['rough'] * P['sgJitter']
    if style == 'halftone':
        fu = (bb + 0.5) / NB
        mir = 0.5 if P['sgMirror'] else 1
        alongCell = sweep * R * (inner + (1 - inner) * fu) / C if layout == 'polar' else np.full(fu.shape, Lext * rows / C)
        acrossCell = (R * (1 - inner) if layout == 'polar' else laneUse) / NB * mir * (1 - gap)
        emit((cc + 0.5) / C, fu, np.minimum(alongCell, acrossCell) * np.sqrt(vv) * P['dot'], t_c[cc], vv, cc)
        return
    per = 4 if style == 'lines' else 5
    q, U = S.count_walk(rng, K * vv, per)
    c, b, e = cc[q], bb[q], vv[q]
    j = j_c[c]
    tu = np.clip((c + U[:, 0]) / C + (U[:, 1] - 0.5) * j * 4 / C, 0, 1)
    if style == 'lines':
        fu = (b + 0.5 + (U[:, 2] - 0.5) * (1 - gap) * 0.25) / NB
    else:
        fu = (b + gap / 2 + U[:, 2] * (1 - gap) + (U[:, 3] - 0.5) * j) / NB
    emit(tu, fu, 0.0011 * P['dot'] * (0.5 + U[:, per - 1]), t_c[c], e, c)
