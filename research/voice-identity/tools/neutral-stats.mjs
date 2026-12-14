// v15.1: pick pitch-neutral clarity and size-neutral brightness from neutral.mjs rows (dev only).
//   node neutral-stats.mjs neutral-x.json [out.json]
// Columns (reference = −25 dBFS, first 30 s, 3 takes per speaker):
//   ICC        one-way ICC(1) over speakers × takes                      (criterion ≥ 0.85)
//   r F0       Pearson r of the speaker means with the speaker's F0 median (st); for "… − b·F0" the slope b is fitted
//              leaving that speaker out (honest, out-of-sample)            (clarity: |r| ≤ 0.3)
//   r sex      point-biserial r of the speaker means with sex (m = 0, f = 1)  (brightness: |r| ≤ 0.3)
//   AUC sex    over all 42 reference takes, max(AUC, 1 − AUC)
//   breathy/clear   (breathy − clear) / between-speaker SD for the three same-F0 pairs (clear-m/breathy-m,
//              clear-f/breathy-f, mid-m/twin-b), sign = clearer is higher; "clearly separates" = every pair ≥ 1 SD
//              and ≥ 3 within-speaker SDs
//   drift −40 / −10  median |x(level) − x(−25)| / between-speaker SD    (brightness: ≤ 0.5)
//   stable     voiced seconds V from which the 90th percentile of |x(V-prefix) − x(60 s)| < 0.25 between-speaker SD
import fs from 'node:fs';
const rows = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const spks = [...new Set(rows.map(r => r.spk))], sexOf = Object.fromEntries(rows.map(r => [r.spk, r.sex]));
const mean = a => { a = a.filter(Number.isFinite); return a.reduce((x, y) => x + y, 0) / a.length; };
const sd = a => { const m = mean(a); a = a.filter(Number.isFinite); return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1)); };
const q = (a, p) => { a = a.filter(Number.isFinite).sort((x, y) => x - y); return a[Math.min(a.length - 1, Math.floor(p * (a.length - 1)))]; };
const corr = (x, y) => { const mx = mean(x), my = mean(y); let s = 0, a = 0, b = 0; for (let i = 0; i < x.length; i++) { s += (x[i] - mx) * (y[i] - my); a += (x[i] - mx) ** 2; b += (y[i] - my) ** 2; } return s / Math.sqrt(a * b); };
const ols = (x, y) => { const mx = mean(x), my = mean(y); let s = 0, a = 0; for (let i = 0; i < x.length; i++) { s += (x[i] - mx) * (y[i] - my); a += (x[i] - mx) ** 2; } const b = s / a; return { b, a: my - b * mx }; };
function icc(groups) {
  const g = groups.map(a => a.filter(Number.isFinite)).filter(a => a.length > 1), k = mean(g.map(a => a.length)), all = g.flat(), m = mean(all);
  const msb = g.reduce((s, a) => s + a.length * (mean(a) - m) ** 2, 0) / (g.length - 1);
  const msw = g.reduce((s, a) => s + a.reduce((t, x) => t + (x - mean(a)) ** 2, 0), 0) / (all.length - g.length);
  return { icc: (msb - msw) / (msb + (k - 1) * msw), sdB: Math.sqrt(Math.max(1e-12, (msb - msw) / k)), sdW: Math.sqrt(msw) };
}
function auc(pos, neg) { let s = 0; for (const p of pos) for (const n of neg) s += p > n ? 1 : p === n ? 0.5 : 0; const a = s / (pos.length * neg.length); return Math.max(a, 1 - a); }
const pick = (f, level, len, vT = null) => r => r.level === level && r.len === len && r.vTarget === vT;
const REF = r => r.level === -25 && r.len === 30 && r.vTarget === null;
const refRows = rows.filter(REF), f0Of = Object.fromEntries(spks.map(s => [s, mean(refRows.filter(r => r.spk === s).map(r => r.t.f0st))]));

