"""Numpy rasteriser for the poster: anti-aliased filled squares composited source-over (like canvas fillRect), text
glyph compositing, PNG writing. No `td` imports.

Image = float32 RGB (H, W, 3), values 0..255, row 0 at the top. Squares of one colour + alpha are composited in one go:
for a batch of same-coloured squares source-over is order independent, result = bg * prod(1 - a * coverage) +
colour * (1 - prod(...)), so the per-pixel product is summed in log space with bincount.
"""

import struct
import zlib

import numpy as np

CHUNK = 250_000


def hex_rgb(h):
    h = h.strip().lstrip('#')
    if len(h) == 3:
        h = ''.join(c * 2 for c in h)
    return np.array([int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)], np.float32)


class Canvas:
    """RGB image (H, W, 3) float32 0..255, top row first. transparent=True adds a coverage channel A (H, W) and keeps
    RGB premultiplied, for a layer that is composited over a background later (the web's p5 layer)."""

    def __init__(self, W, H, bg=None, transparent=False):
        self.W, self.H = int(W), int(H)
        self.img = np.zeros((self.H, self.W, 3), np.float32)
        self.A = np.zeros((self.H, self.W), np.float32) if transparent else None
        if bg is not None:
            self.fill(bg)

    def fill(self, colour):
        self.img[:] = hex_rgb(colour) if isinstance(colour, str) else colour

    def clear(self):
        self.img[:] = 0
        if self.A is not None:
            self.A[:] = 0

    def fade(self, keep):
        """destination-out with alpha (1 - keep): the layer keeps `keep` of its coverage."""
        self.img *= np.float32(keep)
        if self.A is not None:
            self.A *= np.float32(keep)

    # -- squares
    def _entries(self, x0, y0, s, al, tag=None):
        """Pixel indices + log(1 - alpha * coverage) of every square (top-left x0, y0, side s), unsorted.
        With tag (one value per square): also the tag of every entry's square."""
        W, H = self.W, self.H
        x0 = np.asarray(x0, np.float64).ravel()
        y0 = np.asarray(y0, np.float64).ravel()
        s = np.broadcast_to(np.asarray(s, np.float64), x0.shape).ravel()
        al = np.broadcast_to(np.asarray(al, np.float64), x0.shape).ravel()
        vis = (x0 + s > 0) & (y0 + s > 0) & (x0 < W) & (y0 < H) & (s > 0) & (al > 0)
        tg = None if tag is None else np.asarray(tag).ravel()
        if not vis.all():
            x0, y0, s, al = x0[vis], y0[vis], s[vis], al[vis]
            tg = None if tg is None else tg[vis]
        qs, vs, ts = [], [], []
        out = (qs, vs) if tag is None else (qs, vs, ts)
        if not x0.size:
            return out
        K = (np.ceil(s) + 1).astype(np.int64)
        big = K > 24
        for i in np.flatnonzero(big):
            q, v = self._big_square(x0[i], y0[i], s[i], al[i])
            qs.append(q)
            vs.append(v)
            if tg is not None:
                ts.append(np.full(q.size, tg[i]))
        if big.any():
            keep = ~big
            x0, y0, s, al, K = x0[keep], y0[keep], s[keep], al[keep], K[keep]
            tg = None if tg is None else tg[keep]
        for k in np.unique(K):
            k = int(k)
            m = K == k
            xs, ys, ss, aa = x0[m], y0[m], s[m], al[m]
            tt = None if tg is None else tg[m]
            step = max(1, CHUNK // (k * k))
            for c0 in range(0, xs.size, step):
                sl = slice(c0, c0 + step)
                r = self._squares(xs[sl], ys[sl], ss[sl], aa[sl], k, None if tt is None else tt[sl])
                qs.append(r[0])
                vs.append(r[1])
                if tt is not None:
                    ts.append(r[2])
        return out

    def _squares(self, x0, y0, s, al, K, tag=None):
        W, H = self.W, self.H
        x1, y1 = x0 + s, y0 + s
        off = np.arange(K)
        px = np.floor(x0)[:, None] + off[None, :]                # pixel columns (n, K)
        py = np.floor(y0)[:, None] + off[None, :]
        cx = np.clip(np.minimum(px + 1, x1[:, None]) - np.maximum(px, x0[:, None]), 0, 1)
        cy = np.clip(np.minimum(py + 1, y1[:, None]) - np.maximum(py, y0[:, None]), 0, 1)
        cx[(px < 0) | (px >= W)] = 0
        cy[(py < 0) | (py >= H)] = 0
        a = al[:, None, None] * (cy[:, :, None] * cx[:, None, :])    # (n, Ky, Kx)
        ok = a > 0
        q = (np.clip(py, 0, H - 1).astype(np.int64)[:, :, None] * W + np.clip(px, 0, W - 1).astype(np.int64)[:, None, :])
        if tag is not None:
            return q[ok], np.log(np.maximum(1.0 - a[ok], 1e-30)), np.broadcast_to(tag[:, None, None], ok.shape)[ok]
        return q[ok], np.log(np.maximum(1.0 - a[ok], 1e-30))

    def _big_square(self, x0, y0, s, al):
        W, H = self.W, self.H
        ix0, iy0 = max(0, int(np.floor(x0))), max(0, int(np.floor(y0)))
        ix1, iy1 = min(W, int(np.ceil(x0 + s))), min(H, int(np.ceil(y0 + s)))
        if ix1 <= ix0 or iy1 <= iy0:
            return np.zeros(0, np.int64), np.zeros(0)
        px = np.arange(ix0, ix1)
        py = np.arange(iy0, iy1)
        cx = np.clip(np.minimum(px + 1, x0 + s) - np.maximum(px, x0), 0, 1)
        cy = np.clip(np.minimum(py + 1, y0 + s) - np.maximum(py, y0), 0, 1)
        a = al * cy[:, None] * cx[None, :]
        q = py[:, None] * W + px[None, :]
        return q.ravel(), np.log(np.maximum(1.0 - a, 1e-30)).ravel()

    def transmittance(self, x0, y0, s, alpha):
        """(pixel indices, prod(1 - alpha * coverage)) of a batch of squares: sparse for small batches."""
        qs, vs = self._entries(x0, y0, s, alpha)
        if not qs:
            return np.zeros(0, np.int64), np.zeros(0)
        q = np.concatenate(qs)
        v = np.concatenate(vs)
        n = self.W * self.H
        if q.size > n // 6:
            logT = np.bincount(q, weights=v, minlength=n)
            idx = np.flatnonzero(logT)
            return idx, np.exp(logT[idx])
        uq, inv = np.unique(q, return_inverse=True)
        return uq, np.exp(np.bincount(inv.ravel(), weights=v))

    def squares(self, x0, y0, s, colour, alpha):
        """Composite same-coloured squares (top-left x0, y0, side s in pixels) with alpha, source-over."""
        q, T = self.transmittance(x0, y0, s, alpha)
        if not q.size:
            return
        col = hex_rgb(colour) if isinstance(colour, str) else np.asarray(colour, np.float32)
        T = T.astype(np.float32)[:, None]
        flat = self.img.reshape(-1, 3)
        flat[q] = flat[q] * T + col[None, :] * (1 - T)
        if self.A is not None:
            Af = self.A.reshape(-1)
            Af[q] = Af[q] * T[:, 0] + (1 - T[:, 0])

    def squares_rgb(self, x0, y0, s, colours, alpha):
        """Squares with a colour each (colours (n, 3) 0..255), one batch. Where squares of different colours overlap
        the colours are mixed by their coverage (order independent); a single colour gives exactly squares()."""
        x0 = np.asarray(x0, np.float64).ravel()
        if not x0.size:
            return
        n = x0.size
        al = np.broadcast_to(np.asarray(alpha, np.float64), (n,))
        qs, vs, ts = self._entries(x0, y0, s, al, tag=np.arange(n))
        if not qs:
            return
        q, lv, own = np.concatenate(qs), np.concatenate(vs), np.concatenate(ts)
        a = 1 - np.exp(lv)                                                          # alpha * coverage per entry
        cols = np.asarray(colours, np.float64).reshape(-1, 3)[own]
        uq, inv = np.unique(q, return_inverse=True)
        inv = inv.ravel()
        T = np.exp(np.bincount(inv, weights=lv))
        sa = np.maximum(np.bincount(inv, weights=a), 1e-12)
        mix = np.stack([np.bincount(inv, weights=a * cols[:, c]) / sa for c in range(3)], axis=1)
        flat = self.img.reshape(-1, 3)
        Tf = T.astype(np.float32)[:, None]
        flat[uq] = flat[uq] * Tf + mix.astype(np.float32) * (1 - Tf)
        if self.A is not None:
            Af = self.A.reshape(-1)
            Af[uq] = Af[uq] * Tf[:, 0] + (1 - Tf[:, 0])

    def over(self, bg):
        """This (transparent) layer composited over a background colour -> new opaque Canvas."""
        out = Canvas(self.W, self.H)
        b = hex_rgb(bg) if isinstance(bg, str) else np.asarray(bg, np.float32)
        out.img[:] = self.img + b[None, None, :] * (1 - self.A)[:, :, None]
        return out

    def rect(self, x, y, w, h, colour, alpha=1.0):
        """fillRect with anti-aliased edges (any size)."""
        W, H = self.W, self.H
        ix0, iy0 = max(0, int(np.floor(x))), max(0, int(np.floor(y)))
        ix1, iy1 = min(W, int(np.ceil(x + w))), min(H, int(np.ceil(y + h)))
        if ix1 <= ix0 or iy1 <= iy0:
            return
        px = np.arange(ix0, ix1)
        py = np.arange(iy0, iy1)
        cx = np.clip(np.minimum(px + 1, x + w) - np.maximum(px, x), 0, 1)
        cy = np.clip(np.minimum(py + 1, y + h) - np.maximum(py, y), 0, 1)
        self._blend(iy0, iy1, ix0, ix1, (alpha * cy[:, None] * cx[None, :]).astype(np.float32), colour)

    def blit_mask(self, mask, x, y, colour, alpha=1.0):
        """Composite a coverage mask (h, w floats 0..1) with its top-left at integer pixel (x, y)."""
        h, w = mask.shape
        x, y = int(round(x)), int(round(y))
        sx0, sy0 = max(0, -x), max(0, -y)
        dx0, dy0 = max(0, x), max(0, y)
        dx1, dy1 = min(self.W, x + w), min(self.H, y + h)
        if dx1 <= dx0 or dy1 <= dy0:
            return
        m = mask[sy0:sy0 + dy1 - dy0, sx0:sx0 + dx1 - dx0]
        self._blend(dy0, dy1, dx0, dx1, (m * alpha).astype(np.float32), colour)

    def _blend(self, y0, y1, x0, x1, a, colour):
        col = hex_rgb(colour) if isinstance(colour, str) else np.asarray(colour, np.float32)
        reg = self.img[y0:y1, x0:x1]
        reg *= (1 - a)[:, :, None]
        reg += col[None, None, :] * a[:, :, None]
        if self.A is not None:
            ra = self.A[y0:y1, x0:x1]
            ra *= 1 - a
            ra += a

    def rgba_u8(self, flip=False):
        """uint8 RGBA (straight alpha for a transparent layer), row 0 = top (or bottom with flip, for TD)."""
        out = np.empty((self.H, self.W, 4), np.uint8)
        if self.A is None:
            out[..., :3] = np.clip(self.img + 0.5, 0, 255)
            out[..., 3] = 255
        else:
            out[..., :3] = np.clip(self.img + 0.5, 0, 255)          # premultiplied (TD's Over TOP expects it)
            out[..., 3] = np.clip(self.A * 255 + 0.5, 0, 255)
        return np.ascontiguousarray(out[::-1]) if flip else out


def png_bytes(rgba):
    """Minimal PNG encoder (RGBA uint8, top row first)."""
    h, w = rgba.shape[:2]
    if rgba.shape[2] == 3:
        rgba = np.concatenate([rgba, np.full((h, w, 1), 255, np.uint8)], axis=2)
    raw = np.zeros((h, w * 4 + 1), np.uint8)
    raw[:, 1:] = rgba.reshape(h, w * 4)

    def chunk(tag, data):
        c = struct.pack('>I', len(data)) + tag + data
        return c + struct.pack('>I', zlib.crc32(tag + data) & 0xFFFFFFFF)

    ihdr = struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)
    return b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', ihdr) + chunk(b'IDAT', zlib.compress(raw.tobytes(), 6)) + \
        chunk(b'IEND', b'')


def png_dpi_chunk(dpi):
    ppm = int(round(dpi / 0.0254))
    data = struct.pack('>IIB', ppm, ppm, 1)
    return struct.pack('>I', len(data)) + b'pHYs' + data + struct.pack('>I', zlib.crc32(b'pHYs' + data) & 0xFFFFFFFF)


def write_png(path, rgba, dpi=None):
    b = png_bytes(rgba)
    if dpi:
        b = b[:33] + png_dpi_chunk(dpi) + b[33:]          # pHYs right after IHDR
    with open(path, 'wb') as fh:
        fh.write(b)

