"""Phase 2 glue in the fake TouchDesigner: parameter pages, organism-specific settings, voice library, poster TOPs,
playback, PNG export, recording, rebuild keeps the settings. (Fake API: proves the glue logic, not TD's names.)"""

import json
import os

import numpy as np
import pytest

import fake_td
import signals
from vp_core import params as PR

HERE = os.path.dirname(os.path.abspath(__file__))
BUILD = os.path.join(os.path.dirname(HERE), 'build_voice_poster.py')


def _text():
    with open(BUILD, encoding='utf-8') as fh:
        return fh.read()


@pytest.fixture
def td(tmp_path, capsys):
    env = fake_td.Env(project_folder=str(tmp_path))
    env.exec_script(_text())
    env.connect_par_exec()
    c = env.root.op('/project1/voice_poster')
    assert c is not None, capsys.readouterr().out
    env.step()
    return env, c


def _png_size(path):
    with open(path, 'rb') as fh:
        b = fh.read(24)
    return int.from_bytes(b[16:20], 'big'), int.from_bytes(b[20:24], 'big')


def _org_pars(c):
    return sorted(s[1] for s in PR.ORG_SPECIFIC if getattr(c.par, s[1]) is not None)


def test_pages_and_organism_visibility(td, report):
    env, c = td
    pages = [p.name for p in c.customPages]
    want = PR.PAGES + ['Input', 'Analysis', 'Debug']
    shown = {}
    for mode, _ in PR.ORGANISMS:
        c.par.Organism = mode
        env.step()
        shown[mode] = _org_pars(c)
    ok_vis = all(set(shown[m]) == {s[1] for s in PR.ORG_SPECIFIC if m in s[8]} for m in shown)
    # values survive hiding: change a Forms and a Bodies setting, switch around, come back
    c.par.Organism = 'forms'
    env.step()
    c.par.Fmthick = 0.9
    c.par.Organism = 'bodies'
    env.step()
    c.par.Bdround = 1.7
    c.par.Organism = 'forms'
    env.step()
    kept = abs(c.par.Fmthick.eval() - 0.9) < 1e-9 and c.par.Bdround is None
    c.par.Organism = 'bodies'
    env.step()
    kept = kept and abs(c.par.Bdround.eval() - 1.7) < 1e-9
    counts = ', '.join('%s %d' % (m, len(v)) for m, v in shown.items())
    report('pages Voices ... Output (+ Input, Analysis, Debug); Organism page shows only the selected organism',
           'pages %s; organism settings shown: %s; hidden values kept: %s' % (pages == want, counts, kept),
           pages == want and ok_vis and kept)
    assert pages == want and ok_vis and kept


def test_demo_voice_poster_play_export(td, report, tmp_path):
    env, c = td
    img0 = c.op('poster').image
    c.par.Demo.pulse()
    env.step()
    names = list(c.par.Voice.menuNames)
    img = c.op('poster').image
    grain = img is not None and img.shape == (1131, 800, 4) and float(img[..., 0].std()) > 5
    data = 'median f0' in c.op('voice_data').text
    # Forms poster drawn with grain (bottom-up rows: row 0 is the bottom of the poster)
    c.par.Animplay.pulse()
    cams, imgs = [], []
    for _ in range(40):
        env.step()
        cams.append(c.op('camera').par.sx.eval())
        imgs.append(c.op('poster').image.copy())
    s = c.op('vp_glue').module.studio(c)
    playing = s.playing and c.op('voice_out').par.active.eval() and c.op('voice_player').par.play.eval()
    grows = float(np.abs(imgs[-1].astype(float) - imgs[0].astype(float)).mean()) > 0.5
    c.par.Animstop.pulse()
    env.step()
    stopped = not s.playing and not c.op('voice_out').par.active.eval()
    c.par.Dpi = 50
    c.par.Format = 'A4'
    c.par.Exportpng.pulse()
    pngs = [f for f in os.listdir(os.path.join(str(tmp_path), 'exports')) if f.endswith('.png')]
    size = _png_size(os.path.join(str(tmp_path), 'exports', pngs[0])) if pngs else None
    c.par.Saveaudio.pulse()
    wavs = [f for f in os.listdir(os.path.join(str(tmp_path), 'exports')) if f.endswith('.wav')]
    ok = names == ['demo'] and grain and data and playing and grows and max(cams) > 1.0 and stopped and \
        size == (413, 585) and len(wavs) == 1
    report('Add demo voice -> Forms poster; Play grows it (camera pulse); Export PNG A4 @ 50 dpi; Save audio',
           'voices %s, poster %s grain %s; playing %s, grows %s, camera max %.3f, stop %s; png %s; wav %d'
           % (names, None if img is None else img.shape, grain, playing, grows, max(cams), stopped, size, len(wavs)),
           ok)
    assert ok
    assert img0 is not None


