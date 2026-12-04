"""Live mode for every organism (vp_core/livepost.py): the microphone drives the poster.

Audio is fed as TouchDesigner delivers it (48 kHz, 800 samples per 60 fps frame); time is simulated (`now`) except
in the threaded test, which runs in real time."""

import time

import numpy as np

import signals
from vp_core import livepost as LP
from vp_core import poster as PO
from vp_core import studio as ST
from vp_core import webfeat as WF
from vp_core import audio_io as AIO

SR = signals.SR
N = SR // 60


def _run(lp, x, P, W=300, H=424, t=0.0, step=None):
    img = None
    for i in range(0, len(x), N):
        lp.feed(x[i:i + N], SR, P)
        t += 1 / 60
        img = lp.frame(P, 0, W, H, now=t)
        if step:
            step(t, img)
    return img, t


def test_to16k_matches_resampler(report):
    x = signals.speech_bursts(n_bursts=2)['x']
    a = LP.to16k(x, SR)
    b = WF.to_mono16k(x, SR)
    n = min(a.size, b.size)
    c = float(np.corrcoef(a[:n], b[:n])[0, 1])
    err = float(np.sqrt(np.mean((a[:n] - b[:n]) ** 2)) / np.sqrt(np.mean(b[:n] ** 2)))
    ok = c > 0.999 and err < 0.03 and abs(a.size - b.size) <= 1
    report('fast 48 kHz -> 16 kHz decimation (live) vs the windowed-sinc resampler (posters)',
           'corr %.5f, rel. rms error %.4f, lengths %d / %d' % (c, err, a.size, b.size), ok)
    assert ok


def test_rolling_updates_and_window(report):
    sig = signals.speech_bursts(n_bursts=8)
    P = PO.params({'mode': 'forms', 'liveWin': 6.0, 'liveEvery': 1.0})
    lp = LP.LivePoster(threaded=False)
    lp.start('rolling')
    secs = []
    img, t = _run(lp, sig['x'], P, step=lambda t, im: secs.append(lp.seconds()))
    dur = len(sig['x']) / SR
    std = float(img.img.std())
    ok = lp.updates >= dur / 1.0 * 0.5 and max(secs) <= 6.0 + 1.05 and std > 5 and lp.res is not None
    report('Rolling: speech (%.0f s) at 60 fps -> poster recomputed about every Liveevery (1 s), buffer <= window (6 s)'
           % dur, '%d updates, buffer max %.2f s, image std %.1f, last job %.0f ms'
           % (lp.updates, max(secs), std, lp.last_ms), ok)
    assert ok


def test_session_grows_and_stops_after_silence(report):
    sig = signals.speech_bursts(n_bursts=3)
    room = signals.pink(7.0, SR, -55.0, seed=5)
    P = PO.params({'mode': 'fungus', 'liveStop': 4.0, 'liveEvery': 1.0})
    lp = LP.LivePoster(threaded=False)
    lp.start('session')
    img, t = _run(lp, sig['x'], P)
    grown = lp.seconds()
    n_before = lp.updates
    img, t = _run(lp, room, P, t=t)
    stopped = not lp.listening and lp.ended_new and 'silence' in lp.ended
    # one more frame after the stop draws the final audio once, then nothing more happens
    for _ in range(5):
        t += 1 / 60
        img = lp.frame(P, 0, 300, 424, now=t)
    final = lp.updates
    for _ in range(120):
        t += 1 / 60
        lp.frame(P, 0, 300, 424, now=t)
    dur = len(sig['x']) / SR
    ok = stopped and abs(grown - dur) < 0.05 and n_before >= 3 and lp.updates == final and float(img.img.std()) > 5
    report('Session: keeps everything since Go live, stops by itself after 4 s of silence, then stays still',
           'buffer %.2f s after %.2f s of speech, %d updates while speaking, stopped %s (%s), updates after stop '
           'stay %d' % (grown, dur, n_before, stopped, lp.ended, lp.updates), ok)
    assert ok
    # Go live again after a session that stopped by itself starts empty
    lp.start('session')
    assert lp.res is None and lp.seconds() == 0


def test_every_organism_live(report):
    sig = signals.speech_bursts(n_bursts=2)
    res = []
    for mode, _ in [o for o in ST.PR.ORGANISMS]:
        P = PO.params({'mode': mode, 'liveEvery': 2.0})
        lp = LP.LivePoster(threaded=False)
        lp.start('rolling')
        img, _ = _run(lp, sig['x'], P, W=240, H=339)
        res.append((mode, lp.updates, float(img.img.std())))
    ok = all(u >= 1 and s > 3 for _, u, s in res)
    report('Every organism draws a live poster from the mic', ', '.join('%s %d upd std %.0f' % r for r in res), ok)
    assert ok


