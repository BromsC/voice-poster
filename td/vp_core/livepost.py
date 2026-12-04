"""Live mode for every organism: the microphone drives the poster (no `td` imports, tested with pytest).

The organisms are whole-voice simulations (0.1-1 s per poster), so live mode recomputes the poster from the recent
microphone audio every `liveEvery` seconds in a background thread and blends each new poster in:
- rolling: the poster is always drawn from the last `liveWin` seconds (it keeps reshaping while you talk);
- session: the poster is drawn from everything since Go live, grows while you talk and stops by itself after
  `liveStop` seconds of silence (or at MAX_SESSION seconds).
Transitions: 'grow' (the part of the voice already shown appears at once, the new sound grows in over the update
interval, like Play) or 'fade' (crossfade over `liveXfade` s).

Colonies keep their own real-time live mode (colonies.Live, per frame); MicMeter is shared by both.
"""

import math
import threading
import time

import numpy as np

try:
    from . import webfeat as WF
    from . import poster as PO
    from . import raster as R
    from . import marks as MK
except ImportError:                     # TouchDesigner: sibling Text DATs
    WF = op('vp_webfeat').module        # noqa: F821
    PO = op('vp_poster').module         # noqa: F821
    R = op('vp_raster').module          # noqa: F821
    MK = op('vp_marks').module          # noqa: F821

MAX_SESSION = 90.0          # seconds of audio a session keeps
ZERO_WARN_S = 3.0           # this long of exact digital silence -> the mic is not delivering audio
DEFAULTS = {'liveMode': 'rolling', 'liveWin': 10.0, 'liveEvery': 1.5, 'liveTrans': 'grow', 'liveXfade': 0.6,
            'liveGate': -50.0, 'liveGain': 0.0, 'liveStop': 4.0, 'liveType': False, 'liveMeter': True}
MIC_HELP = ('MIC SENDS SILENCE: allow TouchDesigner in System Settings > Privacy & Security > Microphone, '
            'then check the in_mic device menu')


def opt(P, k):
    return P.get(k, DEFAULTS[k])


class MicMeter:
    """Level of the incoming microphone audio + detection of a mic that delivers only zeros."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.db = -120.0            # smoothed RMS level (dBFS) of the latest chunks
        self.peak = 0.0
        self.fed_s = 0.0            # seconds of audio received
        self.zero_s = 0.0           # seconds of exact zeros in a row
        self.sr = None
        self.chunks = 0
        self.warned = False

    def feed(self, x, sr):
        """x: mono float samples (after gain). Returns the chunk's RMS level in dBFS."""
        n = x.size
        if not n or not sr:
            return -120.0
        self.sr = float(sr)
        self.chunks += 1
        dur = n / self.sr
        self.fed_s += dur
        pk = float(np.max(np.abs(x)))
        self.zero_s = self.zero_s + dur if pk == 0.0 else 0.0
        db = 10 * math.log10(float(x @ x) / n + 1e-12)
        self.db = db if db > self.db else self.db * 0.85 + db * 0.15
        self.peak = max(pk, self.peak * 0.9)
        return db

    @property
    def silent_mic(self):
        return self.zero_s >= ZERO_WARN_S


def mono(x):
    x = np.asarray(x, np.float64)
    if x.ndim == 2:
        x = x.mean(axis=0) if x.shape[0] else np.zeros(0)
    return x


class Result:
    """One live poster: the features, the voice, the dots and (dots-only marks) the pre-drawn head layer."""

    def __init__(self, F, voice, dots, key, f0, secs, ms):
        self.F, self.voice, self.dots, self.key, self.f0, self.secs, self.ms = F, voice, dots, key, f0, secs, ms
        self.head = None            # transparent Canvas: every mark with t <= f0 (None: draw on the main thread)
        self.head_key = None


