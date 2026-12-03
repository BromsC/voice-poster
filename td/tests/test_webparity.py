"""The TouchDesigner posters against the web tool (docs/index.html), same sound + settings.

td/tools/webref.js renders the web tool headlessly (Chromium via Playwright, like tools/render-test.js) and dumps what
the browser computed: the 16 kHz samples it analysed, the features, every dot, the poster PNG. The dumps are cached in
td/tests/webref/ (gitignored) and rebuilt when docs/index.html or the case list changes. Without node / Playwright
these tests are skipped.

Per organism the dots are compared either exactly (same random numbers, same order: identical arrays up to the last bit
of a sine / cosine) or, where the port draws with numpy in one go (3D stipple, Chladni sand), statistically: grain count per grey level, where the grain
lies (density map), and the poster image itself (downsampled difference and correlation).
"""

import hashlib
import json
import os
import shutil
import subprocess

import numpy as np
import pytest

from vp_core import poster as PO
from vp_core import simcore as S
from vp_core import webfeat as WF

HERE = os.path.dirname(os.path.abspath(__file__))
TD = os.path.dirname(HERE)
ROOT = os.path.dirname(TD)
CACHE = os.path.join(HERE, 'webref')

FEAT_CASES = ['demo', 'speech', 'hum', 'steady:180']
# id: (sound, params, variation, comparison)
POSTER_CASES = {
    'forms_demo': ('demo', {'mode': 'forms'}, 0, 'stat'),
    'forms_speech_v3': ('speech', {'mode': 'forms', 'fmPersp': 0.9, 'fmSoft': 0, 'density': 0.6, 'tone': 'dark',
                                   'fmTilt': 70, 'growth': 1.4}, 3, 'stat'),
    'forms_hum_auto': ('hum', {'mode': 'forms', 'tone': 'auto', 'fmRound': 1.0, 'fmSpread': 0.1, 'chaos': 2.5,
                               'dust': 0.6, 'dot': 2}, 1, 'stat'),
    'bodies_demo': ('demo', {'mode': 'bodies'}, 0, 'exact'),
    'bodies_speech_v2': ('speech', {'mode': 'bodies', 'bdLayer': 0.5, 'bdShadow': 2, 'scatter': 0.9, 'bdDrift': 1.2},
                         2, 'exact'),
    'bodies_hum_dark': ('hum', {'mode': 'bodies', 'tone': 'dark', 'bdRound': 1.6, 'bdSoft': 0.3, 'bdLight': 0.4, 'growth': 1.3,
                                'avoid': 0.2}, 5, 'exact'),
    'colonies_demo': ('demo', {'mode': 'bloom'}, 0, 'exact'),
    'colonies_speech_v4': ('speech', {'mode': 'bloom', 'growth': 2.2, 'chaos': 2.4, 'pitchAmp': 1.5, 'rough': 1.5,
                                      'weight': 2, 'contrast': 1.6}, 4, 'exact'),
    'fungus_demo': ('demo', {'mode': 'fungus'}, 0, 'exact'),
    'fungus_speech_v6': ('speech', {'mode': 'fungus', 'fsPetals': 0, 'fsTwist': -1.5, 'fsRings': 2, 'fsLobes': 2,
                                    'chaos': 2, 'fsLight': 0.2, 'fsSoft': 2, 'tone': 'dark'}, 6, 'exact'),
    'fungus_hum_v1': ('hum', {'mode': 'fungus', 'fsPetals': 9, 'fsDepth': 0.9, 'fsCenter': 0.4, 'fsRim': 2,
                              'growth': 1.4, 'pitchAmp': 2}, 1, 'exact'),
    'chladni_demo': ('demo', {'mode': 'chladni'}, 0, 'stat'),
    'chladni_speech_whole': ('speech', {'mode': 'chladni', 'chMemory': 'whole', 'chPlate': 'poster',
                                        'chMaterial': 'glass', 'chDrive': 'edge', 'chRes': 3}, 2, 'stat'),
    'chladni_hum_long': ('hum', {'mode': 'chladni', 'chExposure': 'long', 'chF1': 120, 'chQ': 30, 'chPowder': True,
                                 'chFall': False, 'chSand': 80}, 1, 'stat'),
    'chladni_steady_corner': ('steady:180', {'mode': 'chladni', 'chDrive': 'corner', 'chHops': 6, 'chGain': 12,
                                             'chEdge': False}, 0, 'stat'),
    'spectro_demo': ('demo', {'mode': 'spectro'}, 0, 'exact'),
    'spectro_rows_lines_mel': ('speech', {'mode': 'spectro', 'sgLayout': 'rows', 'sgRows': 3, 'sgStyle': 'lines',
                                          'sgScale': 'mel', 'sgMirror': True, 'sgSkipSilence': True, 'sgTSmooth': 2,
                                          'sgFSmooth': 1, 'sgLoud': 0.5, 'sgWarpPitch': 0.8, 'sgWarpNoise': 0.6},
                               3, 'near'),
    'spectro_polar_halftone': ('hum', {'mode': 'spectro', 'sgLayout': 'polar', 'sgStyle': 'halftone',
                                       'sgScale': 'linear', 'sgInner': 0.35, 'sgSweep': 300, 'sgStart': 30,
                                       'sgBands': 64, 'sgCols': 200, 'sgGamma': 1.2, 'sgThresh': 0.2}, 0, 'exact'),
    'spectro_rotate_flip': ('speech', {'mode': 'spectro', 'sgRotate': True, 'sgFlip': True, 'sgFmin': 200,
                                       'sgFmax': 5000, 'sgRange': 45, 'sgTilt': 0, 'sgSize': 0.9, 'sgOffsetY': 0.3,
                                       'rough': 2, 'sgJitter': 1.5, 'sgGap': 0.4}, 1, 'exact'),
    'branching_demo': ('demo', {'mode': 'growth'}, 0, 'exact'),
    'branching_speech_v5': ('speech', {'mode': 'growth', 'branch': 0.9, 'maxBranches': 20, 'seeds': 3, 'scatter': 1,
                                       'avoid': 2, 'chaos': 2.2, 'pitchAmp': 2, 'weight': 2.2, 'rough': 1.6}, 5,
                            'exact'),
    'branching_hum_dark': ('hum', {'mode': 'growth', 'growth': 1.8, 'seeds': 1, 'branch': 0.2, 'tone': 'dark'}, 2,
                           'exact'),
    'shell_demo': ('demo', {'mode': 'shell'}, 0, 'stat'),
    'shell_speech_v3': ('speech', {'mode': 'shell', 'shTurns': 3, 'shExpand': 2, 'shOpen': 0.1, 'shTravel': -1.5,
                                   'shTilt': 60, 'shRot': 120, 'shRibs': 1.4, 'chaos': 2, 'weight': 2}, 3, 'stat'),
    'shell_hum_flat': ('hum', {'mode': 'shell', 'shTravel': 0, 'shTilt': 5, 'shOpen': 0.6, 'shLight': 0.4, 'shAO': 2.5,
                               'growth': 1.6, 'pitchAmp': 2, 'tone': 'dark'}, 1, 'stat'),
}
# Layer all voices: id: (voices in order, params, variation)
LAYER_CASES = {
    'layer_bodies_3': (['demo', 'speech', 'hum'], {'mode': 'bodies', 'density': 0.6}, 1),
    'layer_branching_2': (['hum', 'speech'], {'mode': 'growth', 'seeds': 2, 'tone': 'dark'}, 0),
    'layer_spectro_2': (['speech', 'demo'], {'mode': 'spectro', 'sgLayout': 'rows', 'sgRows': 2}, 4),
}
# phonetics per sound: (sound, transcript)
PH_CASES = {'demo': ('demo', ''), 'speech': ('speech', 'hej det här är min röst, och den låter så här idag'),
            'hum': ('hum', ''), 'steady_180': ('steady:180', '')}
