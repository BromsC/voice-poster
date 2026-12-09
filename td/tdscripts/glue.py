# TouchDesigner glue for the posters (from td/tdscripts/glue.py; built by td/tools/bundle.py). Text DAT `vp_glue`.
# Everything that touches TD operators / parameters lives here, so the callbacks stay a few lines long; the poster
# logic itself is in vp_studio / vp_poster (pure numpy, tested outside TD). `comp` is the voice_poster container.

import math
import os
import random
import traceback

PR = op('vp_params').module
ST = op('vp_studio').module
PO = op('vp_poster').module
TY = op('vp_typeset').module
PH = op('vp_phonetics').module

STORE = 'vp_values'          # comp storage: values of organism settings while their parameters are hidden


def log(msg):
    print('[voice_poster] ' + msg)


def studio(comp):
    s = ST.get(comp.path)
    if s.glyphs is None:
        t = comp.op('glyph_text')
        if t is not None:
            s.glyphs = TY.Glyphs(TDGlyphs(t))
    return s


# ------------------------------------------------------------------------------------------- glyphs (Text TOP)

class TDGlyphs:
    """Glyph source for vp_typeset: the Text TOP `glyph_text` draws one string (white, centred, transparent), and
    numpyArray() reads it back. Renders are cached by vp_typeset; small sizes are resampled from 64 px.

    Font size units are calibrated once per font (the cap height of 'H' against the typeface's design), the baseline
    is found from 'H' as well. A symbol the font lacks (drawn like an unassigned code point) is drawn in the first
    of FALLBACK that has it, like a browser falls back for missing glyphs.
    """
    FALLBACK = ('Noto Sans', 'Segoe UI', 'Arial Unicode MS', 'Lucida Sans Unicode', 'DejaVu Sans', 'Arial')
    CAP = {'Inter': 0.727, 'Space Grotesk': 0.70, 'Instrument Serif': 0.66, 'JetBrains Mono': 0.73}
    PROBE = '\u0378'                     # an unassigned code point: what a font draws for a missing character

    def __init__(self, top):
        self.top = top
        self.warned = set()
        self.scale, self.base, self.has, self.fb = {}, {}, {}, {}

    def _set(self, name, val, optional=False):
        p = getattr(self.top.par, name, None)
        if p is None:
            if not optional and name not in self.warned:
                self.warned.add(name)
                log('glyph_text: no parameter %r in this TouchDesigner build (text may look wrong)' % name)
            return
        try:
            if p.eval() != val:
                p.val = val
        except Exception as e:
            if name not in self.warned:
                self.warned.add(name)
                log('glyph_text: cannot set %s = %r (%s)' % (name, val, e))

    def _raw(self, text, font, weight, px, W, H):
        """Coverage (H, W) float32, top row first, of text drawn at font size px, centred."""
        import numpy as np
        t = self.top
        self._set('outputresolution', 'custom')
        self._set('resolutionw', int(W))
        self._set('resolutionh', int(H))
        self._set('alignx', 'center')
        self._set('aligny', 'center')
        self._set('fontautosize', 'off', optional=True)
        self._set('wordwrap', False, optional=True)
        for c in 'rgb':
            self._set('fontcolor' + c, 1.0)
            self._set('bgcolor' + c, 0.0, optional=True)
        self._set('fontalpha', 1.0, optional=True)
        self._set('bgalpha', 0.0)
        self._set('fontfile', '', optional=True)
        self._set('font', font)
        self._set('bold', int(weight) >= 600, optional=True)
        self._set('fontsizex', float(px))
        self._set('fontsizey', float(px), optional=True)
        self._set('text', text)
        t.cook(force=True)
        a = t.numpyArray()
        if a is None:
            return np.zeros((int(H), int(W)), np.float32)
        a = np.asarray(a, np.float32)
        if a.ndim == 3:
            a = a[:, :, 0]                  # red = coverage (white text, premultiplied or on black)
        return np.ascontiguousarray(a[::-1])

    def _canvas(self, text, size):
        return int(size * (0.8 * max(1, len(text)) + 1.6)) + 8, int(size * 2.6) + 8

    def _ink(self, a):
        import numpy as np
        rows = np.flatnonzero(a.max(axis=1) > 1 / 255)
        cols = np.flatnonzero(a.max(axis=0) > 1 / 255)
        if not rows.size:
            return None
        return rows[0], rows[-1] + 1, cols[0], cols[-1] + 1

    def _k(self, font, weight):
        """Font size multiplier: makes the cap height of 'H' match the typeface (TD's size unit may differ)."""
        k = self.scale.get((font, weight))
        if k is None:
            W, H = self._canvas('H', 100)
            b = self._ink(self._raw('H', font, weight, 100, W, H))
            k = 1.0
            if b is not None:
                k = self.CAP.get(font, 0.72) * 100 / max(1, b[1] - b[0])
                k = 1.0 if abs(k - 1) < 0.15 else min(4.0, max(0.25, k))
            self.scale[(font, weight)] = k
        return k

    def _baseline(self, font, weight, size, H):
        key = (font, weight, round(size, 3), H)
        y = self.base.get(key)
        if y is None:
            W = int(size * 2) + 8
            b = self._ink(self._raw('H', font, weight, size * self._k(font, weight), W, H))
            y = self.base[key] = b[1] if b is not None else H / 2 + size * 0.36
        return y

    def _has(self, font, weight, ch):
        key = (font, weight, ch)
        v = self.has.get(key)
        if v is None:
            import numpy as np
            W, H = self._canvas('M', 40)
            px = 40 * self._k(font, weight)
            pk = (font, weight, None)
            if pk not in self.has:
                self.has[pk] = self._raw(self.PROBE, font, weight, px, W, H)
            a = self._raw(ch, font, weight, px, W, H)
            v = self.has[key] = not np.allclose(a, self.has[pk], atol=1 / 255)
        return v

    def _font_for(self, text, font, weight):
        if all(self._has(font, weight, c) for c in text if not c.isspace()):
            return font
        for f in self.FALLBACK:
            if all(self._has(f, weight, c) for c in text if not c.isspace()):
                return f
        return font

    def render(self, text, font, weight, size):
        import numpy as np
        f = self._font_for(text, font, weight) if any(ord(c) > 0x24f for c in text) else font
        W, H = self._canvas(text, size)
        W = min(W, 16000)
        px = size * self._k(f, weight)
        a = self._raw(text, f, weight, px, W, H)
        adv = None
        if hasattr(self.top, 'evalTextSize'):
            try:
                adv = float(self.top.evalTextSize(text)[0])
            except Exception:
                adv = None
        b = self._ink(a)
        if b is None:
            return np.zeros((0, 0), np.float32), 0, 0, adv or size * 0.3 * len(text)
        if adv is None:                             # no measuring: the ink + typical side bearings
            adv = (b[3] - b[2]) + size * 0.12
        by = self._baseline(f, weight, size, H)
        ox = W / 2 - adv / 2
        return a[b[0]:b[1], b[2]:b[3]], int(round(b[2] - ox)), int(b[0] - by), adv

    def middle(self, font, weight, size):
        W, H = self._canvas('H', size)
        return self._baseline(font, weight, size, H) - H / 2


