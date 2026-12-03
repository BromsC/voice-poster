"""Type on the poster (web drawType, drawIpaLine) and text drawing for the marks. Pure numpy, no `td` imports.

Glyph shapes come from a glyph *source* (TouchDesigner: a Text TOP read back with numpyArray, tests: PIL):

    source.render(text, font, weight, size) -> (mask, x0, y0, adv)
        mask: float32 (h, w) coverage 0..1 of the ink; (x0, y0): its top-left relative to the pen origin on the
        alphabetic baseline (y down); adv: advance width. size = CSS font size in px.
    source.middle(font, weight, size) -> distance (px) from the alphabetic baseline up to the middle of the em box
        (canvas textBaseline 'middle').

Glyphs caches renders; small sizes are rendered once at REF px and resampled (area filter), so a poster with
thousands of symbols needs a few dozen renders.
"""

import math

import numpy as np

try:
    from . import jsmath as J
    from . import phonetics as PH
    from . import poster as PO
except ImportError:                     # TouchDesigner: sibling Text DATs
    J = op('vp_jsmath').module          # noqa: F821
    PH = op('vp_phonetics').module      # noqa: F821
    PO = op('vp_poster').module         # noqa: F821

REF = 64.0                               # glyphs below this size are rendered at REF and resampled
MONO = 'JetBrains Mono'


def _resample_axis(n_src, o_src, f):
    """Area-resampling matrix for one axis: source pixels [o_src + i, o_src + i + 1) scaled by f onto the target
    grid. Returns (matrix (n_dst, n_src), target origin)."""
    lo = (o_src + np.arange(n_src)) * f
    hi = lo + f
    t0 = int(math.floor(lo[0]))
    n_dst = int(math.ceil(hi[-1])) - t0
    tj = t0 + np.arange(n_dst)
    ov = np.clip(np.minimum(tj[:, None] + 1, hi[None, :]) - np.maximum(tj[:, None], lo[None, :]), 0, None)
    return ov, t0


def resample(mask, x0, y0, f):
    """Scale a coverage mask (top-left at x0, y0 relative to an origin) by f -> (mask, x0, y0) on the pixel grid."""
    if mask.size == 0:
        return mask, x0, y0
    Mx, tx = _resample_axis(mask.shape[1], x0, f)
    My, ty = _resample_axis(mask.shape[0], y0, f)
    out = My @ mask.astype(np.float64) @ Mx.T
    return np.clip(out, 0, 1).astype(np.float32), tx, ty


def dilate(mask, r):
    """Grow a coverage mask by radius r px (an octagon: alternating 8- and 4-neighbour steps; the fraction blends):
    the stroke of canvas strokeText with lineWidth 2r around the glyph outline. Returns (mask, pad)."""
    n = int(math.floor(r))
    fr = r - n
    pad = n + 1
    m = np.pad(mask.astype(np.float32), pad)

    def step(a, k):
        b = a.copy()
        b[1:, :] = np.maximum(b[1:, :], a[:-1, :])
        b[:-1, :] = np.maximum(b[:-1, :], a[1:, :])
        b[:, 1:] = np.maximum(b[:, 1:], a[:, :-1])
        b[:, :-1] = np.maximum(b[:, :-1], a[:, 1:])
        if k % 2 == 0:                                  # diagonals every other step -> octagon
            b[1:, 1:] = np.maximum(b[1:, 1:], a[:-1, :-1])
            b[1:, :-1] = np.maximum(b[1:, :-1], a[:-1, 1:])
            b[:-1, 1:] = np.maximum(b[:-1, 1:], a[1:, :-1])
            b[:-1, :-1] = np.maximum(b[:-1, :-1], a[1:, 1:])
        return b
    for k in range(n):
        m = step(m, k)
    if fr > 0:
        m = m + fr * (step(m, n) - m)
    return m, pad


class Ink:
    __slots__ = ('mask', 'x0', 'y0', 'adv')

    def __init__(self, mask, x0, y0, adv):
        self.mask, self.x0, self.y0, self.adv = mask, x0, y0, adv


