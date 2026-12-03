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
T = {'f32': np.float32, 'f64': np.float64, 'u8': np.uint8, 'i8': np.int8, 'i32': np.int32, 'u32': np.uint32,
     'i16': np.int16}


def _job():
    cases = [{'id': 'feat_' + s.replace(':', '_'), 'sound': s, 'dump': ['samples', 'feat']} for s in FEAT_CASES]
    for cid, (snd, params, var, _) in sorted(POSTER_CASES.items()):
        cases.append({'id': cid, 'sound': snd, 'params': params, 'variation': var,
                      'dump': ['samples', 'dots', 'png'], 'pngW': 600})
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
