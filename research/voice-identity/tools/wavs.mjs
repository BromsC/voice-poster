// Writes the synthetic takes as WAV files to a scratch folder (never into the repo) + their lean traits (index.json).
//   node wavs.mjs /scratch/dir [--set old|x] [--long 40]
// set old (default): the 8 speakers of measurements.md, 30 s takes (synth breath model v1).
// set x  (v15.1):    SPEAKERS_X, 14 speakers (breath model v2); each take is rendered 60 s long (as neutral.mjs) and its
//                    first 30 s are written, so the WAVs are the audio the v15.1 measurements used.
// Per speaker: takes 1–3 at −25 dBFS / 30 s; take 1 also at 6 s, 15 s, −40 and −10 dBFS.
// --long S (set x): takes 1–3 also at −25 dBFS / S s (≤ 60): a whole read of the script (≈ 40 s ≈ 22 s of voice).
import fs from 'node:fs';
import path from 'node:path';
import { SPEAKERS, SPEAKERS_X, takeSpeaker, take, atLevel, SR } from './voices.mjs';
import { wav16 } from '../../../tools/shape/synth.mjs';
import { toolFeat } from './features.mjs';
import { leanTraits } from './lean.mjs';
const arg = k => (process.argv.includes(k) ? process.argv[process.argv.indexOf(k) + 1] : null);
const dir = process.argv[2], set = arg('--set') || 'old', long = set === 'x' && arg('--long') ? +arg('--long') : 0;
fs.mkdirSync(dir, { recursive: true });
const index = [];
for (const [si, spk] of (set === 'x' ? SPEAKERS_X : SPEAKERS).entries()) for (const tk of [1, 2, 3]) {
  const y30 = take(takeSpeaker(spk, tk), { seed: 100 * tk + si, dur: set === 'x' ? 60 : 30 });
  for (const [level, len] of [[-25, 30], [-25, 6], [-25, 15], [-40, 30], [-10, 30], ...(long ? [[-25, long]] : [])]) {
    if (!(level === -25 && (len === 30 || len === long)) && tk !== 1) continue;      // the variants only for take 1
    const x = atLevel(y30, level, 7 + tk).slice(0, Math.round(len * SR)), f = path.join(dir, `${spk.name}_t${tk}_${level}_${len}s.wav`);
    fs.writeFileSync(f, wav16(x));
    const { ms, ...traits } = leanTraits(toolFeat(x).F);
    index.push({ spk: spk.name, si, take: tk, level, len, wav: f, traits });
  }
}
fs.writeFileSync(path.join(dir, 'index.json'), JSON.stringify(index, null, 1));
console.log(index.length, 'files');