SPEECH_TR = 'det här är en röst som läser en kort text om ljud och form'
# marks: id -> (sound, params, variation, transcript, keyword). Exact organisms (same dots as the web).
MARK_CASES = {
    'mk_dots_sound': ('speech', {'mode': 'growth', 'colorMode': 'sound', 'density': 0.4}, 1, '', ''),
    'mk_dots_three_loud': ('hum', {'mode': 'fungus', 'colorMode': 'three', 'threeBy': 'loud', 'threeDither': 0.7,
                                   'density': 0.4, 'col1': '#2b1a6b', 'col2': '#e0245e', 'col3': '#ff9f1c'}, 0, '', ''),
    'mk_dots_highlight_dark': ('demo', {'mode': 'bloom', 'colorMode': 'highlight', 'tone': 'dark', 'colorChroma': 1.6,
                                        'colorSymbol': 0.9, 'ipaSpread': 0.9, 'density': 0.4}, 2, '', ''),
    'mk_ipa_mono': ('demo', {'mode': 'growth', 'marks': 'ipa'}, 0, '', ''),
    'mk_ipa_highlight_words': ('speech', {'mode': 'bloom', 'marks': 'ipa', 'colorMode': 'highlight', 'wordMix': 0.3,
                                          'ipaSize': 10, 'ipaSpread': 0.8, 'tone': 'dark', 'ipaWeight': '800'}, 3,
                               SPEECH_TR, ''),
    'mk_ipa_sound_keyword': ('hum', {'mode': 'bodies', 'marks': 'ipa', 'colorMode': 'sound', 'wordMix': 0.2,
                                     'ipaDensity': 2.5, 'ipaSize': 18, 'colorSymbol': 0.2, 'ipaWeight': '300'}, 1,
                             '', 'brummande'),
    'mk_ipa_three': ('speech', {'mode': 'spectro', 'marks': 'ipa', 'colorMode': 'three', 'ipaSize': 8,
                                'ipaDensity': 0.5, 'ipaSpread': 0.1}, 0, '', ''),
}
# type: id -> (sound, params, variation, transcript, keyword, name)
TYPE_CASES = {
    'ty_default': ('demo', {'mode': 'growth'}, 0, '', 'röst', 'demo'),
    'ty_three_key_ipaline': ('speech', {'mode': 'growth', 'colorMode': 'three', 'ipaLine': True, 'typeScale': 1.3,
                                        'title': 'Röst\nett\nprojekt', 'info': 'Beckmans\n2027\nStockholm'}, 2,
                             SPEECH_TR, '', 'Caspar'),
    'ty_highlight_ipaline_dark': ('hum', {'mode': 'growth', 'colorMode': 'highlight', 'ipaLine': True, 'tone': 'dark',
                                          'threeBy': 'loud', 'typeScale': 2}, 0, '', 'en mycket lång rubrik', 'hum'),
    'ty_sound_ipaline_loud': ('speech', {'mode': 'growth', 'colorMode': 'three', 'threeBy': 'loud', 'ipaLine': True,
                                         'ipaWeight': '300', 'typeScale': 0.4}, 0, '', 'ljud', 'speech'),
}
REC_JS = (
    "window.__recDraw = window.__recDraw || (fn => { const W = 600, H = Math.round(W * Math.SQRT2), "
    "cv = document.createElement('canvas'); cv.width = W; cv.height = H; const ctx = cv.getContext('2d'), num = [], "
    "txt = [], sty = [], si = new Map(), sid = s => { let i = si.get(s); if (i === undefined) { i = sty.length; "
    "si.set(s, i); sty.push(s); } return i; }; const ft = ctx.fillText.bind(ctx), fr = ctx.fillRect.bind(ctx), "
    "st = ctx.strokeText.bind(ctx), tx = t => txt.push([t, ctx.font, ctx.textAlign, ctx.textBaseline].join('\u0001')); "
    "ctx.fillText = (t, x, y) => { const m = ctx.getTransform(); num.push(0, m.a, m.e, m.f, ctx.globalAlpha, x, y, "
    "sid(ctx.fillStyle), parseFloat(ctx.letterSpacing) || 0, ctx.measureText(t).width); tx(t); ft(t, x, y); }; "
    "ctx.strokeText = (t, x, y) => { const m = ctx.getTransform(); num.push(2, m.a, m.e, m.f, ctx.globalAlpha, x, y, "
    "sid(ctx.strokeStyle), ctx.lineWidth, ctx.measureText(t).width); tx(t); st(t, x, y); }; "
    "ctx.fillRect = (x, y, w, h) => { const m = ctx.getTransform(); num.push(1, m.a, m.e, m.f, ctx.globalAlpha, x, y, "
    "sid(ctx.fillStyle), w, h); fr(x, y, w, h); }; fn(ctx, W, H); return { num: Float64Array.from(num), txt, sty }; });")