def _par(comp, name):
    try:
        return getattr(comp.par, name)
    except Exception:
        return None


def _stored(comp):
    d = comp.fetch(STORE, None, search=False) if hasattr(comp, 'fetch') else None
    if d is None:
        d = {}
        comp.store(STORE, d)
    return d


# ------------------------------------------------------------------------------------------- reading the settings

def values(comp):
    """{TD name: value} for every poster setting: from the parameter if it is shown, else the stored value."""
    st = _stored(comp)
    out = {}
    for s in PR.SPECS:
        name, kind = s[1], s[4]
        if kind == 'pulse':
            continue
        if kind == 'rgb':
            r, g, b = _par(comp, name + 'r'), _par(comp, name + 'g'), _par(comp, name + 'b')
            if r is not None:
                out[name] = (r.eval(), g.eval(), b.eval())
            else:
                out[name] = st.get(name, s[5])
            continue
        p = _par(comp, name)
        out[name] = p.eval() if p is not None else st.get(name, s[5])
    return out


def web_params(comp, vals=None):
    vals = vals or values(comp)
    return PO.params(PR.to_web(vals))


def size(comp, vals=None, override=None):
    if override:
        return override
    vals = vals or values(comp)
    W = int(max(100, min(4000, vals.get('Previewwidth', 800))))
    return W, int(round(W * math.sqrt(2)))


