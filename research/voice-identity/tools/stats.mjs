// Trait statistics from measure.json -> markdown tables on stdout.   node stats.mjs measure.json
import fs from 'node:fs';
const rows = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const st = hz => 12 * Math.log2(hz / 100);
const FEATS = [
  ['tool', 'medHz', r => st(r.tool.medHz), 'F0 median (st re 100 Hz), current autocorr'],
  ['tool', 'toolRate', r => r.tool.toolRate, 'syllable rate, current detector'],
  ['tool', 'silence', r => r.tool.silence, 'silence share, current'],
  ['tool', 'meanBright', r => r.tool.meanBright, 'brightness (centroid 0..1), current'],
  ['tool', 'meanLoud', r => r.tool.meanLoud, 'mean loudness 0..1 (per-clip), current'],
  ['dsp', 'f0st', r => r.dsp.f0st, 'F0 median (st), YIN'],
  ['dsp', 'f0iqr', r => r.dsp.f0iqr, 'F0 IQR (st), YIN'],
  ['dsp', 'dF', r => r.dsp.dF, 'formant dispersion (Hz), LPC 48k'],
  ['dsp', 'alpha', r => r.dsp.alpha, 'alpha ratio (dB)'],
  ['dsp', 'cpp', r => r.dsp.cpp, 'CPP (dB)'],
  ['dsp', 'centBark', r => r.dsp.centBark, 'centroid of top 30 dB (Bark)'],
  ['dsp', 'h1h2', r => r.dsp.h1h2, 'H1-H2 (dB, uncorrected)'],
  ['dsp', 'ltasSlope', r => r.dsp.ltasSlope, 'LTAS slope (dB/oct)'],
  ['dsp', 'mfcc1', r => r.dsp.mfcc1, 'MFCC c1 (top 30 dB)'],
  ['dsp', 'mfcc2', r => r.dsp.mfcc2, 'MFCC c2'],
  ['dsp', 'onsetRate', r => r.dsp.onsetRate, 'onset rate (/s VAD), spectral flux'],
  ['dsp', 'loudSD', r => r.dsp.loudSD, 'loudness spread (dB SD, voiced)'],
  ['dsp', 'pauseRatio', r => r.dsp.pauseRatio, 'pause ratio (VAD)'],
  ['dsp', 'npvi', r => r.dsp.npvi, 'nPVI of inter-onset intervals'],
  ['lean', 'f0st', r => r.lean.f0st, 'F0 median (st), lean'],
  ['lean', 'f0iqr', r => r.lean.f0iqr, 'F0 IQR (st), lean'],
  ['lean', 'dF', r => r.lean.dF, 'formant dispersion (Hz), lean LPC 16k'],
  ['lean', 'alpha', r => r.lean.alpha, 'alpha ratio (dB), lean'],
  ['lean', 'cpp', r => r.lean.cpp, 'CPP (dB), lean'],
  ['lean', 'centBark', r => r.lean.centBark, 'brightness: centroid of top 30 dB (Bark), lean'],
  ['lean', 'nucRate', r => r.lean.nucRate, 'syllable nuclei /s, lean (prominence 3 dB)'],
  ['lean', 'pauseRatio', r => r.lean.pauseRatio, 'pause ratio, lean (abs. gate)'],
];
const spks = [...new Set(rows.map(r => r.si))].sort((a, b) => a - b), takes = [1, 2, 3];
const get = (f, si, tk, L, len) => { const r = rows.find(x => x.si === si && x.take === tk && x.level === L && x.len === len); const v = r ? f(r) : NaN; return Number.isFinite(v) ? v : NaN; };
const mean = a => { a = a.filter(Number.isFinite); return a.reduce((x, y) => x + y, 0) / a.length; };
const med = a => { a = a.filter(Number.isFinite).sort((x, y) => x - y); return a.length ? a[a.length >> 1] : NaN; };
function icc(groups) {          // one-way ICC(1): groups = [[x per repeat] per speaker]
  const g = groups.map(a => a.filter(Number.isFinite)).filter(a => a.length > 1), k = mean(g.map(a => a.length)), all = g.flat(), m = mean(all);
  const msb = g.reduce((s, a) => s + a.length * (mean(a) - m) ** 2, 0) / (g.length - 1);
  const msw = g.reduce((s, a) => s + a.reduce((t, x) => t + (x - mean(a)) ** 2, 0), 0) / (all.length - g.length);
  return { icc: (msb - msw) / (msb + (k - 1) * msw), wb: Math.sqrt(msw) / Math.sqrt(Math.max(1e-12, (msb - msw) / k)), sdB: Math.sqrt(Math.max(1e-12, (msb - msw) / k)) };
}
const f2 = v => Number.isFinite(v) ? (Math.abs(v) >= 100 ? v.toFixed(0) : v.toFixed(2)) : '–';
const out = [];
out.push('| feature | ICC ref (−25 dBFS, 30 s, 3 takes) | within/between SD | ICC all levels | drift 6 s vs 30 s | drift −40 vs −25 | drift −10 vs −25 | s to stable |');
out.push('|---|---|---|---|---|---|---|---|');
const res = {};
for (const [src, key, f, label] of FEATS) {
  const ref = icc(spks.map(si => takes.map(tk => get(f, si, tk, -25, 30))));
  const all = icc(spks.map(si => takes.flatMap(tk => [-40, -25, -10].map(L => get(f, si, tk, L, 30)))));
  const d = (L1, n1, L2, n2) => med(spks.flatMap(si => takes.map(tk => Math.abs(get(f, si, tk, L1, n1) - get(f, si, tk, L2, n2)) / ref.sdB)));
  let stable = '>30';
  for (const len of [3, 6, 10, 15, 20]) {
    const ds = spks.flatMap(si => takes.map(tk => Math.abs(get(f, si, tk, -25, len) - get(f, si, tk, -25, 30)) / ref.sdB)).filter(Number.isFinite).sort((a, b) => a - b);
    if (ds.length && ds[Math.floor(0.9 * (ds.length - 1))] < 0.25) { stable = String(len); break; }
  }
  res[src + '.' + key] = { ref, all, d6: d(-25, 6, -25, 30), dLo: d(-40, 30, -25, 30), dHi: d(-10, 30, -25, 30), stable };
  out.push(`| ${label} \`${src}.${key}\` | ${f2(ref.icc)} | ${f2(ref.wb)} | ${f2(all.icc)} | ${f2(res[src + '.' + key].d6)} | ${f2(res[src + '.' + key].dLo)} | ${f2(res[src + '.' + key].dHi)} | ${stable} |`);
}
// per-speaker means of the lean traits at the reference condition
out.push('\n| speaker | ' + ['lean.f0st', 'lean.f0iqr', 'lean.dF', 'lean.alpha', 'lean.cpp', 'lean.centBark', 'lean.nucRate', 'tool.toolRate'].join(' | ') + ' |');
out.push('|---|---|---|---|---|---|---|---|---|');
for (const si of spks) {
  const name = rows.find(r => r.si === si).spk;
  out.push(`| ${name} | ` + ['f0st', 'f0iqr', 'dF', 'alpha', 'cpp', 'centBark', 'nucRate'].map(k => takes.map(tk => f2(get(r => r.lean[k], si, tk, -25, 30))).join(' / ')).join(' | ')
    + ' | ' + takes.map(tk => f2(get(r => r.tool.toolRate, si, tk, -25, 30))).join(' / ') + ' |');
}
// compute time per 30 s clip
const r30 = rows.filter(r => r.len === 30);
out.push(`\nCompute per 30 s clip (Node ${process.version}, median of ${r30.length}): current analyse() ${med(r30.map(r => r.ms.tool)).toFixed(0)} ms · dsp.js (48 kHz, 10 ms hop) ${med(r30.map(r => r.ms.dsp)).toFixed(0)} ms · extras ${med(r30.map(r => r.ms.extra)).toFixed(0)} ms · lean traits on top of analyse() ${med(r30.map(r => r.ms.lean)).toFixed(0)} ms`);
// seed fragility: distinct seeds per take over 6 lengths x 3 levels
const seeds = spks.flatMap(si => takes.map(tk => new Set(rows.filter(r => r.si === si && r.take === tk).map(r => r.tool.seed)).size));
out.push(`Current seed (hash of frame count, median Hz, syllable rate): distinct seeds per take over 18 versions of the same take (6 lengths × 3 levels): median ${med(seeds)} of 18; same-speaker takes sharing a seed: ${spks.filter(si => new Set(takes.map(tk => get(r => r.tool.seed, si, tk, -25, 30))).size < 3).length} of ${spks.length}.`);
fs.writeFileSync(process.argv[3] || '/dev/null', JSON.stringify(res));
console.log(out.join('\n'));