PH_EVAL = {
    'ph_sym': 'phonetics(v.feat).sym', 'ph_symB': 'phonetics(v.feat).symB', 'ph_man': 'phonetics(v.feat).man',
    'ph_pl1': 'phonetics(v.feat).pl1', 'ph_pl2': 'phonetics(v.feat).pl2', 'ph_vo': 'phonetics(v.feat).vo',
    'ph_lab': 'phonetics(v.feat).lab', 'ph_near': 'phonetics(v.feat).near', 'ph_counts': 'phonetics(v.feat).counts',
    'ph_cdf45': '(P.ipaSpread = 0.45, symDist(v.feat).cdf.slice())',
    'ph_cdf90': '(P.ipaSpread = 0.9, symDist(v.feat).cdf.slice())',
    'ph_cdf05': '(P.ipaSpread = 0.05, symDist(v.feat).cdf.slice())',
    'ph_seq': 'ipaSequence(v.feat).map(o => [o.c, o.fi, o.gap ? 1 : 0].join(" "))',
    'ph_tv_pitch': '(P.threeBy = "pitch", v.feat._tv = null, threeVal(v.feat).slice())',
    'ph_tv_loud': '(P.threeBy = "loud", v.feat._tv = null, threeVal(v.feat).slice())',
    'ph_cols': '(() => { const F = v.feat, out = []; for (const [cs, w, bg] of [[1, 0.5, "#f0eee9"], [1.7, 0.95, '
               '"#0c0c0c"], [0.3, 0, "#f0eee9"]]) { P.colorChroma = cs; P.colorSymbol = w; F._gp = null; '
               'const gp = glyphPal(F, bg); for (let fi = 0; fi < F.N; fi += 3) for (let s = fi % 7; s < 59; s += 7) '
               '{ const c = symColors(F, gp, fi, s); out.push([fi, s, cs, w, bg, c.sound, c.box, c.letter].join(" ")); } } '
               'return out; })()',
    'ph_words_idx': '(transcriptWords(v.feat, transcriptOf(v)).idx)',
    'ph_words': '(transcriptWords(v.feat, transcriptOf(v)).words)',
}
T = {'f32': np.float32, 'f64': np.float64, 'u8': np.uint8, 'i8': np.int8, 'i32': np.int32, 'u32': np.uint32,
     'i16': np.int16}