def voices_folder(comp, vals=None):
    vals = vals or values(comp)
    f = str(vals.get('Voicesfolder') or '').strip()
    if not f:
        try:
            f = os.path.join(project.folder, 'voices')          # noqa: F821  (TD global)
        except Exception:
            f = os.path.abspath('voices')
    return f


def export_folder(comp, vals=None):
    vals = vals or values(comp)
    f = str(vals.get('Exportfolder') or '').strip()
    if not f:
        try:
            f = os.path.join(project.folder, 'exports')         # noqa: F821
        except Exception:
            f = os.path.abspath('exports')
    os.makedirs(f, exist_ok=True)
    return f


# ------------------------------------------------------------------------------------------- parameters

def _append(page, s, value=None):
    _, name, label, _, kind, default, a, b, _ = s
    v = default if value is None else value
    if kind == 'float':
        p = page.appendFloat(name, label=label)[0]
        p.normMin, p.normMax = a, b
        p.default = default
        p.val = float(v)
    elif kind == 'int':
        p = page.appendInt(name, label=label)[0]
        p.normMin, p.normMax = a, b
        p.min, p.max = a, b
        p.clampMin = True
        p.default = default
        p.val = int(v)
    elif kind == 'toggle':
        p = page.appendToggle(name, label=label)[0]
        p.default = bool(default)
        p.val = bool(v)
    elif kind == 'menu':
        p = page.appendMenu(name, label=label)[0]
        p.menuNames = a
        p.menuLabels = b
        p.default = default
        if v in a:
            p.val = v
    elif kind == 'str':
        p = page.appendStr(name, label=label)[0]
        p.default = default
        p.val = v
    elif kind == 'pulse':
        page.appendPulse(name, label=label)
    elif kind == 'file':
        p = page.appendFile(name, label=label)[0]
        p.val = v
    elif kind == 'folder':
        p = page.appendFolder(name, label=label)[0]
        p.val = v
    elif kind == 'rgb':
        grp = page.appendRGB(name, label=label)
        rgb = PR.hex_rgb01(v) if isinstance(v, str) else v
        for p, c, d in zip(grp, rgb, PR.hex_rgb01(default)):
            p.default = d
            p.val = c
    else:
        raise ValueError('unknown parameter kind %s' % kind)


def create_pages(comp, keep=None):
    """All poster pages (called by the build). keep = {TD name: value} from the previous build."""
    keep = keep or {}
    st = _stored(comp)
    for k, v in keep.items():
        if k in PR.BY_NAME:
            st[k] = v
    mode = keep.get('Organism', 'forms')
    for pg in PR.PAGES:
        page = comp.appendCustomPage(pg)
        for s in PR.page_specs(pg, mode):
            v = keep.get(s[1])
            if s[1] == 'Voice':
                v = None
            try:
                _append(page, s, v)
            except Exception:
                _append(page, s, None)
    return mode


def _page(comp, name):
    for pg in comp.customPages:
        if pg.name == name:
            return pg
    return None


def show_organism(comp, mode):
    """Show only the selected organism's settings on the Organism page (the others are destroyed and their values
    kept in storage, then re-created with those values when that organism is selected again)."""
    page = _page(comp, 'Organism')
    if page is None:
        return
    st = _stored(comp)
    for s in PR.ORG_SPECIFIC:
        p = _par(comp, s[1])
        if p is not None:
            st[s[1]] = p.eval()
            try:
                p.destroy()
            except Exception as e:
                log('could not remove parameter %s: %s' % (s[1], e))
    for s in PR.page_specs('Organism', mode):
        if s[8] is None or _par(comp, s[1]) is not None:
            continue
        try:
            _append(page, s, st.get(s[1]))
        except Exception:
            _append(page, s, None)
    p = _par(comp, 'Live')
    if p is not None and p.eval():
        live(comp, True)                    # live goes on with the new organism


