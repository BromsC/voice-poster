"""Shared pieces of the organisms (web: makeDots, pushDot, energy, makeOcc, render3D).

Dots: every organism outputs grain dots [x, y, size, t] (x in 0..1 of the poster width, y in 0..sqrt(2), size in
poster widths, t = time 0..1 in the clip) sorted into 6 grey levels by their "energy" e (Grey depth setting).
"""

import math

import numpy as np

try:
    from . import jsmath as J
except ImportError:                     # TouchDesigner: sibling Text DAT
    J = op('vp_jsmath').module          # noqa: F821

AR = J.AR
ALPHA = J.ALPHA
NL = len(ALPHA)
BANDS = 48


class DotSink:
    """makeDots() + pushDot(): 6 buckets of [x, y, size, t] rows, insertion order kept."""

    def __init__(self, depth):
        self.depth = float(depth)
        self.chunks = [[] for _ in range(NL)]
        self.pend = [[] for _ in range(NL)]

    def level(self, e):
        a = 1 - self.depth * (1 - e)
        return min(NL - 1, max(0, math.floor((a - 0.2) / 0.8 * NL)))

    def push(self, x, y, s, t, e):
        """One dot (python floats)."""
        a = 1 - self.depth * (1 - e)
        L = min(NL - 1, max(0, math.floor((a - 0.2) / 0.8 * NL)))
        self.pend[L].append((x, y, s, t))

    def push_arrays(self, x, y, s, t, e):
        """Many dots at once (arrays, or scalars broadcast), in array order."""
        x = np.asarray(x, dtype=np.float64)
        n = x.size
        if not n:
            return
        y, s, t, e = [np.broadcast_to(np.asarray(v, dtype=np.float64), x.shape).ravel() for v in (y, s, t, e)]
        x = x.ravel()
        a = 1 - self.depth * (1 - e)
        L = np.clip(np.floor((a - 0.2) / 0.8 * NL), 0, NL - 1).astype(np.int64)
        rows = np.stack([x, y, s, t], axis=1)
        for k in range(NL):
            m = L == k
            if m.any():
                self._flush(k)
                self.chunks[k].append(rows[m])

    def push_level(self, L, rows):
        """Rows (n, 4) straight into bucket L."""
        if len(rows):
            self._flush(L)
            self.chunks[L].append(np.asarray(rows, dtype=np.float64).reshape(-1, 4))

    def _flush(self, k):
        if self.pend[k]:
            self.chunks[k].append(np.array(self.pend[k], dtype=np.float64).reshape(-1, 4))
            self.pend[k] = []

    def result(self):
        out = []
        for k in range(NL):
            self._flush(k)
            out.append(np.concatenate(self.chunks[k]) if self.chunks[k] else np.zeros((0, 4)))
        return out

    def count(self):
        return sum(sum(len(c) for c in ch) + len(p) for ch, p in zip(self.chunks, self.pend))


def energy_all(F, contrast):
    """energy(F, i, b) = spec ** contrast for every frame and band, (N, 48) float64."""
    key = ('energy', contrast)
    E = F.cache.get(key)
    if E is None:
        E = F.cache[key] = np.power(F.spec.astype(np.float64), contrast)
    return E


def count_walk(rng, c, per=5):
    """The web's grain loop `n = floor(c) + (rng() < c % 1); while (n--) { ...per rng() calls... }` for every c in
    order, with the same random numbers. Returns (index of c per grain, (grains, per) values); advances rng."""
    c = np.asarray(c, np.float64).ravel()
    if not c.size:
        return np.zeros(0, np.int64), np.zeros((0, per))
    fl = np.floor(c)
    fr = (c - fl).tolist()                       # = c % 1 (exact for c >= 0)
    fl = fl.astype(np.int64)
    need = c.size + per * (int(fl.sum()) + c.size)
    vals = rng.peek_at(np.arange(1, need + 1, dtype=np.uint64))
    vl = vals.tolist() if need < 4_000_000 else vals
    ns, starts = [0] * c.size, [0] * c.size
    p = 0
    for q, f in enumerate(fl.tolist()):
        n = f + (1 if vl[p] < fr[q] else 0)
        ns[q] = n
        starts[q] = p + 1
        p += 1 + per * n
    rng.skip(p)
    ns = np.array(ns, np.int64)
    qi = np.repeat(np.arange(c.size), ns)
    k = np.arange(qi.size) - np.repeat(np.cumsum(ns) - ns, ns)
    base = np.array(starts, np.int64)[qi] + per * k
    return qi, vals[base[:, None] + np.arange(per)[None, :]]


