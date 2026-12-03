"""The marks (web drawDots / drawMarks): dots in mono, sound colour (each dot in the colour of a symbol drawn from its
moment's phonetic mix), 3 colours by pitch / loudness (dithered border), or IPA symbols (+ transcript words) in mono,
sound colour, highlight (box + complementary letter) or 3 colours. Pure numpy, no `td` imports.

Which dots become symbols, which symbol and which colour follow the web exactly (hashK of the dot's index); the glyph
shapes come from a glyph source (see typeset.py).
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

ALPHA = J.ALPHA
NS = 16                                  # pre-drawn colour samples per moment (dots in sound colour)


def mark_key(P, voice):
    """What the marks depend on beyond the dots (web markKey)."""
    tr = (voice.transcript or voice.keyword or '') if voice is not None else ''
    return '|'.join(str(P[k]) for k in ('marks', 'colorMode', 'ipaSize', 'ipaDensity', 'colorChroma', 'ipaWeight',
                                         'font', 'ipaSpread', 'colorSymbol', 'wordMix', 'threeBy', 'col1', 'col2',
                                         'col3', 'threeDither')) + '|' + tr


def plain(P):
    """True: plain mono dots (no phonetics needed)."""
    return P['marks'] != 'ipa' and P['colorMode'] == 'mono'


def _tab(F, P, dark):
    """Sound colours of NS symbols drawn from every frame's mix: (N, NS, 3)."""
    key = ('tab', P['ipaSpread'], P['colorChroma'], P['colorSymbol'], dark)
    t = F.cache.get(key)
    if t is None:
        ph = PH.phonetics(F)
        cdf = PH.sym_dist(F, P['ipaSpread'])
        fi = np.repeat(ph.near, NS)
        h = np.tile((np.arange(NS) + 0.5) / NS, F.N)
        s = PH.pick_sym(cdf, fi, h)
        t = PH.sym_colors(F, P, fi, s, dark)['sound'].reshape(F.N, NS, 3).astype(np.float32)
        F.cache[key] = t
    return t


def _hex(c):
    return PO.R.hex_rgb(c) if isinstance(c, str) else np.asarray(c, np.float32)


