# Build template (td/tdscripts/build.py). td/tools/bundle.py prepends SOURCES / VP_BUILD and writes the result to
# td/build_voice_poster.py. Runs inside TouchDesigner: creates /project1/voice_poster from scratch (idempotent).
# Every built-in parameter it sets is checked; a name this TD build doesn't have is reported with the closest real
# names instead of stopping the build. Anything else that fails removes the half-built container.

import difflib
import traceback

LOG = []
WARN = []


def _log(msg):
    LOG.append(msg)
    print('[voice_poster] ' + msg)


def _warn(msg):
    WARN.append(msg)
    print('[voice_poster] WARNING ' + msg)


class Expr(str):
    """A parameter value that should be set as a Python expression."""


def _optype(name):
    t = globals().get(name)
    if t is None:
        import td
        t = getattr(td, name, None)
    if t is None:
        raise RuntimeError('this TouchDesigner build has no operator type %s' % name)
    return t


def _getpar(o, name):
    try:
        return getattr(o.par, name)
    except Exception:
        return None


def _closest(o, name):
    try:
        names = [p.name for p in o.pars()]
    except Exception:
        return '?'
    return ', '.join(difflib.get_close_matches(name, names, n=4, cutoff=0.4)) or 'none'


def setp(o, name, value):
    """o.par.<name> = value (or expression). Missing names and rejected values are reported, not fatal."""
    p = _getpar(o, name)
    if p is None:
        _warn('%s has no parameter "%s" (closest: %s)' % (o.name, name, _closest(o, name)))
        return None
    try:
        if isinstance(value, Expr):
            p.expr = str(value)
            p.mode = ParMode.EXPRESSION
        else:
            p.val = value
    except Exception as e:
        menu = getattr(p, 'menuNames', None)
        _warn('%s.par.%s = %r failed (%s)%s' % (o.name, name, value, e, ' menu: %s' % list(menu) if menu else ''))
        return None
    return p


def menu_pick(o, name, wanted):
    """First menu name of o.par.<name> that contains one of `wanted` (in order); None if no such menu."""
    p = _getpar(o, name)
    names = list(getattr(p, 'menuNames', []) or []) if p is not None else []
    for w in wanted:
        for n in names:
            if w in n.lower():
                return n
    if p is not None:
        _warn('%s.par.%s: none of %s in menu %s' % (o.name, name, wanted, names))
    return None


def _exec_module(name):
    ns = {'__name__': name}
    exec(compile(SOURCES[name], name, 'exec'), ns)
    return ns


def _text_dat(comp, name, text, x, y):
    d = comp.op(name)
    if d is None:
        d = comp.create(_optype('textDAT'), name)
    d.text = text
    d.nodeX, d.nodeY = x, y
    return d


def _custom_pars(comp, specs):
    pages = {}
    for page, name, label, key, kind, default, a, b in specs:
        pg = pages.get(page)
        if pg is None:
            pg = pages[page] = comp.appendCustomPage(page)
        if kind == 'menu':
            p = pg.appendMenu(name, label=label)[0]
            p.menuNames = a
            p.menuLabels = b
            p.default = default
            p.val = default
        elif kind == 'float':
            p = pg.appendFloat(name, label=label)[0]
            p.normMin, p.normMax = a, b
            p.default = default
            p.val = default
        elif kind == 'toggle':
            p = pg.appendToggle(name, label=label)[0]
            p.default = bool(default)
            p.val = bool(default)
        elif kind == 'pulse':
            pg.appendPulse(name, label=label)
        elif kind == 'file':
            pg.appendFile(name, label=label)
        else:
            raise ValueError('unknown parameter kind %s' % kind)


def _wire(src, dst, i=0):
    """src's output -> dst's input i. Connected to an operator, TD always uses input 0 (a second wire replaces the
    first), so the input connector is named explicitly. Checked afterwards."""
    ic = dst.inputConnectors
    if i < len(ic):
        src.outputConnectors[0].connect(ic[i])
    else:
        src.outputConnectors[0].connect(dst)
    got = [o.path for o in dst.inputs]
    if len(got) <= i or got[i] != src.path:
        _warn('wiring %s -> %s input %d failed: %s has %d input connectors, inputs now %s'
              % (src.name, dst.name, i, dst.name, len(ic), [p.split('/')[-1] for p in got]))


def _report_menu(o, name):
    p = _getpar(o, name)
    if p is not None and getattr(p, 'menuNames', None):
        _log('  %s.par.%s menu = %s (now %r)' % (o.name, name, list(p.menuNames), p.eval()))