def live(comp, on):
    """Go live on (the microphone is switched on via live_flag) or off. Colonies grow per frame; every other
    organism is recomputed from the mic in the background. Off keeps the live view (Export PNG, Save live audio)."""
    s = studio(comp)
    vals = values(comp)
    if on:
        stop(comp)
        s.live_go(str(vals.get('Organism')), str(vals.get('Livemode', 'rolling')))
        comp.store('vp_rec_frame', None)
        mic = comp.op('in_mic')
        if mic is not None:
            info = []
            for n in ('device', 'driver', 'rate'):
                q = _par(mic, n)
                if q is not None:
                    info.append('%s %s' % (n, q.eval()))
            log('live: in_mic %s' % (', '.join(info) or '(no device info)'))
    else:
        if s.live_on():
            s.live_off()
        if comp.fetch('vp_video', None, search=False):
            video_end(comp)
    f = comp.op('live_flag')
    if f is not None:
        q = _par(f, 'const0value')
        if q is not None and q.eval() != (1 if on else 0):
            q.val = 1 if on else 0
    show_view(comp)


def set_par(comp, name, value):
    p = _par(comp, name)
    if p is not None:
        p.val = value


# ------------------------------------------------------------------------------------------- voices

def refresh_voices(comp, select=None):
    s = studio(comp)
    s.set_folder(voices_folder(comp))
    if select is None:
        s.scan()
    names, labels = s.menu()
    p = _par(comp, 'Voice')
    if p is not None:
        p.menuNames = names
        p.menuLabels = labels
        e = s.entry()
        want = select or (e.stem if e else names[0])
        if want in names and p.eval() != want:
            p.val = want
    sync_voice_pars(comp)


def sync_voice_pars(comp):
    e = studio(comp).entry()
    for name, val in (('Voicename', e.name if e else ''), ('Keyword', e.keyword if e else ''),
                      ('Transcript', e.transcript if e else '')):
        p = _par(comp, name)
        if p is not None and p.eval() != val:
            p.val = val
    t = comp.op('voice_data')
    if t is not None:
        t.text = studio(comp).stats_text()


# ------------------------------------------------------------------------------------------- playback

def player_start(comp):
    s = studio(comp)
    e = s.entry()
    pl = comp.op('voice_player')
    if e is None or pl is None:
        return
    try:
        pl.par.file = e.path
        pl.par.play = True
        cp = _par(pl, 'cuepoint')
        if cp is not None:
            cp.val = e.F.startSec if e.F is not None else 0.0
        if _par(pl, 'cuepulse') is not None:
            pl.par.cuepulse.pulse()
        sp = _par(pl, 'speed')
        if sp is not None:
            sp.val = s.rate
    except Exception as ex:
        log('voice_player: %s' % ex)
    out = comp.op('voice_out')
    if out is not None and _par(out, 'active') is not None:
        out.par.active = True


def player_stop(comp):
    pl = comp.op('voice_player')
    if pl is not None and _par(pl, 'play') is not None:
        pl.par.play = False
    out = comp.op('voice_out')
    if out is not None and _par(out, 'active') is not None:
        out.par.active = False


def play(comp):
    s = studio(comp)
    if s.playing:
        stop(comp)
        return
    if s.play(web_params(comp)):
        player_start(comp)


def stop(comp):
    s = studio(comp)
    s.stop()
    player_stop(comp)
    if comp.fetch('vp_video', None, search=False):
        video_end(comp)


# ------------------------------------------------------------------------------------------- export

def export_png(comp):
    s = studio(comp)
    vals = values(comp)
    P = web_params(comp, vals)
    mm = PR.FORMAT_MM.get(vals.get('Format', 'A3'), PR.FORMAT_MM['A3'])
    dpi = int(vals.get('Dpi', 300))
    W, H = int(round(mm[0] / 25.4 * dpi)), int(round(mm[1] / 25.4 * dpi))
    if W * H > 120e6:
        log('Export PNG: %d x %d px is too big, lower the dpi' % (W, H))
        return None
    path = os.path.join(export_folder(comp, vals), '%s_%s_%ddpi.png' % (s.file_base(P, int(vals['Variation'])),
                                                                      vals.get('Format', 'A3'), dpi))
    log('rendering %s %d x %d px ...' % (vals.get('Format'), W, H))
    s.export_png(P, int(vals['Variation']), path, W, H, dpi)
    log('saved ' + path)
    return path


