// Per-driver table and hue list from render15 vectors (the page's own traits, u and hue — browser decoder), dev only.
//   node tools/v15/drivers-page.mjs vec.json [mode=cell] [out.json]
// Reference = takes 1–3 at −25 dBFS / 30 s. ICC(1) of u over speakers × takes; r of the speaker means of u with F0 (st);
// sex AUC = max(AUC, 1 − AUC) of u over the reference takes, women vs men (MEN in voices.mjs); level drift = median over
// speakers of |u(take 1 at −40 or −10 dBFS) − u(take 1 at −25)| ÷ the between-speaker SD of u.
// Hue: position along the 330° path (h − 135°); within = median |Δ| over same-speaker take pairs, between = over
// different-speaker take pairs; span = range of the speakers' mean positions within each sex; the list = speaker means.
import fs from 'node:fs';
import { MEN } from '../../research/voice-identity/tools/voices.mjs';
const cells = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')), mode = process.argv[3] || 'cell';
const C = cells.map(c => { const [m, spk, take, level, len] = c.label.split('|'); return { m, spk, take: +take, level: +level, len: +len, sex: MEN.includes(spk) ? 'm' : 'f', T: c.traits, u: c.u, hue: c.hue }; }).filter(c => c.m === mode);
const mean = a => a.reduce((x, y) => x + y, 0) / a.length, med = a => { a = [...a].sort((x, y) => x - y); return a[a.length >> 1]; };
const corr = (x, y) => { const mx = mean(x), my = mean(y); let s = 0, a = 0, b = 0; for (let i = 0; i < x.length; i++) { s += (x[i] - mx) * (y[i] - my); a += (x[i] - mx) ** 2; b += (y[i] - my) ** 2; } return s / Math.sqrt(a * b); };
const auc = (p, n) => { let s = 0; for (const a of p) for (const b of n) s += a > b ? 1 : a === b ? 0.5 : 0; const x = s / (p.length * n.length); return Math.max(x, 1 - x); };
function icc(g) { const k = mean(g.map(a => a.length)), all = g.flat(), m = mean(all);
  const msb = g.reduce((s, a) => s + a.length * (mean(a) - m) ** 2, 0) / (g.length - 1), msw = g.reduce((s, a) => s + a.reduce((t, x) => t + (x - mean(a)) ** 2, 0), 0) / (all.length - g.length);
  return { icc: (msb - msw) / (msb + (k - 1) * msw), sdB: Math.sqrt(Math.max(1e-12, (msb - msw) / k)) }; }
const ref = C.filter(c => c.level === -25 && c.len === 30), spks = [...new Set(ref.map(c => c.spk))];
const out = { drivers: {}, hue: {} }, L = ['| driver | ICC of u | r with F0 | sex AUC | drift −40 | −10 |', '|---|---|---|---|---|---|'];
for (const d of ['size', 'lift', 'point', 'edge', 'hue', 'light', 'chroma', 'spread'].filter(d => ref.every(c => c.u && c.u[d] != null))) {   // v15.2: no Chroma driver
  const I = icc(spks.map(s => ref.filter(c => c.spk === s).map(c => c.u[d])));
  const r = corr(spks.map(s => mean(ref.filter(c => c.spk === s).map(c => c.u[d]))), spks.map(s => mean(ref.filter(c => c.spk === s).map(c => c.T.f0st))));
  const a = auc(ref.filter(c => c.sex === 'f').map(c => c.u[d]), ref.filter(c => c.sex === 'm').map(c => c.u[d]));
  const drift = lv => med(spks.map(s => { const x = C.find(c => c.spk === s && c.take === 1 && c.level === lv && c.len === 30), y = ref.find(c => c.spk === s && c.take === 1); return x && y ? Math.abs(x.u[d] - y.u[d]) / I.sdB : NaN; }).filter(Number.isFinite));
  out.drivers[d] = { icc: I.icc, rF0: r, auc: a, dLo: drift(-40), dHi: drift(-10) };
  L.push(`| ${d} | ${I.icc.toFixed(2)} | ${r.toFixed(2)} | ${a.toFixed(2)} | ${out.drivers[d].dLo.toFixed(2)} | ${out.drivers[d].dHi.toFixed(2)} |`);
}
const pos = h => (h - 135 + 360) % 360, wi = [], be = [];
for (let i = 0; i < ref.length; i++) for (let j = i + 1; j < ref.length; j++) (ref[i].spk === ref[j].spk ? wi : be).push(Math.abs(pos(ref[i].hue) - pos(ref[j].hue)));
const sp = Object.fromEntries(spks.map(s => [s, mean(ref.filter(c => c.spk === s).map(c => pos(c.hue)))]));
const span = sx => { const a = spks.filter(s => (MEN.includes(s) ? 'm' : 'f') === sx).map(s => sp[s]); return Math.max(...a) - Math.min(...a); };
const deg = s => Math.round((sp[s] + 135) % 360);
let band = 0; for (let a = 0; a < 360; a++) band = Math.max(band, spks.filter(s => ((deg(s) - a + 360) % 360) < 30).length);
const hueAuc = auc(ref.filter(c => c.sex === 'f').map(c => pos(c.hue)), ref.filter(c => c.sex === 'm').map(c => pos(c.hue)));
out.hue = { within: med(wi), between: med(be), spanM: span('m'), spanF: span('f'), band, auc: hueAuc, list: Object.fromEntries(spks.sort((a, b) => sp[a] - sp[b]).map(s => [s, deg(s)])) };
L.push('', `hue: within-speaker median Δh ${out.hue.within.toFixed(1)}°, between ${out.hue.between.toFixed(1)}°, span men ${out.hue.spanM.toFixed(0)}°, women ${out.hue.spanF.toFixed(0)}°, most speakers in one 30° band: ${band} of ${spks.length}, sex AUC of hue ${hueAuc.toFixed(2)}`);
L.push('hue list (green → yellow): ' + Object.entries(out.hue.list).map(([s, h]) => `${s} ${h}°`).join(', '));
if (process.argv[4]) fs.writeFileSync(process.argv[4], JSON.stringify(out, null, 1));
console.log(L.join('\n'));