def _job():
    cases = [{'id': 'feat_' + s.replace(':', '_'), 'sound': s, 'dump': ['samples', 'feat']} for s in FEAT_CASES]
    for cid, (snd, params, var, _) in sorted(POSTER_CASES.items()):
        cases.append({'id': cid, 'sound': snd, 'params': params, 'variation': var,
                      'dump': ['samples', 'dots', 'png'], 'pngW': 600})
    for cid, (lay, params, var) in sorted(LAYER_CASES.items()):
        cases.append({'id': cid, 'sound': lay[0], 'layer': lay, 'params': dict(params, layerAll=True),
                      'variation': var, 'dump': ['dots']})
    for cid, (snd, tr) in sorted(PH_CASES.items()):
        cases.append({'id': 'ph_' + cid, 'sound': snd, 'transcript': tr, 'dump': ['samples'], 'eval': PH_EVAL})
    for cid, (snd, params, var, tr, kw) in sorted(MARK_CASES.items()):
        cases.append({'id': cid, 'sound': snd, 'params': params, 'variation': var, 'transcript': tr, 'keyword': kw,
                      'dump': ['samples', 'png'], 'pngW': 600,
                      'eval': {'rec': REC_JS + ' window.__R = __recDraw((ctx, W) => drawDots(ctx, getDots(), W, '
                                                'tone(v).fg, -1, 1)); __R.num', 'rec_txt': '__R.txt',
                               'rec_sty': '__R.sty'}})
    for cid, (snd, params, var, tr, kw, name) in sorted(TYPE_CASES.items()):
        cases.append({'id': cid, 'sound': snd, 'params': params, 'variation': var, 'transcript': tr, 'keyword': kw,
                      'name': name, 'notype': False, 'dump': ['samples', 'png'], 'pngW': 600,
                      'eval': {'rec': REC_JS + ' window.__R = __recDraw((ctx, W, H) => { const l = activeVoices(); '
                                                'drawType(ctx, W, H, tone(l[0]), l[0], seedFor(l)); }); __R.num',
                               'rec_txt': '__R.txt', 'rec_sty': '__R.sty'}})
    return {'out': CACHE, 'cases': cases}


def _stamp(job):
    h = hashlib.sha256(json.dumps(job, sort_keys=True).encode())
    for f in ('docs/index.html', 'td/tools/webref.js', 'tools/render-test.js'):
        with open(os.path.join(ROOT, f), 'rb') as fh:
            h.update(fh.read())
    return h.hexdigest()[:16]


@pytest.fixture(scope='session')
def webref():
    job = _job()
    stamp = _stamp(job)
    sf = os.path.join(CACHE, 'stamp.txt')
    if not (os.path.exists(sf) and open(sf).read() == stamp):
        if not shutil.which('node'):
            pytest.skip('node not installed: no web reference')
        if os.path.isdir(CACHE):
            shutil.rmtree(CACHE)
        os.makedirs(CACHE)
        jf = os.path.join(CACHE, 'job.json')
        with open(jf, 'w') as fh:
            json.dump(job, fh)
        r = subprocess.run(['node', os.path.join(TD, 'tools', 'webref.js'), jf], cwd=ROOT, capture_output=True,
                           text=True, timeout=900)
        if r.returncode != 0:
            pytest.skip('web reference failed (Playwright / Chromium missing?): ' + (r.stderr or r.stdout)[-400:])
        with open(sf, 'w') as fh:
            fh.write(stamp)

    class Ref:
        def meta(self, cid):
            with open(os.path.join(CACHE, cid + '.json')) as fh:
                return json.load(fh)

        def arr(self, cid, name):
            a = self.meta(cid)['arrays'][name]
            return np.fromfile(os.path.join(CACHE, a['file']), T[a['t']])

        def png(self, cid):
            from PIL import Image
            return np.asarray(Image.open(os.path.join(CACHE, cid + '.png')).convert('RGB')).astype(np.float64)
    return Ref()


@pytest.mark.parametrize('sound', FEAT_CASES)
def test_web_features_identical(webref, report, sound):
    cid = 'feat_' + sound.replace(':', '_')
    m = webref.meta(cid)
    F = WF.analyse(webref.arr(cid, 'samples'))
    worst, names = 0.0, ['loud', 'silent', 'pitchN', 'bright', 'flat', 'onset', 'spec', 'mag', 'hz', 'cen']
    for k in names:
        w = webref.arr(cid, 'F_' + k).astype(np.float64)
        p = getattr(F, k).astype(np.float64).ravel()
        assert w.size == p.size, k
        worst = max(worst, float(np.abs(w - p).max()))
    wf = m['json']['F']
    same_stats = all(abs(F.stats[k] - wf['stats'][k]) <= 1e-12 * max(1, abs(wf['stats'][k])) for k in wf['stats'])
    ok = worst == 0 and F.N == wf['N'] and F.pauses == wf['pauses'] and same_stats
    report('web analyse(%s): 10 features x %d frames, stats, pauses identical to the browser' % (sound, F.N),
           'max |diff| %.3g, stats %s, pauses %d' % (worst, 'equal' if same_stats else 'DIFFER', len(F.pauses)), ok)
    assert ok


def test_demo_voice_identical(webref, report):
    x = webref.arr('feat_demo', 'samples')
    d = WF.demo_buffer()
    diff = float(np.abs(d[:x.size].astype(np.float64) - x[:d.size]).max())
    report('demo voice (11 s synthetic) = the web demoBuffer()', 'max |diff| %.3g over %d samples' % (diff, d.size),
           diff == 0 and d.size == x.size)
    assert diff == 0


def _density(levels, nx=40):
    """Alpha-weighted dot count per cell of a nx x round(nx*sqrt 2) grid."""
    ny = int(round(nx * np.sqrt(2)))
    out = np.zeros((ny, nx))
    for L, a in enumerate(levels):
        a = a[np.isfinite(a[:, :2]).all(axis=1)] if len(a) else a       # Chladni: grains lost past an edge
        if not len(a):
            continue
        ix = np.clip((a[:, 0] * nx).astype(int), 0, nx - 1)
        iy = np.clip((a[:, 1] / np.sqrt(2) * ny).astype(int), 0, ny - 1)
        np.add.at(out, (iy, ix), PO.ALPHA[L])
    return out