def save_audio(comp):
    s = studio(comp)
    e = s.entry()
    if e is None:
        return None
    vals = values(comp)
    AIO = op('vp_audio_io').module
    x, sr = AIO.read_audio(e.path)
    path = os.path.join(export_folder(comp, vals), s.file_base(web_params(comp, vals), int(vals['Variation'])) + '.wav')
    AIO.write_wav(path, x, sr)
    log('saved ' + path)
    return path


def video_start(comp):
    s = studio(comp)
    vals = values(comp)
    mv = comp.op('video_out')
    if s.in_live_view(web_params(comp, vals)):
        if not s.live_on():
            log('Export video: go live first, then record')
            return
        W = int(vals.get('Videowidth', 1080)) // 2 * 2
        H = int(round(W * math.sqrt(2))) // 2 * 2
        P = web_params(comp, vals)
        path = os.path.join(export_folder(comp, vals), s.file_base(P, 0) + '.mov')
        comp.store('vp_video', {'path': path, 'size': (W, H), 'live': True})
        mv.par.file = path
        mic = comp.op('in_mic')
        if mic is not None:
            mv.par.audiochop = mic.path
        mv.par.record = True
        log('recording live video %d x %d to %s (press Export video again to stop)' % (W, H, path))
        return
    pl = comp.op('voice_player')
    if pl is not None and mv is not None:
        mv.par.audiochop = pl.path
    if s.entry() is None or s.playing:
        log('Export video: needs a voice and playback stopped')
        return
    vals = values(comp)
    P = web_params(comp, vals)
    W = int(vals.get('Videowidth', 1080)) // 2 * 2
    H = int(round(W * math.sqrt(2))) // 2 * 2
    mv = comp.op('video_out')
    if mv is None:
        log('Export video: video_out (Movie File Out TOP) is missing; rebuild')
        return
    path = os.path.join(export_folder(comp, vals), s.file_base(P, int(vals['Variation'])) + '.mov')
    comp.store('vp_video', {'path': path, 'size': (W, H)})
    mv.par.file = path
    if s.play(P):
        player_start(comp)
        mv.par.record = True
        log('recording video %d x %d to %s (real time: let it play to the end)' % (W, H, path))


def video_end(comp):
    info = comp.fetch('vp_video', None, search=False)
    mv = comp.op('video_out')
    if mv is not None:
        mv.par.record = False
    comp.unstore('vp_video')
    if info:
        log('saved ' + info['path'])


# ------------------------------------------------------------------------------------------- callbacks

def on_pulse(comp, name):
    s = studio(comp)
    vals = values(comp)
    if name == 'Rescan':
        refresh_voices(comp)
    elif name == 'Add':
        e = s.add_file(str(vals.get('Addfile') or ''))
        if e is not None:
            refresh_voices(comp, select=e.stem)
    elif name == 'Demo':
        s.set_folder(voices_folder(comp, vals))
        e = s.add_demo()
        refresh_voices(comp, select=e.stem)
    elif name == 'Delete':
        e = s.entry()
        if e is None:
            return
        ok = 1
        try:
            ok = ui.messageBox('Delete voice', 'Move "%s" to the deleted folder?' % e.name,   # noqa: F821
                               buttons=['Cancel', 'Delete'])
        except Exception:
            pass
        if ok == 1:
            player_stop(comp)
            s.delete_current()
            refresh_voices(comp)
    elif name == 'Suggest':
        kw = PO.suggest_keyword(vals.get('Transcript', ''))
        comp.par.Keyword = kw
        log('suggested keyword: %r' % kw)
    elif name in ('Varprev', 'Varnext', 'Shuffle'):
        v = int(vals.get('Variation', 0))
        v = max(0, v - 1) if name == 'Varprev' else (v + 1 if name == 'Varnext' else random.randrange(9999))
        comp.par.Variation = v
    elif name == 'Animplay':
        play(comp)
    elif name == 'Animstop':
        stop(comp)
    elif name == 'Exportpng':
        export_png(comp)
    elif name == 'Exportvideo':
        if comp.fetch('vp_video', None, search=False) and s.live_view:
            video_end(comp)                  # live: a second press stops the recording
        else:
            video_start(comp)
    elif name == 'Saveaudio':
        save_audio(comp)
    elif name == 'Liveclear':
        s.live_clear()
    elif name == 'Livesave':
        s.set_folder(voices_folder(comp, vals))
        e = s.live_save()
        if e is not None:
            refresh_voices(comp, select=e.stem)
            log('live audio saved as the voice "%s" (Exit live view to see its poster)' % e.name)
    elif name == 'Liveexit':
        if vals.get('Live'):
            run_later(comp, 'set_par', 'Live', False)
        if comp.fetch('vp_video', None, search=False):
            video_end(comp)
        s.live_leave()
        f = comp.op('live_flag')
        if f is not None and _par(f, 'const0value') is not None:
            f.par.const0value = 0
        show_view(comp)


