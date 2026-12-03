"""Debug panel for the analysis, drawn with numpy into an RGBA uint8 image (no `td` imports).

Inside TouchDesigner a Script TOP copies the image every frame; in tests it is saved as PNG. Everything is drawn
from History (the last 6 s of 10 ms analysis frames), so no event is lost when TD drops a frame.

Layout (1280 x 720): meters on the left (level, LUFS, noise floor, SNR, voicing, pitch, web features, syllable
rate), VAD and onset indicators; on the right the pitch trail (log Hz, alpha = voicing, red ticks = onsets),
level / noise / VAD timeline, a 48-band spectrogram and the current 48 bands.
"""

import math
import struct
import zlib

import numpy as np

HIST = 600                         # frames kept (6 s at 100 fps)
W, H = 1280, 720                   # layout size

BG = (12, 12, 12)
PANEL = (21, 21, 21)
GRID = (44, 44, 42)
DIM = (120, 119, 114)
TEXT = (239, 237, 232)
RED = (255, 59, 48)                # onsets
BLUE = (10, 108, 255)              # VAD
AMBER = (255, 176, 32)             # calibration / warnings

# 5 x 7 bitmap font (rows top to bottom, bit 0x10 = left column). Lower case is drawn as upper case.
_F = {
    ' ': (0, 0, 0, 0, 0, 0, 0), '0': (14, 17, 19, 21, 25, 17, 14), '1': (4, 12, 4, 4, 4, 4, 14),
    '2': (14, 17, 1, 2, 4, 8, 31), '3': (31, 2, 4, 2, 1, 17, 14), '4': (2, 6, 10, 18, 31, 2, 2),
    '5': (31, 16, 30, 1, 1, 17, 14), '6': (6, 8, 16, 30, 17, 17, 14), '7': (31, 1, 2, 4, 8, 8, 8),
    '8': (14, 17, 17, 14, 17, 17, 14), '9': (14, 17, 17, 15, 1, 2, 12), 'A': (14, 17, 17, 17, 31, 17, 17),
    'B': (30, 17, 17, 30, 17, 17, 30), 'C': (14, 17, 16, 16, 16, 17, 14), 'D': (28, 18, 17, 17, 17, 18, 28),
    'E': (31, 16, 16, 30, 16, 16, 31), 'F': (31, 16, 16, 30, 16, 16, 16), 'G': (14, 17, 16, 23, 17, 17, 15),
    'H': (17, 17, 17, 31, 17, 17, 17), 'I': (14, 4, 4, 4, 4, 4, 14), 'J': (7, 2, 2, 2, 2, 18, 12),
    'K': (17, 18, 20, 24, 20, 18, 17), 'L': (16, 16, 16, 16, 16, 16, 31), 'M': (17, 27, 21, 21, 17, 17, 17),
    'N': (17, 17, 25, 21, 19, 17, 17), 'O': (14, 17, 17, 17, 17, 17, 14), 'P': (30, 17, 17, 30, 16, 16, 16),
    'Q': (14, 17, 17, 17, 21, 18, 13), 'R': (30, 17, 17, 30, 20, 18, 17), 'S': (15, 16, 16, 14, 1, 1, 30),
    'T': (31, 4, 4, 4, 4, 4, 4), 'U': (17, 17, 17, 17, 17, 17, 14), 'V': (17, 17, 17, 17, 17, 10, 4),
    'W': (17, 17, 17, 21, 21, 21, 10), 'X': (17, 17, 10, 4, 10, 17, 17), 'Y': (17, 17, 17, 10, 4, 4, 4),
    'Z': (31, 1, 2, 4, 8, 16, 31), '.': (0, 0, 0, 0, 0, 12, 12), ',': (0, 0, 0, 0, 12, 4, 8),
    ':': (0, 12, 12, 0, 12, 12, 0), '-': (0, 0, 0, 31, 0, 0, 0), '+': (0, 4, 4, 31, 4, 4, 0),
    '/': (0, 1, 2, 4, 8, 16, 0), '%': (24, 25, 2, 4, 8, 19, 3), '(': (2, 4, 8, 8, 8, 4, 2),
    ')': (8, 4, 2, 2, 2, 4, 8), '=': (0, 0, 31, 0, 31, 0, 0), '<': (2, 4, 8, 16, 8, 4, 2),
    '>': (8, 4, 2, 1, 2, 4, 8), '_': (0, 0, 0, 0, 0, 0, 31), '|': (4, 4, 4, 4, 4, 4, 4),
    '#': (10, 10, 31, 10, 31, 10, 10), '!': (4, 4, 4, 4, 4, 0, 4), '?': (14, 17, 1, 2, 4, 0, 4),
    '[': (14, 8, 8, 8, 8, 8, 14), ']': (14, 2, 2, 2, 2, 2, 14), '*': (0, 4, 21, 14, 21, 4, 0),
    "'": (12, 4, 8, 0, 0, 0, 0), '~': (0, 0, 8, 21, 2, 0, 0), '·': (0, 0, 0, 12, 12, 0, 0),
    '°': (12, 18, 18, 12, 0, 0, 0),
}
_GLYPH = {c: np.array([[(r >> (4 - k)) & 1 for k in range(5)] for r in rows], dtype=bool) for c, rows in _F.items()}
_SCALED = {}