def to16k(x, sr):
    """Mono audio -> 16 kHz float32 for analyse(). 32 / 48 / 96 kHz (whole multiples): a 127-tap windowed-sinc
    low-pass + decimation (a few ms; the general resampler takes ~0.4 s for 10 s of 48 kHz). Other rates: webfeat."""
    k = sr / WF.SR
    if abs(k - round(k)) > 1e-9 or round(k) < 2:
        return WF.to_mono16k(x, sr)
    k = int(round(k))
    n = np.arange(-63, 64)
    fc = 0.97 / k
    h = fc * np.sinc(fc * n) * (0.42 + 0.5 * np.cos(np.pi * n / 64) + 0.08 * np.cos(2 * np.pi * n / 64))
    y = np.convolve(np.asarray(x, np.float64), h / h.sum(), mode='same')[::k]
    if y.size < WF.WIN:
        y = np.concatenate([y, np.zeros(WF.WIN - y.size)])
    return y.astype(np.float32)


def compute(x, sr, P, variation, f0, W, H, draw=True):
    """Audio snapshot -> Result. Runs in the worker thread: pure numpy, never touches TouchDesigner."""
    t0 = time.perf_counter()
    F = WF.analyse(to16k(x, sr))
    v = PO.Voice(F, name='Live', uid='live')
    d = PO.get_dots(P, [v], variation)
    res = Result(F, v, d, None, f0, x.size / float(sr), 0.0)
    if draw and P['marks'] != 'ipa':            # IPA symbols need the Text TOP: drawn on the main thread
        res.head = head_layer(res, P, W, H, None)
        res.head_key = render_key(P, W, H)
    res.ms = (time.perf_counter() - t0) * 1000
    return res


def head_layer(res, P, W, H, glyphs):
    cv = R.Canvas(W, H, transparent=True)
    MK.draw(cv, res.dots.levels, W, P, res.voice, PO.tone(P, res.voice), glyphs, -1.0, res.f0)
    return cv


def render_key(P, W, H):
    return (W, H, P['tone'], MK.mark_key(P, None))