def on_value(comp, name, val):
    s = studio(comp)
    if name == 'Organism':
        run_later(comp, 'show_organism', val)
    elif name == 'Voice':
        if val and val != 'none':
            s.select(val)
            s.stop()
            player_stop(comp)
        sync_voice_pars(comp)
    elif name == 'Voicesfolder':
        refresh_voices(comp)
    elif name in ('Voicename', 'Keyword', 'Transcript'):
        key = {'Voicename': 'name', 'Keyword': 'keyword', 'Transcript': 'transcript'}[name]
        s.set_meta(**{key: str(val)})
        if name == 'Voicename':
            names, labels = s.menu()
            p = _par(comp, 'Voice')
            if p is not None:
                p.menuLabels = labels
    elif name == 'Live':
        live(comp, bool(val))
    elif name == 'Livemode':
        p = _par(comp, 'Live')
        if p is not None and p.eval():
            run_later(comp, 'live', True)           # a frame later: the new mode is read from the parameter
    elif name == 'Record':
        if val:
            s.record_start()
        else:
            e = s.record_stop()
            if e is not None:
                refresh_voices(comp, select=e.stem)
                if web_params(comp).get('autoplay'):
                    play(comp)
    elif name == 'View':
        show_view(comp)
    elif name == 'Theme':
        th = PH.THEMES.get(str(val))
        if th is not None:                          # a theme fills in the three colours (Custom keeps them)
            for k, h in zip(('Col1', 'Col2', 'Col3'), th[1]):
                for c, v in zip('rgb', PR.hex_rgb01(h)):
                    set_par(comp, k + c, v)
    elif name[:4] in ('Col1', 'Col2', 'Col3'):
        run_later(comp, 'sync_theme')               # a frame later: a theme sets three colours one by one


def sync_theme(comp):
    """The Theme menu shows the theme whose colours are set, else Custom (as the web's theme menu)."""
    vals = values(comp)
    cur = tuple(PR.rgb_hex(vals[k]) for k in ('Col1', 'Col2', 'Col3'))
    name = next((n for n, (_, cols) in PH.THEMES.items() if cols == cur), 'custom')
    if str(vals.get('Theme', '')) != name:
        set_par(comp, 'Theme', name)


def show_view(comp):
    vals = values(comp)
    v = vals.get('View', 'poster')
    if v == 'poster' and studio(comp).in_live_view(web_params(comp, vals)):
        v = 'live'                                  # while live the container shows the clean live output
    target = comp.op({'poster': 'out_poster', 'live': 'out_live'}.get(v, 'debug_view'))
    if target is not None:
        comp.par.top = target.path
        if v in ('poster', 'live'):
            W, H = size(comp)
            comp.par.w, comp.par.h = W, H
        else:
            comp.par.w, comp.par.h = 1280, 720


def run_later(comp, fn, *args):
    """Call glue.<fn>(comp, *args) next frame (changing parameters inside a parameter callback is unsafe)."""
    try:
        run('op(%r).module.%s(op(%r), *%r)' % (comp.op('vp_glue').path, fn, comp.path, args),   # noqa: F821
            delayFrames=1)
    except Exception:
        globals()[fn](comp, *args)


