"""Glyph source for the tests (and dev scripts): PIL + the fonts installed in this container. TouchDesigner uses a
Text TOP instead (tdscripts/glue.py TDGlyphs). Same interface (see vp_core/typeset.py).

Inter comes in static weights; a CSS weight is matched like a browser does (400-500: up to 500 first, below 400:
lighter first, above 500: heavier first). A character the font lacks falls back to DejaVu Sans (as the web falls back
to another font).
"""

import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont

INTER = '/usr/share/fonts/opentype/inter/Inter-%s.otf'
INTER_W = {100: 'Thin', 200: 'ExtraLight', 300: 'Light', 400: 'Regular', 500: 'Medium', 600: 'SemiBold', 700: 'Bold',
           800: 'ExtraBold', 900: 'Black'}
DEJAVU = '/usr/share/fonts/truetype/dejavu/DejaVuSans%s.ttf'
DEJAVU_MONO = '/usr/share/fonts/truetype/dejavu/DejaVuSansMono%s.ttf'
JBM = '/usr/share/fonts/truetype/jetbrains-mono/JetBrainsMono-%s.ttf'
JBM_W = {100: 'Thin', 200: 'ExtraLight', 300: 'Light', 400: 'Regular', 500: 'Medium', 600: 'SemiBold', 700: 'Bold',
         800: 'ExtraBold'}


def css_match(want, have):
    want = int(want)
    have = sorted(have)
    if want in have:
        return want
    if 400 <= want <= 500:
        up = [w for w in have if want < w <= 500]
        if up:
            return up[0]
        down = [w for w in have if w < want]
        if down:
            return down[-1]
        return [w for w in have if w > 500][0]
    if want < 400:
        down = [w for w in have if w < want]
        return down[-1] if down else [w for w in have if w > want][0]
    up = [w for w in have if w > want]
    return up[0] if up else [w for w in have if w < want][-1]


def _path(font, weight):
    w = int(weight)
    if font == 'Inter' and os.path.exists(INTER % 'Regular'):
        return INTER % INTER_W[css_match(w, INTER_W.keys())]
    if font == 'JetBrains Mono':
        if os.path.exists(JBM % 'Regular'):
            return JBM % JBM_W[css_match(w, [k for k in JBM_W if os.path.exists(JBM % JBM_W[k])])]
        return DEJAVU_MONO % ('-Bold' if w >= 600 else '')
    return DEJAVU % ('-Bold' if w >= 600 else '')


class PILGlyphs:
    def __init__(self):
        self.fonts = {}
        self.missing = {}

    def _font(self, path, size):
        k = (path, round(size * 64))
        f = self.fonts.get(k)
        if f is None:
            f = self.fonts[k] = ImageFont.truetype(path, size)
        return f

    def _has(self, path, ch):
        k = (path, ch)
        v = self.missing.get(k)
        if v is None:
            f = self._font(path, 40)
            m = np.asarray(f.getmask(ch))
            nd = np.asarray(f.getmask('\u0378'))      # unassigned code point -> .notdef
            v = self.missing[k] = not (m.shape == nd.shape and np.array_equal(m, nd))
        return v

    def _pick(self, text, font, weight):
        p = _path(font, weight)
        if all(self._has(p, c) for c in text if not c.isspace()):
            return p
        return DEJAVU % ('-Bold' if int(weight) >= 600 else '')

    def render(self, text, font, weight, size):
        f = self._font(self._pick(text, font, weight), size)
        l, t, r, b = f.getbbox(text, anchor='ls')
        adv = f.getlength(text)
        if r <= l or b <= t:
            return np.zeros((0, 0), np.float32), 0, 0, adv
        im = Image.new('L', (r - l, b - t), 0)
        ImageDraw.Draw(im).text((-l, -t), text, font=f, fill=255, anchor='ls')
        return np.asarray(im, np.float32) / 255.0, l, t, adv

    def middle(self, font, weight, size):
        f = self._font(_path(font, weight), size)
        asc, desc = f.getmetrics()
        return (asc - desc) / 2
