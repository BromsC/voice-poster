// v15.1: the colour / shape drivers on neutral.mjs rows, with the page's formulas (dev only).
//   node drivers15.mjs neutral-x.json [--old neutral-old.json] [--fit] [--json out.json]
// --fit prints suggested CONFIG bounds (reference takes: mean ± 2 SD; hue index: its observed range) for the v15.1
// measures. Otherwise the bounds below (= docs/v15-voice.html CONFIG) are used. Per driver: ICC of u, r with F0, sex AUC,
// level drift (−40 / −10 dBFS vs −25, in between-speaker SD), and the hue list per speaker.
import fs from 'node:fs';
const arg = k => (process.argv.includes(k) ? process.argv[process.argv.indexOf(k) + 1] : null);
const rows = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')), oldRows = arg('--old') ? JSON.parse(fs.readFileSync(arg('--old'), 'utf8')) : null;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v)), Uc = (x, a, b) => (x == null || !isFinite(x) ? 0.5 : clamp((x - a) / (b - a), 0, 1));
const mean = a => { a = a.filter(Number.isFinite); return a.reduce((x, y) => x + y, 0) / a.length; };
const sd = a => { const m = mean(a); a = a.filter(Number.isFinite); return Math.sqrt(a.reduce((s, x) => s + (x - m) ** 2, 0) / (a.length - 1)); };
const med = a => { a = [...a].sort((x, y) => x - y); return a[a.length >> 1]; };
const corr = (x, y) => { const mx = mean(x), my = mean(y); let s = 0, a = 0, b = 0; for (let i = 0; i < x.length; i++) { s += (x[i] - mx) * (y[i] - my); a += (x[i] - mx) ** 2; b += (y[i] - my) ** 2; } return s / Math.sqrt(a * b); };
function auc(pos, neg) { let s = 0; for (const p of pos) for (const n of neg) s += p > n ? 1 : p === n ? 0.5 : 0; const a = s / (pos.length * neg.length); return Math.max(a, 1 - a); }
function icc(groups) { const g = groups.filter(a => a.length > 1), k = mean(g.map(a => a.length)), all = g.flat(), m = mean(all);
  const msb = g.reduce((s, a) => s + a.length * (mean(a) - m) ** 2, 0) / (g.length - 1), msw = g.reduce((s, a) => s + a.reduce((t, x) => t + (x - mean(a)) ** 2, 0), 0) / (all.length - g.length);
  return { icc: (msb - msw) / (msb + (k - 1) * msw), sdB: Math.sqrt(Math.max(1e-12, (msb - msw) / k)) }; }
const st100 = hz => 12 * Math.log2(hz / 100);
// normal CDF (Abramowitz & Stegun 7.1.26 erf, |error| < 1.5e-7) - the page uses the same
export const Phi = x => { const t = 1 / (1 + 0.3275911 * Math.abs(x) / Math.SQRT2), y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x / 2);
  return 0.5 * (1 + Math.sign(x) * y); };

