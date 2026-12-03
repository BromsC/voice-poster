"""The generated TouchDesigner build script, run against a fake of the TD Python API (tests/fake_td.py).

This catches glue mistakes before Caspar runs it: the network is built, expressions evaluate, callbacks cook, audio
from each source reaches the analyser, nothing is lost between frames, pulses work and a failed build leaves nothing
behind. Real TD parameter names can only be confirmed inside TD (the build script reports unknown ones).
"""

import ast
import os
import re
import sys

import numpy as np
import pytest

import fake_td as F
import signals as S

TD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(TD, 'tools'))
import bundle  # noqa: E402

from vp_core import analysis as A  # noqa: E402

BUILD = os.path.join(TD, 'build_voice_poster.py')
NCH = len(A.SCALARS) + 1 + A.N_BANDS


def _text():
    with open(BUILD, encoding='utf-8') as fh:
        return fh.read()


def _build(capsys=None, **env_kw):
    env = F.Env(**env_kw)
    g = env.exec_script(_text())
    out = capsys.readouterr().out if capsys is not None else ''
    return env, env.root.op('/project1/voice_poster'), g, out


def _chans(c):
    an = c.op('analyzer')
    return {ch.name: ch[0] for ch in an.chans_}


# ---------------------------------------------------------------------------------------------------- bundle


def test_bundle_is_up_to_date(report):
    ok = bundle.generate() == _text()
    report('build_voice_poster.py == bundle.py output', 'identical' if ok else 'STALE', ok)
    assert ok, 'run python td/tools/bundle.py'


def test_fully_offline(report):
    """No networking import or URL anywhere in what goes into TouchDesigner (the generated file embeds it all)."""
    text = _text()
    g = {}
    exec(compile(text.replace('\nmain()\n', '\n'), 'build', 'exec'), g)     # load SOURCES without building
    found = []
    for name, src in list(g['SOURCES'].items()) + [('build_voice_poster.py', text)]:
        for node in ast.walk(ast.parse(src)):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module]
            found += ['%s: %s' % (name, m) for m in mods if m.split('.')[0] in bundle.FORBIDDEN]
        found += ['%s: %s' % (name, u) for u in re.findall(r'\w+://\S+', src)]
        found += ['%s: dynamic import' % name for _ in re.findall(r'__import__|importlib', src)]
    report('no network imports / URLs / dynamic imports', '%d found' % len(found), not found)
    assert not found, found


# ---------------------------------------------------------------------------------------------------- build


def test_build_creates_network(capsys, report):
    env, c, g, out = _build(capsys)
    assert c is not None, out
    want = ['vp_analysis', 'vp_debugview', 'vp_runtime', 'in_mic', 'in_file', 'in_test', 'in_switch', 'monitor',
            'analyzer', 'analyzer_callbacks', 'features', 'debug_view', 'debug_callbacks', 'frame_exec', 'par_exec']
    missing = [n for n in want if c.op(n) is None]
    sw = c.op('in_switch')
    ins = lambda n: [o.name for o in c.op(n).inputs]     # noqa: E731
    wired = ins('in_switch') == ['in_mic', 'in_file', 'in_test'] and ins('analyzer') == ['in_switch'] and \
        ins('features') == ['analyzer'] and ins('camera') == ['poster'] and \
        ins('compose') == ['overlay', 'camera'] and ins('out_poster') == ['compose'] and \
        ins('video_out') == ['out_poster'] and ins('voice_out') == ['voice_player'] and ins('recorder') == ['in_mic']
    names = [ch.name for ch in c.op('analyzer').chans_]
    report('ops created / wired (inputs named per connector, as TD needs)',
           '%d/%d ops, wiring %s; compose inputs %s, in_switch inputs %s'
           % (len(want) - len(missing), len(want), 'ok' if wired else 'WRONG', ins('compose'), ins('in_switch')),
           not missing and wired)
    report('analyser channels after first cook', '%d (expected %d), %d warnings' % (len(names), NCH, len(g['WARN'])),
           len(names) == NCH and not g['WARN'])
    assert not missing and wired
    assert names[:len(A.SCALARS)] == list(A.SCALARS) and names[-1] == 'spec47' and 'onsets_new' in names
    assert not g['WARN'], g['WARN']
    assert 'analyzer outputs %d channels: OK' % NCH in out
    # custom parameters
    for spec in g['_exec_module']('vp_runtime')['PAR_SPECS']:
        assert c.par.__getattr__(spec[1]) is not None, spec[1]
    assert c.par.Source.menuNames == ['mic', 'file', 'test'] and c.par.Source.eval() == 'mic'
    assert c.op('analyzer').par.callbacks.eval() == c.op('analyzer_callbacks').path
    assert c.par.top.eval() == c.op('out_poster').path
    assert c.op('in_file').par.playmode.eval() == 'sequential'
    assert c.op('par_exec').par.op.eval() == c.path and c.op('frame_exec').par.framestart.eval()
    # the DAT text is byte-identical to the repo sources
    with open(os.path.join(TD, 'vp_core', 'analysis.py'), encoding='utf-8') as fh:
        assert c.op('vp_analysis').text == fh.read()


