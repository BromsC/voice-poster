# Parameter Execute DAT `par_exec` (from td/tdscripts/par_exec.py; built by td/tools/bundle.py).
# Handles the buttons and value changes on the voice_poster container: Calibrate, Reset, Restart (phase 1) and the
# poster pages (vp_glue.on_pulse / on_value).

import traceback

PHASE1 = ('Calibrate', 'Reset', 'Restart')


def _runtime():
    m = op('vp_runtime').module
    m.bind(op('vp_analysis').module, op('vp_debugview').module)
    return m.get(parent().path)


def onPulse(par):
    if par.name not in PHASE1:
        try:
            op('vp_glue').module.on_pulse(parent(), par.name)
        except Exception:
            print('[voice_poster] %s:\n%s' % (par.name, traceback.format_exc()))
        return
    try:
        name = par.name
        if name == 'Calibrate':
            secs = parent().par.Calibsecs.eval()
            _runtime().calibrate(secs)
            print('[voice_poster] calibrating for %.1f s: stay quiet' % secs)
        elif name == 'Reset':
            _runtime().reset()
            print('[voice_poster] analysis reset')
        elif name == 'Restart':
            f = op('in_file')
            p = getattr(f.par, 'cuepulse', None)
            if p is not None:
                p.pulse()
            elif getattr(f.par, 'cue', None) is not None:
                f.par.cue = 1
                run("op(%r).par.cue = 0" % f.path, delayFrames=2)
            else:
                print('[voice_poster] in_file has no cue parameter; names: %s'
                      % ', '.join(sorted(x.name for x in f.pars() if 'cue' in x.name.lower() or 'play' in x.name.lower())))
    except Exception as e:
        print('[voice_poster] par_exec %s: %s' % (par.name, e))
    return


def onValueChange(par, prev):
    try:
        op('vp_glue').module.on_value(parent(), par.name, par.eval())
    except Exception:
        print('[voice_poster] %s:\n%s' % (par.name, traceback.format_exc()))
    return


def onValuesChanged(changes):
    return


def onExpressionChange(par, val, prev):
    return


def onExportChange(par, val, prev):
    return


def onEnableChange(par, val, prev):
    return


def onModeChange(par, val, prev):
    return
