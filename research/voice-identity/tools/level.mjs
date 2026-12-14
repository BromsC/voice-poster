// v15.2: recording level guard — how far clarity (Edge, Hue) drifts as the recording gets quieter, and when a loud take
// clips (dev only; no audio is written).
//   node level.mjs out.json            (4 worker threads, ~4 min)
//   node level.mjs --stats out.json    (the table for research/voice-identity/v15/level-colour.md)
//   node level.mjs --noise out2.json   (is it the level or the signal-to-noise ratio? voice at −25 / −20 dBFS over a louder
//                                       room, −57 … −47 dBFS, against the same SNR reached by a quieter voice)
//   node level.mjs --noise-stats out2.json
// SPEAKERS_X (14 speakers, breath model v2), 3 takes, the first 30 s of each 60 s take (as neutral.mjs), re-levelled with
// voices.mjs atLevel(): voice RMS at L dBFS + the fixed −62 dBFS room / mic noise floor, clipped at full scale.
// L = −5 … −45 dBFS. Per row: lean traits (levelDb = what the page shows), clarity (CONFIG.CLARITY of the page), the hue
// index s, and clipPct = % of 48 kHz samples with |x| ≥ 0.98 (the page's "at or near full scale").
import fs from 'node:fs';
import os from 'node:os';
import { Worker, isMainThread, parentPort, workerData } from 'node:worker_threads';
import { fileURLToPath } from 'node:url';

export const LEVELS = [-5, -10, -15, -20, -25, -27.5, -30, -32.5, -35, -37.5, -40, -42.5, -45];
// [voice RMS, room noise] (dBFS); [−25, −62] is the reference (= LEVELS −25)
export const NOISE = [[-25, -62], [-25, -57], [-25, -52], [-25, -47], [-20, -47], [-30, -62], [-35, -62], [-40, -62]];
// voices.mjs atLevel() with the room noise as a parameter (identical for noiseDb = −62)
function atLevelN(y, level, seed, noiseDb, mulberry32) {
  const g = 10 ** ((level + 25) / 20), nf = 10 ** (noiseDb / 20), r = mulberry32(seed), o = new Float32Array(y.length);
  let p = 0;
  for (let i = 0; i < y.length; i++) { const w = 2 * r() - 1; p = 0.97 * p + 0.25 * w;
    o[i] = Math.max(-1, Math.min(1, y[i] * g + nf * (0.6 * w + p) * 1.2)); }
  return o;
}
// the page's CONFIG (docs/v15-voice.html): clarity line, trait bounds behind the hue index, hue weights
const CL = { f0Slope: -0.232, f0Ref: 8.8 }, BR = { a: -5.72, b: -3.47 }, CA = { a: 26.3, b: 15.9 }, HUE = { wBright: 0.4, sd: 0.76 };
const clarity = t => t.cpp50 - CL.f0Slope * (t.f0st - CL.f0Ref);
const hueS = t => { const z = (x, c) => 4 * ((x - c.a) / (c.b - c.a) - 0.5); return HUE.wBright * z(t.centFmtMean, BR) + (1 - HUE.wBright) * z(clarity(t), CA); };