def _glyph(c, s):
    key = (c, s)
    g = _SCALED.get(key)
    if g is None:
        base = _GLYPH.get(c.upper(), _GLYPH['?'])
        g = _SCALED[key] = np.kron(base, np.ones((s, s), dtype=bool)) if s > 1 else base
    return g


def text_width(s, scale=2):
    return len(s) * 6 * scale - scale


def text(img, x, y, s, color=TEXT, scale=2, align='left'):
    """Draw text with its top-left corner at (x, y) (align 'right' = x is the right edge)."""
    if align == 'right':
        x -= text_width(s, scale)
    elif align == 'center':
        x -= text_width(s, scale) // 2
    h, w = img.shape[:2]
    col = np.array(color, dtype=np.uint8)
    for ch in s:
        g = _glyph(ch, scale)
        gh, gw = g.shape
        x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + gw, w), min(y + gh, h)
        if x1 > x0 and y1 > y0:
            sub = img[y0:y1, x0:x1, :3]
            sub[g[y0 - y:y1 - y, x0 - x:x1 - x]] = col
        x += 6 * scale


def label(img, x, y, s, color=DIM, align='right'):
    """Small caption on a panel-coloured backing so plots never run through it."""
    w = text_width(s, 1)
    lx = x - w if align == 'right' else x
    rect(img, lx - 4, y - 3, lx + w + 4, y + 10, PANEL)
    text(img, lx, y, s, color, scale=1)


def rect(img, x0, y0, x1, y1, color):
    h, w = img.shape[:2]
    x0, x1 = max(0, int(x0)), min(w, int(x1))
    y0, y1 = max(0, int(y0)), min(h, int(y1))
    if x1 > x0 and y1 > y0:
        img[y0:y1, x0:x1, :3] = color


def frame_rect(img, x0, y0, x1, y1, color, t=1):
    rect(img, x0, y0, x1, y0 + t, color)
    rect(img, x0, y1 - t, x1, y1, color)
    rect(img, x0, y0, x0 + t, y1, color)
    rect(img, x1 - t, y0, x1, y1, color)


def _mix(color, alpha, bg=PANEL):
    a = np.clip(np.asarray(alpha, dtype=np.float64), 0.0, 1.0)[..., None]
    return (np.asarray(bg, float) * (1 - a) + np.asarray(color, float) * a).astype(np.uint8)


def dots(img, xs, ys, size, colors):
    """Square dots centred on (xs, ys); colors: (n, 3) uint8 or one colour."""
    xs = np.asarray(xs, dtype=np.int64)
    ys = np.asarray(ys, dtype=np.int64)
    if xs.size == 0:
        return
    colors = np.broadcast_to(np.asarray(colors, dtype=np.uint8), (xs.size, 3))
    h, w = img.shape[:2]
    r0 = size // 2
    for dy in range(size):
        for dx in range(size):
            px, py = xs + dx - r0, ys + dy - r0
            ok = (px >= 0) & (px < w) & (py >= 0) & (py < h)
            img[py[ok], px[ok], :3] = colors[ok]


class History:
    """Last HIST analysis frames: scalars by name + the 48 spec bands + band dB."""

    NAMES = ('level_db', 'loudness_lufs', 'noise_db', 'snr_db', 'vad', 'f0_raw', 'voicing', 'f0_hz', 'onset',
             'flux', 'flux_thr', 'loud', 'pitchN', 'bright', 'flat', 'syl_rate', 'median_hz')

    def __init__(self, n=HIST, bands=48):
        self.n = n
        self.bands = bands
        self.clear()

    def clear(self):
        self.s = {k: np.full(self.n, np.nan) for k in self.NAMES}
        self.spec = np.zeros((self.n, self.bands))
        self.pos = 0
        self.count = 0
        self.last = None
        self.last_onset = -10 ** 9

    def push(self, fr):
        i = self.pos
        for k in self.NAMES:
            self.s[k][i] = fr.get(k, np.nan)
        self.spec[i] = fr['spec']
        self.pos = (i + 1) % self.n
        self.count += 1
        self.last = fr
        if fr.get('onset', 0) > 0:
            self.last_onset = self.count

    def series(self, name):
        """Chronological array (oldest first), length n (NaN before data)."""
        return np.roll(self.s[name], -self.pos)

    def spec_series(self):
        return np.roll(self.spec, -self.pos, axis=0)


