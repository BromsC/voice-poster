# Script CHOP callbacks for `analyzer` (from td/tdscripts/analyzer_callbacks.py; built by td/tools/bundle.py).
# Kept thin on purpose: the analysis lives in vp_analysis / vp_runtime and is tested outside TouchDesigner.
# Input: new audio samples each cook (time-sliced), any channel count and sample rate.
# Output: one sample per channel = the newest 10 ms analysis frame + `onsets_new` + spec0..spec47.

import traceback


def _runtime():
    m = op('vp_runtime').module
    m.bind(op('vp_analysis').module, op('vp_debugview').module)
    return m.get(parent().path)


def _par(comp, name):
    try:
        p = getattr(comp.par, name)
    except Exception:
        return None
    return None if p is None else p.eval()


def onSetupParameters(scriptOp):
    return


def onPulse(par):
    return


def onCook(scriptOp):
    comp = scriptOp.parent()
    rt = None
    try:
        rt = _runtime()
        rt.configure_from_pars(lambda name: _par(comp, name))
        rt.source = str(_par(comp, 'Source') or '')
        frame = absTime.frame
        if rt.last_cook_frame != frame:          # never feed the same time slice twice
            rt.last_cook_frame = frame
            if len(scriptOp.inputs):
                inp = scriptOp.inputs[0]
                if inp.numChans and inp.numSamples:
                    rt.feed(inp.numpyArray(), inp.rate, inp.isTimeSlice)
        rt.error = ''
    except Exception as e:
        msg = '%s: %s' % (type(e).__name__, e)
        if rt is not None:
            if rt.error != msg:
                print('[voice_poster] analyzer error:\n' + traceback.format_exc())
            rt.error = msg
        else:
            print('[voice_poster] analyzer could not start:\n' + traceback.format_exc())
    scriptOp.clear()
    scriptOp.numSamples = 1
    if rt is None:
        scriptOp.appendChan('error')[0] = 1.0
        return
    names, vals = rt.channels()
    for name, v in zip(names, vals):
        scriptOp.appendChan(name)[0] = float(v)
    return
