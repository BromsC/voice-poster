// Can a voice be told by its poster? From vec.json (render.mjs vectors, 24 x 34 ink coverage per render).
//   node idstats.mjs vec.json
// Distance = 1 - Pearson correlation of the coverage images. For every organism:
//   still ID      leave-one-out nearest neighbour over the 24 finals (8 speakers x 3 takes, -25 dBFS, 30 s); chance 2/23
//   W/B           median within-speaker / median between-speaker distance of the finals (lower = better)
//   early ID @p   partial render at p of take t -> nearest final among the OTHER takes of all speakers; same speaker?
//   ~final @p     correlation of the partial render at p with its own final
//   robust        take 1 at 6 s / 15 s / -40 / -10 dBFS: nearest final among takes 2-3 is the same speaker?
import fs from 'node:fs';
const cells = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const corr = (a, b) => { const n = a.length; let ma = 0, mb = 0; for (let i = 0; i < n; i++) { ma += a[i]; mb += b[i]; } ma /= n; mb /= n;
  let s = 0, sa = 0, sb = 0; for (let i = 0; i < n; i++) { const x = a[i] - ma, y = b[i] - mb; s += x * y; sa += x * x; sb += y * y; } return s / Math.sqrt(sa * sb + 1e-12); };
const dist = (a, b) => 1 - corr(a, b);
const med = a => { a = [...a].sort((x, y) => x - y); return a[a.length >> 1]; };
const parse = c => { const [mode, spk, take, level, len] = c.label.split('|'); return { mode, spk, take: +take, level: +level, len: +len, r: c.renders }; };
const all = cells.map(parse), modes = [...new Set(all.map(c => c.mode))];
const lines = ['| organism | still ID (chance 9 %) | W/B distance | early ID 25 % | 50 % | 75 % | ≈ final @25 % (r) | @50 % | robust: length / level ID (8 × 4) |', '|---|---|---|---|---|---|---|---|---|'];
const out = {};
for (const m of modes) {
  const C = all.filter(c => c.mode === m), fin = C.filter(c => c.level === -25 && c.len === 30), vf = c => c.r.find(x => x.p === 1).vec;
  let hit = 0, wi = [], be = [];
  for (const a of fin) {
    let best = null, bd = Infinity;
    for (const b of fin) if (b !== a) { const d = dist(vf(a), vf(b)); if (d < bd) { bd = d; best = b; } if (a.take < b.take) (a.spk === b.spk ? wi : be).push(d); else if (a.spk !== b.spk && a.take === b.take) be.push(d); }
    if (best.spk === a.spk) hit++;
  }
  const early = {}, toFinal = {};
  for (const p of [0.25, 0.5, 0.75]) {
    let h = 0, n = 0, rs = [];
    for (const a of fin) {
      const v = a.r.find(x => x.p === p).vec; rs.push(corr(v, vf(a)));
      let best = null, bd = Infinity; for (const b of fin) if (b.take !== a.take) { const d = dist(v, vf(b)); if (d < bd) { bd = d; best = b; } }
      if (best.spk === a.spk) h++; n++;
    }
    early[p] = h / n; toFinal[p] = med(rs);
  }
  const var_ = C.filter(c => !(c.level === -25 && c.len === 30)); let rh = 0;
  for (const a of var_) { let best = null, bd = Infinity; for (const b of fin) if (b.take !== 1) { const d = dist(vf(a), vf(b)); if (d < bd) { bd = d; best = b; } } if (best.spk === a.spk) rh++; }
  out[m] = { still: hit / fin.length, wb: med(wi) / med(be), early, toFinal, robust: rh / var_.length };
  const pc = v => Math.round(100 * v) + ' %';
  lines.push(`| ${m} | ${pc(hit / fin.length)} | ${(med(wi) / med(be)).toFixed(2)} | ${pc(early[0.25])} | ${pc(early[0.5])} | ${pc(early[0.75])} | ${toFinal[0.25].toFixed(2)} | ${toFinal[0.5].toFixed(2)} | ${pc(rh / var_.length)} |`);
}
fs.writeFileSync(process.argv[3] || '/dev/null', JSON.stringify(out));
console.log(lines.join('\n'));
