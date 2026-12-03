# Script TOP callbacks for `debug_view` (from td/tdscripts/debug_callbacks.py; built by td/tools/bundle.py).
# Draws the analysis debug panel (vp_debugview, numpy) and copies it into the TOP every frame.

import traceback

import numpy as np

W, H = 1280, 720


def _runtime():
    m = op('vp_runtime').module
    m.bind(op('vp_analysis').module, op('vp_debugview').module)
    return m.get(parent().path)


def onSetupParameters(scriptOp):
    return


def onPulse(par):
    return


def onCook(scriptOp):
    _ = absTime.frame                       # time dependent: cook every frame
    try:
        img = _runtime().render(W, H, flip=True)
    except Exception:
        print('[voice_poster] debug view error:\n' + traceback.format_exc())
        img = np.zeros((H, W, 4), dtype=np.uint8)
        img[..., 0] = 160
        img[..., 3] = 255
    try:
        scriptOp.copyNumpyArray(img)
    except Exception:                       # builds that only take float32
        scriptOp.copyNumpyArray(img.astype(np.float32) / 255.0)
    return
