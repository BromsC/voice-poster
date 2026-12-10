// Writes the synthetic takes as WAV files to a scratch folder (never into the repo) + their lean traits (index.json).
//   node wavs.mjs /scratch/dir
import fs from 'node:fs';
import path from 'node:path';
import { SPEAKERS, takeSpeaker, take, atLevel, SR } from './voices.mjs';
import { wav16 } from '../../../tools/shape/synth.mjs';
import { toolFeat } from './features.mjs';
import { leanTraits } from './lean.mjs';
const dir = process.argv[2]; fs.mkdirSync(dir, { recursive: true });
const index = [];
for (const [si, spk] of SPEAKERS.entries()) for (const tk of [1, 2, 3]) {
  const y30 = take(takeSpeaker(spk, tk), { seed: 100 * tk + si, dur: 30 });
  for (const [level, len] of [[-25, 30], [-25, 6], [-25, 15], [-40, 30], [-10, 30]]) {
    if ((level !== -25 || len !== 30) && tk !== 1) continue;      // variants only for take 1
    const x = atLevel(y30, level, 7 + tk).slice(0, Math.round(len * SR)), f = path.join(dir, `${spk.name}_t${tk}_${level}_${len}s.wav`);
    fs.writeFileSync(f, wav16(x));
    const { ms, ...traits } = leanTraits(toolFeat(x).F);
    index.push({ spk: spk.name, si, take: tk, level, len, wav: f, traits });
  }
}
fs.writeFileSync(path.join(dir, 'index.json'), JSON.stringify(index, null, 1));
console.log(index.length, 'files');