def test_rebuild_and_default_callback_dats(capsys, report):
    """Running the script twice rebuilds cleanly; a TD build that auto-creates `<name>_callbacks` DATs also works."""
    env = F.Env(auto_callbacks=True)
    text = _text()
    env.exec_script(text)
    c1 = env.root.op('/project1/voice_poster')
    g = env.exec_script(text, 'build_voice_poster1')
    c2 = env.root.op('/project1/voice_poster')
    out = capsys.readouterr().out
    ok = c2 is not None and c2 is not c1 and len([k for k in env.project.children if k.startswith('voice_poster')]) == 1
    ok = ok and c2.op('analyzer_callbacks').text.startswith('# Script CHOP callbacks') and not g['WARN']
    report('run twice (+ auto-created callback DATs)', 'one fresh container, 0 warnings' if ok else out[-300:], ok)
    assert ok, out


def test_unknown_parameter_is_reported_not_fatal(capsys, report):
    env, c, g, out = _build(capsys, strict=True, missing={'audiodeviceinCHOP': {'bufferlength'},
                                                         'audiofileinCHOP': {'playmode'}})
    ok = c is not None and any('in_mic has no parameter "bufferlength"' in w and 'closest' in w for w in g['WARN'])
    ok = ok and len(_chans(c)) == NCH
    report('unknown TD parameter name', '%d warnings, build ok' % len(g['WARN']), ok)
    assert ok, out


def test_failed_build_leaves_nothing(capsys, report):
    env, c, g, out = _build(capsys, fail_create='scriptTOP')
    ok = c is None and 'BUILD FAILED' in out and 'Traceback' in out
    report('failed build', 'no half-built container, traceback printed' if ok else out[-300:], ok)
    assert ok


# ---------------------------------------------------------------------------------------------------- running


def _run(env, c, seconds):
    n = int(round(seconds * F.FPS))
    rows = []
    for _ in range(n):
        env.step()
        rows.append(_chans(c))
    return rows


def test_test_signal_sine(capsys, report):
    env, c, g, _ = _build(capsys)
    c.par.Source = 'test'
    c.par.Testfreq = 220.0
    c.par.Testlevel = -20.0
    rows = _run(env, c, 2.0)[60:]
    f0 = np.median([r['f0_hz'] for r in rows])
    lvl = np.median([r['level_db'] for r in rows])
    ok = abs(f0 - 220) < 0.5 and abs(lvl + 20) < 0.2 and all(r['voiced'] == 1 for r in rows)
    report('Source=test sine 220 Hz -20 dBFS', 'f0 %.2f Hz, level %.2f dBFS' % (f0, lvl), ok)
    assert ok


def test_test_signal_sweep_and_buzz(capsys, report):
    env, c, g, _ = _build(capsys)
    c.par.Source = 'test'
    c.par.Testsignal = 'sweep'
    rows = _run(env, c, 4.0)
    f0 = np.array([r['f0_hz'] for r in rows[30:]])
    ok_sweep = f0.min() > 95 and f0.max() < 420 and f0.max() / f0.min() > 3.0
    c.par.Testsignal = 'buzz'
    c.par.Testfreq = 150.0
    rows = _run(env, c, 1.0)[30:]
    f0b = np.median([r['f0_hz'] for r in rows])
    lvl = np.median([r['level_db'] for r in rows])
    ok_buzz = abs(f0b - 150) < 1.0 and abs(lvl + 20) < 0.5
    report('Source=test sweep / buzz', 'sweep %.0f-%.0f Hz, buzz f0 %.1f Hz at %.1f dBFS'
           % (f0.min(), f0.max(), f0b, lvl), ok_sweep and ok_buzz)
    assert ok_sweep and ok_buzz


