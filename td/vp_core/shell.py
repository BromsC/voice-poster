"""Organism SHELL / HORN (web simShell): a tube coiling through space (Raup's shell model), drawn with the shared 3D
renderer. The voice is the growth clock: loud stretches grow more tube, loudness swells the tube, pitch lifts it off
the axis, syllables and pauses leave growth lines. Same random numbers in the same order as the web (the mesh is
identical; the stipple shares render3d with Forms).
"""

import math

import numpy as np

try:
    from . import jsmath as J
    from . import simcore as S
except ImportError:                     # TouchDesigner: sibling Text DATs
    J = op('vp_jsmath').module          # noqa: F821
    S = op('vp_simcore').module         # noqa: F821

f32 = J.f32
TN, PN = 720, 72


def sim(F, seed, budget, dots, P):
    rng = J.Mulberry32(seed)
    N = F.N
    TAU = math.pi * 2
    feat = S.body_features(F, rng, P)
    E = np.asarray(feat['E'], np.float64)
    pE = np.asarray(feat['pE'], np.float64)
    El = E.tolist()
    tot = 0.0
    for v in El:
        tot += v
    if not tot > 0:
        return
    cum = np.zeros(N + 1, np.float32)                       # growth clock 0..1 (Float32Array)
    c = 0.0
    for i in range(N):
        c = float(np.float32(c + El[i] / tot))
        cum[i + 1] = c
    cum = cum.astype(np.float64)
    lE = np.zeros(N + 1, np.float32)                        # loudness, smoothed over the voiced frames
    loud = np.asarray(F.loud, np.float32).astype(np.float64).tolist()
    l, lMean, lN = 0.5, 0.0, 0
    for i in range(N):
        if El[i] > 0:
            l += (loud[i] - l) * 0.05
            lMean += l
            lN += 1
        lE[i + 1] = l
    lE = lE.astype(np.float64)
    lMean = lMean / lN if lN else 0.5
    ridges = []                                             # growth lines: syllables (fine) and pauses (stronger)
    onset = F.onset.tolist()
    last, done = -1, True
    for i in range(N):
        if El[i] > 0:
            if onset[i]:
                ridges.append((float(cum[i]), 0.03))
            last, done = i, False
        elif not done and i - last > 12:
            ridges.append((float(cum[i]), 0.09))
            done = True

    # 1. the tube as a grid: TN steps along the growth x PN around the cross-section (camera space)
    W = P['shExpand'] * (0.85 + 0.3 * rng())
    turns = P['shTurns']
    ka = (1 - P['shOpen']) / (1 + P['shOpen'])
    th0 = rng() * TAU + P['shRot'] * math.pi / 180
    tilt = J.clamp(P['shTilt'] + (rng() - 0.5) * 16, 0, 89) * math.pi / 180
    cT, sT = math.cos(tilt), math.sin(tilt)
    harm = []
    for h in (2, 3, 5):
        amp = (0.5 + rng()) / math.sqrt(h)
        ph = rng() * TAU
        harm.append((h, amp, ph, (rng() - 0.5) * 2))

    u = np.arange(TN) / (TN - 1)
    th = TAU * turns * u
    g = W ** (th / TAU)
    lo = np.searchsorted(cum[:N], u, side='right') - 1     # web: binary search, last m with cum[m] <= u
    lo = np.clip(lo, 0, N - 1)
    d = cum[lo + 1] - cum[lo]
    fi = lo + np.where(d > 0, np.clip((u - cum[lo]) / np.where(d > 0, d, 1), 0, 1), 0.0)

    def at(arr, fi):
        i = np.floor(fi).astype(np.int64)
        f = fi - i
        return arr[i] + f * (arr[np.minimum(N, i + 1)] - arr[i])
    T = f32(fi / N)
    a0 = ka * g * (1 + 0.5 * P['weight'] * (at(lE, fi) - lMean))
    zc = P['shTravel'] * g + at(pE, fi) * P['pitchAmp'] * 0.6 * ka * g
    rib = np.zeros(TN)
    for r, w in ridges:
        dd = (u - r) / 0.007
        rib = rib + np.where((dd > -4) & (dd < 4), w * P['shRibs'] * np.exp(-dd * dd), 0.0)
    ca, sa = np.cos(th + th0), np.sin(th + th0)
    CX = g * ca
    CY = g * sa * cT - zc * sT
    CZ = g * sa * sT + zc * cT
    ph = np.arange(PN + 1) / PN * TAU
    s = np.broadcast_to(1 + rib[:, None], (TN, PN + 1))
    for h, amp, hp, hw in harm:
        s = s + 0.1 * P['chaos'] * amp * np.cos(h * ph[None, :] + hp + hw * TAU * u[:, None])
    a = a0[:, None] * s
    rr = g[:, None] + a * np.cos(ph)[None, :]
    z = zc[:, None] + a * np.sin(ph)[None, :]
    x = rr * ca[:, None]
    y = rr * sa[:, None]
    X, Y, Z = x, y * cT - z * sT, y * sT + z * cT             # tilt the camera around the x axis
    S.render3d(F, rng, [S.Mesh(TN, PN, X, Y, Z, T, CX, CY, CZ)], budget, dots,
               {'persp': 0, 'light': P['shLight'], 'ao': P['shAO'], 'margin': 0.1, 'growth': P['growth'],
                'floor': 0.03, 'gamma': 2, 'soft': 0}, P)