# ------------------------------------------------------------------------------------------- per frame

def frame(comp):
    """Called at the start of every frame: playback end / loop, and cook the poster TOPs when something changed."""
    s = studio(comp)
    vals = values(comp)
    P = web_params(comp, vals)
    s.set_folder(voices_folder(comp, vals))
    video = comp.fetch('vp_video', None, search=False)
    if s.playing and s.ended:
        if P.get('loop') and not video:
            s.play(P)
            player_start(comp)
        else:
            stop(comp)
    if s.lp.ended_new:                              # a session that stopped by itself: Go live shows off
        s.lp.ended_new = False
        s.say('live session stopped by itself (%s): Save live audio as a voice, Export PNG, or Go live again'
              % s.lp.ended)
        if vals.get('Live'):
            run_later(comp, 'set_par', 'Live', False)
    sz = size(comp, vals, video['size'] if video else None)
    key = repr((sorted(P.items()), vals.get('Variation'), sz, s.current, len(s.entries)))
    live_view = s.in_live_view(P)
    if s.playing or s.busy() or s.live_on() or live_view or key != comp.fetch('vp_drawn', '', search=False):
        comp.store('vp_drawn', key)
        for n in ('poster', 'overlay'):
            o = comp.op(n)
            if o is not None:
                o.cook(force=True)
    if s.recording or s.live_on():
        r = comp.op('recorder')
        if r is not None:
            r.cook(force=True)


def _copy(scriptOp, img):
    try:
        scriptOp.copyNumpyArray(img)
    except Exception:                       # builds that only take float32
        scriptOp.copyNumpyArray(img.astype('float32') / 255.0)


def cook_poster(comp, scriptOp):
    s = studio(comp)
    vals = values(comp)
    P = web_params(comp, vals)
    video = comp.fetch('vp_video', None, search=False)
    W, H = size(comp, vals, video['size'] if video else None)
    try:
        cv = s.frame(P, int(vals.get('Variation', 0)), W, H)
        img = cv.rgba_u8(flip=True)
    except Exception:
        log('poster error:\n' + traceback.format_exc())
        import numpy as np
        img = np.zeros((H, W, 4), np.uint8)
        img[..., 0] = 160
        img[..., 3] = 255
        s.camera = 1.0
    _copy(scriptOp, img)
    cam = comp.op('camera')
    if cam is not None:
        for n in ('sx', 'sy'):
            p = _par(cam, n)
            if p is not None and abs(p.eval() - s.camera) > 1e-6:
                p.val = s.camera


def cook_overlay(comp, scriptOp):
    s = studio(comp)
    vals = values(comp)
    P = web_params(comp, vals)
    video = comp.fetch('vp_video', None, search=False)
    W, H = size(comp, vals, video['size'] if video else None)
    try:
        img = s.overlay(P, W, H, variation=int(vals.get('Variation', 0))).rgba_u8(flip=True)
    except Exception:
        log('overlay error:\n' + traceback.format_exc())
        import numpy as np
        img = np.zeros((H, W, 4), np.uint8)
    _copy(scriptOp, img)


def cook_recorder(comp, scriptOp):
    """New microphone samples -> Record and live. A time slice is taken once per frame: frame_exec force-cooks the
    recorder and TD may cook it again in the same frame (that used to feed the same slice twice)."""
    s = studio(comp)
    try:
        frame = absTime.frame                       # noqa: F821  (TD global)
    except Exception:
        frame = None
    fresh = frame is None or comp.fetch('vp_rec_frame', None, search=False) != frame
    if fresh and (s.recording or s.live_on()) and len(scriptOp.inputs):
        comp.store('vp_rec_frame', frame)
        inp = scriptOp.inputs[0]
        if inp.numChans and inp.numSamples:
            x = inp.numpyArray()
            if not getattr(inp, 'isTimeSlice', True) and not comp.fetch('vp_rec_warned', False, search=False):
                comp.store('vp_rec_warned', True)
                log('WARNING: in_mic is not time-sliced; Record / live may repeat audio')
            if s.recording:
                s.record_feed(x, inp.rate)
            if s.live_on():
                s.live_feed(x, inp.rate, web_params(comp))
    scriptOp.clear()