def test_record_select_rename_delete(td, report, tmp_path):
    env, c = td
    x = signals.speechlike(3.0, 48000) if hasattr(signals, 'speechlike') else None
    if x is None:
        t = np.arange(int(3.0 * 48000)) / 48000
        x = 0.3 * np.sin(2 * np.pi * 160 * t) * (0.5 + 0.5 * np.sin(2 * np.pi * 3 * t)) ** 2
    env.mic = fake_td.chunker(x, 48000)
    c.par.Autoplay = False
    c.par.Record = True
    for _ in range(int(3.0 * fake_td.FPS)):
        env.step()
    c.par.Record = False
    env.step()
    s = c.op('vp_glue').module.studio(c)
    e = s.entry()
    rec_ok = e is not None and e.stem.startswith('rec-') and abs(e.F.durSec - 3.0) < 0.6 if e and e.F else False
    c.par.Voicename = 'Caspar'
    side = json.load(open(e.path + '.json')) if e else {}
    renamed = side.get('name') == 'Caspar' and c.par.Voice.menuLabels == ['Caspar']
    c.par.Transcript = 'det här är en röst som växer'
    c.par.Suggest.pulse()
    kw = c.par.Keyword.eval()
    c.par.Delete.pulse()
    env.step()
    deleted = not s.entries and os.path.exists(os.path.join(str(tmp_path), 'voices', 'deleted', os.path.basename(e.path)))
    ok = rec_ok and renamed and kw == 'växer' and deleted
    report('Record 3 s from the mic -> new voice; rename (sidecar); Suggest keyword; Delete moves it away',
           'recorded %s (%.2f s); renamed %s; keyword %r; deleted %s'
           % (e.stem if e else None, e.F.durSec if e and e.F else 0, renamed, kw, deleted), ok)
    assert ok


def test_rebuild_keeps_settings(td, report, tmp_path):
    env, c = td
    c.par.Organism = 'forms'
    env.step()
    c.par.Fmthick = 0.33
    c.par.Variation = 7
    c.par.Tone = 'dark'
    c.par.Source = 'test'
    env.exec_script(_text())
    env.connect_par_exec()
    c2 = env.root.op('/project1/voice_poster')
    env.step()
    ok = c2 is not c and abs(c2.par.Fmthick.eval() - 0.33) < 1e-9 and c2.par.Variation.eval() == 7 and \
        c2.par.Tone.eval() == 'dark' and c2.par.Source.eval() == 'test'
    report('running the build again keeps the settings',
           'Fmthick %.2f, Variation %s, Tone %s, Source %s' % (c2.par.Fmthick.eval(), c2.par.Variation.eval(),
                                                              c2.par.Tone.eval(), c2.par.Source.eval()), ok)
    assert ok


def test_every_ported_organism_draws(td, report):
    env, c = td
    from vp_core import studio as ST
    c.par.Demo.pulse()
    env.step()
    res, imgs = [], {}
    for mode in ST.PORTED:
        c.par.Organism = mode
        env.step()
        s = c.op('vp_glue').module.studio(c)
        while s.busy():
            env.step()
        env.step()
        img = c.op('poster').image
        sd = float(img[..., 0].std()) if img is not None else 0
        imgs[mode] = img
        res.append((mode, sd))
    distinct = len({im.tobytes() for im in imgs.values()}) == len(imgs)
    ok = all(sd > 5 for _, sd in res) and distinct
    report('every ported organism draws a poster in TD (demo voice)',
           ', '.join('%s std %.1f' % r for r in res) + '; all different: %s' % distinct, ok)
    assert ok


def test_live_colonies(td, report, tmp_path):
    env, c = td
    sig = signals.speech_bursts(n_bursts=3)
    env.mic = fake_td.chunker(sig['x'], signals.SR)
    c.par.Previewwidth = 400
    c.par.Organism = 'bloom'
    c.par.Source = 'test'                 # analyser on the test signal: only the live flag keeps the mic on
    env.step()
    mic_off = not c.op('in_mic').par.active.eval()
    c.par.Live = True
    env.step()
    mic_on = bool(c.op('in_mic').par.active.eval())
    s = c.op('vp_glue').module.studio(c)
    for _ in range(int(len(sig['x']) / signals.SR * fake_td.FPS)):
        env.step()
    lv = s.live
    n, cells, mains = lv.count(), len(lv.cells), sum(1 for x in lv.cells if x['main'])
    img = c.op('poster').image
    grain = img is not None and float(img[..., 0].std()) > 3
    c.par.Dpi = 50
    c.par.Format = 'A4'
    c.par.Exportpng.pulse()
    pngs = [f for f in os.listdir(os.path.join(str(tmp_path), 'exports')) if f.startswith('live_')]
    c.par.Liveclear.pulse()
    env.step()
    cleared = lv.count() == 0
    c.par.Liveexit.pulse()
    env.step()
    env.step()
    exited = not s.live_view and not s.live_listening and not c.par.Live.eval() and \
        not c.op('in_mic').par.active.eval()
    mic_on = mic_on and mic_off
    ok = mic_on and n > 1000 and cells >= 2 and mains >= 1 and grain and len(pngs) == 1 and cleared and exited
    report('Live colonies: Live on (mic on) -> speech grows colonies; Export PNG; Clear; Exit live view',
           'mic %s; %d dots, %d cells (%d main), grain %s; png %s; cleared %s; exited %s'
           % (mic_on, n, cells, mains, grain, pngs, cleared, exited), ok)
    assert ok
