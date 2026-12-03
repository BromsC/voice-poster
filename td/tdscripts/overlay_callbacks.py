# Script TOP callbacks for `overlay` (from td/tdscripts/overlay_callbacks.py; built by td/tools/bundle.py).
# Cooked by frame_exec when a setting changed or while playing; the drawing lives in vp_studio (numpy).


def onSetupParameters(scriptOp):
    return


def onPulse(par):
    return


def onCook(scriptOp):
    op('vp_glue').module.cook_overlay(scriptOp.parent(), scriptOp)
    return