if (process.argv[2] === '--noise-stats') {
  const rows = JSON.parse(fs.readFileSync(process.argv[3], 'utf8')), spks = [...new Set(rows.map(r => r.spk))], mean = a => a.reduce((x, y) => x + y, 0) / a.length;
  const q = (a, p) => { a = a.filter(Number.isFinite).sort((x, y) => x - y); return a[Math.min(a.length - 1, Math.floor(p * (a.length - 1)))]; };
  const key = r => r.level + '/' + r.noise, ref = r => rows.find(x => x.level === -25 && x.noise === -62 && x.spk === r.spk && x.take === r.take);
  const g = spks.map(s => rows.filter(r => r.level === -25 && r.noise === -62 && r.spk === s).map(r => r.clarity)), all = g.flat(), m = mean(all), k = 3;
  const msb = g.reduce((s, a) => s + a.length * (mean(a) - m) ** 2, 0) / (g.length - 1), msw = g.reduce((s, a) => s + a.reduce((t, x) => t + (x - mean(a)) ** 2, 0), 0) / (all.length - g.length), sdC = Math.sqrt((msb - msw) / k);
  const out = ['| voice / room (dBFS) | voice − room | page level | page noise | page SNR | clarity drift, median (90th pct) |', '|---|---|---|---|---|---|'];
  for (const [L, N] of NOISE) { const R = rows.filter(r => r.level === L && r.noise === N), d = R.map(r => Math.abs(r.clarity - ref(r).clarity) / sdC);
    out.push(`| ${L} / ${N} | ${L - N} | ${q(R.map(r => r.t.levelDb), 0.5).toFixed(1)} | ${q(R.map(r => r.t.noiseDb), 0.5).toFixed(1)} | ${q(R.map(r => r.t.levelDb - r.t.noiseDb), 0.5).toFixed(1)} | ${q(d, 0.5).toFixed(2)} (${q(d, 0.9).toFixed(2)}) |`); }
  console.log(out.join('\n'));
} else if (process.argv[2] === '--stats') {
  const rows = JSON.parse(fs.readFileSync(process.argv[3], 'utf8'));
  const spks = [...new Set(rows.map(r => r.spk))], mean = a => a.reduce((x, y) => x + y, 0) / a.length;
  const q = (a, p) => { a = a.filter(Number.isFinite).sort((x, y) => x - y); return a[Math.min(a.length - 1, Math.floor(p * (a.length - 1)))]; };
  const icc = g => { const k = mean(g.map(a => a.length)), all = g.flat(), m = mean(all);
    const msb = g.reduce((s, a) => s + a.length * (mean(a) - m) ** 2, 0) / (g.length - 1), msw = g.reduce((s, a) => s + a.reduce((t, x) => t + (x - mean(a)) ** 2, 0), 0) / (all.length - g.length);
    return Math.sqrt(Math.max(1e-12, (msb - msw) / k)); };
  const ref = r => rows.find(x => x.level === -25 && x.spk === r.spk && x.take === r.take);
  const sdC = icc(spks.map(s => rows.filter(r => r.level === -25 && r.spk === s).map(r => r.clarity)));
  const sdH = icc(spks.map(s => rows.filter(r => r.level === -25 && r.spk === s).map(r => r.hueS)));
  const out = ['| voice RMS (dBFS) | page level, median (range) | noise floor | clarity drift, median (90th pct) | sign (clearer +) | hue index drift | samples ≥ 0.98, median (max) |', '|---|---|---|---|---|---|---|'];
  const res = [];
  for (const L of LEVELS) { const R = rows.filter(r => r.level === L);
    const dC = R.map(r => (r.clarity - ref(r).clarity) / sdC), dH = R.map(r => Math.abs(r.hueS - ref(r).hueS) / sdH);
    const o = { L, lev: q(R.map(r => r.t.levelDb), 0.5), levLo: q(R.map(r => r.t.levelDb), 0), levHi: q(R.map(r => r.t.levelDb), 1), noise: q(R.map(r => r.t.noiseDb), 0.5),
      dMed: q(dC.map(Math.abs), 0.5), d90: q(dC.map(Math.abs), 0.9), sign: mean(dC), dH: q(dH, 0.5), clip: q(R.map(r => r.clipPct), 0.5), clipMax: Math.max(...R.map(r => r.clipPct)),
      clipShare: R.filter(r => r.clipPct > 0.1).length / R.length };
    res.push(o);
    out.push(`| ${L} | ${o.lev.toFixed(1)} (${o.levLo.toFixed(1)} … ${o.levHi.toFixed(1)}) | ${o.noise.toFixed(1)} | ${o.dMed.toFixed(2)} (${o.d90.toFixed(2)}) | ${o.sign >= 0 ? '+' : ''}${o.sign.toFixed(2)} | ${o.dH.toFixed(2)} | ${o.clip.toFixed(3)} % (${o.clipMax.toFixed(3)} %; ${Math.round(o.clipShare * 100)} % of takes > 0.1 %) |`); }
  // first level (going quieter) where the median clarity drift exceeds 0.25 SD, interpolated on the page's level scale
  const quiet = res.filter(o => o.L <= -25).sort((a, b) => b.L - a.L); let thr = null;
  for (let i = 1; i < quiet.length; i++) if (quiet[i].dMed > 0.25) { const a = quiet[i - 1], b = quiet[i], t = (0.25 - a.dMed) / (b.dMed - a.dMed);
    thr = { nominal: a.L + t * (b.L - a.L), page: a.lev + t * (b.lev - a.lev) }; break; }
  out.push('', `between-speaker SD at −25 dBFS: clarity ${sdC.toFixed(2)} dB, hue index ${sdH.toFixed(2)}`,
    thr ? `median clarity drift crosses 0.25 SD at voice RMS ${thr.nominal.toFixed(1)} dBFS = page level ${thr.page.toFixed(1)} dBFS` : 'no crossing');
  console.log(out.join('\n'));
} else if (isMainThread) {
  const { SPEAKERS_X } = await import('./voices.mjs');
  const noise = process.argv[2] === '--noise', outFile = process.argv[noise ? 3 : 2];
  const n = SPEAKERS_X.length, W = Math.min(os.cpus().length, 4), rows = [];
  await Promise.all(Array.from({ length: W }, (_, w) => new Promise((res, rej) => {
    const wk = new Worker(fileURLToPath(import.meta.url), { workerData: { noise, sis: [...Array(n).keys()].filter(i => i % W === w) } });
    wk.on('message', m => { if (m.row) rows.push(m.row); else process.stderr.write(m.log + '\n'); }); wk.on('error', rej); wk.on('exit', res);
  })));
  rows.sort((a, b) => a.si - b.si || a.take - b.take || a.level - b.level);
  fs.writeFileSync(outFile, JSON.stringify(rows)); console.log(rows.length, 'rows →', outFile);
} else {
  const { SPEAKERS_X, takeSpeaker, take, atLevel, to16k, SR, sexOf } = await import('./voices.mjs');
  const { mulberry32 } = await import('../../../tools/shape/synth.mjs');
  const { toolAnalyse } = await import('./features.mjs');
  const { leanTraits } = await import('./lean.mjs');
  for (const si of workerData.sis) for (const tk of [1, 2, 3]) {
    const spk = SPEAKERS_X[si], y = take(takeSpeaker(spk, tk), { seed: 100 * tk + si, dur: 60 });
    for (const [L, N] of workerData.noise ? NOISE : LEVELS.map(L => [L, -62])) {
      const x = (workerData.noise ? atLevelN(y, L, 7 + tk, N, mulberry32) : atLevel(y, L, 7 + tk)).subarray(0, 30 * SR);
      let c = 0; for (let i = 0; i < x.length; i++) if (Math.abs(x[i]) >= 0.98) c++;
      const { ms, ...t } = leanTraits(toolAnalyse.analyse(to16k(x)));
      parentPort.postMessage({ row: { spk: spk.name, si, sex: sexOf(spk.name), take: tk, level: L, noise: N, clipPct: 100 * c / x.length, clarity: clarity(t), hueS: hueS(t),
        t: { levelDb: t.levelDb, noiseDb: t.noiseDb, cpp50: t.cpp50, f0st: t.f0st, centFmtMean: t.centFmtMean, voicedSec: t.voicedSec } } });
    }
    parentPort.postMessage({ log: `${spk.name} t${tk}` });
  }
}