@pytest.mark.parametrize('src,rate,chans', [('mic', 48000, 1), ('file', 44100, 2)])
def test_speech_through_td_matches_batch(src, rate, chans, capsys, report):
    """Speech fed frame by frame through in_switch -> analyzer: no onset lost, VAD/onsets identical to batch."""
    d = S.speech_bursts(sr=rate, seed=22)
    env, c, g, _ = _build(capsys)
    c.par.Source = src
    c.par.Debugview = False                     # speed; the panel is tested separately
    feed = F.chunker(d['x'], rate, chans)
    if src == 'mic':
        env.mic = feed
    else:
        env.file = feed
    secs = d['x'].size / rate
    rows = _run(env, c, secs)
    total_onsets = sum(r['onsets_new'] for r in rows)
    flags = sum(r['onset'] for r in rows)
    ref = A.analyze(d['x'], rate, viterbi=False)
    n_ref = int(ref.f['onset'].sum())
    vad_on = np.mean([r['vad'] for r in rows])
    ok = total_onsets == n_ref and flags <= total_onsets and abs(vad_on - ref.f['vad'].mean()) < 0.02
    report('%s %d Hz x%d via TD frames' % (src, rate, chans),
           'onsets %d (batch %d, %d syllables), VAD on %.0f%%' % (total_onsets, n_ref, len(d['onsets']),
                                                                  100 * vad_on), ok)
    assert ok


def test_debug_view_image(capsys, report):
    env, c, g, _ = _build(capsys)
    env.mic = F.chunker(S.vowel(180, 1.0)[0], 48000)
    _run(env, c, 1.0)
    img = c.op('debug_view').image
    ok = img is not None and img.shape == (720, 1280, 4) and img.dtype == np.uint8 and img[..., 3].min() == 255
    ok = ok and img.std() > 10
    report('debug_view image', '%s %s' % (None if img is None else img.shape, None if img is None else img.dtype), ok)
    assert ok
    cnt = c.op('debug_view').cook_count
    c.par.Debugview = False
    _run(env, c, 0.5)
    assert c.op('debug_view').cook_count == cnt     # off = not redrawn


def test_pulses_and_live_params(capsys, report):
    env, c, g, _ = _build(capsys)
    room = S.pink(6.0, 48000, -50.0)
    env.mic = F.chunker(room, 48000)
    _run(env, c, 0.5)
    c.par.Calibsecs = 1.0
    c.op('par_exec').module.onPulse(c.par.Calibrate)
    rows = _run(env, c, 1.5)
    cal = [r['calibrating'] for r in rows]
    ok_cal = cal[0] == 1 and cal[-1] == 0 and 0.9 < sum(cal) / F.FPS < 1.15
    floor = rows[-1]['noise_db']
    # live parameter: pitch max reaches the analyser
    c.par.Pitchmax = 500.0
    _run(env, c, 0.1)
    rt = c.op('vp_runtime').module.get(c.path)
    ok_par = rt.analyzer.p['f0_max'] == 500.0
    c.op('par_exec').module.onPulse(c.par.Reset)
    ok_reset = rt.analyzer is None
    _run(env, c, 0.1)
    c.op('par_exec').module.onPulse(c.par.Restart)
    ok_restart = c.op('in_file').par.cuepulse.pulses == 1
    b, a = A.highpass_coeffs(60.0, 48000)
    ref = 10 * np.log10(np.mean(A.Biquad(b, a).process(room)[48000:] ** 2))      # what the analyser hears
    ok = ok_cal and ok_par and ok_reset and ok_restart and abs(floor - ref) < 1.5
    report('Calibrate / Reset / Restart / live params', 'calibrating %.2f s, floor %.1f dB (room %.1f), params %s'
           % (sum(cal) / F.FPS, floor, ref, 'live' if ok_par else 'NOT APPLIED'), ok)
    assert ok


def test_runtime_edge_cases(report):
    from vp_core import runtime as R
    rt = R.Runtime('x')
    names, vals = rt.channels()
    assert len(names) == NCH and vals[A.SCALARS.index('silent')] == 1.0
    # TD stalled: a 3 s slice keeps only the newest second
    n = rt.feed(np.zeros((2, 3 * 48000)), 48000)
    assert n == 100
    # rate change recreates the analyser; non-audio rates are refused with a warning
    rt.feed(np.zeros(441), 44100)
    assert rt.sr == 44100
    assert rt.feed(np.zeros(60), 60) == 0 and 'NOT AUDIO' in rt.warning
    # several onsets inside one cook: onset = 1, onsets_new counts them
    x, times = S.click_train(8.0, 4.0, 30.0)
    rt2 = R.Runtime('y')
    total = rt2.feed(x[:48000], 48000)
    rt2.feed(x[48000:], 48000)
    _, v = rt2.channels()
    ns = len(A.SCALARS)
    ok = total == 100 and v[ns] >= 2 and v[A.SCALARS.index('onset')] == 1.0
    img = rt2.render(640, 360, flip=True)
    ok = ok and img.shape == (360, 640, 4) and np.array_equal(img[::-1], rt2.render(640, 360, flip=False))
    report('runtime: stall cap, rate change, onset aggregation, flip', 'onsets_new %d in one 3 s cook' % v[ns], ok)
    assert ok
