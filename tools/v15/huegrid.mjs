// v15.2 (dev only): hue statistics from render15 vectors (the page's own traits) for variants of CONFIG.HUE — used to check
// whether the 240–280° crowding can be eased (research/voice-identity/v15/level-colour.md §2).
//   node tools/v15/huegrid.mjs vec.json          current HUE (wBright 0.4, sd 0.76): within / between, spans, band, AUC, list
//   node tools/v15/huegrid.mjs vec.json grid     every (wBright, sd, offset of s) that passes the targets, fewest per 30° band first
// Uses the reference takes (−25 dBFS). Bounds and the clarity line as CONFIG (keep in step when CONFIG is re-fitted).
import fs from 'node:fs';
import { MEN } from '../../research/voice-identity/tools/voices.mjs';
const cells = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')).map(c => { const [m, spk, take, level, len] = c.label.split('|'); return { spk, take: +take, level: +level, T: c.traits }; }).filter(c => c.level === -25);
const Phi = x => { const t = 1 / (1 + 0.3275911 * Math.abs(x) / Math.SQRT2), y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-x * x / 2); return 0.5 * (1 + Math.sign(x) * y); };
const clar = T => T.cpp50 + 0.232 * (T.f0st - 8.8);
const z = (x, a, b) => 4 * ((x - a) / (b - a) - 0.5);
const med = a => { a = [...a].sort((x, y) => x - y); return a[a.length >> 1]; }, mean = a => a.reduce((x, y) => x + y, 0) / a.length;
const auc = (p, n) => { let s = 0; for (const a of p) for (const b of n) s += a > b ? 1 : a === b ? 0.5 : 0; const x = s / (p.length * n.length); return Math.max(x, 1 - x); };
export function stats(posOf) {
  const P = cells.map(c => ({ ...c, p: posOf(c.T) })), spks = [...new Set(P.map(c => c.spk))], wi = [], be = [];
  for (let i = 0; i < P.length; i++) for (let j = i + 1; j < P.length; j++) (P[i].spk === P[j].spk ? wi : be).push(Math.abs(P[i].p - P[j].p));
  const sp = Object.fromEntries(spks.map(s => [s, mean(P.filter(c => c.spk === s).map(c => c.p))]));
  const span = m => { const a = spks.filter(s => MEN.includes(s) === m).map(s => sp[s]); return Math.max(...a) - Math.min(...a); };
  let band = 0; for (let a = 0; a < 360; a++) band = Math.max(band, spks.filter(s => ((sp[s] + 135 - a + 720) % 360) < 30).length);
  return { within: med(wi), between: med(be), spanM: span(true), spanF: span(false), band, auc: auc(P.filter(c => !MEN.includes(c.spk)).map(c => c.p), P.filter(c => MEN.includes(c.spk)).map(c => c.p)), sp };
}
const posStd = (w, sd, off = 0) => T => 330 * Phi((w * z(T.centFmtMean, -5.72, -3.47) + (1 - w) * z(clar(T), 26.3, 15.9) - off) / sd);
if (process.argv[3] === 'grid') {
  const ok = [];
  for (let w = 0.2; w <= 0.81; w += 0.05) for (let sd = 0.5; sd <= 1.21; sd += 0.02) for (let off = -0.6; off <= 0.61; off += 0.1) {
    const r = stats(posStd(w, sd, off)); if (r.within <= 20 && r.between >= 70 && r.spanM >= 180 && r.spanF >= 180 && r.auc <= 0.7) ok.push({ w: +w.toFixed(2), sd: +sd.toFixed(2), off: +off.toFixed(1), ...r, sp: undefined });
  }
  ok.sort((a, b) => a.band - b.band || b.between - a.between);
  console.log(ok.length, 'pass'); console.log(ok.slice(0, 15).map(o => JSON.stringify(o)).join('\n'));
  const base = stats(posStd(0.4, 0.76)); console.log('current', JSON.stringify({ ...base, sp: undefined }));
} else { const r = stats(posStd(0.4, 0.76)); console.log(JSON.stringify({ ...r, sp: undefined }), Object.entries(r.sp).sort((a, b) => a[1] - b[1]).map(([s, p]) => `${s} ${Math.round((p + 135) % 360)}°`).join(', ')); }