class Occ:
    """makeOcc(G): coarse occupancy grid so an organism can feel where it already grew."""

    def __init__(self, G=56):
        self.G = G
        self.GH = J.js_round(G * AR)
        self.g = np.zeros(G * self.GH, np.float32)

    def at(self, x, y):
        gx, gy = math.floor(x * self.G), math.floor(y / AR * self.GH)
        if gx < 0 or gy < 0 or gx >= self.G or gy >= self.GH:
            return 3.0
        return float(self.g[gy * self.G + gx])

    def add(self, x, y, v):
        gx, gy = math.floor(x * self.G), math.floor(y / AR * self.GH)
        if 0 <= gx < self.G and 0 <= gy < self.GH:
            q = gy * self.G + gx
            self.g[q] = np.float32(float(self.g[q]) + v)

    def decay(self, f):
        self.g *= np.float32(f)

    def emptiest(self, rng, tries=40):
        best, bv = None, 1e9
        G = self.G
        for _ in range(tries):
            x = 0.12 + rng() * 0.76
            y = 0.15 + rng() * (AR - 0.3)
            v = 0.0
            for dx in range(-2, 3):
                for dy in range(-2, 3):
                    v += self.at(x + dx / G, y + dy / G)
            if v < bv:
                bv, best = v, [x, y]
        return best


# ------------------------------------------------------------------------------------------------ 3D stipple renderer

class Mesh:
    """rows x (cols + 1) vertices in camera space (x right, y down, z toward the viewer; the last column repeats the
    first). T: time 0..1 per row. CX, CY, CZ: a point inside the surface per row (orients the normals)."""

    def __init__(self, rows, cols, X, Y, Z, T, CX, CY, CZ):
        self.rows, self.cols = rows, cols
        f = lambda a: np.asarray(a, np.float32).astype(np.float64)
        self.X = f(X).reshape(rows, cols + 1)
        self.Y = f(Y).reshape(rows, cols + 1)
        self.Z = f(Z).reshape(rows, cols + 1)
        self.T = f(T).ravel()
        self.CX, self.CY, self.CZ = f(CX).ravel(), f(CY).ravel(), f(CZ).ravel()


ZW = 500
ZH = J.js_round(ZW * AR)
STIPPLE_SALT = 0            # tests: != 0 draws an independent stipple (to measure the grain's own noise)


def _normals(m):
    rows, cols = m.rows, m.cols
    X, Y, Z = m.X, m.Y, m.Z
    i = np.arange(rows)
    ia, ib = np.maximum(0, i - 1), np.minimum(rows - 1, i + 1)
    j = np.arange(cols + 1)
    ja = np.where(j == 0, cols - 1, j - 1)
    jb = np.where(j == cols, 1, j + 1)
    ax, ay, az = X[ib] - X[ia], Y[ib] - Y[ia], Z[ib] - Z[ia]
    bx, by, bz = X[:, jb] - X[:, ja], Y[:, jb] - Y[:, ja], Z[:, jb] - Z[:, ja]
    nx = ay * bz - az * by
    ny = az * bx - ax * bz
    nz = ax * by - ay * bx
    ln = J.js_hypot(nx, ny, nz)
    ok = ln != 0
    sl = np.where(ok, ln, 1.0)
    nx, ny, nz = nx / sl, ny / sl, nz / sl
    flip = nx * (X - m.CX[:, None]) + ny * (Y - m.CY[:, None]) + nz * (Z - m.CZ[:, None]) < 0
    nx, ny, nz = np.where(flip, -nx, nx), np.where(flip, -ny, ny), np.where(flip, -nz, nz)
    NX, NY, NZ = [J.f32(np.where(ok, a, 0.0)) for a in (nx, ny, nz)]
    for r, nb in ((0, 1), (rows - 1, rows - 2)):
        if rows < 2:
            continue
        if (NX[r] != 0).any() or (NY[r] != 0).any() or (NZ[r] != 0).any():
            continue
        sx = sy = sz = 0.0
        for c in range(cols):
            sx += NX[nb, c]
            sy += NY[nb, c]
            sz += NZ[nb, c]
        ln = J.js_hypot(sx, sy, sz) or 1
        NX[r], NY[r], NZ[r] = J.f32(sx / ln), J.f32(sy / ln), J.f32(sz / ln)
    m.NX, m.NY, m.NZ = NX, NY, NZ


