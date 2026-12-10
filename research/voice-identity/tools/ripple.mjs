// Claim 6: the current syllable counter on a steady vowel with a small level ripple (3 Hz sinusoidal, +-dB).
import { vowel, SPEAKERS } from '../../../tools/shape/synth.mjs';
import { atLevel } from './voices.mjs';
import { toolFeat } from './features.mjs';
import { leanTraits } from './lean.mjs';
for (const rip of [0, 0.5, 1, 2, 4]) for (const L of [-40, -25]) {
  const y = atLevel(vowel(SPEAKERS[1], 'a', { dur: 4, ripple: rip, level: -25, lead: 1 }), L);
  const t = toolFeat(y), l = leanTraits(t.F);
  console.log(`ripple ±${rip} dB @${L} dBFS: tool ${t.toolRate.toFixed(2)} syl/s, lean ${l.nucRate.toFixed(2)} nuclei/s`);
}