class Glyphs:
    """Cached text shapes from a glyph source."""

    def __init__(self, source):
        self.src = source
        self.cache = {}
        self.mid = {}
        self.knocks = {}

    def ink(self, text, font, weight, size):
        size = max(1.0, float(size))
        key = (text, font, str(weight), round(size * 8) / 8)
        g = self.cache.get(key)
        if g is not None:
            return g
        if size < REF:
            r = self.ink(text, font, weight, REF)
            f = size / REF
            m, x0, y0 = resample(r.mask, r.x0, r.y0, f)
            g = Ink(m, x0, y0, r.adv * f)
        else:
            m, x0, y0, adv = self.src.render(text, font, str(weight), size)
            g = Ink(np.asarray(m, np.float32), int(x0), int(y0), float(adv))
        if len(self.cache) > 20000:
            self.cache.clear()
        self.cache[key] = g
        return g

    def adv(self, text, font, weight, size):
        return self.ink(text, font, weight, size).adv

    def middle(self, font, weight, size):
        key = (font, str(weight))
        m = self.mid.get(key)
        if m is None:
            m = self.src.middle(font, str(weight), 100.0) / 100.0
            self.mid[key] = m
        return m * size

    def tracked_adv(self, text, font, weight, size, track):
        """measureText width with letterSpacing: the advance plus the tracking after every character."""
        return self.adv(text, font, weight, size) + track * len(text)

    def draw(self, cv, text, x, y, font, weight, size, colour, alpha=1.0, align='left', baseline='alphabetic',
             track=0.0, knock=None, dy=0.0):
        """fillText (with knock = (bg colour, lineWidth): strokeText in the background colour first, round joins).
        Positions in canvas pixels; dy shifts everything up (strip rendering)."""
        if not text:
            return
        if track:
            self._draw_tracked(cv, text, x, y, font, weight, size, colour, alpha, align, baseline, track, knock, dy)
            return
        g = self.ink(text, font, weight, size)
        ox = x - (g.adv / 2 if align == 'center' else g.adv if align == 'right' else 0)
        oy = y + (self.middle(font, weight, size) if baseline == 'middle' else 0) - dy
        self._blit(cv, g, ox, oy, colour, alpha, knock, (text, font, str(weight), round(size * 8) / 8))

    def _blit(self, cv, g, ox, oy, colour, alpha, knock, key):
        if g.mask.size == 0:
            return
        X, Y = int(round(ox)) + g.x0, int(round(oy)) + g.y0
        h, w = g.mask.shape
        r = int(math.ceil(knock[1] / 2)) + 1 if knock else 0
        if X - r >= cv.W or Y - r >= cv.H or X + w + r <= 0 or Y + h + r <= 0:
            return
        if knock:
            bg, lw = knock
            kk = key + (round(lw * 8) / 8,)
            km = self.knocks.get(kk)
            if km is None:
                km = dilate(g.mask, lw / 2)
                if len(self.knocks) > 500:
                    self.knocks.clear()
                self.knocks[kk] = km
            cv.blit_mask(km[0], X - km[1], Y - km[1], bg, alpha)
        cv.blit_mask(g.mask, X, Y, colour, alpha)

    def _draw_tracked(self, cv, text, x, y, font, weight, size, colour, alpha, align, baseline, track, knock, dy):
        # letter by letter: each letter where the untracked prefix ends (keeps the kerning) + the tracking so far
        total = self.tracked_adv(text, font, weight, size, track)
        x0 = x - (total / 2 if align == 'center' else total if align == 'right' else 0)
        oy = y + (self.middle(font, weight, size) if baseline == 'middle' else 0) - dy
        pre = 0.0
        for i, ch in enumerate(text):
            nxt = self.adv(text[:i + 1], font, weight, size)
            if not ch.isspace():
                g = self.ink(ch, font, weight, size)
                px = x0 + i * track + (nxt - g.adv)                            # its pen position, kerned
                self._blit(cv, g, px, oy, colour, alpha, knock, (ch, font, str(weight), round(size * 8) / 8))
            pre = nxt