def _project(meshes, opt):
    x0 = y0 = 1e9
    x1 = y1 = -1e9
    persp = opt['persp']
    for m in meshes:
        if persp > 0:
            k = persp / np.maximum(persp * 0.05, persp - m.Z)
        else:
            k = 1.0
        m.SX, m.SY, m.SZ = J.f32(m.X * k), J.f32(m.Y * k), J.f32(m.Z * k)
        x0, x1 = min(x0, float(m.SX.min())), max(x1, float(m.SX.max()))
        y0, y1 = min(y0, float(m.SY.min())), max(y1, float(m.SY.max()))
    M = opt['margin']
    sc = min((1 - 2 * M) / ((x1 - x0) or 1), (AR - 2 * M) / ((y1 - y0) or 1)) * opt['growth']
    ox = 0.5 - (x0 + x1) / 2 * sc
    oy = AR / 2 - (y0 + y1) / 2 * sc
    for m in meshes:
        m.SX = J.f32(ox + m.SX * sc)
        m.SY = J.f32(oy + m.SY * sc)
        m.SZ = J.f32(m.SZ * sc)


def depth_buffer(meshes):
    """Nearest-surface depth on a 500 x 707 grid (float32), -1e9 where empty."""
    zb = np.full(ZW * ZH, -1e9)
    for m in meshes:
        rows, cols = m.rows, m.cols
        PW = cols + 1
        X, Y, Z = m.SX.ravel(), m.SY.ravel(), m.SZ.ravel()
        v = (np.arange(rows - 1)[:, None] * PW + np.arange(cols)[None, :]).ravel()
        A = np.concatenate([v, v + 1])
        B = np.concatenate([v + PW, v + PW])
        C = np.concatenate([v + 1, v + PW + 1])
        _raster_tris(zb, X, Y, Z, A, B, C)
    return zb.astype(np.float32)


