// Can a voice be told by its poster? v15 version of research/voice-identity/tools/idstats.mjs, from render15 vectors.
//   node tools/v15/idstats15.mjs vec.json [out.json] [--len 40]   (--len: the finals are the -25 dBFS takes of that length;
//   default 30 s. v15.1: 40 s = a whole read of the script, from wavs.mjs --set x --long 40)
// Distance = 1 - Pearson correlation of the 24 x 34 ink-coverage images. Per mode (label "mode|spk|take|level|len"):
//   still ID      leave-one-out nearest neighbour over the finals (speakers x 3 takes, -25 dBFS, 30 s); chance 2/(3n-1)
//                 (8 speakers: 9 %, 14 speakers: 5 %)
//   same-sex ID   the same, neighbours only among the same group (MEN in voices.mjs; the rest women); chance 2/(3k-1)
//                 (4 per group: 18 %, 7 per group: 10 %). Reported per group and overall
//   W/B           median within-speaker / median between-speaker distance of the finals (lower = better)
//   early ID @p   partial render at p of take t -> nearest final among the OTHER takes of all speakers; same speaker?
//   robust        take 1 at 6 s / 15 s / -40 / -10 dBFS: nearest final among takes 2-3 is the same speaker?
import fs from 'node:fs';
const cells = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const corr = (a, b) => { const n = a.length; let ma = 0, mb = 0; for (let i = 0; i < n; i++) { ma += a[i]; mb += b[i]; } ma /= n; mb /= n;
  let s = 0, sa = 0, sb = 0; for (let i = 0; i < n; i++) { const x = a[i] - ma, y = b[i] - mb; s += x * y; sa += x * x; sb += y * y; } return s / Math.sqrt(sa * sb + 1e-12); };
const dist = (a, b) => 1 - corr(a, b);
const med = a => { a = [...a].sort((x, y) => x - y); return a[a.length >> 1]; };
import { MEN } from '../../research/voice-identity/tools/voices.mjs';   // 8-speaker set and the v15.1 extended set
const sex = s => MEN.includes(s) ? 'm' : 'f';
const parse = c => { const [mode, spk, take, level, len] = c.label.split('|'); return { mode, spk, take: +take, level: +level, len: +len, r: c.renders }; };
const L = process.argv.includes('--len') ? +process.argv[process.argv.indexOf('--len') + 1] : 30, outPath = process.argv[3] && !process.argv[3].startsWith('--') ? process.argv[3] : null;
const all = cells.map(parse), modes = [...new Set(all.map(c => c.mode))];
const pc = v => Math.round(100 * v) + ' %';
const lines = ['| mode | still ID | same-sex ID: men / women / all | W/B | early ID 25 % | 50 % | 75 % | robust (take 1 × 4) |', '|---|---|---|---|---|---|---|---|'];
const out = {};
for (const m of modes) {
  const C = all.filter(c => c.mode === m), fin = C.filter(c => c.level === -25 && c.len === L), vf = c => c.r.find(x => x.p === 1).vec;
  const nn = (a, pool) => { let best = null, bd = Infinity; for (const b of pool) if (b !== a) { const d = dist(vf(a), vf(b)); if (d < bd) { bd = d; best = b; } } return best; };
  let hit = 0; const wi = [], be = [], ss = { m: [0, 0], f: [0, 0] };
  for (const a of fin) {
    if (nn(a, fin).spk === a.spk) hit++;
    const g = ss[sex(a.spk)]; g[1]++; if (nn(a, fin.filter(b => sex(b.spk) === sex(a.spk))).spk === a.spk) g[0]++;
    for (const b of fin) if (a.take < b.take || (a.spk < b.spk && a.take === b.take)) (a.spk === b.spk ? wi : be).push(dist(vf(a), vf(b)));
  }
  const early = {};
  for (const p of [0.25, 0.5, 0.75]) { let h = 0;
    for (const a of fin) { const v = a.r.find(x => x.p === p).vec; let best = null, bd = Infinity;
      for (const b of fin) if (b.take !== a.take) { const d = dist(v, vf(b)); if (d < bd) { bd = d; best = b; } }
      if (best.spk === a.spk) h++; }
    early[p] = h / fin.length; }
  const var_ = C.filter(c => !(c.level === -25 && c.len >= 30)); let rh = 0;   // take 1 at 6 s / 15 s / -40 / -10 dBFS
  for (const a of var_) { let best = null, bd = Infinity; for (const b of fin) if (b.take !== 1) { const d = dist(vf(a), vf(b)); if (d < bd) { bd = d; best = b; } } if (best.spk === a.spk) rh++; }
  const sm = ss.m[0] / ss.m[1], sf = ss.f[0] / ss.f[1], sa = (ss.m[0] + ss.f[0]) / (ss.m[1] + ss.f[1]);
  out[m] = { still: hit / fin.length, sameSex: { m: sm, f: sf, all: sa }, wb: med(wi) / med(be), early, robust: rh / var_.length };
  lines.push(`| ${m} | ${pc(hit / fin.length)} | ${pc(sm)} / ${pc(sf)} / ${pc(sa)} | ${(med(wi) / med(be)).toFixed(2)} | ${pc(early[0.25])} | ${pc(early[0.5])} | ${pc(early[0.75])} | ${pc(rh / var_.length)} |`);
}
if (outPath) fs.writeFileSync(outPath, JSON.stringify(out, null, 1));
console.log(lines.join('\n'));
