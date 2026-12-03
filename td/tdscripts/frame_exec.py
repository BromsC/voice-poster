# Execute DAT `frame_exec` (from td/tdscripts/frame_exec.py; built by td/tools/bundle.py).
# Cooks the analyser at the start of every frame, so no audio slice is skipped even when nothing is viewing it,
# and redraws the debug panel while "Draw debug panel" is on.


def onFrameStart(frame):
    try:
        a = op('analyzer')
        if a is not None:
            a.cook(force=True)
        d = op('debug_view')
        if d is not None and parent().par.Debugview.eval():
            d.cook(force=True)
    except Exception as e:
        print('[voice_poster] frame_exec:', e)
    return


def onFrameEnd(frame):
    return


def onStart():
    return


def onCreate():
    return


def onExit():
    return


def onPlayStateChange(state):
    return


def onDeviceChange():
    return


def onProjectPreSave():
    return


def onProjectPostSave():
    return