// a measure: get(row) → number. `fitF0`: subtract b·(F0 st) with b from the speaker means (leave-one-speaker-out for r F0)
export function evaluate(name, get, { sign = 1, fitF0 = false } = {}) {
  let b = 0, fitAll = null;
  if (fitF0) { const xs = spks.map(s => f0Of[s]), ys = spks.map(s => mean(refRows.filter(r => r.spk === s).map(get))); fitAll = ols(xs, ys); b = fitAll.b; }
  const val = r => sign * (get(r) - b * r.t.f0st);
  const by = (filter, s) => rows.filter(r => r.spk === s && filter(r)).sort((x, y) => x.take - y.take);
  const ref = icc(spks.map(s => by(REF, s).map(val))), means = spks.map(s => mean(by(REF, s).map(val)));
  // r with F0: out of sample when fitted
  let rF0;
  if (fitF0) { const res = spks.map((s, i) => { const o = spks.filter(x => x !== s), f = ols(o.map(x => f0Of[x]), o.map(x => mean(refRows.filter(r => r.spk === x).map(get))));
    return sign * (mean(by(REF, s).map(get)) - f.b * f0Of[s]); }); rF0 = corr(res, spks.map(s => f0Of[s])); }
  else rF0 = corr(means, spks.map(s => f0Of[s]));
  const rSex = corr(means, spks.map(s => sexOf[s] === 'f' ? 1 : 0));
  const aucSex = auc(refRows.filter(r => r.sex === 'f').map(val), refRows.filter(r => r.sex === 'm').map(val));
  const pairs = [['clear-m', 'breathy-m'], ['clear-f', 'breathy-f'], ['mid-m', 'twin-b']].filter(([a, c]) => spks.includes(a) && spks.includes(c)).map(([cl, br]) => {
    const A = by(REF, cl).map(val), B = by(REF, br).map(val); return { pair: cl + '/' + br, dB: (mean(A) - mean(B)) / ref.sdB, dW: (mean(A) - mean(B)) / ref.sdW }; });
  const drift = L => q(rows.filter(r => r.level === L && r.len === 30 && r.vTarget === null).map(r => Math.abs(val(r) - val(rows.find(x => REF(x) && x.spk === r.spk && x.take === r.take))) / ref.sdB), 0.5);
  let stable = '>25';
  const has60 = rows.some(r => r.len === 60);
  if (has60) for (const V of [2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25]) {
    const d = rows.filter(r => r.vTarget === V).map(r => Math.abs(val(r) - val(rows.find(x => x.len === 60 && x.level === -25 && x.spk === r.spk && x.take === r.take))) / ref.sdB);
    if (d.length >= spks.length * 3 - 1 && q(d, 0.9) < 0.25) { stable = String(V); break; } }
  const sexMean = { m: mean(refRows.filter(r => r.sex === 'm').map(val)), f: mean(refRows.filter(r => r.sex === 'f').map(val)) };
  return { name, b, fit: fitAll, icc: ref.icc, sdB: ref.sdB, sdW: ref.sdW, rF0, rSex, aucSex, pairs, dLo: drift(-40), dHi: drift(-10), stable,
    mean: mean(refRows.map(val)), sd: sd(refRows.map(val)), sexMean, spkMeans: Object.fromEntries(spks.map((s, i) => [s, means[i]])) };
}
const CLARITY = [
  ['CPP (lean, top 30 dB) — v15', r => r.t.cpp, {}],
  ['CPP (lean) − b·F0 (fitted line)', r => r.t.cpp, { fitF0: true }],
  ['CPP, no floor', r => r.t.cppNF, {}],
  ['CPP, no floor − b·F0', r => r.t.cppNF, { fitF0: true }],
  ['CPP, floor 60 dB', r => r.t.cpp60, {}],
  ['CPP, floor 50 dB', r => r.t.cpp50, {}],
  ['CPP, floor 50 dB − b·F0', r => r.t.cpp50, { fitF0: true }],
  ['CPP, floor 40 dB − b·F0', r => r.t.cpp40, { fitF0: true }],
  ['CPP, 1–5 kHz band', r => r.t.cppB, {}],
  ['CPP, 1–5 kHz band − b·F0', r => r.t.cppB, { fitF0: true }],
  ['HNR (autocorrelation, full band)', r => r.t.hnr, {}],
  ['HNR (autocorrelation, 1.5–5 kHz)', r => r.t.hnrB, {}],
  ['HNR (harmonic peak / valley, 1.5–5 kHz)', r => r.t.hnrS, {}],
  ['−(H1–H2), uncorrected', r => r.t.h1h2, { sign: -1 }],
  ['−(H1*–H2*), formant-corrected', r => r.t.h1h2c, { sign: -1 }],
];
const BRIGHT = [
  ['centroid of the top 30 dB (Bark) — v15', r => r.t.centBark, {}],
  ['centroid ÷ ΔF', r => r.t.centRel, {}],
  ['centroid − mean F1–F3 (Bark)', r => r.t.centFmt, {}],
  ['centroid − mean F1–F3 (Bark), take medians', r => r.t.centFmtT, {}],
  ['centroid − mean F1–F3 (Bark), mean of frames', r => r.t.centFmtMean, {}],
  ['centroid − mean F1–F3 (Bark), vowel nuclei', r => r.t.centFmtNuc, {}],
  ['centroid − mean F1–F3 (Bark), 10 % trimmed mean', r => r.t.centFmtTrim, {}],
  ['centroid − mean F1–F3 (Bark), power-weighted mean', r => r.t.centFmtW, {}],
  ['centroid − mean F1–F3 (Bark), amplitude-weighted mean', r => r.t.centFmtW2, {}],
  ['centroid − mean F1–F4 (Bark)', r => r.t.centFmt4, {}],
  ['source tilt A3* − A1* (dB, formant-corrected)', r => r.t.a13c, {}],
  ['source tilt (A3* − A1*) / octaves (dB/oct)', r => r.t.tiltSrc, {}],
  ['LTAS slope (dB/oct)', r => r.t.ltas, {}],
  ['LTAS slope over 150–5000 Hz × ΔF/1000', r => r.t.ltasRel, {}],
  ['alpha ratio, bands × ΔF/1000 (dB)', r => r.t.alphaRel, {}],
  ['alpha ratio (dB)', r => r.t.alpha, {}],
];
const f2 = v => Number.isFinite(v) ? v.toFixed(2) : '–';
const out = { clarity: [], bright: [] };
const lines = ['### Clarity (Edge, Chroma, Hue) — higher = clearer', '',
  '| measure | ICC | r F0 | r sex | AUC sex | breathy/clear at the same F0 (between SD; within SD) | drift −40 | −10 | stable (voiced s) |', '|---|---|---|---|---|---|---|---|---|'];
