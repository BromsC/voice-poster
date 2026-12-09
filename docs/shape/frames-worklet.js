// Voice Shape live input: mixes the mic down to mono and forwards blocks of 512 samples to the main thread.
// No analysis here: the main thread runs the same analyseFrame() as file mode.
class VoiceShapeFrames extends AudioWorkletProcessor {
  constructor() { super(); this.buf = new Float32Array(512); this.n = 0; }
  process(inputs) {
    const ch = inputs[0];
    if (!ch || !ch.length) return true;
    const len = ch[0].length, nc = ch.length;
    for (let i = 0; i < len; i++) {
      let s = 0; for (let c = 0; c < nc; c++) s += ch[c][i];
      this.buf[this.n++] = s / nc;
      if (this.n === this.buf.length) { this.port.postMessage(this.buf, [this.buf.buffer]); this.buf = new Float32Array(512); this.n = 0; }
    }
    return true;
  }
}
registerProcessor('voice-shape-frames', VoiceShapeFrames);
