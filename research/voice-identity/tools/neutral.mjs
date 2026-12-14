// v15.1: measures every lean trait and candidate (lean.mjs) on the synthetic sets (dev only; no audio is written).
//   node neutral.mjs out.json [--set x|old]       (x: default; 4 worker threads, ~3 min)
// set x   = SPEAKERS_X (14 speakers, synth breath model v2), 3 takes of 60 s each (seed 100·take + speaker index):
//           the first 30 s at −40 / −25 / −10 dBFS, the first 6 / 15 s and all 60 s at −25 dBFS, and prefixes cut at
//           2 … 25 s of VOICE (frames leanTraits counts as voiced), at −25 dBFS
// set old = SPEAKERS (the 8 of measurements.md, breath model v1), 3 takes of 30 s at −40 / −25 / −10 dBFS (= wavs.mjs)
// Each row: { set, spk, si, sex, take, level, len (s of audio), vTarget (voiced-s prefix or null), t (all lean outputs) }
import fs from 'node:fs';
import os from 'node:os';
import { Worker, isMainThread, parentPort, workerData } from 'node:worker_threads';
import { fileURLToPath } from 'node:url';

export const VSEC = [2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25];
if (isMainThread) {
  const set = process.argv.includes('--set') ? process.argv[process.argv.indexOf('--set') + 1] : 'x';
  const { SPEAKERS, SPEAKERS_X } = await import('./voices.mjs');
  const n = (set === 'x' ? SPEAKERS_X : SPEAKERS).length, W = Math.min(os.cpus().length, 4), rows = [];
  await Promise.all(Array.from({ length: W }, (_, w) => new Promise((res, rej) => {
    const wk = new Worker(fileURLToPath(import.meta.url), { workerData: { set, sis: [...Array(n).keys()].filter(i => i % W === w) } });
    wk.on('message', m => { if (m.row) rows.push(m.row); else process.stderr.write(m.log + '\n'); }); wk.on('error', rej); wk.on('exit', res);
  })));
  rows.sort((a, b) => a.si - b.si || a.take - b.take || a.level - b.level || a.len - b.len);
  fs.writeFileSync(process.argv[2], JSON.stringify(rows)); console.log(rows.length, 'rows →', process.argv[2]);
} else {
  const { SPEAKERS, SPEAKERS_X, takeSpeaker, take, atLevel, to16k, SR, sexOf } = await import('./voices.mjs');
  const { toolAnalyse } = await import('./features.mjs');
  const { leanTraits, voicedMask } = await import('./lean.mjs');
  const { set, sis } = workerData, SP = set === 'x' ? SPEAKERS_X : SPEAKERS, dur = set === 'x' ? 60 : 30;
  const meas = x48 => { const { ms, ...t } = leanTraits(toolAnalyse.analyse(to16k(x48))); return t; };
  for (const si of sis) for (const tk of [1, 2, 3]) {
    const spk = SP[si], y = take(takeSpeaker(spk, tk), { seed: 100 * tk + si, dur }), base = { set, spk: spk.name, si, sex: sexOf(spk.name), take: tk };
    const emit = (level, len, vTarget, x) => parentPort.postMessage({ row: { ...base, level, len, vTarget, t: meas(x) } });
    for (const L of [-40, -25, -10]) { const x = atLevel(y, L, 7 + tk); emit(L, 30, null, x.subarray(0, 30 * SR)); }
    if (set === 'x') {
      const x = atLevel(y, -25, 8);   // the −25 dBFS take (noise seed 7 + 1, as take 1's variants in wavs.mjs)
      const xr = atLevel(y, -25, 7 + tk);
      for (const len of [6, 15]) emit(-25, len, null, xr.subarray(0, len * SR));
      emit(-25, 60, null, xr);
      const F = toolAnalyse.analyse(to16k(xr)), vm = voicedMask(F), cum = []; let c = 0;
      for (let i = 0; i < vm.length; i++) { c += vm[i]; cum.push(c); }
      for (const V of VSEC) { const i = cum.findIndex(v => v >= V * 50); if (i < 0) continue;
        const len = (i * 320 + 1024) / 16000 + 0.02; emit(-25, +len.toFixed(2), V, xr.subarray(0, Math.round(len * SR))); }
      void x;
    }
    parentPort.postMessage({ log: `${spk.name} t${tk}` });
  }
}