def _old_values(old):
    """Custom parameter values of the previous build (so a rebuild keeps the settings)."""
    keep = {}
    try:
        pars = list(old.customPars)
    except Exception:
        pars = [p for p in old.pars() if getattr(p, 'isCustom', False)]
    for p in pars:
        try:
            if not getattr(p, 'isPulse', False):
                keep[p.name] = p.eval()
        except Exception:
            pass
    try:
        st = old.fetch('vp_values', None, search=False)
        if st:
            for k, v in st.items():
                keep.setdefault(k, v)
    except Exception:
        pass
    for base in ('Col1', 'Col2', 'Col3'):
        if base + 'r' in keep:
            keep[base] = (keep[base + 'r'], keep[base + 'g'], keep[base + 'b'])
    return keep


def _poster_network(c, mic):
    """poster (grain, Script TOP) -> camera (Transform TOP: pulse / push-in) -> compose (Over TOP, with overlay on
    top) -> out_poster (Null TOP, the container's output). voice_player + voice_out play the voice; recorder collects
    the microphone while Record is on; video_out records out_poster + the voice."""
    x0 = 1000
    po = c.create(_optype('scriptTOP'), 'poster')
    po.nodeX, po.nodeY = x0, 250
    cb = _text_dat(c, 'poster_callbacks', SOURCES['poster_callbacks'], x0, 400)
    if setp(po, 'callbacks', cb.path) is None:
        raise RuntimeError('cannot attach callbacks to the poster Script TOP')
    cam = c.create(_optype('transformTOP'), 'camera')
    cam.nodeX, cam.nodeY = x0 + 200, 250
    _wire(po, cam)
    setp(cam, 'sx', 1.0)
    setp(cam, 'sy', 1.0)
    ov = c.create(_optype('scriptTOP'), 'overlay')
    ov.nodeX, ov.nodeY = x0 + 200, 400
    ocb = _text_dat(c, 'overlay_callbacks', SOURCES['overlay_callbacks'], x0 + 200, 550)
    if setp(ov, 'callbacks', ocb.path) is None:
        raise RuntimeError('cannot attach callbacks to the overlay Script TOP')
    # glyph_text draws the symbols and the type one string at a time; vp_glue reads it back (numpyArray) into the
    # numpy poster. It is not wired to anything. Every parameter vp_glue sets is set here once, so a wrong name
    # shows up as a build warning (with the closest real names).
    gt = c.create(_optype('textTOP'), 'glyph_text')
    gt.nodeX, gt.nodeY = x0 + 200, 700
    r = menu_pick(gt, 'outputresolution', ['custom'])
    if r:
        setp(gt, 'outputresolution', r)
    setp(gt, 'resolutionw', 256)
    setp(gt, 'resolutionh', 256)
    for n in ('alignx', 'aligny'):
        m = menu_pick(gt, n, ['center'])
        if m:
            setp(gt, n, m)
    for n, v in (('fontcolorr', 1.0), ('fontcolorg', 1.0), ('fontcolorb', 1.0), ('bgalpha', 0.0), ('font', 'Inter'),
                 ('fontsizex', 64.0), ('text', 'voice')):
        setp(gt, n, v)
    opt = [n for n in ('bold', 'fontsizey', 'fontautosize', 'wordwrap', 'fontalpha', 'fontfile', 'bgcolorr')
           if _getpar(gt, n) is not None]
    print('[voice_poster] glyph_text optional parameters found: %s; evalTextSize: %s'
          % (', '.join(opt) or 'none', hasattr(gt, 'evalTextSize')))
    comp = c.create(_optype('overTOP'), 'compose')
    comp.nodeX, comp.nodeY = x0 + 400, 300
    _wire(ov, comp, 0)            # first input goes over the second
    _wire(cam, comp, 1)
    out = c.create(_optype('nullTOP'), 'out_poster')
    out.nodeX, out.nodeY = x0 + 600, 300
    _wire(comp, out)
    ol = c.create(_optype('nullTOP'), 'out_live')        # the clean live output (Live page: Go live)
    ol.nodeX, ol.nodeY = x0 + 600, 450
    _wire(comp, ol)

    pl = c.create(_optype('audiofileinCHOP'), 'voice_player')
    pl.nodeX, pl.nodeY = x0, -100
    sq = menu_pick(pl, 'playmode', ['sequential'])
    if sq:
        setp(pl, 'playmode', sq)
    setp(pl, 'play', False)
    rp = menu_pick(pl, 'repeat', ['off', 'no', 'once']) if _getpar(pl, 'repeat') is not None else None
    if rp:
        setp(pl, 'repeat', rp)
    unit = menu_pick(pl, 'cuepointunit', ['seconds', 'S']) if _getpar(pl, 'cuepointunit') is not None else None
    if unit:
        setp(pl, 'cuepointunit', unit)
    vo = c.create(_optype('audiodeviceoutCHOP'), 'voice_out')
    vo.nodeX, vo.nodeY = x0 + 200, -100
    _wire(pl, vo)
    setp(vo, 'active', False)

    rec = c.create(_optype('scriptCHOP'), 'recorder')
    rec.nodeX, rec.nodeY = 200, 300
    _wire(mic, rec)
    rcb = _text_dat(c, 'recorder_callbacks', SOURCES['recorder_callbacks'], 200, 450)
    if setp(rec, 'callbacks', rcb.path) is None:
        raise RuntimeError('cannot attach callbacks to the recorder Script CHOP')

    mv = c.create(_optype('moviefileoutTOP'), 'video_out')
    mv.nodeX, mv.nodeY = x0 + 800, 300
    _wire(out, mv)
    setp(mv, 'record', False)
    setp(mv, 'audiochop', pl.path)
    vt = menu_pick(mv, 'type', ['movie'])
    if vt:
        setp(mv, 'type', vt)

    vd = _text_dat(c, 'voice_data', '', x0 + 600, 100)
    vd.nodeX, vd.nodeY = x0 + 600, 100