class LivePoster:
    """Microphone buffer + background recompute + the blended live image."""

    def __init__(self, threaded=True):
        self.threaded = threaded
        self.meter = MicMeter()
        self.listening = False
        self.mode = 'rolling'
        self.ended = ''             # why a session stopped by itself
        self.ended_new = False      # set when it happens; the TD glue reports it once
        self.updates = 0
        self.last_ms = 0.0
        self._lock = threading.Lock()
        self._job = None            # running worker thread
        self._done = None           # finished Result (or Exception) waiting for the main thread
        self.clear()

    # ------------------------------------------------------------------ control
    def clear(self):
        self._chunks, self._n, self.sr = [], 0, None
        self.voiced_s = 0.0         # seconds above the voice threshold since Go live / Clear
        self.since_voice = 0.0      # seconds since the level was last above the threshold
        self._pow = 0.0             # smoothed power for the voice threshold
        self._snap_voiced = -1.0    # voiced_s at the last snapshot
        self._snap_n = 0            # total samples fed at the last snapshot
        self._fed_n = 0             # total samples ever fed (rolling buffer drops old ones)
        self._last_job = -1e9
        self.res = None             # the result on screen
        self.prev = None            # opaque Canvas of the previous image (fades out)
        self.t_res = 0.0            # when self.res arrived
        self.tail = None            # transparent Canvas: new marks growing in
        self.tailT = 0.0
        self._img, self._img_key = None, None
        self.ended = ''

    def start(self, mode):
        """Go live. A different mode, or a session that stopped by itself, starts from an empty poster; a paused
        one carries on."""
        if mode != self.mode or (mode == 'session' and self.ended):
            self.clear()
        self.mode = mode
        self.listening = True
        self.ended = ''

    def stop(self, why=''):
        self.listening = False
        if why:
            self.ended = why
            self.ended_new = True

    def busy(self):
        return self._job is not None

    def wait(self, timeout=30.0):
        """Tests: block until the running job is done."""
        j = self._job
        if j is not None and hasattr(j, 'join'):
            j.join(timeout)

    # ------------------------------------------------------------------ audio
    def feed(self, x, sr, P):
        """New microphone samples (any channels). Keeps the rolling window / session buffer."""
        x = mono(x)
        if x.size == 0:
            return
        g = opt(P, 'liveGain')
        if g:
            x = x * 10 ** (g / 20.0)
        db = self.meter.feed(x, sr)
        if not self.listening:
            return
        sr = float(sr)
        if self.sr is not None and abs(sr - self.sr) > 0.5:
            self._chunks, self._n = [], 0             # sample rate changed: start a new buffer
        self.sr = sr
        self._chunks.append(x.astype(np.float32))
        self._n += x.size
        self._fed_n += x.size
        dur = x.size / sr
        # the voice threshold looks at the level smoothed over ~0.15 s (room noise peaks in single chunks don't count)
        k = min(1.0, dur / 0.15)
        self._pow = self._pow * (1 - k) + 10 ** (db / 10.0) * k
        if 10 * math.log10(self._pow + 1e-12) > opt(P, 'liveGate'):
            self.voiced_s += dur
            self.since_voice = 0.0
        else:
            self.since_voice += dur
        cap = opt(P, 'liveWin') if self.mode == 'rolling' else MAX_SESSION
        keep = int(cap * sr)
        if self._n > keep + sr:                       # trim in chunks, not every frame
            self._compact()
            a = self._chunks[0]
            self._chunks = [a[-keep:]]
            self._n = self._chunks[0].size
        if self.mode == 'session':
            st = opt(P, 'liveStop')
            if self._fed_n / sr >= MAX_SESSION:
                self.stop('session full (%d s)' % MAX_SESSION)
            elif st > 0 and self.voiced_s > 0.5 and self.since_voice >= st:
                self.stop('%.0f s of silence' % st)

    def _compact(self):
        if len(self._chunks) > 1:
            self._chunks = [np.concatenate(self._chunks)]

    def audio(self, P=None):
        """The audio the next poster is drawn from (float32 mono, sample rate)."""
        if not self._chunks:
            return np.zeros(0, np.float32), self.sr
        self._compact()
        x = self._chunks[0]
        if self.mode == 'rolling' and P is not None and self.sr:
            x = x[-int(opt(P, 'liveWin') * self.sr):]
        return x, self.sr

    def seconds(self):
        return self._n / self.sr if self.sr else 0.0

    # ------------------------------------------------------------------ recompute
    def sim_key(self, P, variation):
        return repr((PO.sim_key(P, [], variation), P['marks'] == 'ipa'))

    def _want_job(self, P, variation, now):
        if self._job is not None or not self._chunks or self.voiced_s <= 0.2:
            return False
        key = self.sim_key(P, variation)
        changed = self.res is None or self.res.key != key
        fresh = self.voiced_s > self._snap_voiced + 0.05 or (self.mode == 'session' and self._fed_n != self._snap_n
                                                               and not self.listening)
        if not self.listening:
            return changed or (fresh and self.mode == 'session')       # a stopped session draws its last audio once
        return (fresh and now - self._last_job >= opt(P, 'liveEvery')) or changed

    def _start_job(self, P, variation, W, H, now):
        x, sr = self.audio(P)
        if x.size < sr * 0.3:
            return
        new_s = (self._fed_n - self._snap_n) / sr
        secs = x.size / sr
        f0 = min(1.0, max(0.0, 1.0 - new_s / secs)) if self.res is not None else 0.0
        if opt(P, 'liveTrans') != 'grow':
            f0 = 1.0
        self._snap_voiced, self._snap_n, self._last_job = self.voiced_s, self._fed_n, now
        key = self.sim_key(P, variation)
        P = dict(P)
        x = x.copy()

        def work():
            try:
                r = compute(x, sr, P, variation, f0, W, H)
                r.key = key
            except Exception as e:          # reported by the main thread
                r = e
            with self._lock:
                self._done = r

        if self.threaded:
            th = threading.Thread(target=work, name='voice_poster_live', daemon=True)
            self._job = th
            th.start()
        else:
            self._job = True
            work()

    def _collect(self, P, W, H, glyphs, now):
        with self._lock:
            r, self._done = self._done, None
        if r is None:
            return None
        self._job = None
        if isinstance(r, Exception):
            raise r
        if r.head is None or r.head_key != render_key(P, W, H):
            r.head = head_layer(r, P, W, H, glyphs)
            r.head_key = render_key(P, W, H)
        self.prev = self._img
        self.res = r
        self.t_res = now
        self.tail = R.Canvas(W, H, transparent=True)
        self.tailT = r.f0
        self.updates += 1
        self.last_ms = r.ms
        return r

    # ------------------------------------------------------------------ the image
    def frame(self, P, variation, W, H, glyphs=None, now=None):
        """The live image for this frame (opaque Canvas). Starts / collects background jobs."""
        now = time.perf_counter() if now is None else now
        got = self._collect(P, W, H, glyphs, now)
        if self._want_job(P, variation, now):
            self._start_job(P, variation, W, H, now)
            if not self.threaded:
                got = self._collect(P, W, H, glyphs, now) or got
        r = self.res
        if r is None:
            col = PO.TONES['dark' if P['tone'] == 'dark' else 'light']
            if self._img is None or self._img.W != W or self._img.H != H or self._img_key != ('empty', col['bg']):
                self._img, self._img_key = R.Canvas(W, H, col['bg']), ('empty', col['bg'])
            return self._img
        if r.head_key != render_key(P, W, H):          # size / marks / colour changed: redraw from the same dots
            r.head = head_layer(r, P, W, H, glyphs)
            r.head_key = render_key(P, W, H)
            self.prev = None
            self.tail = R.Canvas(W, H, transparent=True)
            self.tailT = r.f0
            self.t_res = now - 1e3                     # no transition: show it complete
        col = PO.tone(P, r.voice)
        el = now - self.t_res
        grow = r.f0 < 1.0
        tail_done = self.tailT >= 1.0
        xf = opt(P, 'liveXfade')
        a = 1.0 if xf <= 0 else min(1.0, el / xf)
        if grow and not tail_done:                    # the new sound grows in over the update interval
            span = max(0.2, opt(P, 'liveEvery'))
            tt = r.f0 + (1.0 - r.f0) * min(1.0, el / span)
            if tt > self.tailT:
                MK.draw(self.tail, r.dots.levels, W, P, r.voice, col, glyphs, self.tailT, tt)
                self.tailT = tt
        key = (id(r), round(a, 3), self.tailT, W, H, col['bg'])
        if key == self._img_key and self._img is not None:
            return self._img
        base = r.head.over(col['bg'])
        if self.prev is not None and a < 1 and self.prev.W == W and self.prev.H == H:
            base.img *= np.float32(a)
            base.img += self.prev.img * np.float32(1 - a)
        if self.tail is not None and grow:
            base.img *= (1 - self.tail.A)[:, :, None]
            base.img += self.tail.img
        if a >= 1:
            self.prev = None
        self._img, self._img_key = base, key
        return base

    def dots_voices(self):
        """(dots, [voice]) of the poster on screen, for Export PNG."""
        if self.res is None:
            return None, []
        return self.res.dots, [self.res.voice]

    def status(self):
        st = 'LIVE %s' % self.mode.upper() if self.listening else ('LIVE STOPPED' + (': ' + self.ended
                                                                                       if self.ended else ''))
        return '%s  %.1f s  %d updates  %.0f ms' % (st, self.seconds(), self.updates, self.last_ms)


def draw_meter(cv, W, H, colour, meter, gate_db, warn=None):
    """A thin level bar at the bottom left (-80 .. 0 dBFS) with a tick at the voice threshold."""
    x0, y0 = W * 0.06, H * 0.975
    w, h = W * 0.18, max(2.0, W * 0.004)
    lv = min(1.0, max(0.0, (meter.db + 80) / 80))
    cv.rect(x0, y0, w, h, colour, 0.18)
    cv.rect(x0, y0, w * lv, h, colour, 0.85)
    g = min(1.0, max(0.0, (gate_db + 80) / 80))
    cv.rect(x0 + w * g - 0.5, y0 - h, max(1.0, W * 0.0015), h * 3, colour, 0.9)