# ------------------------------------------------------------------------------------------- web drawType
def draw_type(cv, P, W, H, col, voice, seed, glyphs, n_voices=1, dy=0.0, rec=None):
    """Title, info, keyword, voice data line, colour key and IPA line (web drawType). cv may be a strip of the
    poster starting dy pixels down."""
    if glyphs is None:
        return
    fam = P['font']
    mx = W * 0.06
    rng = J.Mulberry32((int(seed) ^ 0x5151) & 0xFFFFFFFF)
    fg, bg = col['fg'], col['bg']

    def knock(txt, x, y, lw, font, weight, size, align, track=0.0):
        if rec is not None:
            rec.append(('text', txt, x, y, size, align, font, str(weight), track, lw))
        glyphs.draw(cv, txt, x, y, font, weight, size, fg, 1.0, align, 'alphabetic', track, (bg, lw), dy)

    ts = W * 0.036
    for k, line in enumerate(P['title'].split('\n')):
        knock(line, mx, H * 0.045 + ts * (k + 1) * 1.05, ts * 0.12, fam, 600, ts, 'left')
    isz = W * 0.016
    for k, line in enumerate(P['info'].split('\n')):
        knock(line, W - mx, H * 0.045 + isz * 1.25 * (k + 1), isz * 0.2, fam, 400, isz, 'right')
    if voice is None:
        return
    st = voice.F.stats
    kw = '' if P['layerAll'] else (voice.keyword or PO.suggest_keyword(voice.transcript))
    if kw and P['typeScale'] > 0:                   # keyword: weight <- loudness, tracking <- speech rate
        wgt = 400 if fam == 'Instrument Serif' else J.js_round(J.clamp(150 + st['meanLoud'] * 800, 100, 900))
        size = W * 0.14 * P['typeScale']
        track = J.clamp((3.5 - st['rate']) * 0.02, -0.06, 0.08) * size
        mw = glyphs.tracked_adv(kw, fam, wgt, size, track)
        maxW = W - mx * 2
        if mw > maxW:
            size *= maxW / mw
            track *= maxW / mw
        w = min(mw, maxW)
        x = mx + rng() * (maxW - w)
        y = H * (0.25 + rng() * 0.6)
        knock(kw, x, y, size * 0.08, fam, wgt, size, 'left', track)
    if P['showData']:
        ds = W * 0.0125
        name = '%d voices' % n_voices if P['layerAll'] else (voice.name or '')
        data = '' if P['layerAll'] else '%s Hz   %s syl/s   %s%% silence   %s s' % (
            J.to_fixed(st['medHz'], 0), J.to_fixed(st['rate'], 1), J.to_fixed(st['silence'] * 100, 0),
            J.to_fixed(st['dur'], 1))
        y = H * 0.96
        knock(name, mx, y, ds * 0.4, MONO, 400, ds, 'left')
        knock(data, W - mx, y, ds * 0.4, MONO, 400, ds, 'right')
        if P['colorMode'] == 'three' and P['colorKey'] and not P['layerAll']:     # colour key: low -> high
            lab = ['soft', 'loud'] if P['threeBy'] == 'loud' else ['low', 'high pitch']
            sq = ds * 0.95
            x = mx + glyphs.adv(name, MONO, 400, ds) + ds * 2.5
            knock(lab[0], x, y, ds * 0.4, MONO, 400, ds, 'left')
            x += glyphs.adv(lab[0], MONO, 400, ds) + ds * 0.7
            for i, c in enumerate((P['col1'], P['col2'], P['col3'])):
                if rec is not None:
                    rec.append(('rect', c, x + i * sq * 1.45, y - sq * 0.85, sq, sq))
                cv.rect(x + i * sq * 1.45, y - sq * 0.85 - dy, sq, sq, c, 1.0)
            knock(lab[1], x + sq * 4.4, y, ds * 0.4, MONO, 400, ds, 'left')
    if P['ipaLine'] and not P['layerAll']:
        draw_ipa_line(cv, P, W, H, col, voice, mx, glyphs, dy, rec)


def draw_live_data(cv, W, H, col, data, glyphs, dy=0.0):
    """drawLiveData (v3 live view): 'live   mm:ss' left, 'Hz   voices   cells' right, no knock-out."""
    ds, mx = W * 0.0125, W * 0.06
    glyphs.draw(cv, data[0], mx, H * 0.96, MONO, 400, ds, col['fg'], 1.0, 'left', dy=dy)
    glyphs.draw(cv, data[1], W - mx, H * 0.96, MONO, 400, ds, col['fg'], 1.0, 'right', dy=dy)


def draw_ipa_line(cv, P, W, H, col, voice, mx, glyphs, dy=0.0, rec=None):
    """The recording as a line of IPA symbols (one per steady stretch, a gap at each pause); in highlight mode
    every symbol sits on its box with the complementary letter."""
    F = voice.F
    seq = PH.ipa_sequence(F)
    cm, fs = P['colorMode'], W * 0.024
    fam, wgt = P['font'], P['ipaWeight']
    dark = col['bg'] == PO.TONES['dark']['bg']
    x, y, hh = mx, H * 0.915, fs * 1.3
    tv = PH.three_val(F, P['threeBy']) if cm == 'three' else None
    tc = (P['col1'], P['col2'], P['col3'])
    for c, fi, gap in seq:
        if gap:
            x += fs * 0.6
        w = glyphs.adv(c, fam, wgt, fs) + fs * 0.22
        if x + w > W - mx:
            break
        s = PH.IPA_SYMS.index(c)
        if cm in ('highlight', 'sound'):
            cc = PH.sym_colors(F, P, fi, s, dark)
        if cm == 'highlight':
            box = tuple(int(v) for v in cc['box'][0])
            if rec is not None:
                rec.append(('rect', box, x, y - hh / 2, w, hh))
            cv.rect(x, y - hh / 2 - dy, w, hh, np.array(box, np.float32), 1.0)
            colour = np.array(cc['letter'][0], np.float32)
        elif cm == 'sound':
            colour = np.array(cc['sound'][0], np.float32)
        elif cm == 'three':
            colour = tc[int(PH.three_idx(tv[fi], 0.5, P['threeDither']))]
        else:
            colour = col['fg']
        if rec is not None:
            rec.append(('ipa', c, x + w / 2, y, fs, colour if isinstance(colour, str) else tuple(int(v) for v in colour)))
        glyphs.draw(cv, c, x + w / 2, y, fam, wgt, fs, colour, 1.0, 'center', 'middle', dy=dy)
        x += w + fs * 0.14
