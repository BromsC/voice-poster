"""Runtime state behind the TouchDesigner callbacks (no `td` imports, so it is tested in pytest).

One Runtime per voice_poster container: it owns the Analyzer and the debug History, turns whatever a Script CHOP
cook delivers (any channel count, any sample rate, any slice length) into analysis frames, and hands back the
output channels and the debug image. The TD callbacks stay a few lines long.

Inside TD the sibling modules are Text DATs, so the callbacks call bind(op('vp_analysis').module,
op('vp_debugview').module) first; in plain Python the package imports are used.
"""

import time

import numpy as np

_A = None      # analysis module
_D = None      # debugview module

# Custom parameters of the container (page, TD name, label, analysis key or None, kind, default, min, max).
# Input pages are wired by the build script; Analysis parameters are read every cook and applied live.
PAR_SPECS = [
    ('Input', 'Source', 'Source', None, 'menu', 'mic', ['mic', 'file', 'test'],
     ['Microphone', 'Audio file', 'Test signal']),
    ('Input', 'File', 'Audio file', None, 'file', '', None, None),
    ('Input', 'Play', 'Play file', None, 'toggle', True, None, None),
    ('Input', 'Restart', 'Restart file', None, 'pulse', None, None, None),
    ('Input', 'Testsignal', 'Test signal', None, 'menu', 'sine', ['sine', 'sweep', 'buzz'],
     ['Sine', 'Sweep 100-400 Hz (4 s)', 'Buzz (sawtooth, all harmonics)']),
    ('Input', 'Testfreq', 'Test frequency (Hz)', None, 'float', 220.0, 50.0, 1000.0),
    ('Input', 'Testlevel', 'Test level (dBFS RMS)', None, 'float', -20.0, -80.0, 0.0),
    ('Input', 'Monitor', 'Monitor to speakers', None, 'toggle', False, None, None),
    ('Input', 'Monitorvol', 'Monitor volume', None, 'float', 0.7, 0.0, 1.0),
    ('Analysis', 'Calibrate', 'Calibrate (stay quiet)', None, 'pulse', None, None, None),
    ('Analysis', 'Calibsecs', 'Calibrate length (s)', 'calib_secs', 'float', 3.0, 1.0, 10.0),
    ('Analysis', 'Noiselock', 'Lock noise floor', 'noise_lock', 'toggle', False, None, None),
    ('Analysis', 'Reset', 'Reset analysis', None, 'pulse', None, None, None),
    ('Analysis', 'Windowlo', 'Loud window low (LUFS)', 'win_lo_db', 'float', -60.0, -90.0, -20.0),
    ('Analysis', 'Windowhi', 'Loud window high (LUFS)', 'win_hi_db', 'float', -12.0, -40.0, 0.0),
    ('Analysis', 'Agc', 'Slow AGC', 'agc', 'toggle', False, None, None),
    ('Analysis', 'Agctau', 'AGC time constant (s)', 'agc_tau_s', 'float', 10.0, 10.0, 60.0),
    ('Analysis', 'Vadsnr', 'VAD threshold (dB SNR)', 'vad_snr_db', 'float', 8.0, 0.0, 30.0),
    ('Analysis', 'Voicedmin', 'Voicing to report pitch', 'voiced_min', 'float', 0.5, 0.2, 0.9),
    ('Analysis', 'Pitchmin', 'Pitch min (Hz)', 'f0_min', 'float', 60.0, 40.0, 200.0),
    ('Analysis', 'Pitchmax', 'Pitch max (Hz)', 'f0_max', 'float', 900.0, 300.0, 1500.0),
    ('Analysis', 'Yinthresh', 'YIN threshold', 'yin_thresh', 'float', 0.12, 0.05, 0.4),
    ('Analysis', 'Onsetk', 'Onset threshold (x MAD)', 'onset_k', 'float', 1.5, 0.5, 6.0),
    ('Analysis', 'Onsetdelta', 'Onset minimum flux', 'onset_delta', 'float', 0.03, 0.0, 0.3),
    ('Analysis', 'Highpass', 'High-pass (Hz)', 'hp_hz', 'float', 60.0, 0.0, 200.0),
    ('Analysis', 'Smooth', 'Smoothing (One Euro)', 'smooth', 'float', 1.0, 0.0, 3.0),
    ('Debug', 'Debugview', 'Draw debug panel', None, 'toggle', True, None, None),
]
ANALYSIS_PARS = [(s[1], s[3], s[4]) for s in PAR_SPECS if s[3]]


def bind(analysis_module, debugview_module):
    """TouchDesigner: use the modules from the sibling Text DATs."""
    global _A, _D
    _A, _D = analysis_module, debugview_module


def _mods():
    global _A, _D
    if _A is None or _D is None:
        from . import analysis, debugview      # plain Python (tests)
        _A, _D = analysis, debugview
    return _A, _D


def channel_names():
    A, _ = _mods()
    return list(A.SCALARS) + ['onsets_new'] + ['spec%d' % b for b in range(A.N_BANDS)]


