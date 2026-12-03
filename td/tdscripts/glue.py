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

STORE = 'vp_values'          # comp storage: values of organism settings while their parameters are hidden


def log(msg):
    print('[voice_poster] ' + msg)


def studio(comp):
    return ST.get(comp.path)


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
    live(comp, mode == 'bloom' and bool(st.get('Live', False)))


def live(comp, on):
    """Live colonies on (listening; the microphone is switched on via live_flag) or paused."""
    s = studio(comp)
    if on and not s.live_listening:
        stop(comp)
        s.live_start()
    elif not on and s.live_listening:
        s.live_pause()
        if comp.fetch('vp_video', None, search=False):
            video_end(comp)
    if not on and values(comp).get('Organism') != 'bloom':
        s.live_exit()
    f = comp.op('live_flag')
    if f is not None:
        p = _par(f, 'const0value')
        if p is not None and p.eval() != (1 if on else 0):
            p.val = 1 if on else 0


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
    if s.live_view and vals.get('Organism') == 'bloom':
        if not s.live_listening:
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
    elif name == 'Liveexit':
        s.live_exit()
        if vals.get('Live'):
            run_later(comp, 'set_par', 'Live', False)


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


def show_view(comp):
    v = values(comp).get('View', 'poster')
    target = comp.op('out_poster') if v == 'poster' else comp.op('debug_view')
    if target is not None:
        comp.par.top = target.path
        if v == 'poster':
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
    sz = size(comp, vals, video['size'] if video else None)
    key = repr((sorted(P.items()), vals.get('Variation'), sz, s.current, len(s.entries)))
    if s.playing or s.busy() or s.live_listening or key != comp.fetch('vp_drawn', '', search=False):
        comp.store('vp_drawn', key)
        for n in ('poster', 'overlay'):
            o = comp.op(n)
            if o is not None:
                o.cook(force=True)
    if s.recording or s.live_listening:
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
        img = s.overlay(P, W, H).rgba_u8(flip=True)
    except Exception:
        log('overlay error:\n' + traceback.format_exc())
        import numpy as np
        img = np.zeros((H, W, 4), np.uint8)
    _copy(scriptOp, img)


def cook_recorder(comp, scriptOp):
    s = studio(comp)
    if (s.recording or s.live_listening) and len(scriptOp.inputs):
        inp = scriptOp.inputs[0]
        if inp.numChans and inp.numSamples:
            x = inp.numpyArray()
            if s.recording:
                s.record_feed(x, inp.rate)
            if s.live_listening:
                s.live_feed(x, inp.rate)
    scriptOp.clear()