// ---- v15 (before) and v15.1 (after) mappings. Keep in step with docs/v15-voice.html CONFIG.
export const OLD = {
  name: 'v15', clarity: t => t.cpp, bright: t => t.centBark,
  TRAIT: { dF: [1300, 875], f0st: [st100(80), st100(300)], bright: [5.0, 7.8], clar: [23.3, 14.1], f0iqr: [0.8, 4] },
  HUE: { bright: [5.03, 7.80], breath: [23.29, 14.08], wBright: 2 / 3, s: [-0.04, 0.92], start: 135, span: 330 },
};
export const NEW = JSON.parse(fs.existsSync(new URL('./drivers15.json', import.meta.url)) ? fs.readFileSync(new URL('./drivers15.json', import.meta.url), 'utf8') : 'null');
const clarityNew = (t, C) => t.cpp50 - C.CPP.f0Slope * (t.f0st - C.CPP.f0Ref);   // CPP (50 dB floor) re a fitted F0 line
const brightNew = t => t.centFmtMean;
function uOf(t, C) {
  const T = C.TRAIT, clar = C.name === 'v15' ? C.clarity(t) : clarityNew(t, C), br = C.name === 'v15' ? C.bright(t) : brightNew(t);
  const H = C.HUE;
  let s, uh;
  if (H.map === 'cdf') {      // v15.1: z-scores (bounds = mean ± 2 SD, unclamped), weighted, then the normal CDF → even use of the path
    const z = (x, [a, b]) => 4 * ((x - a) / (b - a) - 0.5);
    s = H.wBright * z(br, H.bright) + (1 - H.wBright) * z(clar, H.breath); uh = Phi(s / H.sd);
  } else { s = H.wBright * Uc(br, H.bright[0], H.bright[1]) + (1 - H.wBright) * Uc(clar, H.breath[0], H.breath[1]); uh = Uc(s, H.s[0], H.s[1]); }
  return { size: Uc(t.dF, ...T.dF), lift: Uc(t.f0st, ...T.f0st), point: Uc(br, ...T.bright), edge: Uc(clar, ...T.clar), hue: uh, hueDeg: (H.start + H.span * uh) % 360,
    hueS: s, light: Uc(t.f0st, ...T.f0st), chroma: 1 - Uc(clar, ...T.clar), spread: Uc(t.f0iqr, ...T.f0iqr), _clar: clar, _br: br };
}
const REF = r => r.level === -25 && r.len === 30 && r.vTarget === null;
function report(R, C, title) {
  const spks = [...new Set(R.map(r => r.spk))], ref = R.filter(REF), out = { title, drivers: {}, hue: {} };
  const L = [`#### ${title}`, '', '| driver | ICC of u | r with F0 | sex AUC | drift −40 | −10 |', '|---|---|---|---|---|---|'];
  for (const d of ['size', 'lift', 'point', 'edge', 'hue', 'light', 'chroma', 'spread']) {
    const u = r => uOf(r.t, C)[d], I = icc(spks.map(s => ref.filter(r => r.spk === s).map(u)));
    const means = spks.map(s => mean(ref.filter(r => r.spk === s).map(u))), f0 = spks.map(s => mean(ref.filter(r => r.spk === s).map(r => r.t.f0st)));
    const drift = Lv => med(R.filter(r => r.level === Lv && r.len === 30 && r.vTarget === null).map(r => Math.abs(u(r) - u(ref.find(x => x.spk === r.spk && x.take === r.take))) / I.sdB));
    const e = { icc: I.icc, rF0: corr(means, f0), auc: auc(ref.filter(r => r.sex === 'f').map(u), ref.filter(r => r.sex === 'm').map(u)), dLo: drift(-40), dHi: drift(-10) };
    out.drivers[d] = e; L.push(`| ${d} | ${e.icc.toFixed(2)} | ${e.rF0.toFixed(2)} | ${e.auc.toFixed(2)} | ${e.dLo.toFixed(2)} | ${e.dHi.toFixed(2)} |`);
  }
  // hue: within (same speaker, take pairs) / between (different speakers), path distance 330° · |Δu|; span per sex
  const hu = ref.map(r => ({ spk: r.spk, sex: r.sex, take: r.take, u: uOf(r.t, C).hue })), wi = [], be = [];
  for (let i = 0; i < hu.length; i++) for (let j = i + 1; j < hu.length; j++) (hu[i].spk === hu[j].spk ? wi : be).push(C.HUE.span * Math.abs(hu[i].u - hu[j].u));
  const spkU = Object.fromEntries(spks.map(s => [s, mean(hu.filter(h => h.spk === s).map(h => h.u))]));
  const span = sx => { const a = spks.filter(s => hu.find(h => h.spk === s).sex === sx).map(s => spkU[s]); return C.HUE.span * (Math.max(...a) - Math.min(...a)); };
  const deg = u => Math.round((C.HUE.start + C.HUE.span * u) % 360);
  out.hue = { within: med(wi), between: med(be), spanM: span('m'), spanF: span('f'), list: Object.fromEntries(spks.map(s => [s, deg(spkU[s])])),
    bands: (() => { let mx = 0; for (let a = 0; a < 360; a++) mx = Math.max(mx, spks.filter(s => ((deg(spkU[s]) - a + 360) % 360) < 30).length); return mx; })() };
  L.push('', `hue: within-speaker median Δh ${out.hue.within.toFixed(1)}°, between ${out.hue.between.toFixed(1)}°, span men ${out.hue.spanM.toFixed(0)}°, women ${out.hue.spanF.toFixed(0)}°, most speakers in one 30° band ${out.hue.bands} of ${spks.length}`);
  const sorted = spks.slice().sort((a, b) => spkU[a] - spkU[b]);
  L.push('hue list (along the path, green → yellow): ' + sorted.map(s => `${s} ${deg(spkU[s])}°`).join(', '));
  console.log(L.join('\n') + '\n'); return out;
}
if (process.argv.includes('--fit')) {
  const ref = rows.filter(REF), C0 = { CPP: { f0Ref: 7 } };
  // F0 slope of CPP (50 dB floor) over the speaker means
  const spks = [...new Set(ref.map(r => r.spk))], xm = spks.map(s => mean(ref.filter(r => r.spk === s).map(r => r.t.f0st))), ym = spks.map(s => mean(ref.filter(r => r.spk === s).map(r => r.t.cpp50)));
  const mx = mean(xm), my = mean(ym); let a = 0, b = 0; for (let i = 0; i < xm.length; i++) { a += (xm[i] - mx) * (ym[i] - my); b += (xm[i] - mx) ** 2; }
  C0.CPP.f0Slope = +(a / b).toFixed(3); C0.CPP.f0Ref = +mx.toFixed(1);
  const clar = ref.map(r => clarityNew(r.t, { CPP: C0.CPP })), br = ref.map(r => brightNew(r.t));
  const r2 = v => +v.toFixed(2);
  const B = { clar: [r2(mean(clar) + 2 * sd(clar)), r2(mean(clar) - 2 * sd(clar))], bright: [r2(mean(br) - 2 * sd(br)), r2(mean(br) + 2 * sd(br))] };
  const w = +(arg('--w') || 0.5), z = (x, [a, b]) => 4 * ((x - a) / (b - a) - 0.5);
  const s = ref.map((r, i) => w * Uc(br[i], ...B.bright) + (1 - w) * Uc(clar[i], ...B.clar)), sz = ref.map((r, i) => w * z(br[i], B.bright) + (1 - w) * z(clar[i], B.clar));
  console.log(JSON.stringify({ CPP: C0.CPP, bright: B.bright, clar: B.clar, s: [r2(Math.min(...s)), r2(Math.max(...s))], wBright: w, sdZ: r2(sd(sz)) }));
  process.exit(0);
}
const res = { old: oldRows ? report(oldRows, OLD, 'v15 mapping, old set (8 speakers, synth v1)') : null, oldOnX: report(rows, OLD, 'v15 mapping, extended set (14 speakers, synth v2)') };
if (NEW) { res.newOnX = report(rows, NEW, 'v15.1 mapping, extended set'); if (oldRows) res.newOnOld = report(oldRows, NEW, 'v15.1 mapping, old set (8 speakers, synth v1)'); }
if (arg('--json')) fs.writeFileSync(arg('--json'), JSON.stringify(res, null, 1));