class Runtime:
    MAX_FEED_S = 1.0          # a longer slice (TD stalled) keeps only its newest second

    def __init__(self, key=''):
        self.key = key
        self.analyzer = None
        self.sr = None
        self.params = {}
        self.source = ''
        self.error = ''
        self.warning = ''
        self.onsets_new = 0
        self.onset_any = 0
        self.last_cook_frame = None
        self.cook_ms = None
        self._pending_calib = False
        A, D = _mods()
        self.hist = D.History(D.HIST, A.N_BANDS)
        self._names = channel_names()

    # -- control
    def configure(self, params):
        """Analysis parameters by analysis key (DEFAULTS); applied live."""
        A, _ = _mods()
        clean = {k: v for k, v in params.items() if k in A.DEFAULTS}
        for k, v in list(clean.items()):
            d = A.DEFAULTS[k]
            clean[k] = bool(v) if isinstance(d, bool) else (int(v) if isinstance(d, int) else float(v))
        self.params.update(clean)
        if self.analyzer is not None:
            self.analyzer.set_params(**clean)

    def configure_from_pars(self, getter):
        """getter(td_par_name) -> value or None. Reads every analysis parameter of PAR_SPECS."""
        vals = {}
        for name, key, kind in ANALYSIS_PARS:
            v = getter(name)
            if v is not None:
                vals[key] = v
        self.configure(vals)

    def calibrate(self, seconds=None):
        if self.analyzer is not None:
            self.analyzer.calibrate(seconds)
        else:
            self._pending_calib = seconds

    def reset(self):
        self.analyzer = None
        self.hist.clear()
        self.onsets_new = 0
        self.onset_any = 0

    # -- audio in
    def feed(self, x, rate, timesliced=True):
        """x: (channels, samples) or (samples,) float array of NEW samples. Returns the number of new frames."""
        A, _ = _mods()
        t0 = time.perf_counter()
        self.onsets_new = 0
        self.onset_any = 0
        x = np.asarray(x, dtype=np.float64)
        if x.ndim == 2:
            x = x.mean(axis=0) if x.shape[0] > 0 else np.zeros(0)
        rate = int(round(float(rate)))
        self.warning = '' if timesliced else 'INPUT IS NOT TIME-SLICED: the analyser expects new audio each cook'
        if rate < 8000:
            self.warning = 'INPUT SAMPLE RATE %d HZ IS NOT AUDIO' % rate
            return 0
        if self.analyzer is None or rate != self.sr:
            self.analyzer = A.Analyzer(rate, **self.params)
            self.sr = rate
            self.hist.clear()
            pend = self._pending_calib
            if pend is not False:
                self.analyzer.calibrate(pend)
                self._pending_calib = False
        cap = int(self.MAX_FEED_S * rate)
        if x.size > cap:
            x = x[-cap:]
        frames = self.analyzer.process(x)
        for fr in frames:
            self.hist.push(fr)
            if fr['onset'] > 0:
                self.onsets_new += 1
        self.onset_any = 1 if self.onsets_new else 0
        self.cook_ms = (time.perf_counter() - t0) * 1000.0
        return len(frames)

    # -- outputs
    def channels(self):
        """(names, values float32). `onset` is 1 if any onset happened since the previous cook; `onsets_new` counts
        them, so a dropped TD frame never loses an event."""
        A, _ = _mods()
        vals = np.zeros(len(self._names), dtype=np.float32)
        fr = self.hist.last
        if fr is not None:
            ns = len(A.SCALARS)
            vals[:ns] = [fr[k] for k in A.SCALARS]
            vals[ns] = self.onsets_new
            vals[ns + 1:] = fr['spec']
            vals[A.SCALARS.index('onset')] = self.onset_any
        else:
            vals[A.SCALARS.index('silent')] = 1.0
        return self._names, vals

    def info(self):
        an = self.analyzer
        p = dict(an.p) if an is not None else dict(_mods()[0].DEFAULTS, **self.params)
        st = self.warning
        if an is not None and an.calibrated_db is not None and not an.calibrating:
            st = (st + '  ' if st else '') + 'CALIBRATED FLOOR %.1f DB' % an.calibrated_db
        return {'source': self.source, 'sr': self.sr, 'status': st, 'error': self.error, 'params': p,
                'calib_left': an._calib_left if an is not None else 0,
                'onset_count': an.onset_count if an is not None else 0, 'cook_ms': self.cook_ms}

    def render(self, w=1280, h=720, flip=True):
        """Debug image, (h, w, 4) uint8. flip=True puts row 0 at the bottom (TouchDesigner's image origin)."""
        _, D = _mods()
        img = D.render(self.hist, self.info(), w, h)
        return np.ascontiguousarray(img[::-1]) if flip else img


_INSTANCES = {}


def get(key=''):
    """One Runtime per key (the container path), kept while TD runs."""
    rt = _INSTANCES.get(key)
    if rt is None:
        rt = _INSTANCES[key] = Runtime(key)
    return rt


def drop(key=''):
    _INSTANCES.pop(key, None)