def _meter(img, x, y, w, label, value_txt, frac, ticks=(), color=TEXT, centred=False):
    text(img, x, y, label, DIM)
    text(img, x + w, y, value_txt, TEXT, align='right')
    by = y + 19
    rect(img, x, by, x + w, by + 9, GRID)
    frac = 0.0 if frac is None or not np.isfinite(frac) else min(1.0, max(0.0, float(frac)))
    if centred:
        c = x + w // 2
        v = int(round(x + frac * w))
        rect(img, min(c, v), by, max(c, v) + 1, by + 9, color)
        rect(img, c, by - 2, c + 1, by + 11, DIM)
    else:
        rect(img, x, by, x + int(round(frac * w)), by + 9, color)
    for tf, tc in ticks:
        if tf is not None and np.isfinite(tf):
            tx = x + int(round(min(1.0, max(0.0, tf)) * w))
            rect(img, tx, by - 3, tx + 2, by + 12, tc)


def _fmt(v, f='%.1f', none='--'):
    return none if v is None or not np.isfinite(v) else f % v


# panel geometry (y ranges) for the right-hand side
_PITCH = (52, 312)
_LEVEL = (322, 452)
_SGRAM = (462, 572)
_BANDS_Y0 = 582
_LO_DB, _HI_DB = -90.0, 0.0
_BASE = {}


def _pitch_axis(p):
    fmin = max(30.0, float(p.get('f0_min', 60.0)) * 0.9)
    fmax = float(p.get('f0_max', 900.0)) * 1.1
    return fmin, fmax


def _base(w, h, p):
    """Static layer (background, panels, grids, axis labels), cached per size and pitch range."""
    fmin, fmax = _pitch_axis(p)
    key = (w, h, round(fmin, 3), round(fmax, 3))
    img = _BASE.get(key)
    if img is not None:
        return img
    img = np.empty((h, w, 4), dtype=np.uint8)
    img[..., :3] = BG
    img[..., 3] = 255
    text(img, 16, 12, 'VOICE POSTER \u00b7 ANALYSIS', TEXT)
    px0, px1 = 400, w - 16
    pw = px1 - px0
    y0, y1 = _PITCH
    rect(img, px0, y0, px1, y1, PANEL)
    for gf in (60, 100, 150, 200, 300, 400, 600, 800):
        if fmin < gf < fmax:
            gy = int(_fy(gf, fmin, fmax))
            rect(img, px0, gy, px1, gy + 1, GRID)
            text(img, px0 + 4, gy - 9, '%d' % gf, DIM, scale=1)
    y0, y1 = _LEVEL
    rect(img, px0, y0, px1, y1, PANEL)
    for gd in (-80, -60, -40, -20):
        gy = int(_ly(gd))
        rect(img, px0, gy, px1, gy + 1, GRID)
        text(img, px0 + 4, gy - 9, '%d' % gd, DIM, scale=1)
    y0, y1 = _BANDS_Y0, h - 24
    rect(img, px0, y0, px1, y1, PANEL)
    for lab, f in (('100', 100), ('200', 200), ('500', 500), ('1K', 1000), ('2K', 2000), ('5K', 5000),
                   ('10K', 10000)):
        bx = px0 + math.log(f / 70.0) / math.log(12000.0 / 70.0) * pw
        rect(img, int(bx), y1, int(bx) + 1, y1 + 4, DIM)
        text(img, int(bx), y1 + 7, lab, DIM, scale=1, align='center')
    if len(_BASE) > 8:
        _BASE.clear()
    _BASE[key] = img
    return img


def _fy(f, fmin, fmax):
    y0, y1 = _PITCH
    return y1 - 6 - (np.log2(np.maximum(f, 1e-6) / fmin) / math.log2(fmax / fmin)) * (y1 - y0 - 12)


def _ly(v):
    y0, y1 = _LEVEL
    return y1 - 14 - (np.clip(v, _LO_DB, _HI_DB) - _LO_DB) / (_HI_DB - _LO_DB) * (y1 - y0 - 20)