def build():
    root = op('/project1') or me.parent()
    old = root.op('voice_poster')
    keep = {}
    if old is not None:
        if me.path.startswith(old.path + '/'):
            raise RuntimeError('this script is inside %s; drop it into %s instead and run it again'
                               % (old.path, root.path))
        keep = _old_values(old)
        old.destroy()
    c = root.create(_optype('containerCOMP'), 'voice_poster')
    try:
        if me.parent() == root:
            c.nodeX, c.nodeY = me.nodeX + 250, me.nodeY
        _build_inside(c, keep)
    except Exception:
        try:
            c.destroy()
        except Exception:
            pass
        raise
    return c


def _build_inside(c, keep=None):
    keep = keep or {}
    runtime = _exec_module('vp_runtime')

    # code (Text DATs, imported as modules by the callbacks)
    for i, name in enumerate(MODULE_DATS):
        _text_dat(c, name, SOURCES[name], -200 * (i // 8), -600 - 130 * (i % 8))

    # parameters: the poster pages (Voices ... Output), then phase 1 (Input, Analysis, Debug)
    glue = c.op('vp_glue').module
    mode = glue.create_pages(c, keep)
    _custom_pars(c, runtime['PAR_SPECS'])
    for name, v in keep.items():
        p = _getpar(c, name)
        if p is not None and any(name == s[1] for s in runtime['PAR_SPECS']):
            try:
                p.val = v
            except Exception:
                pass
    _log('poster pages created, organism %s; %d settings kept from the previous build' % (mode, len(keep)))

    # inputs
    mic = c.create(_optype('audiodeviceinCHOP'), 'in_mic')
    mic.nodeX, mic.nodeY = 0, 200
    flag = c.create(_optype('constantCHOP'), 'live_flag')        # 1 while Go live is on (any organism)
    flag.nodeX, flag.nodeY = 0, 350
    setp(flag, 'const0name', 'live')
    setp(flag, 'const0value', 0)
    setp(mic, 'active', Expr("parent().par.Source.eval() == 'mic' or bool(parent().par.Record.eval()) or "
                             "op('live_flag').par.const0value.eval() > 0"))
    setp(mic, 'bufferlength', 0.05)

    fin = c.create(_optype('audiofileinCHOP'), 'in_file')
    fin.nodeX, fin.nodeY = 0, 50
    setp(fin, 'file', Expr("parent().par.File.eval()"))
    sq = menu_pick(fin, 'playmode', ['sequential'])
    if sq:
        setp(fin, 'playmode', sq)
    setp(fin, 'play', Expr("parent().par.Play.eval()"))

    osc = c.create(_optype('audiooscillatorCHOP'), 'in_test')
    osc.nodeX, osc.nodeY = 0, -100
    sine = menu_pick(osc, 'wavetype', ['sin']) or 'sine'
    saw = menu_pick(osc, 'wavetype', ['ramp', 'saw']) or sine
    setp(osc, 'wavetype', Expr("%r if parent().par.Testsignal.eval() == 'buzz' else %r" % (saw, sine)))
    setp(osc, 'frequency', Expr("100.0 * 4.0 ** ((absTime.seconds % 4.0) / 4.0) "
                                "if parent().par.Testsignal.eval() == 'sweep' else parent().par.Testfreq.eval()"))
    # RMS level in dBFS: sine peak = sqrt(2) * rms, sawtooth peak = sqrt(3) * rms
    setp(osc, 'amp', Expr("10.0 ** (parent().par.Testlevel.eval() / 20.0) * "
                          "(1.7320508 if parent().par.Testsignal.eval() == 'buzz' else 1.4142136)"))
    setp(osc, 'rate', 48000)

    sw = c.create(_optype('switchCHOP'), 'in_switch')
    sw.nodeX, sw.nodeY = 200, 50
    for i, src in enumerate((mic, fin, osc)):
        _wire(src, sw, i)
    setp(sw, 'index', Expr("parent().par.Source.menuIndex"))

    mon = c.create(_optype('audiodeviceoutCHOP'), 'monitor')
    mon.nodeX, mon.nodeY = 400, 200
    _wire(sw, mon)
    setp(mon, 'active', Expr("bool(parent().par.Monitor.eval())"))
    setp(mon, 'volume', Expr("parent().par.Monitorvol.eval()"))

    # analyser
    an = c.create(_optype('scriptCHOP'), 'analyzer')
    an.nodeX, an.nodeY = 400, 50
    _wire(sw, an)
    cb = _text_dat(c, 'analyzer_callbacks', SOURCES['analyzer_callbacks'], 400, -100)
    if setp(an, 'callbacks', cb.path) is None:
        raise RuntimeError('cannot attach callbacks to the analyzer Script CHOP')
    feat = c.create(_optype('nullCHOP'), 'features')
    feat.nodeX, feat.nodeY = 600, 50
    _wire(an, feat)

    # debug panel
    dv = c.create(_optype('scriptTOP'), 'debug_view')
    dv.nodeX, dv.nodeY = 800, 50
    dcb = _text_dat(c, 'debug_callbacks', SOURCES['debug_callbacks'], 800, -100)
    if setp(dv, 'callbacks', dcb.path) is None:
        raise RuntimeError('cannot attach callbacks to the debug_view Script TOP')
    _poster_network(c, mic)

    # per-frame driver + pulse buttons
    fx = c.create(_optype('executeDAT'), 'frame_exec')
    fx.text = SOURCES['frame_exec']
    fx.nodeX, fx.nodeY = 600, -300
    setp(fx, 'framestart', True)
    setp(fx, 'active', True)
    px = c.create(_optype('parameterexecuteDAT'), 'par_exec')
    px.text = SOURCES['par_exec']
    px.nodeX, px.nodeY = 800, -300
    setp(px, 'op', c.path)
    setp(px, 'pars', '*')
    setp(px, 'onpulse', True)
    setp(px, 'valuechange', True)
    setp(px, 'active', True)

    # first cooks: surface errors right away
    glue.refresh_voices(c)
    glue.show_view(c)
    for o in (an, dv, c.op('poster'), c.op('overlay')):
        try:
            o.cook(force=True)
        except Exception as e:
            _warn('first cook of %s raised %s' % (o.name, e))
        errs = ''
        try:
            errs = (o.errors() or '') + (o.warnings() or '')
        except Exception:
            pass
        if errs:
            _warn('%s reports: %s' % (o.name, errs))
    _log('menus this TouchDesigner build offers (for the record):')
    for o, n in ((mic, 'device'), (mic, 'driver'), (fin, 'playmode'), (osc, 'wavetype')):
        _report_menu(o, n)
    expected = len(_exec_module('vp_analysis')['SCALARS']) + 1 + 48
    try:
        nch = an.numChans
    except Exception:
        nch = -1
    if nch == expected:
        _log('analyzer outputs %d channels: OK' % nch)
    else:
        _warn('analyzer outputs %d channels, expected %d (see the analyzer errors above)' % (nch, expected))


def main():
    print('[voice_poster] building %s (fully offline, no network code) ...' % VP_BUILD)
    try:
        c = build()
    except Exception:
        print('[voice_poster] BUILD FAILED - nothing was left half-built. Paste everything below to Claude:')
        print(traceback.format_exc())
        for m in WARN:
            print('[voice_poster]   warning: ' + m)
        return None
    print('[voice_poster] built %s  (%d warnings)' % (c.path, len(WARN)))
    for m in WARN:
        print('[voice_poster]   warning: ' + m)
    print('[voice_poster] the poster shows in the viewer of %s (Output > Container shows: Poster / Analysis debug '
          'panel). Voices page: Add demo voice to start.' % c.path)
    return c


main()
