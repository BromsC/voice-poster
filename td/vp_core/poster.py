"""The poster: settings, seed, tone, dots of the selected organism (+ dust), and drawing them (web getDots,
renderFull, drawDots). No `td` imports.
"""

import math

import numpy as np

try:
    from . import jsmath as J
    from . import simcore as S
    from . import raster as R
    _PKG = True
except ImportError:                     # TouchDesigner: sibling Text DATs
    J = op('vp_jsmath').module          # noqa: F821
    S = op('vp_simcore').module         # noqa: F821
    R = op('vp_raster').module          # noqa: F821
    _PKG = False

AR = J.AR
ALPHA = J.ALPHA

# The web tool's settings (docs/index.html `P`) with their defaults.
DEFAULTS = {
    'layerAll': False, 'mode': 'growth',
    'growth': 1, 'chaos': 1, 'branch': 0.35, 'maxBranches': 12, 'seeds': 2, 'scatter': 0.5, 'avoid': 1, 'pitchAmp': 1,
    'weight': 1, 'tone': 'light', 'density': 1, 'dot': 1, 'depth': 0.6, 'contrast': 1.6, 'rough': 1, 'dust': 0.15,
    'font': 'Inter', 'typeScale': 0.7, 'title': 'Beckmans\nExamen 2027', 'info': 'Vårutställning\nStockholm',
    'showData': True,
    'sgLayout': 'linear', 'sgStyle': 'grain', 'sgScale': 'log', 'sgRotate': False, 'sgFlip': False, 'sgMirror': False,
    'sgSkipSilence': False, 'sgBands': 96, 'sgCols': 360, 'sgFmin': 80, 'sgFmax': 7000, 'sgRange': 60, 'sgGamma': 1.6,
    'sgThresh': 0.1, 'sgTilt': 4, 'sgTSmooth': 1, 'sgFSmooth': 0, 'sgSize': 0.75, 'sgMargin': 0.06, 'sgOffsetY': 0,
    'sgGap': 0.15, 'sgRows': 4, 'sgRowGap': 0.25, 'sgInner': 0.25, 'sgSweep': 360, 'sgStart': 0, 'sgLoud': 0,
    'sgWarpPitch': 0, 'sgWarpNoise': 0, 'sgWarpFreq': 4, 'sgJitter': 0.5,
    'bdRound': 1, 'bdLight': 0.7, 'bdDrift': 0.6, 'bdLayer': 1, 'bdShadow': 1, 'bdSoft': 1,
    'liveFade': 0.03, 'sens': 0.6, 'speakerGap': 3, 'mainSize': 1, 'mainTau': 12, 'satSize': 1, 'satSpread': 1,
    'chPlate': 'square', 'chMaterial': 'brass', 'chF1': 60, 'chQ': 60, 'chDrive': 'centre', 'chMemory': 'live',
    'chSand': 45, 'chHop': 1, 'chGain': 6, 'chHops': 3, 'chCreep': 1, 'chDrift': 1, 'chExposure': 'final', 'chRes': 1,
    'chFall': True, 'chPowder': False, 'chEdge': True,
    'fmThick': 0.4, 'fmRound': 0.45, 'fmTilt': 40, 'fmSpace': 0.7, 'fmSpread': 0.55, 'fmPersp': 0.5, 'fmLight': 0.85,
    'fmAO': 1.2, 'fmSoft': 1,
    'shTurns': 1.6, 'shExpand': 3, 'shOpen': 0.3, 'shTravel': 0.8, 'shTilt': 35, 'shRot': 0, 'shLight': 0.85, 'shAO': 1,
    'shRibs': 0.35,
    'fsPetals': 3, 'fsDepth': 0.8, 'fsTwist': 1, 'fsCenter': 0.18, 'fsLobes': 1, 'fsRings': 0.4, 'fsRim': 1,
    'fsLight': 0.5, 'fsSoft': 1,
    'marks': 'dots', 'ipaSize': 14, 'ipaDensity': 1, 'ipaWeight': '600', 'colorMode': 'mono', 'colorChroma': 1,
    'ipaLine': False, 'ipaSpread': 0.45, 'wordMix': 0.06, 'colorSymbol': 0.5,
    'threeBy': 'pitch', 'col1': '#0078bf', 'col2': '#ff48b0', 'col3': '#ffd400', 'threeDither': 0.35, 'colorKey': True,
    'autoplay': True, 'loop': False, 'speed': 1, 'glow': 0.6, 'trail': 0, 'pulse': 0.4, 'zoom': 0, 'liveSpec': True,
}
TONES = {'light': {'bg': '#f0eee9', 'fg': '#0e0e0e'}, 'dark': {'bg': '#0c0c0c', 'fg': '#efede8'}}
MODES = ['forms', 'bodies', 'bloom', 'fungus', 'chladni', 'spectro', 'growth', 'shell']   # menu order (organisms)
MODE_MODULES = {'forms': 'forms', 'bodies': 'bodies', 'bloom': 'colonies', 'fungus': 'fungus', 'chladni': 'chladni',
                'spectro': 'spectro', 'growth': 'branching', 'shell': 'shell'}
SIM_KEYS = ['layerAll', 'mode', 'growth', 'chaos', 'branch', 'maxBranches', 'seeds', 'scatter', 'avoid', 'pitchAmp',
            'weight', 'density', 'dot', 'depth', 'contrast', 'rough', 'dust']


def params(overrides=None):
    P = dict(DEFAULTS)
    if overrides:
        P.update(overrides)
    return P


class Voice:
    """A voice: its web features F + per-voice text (name, keyword, transcript)."""

    def __init__(self, F, name='', uid='', keyword='', transcript=''):
        self.F, self.name, self.uid, self.keyword, self.transcript = F, name, uid or name, keyword, transcript


