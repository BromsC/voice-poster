"""Poster runtime behind the TouchDesigner network (phase 2): voice library, dots cache, playback with grain
accumulation, PNG export. No `td` imports, tested with pytest.

The web tool keeps voices in the browser (IndexedDB). Here a voice is an audio file in the Voices folder plus a JSON
sidecar (<file>.json: name, keyword, transcript). Features are computed with the web's analysis (webfeat), so the
posters match the browser for the same audio.
"""

import json
import math
import os
import shutil
import time

import numpy as np

try:
    from . import jsmath as J
    from . import webfeat as WF
    from . import poster as PO
    from . import raster as R
    from . import audio_io as AIO
    from . import params as PR
    from . import debugview as DV
    from . import colonies as CO
    from . import marks as MK
    from . import typeset as TY
    from . import livepost as LP
except ImportError:                     # TouchDesigner: sibling Text DATs
    J = op('vp_jsmath').module          # noqa: F821
    WF = op('vp_webfeat').module        # noqa: F821
    PO = op('vp_poster').module         # noqa: F821
    R = op('vp_raster').module          # noqa: F821
    AIO = op('vp_audio_io').module      # noqa: F821
    PR = op('vp_params').module         # noqa: F821
    DV = op('vp_debugview').module      # noqa: F821
    CO = op('vp_colonies').module       # noqa: F821
    MK = op('vp_marks').module          # noqa: F821
    TY = op('vp_typeset').module        # noqa: F821
    LP = op('vp_livepost').module       # noqa: F821

AUDIO_EXT = ('.wav', '.wave', '.aif', '.aiff', '.aifc')
PORTED = ('forms', 'bodies', 'bloom', 'fungus', 'chladni', 'spectro', 'growth', 'shell')      # all eight organisms
# settings the type layer depends on
TYPE_KEYS = ('title', 'info', 'showData', 'font', 'typeScale', 'layerAll', 'colorMode', 'colorKey', 'threeBy', 'col1',
             'col2', 'col3', 'threeDither', 'ipaLine', 'ipaWeight', 'colorChroma', 'colorSymbol', 'tone')


class Entry:
    """One voice: an audio file + sidecar."""

    def __init__(self, path):
        self.path = path
        self.stem = os.path.splitext(os.path.basename(path))[0]
        self.name, self.keyword, self.transcript = self.stem, '', ''
        self.F = None
        self.error = ''
        self.mtime = os.path.getmtime(path) if os.path.exists(path) else 0
        self._x16 = None
        self.sr = None
        self.load_meta()

    @property
    def uid(self):
        return self.stem

    @property
    def side(self):
        return self.path + '.json'

    def load_meta(self):
        try:
            with open(self.side, encoding='utf-8') as fh:
                d = json.load(fh)
            self.name = d.get('name') or self.stem
            self.keyword = d.get('keyword', '')
            self.transcript = d.get('transcript', '')
        except (OSError, ValueError):
            pass

    def save_meta(self):
        with open(self.side, 'w', encoding='utf-8') as fh:
            json.dump({'name': self.name, 'keyword': self.keyword, 'transcript': self.transcript}, fh,
                      ensure_ascii=False, indent=1)

    def features(self):
        if self.F is None and not self.error:
            try:
                x, sr = AIO.read_audio(self.path)
                self.sr = sr
                self._x16 = WF.to_mono16k(x, sr)
                self.F = WF.analyse(self._x16)
            except Exception as e:          # unreadable file: reported, never crashes the network
                self.error = '%s: %s' % (type(e).__name__, e)
        return self.F

    def voice(self):
        F = self.features()
        return None if F is None else PO.Voice(F, name=self.name, uid=self.uid, keyword=self.keyword,
                                               transcript=self.transcript)