for (const [n, g, o] of CLARITY) { const e = evaluate(n, g, o); out.clarity.push(e);
  lines.push(`| ${n}${o.fitF0 ? ` (b = ${e.b.toFixed(3)}/st)` : ''} | ${f2(e.icc)} | ${f2(e.rF0)} | ${f2(e.rSex)} | ${f2(e.aucSex)} | ${e.pairs.map(p => `${p.pair.split('/')[0]}: ${f2(p.dB)}; ${f2(p.dW)}`).join(' · ')} | ${f2(e.dLo)} | ${f2(e.dHi)} | ${e.stable} |`); }
lines.push('', '### Brightness (Point, Hue)', '', '| measure | ICC | r F0 | r sex | AUC sex | drift −40 | −10 | stable (voiced s) |', '|---|---|---|---|---|---|---|---|');
for (const [n, g, o] of BRIGHT) { const e = evaluate(n, g, o); out.bright.push(e);
  lines.push(`| ${n} | ${f2(e.icc)} | ${f2(e.rF0)} | ${f2(e.rSex)} | ${f2(e.aucSex)} | ${f2(e.dLo)} | ${f2(e.dHi)} | ${e.stable} |`); }
// other traits: stability in voiced seconds (Size, Lift, Spread)
lines.push('', '### Other traits', '', '| trait | ICC | stable (voiced s) | drift −40 | −10 |', '|---|---|---|---|---|');
for (const [n, k] of [['F0 median (st)', 'f0st'], ['ΔF (Hz)', 'dF'], ['F0 IQR (st)', 'f0iqr']]) { const e = evaluate(n, r => r.t[k]); out[k] = e;
  lines.push(`| ${n} | ${f2(e.icc)} | ${e.stable} | ${f2(e.dLo)} | ${f2(e.dHi)} |`); }
// voiced ÷ clip
const vr = rows.filter(r => r.vTarget === null && r.level === -25).map(r => ({ len: r.len, v: r.t.voicedSec / r.len }));
lines.push('', 'voiced ÷ clip (−25 dBFS): ' + [...new Set(vr.map(r => r.len))].sort((a, b) => a - b).map(L => { const a = vr.filter(r => r.len === L).map(r => r.v); return `${L} s: median ${f2(q(a, 0.5))} (${f2(Math.min(...a))}–${f2(Math.max(...a))})`; }).join(' · '));
out.voicedRatio = vr;
if (process.argv[3]) fs.writeFileSync(process.argv[3], JSON.stringify(out, null, 1));
console.log(lines.join('\n'));