def seed_for(voices, variation=0):
    key = '/'.join('%d|%s|%s' % (v.F.N, J.to_fixed(v.F.stats['medHz'], 1), J.to_fixed(v.F.stats['rate'], 2))
                   for v in voices)
    return (J.hash_str(key) ^ J.imul(variation + 1, 2654435761)) & J.M32


def tone(P, voice):
    t = P['tone']
    if t == 'auto':
        t = 'dark' if voice is not None and voice.F.stats['medHz'] < 165 else 'light'
    return TONES[t]


_MODS = {}


def _load_pkg(name):
    """Plain Python (tests): explicit relative imports (no dynamic imports in what goes into TD)."""
    if name == 'forms':
        from . import forms as m
    elif name == 'bodies':
        from . import bodies as m
    elif name == 'colonies':
        from . import colonies as m
    elif name == 'fungus':
        from . import fungus as m
    elif name == 'chladni':
        from . import chladni as m
    elif name == 'spectro':
        from . import spectro as m
    elif name == 'branching':
        from . import branching as m
    elif name == 'shell':
        from . import shell as m
    else:
        raise KeyError(name)
    return m


def organism(mode):
    name = MODE_MODULES[mode]
    m = _MODS.get(name)
    if m is None:
        m = _load_pkg(name) if _PKG else op('vp_' + name).module         # noqa: F821
        _MODS[name] = m
    return m


def sim_key(P, voices, variation):
    keys = SIM_KEYS + [k for k in P if k[:2] in ('sg', 'bd', 'fs', 'sh', 'fm', 'ch')]
    return repr(([P.get(k) for k in keys], variation, [v.uid for v in voices], [v.F.N for v in voices]))


class Dots:
    """getDots() result: 6 arrays (n, 4) of [x, y, size, t] + Chladni playback dots (or None)."""

    def __init__(self, levels, play=None, seed=1):
        self.levels, self.play, self.seed = levels, play, seed

    def count(self):
        return sum(len(a) for a in self.levels)


def get_dots(P, voices, variation=0):
    """All dots of the poster for these voices (the web's getDots())."""
    seed = seed_for(voices, variation) if voices else 1
    budget = 260000 * P['density'] / max(1, len(voices))
    sink = S.DotSink(P['depth'])
    play = S.DotSink(P['depth']) if P['mode'] == 'chladni' and P['chExposure'] == 'final' else None
    if voices:
        sim = organism(P['mode']).sim
        for k, v in enumerate(voices):
            if play is not None:
                sim(v.F, seed + k * 101, budget, sink, P, play=play)
            else:
                sim(v.F, seed + k * 101, budget, sink, P)
    # dust: sparse grain over the whole sheet
    rng = J.Mulberry32(seed ^ 0xabc)
    n = math.ceil(30000 * P['dust'])
    if n > 0:
        r = rng.take(4 * n).reshape(n, 4)
        sink.push_arrays(r[:, 0], r[:, 1] * AR, 0.0009 * P['dot'] * (0.5 + r[:, 2]), 0.0, r[:, 3] * 0.5)
    return Dots(sink.result(), play.result() if play is not None else None, seed)


def draw_dots_mono(cv, dots, W, colour, t0=-1.0, t1=1.0, pop=None):
    """drawDots() in mono: every grey level in the foreground colour at its alpha, squares >= minPx."""
    minPx = 1.5 if W > 2000 else 0.6
    for L, a in enumerate(dots):
        if not len(a):
            continue
        t = a[:, 3]
        m = (t > t0) & (t <= t1)
        if not m.any():
            continue
        d = a[m]
        s = np.maximum(minPx, d[:, 2] * W)
        if pop is not None:
            s = s * (1 + pop['amount'] * 2.5 * (1 - (pop['head'] - d[:, 3]) / pop['win']))
        cv.squares(d[:, 0] * W - s / 2, d[:, 1] * W - s / 2, s, colour, ALPHA[L])


def render_poster(P, voices, variation=0, W=600, H=None, dots=None, glyphs=None):
    """Full poster into a new Canvas (web renderFull): background, marks, type (type and symbols need a glyph
    source, see typeset.py)."""
    H = H or J.js_round(W * AR)
    v0 = voices[0] if voices else None
    col = tone(P, v0)
    cv = R.Canvas(W, H, col['bg'])
    if dots is None:
        dots = get_dots(P, voices, variation)
    if P['marks'] != 'ipa' and P['colorMode'] == 'mono':
        draw_dots_mono(cv, dots.levels, W, col["fg"])
    else:
        _mod('marks').draw(cv, dots.levels, W, P, v0, col, glyphs)
    if glyphs is not None:
        _mod('typeset').draw_type(cv, P, W, H, col, v0, seed_for(voices, variation) if voices else 1, glyphs,
                                  n_voices=len(voices))
    return cv


def _mod(name):
    if not _PKG:
        return op('vp_' + name).module                                   # noqa: F821
    if name == 'marks':
        from . import marks as m
    else:
        from . import typeset as m
    return m


_STOP = set(('och att det som för med den har inte till på var jag är vi kan ett men om så när hur vad eller från sig '
             'mig min mitt mina också bara sedan alltid kanske väldigt the and that this with have for are was you what '
             'about from they there their just really').split(' '))


def suggest_keyword(text):
    """The web's suggestKeyword: the longest word (>= 4 letters, not a stop word) of the transcript."""
    import re
    words = re.findall(r'[^\W\d_]+', (text or '').lower())
    words = [w for w in words if len(w) >= 4 and w not in _STOP]
    words.sort(key=lambda w: -len(w))
    return words[0] if words else ''