def test_grow_and_fade_transitions(report):
    sig = signals.speech_bursts(n_bursts=3)
    out = {}
    for tr in ('grow', 'fade'):
        P = PO.params({'mode': 'growth', 'liveTrans': tr, 'liveEvery': 1.0, 'liveXfade': 0.5})
        lp = LP.LivePoster(threaded=False)
        lp.start('session')
        f0s, changes = [], []
        prev = [None]

        def step(t, im):
            if lp.res is not None:
                f0s.append(lp.res.f0)
            if prev[0] is not None and im is not prev[0]:
                changes.append(float(np.abs(im.img - prev[0].img).mean()))
            prev[0] = im
        _run(lp, sig['x'], P, step=step)
        out[tr] = (min(f0s), max(f0s), len([c for c in changes if c > 0]), max(changes))
    g, f = out['grow'], out['fade']
    ok = g[1] > 0.5 and g[1] < 1.0 and f[0] == 1.0 and g[2] > 20 and f[2] > 5 and max(g[3], f[3]) < 60
    report('Transitions: Grow shows the known part at once and grows the new sound in; Crossfade blends',
           'grow: head fraction up to %.2f, %d changing frames, max step %.1f / 255; fade: f0 %.1f, %d changing frames,'
           ' max step %.1f / 255' % (g[1], g[2], g[3], f[0], f[2], f[3]), ok)
    assert ok


def test_threaded_keeps_frames_fast(report):
    sig = signals.speech_bursts(n_bursts=3)
    P = PO.params({'mode': 'bodies', 'liveEvery': 0.5})
    lp = LP.LivePoster(threaded=True)
    lp.start('rolling')
    worst, frames = 0.0, 0
    t_end = time.perf_counter() + len(sig['x']) / SR
    i = 0
    while time.perf_counter() < t_end:
        lp.feed(sig['x'][i:i + N], SR, P)
        i += N
        a = time.perf_counter()
        lp.frame(P, 0, 400, 566)
        dt = time.perf_counter() - a
        worst = max(worst, dt) if frames > 3 else worst
        frames += 1
        time.sleep(max(0.0, 1 / 60 - dt))
    lp.wait()
    lp.frame(P, 0, 400, 566)
    ok = lp.updates >= 2 and worst < 0.25
    report('Background recompute (Bodies, slowest organism): the main thread stays responsive',
           '%d updates in %.1f s real time, job %.0f ms, worst main-thread frame %.0f ms (%d frames)'
           % (lp.updates, len(sig['x']) / SR, lp.last_ms, worst * 1000, frames), ok)
    assert ok


def test_silent_mic_and_gate(report):
    P = PO.params({'mode': 'forms'})
    lp = LP.LivePoster(threaded=False)
    lp.start('rolling')
    _run(lp, np.zeros(int(3.5 * SR)), P)
    warn = lp.meter.silent_mic
    room = signals.pink(3.0, SR, -65.0, seed=7)
    _run(lp, room, P)
    ok = warn and not lp.meter.silent_mic and lp.updates == 0 and lp.res is None and lp.voiced_s == 0
    report('Mic that sends only zeros -> warning after 3 s; room tone under the voice threshold -> no poster',
           'warning %s (then cleared by real audio: %s), updates %d, voiced %.2f s, meter %.1f dBFS'
           % (warn, not lp.meter.silent_mic, lp.updates, lp.voiced_s, lp.meter.db), ok)
    assert ok


def test_studio_live_save_and_export(tmp_path, report):
    s = ST.Studio()
    s.lp.threaded = False
    s.set_folder(str(tmp_path / 'voices'))
    sig = signals.speech_bursts(n_bursts=2)
    P = PO.params({'mode': 'shell', 'liveMode': 'session'})
    s.live_go('shell', 'session')
    t = 0.0
    for i in range(0, len(sig['x']), N):
        s.live_feed(sig['x'][i:i + N], SR, P)
        t += 1 / 60
        s.frame(P, 0, 300, 424, now=t)
    ov = s.overlay(P, 300, 424)
    meter = float(ov.A.max()) > 0.5
    s.live_off()
    png = s.export_png(P, 0, str(tmp_path / 'live.png'), 210, 297, dpi=25)
    e = s.live_save()
    x, sr = AIO.read_audio(e.path)
    dur = len(sig['x']) / SR
    s.live_leave()
    back = not s.lp_view and not s.in_live_view(P)
    ok = meter and e is not None and abs(x.shape[-1] / sr - dur) < 0.05 and back and png and \
        s.entry().stem.startswith('live-')
    report('Studio: Go live (Shell, session) -> meter in the overlay; stop; Export PNG of the live poster; '
           'Save live audio as a voice; Exit live view',
           'meter %s; png %s; saved %s (%.2f s of %.2f s); back to the poster %s'
           % (meter, bool(png), e.stem if e else None, x.shape[-1] / sr, dur, back), ok)
    assert ok
