# Script CHOP callbacks for `recorder` (from td/tdscripts/recorder_callbacks.py; built by td/tools/bundle.py).
# Input: in_mic. While Voices > Record is on, frame_exec cooks it every frame and the new microphone samples are
# collected; turning Record off writes them to a WAV in the Voices folder.


def onSetupParameters(scriptOp):
    return


def onPulse(par):
    return


def onCook(scriptOp):
    op('vp_glue').module.cook_recorder(scriptOp.parent(), scriptOp)
    return
