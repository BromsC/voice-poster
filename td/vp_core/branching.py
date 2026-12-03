"""Organism BRANCHING (web simGrowth): walkers that grow, steer with the melody, split on syllables, start new
colonies after pauses and avoid each other; the spectrum is laid across each branch. Same random numbers in the same
order as the web (identical dots).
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
PI = math.pi


def sim(F, seed, budget, dots, P):
    rng = J.Mulberry32(seed)
    N = F.N
    occ = S.Occ()
    M = 0.06
    stepBase = P['growth'] * 2.6 / N
    nid = [0]

    def spawn(pos, a, w):
        d = -1 if rng() < 0.5 else 1
        k = nid[0]
        nid[0] += 1
        return {'x': pos[0], 'y': pos[1], 'a': a, 'w': w, 'dir': d, 'id': k}

    walkers = []
    s = 0
    while s < P['seeds']:
        pos = occ.emptiest(rng)
        walkers.append(spawn(pos, rng() * PI * 2, 1))
        s += 1
    silent = F.silent.tolist()
    onset = F.onset.tolist()
    loudA = F.loud.astype(np.float64).tolist()
    pN = F.pitchN.astype(np.float64).tolist()
    scatter, branch, maxB = P['scatter'], P['branch'], int(P['maxBranches'])
    pa, ch, av, wt = P['pitchAmp'], P['chaos'], P['avoid'], P['weight']
    stamps = []
    silentRun = 0
    for i in range(1, N):
        if silent[i]:
            silentRun += 1
            continue
        if silentRun >= 12 and rng() < scatter:              # pause -> prune and start a new colony
            walkers = sorted(walkers, key=lambda w: -w['w'])[:max(1, math.ceil(len(walkers) / 2))]
            pos = occ.emptiest(rng)
            a = rng() * PI * 2
            walkers.append(spawn(pos, a, 0.9 + rng() * 0.3))
        silentRun = 0
        if onset[i] and rng() < branch:                       # syllable -> branch
            p = walkers[math.floor(rng() * len(walkers))]
            sg = -1 if rng() < 0.5 else 1
            a = p['a'] + sg * (0.5 + rng() * 0.9)
            w = p['w'] * (0.7 + rng() * 0.15)
            walkers.append(spawn([p['x'], p['y']], a, w))
            if len(walkers) > maxB:
                walkers = sorted(walkers, key=lambda w: -w['w'])[:maxB]
        loud = loudA[i]
        dp = pN[i] - pN[i - 1]
        for w in walkers:
            turn = dp * pa * 3 * w['dir'] + (J.vnoise(i * 0.035 + w['id'] * 7.3, seed) - 0.5) * ch * 0.45
            look = 0.035
            l = occ.at(w['x'] + math.cos(w['a'] - 0.6) * look, w['y'] + math.sin(w['a'] - 0.6) * look)
            r = occ.at(w['x'] + math.cos(w['a'] + 0.6) * look, w['y'] + math.sin(w['a'] + 0.6) * look)
            turn += J.clamp((l - r) * 0.06 * av, -0.3, 0.3)
            if w['x'] < M or w['x'] > 1 - M or w['y'] < M or w['y'] > AR - M:      # soft walls
                turn += J.ang_diff(math.atan2(AR / 2 - w['y'], 0.5 - w['x']), w['a']) * 0.12
            w['a'] += turn
            step = stepBase * (0.25 + loud * 1.5) * (0.5 + 0.5 * w['w'])
            w['x'] = J.clamp(w['x'] + math.cos(w['a']) * step, 0.01, 0.99)
            w['y'] = J.clamp(w['y'] + math.sin(w['a']) * step, 0.01, AR - 0.01)
            hw = (0.003 + loud * 0.03 * wt) * w['w']
            stamps.append((i, w['x'], w['y'], w['a'], hw, step))
            occ.add(w['x'], w['y'], hw * 30)
    if not stamps:
        return

    # phase 2: the spectrum laid across each branch
    E = S.energy_all(F, P['contrast'])
    esum = np.cumsum(E, axis=1)[:, -1].tolist()
    total = 0.0
    for st in stamps:
        total += esum[st[0]] * st[4] * st[5]
    K = budget / total if total > 0 else 0
    A = np.array(stamps)
    fi = A[:, 0].astype(np.int64)
    hwA, stepA = A[:, 4], A[:, 5]
    Eb = E[fi]
    q, U = S.count_walk(rng, K * Eb * hwA[:, None] * stepA[:, None], 5)
    si, b = q // BANDS, q % BANDS
    e = Eb.ravel()[q]
    hw, step = hwA[si], stepA[si]
    j = np.asarray(F.flat, np.float32).astype(np.float64)[fi[si]] * P['rough']
    across = ((b + U[:, 0]) / BANDS * 2 - 1) * hw + (U[:, 1] - 0.5) * j * hw * 1.2
    along = -U[:, 2] * step + (U[:, 3] - 0.5) * j * hw * 0.5
    a = A[si, 3]
    tx, ty = np.cos(a), np.sin(a)
    x = A[si, 1] + tx * along - ty * across
    y = A[si, 2] + ty * along + tx * across
    dots.push_arrays(x, y, 0.0011 * P['dot'] * (0.5 + U[:, 4]), fi[si] / N, e)