def _ds(img, f=10):
    h, w = img.shape[0] // f * f, img.shape[1] // f * f
    return img[:h, :w].mean(2).reshape(h // f, f, w // f, f).mean((1, 3))


@pytest.mark.parametrize('cid', sorted(LAYER_CASES))
def test_layer_all_matches_web(webref, report, cid):
    """Layer all voices: every voice grows into the same poster (seed + k * 101, budget / voices)."""
    lay, params, var = LAYER_CASES[cid]
    m = webref.meta(cid)
    vs = [PO.Voice(WF.analyse(webref.arr(cid, 'lsamples%d' % i)), name=n) for i, n in enumerate(lay)]
    P = PO.params(dict(params, layerAll=True))
    seed = PO.seed_for(vs, var)
    d = PO.get_dots(P, vs, var)
    web = [webref.arr(cid, 'dots%d' % L).reshape(-1, 4) for L in range(6)]
    same = all(a.shape == b.shape and np.array_equal(a[:, 2:], b[:, 2:]) for a, b in zip(web, d.levels))
    pos = max([float(np.abs(a[:, :2] - b[:, :2]).max()) for a, b in zip(web, d.levels) if len(a) and
               a.shape == b.shape] or [0.0]) if same else 1.0
    ok = seed == m['json']['seed'] and same and pos < 1e-9
    report('Layer all voices %s (%s, %s, variation %d)' % (cid, ' + '.join(lay), params['mode'], var),
           'seed %s; %d dots %s (position |diff| <= %.1g)'
           % ('same' if seed == m['json']['seed'] else 'DIFFERS', sum(len(a) for a in web),
              'identical' if same else 'DIFFER', pos), ok)
    assert ok


@pytest.mark.parametrize('cid', sorted(POSTER_CASES))
def test_poster_matches_web(webref, report, cid):
    snd, params, var, how = POSTER_CASES[cid]
    m = webref.meta(cid)
    F = WF.analyse(webref.arr(cid, 'samples'))
    P = PO.params(params)
    P.update({'title': '', 'info': '', 'showData': False, 'typeScale': 0, 'ipaLine': False})
    v = PO.Voice(F, name=snd)
    seed = PO.seed_for([v], var)
    assert seed == m['json']['seed']
    d = PO.get_dots(P, [v], var)
    web = [webref.arr(cid, 'dots%d' % L).reshape(-1, 4) for L in range(6)]
    nw = [len(a) for a in web]
    npy = [len(a) for a in d.levels]
    if how == 'exact':
        # same dots in the same order; x / y may differ in the last bits (V8's Math.cos/sin vs numpy's; walkers add
        # them up over hundreds of steps): 1e-9 of the poster width = 1/300000 of a pixel at A3 300 dpi
        same = all(a.shape == b.shape and np.array_equal(a[:, 2:], b[:, 2:]) for a, b in zip(web, d.levels))
        pos = max([float(np.abs(a[:, :2] - b[:, :2]).max()) for a, b in zip(web, d.levels) if len(a) and
                   a.shape == b.shape] or [0.0]) if same else 1.0
        dots_ok = same and pos < 1e-9
        dots_msg = ('%d dots identical (size, grey, order; position |diff| <= %.1g)' % (sum(nw), pos) if dots_ok
                    else 'DIFFER (levels web %s, port %s)' % (nw, npy))
    elif how == 'near':
        # the browser's pow / log10 round one band edge the other way: the same grains, a few cells on a neighbouring
        # grey level or with one grain more / less. Dots matched as a set (>= 99.9 % identical), grey levels as
        # counts, image as for 'exact'
        allw = np.concatenate([a for a in web if len(a)])
        allp = np.concatenate([a for a in d.levels if len(a)])
        rw = {tuple(r) for r in np.round(allw, 9).tolist()}
        match = sum(1 for r in np.round(allp, 9).tolist() if tuple(r) in rw) / max(1, len(allw))
        rel = max(abs(a - b) / max(1, a) for a, b in zip(nw, npy))
        dots_ok = abs(len(allw) - len(allp)) <= 0.001 * len(allw) and match >= 0.999 and rel < 0.005
        dots_msg = '%d dots, %.3f %% identical; grey levels within %.2f %%' % (sum(nw), 100 * match, 100 * rel)
    else:
        tot_w, tot_p = sum(nw), sum(npy)
        rel = [abs(a - b) / max(1, a) for a, b in zip(nw, npy) if a > 500]
        dw, dp = _density(web), _density(d.levels)
        corr = float(np.corrcoef(dw.ravel(), dp.ravel())[0, 1])
        dots_ok = abs(tot_p - tot_w) / max(1, tot_w) < 0.02 and max(rel or [0]) < 0.05 and corr > 0.99
        dots_msg = 'grain %d vs web %d (%+.2f %%), worst level %.1f %%, density corr %.4f' % (
            tot_p, tot_w, 100 * (tot_p - tot_w) / max(1, tot_w), 100 * max(rel or [0]), corr)
    a = _ds(PO.render_poster(P, [v], var, W=600, dots=d).rgba_u8()[..., :3].astype(np.float64))
    b = _ds(webref.png(cid))
    mad = float(np.abs(a - b).mean())
    icorr = float(np.corrcoef(a.ravel(), b.ravel())[0, 1])
    if how in ('exact', 'near'):
        img_ok = mad < 1.5 and icorr > 0.999      # the browser composites in 8 bit: slightly darker where dense
        img_msg = 'image 600 px, 10x10 blocks: mean |diff| %.2f / 255, corr %.4f' % (mad, icorr)
    else:
        # the grain's own noise: the same poster with an independent stipple draw
        S.STIPPLE_SALT = 0x5EED
        try:
            c = _ds(PO.render_poster(P, [v], var, W=600).rgba_u8()[..., :3].astype(np.float64))
        finally:
            S.STIPPLE_SALT = 0
        mad0 = float(np.abs(a - c).mean())
        corr0 = float(np.corrcoef(a.ravel(), c.ravel())[0, 1])
        img_ok = mad < 1.5 * mad0 + 0.5 and icorr > corr0 - 0.01
        img_msg = ('image 600 px, 10x10 blocks vs web: mean |diff| %.2f / 255, corr %.4f; two grain draws of the port: '
                   '%.2f, %.4f' % (mad, icorr, mad0, corr0))
    report('%s: %s %s vs web (%s, variation %d)' % (cid, snd, json.dumps(params, separators=(',', ':')), how, var),
           '%s; %s' % (dots_msg, img_msg), dots_ok and img_ok)
    assert dots_ok and img_ok


# ------------------------------------------------------------------------------------ phonetics, marks, type
from vp_core import phonetics as PH            # noqa: E402
from vp_core import marks as MK                # noqa: E402
from vp_core import typeset as TY              # noqa: E402


def _glyphs():
    import sys
    sys.path.insert(0, HERE)
    from pil_glyphs import PILGlyphs
    return TY.Glyphs(PILGlyphs())


def _rgb(css):
    css = css.strip()
    if css.startswith('#'):
        return tuple(int(css[i:i + 2], 16) for i in (1, 3, 5))
    return tuple(int(float(x)) for x in css[css.index('(') + 1:css.index(')')].split(',')[:3])


def _json(m, name):
    return m['json'].get(name, [])                      # an empty list is dumped as an (empty) array


@pytest.mark.parametrize('cid', sorted(PH_CASES))
def test_phonetics_identical(webref, report, cid):
    snd, tr = PH_CASES[cid]
    rid = 'ph_' + cid
    m = webref.meta(rid)
    F = WF.analyse(webref.arr(rid, 'samples'))
    ph = PH.phonetics(F)
    bad = []
    for k in ('sym', 'symB', 'man', 'pl1', 'pl2', 'vo', 'near', 'counts'):
        w = webref.arr(rid, 'ph_' + k).astype(np.int64)
        if not np.array_equal(w, getattr(ph, k).astype(np.int64)):
            bad.append('%s (%d frames differ)' % (k, int((w != getattr(ph, k)).sum())) if w.size == getattr(ph, k).size
                       else k + ' size')
    if not np.array_equal(webref.arr(rid, 'ph_lab').reshape(-1, 3), ph.lab.astype(np.float32)):
        bad.append('lab')
    for nm, sp in (('ph_cdf45', 0.45), ('ph_cdf90', 0.9), ('ph_cdf05', 0.05)):
        w = webref.arr(rid, nm).reshape(F.N, -1)
        if not np.array_equal(w, PH.sym_dist(F, sp).astype(np.float32)):
            bad.append('%s (%d cells)' % (nm, int((w != PH.sym_dist(F, sp).astype(np.float32)).sum())))
    seq = ['%s %d %d' % (c, fi, 1 if g else 0) for c, fi, g in PH.ipa_sequence(F)]
    if seq != _json(m, 'ph_seq'):
        bad.append('ipa line')
    for by in ('pitch', 'loud'):
        if not np.array_equal(webref.arr(rid, 'ph_tv_' + by), PH.three_val(F, by).astype(np.float32)):
            bad.append('threeVal ' + by)
    rows = [r.split(' ') for r in _json(m, 'ph_cols')]
    ncol = 0
    for cs, w, bg in sorted({(r[2], r[3], r[4]) for r in rows}):
        sel = [r for r in rows if (r[2], r[3], r[4]) == (cs, w, bg)]
        fi = np.array([int(r[0]) for r in sel])
        s = np.array([int(r[1]) for r in sel])
        c = PH.sym_colors(F, {'colorChroma': float(cs), 'colorSymbol': float(w)}, fi, s, bg == '#0c0c0c')
        for j, key in enumerate(('sound', 'box', 'letter')):
            web = np.array([_rgb(r[5 + j]) for r in sel])
            ncol += int((web != c[key]).any(axis=1).sum())
    if ncol:
        bad.append('%d of %d symbol colours' % (ncol, 3 * len(rows)))
    words, idx = PH.transcript_words(F, tr, '')
    if words != _json(m, 'ph_words') or not np.array_equal(idx, webref.arr(rid, 'ph_words_idx').astype(np.int64)):
        bad.append('transcript words')
    ok = not bad
    report('phonetics(%s)%s: manner, voicing, places, symbols, CIELAB, phonetic mix (3 spreads), IPA line, 3-colour '
           'ranks, %d symbol colours%s = web' % (snd, ' + typed transcript' if tr else '', 3 * len(rows),
                                                 ', word timing' if tr else ''),
           ('%d frames identical; IPA line %d symbols; manner counts %s' % (F.N, len(seq), ph.counts.tolist())) if ok
           else 'DIFFER: ' + ', '.join(bad), ok)
    assert ok


def _web_rec(webref, cid):
    num = webref.arr(cid, 'rec').reshape(-1, 10)
    m = webref.meta(cid)
    return num, [t.split('\u0001') for t in _json(m, 'rec_txt')], _json(m, 'rec_sty')


def _font_px(font):
    return float([t for t in font.split(' ') if t.endswith('px')][0][:-2])


def _voice_for(webref, cid, snd, tr, kw, name=None):
    F = WF.analyse(webref.arr(cid, 'samples'))
    return PO.Voice(F, name=name if name is not None else snd, keyword=kw, transcript=tr)


@pytest.mark.parametrize('cid', sorted(MARK_CASES))
def test_marks_match_web(webref, report, cid):
    snd, params, var, tr, kw = MARK_CASES[cid]
    v = _voice_for(webref, cid, snd, tr, kw)
    P = PO.params(params)
    P.update({'title': '', 'info': '', 'showData': False, 'typeScale': 0, 'ipaLine': False})
    d = PO.get_dots(P, [v], var)
    col = PO.tone(P, v)
    G = _glyphs()
    rec = []
    cv = PO.R.Canvas(600, 849, col['bg'])
    MK.draw(cv, d.levels, 600, P, v, col, G, rec=rec)
    num, txt, sty = _web_rec(webref, cid)
    if P['marks'] != 'ipa':
        from collections import Counter
        rects = num[num[:, 0] == 1]
        web = Counter((round(r[5] + r[8] / 2, 3), round(r[6] + r[9] / 2, 3), _rgb(sty[int(r[7])])) for r in rects)
        port = Counter()
        fg = tuple(int(x) for x in PO.R.hex_rgb(col['fg']))
        tc = [tuple(int(x) for x in PO.R.hex_rgb(P[c])) for c in ('col1', 'col2', 'col3')] + [fg]
        for e in rec:
            a = d.levels[e[1]][e[2]]
            cc = [tc[g] for g in e[3]] if e[0] == 'dots3' else [fg if c[0] < 0 else tuple(int(x) for x in c)
                                                               for c in e[3]]
            for (x, y), c in zip(a[:, :2] * 600, cc):
                port[(round(x, 3), round(y, 3), c)] += 1
        same = sum((web & port).values())
        n = sum(web.values())
        ok_rec = same == n == sum(port.values())
        msg = '%d dots, %d with the same colour as the web' % (n, same)
    else:
        web = []
        k = 0
        while k < len(num):
            r = num[k]
            if r[0] == 1:                                    # highlight box (scaled about the mark)
                web.append(('box', r[2] + r[1] * r[5], r[3] + r[1] * r[6], r[1] * r[8], r[1] * r[9], _rgb(sty[int(r[7])])))
            else:
                t = txt.pop(0)
                web.append(('mark', t[0], r[2], r[3], _font_px(t[1]) * r[1], _rgb(sty[int(r[7])]), r[4]))
            k += 1
        port = [('box', e[3], e[4], e[5], e[6], e[7]) if e[0] == 'box' else ('mark', e[3], e[4], e[5], e[6], e[7], e[8])
                for e in rec]
        nb = sum(1 for e in web if e[0] == 'box')
        same = len(web) == len(port)
        wmax = 0.0
        if same:
            for a, b in zip(web, port):
                if a[0] != b[0]:
                    same = False
                    break
                if a[0] == 'mark':
                    # Chrome keeps the canvas transform in float32: positions agree to its rounding (~3e-5 px)
                    same &= a[1] == b[1] and abs(a[2] - b[2]) < 2e-3 and abs(a[3] - b[3]) < 2e-3 and \
                        abs(a[4] - b[4]) < 1e-6 * a[4] and a[5] == b[5] and abs(a[6] - b[6]) < 1e-6
                else:
                    # box width = the symbol's advance: Chrome and FreeType fall back to different fonts for
                    # symbols the face lacks (e.g. ʟ in Inter)
                    wmax = max(wmax, abs(a[3] - b[3]))
                    same &= abs(a[2] - b[2]) < 1.0 and abs(a[4] - b[4]) < 2e-3 and a[5] == b[5] and wmax < 1.5
        ok_rec = same
        nw = sum(1 for e in web if e[0] == 'mark' and len(e[1]) > 1)
        msg = ('%d marks (%d words%s) identical: symbol, position, size, colour, alpha%s' % (
            len(web) - nb, nw, ', %d highlight boxes' % nb if nb else '',
            '; box widths within %.2f px' % wmax if nb else '') if same else
            'DIFFER: web %d calls, port %d' % (len(web), len(port)))
    a = _ds(cv.rgba_u8()[..., :3].astype(np.float64))
    b = _ds(webref.png(cid))
    mad = float(np.abs(a - b).mean())
    icorr = float(np.corrcoef(a.ravel(), b.ravel())[0, 1])
    img_ok = icorr > (0.99 if P['marks'] != 'ipa' else 0.95)
    report('%s: %s %s vs web (variation %d%s)' % (cid, snd, json.dumps(params, separators=(',', ':'), ensure_ascii=False),
                                                  var, ', transcript' if tr else ', keyword "%s"' % kw if kw else ''),
           '%s; image 600 px, 10x10 blocks: mean |diff| %.2f / 255, corr %.4f' % (msg, mad, icorr), ok_rec and img_ok)
    assert ok_rec and img_ok


@pytest.mark.parametrize('cid', sorted(TYPE_CASES))
def test_type_matches_web(webref, report, cid):
    snd, params, var, tr, kw, name = TYPE_CASES[cid]
    v = _voice_for(webref, cid, snd, tr, kw, name)
    P = PO.params(params)
    d = PO.get_dots(P, [v], var)
    col = PO.tone(P, v)
    G = _glyphs()
    cv = PO.R.Canvas(600, 849, col['bg'])
    MK.draw(cv, d.levels, 600, P, v, col, G)
    rec = []
    TY.draw_type(cv, P, 600, 849, col, v, PO.seed_for([v], var), G, rec=rec)
    num, txt, sty = _web_rec(webref, cid)
    web = []
    k = 0
    while k < len(num):
        r = num[k]
        if r[0] == 1:
            web.append(('rect', _rgb(sty[int(r[7])]), r[5], r[6], r[8], r[9]))
        else:
            t = txt.pop(0)
            if r[0] == 2:                                   # knock-out: stroke + fill of the same text
                txt.pop(0)
                fam = t[1].split('px ', 1)[1].split(',')[0].strip('"')
                w0 = t[1].split(' ')[0]
                wgt = w0 if w0.isdigit() else '400'           # Chrome leaves out the normal weight
                web.append(('text', t[0], r[5], r[6], _font_px(t[1]), t[2], fam, wgt, num[k + 1][8], r[8]))
                k += 1
            else:
                web.append(('ipa', t[0], r[5], r[6], _font_px(t[1]), _rgb(sty[int(r[7])])))
        k += 1
    port = []
    for e in rec:
        if e[0] == 'rect':
            port.append(('rect', _rgb(e[1]) if isinstance(e[1], str) else tuple(e[1])) + tuple(e[2:]))
        elif e[0] == 'ipa':
            port.append(e[:5] + (_rgb(e[5]) if isinstance(e[5], str) else tuple(e[5]),))
        else:
            port.append(e)
    worst = {'width': 0.0}
    why = '' if len(web) == len(port) else 'web %d calls, port %d' % (len(web), len(port))
    for a, b in zip(web, port) if not why else ():
        if a[0] != b[0] or (a[0] != 'rect' and a[1] != b[1]):
            why = 'order: web %r, port %r' % (a[:2], b[:2])
            break
        if a[0] == 'text':
            # fixed anchors (margins) exact; the keyword and the colour-key labels sit where a measured width ends
            fixed = abs(a[2] - 36) < 1e-9 or abs(a[2] - 564) < 1e-9
            kwd = a[4] > 600 * 0.05
            dx = abs(a[2] - b[2])
            if not fixed:
                worst['width'] = max(worst['width'], dx)
            checks = [('x', dx <= (1e-6 if fixed else 6.0)), ('y', abs(a[3] - b[3]) <= 1e-6),
                      ('size', abs(a[4] - b[4]) <= (0.02 * a[4] if kwd else 1e-9)), ('align', a[5] == b[5]),
                      ('font', a[6] == b[6]), ('weight', a[7] == str(b[7])), ('tracking', abs(a[8] - b[8]) <= 0.02 * a[4]),
                      ('knock-out', abs(a[9] - b[9]) <= (0.02 * a[9] if kwd else 1e-6 * a[9]))]   # float32 in Chrome
        elif a[0] == 'rect':
            dx = abs(a[2] - b[2])
            worst['width'] = max(worst['width'], dx)
            checks = [('colour', a[1] == b[1]), ('x', dx < 8), ('y', abs(a[3] - b[3]) < 1e-6),
                      ('w', abs(a[4] - b[4]) < 1.5), ('h', abs(a[5] - b[5]) < 1e-6)]
        else:
            dx = abs(a[2] - b[2])
            worst['width'] = max(worst['width'], dx)
            checks = [('x', dx < 8), ('y', abs(a[3] - b[3]) < 1e-6), ('size', abs(a[4] - b[4]) < 1e-9),
                      ('colour', a[5] == b[5])]
        bad = [n for n, ok in checks if not ok]
        if bad:
            why = '%s of %r: web %r, port %r' % ('/'.join(bad), a[1], a[2:], b[2:])
            break
    ok_rec = not why
    a = _ds(cv.rgba_u8()[..., :3].astype(np.float64))
    b = _ds(webref.png(cid))
    mad = float(np.abs(a - b).mean())
    icorr = float(np.corrcoef(a.ravel(), b.ravel())[0, 1])
    img_ok = icorr > 0.95
    nt = sum(1 for e in web if e[0] == 'text')
    ni = sum(1 for e in web if e[0] == 'ipa')
    report('%s: type %s (keyword "%s", name "%s") vs web' % (cid, json.dumps(params, separators=(',', ':'),
                                                                             ensure_ascii=False), kw or tr, name),
           ('%d text lines, %d IPA-line symbols, %d boxes / key squares in the same order; texts, sizes, weights, '
            'alignment, knock-out identical; fixed positions exact, width-dependent x within %.1f px' % (
                nt, ni, len(web) - nt - ni, worst['width']) if ok_rec else
            'DIFFER: ' + why) +
           '; image 600 px, 10x10 blocks: mean |diff| %.2f / 255, corr %.4f' % (mad, icorr), ok_rec and img_ok)
    assert ok_rec and img_ok
