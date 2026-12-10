// Runs the synthetic grid: 8 speakers x 3 takes x 3 levels x prefixes, all three extractors. Writes JSON (argv[2]).
//   node measure.mjs out.json
import fs from 'node:fs';
import { SPEAKERS, takeSpeaker, take, atLevel, SR } from './voices.mjs';
import { toolFeat, dspFeat } from './features.mjs';
import { leanTraits } from './lean.mjs';

const LEVELS = [-40, -25, -10], LENS = [3, 6, 10, 15, 20, 30], TAKES = [1, 2, 3], rows = [];
for (const [si, spk] of SPEAKERS.entries()) for (const tk of TAKES) {
  const y30 = take(takeSpeaker(spk, tk), { seed: 100 * tk + si, dur: 30 });
  for (const L of LEVELS) {
    const yl = atLevel(y30, L, 7 + tk);
    for (const len of LENS) {
      const x = yl.subarray(0, Math.round(len * SR));
      const t0 = performance.now(), tf = toolFeat(x), tTool = performance.now() - t0;
      const le = leanTraits(tf.F), d = dspFeat(x);
      const { F, ...tool } = tf, { frames, ms, ...dsp } = d, { ms: msLean, ...lean } = le;
      rows.push({ spk: spk.name, si, take: tk, level: L, len, tool, dsp, lean, ms: { tool: tTool, dsp: ms.dsp, extra: ms.extra, lean: msLean } });
    }
    process.stderr.write(`${spk.name} t${tk} ${L}\n`);
  }
}
fs.writeFileSync(process.argv[2] || 'measure.json', JSON.stringify(rows));