def draw(cv, levels, W, P, voice, col, glyphs, t0=-1.0, t1=1.0, pop=None, orig=None, rec=None):
    """drawDots(ctx, dots, W, fg, t0, t1, pop) for any marks / colour setting. levels: 6 arrays (n, 4) of x, y,
    size, t (poster widths); orig: each dot's index in the web's array (None = its position), for hashK."""
    fg = col['fg']
    if plain(P):
        PO.draw_dots_mono(cv, levels, W, fg, t0, t1, pop)
        return
    if voice is None:
        return
    F = voice.F
    N = F.N
    cm = P['colorMode']
    ph = PH.phonetics(F)
    near = ph.near
    dark = col['bg'] == PO.TONES['dark']['bg']
    tv = PH.three_val(F, P['threeBy']) if cm == 'three' else None
    tcols = [_hex(c) for c in (P['col1'], P['col2'], P['col3'])]
    fgc = _hex(fg)
    minPx = 1.5 if W > 2000 else 0.6
    sel = []
    for L, a in enumerate(levels):
        if not len(a):
            sel.append(None)
            continue
        m = (a[:, 3] > t0) & (a[:, 3] <= t1)
        if not m.any():
            sel.append(None)
            continue
        k = (np.flatnonzero(m) if orig is None else np.asarray(orig[L])[m]).astype(np.int64)
        sel.append((a[m], k))

    if P['marks'] != 'ipa':
        for L, sk in enumerate(sel):
            if sk is None:
                continue
            a, k = sk
            t = a[:, 3]
            s = np.maximum(minPx, a[:, 2] * W)
            if pop is not None:
                s = s * (1 + pop['amount'] * 2.5 * (1 - (pop['head'] - t) / pop['win']))
            x0, y0 = a[:, 0] * W - s / 2, a[:, 1] * W - s / 2
            dust = t == 0
            fr = near[np.clip(np.floor(t * N).astype(np.int64), 0, N - 1)]
            if tv is not None:                                  # 3 colours: three groups (+ the dust)
                g = PH.three_idx(tv[fr], PH.hash_k(k, L, 5), P['threeDither'])
                g[dust] = 3
                al = 0.45 + 0.55 * ALPHA[L]
                if rec is not None:
                    rec.append(('dots3', L, k, g))
                for gi in range(4):
                    mm = g == gi
                    if mm.any():
                        cv.squares(x0[mm], y0[mm], s[mm], tcols[gi] if gi < 3 else fgc, al)
                continue
            tab = _tab(F, P, dark)
            row = np.minimum(N - 1, np.floor(t * N).astype(np.int64))
            q = np.floor(PH.hash_k(k, L, 3) * NS).astype(np.int64)
            cols = tab[row, q]
            al = 0.4 + 0.6 * ALPHA[L]
            if rec is not None:
                rec.append(('dots', L, k, np.where(dust[:, None], -1, cols)))
            if dust.any():
                cv.squares(x0[dust], y0[dust], s[dust], fgc, al)
            c = ~dust
            if c.any():
                cv.squares_rgb(x0[c], y0[c], s[c], cols[c], al)
        return

    # IPA symbols: a deterministic subset of the dots (fewer when bigger); some of them are transcript words
    if glyphs is None:
        return
    px = max(4.0, P['ipaSize'] / 1000 * W)
    keep = J.clamp(P['ipaDensity'] * 1.4 * (1.1 / P['ipaSize']) ** 2, 0, 1)
    fam, wgt = P['font'], P['ipaWeight']
    words = None
    if P['wordMix'] > 0:
        wl, widx = PH.transcript_words(F, voice.transcript or '', voice.keyword or '')
        words = (wl, widx) if wl else None
    cdf = PH.sym_dist(F, P['ipaSpread'])
    for L, sk in enumerate(sel):
        if sk is None:
            continue
        a, k = sk
        h = PH.hash_k(k, L)
        m = h < keep
        if not m.any():
            continue
        a, k, h = a[m], k[m], h[m]
        o = np.argsort(k, kind='stable')                     # the web's drawing order
        a, k, h = a[o], k[o], h[o]
        sz = 0.75 + 0.45 * ALPHA[L]                          # darker grain -> slightly bigger letters
        t = a[:, 3]
        dust = t == 0
        fi = near[np.clip(np.floor(t * N).astype(np.int64), 0, N - 1)]
        s = PH.pick_sym(cdf, fi, PH.hash_k(k, L, 2))
        isword = np.zeros(len(k), bool)
        if words is not None:
            isword = ~dust & (PH.hash_k(k, L, 1) < P['wordMix'])
            s = np.where(isword, ph.sym[fi], s)
        h3 = PH.hash_k(k, L, 5)
        dsym = np.floor(h / keep / 0.3 * PH.NSYM).astype(np.int64) % PH.NSYM
        cc = PH.sym_colors(F, P, fi, s, dark) if cm in ('sound', 'highlight') else None
        g3 = PH.three_idx(tv[fi], h3, P['threeDither']) if tv is not None else None
        X, Y = a[:, 0] * W, a[:, 1] * W
        size = px * sz
        for i in range(len(k)):
            if dust[i]:
                if h[i] < keep * 0.3:
                    c = PH.IPA_SYMS[dsym[i]]
                    if rec is not None:
                        rec.append(('mark', L, int(k[i]), c, X[i], Y[i], size, tuple(int(v) for v in fgc), 0.5))
                    glyphs.draw(cv, c, X[i], Y[i], fam, wgt, size, fgc, 0.5, 'center', 'middle')
                continue
            c = words[0][words[1][fi[i]]] if isword[i] else PH.IPA_SYMS[s[i]]
            if g3 is not None:
                colour, al = tcols[g3[i]], 0.6 + 0.4 * ALPHA[L]
            elif cm == 'highlight':
                bw = (glyphs.adv(c, fam, wgt, px) + px * 0.16) * sz
                bh = px * 1.22 * sz
                box = cc['box'][i].astype(np.float32)
                if rec is not None:
                    rec.append(('box', L, int(k[i]), X[i] - bw / 2, Y[i] - bh / 2, bw, bh, tuple(int(v) for v in box)))
                cv.rect(X[i] - bw / 2, Y[i] - bh / 2, bw, bh, box, 1.0)
                colour, al = cc['letter'][i].astype(np.float32), 1.0
            elif cm == 'sound':
                colour, al = cc['sound'][i].astype(np.float32), 0.55 + 0.45 * ALPHA[L]
            else:
                colour, al = fgc, ALPHA[L]
            if rec is not None:
                rec.append(('mark', L, int(k[i]), c, X[i], Y[i], size, tuple(int(v) for v in colour), al))
            glyphs.draw(cv, c, X[i], Y[i], fam, wgt, size, colour, al, 'center', 'middle')