def render(hist, info=None, w=W, h=H):
    """Draw the panel. info: dict with optional 'source', 'sr', 'status', 'error', 'calib_left', 'params',
    'onset_count', 'cook_ms'. Returns (h, w, 4) uint8, row 0 = top. The layout is fixed at W x H; any other size
    is a nearest-neighbour resample of it."""
    img = _render(hist, info or {}, W, H)
    if (w, h) == (W, H):
        return img
    ys = (np.arange(h) * H) // h
    xs = (np.arange(w) * W) // w
    return np.ascontiguousarray(img[ys][:, xs])


def _render(hist, info, w, h):
    p = info.get('params', {})
    img = _base(w, h, p).copy()
    fr = hist.last or {}
    g = lambda k, d=np.nan: fr.get(k, d)

    # header
    hdr = '%s  %s HZ  FRAME %d' % (info.get('source', '--').upper(), _fmt(info.get('sr'), '%d'), hist.count)
    if info.get('cook_ms') is not None:
        hdr += '  %.1f MS' % info['cook_ms']
    text(img, w - 16, 12, hdr, DIM, align='right')
    status = info.get('status', '')
    if info.get('error'):
        text(img, 16, 34, ('ERROR: ' + info['error'])[:150], RED, scale=1)
    elif status:
        text(img, 16, 34, status[:150], AMBER, scale=1)

    # meters
    x, mw, y = 16, 360, 52
    fdb = lambda v: (v - _LO_DB) / (_HI_DB - _LO_DB)
    nd = g('noise_db')
    _meter(img, x, y, mw, 'LEVEL', _fmt(g('level_db')) + ' DBFS', fdb(g('level_db')),
           [(fdb(nd), BLUE), (fdb(p.get('win_lo_db', -60)), DIM), (fdb(p.get('win_hi_db', -12)), DIM)])
    y += 38
    _meter(img, x, y, mw, 'LOUDNESS M', _fmt(g('loudness_lufs')) + ' LUFS', fdb(g('loudness_lufs')))
    y += 38
    calib = info.get('calib_left', 0) or 0
    _meter(img, x, y, mw, 'NOISE FLOOR' + (' (LOCKED)' if p.get('noise_lock') else ''), _fmt(nd) + ' DB',
           fdb(nd), color=BLUE)
    y += 38
    vs = p.get('vad_snr_db', 8.0)
    _meter(img, x, y, mw, 'SNR', _fmt(g('snr_db')) + ' DB', g('snr_db') / 60.0, [(vs / 60.0, AMBER)])
    y += 38
    _meter(img, x, y, mw, 'VOICING', _fmt(g('voicing'), '%.2f'), g('voicing'),
           [(p.get('voiced_min', 0.5), AMBER)])
    y += 38
    f0 = g('f0_hz')
    ptxt = (_fmt(f0) + ' HZ  ' + _fmt(g('pitch_st'), '%+.1f') + ' ST') if f0 and f0 > 0 else '-- (UNVOICED)'
    _meter(img, x, y, mw, 'PITCH', ptxt, (g('pitchN', 0.0) + 1) / 2, centred=True)
    y += 38
    for name in ('loud', 'bright', 'flat'):
        _meter(img, x, y, mw, name.upper(), _fmt(g(name), '%.2f'), g(name))
        y += 38
    _meter(img, x, y, mw, 'SYLLABLES / S', _fmt(g('syl_rate')), g('syl_rate') / 10.0)
    y += 44

    # VAD + onset boxes
    bw, bh = 172, 74
    vad = g('vad', 0.0) > 0
    if vad:
        rect(img, x, y, x + bw, y + bh, BLUE)
        text(img, x + bw // 2, y + 18, 'VAD ON', TEXT, scale=3, align='center')
    else:
        frame_rect(img, x, y, x + bw, y + bh, GRID, 2)
        text(img, x + bw // 2, y + 18, 'VAD OFF', DIM, scale=3, align='center')
    text(img, x + bw // 2, y + 52, 'SPEAKING' if vad else 'SILENT', TEXT if vad else DIM, scale=1, align='center')
    ox = x + bw + 16
    age = hist.count - hist.last_onset
    flash = math.exp(-age / 12.0) if age >= 0 else 0.0
    rect(img, ox, y, ox + bw, y + bh, tuple(int(v) for v in _mix(RED, flash, BG)))
    frame_rect(img, ox, y, ox + bw, y + bh, RED if flash > 0.05 else GRID, 2)
    text(img, ox + bw // 2, y + 18, 'ONSET', TEXT if flash > 0.3 else DIM, scale=3, align='center')
    text(img, ox + bw // 2, y + 52, 'COUNT %d' % int(info.get('onset_count', g('onset_count', 0)) or 0),
         TEXT if flash > 0.3 else DIM, scale=1, align='center')
    y += bh + 12
    med = g('median_hz')
    text(img, x, y, 'SPEAKER MEDIAN ' + (_fmt(med, '%.0f') + ' HZ' if med and med > 0 else '--'), DIM, scale=1)
    if calib > 0:
        text(img, x, y + 14, 'CALIBRATING %.1f S - STAY QUIET' % (calib / 100.0), AMBER, scale=1)

    # right-hand panels
    px0, px1 = 400, w - 16
    pw = px1 - px0
    n = hist.n
    xs = px0 + (np.arange(n) + 0.5) * pw / n
    cols = np.minimum((np.arange(pw) * n) // pw, n - 1)          # pixel column -> history frame
    onset_idx = np.flatnonzero(hist.series('onset') > 0)

    # pitch trail
    fmin, fmax = _pitch_axis(p)
    y0, y1 = _PITCH
    for i in onset_idx:
        rect(img, int(xs[i]), y0, int(xs[i]) + 1, y1, (110, 30, 26))
    raw = hist.series('f0_raw')
    vo = hist.series('voicing')
    m = np.isfinite(raw) & (raw > 0) & (vo > 0.2)
    dots(img, xs[m], _fy(raw[m], fmin, fmax), 2, _mix(DIM, vo[m] * 0.8))
    f0s = hist.series('f0_hz')
    m = np.isfinite(f0s) & (f0s > 0)
    dots(img, xs[m], _fy(f0s[m], fmin, fmax), 4, _mix(TEXT, 0.25 + 0.75 * vo[m]))
    if med and med > 0:
        my = int(_fy(med, fmin, fmax))
        if y0 <= my < y1:
            dash = (np.arange(px0, px1) % 12) < 6
            img[my, px0:px1, :3][dash] = BLUE
    label(img, px1 - 6, y0 + 6, 'PITCH HZ, LAST 6 S (BRIGHT = VOICED, GREY = RAW YIN, DASHED = SPEAKER MEDIAN)')

    # level timeline
    y0, y1 = _LEVEL
    vad_cols = hist.series('vad')[cols] > 0
    img[y1 - 8:y1 - 2, px0:px1, :3][:, vad_cols] = BLUE
    for i in onset_idx:
        rect(img, int(xs[i]), y0 + 2, int(xs[i]) + 2, y0 + 16, RED)
    for name, col in (('loudness_lufs', DIM), ('noise_db', BLUE), ('level_db', TEXT)):
        v = hist.series(name)
        m = np.isfinite(v)
        dots(img, xs[m], _ly(v[m]), 2, col)
    label(img, px1 - 6, y0 + 6, 'LEVEL DBFS (WHITE), LUFS (GREY), NOISE FLOOR (BLUE), VAD (BAR), ONSETS (RED)')

    # spectrogram (48 bands x 6 s), lows at the bottom
    y0, y1 = _SGRAM
    sg = hist.spec_series()
    rows = np.minimum(((y1 - y0 - 1 - np.arange(y1 - y0)) * sg.shape[1]) // (y1 - y0), sg.shape[1] - 1)
    v = sg[cols][:, rows].T
    gry = (PANEL[0] + v * (TEXT[0] - PANEL[0])).astype(np.uint8)
    img[y0:y1, px0:px1, :3] = gry[..., None]
    label(img, px1 - 6, y0 + 6, '48 BANDS 70 HZ - 12 KHZ, 0..50 DB ABOVE EACH BAND\'S NOISE FLOOR')

    # current bands
    y0, y1 = _BANDS_Y0, h - 24
    spec = fr.get('spec')
    nb = 48
    bwid = pw / nb
    if spec is not None:
        bx = np.arange(pw)
        band = np.minimum((bx / bwid).astype(int), nb - 1)
        inner = (bx - band * bwid >= 1) & ((band + 1) * bwid - bx > 1.5)
        tops = (y1 - np.asarray(spec)[band] * (y1 - y0 - 4)).astype(int)
        yy = np.arange(y0, y1)[:, None]
        m = (yy >= tops[None, :]) & inner[None, :]
        img[y0:y1, px0:px1, :3][m] = TEXT
    return img


def save_png(path, img):
    """Minimal PNG writer (RGBA uint8, row 0 = top). Dev / tests only."""
    h, w = img.shape[:2]
    raw = b''.join(b'\x00' + img[r].tobytes() for r in range(h))
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d) & 0xffffffff)
    with open(path, 'wb') as fh:
        fh.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0))
                 + chunk(b'IDAT', zlib.compress(raw, 6)) + chunk(b'IEND', b''))