def _raster_tris(zb, X, Y, Z, A, B, C):
    ax, ay = X[A] * ZW, Y[A] / AR * ZH
    bx, by = X[B] * ZW, Y[B] / AR * ZH
    cx, cy = X[C] * ZW, Y[C] / AR * ZH
    ar = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
    gx0 = np.maximum(0, np.floor(np.minimum(np.minimum(ax, bx), cx))).astype(np.int64)
    gx1 = np.minimum(ZW - 1, np.ceil(np.maximum(np.maximum(ax, bx), cx))).astype(np.int64)
    gy0 = np.maximum(0, np.floor(np.minimum(np.minimum(ay, by), cy))).astype(np.int64)
    gy1 = np.minimum(ZH - 1, np.ceil(np.maximum(np.maximum(ay, by), cy))).astype(np.int64)
    ok = (np.abs(ar) >= 1e-9) & (gx1 >= gx0) & (gy1 >= gy0)
    if not ok.any():
        return
    sel = np.flatnonzero(ok)
    bw = (gx1 - gx0 + 1)[sel]
    bh = (gy1 - gy0 + 1)[sel]
    key = bw * 4096 + bh
    order = np.argsort(key, kind='stable')
    ks = key[order]
    cuts = np.flatnonzero(np.diff(ks)) + 1
    for grp in np.split(order, cuts):
        t = sel[grp]
        w, h = int(bw[grp[0]]), int(bh[grp[0]])
        if w * h * t.size > 4_000_000:
            for part in np.array_split(t, int(w * h * t.size // 2_000_000) + 1):
                _tri_group(zb, part, w, h, ax, ay, bx, by, cx, cy, ar, gx0, gy0, Z, A, B, C)
        else:
            _tri_group(zb, t, w, h, ax, ay, bx, by, cx, cy, ar, gx0, gy0, Z, A, B, C)


def _tri_group(zb, t, w, h, ax, ay, bx, by, cx, cy, ar, gx0, gy0, Z, A, B, C):
    gx = gx0[t][:, None, None] + np.arange(w)[None, None, :]
    gy = gy0[t][:, None, None] + np.arange(h)[None, :, None]
    px, py = gx + 0.5, gy + 0.5
    Ax, Ay, Bx, By, Cx, Cy, R = [a[t][:, None, None] for a in (ax, ay, bx, by, cx, cy, ar)]
    w0 = ((Bx - px) * (Cy - py) - (By - py) * (Cx - px)) / R
    w1 = ((Cx - px) * (Ay - py) - (Cy - py) * (Ax - px)) / R
    w2 = 1 - w0 - w1
    inside = (w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6) & (gx < ZW) & (gy < ZH)
    if not inside.any():
        return
    z = w0 * Z[A[t]][:, None, None] + w1 * Z[B[t]][:, None, None] + w2 * Z[C[t]][:, None, None]
    q = (gy * ZW + gx)[inside]
    np.maximum.at(zb, q, z[inside])


def blur_depth(zb):
    """The web's two box-blur passes (radius 8) over the depth buffer, same running sums (float32 storage)."""
    zb = zb.reshape(ZH, ZW)
    valid = zb > -1e8
    zmin = float(zb[valid].min()) if valid.any() else 1e9
    zbl = np.where(valid, zb, np.float32(zmin)).astype(np.float32).astype(np.float64)
    r = 8
    for _ in range(2):
        tmp = np.zeros((ZH, ZW))
        s = np.zeros(ZH)
        n = 0
        for x in range(-r, ZW + r):
            if x + r < ZW:
                s = s + zbl[:, x + r]
                n += 1
            if x - r - 1 >= 0:
                s = s - zbl[:, x - r - 1]
                n -= 1
            if 0 <= x < ZW:
                tmp[:, x] = s / n
        tmp = J.f32(tmp)
        out = np.zeros((ZH, ZW))
        s = np.zeros(ZW)
        n = 0
        for y in range(-r, ZH + r):
            if y + r < ZH:
                s = s + tmp[y + r]
                n += 1
            if y - r - 1 >= 0:
                s = s - tmp[y - r - 1]
                n -= 1
            if 0 <= y < ZH:
                out[y] = s / n
        zbl = J.f32(out)
    return zbl


def _cell_area(m):
    X, Y, Z = m.SX, m.SY, m.SZ
    ax, ay, az = X[1:, :-1] - X[:-1, :-1], Y[1:, :-1] - Y[:-1, :-1], Z[1:, :-1] - Z[:-1, :-1]
    bx, by, bz = X[:-1, 1:] - X[:-1, :-1], Y[:-1, 1:] - Y[:-1, :-1], Z[:-1, 1:] - Z[:-1, :-1]
    return J.js_hypot(ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx)      # (rows-1, cols)


def render3d(F, rng, meshes, budget, dots, opt, P):
    """render3D(): normals, perspective + fit to the sheet, depth buffer, crevice shadow, lit stipple.

    The mesh, depth buffer and shading are the web's to the bit. The stipple itself is drawn with numpy in one go,
    with the same per-cell statistics (count, acceptance, positions, sizes) but its own random numbers, so the grain
    pattern differs dot by dot from the browser while the image matches (td/tests/RESULTS.md)."""
    for m in meshes:
        _normals(m)
    _project(meshes, opt)
    zb = depth_buffer(meshes)
    zbl = blur_depth(zb)
    zb2 = zb.reshape(ZH, ZW).astype(np.float64)
    lx, ly, lz = -0.5, -0.6, 0.62
    ln = J.js_hypot(lx, ly, lz)
    lx, ly, lz = lx / ln, ly / ln, lz / ln
    Lc, eps, aoS = opt['light'], 0.006, 0.025
    flat = J.smooth(F.flat, 5).astype(np.float64)
    base = opt.get('floor', 0.03)
    gam = opt.get('gamma', 2)
    soft = (opt.get('soft') or 0) * 0.004
    areas = [_cell_area(m) for m in meshes]
    area = 0.0
    for a in areas:                       # sequential sum, row by row as the web loops
        for v in a.ravel():
            area += v
    dens = budget * 4.5 / (area or 1)
    ao = opt['ao']
    rough, dot = P['rough'], P['dot']
    if STIPPLE_SALT:
        rng = J.Mulberry32(rng.a ^ STIPPLE_SALT)
    N = F.N

    def acc(d):
        return base + (1 - base) * d ** gam

    for m, ca in zip(meshes, areas):
        X, Y, Z, NX, NY, NZ = m.SX, m.SY, m.SZ, m.NX, m.NY, m.NZ
        R, C = m.rows - 1, m.cols
        s00, s10, s01, s11 = (slice(0, R), slice(0, C)), (slice(1, R + 1), slice(0, C)), \
            (slice(0, R), slice(1, C + 1)), (slice(1, R + 1), slice(1, C + 1))
        nx = NX[s00] + NX[s10] + NX[s01] + NX[s11]
        ny = NY[s00] + NY[s10] + NY[s01] + NY[s11]
        nz = NZ[s00] + NZ[s10] + NZ[s01] + NZ[s11]
        nl = J.js_hypot(nx, ny, nz)
        nl = np.where(nl != 0, nl, 1.0)
        nx, ny, nz = nx / nl, ny / nl, nz / nl
        inner = nz < 0
        nx, ny, nz = np.where(inner, -nx, nx), np.where(inner, -ny, ny), np.where(inner, -nz, nz)
        lam = np.maximum(0, nx * lx + ny * ly + nz * lz) * np.where(inner, 0.45, 1.0)

        def ao_at(sl):
            gx = np.clip(np.floor(X[sl] * ZW), 0, ZW - 1).astype(np.int64)
            gy = np.clip(np.floor(Y[sl] / AR * ZH), 0, ZH - 1).astype(np.int64)
            return np.clip((zbl[gy, gx] - Z[sl]) / aoS, 0, 1) * ao

        a00, a10, a01, a11 = ao_at(s00), ao_at(s10), ao_at(s01), ao_at(s11)
        aMax = np.maximum(np.maximum(a00, a10), np.maximum(a01, a11))
        dark0 = (1 - Lc) * 0.5 + Lc * (1 - lam)
        accMax = acc(1 - (1 - dark0) * np.maximum(0, 1 - aMax))
        c = ca * dens * accMax
        # per cell: floor(c) + (rng() < c % 1)   (one random number per cell, in cell order)
        cf = c.ravel()
        k = np.floor(cf).astype(np.int64) + (rng.take(cf.size) < np.fmod(cf, 1.0))
        tot = int(k.sum())
        if not tot:
            continue
        cell = np.repeat(np.arange(cf.size), k)
        ci, cj = cell // C, cell % C
        rnd = rng.take(tot * 3).reshape(tot, 3)
        fu, fv, ra = rnd[:, 0], rnd[:, 1], rnd[:, 2]
        w00, w10, w01, w11 = (1 - fu) * (1 - fv), fu * (1 - fv), (1 - fu) * fv, fu * fv
        A00, A10, A01, A11 = a00[ci, cj], a10[ci, cj], a01[ci, cj], a11[ci, cj]
        d0 = dark0[ci, cj]
        dark = 1 - (1 - d0) * np.maximum(0, 1 - (A00 * w00 + A10 * w10 + A01 * w01 + A11 * w11))
        am = accMax[ci, cj]
        keep = ~((am > 0) & (ra * am > acc(dark)))
        V = lambda P_: (P_[ci, cj], P_[ci + 1, cj], P_[ci, cj + 1], P_[ci + 1, cj + 1])
        X00, X10, X01, X11 = V(X)
        Y00, Y10, Y01, Y11 = V(Y)
        x = X00 * w00 + X10 * w10 + X01 * w01 + X11 * w11
        y = Y00 * w00 + Y10 * w10 + Y01 * w01 + Y11 * w11
        gx = np.floor(x * ZW)
        gy = np.floor(y / AR * ZH)
        keep &= (gx >= 0) & (gy >= 0) & (gx < ZW) & (gy < ZH)
        Z00, Z10, Z01, Z11 = V(Z)
        z = Z00 * w00 + Z10 * w10 + Z01 * w01 + Z11 * w11
        gxi = np.clip(gx, 0, ZW - 1).astype(np.int64)
        gyi = np.clip(gy, 0, ZH - 1).astype(np.int64)
        keep &= ~(z < zb2[gyi, gxi] - eps)
        idx = np.flatnonzero(keep)
        n = idx.size
        if not n:
            continue
        r2 = rng.take(n * (9 if soft else 3)).reshape(n, -1)
        if soft:
            sj = (r2[:, 0] + r2[:, 1] + r2[:, 2] - 1.5) * soft
            sk = (r2[:, 3] + r2[:, 4] + r2[:, 5] - 1.5) * soft
            rj = r2[:, 6:]
        else:
            sj = sk = 0.0
            rj = r2
        T = m.T
        t0 = T[ci[idx]]
        t1 = T[ci[idx] + 1]
        fi = np.minimum(N - 1, np.floor(t0 * N)).astype(np.int64)
        jit = flat[fi] * rough * 0.003
        dots.push_arrays(x[idx] + (rj[:, 0] - 0.5) * jit + sj, y[idx] + (rj[:, 1] - 0.5) * jit + sk,
                         0.0011 * dot * (0.5 + rj[:, 2]), t0 + fu[idx] * (t1 - t0), 0.35 + 0.65 * dark[idx])


# ------------------------------------------------------------------------------------------------ bodyFeatures

def body_features(F, rng, P):
    """Per-frame energy (all bands summed) + pitch / brightness / flatness on an energy clock (Bodies, Fungus, Forms)."""
    N = F.N
    En = energy_all(F, P['contrast'])
    e = np.zeros(N)
    for b in range(BANDS):                   # summed band by band, in order (as the web)
        e = e + En[:, b]
    E = J.f32(np.where(F.silent == 0, e, 0.0))
    pos = E > 0
    eSum = 0.0
    for v in E[pos]:
        eSum += v
    eN = int(pos.sum())
    eMean = eSum / eN if eN else 1
    clk = np.zeros(N + 1, np.float32)
    pE = np.zeros(N + 1, np.float32)
    bE = np.zeros(N + 1, np.float32)
    fE = np.zeros(N + 1, np.float32)
    ons = []
    p = 0.0
    br = float(F.bright[0]) if N else 0.0
    fl = float(F.flat[0]) if N else 0.0
    pitch, bright, flat, onset = F.pitchN.tolist(), F.bright.tolist(), F.flat.tolist(), F.onset.tolist()
    El = E.tolist()
    ck = 0.0
    for i in range(N):
        step = El[i] / eMean
        a = min(1, 0.06 * step)
        if El[i] > 0:
            p += (pitch[i] - p) * a
            br += (bright[i] - br) * a
            fl += (flat[i] - fl) * a
            if onset[i]:
                ons.append((ck, -1 if rng() < 0.5 else 1))
        ck = float(np.float32(ck + step))
        clk[i + 1] = ck
        pE[i + 1] = p
        bE[i + 1] = br
        fE[i + 1] = fl
    clk64 = clk.astype(np.float64)
    s = np.zeros(N + 1)
    alive = np.ones(N + 1, bool)
    for c, a in ons:                          # in order, stopping at the first onset after the frame (web: break)
        d = (clk64 - c) / 25
        alive &= d > 0
        s = s + np.where(alive, a * np.where(d >= 1, 1.0, d * d * (3 - 2 * d)), 0.0)
    tw = J.f32(s * P['branch'] * 0.8)
    return {'E': E, 'clk': clk64, 'pE': pE.astype(np.float64), 'bE': bE.astype(np.float64),
            'fE': fE.astype(np.float64), 'tw': tw}