class Studio:
    DEBOUNCE = 0.25            # seconds a simulation setting must stay still before the dots are recomputed

    def __init__(self, key=''):
        self.key = key
        self.folder = ''
        self.entries = []
        self.current = 0
        self.status = ''
        self.messages = []
        self._dots, self._dots_key = None, None
        self._pending_key, self._pending_t = None, 0.0
        self._static, self._static_key = None, None
        # playback
        self.playing = False
        self.play_t0 = 0.0
        self.rate = 1.0
        self.layer = None
        self.layer_key = ''
        self.drawnT = 1.0
        self.pulseV = 0.0
        self.camera = 1.0
        self.ended = False
        # recording
        self.recording = False
        self._rec, self._rec_sr = [], None
        # live colonies (v3): the microphone grows colonies in real time
        self.live = None
        self.live_listening = False
        self.live_view = False
        self.live_layer, self.live_key, self.live_lastT = None, None, None
        # live mode for every other organism: the mic recomputes the poster in the background (livepost)
        self.lp = LP.LivePoster()
        self.lp_view = False
        self._lp_err = ''
        self._mic_warned = False
        # type and symbols: a glyph source (TouchDesigner: Text TOP) wrapped in typeset.Glyphs; None = no text
        self.glyphs = None
        self._type, self._type_key = None, None

    # ------------------------------------------------------------------ messages
    def say(self, msg):
        self.status = msg
        self.messages.append(msg)
        del self.messages[:-20]
        print('[voice_poster] ' + msg)

    # ------------------------------------------------------------------ voice library
    def set_folder(self, folder):
        folder = os.path.abspath(folder or 'voices')
        if folder != self.folder:
            self.folder = folder
            self.scan()
        return self.folder

    def scan(self):
        os.makedirs(self.folder, exist_ok=True)
        old = {e.path: e for e in self.entries}
        cur = self.entry()
        paths = [os.path.join(self.folder, f) for f in os.listdir(self.folder)
                 if f.lower().endswith(AUDIO_EXT) and not f.startswith('.')]
        ents = [old.get(p) or Entry(p) for p in paths]
        ents.sort(key=lambda e: (e.mtime, e.stem))
        self.entries = ents
        if cur is not None and cur in ents:
            self.current = ents.index(cur)
        self.current = min(self.current, max(0, len(ents) - 1))
        return ents

    def entry(self):
        return self.entries[self.current] if 0 <= self.current < len(self.entries) else None

    def menu(self):
        """(names, labels) for the Current voice menu."""
        if not self.entries:
            return ['none'], ['(no voices yet: Add demo voice, Record or Add audio file)']
        return [e.stem for e in self.entries], [e.name for e in self.entries]

    def select(self, stem):
        for i, e in enumerate(self.entries):
            if e.stem == stem:
                self.current = i
                return e
        return self.entry()

    def _unique(self, base, ext='.wav'):
        base = ''.join(c if c.isalnum() or c in '-_' else '-' for c in base).strip('-') or 'voice'
        p = os.path.join(self.folder, base + ext)
        k = 2
        while os.path.exists(p):
            p = os.path.join(self.folder, '%s-%d%s' % (base, k, ext))
            k += 1
        return p

    def _added(self, path, name):
        self.scan()
        e = self.select(os.path.splitext(os.path.basename(path))[0])
        if e is not None:
            e.name = name
            e.save_meta()
            if e.features() is None:
                self.say('could not read %s: %s' % (os.path.basename(path), e.error))
            else:
                F = e.F
                self.say('added %s (%.1f s, median %.0f Hz)' % (name, F.durSec, F.stats['medHz']))
        return e

    def add_file(self, src):
        if not src or not os.path.isfile(src):
            self.say('Add audio file: choose a WAV / AIFF file first')
            return None
        stem, ext = os.path.splitext(os.path.basename(src))
        if ext.lower() not in AUDIO_EXT:
            self.say('%s: only WAV / AIFF can be read (record MP3 etc. through Source = Audio file + Record)' % stem)
            return None
        dst = self._unique(stem, ext.lower())
        shutil.copyfile(src, dst)
        return self._added(dst, stem)

    def add_demo(self):
        dst = self._unique('demo')
        AIO.write_wav(dst, WF.demo_buffer(), WF.SR, float32=True)
        return self._added(dst, 'Demo')

    def delete_current(self):
        e = self.entry()
        if e is None:
            return None
        trash = os.path.join(self.folder, 'deleted')
        os.makedirs(trash, exist_ok=True)
        for p in (e.path, e.side):
            if os.path.exists(p):
                shutil.move(p, os.path.join(trash, os.path.basename(p)))
        self.say('moved %s to %s' % (e.name, trash))
        self.entries.remove(e)
        self.current = max(0, min(self.current, len(self.entries) - 1))
        self.stop()
        return e

    def set_meta(self, name=None, keyword=None, transcript=None):
        e = self.entry()
        if e is None:
            return
        changed = False
        for k, v in (('name', name), ('keyword', keyword), ('transcript', transcript)):
            if v is not None and getattr(e, k) != v:
                setattr(e, k, v)
                changed = True
        if changed:
            e.save_meta()

    # recording (microphone samples fed every frame while Record is on)
    def record_start(self):
        self.recording = True
        self._rec, self._rec_sr = [], None
        self.say('recording... turn Record off to stop')

    def record_feed(self, x, rate):
        if not self.recording:
            return
        x = np.asarray(x, np.float64)
        if x.ndim == 2:
            x = x.mean(axis=0) if x.shape[0] else np.zeros(0)
        rate = float(rate)
        if self._rec_sr is None:
            self._rec_sr = rate
        if x.size and abs(rate - self._rec_sr) < 1:
            self._rec.append(x.astype(np.float32))

    def record_stop(self):
        self.recording = False
        if not self._rec or not self._rec_sr:
            self.say('recording: no microphone audio arrived (check Input > Source / the in_mic device)')
            return None
        x = np.concatenate(self._rec)
        self._rec = []
        if x.size < self._rec_sr * 0.5:
            self.say('recording too short (%.1f s)' % (x.size / self._rec_sr))
            return None
        dst = self._unique(time.strftime('rec-%Y%m%d-%H%M%S'))
        AIO.write_wav(dst, x, self._rec_sr)
        return self._added(dst, 'Recording ' + time.strftime('%H:%M'))

    # ------------------------------------------------------------------ dots
    def voices(self, P):
        ents = self.entries if P.get('layerAll') else ([self.entry()] if self.entry() else [])
        out = []
        for e in ents:
            v = e.voice()
            if v is not None:
                out.append(v)
        return out

    def dots(self, P, variation, now=None, wait=True):
        """The current dots. A changed simulation setting is applied once it has been still for DEBOUNCE s (dragging
        a slider doesn't recompute every frame); a different voice is applied at once. Returns (dots, voices)."""
        vs = self.voices(P)
        key = PO.sim_key(P, vs, variation)
        if key != self._dots_key:
            clock = time.perf_counter()
            if key != self._pending_key:
                self._pending_key, self._pending_t = key, clock
            same_voices = self._dots is not None and self._dots.vkey == [v.uid for v in vs]
            if not same_voices or not wait or clock - self._pending_t >= self.DEBOUNCE:
                t0 = time.perf_counter()
                d = PO.get_dots(P, vs, variation)
                d.ms = (time.perf_counter() - t0) * 1000
                d.vkey = [v.uid for v in vs]
                d.orig = []                                 # each dot's index in the web's array (marks pick by it)
                for k, a in enumerate(d.levels):            # sorted by time for playback (stable)
                    o = np.argsort(a[:, 3], kind='stable') if len(a) else np.zeros(0, np.int64)
                    d.levels[k] = a[o] if len(a) else a
                    d.orig.append(o)
                d.play_orig = None
                if d.play is not None:                      # Chladni: the sand moving, for playback
                    d.play_orig = []
                    for k, a in enumerate(d.play):
                        o = np.argsort(a[:, 3], kind='stable') if len(a) else np.zeros(0, np.int64)
                        d.play[k] = a[o] if len(a) else a
                        d.play_orig.append(o)
                self._dots, self._dots_key = d, key
        return self._dots, vs

    def busy(self):
        return self._pending_key is not None and self._pending_key != self._dots_key

    # ------------------------------------------------------------------ playback
    def play(self, P, now=None):
        e = self.entry()
        if e is None or e.features() is None:
            self.say('Play: no voice')
            return False
        self.playing = True
        self.ended = False
        self.rate = float(P.get('speed', 1.0))
        self.play_t0 = time.perf_counter() if now is None else now
        self.drawnT = 2.0                      # forces a layer restart
        return True

    def stop(self):
        self.playing = False
        self.layer_key = ''

    def progress(self, now=None):
        e = self.entry()
        if not self.playing or e is None or e.F is None:
            return 1.0
        now = time.perf_counter() if now is None else now
        return J.clamp((now - self.play_t0) * self.rate / e.F.durSec, 0.0, 1.0)

    # ------------------------------------------------------------------ drawing
    def frame(self, P, variation, W, H, now=None):
        """The grain image for this frame (Canvas, opaque) + self.camera (pulse / push-in scale for the
        Transform TOP). Not playing: the full poster (cached)."""
        now = time.perf_counter() if now is None else now
        mode = P['mode']
        if mode == 'bloom' and self.live_view:
            return self._live_frame(P, W, H, now)
        if self.lp_view and mode != 'bloom':
            return self._lp_frame(P, variation, W, H, now)
        d, vs = self.dots(P, variation, now)
        col = PO.tone(P, vs[0] if vs else None)
        if mode not in PORTED:
            self.camera = 1.0
            return self._notice(W, H, col, ['%s IS NOT PORTED YET' % PR_LABEL.get(mode, mode).upper(),
                                            'PHASE 2 IN PROGRESS: TRY ORGANISM = FORMS'])
        if not self.playing:
            self.camera = 1.0
            v0 = vs[0] if vs else None
            skey = (self._dots_key, W, H, col['fg'], col['bg'], MK.mark_key(P, v0), self.glyphs is not None)
            if skey != self._static_key:
                cv = R.Canvas(W, H, col['bg'])
                MK.draw(cv, d.levels, W, P, v0, col, self.glyphs, orig=d.orig)
                if not vs:
                    _msg(cv, ['NO VOICE YET', 'VOICES PAGE: ADD DEMO VOICE, RECORD OR ADD AUDIO FILE'], col)
                self._static, self._static_key = cv, skey
            return self._static
        return self._play_frame(P, d, vs, col, W, H, now)

    def _play_frame(self, P, d, vs, col, W, H, now):
        v = self.entry()
        F = v.F
        prog = self.progress(now)
        if prog >= 1 and not self.ended:
            self.ended = True
        win = 0.8 * P['glow'] / F.durSec if P['glow'] > 0 else 0.0
        layerT = prog - win
        sand = d.play is not None                   # Chladni: the sand itself is shown moving (snapshots that fade)
        levels = d.play if sand else d.levels
        orig = d.play_orig if sand else d.orig
        key = '%s|%s|%d|%d|%s|%s' % (self._dots_key, col['fg'], W, H, sand, MK.mark_key(P, v.voice()))
        if self.layer is None or self.layer.W != W or self.layer.H != H:
            self.layer = R.Canvas(W, H, transparent=True)
            self.layer_key = ''
        if self.layer_key != key or layerT < self.drawnT:
            self.layer.clear()
            self.drawnT = -1.0
            self.layer_key = key
        if P['trail'] > 0 or sand:
            self.layer.fade(1 - (max(P['trail'], 0.9) if sand else P['trail']) * 0.06)
        vv = v.voice()
        if layerT > self.drawnT:
            self._marks(self.layer, levels, orig, W, P, vv, col, self.drawnT, layerT)
            self.drawnT = layerT
        fi = min(F.N - 1, int(math.floor(prog * F.N)))
        self.pulseV = self.pulseV * 0.7 + float(F.loud[fi]) * 0.3
        self.camera = 1 + P['pulse'] * self.pulseV * 0.05 + P['zoom'] * 0.35 * (1 - prog) ** 2
        cv = self.layer.over(col['bg'])
        if win > 0:
            self._marks(cv, levels, orig, W, P, vv, col, layerT, prog, {'amount': P['glow'], 'head': prog, 'win': win})
        return cv

    def _marks(self, cv, levels, orig, W, P, voice, col, t0, t1, pop=None):
        """Dots / symbols with t0 < t <= t1 (levels sorted by time)."""
        if MK.plain(P):
            _draw_range(cv, levels, W, col['fg'], t0, t1, pop)
            return
        sub, so = [], []
        for a, o in zip(levels, orig):
            if not len(a):
                sub.append(a)
                so.append(o)
                continue
            i0 = np.searchsorted(a[:, 3], t0, side='right')
            i1 = np.searchsorted(a[:, 3], t1, side='right')
            sub.append(a[i0:i1])
            so.append(o[i0:i1])
        MK.draw(cv, sub, W, P, voice, col, self.glyphs, t0, t1, pop, orig=so)

    def type_layer(self, P, W, H, variation=0):
        """The poster's type (title, info, keyword, data line, colour key, IPA line) on a transparent Canvas, cached.
        Live view: title + info + the live data line."""
        live = P['mode'] == 'bloom' and self.live_view
        lpv = self.in_lp_view(P)
        if live:
            col = PO.TONES['dark' if P['tone'] == 'dark' else 'light']
            vs, v0 = [], None
            ld = self.live.data_text() if self.live is not None else None
        elif lpv:
            r = self.lp.res
            if not LP.opt(P, 'liveType') or r is None:
                if self._type is None or self._type_key != ('none', W, H):
                    self._type, self._type_key = R.Canvas(W, H, transparent=True), ('none', W, H)
                return self._type
            vs, v0 = [r.voice], r.voice
            col = PO.tone(P, v0)
            ld = None
        else:
            vs = self.voices(P)
            v0 = vs[0] if vs else None
            col = PO.tone(P, v0)
            ld = None
        tk = tuple(P[k] for k in TYPE_KEYS)
        key = (W, H, col['fg'], col['bg'], tk, live, ld, variation, self.glyphs is not None,
               tuple((v.uid, v.name, v.keyword, v.transcript, id(v.F)) for v in vs))
        if key != self._type_key:
            cv = R.Canvas(W, H, transparent=True)
            if self.glyphs is not None:
                TY.draw_type(cv, P, W, H, col, v0, PO.seed_for(vs, variation) if vs else 1, self.glyphs,
                             n_voices=len(vs))
                if live and ld is not None and P['showData']:
                    TY.draw_live_data(cv, W, H, col, ld, self.glyphs)
            self._type, self._type_key = cv, key
        return self._type

    def overlay(self, P, W, H, now=None, variation=0):
        """Things drawn on top, not scaled by the camera: live frequency strip + type. Transparent Canvas."""
        tl = self.type_layer(P, W, H, variation)
        if self.in_live_view(P):
            tl = self._live_marks(P, W, H, tl)
        e = self.entry()
        spec = (P['mode'] == 'bloom' and self.live_view and self.live_listening and P.get('liveSpec')
                and self.live is not None) or (self.playing and P.get('liveSpec') and e is not None and e.F is not None
                                               and not (P['mode'] == 'bloom' and self.live_view))
        if not spec:
            return tl
        cv = R.Canvas(W, H, transparent=True)
        if P['mode'] == 'bloom' and self.live_view:
            if self.live_listening and P.get('liveSpec') and self.live is not None:
                col = PO.TONES['dark' if P['tone'] == 'dark' else 'light']
                live_spec(cv, W, H, col['fg'], self.live.spec ** P['contrast'])
        elif self.playing and P.get('liveSpec') and e is not None and e.F is not None:
            col = PO.tone(P, e.voice())
            F = e.F
            fi = min(F.N - 1, int(math.floor(self.progress(now) * F.N)))
            live_spec(cv, W, H, col['fg'], F.spec[fi].astype(np.float64) ** P['contrast'])
        return _over_layer(tl, cv)                            # type over the strip (the web draws it after)

    def _live_marks(self, P, W, H, tl):
        """Live view: the mic level bar and, when the mic sends only zeros, a warning on top of the type."""
        warn = self.lp.meter.silent_mic and self.live_on()
        if not (LP.opt(P, 'liveMeter') or warn):
            return tl
        if self.lp_view and self.lp.res is not None:
            col = PO.tone(P, self.lp.res.voice)
        else:
            col = PO.TONES['dark' if P['tone'] == 'dark' else 'light']
        cv = R.Canvas(W, H, transparent=True)
        if LP.opt(P, 'liveMeter'):
            LP.draw_meter(cv, W, H, col['fg'], self.lp.meter, LP.opt(P, 'liveGate'))
            line = self.lp.status() if self.lp_view else ('LIVE COLONIES' if self.live_listening else 'LIVE PAUSED')
            _small(cv, W * 0.06, H * 0.955, line, col)
        if warn:
            _small(cv, W * 0.06, H * 0.03, LP.MIC_HELP, col, wrap=True)
        return _over_layer(cv, tl)

    # ------------------------------------------------------------------ live mode (every organism)
    def in_lp_view(self, P):
        return self.lp_view and P['mode'] != 'bloom'

    def in_live_view(self, P):
        return self.in_lp_view(P) or (P['mode'] == 'bloom' and self.live_view)

    def live_on(self):
        """The mic is being listened to (any live mode)."""
        return self.live_listening or self.lp.listening

    def live_go(self, organism, mode):
        """Go live: Colonies grow per frame (v3); every other organism is recomputed from the mic (livepost)."""
        self.stop()
        self.lp.meter.reset()
        self._mic_warned = False
        if organism == 'bloom':
            self.lp.stop()
            self.lp_view = False
            if not self.live_listening:
                self.live_start()
        else:
            if self.live_listening or self.live_view:
                self.live_exit()
            self.lp.start(mode)
            self.lp_view = True
            self.say('live %s: listening (speak into the microphone)' % mode)

    def live_off(self):
        """Go live off: stop listening, keep the live view (Export PNG, Save live audio, Exit live view)."""
        self.live_pause()
        if self.lp.listening:
            self.lp.stop()
            self.say('live: stopped - Export PNG, Save live audio as a voice, Clear, or Go live again')

    def live_leave(self):
        """Exit live view: back to the poster of the current voice."""
        self.live_exit()
        self.lp.stop()
        self.lp_view = False

    def live_save(self):
        """The live audio (session, or the rolling window) -> a new voice in the voices folder."""
        x, sr = self.lp.audio()
        if self.lp_view is False or x is None or not sr or x.size < sr * 0.5:
            self.say('Save live audio: nothing recorded yet (Go live with an organism other than Colonies)')
            return None
        dst = self._unique(time.strftime('live-%Y%m%d-%H%M%S'))
        AIO.write_wav(dst, x, sr)
        return self._added(dst, 'Live ' + time.strftime('%H:%M'))

    def _lp_frame(self, P, variation, W, H, now):
        try:
            cv = self.lp.frame(P, variation, W, H, self.glyphs, now)
            self._lp_err = ''
        except Exception as e:
            msg = '%s: %s' % (type(e).__name__, e)
            if msg != self._lp_err:
                self.say('live poster error: ' + msg)
                self._lp_err = msg
            self.lp._job = None
            col = PO.TONES['dark' if P['tone'] == 'dark' else 'light']
            cv = self.lp._img if self.lp._img is not None else R.Canvas(W, H, col['bg'])
        lv = min(1.0, max(0.0, (self.lp.meter.db + 60) / 50)) if self.lp.listening else 0.0
        self.pulseV = self.pulseV * 0.7 + lv * 0.3
        self.camera = 1 + P['pulse'] * self.pulseV * 0.05
        return cv

    # ------------------------------------------------------------------ live colonies
    def live_start(self):
        if self.live is None:
            self.live = CO.Live()
        self.stop()
        self.live_listening = True
        self.live_view = True
        self.live_lastT = None
        self.say('live: listening (speak into the microphone)')

    def live_pause(self):
        if self.live_listening:
            self.say('live: paused - export a PNG, clear, or go live again')
        self.live_listening = False
        self.live_lastT = None

    def live_exit(self):
        self.live_pause()
        self.live_view = False

    def live_clear(self):
        if self.live is not None:
            self.live.clear()
        self.lp.clear()

    def live_feed(self, x, sr, P=None):
        """New microphone samples while live: the level meter, then Colonies or the live poster."""
        P = P or {}
        x = LP.mono(x)
        self.lp.feed(x, sr, P)                       # meter always; buffer only while the live poster listens
        if self.live_listening and self.live is not None:
            g = LP.opt(P, 'liveGain')
            self.live.feed(x * 10 ** (g / 20.0) if g else x, sr)
        if self.lp.meter.silent_mic and not self._mic_warned:
            self._mic_warned = True
            self.say(LP.MIC_HELP)

    def _live_frame(self, P, W, H, now):
        """liveDraw(): analyse + grow, new dots into a persistent layer that fades with age."""
        if self.live is None:
            self.live = CO.Live()
        lv = self.live
        col = PO.TONES['dark' if P['tone'] == 'dark' else 'light']
        dt = 0.0 if self.live_lastT is None else min(0.1, max(0.0, now - self.live_lastT))
        self.live_lastT = now
        fresh = lv.step(dt, P) if self.live_listening and dt > 0 else None
        minPx = 1.5 if W > 2000 else 0.6
        key = (W, H, col['fg'], P['liveFade'])
        if self.live_layer is None or key != self.live_key or lv.cleared:
            self.live_layer = R.Canvas(W, H, transparent=True)
            for L, (a, al) in enumerate(lv.levels(P)):
                if len(a):
                    sz = np.maximum(minPx, a[:, 2] * W)
                    self.live_layer.squares(a[:, 0] * W - sz / 2, a[:, 1] * W - sz / 2, sz, col['fg'], al)
            self.live_key = key
            lv.cleared = False
        elif fresh is not None:
            if P['liveFade'] > 0:
                self.live_layer.fade((1 - P['liveFade']) ** dt)
            for L, a in enumerate(fresh):
                if len(a):
                    sz = np.maximum(minPx, a[:, 2] * W)
                    self.live_layer.squares(a[:, 0] * W - sz / 2, a[:, 1] * W - sz / 2, sz, col['fg'], J.ALPHA[L])
        if self.live_listening and P['liveFade'] > 0 and lv.time - lv.lastPrune > 1.2:
            lv.prune(P)
        if not self.live_listening:
            lv.pulseV *= 0.7
        self.camera = 1 + P['pulse'] * lv.pulseV * 0.05
        return self.live_layer.over(col['bg'])

    def _notice(self, W, H, col, lines):
        cv = R.Canvas(W, H, col['bg'])
        _msg(cv, lines, col)
        return cv

    # ------------------------------------------------------------------ export
    def export_png(self, P, variation, path, W, H, dpi=300, strip=None):
        """Full poster at W x H (e.g. A3 300 dpi = 3508 x 4961), drawn in horizontal strips (of `strip` rows) so big
        formats fit in memory."""
        live = P['mode'] == 'bloom' and self.live_view and self.live is not None
        if live:                                    # renderLiveFull: every stored dot, faded by age
            col = PO.TONES['dark' if P['tone'] == 'dark' else 'light']
            lvl = self.live.levels(P)
        elif self.in_lp_view(P) and self.lp.res is not None:     # the live poster on screen
            d, vs = self.lp.dots_voices()
            col = PO.tone(P, vs[0])
        else:
            d, vs = self.dots(P, variation, wait=False)
            col = PO.tone(P, vs[0] if vs else None)
        rows = []
        strip = strip or max(64, int(4_000_000 // max(1, W)))
        minPx = 1.5 if W > 2000 else 0.6
        for y0 in range(0, H, strip):
            h = min(strip, H - y0)
            cv = R.Canvas(W, h, col['bg'])
            if live:
                for a, al in lvl:
                    if len(a):
                        sz = np.maximum(minPx, a[:, 2] * W)
                        cv.squares(a[:, 0] * W - sz / 2, a[:, 1] * W - y0 - sz / 2, sz, col['fg'], al)
            else:
                MK.draw(cv, _shift(d.levels, y0 / W), W, P, vs[0] if vs else None, col, self.glyphs,
                        orig=getattr(d, 'orig', None))
            if self.glyphs is not None:             # type, drawn into every strip it reaches
                if live:
                    TY.draw_type(cv, P, W, H, col, None, 1, self.glyphs, dy=y0)
                    if P['showData']:
                        TY.draw_live_data(cv, W, H, col, self.live.data_text(), self.glyphs, dy=y0)
                else:
                    TY.draw_type(cv, P, W, H, col, vs[0] if vs else None, PO.seed_for(vs, variation) if vs else 1,
                                 self.glyphs, n_voices=len(vs), dy=y0)
            rows.append(cv.rgba_u8())
        img = np.concatenate(rows, axis=0)
        R.write_png(path, img, dpi=dpi)
        return path

    def file_base(self, P, variation):
        e = self.entry()
        name = (e.name if e else 'voice') or 'voice'
        if self.in_live_view(P):
            return 'live_%s_%s' % (P['mode'], time.strftime('%Y-%m-%d-%H-%M-%S'))
        safe = ''.join(c if c.isalnum() else '-' for c in name).strip('-') or 'voice'
        return 'poster_%s_%s_v%d' % (safe, P['mode'], variation)

    def stats_text(self):
        e = self.entry()
        if e is None or e.features() is None:
            return 'no voice' + ('' if e is None else ' (%s)' % e.error)
        F = e.F
        s = F.stats
        lines = ['voice      %s  (%s)' % (e.name, os.path.basename(e.path)),
                 'duration   %.2f s (trimmed, starts at %.2f s)' % (F.durSec, F.startSec),
                 'median f0  %.1f Hz' % s['medHz'],
                 'loudness   %.2f   brightness %.2f' % (s['meanLoud'], s['meanBright']),
                 'silence    %.0f %%   rate %.2f syl/s   pauses %d' % (s['silence'] * 100, s['rate'], len(F.pauses))]
        return '\n'.join(lines) + ipa_stats(F)


def ipa_stats(F):
    """Web ipaStats: the first 28 symbols of the IPA line and the four commonest manners."""
    ph = MK.PH.phonetics(F)
    counts = [int(c) for c in ph.counts]
    tot = sum(counts) or 1
    names = ['plosive', 'nasal', 'trill', 'tap', 'fricative', 'lat.fric', 'approx', 'lateral']
    mix = sorted([(c, names[m]) for m, c in enumerate(counts) if c], key=lambda x: -x[0])[:4]
    mix = ' · '.join('%s %d%%' % (n, J.js_round(c / tot * 100)) for c, n in mix)
    seq = ''.join((' ' if g else '') + c for c, _, g in MK.PH.ipa_sequence(F)[:28])
    return '\nIPA        %s\nmanner     %s' % (seq, mix)


PR_LABEL = {o: lbl.split(' - ')[0] for o, lbl in PR.ORGANISMS}


def _over_layer(top, bottom):
    """Two transparent (premultiplied) layers -> top over bottom, a new transparent Canvas."""
    out = R.Canvas(top.W, top.H, transparent=True)
    k = (1 - top.A)[:, :, None]
    out.img[:] = top.img + bottom.img * k
    out.A[:] = top.A + bottom.A * k[:, :, 0]
    return out


def _shift(levels, dy):
    """Dots moved up by dy (poster widths): for strip rendering."""
    out = []
    for a in levels:
        b = a.copy()
        if len(b):
            b[:, 1] -= dy
        out.append(b)
    return out


def _draw_range(cv, levels, W, colour, t0, t1, pop=None):
    """drawDots(ctx, dots, W, colour, t0, t1, pop) on dots sorted by time."""
    minPx = 1.5 if W > 2000 else 0.6
    for L, a in enumerate(levels):
        if not len(a):
            continue
        t = a[:, 3]
        i0 = np.searchsorted(t, t0, side='right')
        i1 = np.searchsorted(t, t1, side='right')
        if i1 <= i0:
            continue
        d = a[i0:i1]
        s = np.maximum(minPx, d[:, 2] * W)
        if pop is not None:
            s = s * (1 + pop['amount'] * 2.5 * (1 - (pop['head'] - d[:, 3]) / pop['win']))
        cv.squares(d[:, 0] * W - s / 2, d[:, 1] * W - s / 2, s, colour, J.ALPHA[L])


def live_spec(cv, W, H, colour, energies):
    """drawLiveSpec(): the current spectrum (48 energies, spec ** contrast) as columns of grain along the bottom."""
    mx, y0 = W * 0.06, H * 0.935
    cw = (W - 2 * mx) / 48
    d = max(1, W * 0.003)
    rows = 10
    xs, ys, al = [], [], []
    for b in range(48):
        e = float(energies[b])
        n = J.js_round(e * rows)
        for k in range(n):
            xs.append(mx + b * cw + (cw - d) / 2)
            ys.append(y0 - k * d * 1.6)
            al.append(0.35 + 0.65 * e)
    if xs:
        for a in sorted(set(al)):
            idx = [i for i, v in enumerate(al) if v == a]
            cv.squares(np.array(xs)[idx], np.array(ys)[idx], d, colour, a)


def _small(cv, x, y, text, col, wrap=False):
    """One line (or a few, wrap=True) of small status text in the bitmap font, left-aligned at (x, y)."""
    scale = max(1, cv.W // 700)
    text = text.upper()
    lines = [text]
    if wrap:
        per = max(20, int((cv.W - 2 * x) / (6 * scale)))
        words, lines, cur = text.split(), [], ''
        for w in words:
            if len(cur) + len(w) + 1 > per:
                lines.append(cur)
                cur = w
            else:
                cur = (cur + ' ' + w).strip()
        lines.append(cur)
    h = len(lines) * 11 * scale + 4
    img = np.zeros((h, cv.W, 3), np.uint8)
    for i, ln in enumerate(lines):
        DV.text(img, int(x), 2 + i * 11 * scale, ln, color=(255, 255, 255), scale=scale, align='left')
    cv.blit_mask(img[..., 0].astype(np.float32) / 255.0, 0, int(y), col['fg'])


def _msg(cv, lines, col):
    """Status text in the bitmap font, centred."""
    img = np.zeros((cv.H, cv.W, 3), np.uint8)
    scale = max(1, cv.W // 400)
    lh = 11 * scale
    y = cv.H // 2 - len(lines) * lh // 2
    for ln in lines:
        DV.text(img, cv.W // 2, y, ln, color=(255, 255, 255), scale=scale, align='center')
        y += lh
    m = img[..., 0].astype(np.float32) / 255.0
    cv.blit_mask(m, 0, 0, col['fg'])


_INSTANCES = {}


def get(key=''):
    s = _INSTANCES.get(key)
    if s is None:
        s = _INSTANCES[key] = Studio(key)
    return s
