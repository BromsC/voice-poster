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


def test_marks_colour_type(td, report, tmp_path, capsys):
    """IPA symbols / colour modes / type go through the glyph_text Text TOP (fake: PIL) and change the poster."""
    env, c = td
    c.par.Demo.pulse()
    c.par.Previewwidth = 400
    env.step()
    s = c.op('vp_glue').module.studio(c)

    def draw():
        env.step()
        while s.busy():
            env.step()
        env.step()
        p, o = c.op('poster').image, c.op('overlay').image
        return (None if p is None else p.copy()), (None if o is None else o.copy())

    c.par.Organism = 'forms'
    base, ov = draw()
    type_px = int((ov[..., 3] > 0).sum()) if ov is not None else 0
    res = {}
    for marks, mode in (('dots', 'sound'), ('dots', 'three'), ('ipa', 'mono'), ('ipa', 'highlight'), ('ipa', 'sound'),
                        ('ipa', 'three')):
        c.par.Marks = marks
        c.par.Colormode = mode
        img, _ = draw()
        rgb = img[..., :3].astype(int)
        coloured = int((np.abs(rgb - rgb.mean(-1, keepdims=True)).max(-1) > 30).sum())
        res[marks + '/' + mode] = (not np.array_equal(img, base), coloured)
    c.par.Theme = 'ember'
    env.step()
    env.step()
    from vp_core import phonetics as PH
    from vp_core import params as PRM
    col1 = PRM.rgb_hex((c.par.Col1r.eval(), c.par.Col1g.eval(), c.par.Col1b.eval()))
    theme_ok = col1 == PH.THEMES['ember'][1][0]
    c.par.Col1r = 0.0
    c.par.Col1g = 0.0
    c.par.Col1b = 0.0
    env.step()
    env.step()
    custom = str(c.par.Theme.eval()) == 'custom'
    c.par.Ipaline = True
    c.par.Title = 'Röst|ɕ ʂ ŋ'
    _, ov2 = draw()
    type_px2 = int((ov2[..., 3] > 0).sum())
    c.par.Dpi = 50
    c.par.Format = 'A4'
    c.par.Exportpng.pulse()
    env.step()
    exp = os.path.join(str(tmp_path), 'exports')
    pngs = [f for f in os.listdir(exp) if f.endswith('.png')] if os.path.isdir(exp) else []
    out = capsys.readouterr().out
    errors = [ln for ln in out.splitlines() if 'error' in ln.lower() or 'missing' in ln.lower()]
    ok = (type_px > 500 and type_px2 > type_px and all(ch for ch, _ in res.values())
          and res['ipa/highlight'][1] > 500 and res['dots/three'][1] > 500 and res['ipa/mono'][1] < 50
          and theme_ok and custom and len(pngs) == 1 and not errors)
    report('Marks / Colour / Layout through glyph_text: dots sound / three, IPA mono / highlight / sound / three; '
           'Theme; IPA line; Export PNG',
           'type px %d -> %d with IPA line; ' % (type_px, type_px2)
           + ', '.join('%s changed %s coloured px %d' % (k, v[0], v[1]) for k, v in res.items())
           + '; theme ember -> Col1 %s (%s), custom %s; png %s; errors %s' % (col1, theme_ok, custom, pngs, errors[:3]),
           ok)
    assert ok


def test_live_mode_any_organism(td, report, tmp_path):
    """Live page with Forms: Go live -> mic on, container shows out_live, the poster follows the voice; the recorder
    takes each frame's slice once; Save live audio; Go live off; Exit live view."""
    env, c = td
    sig = signals.speech_bursts(n_bursts=3)
    env.mic = fake_td.chunker(sig['x'], signals.SR)
    c.par.Previewwidth = 300
    c.par.Organism = 'forms'
    c.par.Source = 'test'
    c.par.Liveevery = 2.0
    env.step()
    s = c.op('vp_glue').module.studio(c)
    s.lp.threaded = False                 # deterministic in the test (TD runs the recompute in a thread)
    ol = c.op('out_live')
    wired = ol is not None and ol.inputs and ol.inputs[0].name == 'compose'
    mic_off = not c.op('in_mic').par.active.eval()
    c.par.Live = True
    env.step()
    mic_on = bool(c.op('in_mic').par.active.eval())
    shows_live = c.par.top.eval().endswith('/out_live')
    frames = int(len(sig['x']) / signals.SR * fake_td.FPS)
    rec = c.op('recorder')
    for k in range(frames):
        env.step()
        if k == 10:
            rec.cook(force=True)          # TD cooking the recorder a second time in the same frame
    fed = s.lp.meter.fed_s
    chunks = s.lp.meter.chunks          # one per frame: the Go live frame + the loop (no repeated slice)
    dur = frames / fake_td.FPS
    img = c.op('poster').image
    grain = img is not None and float(img[..., 0].std()) > 3
    ups = s.lp.updates
    c.par.Livesave.pulse()
    env.step()
    saved = c.par.Voice.eval().startswith('live-')
    c.par.Live = False
    env.step()
    env.step()
    stopped = not s.lp.listening and not c.op('in_mic').par.active.eval() and s.lp_view
    c.par.Liveexit.pulse()
    env.step()
    env.step()
    back = c.par.top.eval().endswith('/out_poster') and not s.lp_view
    ok = wired and mic_off and mic_on and shows_live and chunks == frames + 1 and grain and ups >= 2 and saved \
        and stopped and back
    report('Live page (Forms): Go live -> mic on, viewer = out_live, poster recomputed from the mic; recorder cooked '
           'twice in a frame feeds once; Save live audio; Go live off; Exit live view',
           'out_live wired %s; mic %s -> %s; viewer out_live %s; fed %.2f s of %.2f s (%d slices, %d frames); '
           '%d updates, grain %s; '
           'saved %s; stopped %s; back %s' % (wired, not mic_off, mic_on, shows_live, fed, dur, chunks, frames + 1, ups, grain,
                                              c.par.Voice.eval(), stopped, back), ok)
    assert ok
