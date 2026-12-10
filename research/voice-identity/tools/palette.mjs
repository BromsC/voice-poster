// Proposed per-speaker palette (OKLCH) + swatch sheet. Dev only.   node palette.mjs index.json out.html
// identity: 3 hues from the speaker traits; moment: pitch third picks the colour, vowel F2 nudges it; letter =
// complementary hue at a lightness that reaches WCAG 2 contrast >= 4.5 on its box. Gamut mapping: chroma reduction at
// fixed L and h (bisection) until the colour is inside sRGB, as in CSS Color 4 (without the JND shortcut).
import fs from 'node:fs';

// ---- OKLab <-> linear sRGB (Ottosson 2020)
export function oklchToLin(L, C, h) {
  const a = C * Math.cos(h * Math.PI / 180), b = C * Math.sin(h * Math.PI / 180);
  const l_ = L + 0.3963377774 * a + 0.2158037573 * b, m_ = L - 0.1055613458 * a - 0.0638541728 * b, s_ = L - 0.0894841775 * a - 1.2914855480 * b;
  const l = l_ ** 3, m = m_ ** 3, s = s_ ** 3;
  return [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s, -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s, -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s];
}
const inGamut = c => c.every(v => v >= -1e-4 && v <= 1 + 1e-4);
export function gamutMap(L, C, h) {               // max chroma <= C that fits sRGB at this L and h
  if (inGamut(oklchToLin(L, C, h))) return [L, C, h];
  let lo = 0, hi = C; for (let i = 0; i < 24; i++) { const m = (lo + hi) / 2; if (inGamut(oklchToLin(L, m, h))) lo = m; else hi = m; }
  return [L, lo, h];
}
export const maxChroma = (L, h) => gamutMap(L, 0.4, h)[1];
const enc = v => { v = Math.min(1, Math.max(0, v)); return v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055; };
export const hex = ([L, C, h]) => '#' + oklchToLin(L, C, h).map(v => Math.round(enc(v) * 255).toString(16).padStart(2, '0')).join('');
const lum = ([L, C, h]) => { const [r, g, b] = oklchToLin(L, C, h).map(v => Math.min(1, Math.max(0, v))); return 0.2126 * r + 0.7152 * g + 0.0722 * b; };
export const contrast = (x, y) => { const a = lum(x), b = lum(y); return (Math.max(a, b) + 0.05) / (Math.min(a, b) + 0.05); };

// ---- the proposal
const U = (x, a, b) => Math.min(1, Math.max(0, (x - a) / (b - a)));
const st = hz => 12 * Math.log2(hz / 100);
const lerpHue = (a, b, t) => { let d = ((b - a + 540) % 360) - 180; return (a + d * t + 360) % 360; };
// timbre -> anchor hue along a cool -> warm path: dark (steep tilt) 250 blue ... 330 magenta ... 10 red ... 90 yellow
const HUE_PATH = [250, 290, 330, 10, 50, 90];
const hueOf = u => { const x = u * (HUE_PATH.length - 1), i = Math.min(HUE_PATH.length - 2, Math.floor(x)); return lerpHue(HUE_PATH[i], HUE_PATH[i + 1], x - i); };
// moment variation inside a colour (the two best-supported sound-colour links): vowel F2 (front +1 ... back -1) ->
// lightness +-0.05 (front vowels lighter), loudness (-1 quiet ... +1 loud, re the speaker's median) -> chroma x0.75 ... x1.25
export const momentNudge = (c, f2u, loudU = 0) => gamutMap(c[0] + 0.05 * f2u, c[1] * (1 + 0.25 * loudU), c[2]);
// complementary letter for any box (the base colour or a moment-nudged one): opposite hue, lightness pushed until
// WCAG 2 contrast >= 4.5 on that box, toward dark or light, whichever needs the smaller step
export function letterFor(box) {
  const hc = (box[2] + 180) % 360, tryL = dir => { for (let l = box[0]; l >= 0.05 && l <= 0.99; l += dir * 0.01) { const c = gamutMap(l, 0.16, hc); if (contrast(c, box) >= 4.5) return c; } return null; };
  const dk = tryL(-1), lt = tryL(1);
  return dk && lt ? (box[0] - dk[0] <= lt[0] - box[0] ? dk : lt) : dk || lt || (contrast([0, 0, 0], box) > contrast([1, 0, 0], box) ? [0, 0, 0] : [1, 0, 0]);   // neither hue reaches it: black or white
}
export function speakerPalette(T, paper = 'light') {
  const uT = U(T.centBark, 4.5, 8.5), uF = U(T.f0st, st(80), st(300)), uC = U(T.cpp, 13, 23), uR = U(T.f0iqr, 0.8, 4);
  const h0 = hueOf(uT), spread = 22 + 38 * uR, L0 = 0.58 + 0.22 * uF;   // analogous: harmony follows hue similarity
  const hues = [h0 - spread, h0, h0 + spread].map(h => (h + 360) % 360), Ls = [L0 - 0.1, L0, L0 + 0.1];
  const paperC = paper === 'light' ? [0.97, 0.005, 90] : [0.18, 0.005, 90];
  const cols = hues.map((h, i) => {
    let L = Ls[i];
    // keep yellows light (no olive) and blues/violets mid (no washed-out): pull L toward the hue's cusp
    let cuspL = 0.5, best = 0; for (let l = 0.3; l <= 0.97; l += 0.01) { const c = maxChroma(l, h); if (c > best) { best = c; cuspL = l; } }
    L = 0.6 * L + 0.4 * cuspL;
    if (paper === 'dark') L = Math.max(L, 0.62);                 // boxes stay clear of dark paper
    if (paper === 'light') L = Math.min(L, 0.88);                // ... and of light paper
    const box = gamutMap(L, maxChroma(L, h) * (0.6 + 0.4 * uC), h);
    const letter = letterFor(box);
    return { box, letter, cBox: contrast(box, paperC), cLetter: contrast(letter, box) };
  });
  return { hues, h0, spread, cols, paper: paperC };
}

if (process.argv[2]) {
  const idx = JSON.parse(fs.readFileSync(process.argv[2], 'utf8')).filter(r => r.level === -25 && r.len === 30);
  const spk = [...new Set(idx.map(r => r.spk))], glyphs = ['ʃ', 'ŋ', 'ɑ'], rows = [], data = [];
  for (const s of spk) for (const tk of [1, 2]) {
    const r = idx.find(x => x.spk === s && x.take === tk); if (!r) continue;
    for (const paper of ['light', 'dark']) {
      const p = speakerPalette(r.traits, paper);
      data.push({ spk: s, take: tk, paper, h0: p.h0, spread: p.spread, cols: p.cols.map(c => ({ box: hex(c.box), letter: hex(c.letter), cBox: c.cBox, cLetter: c.cLetter,
        cNudged: Math.min(...[[-1, -1], [1, 1], [1, -1], [-1, 1]].map(([f, l]) => { const nb = momentNudge(c.box, f, l); return contrast(letterFor(nb), nb); })) })) });
      const cell = `<div class="pp" style="background:${hex(p.paper)}">` + p.cols.map((c, i) =>
        `<span class="bx" style="background:${hex(c.box)};color:${hex(c.letter)}">${glyphs[i]}</span>` +
        [[-1, -1, 'u'], [1, 1, 'i']].map(([f, l, g]) => { const nb = momentNudge(c.box, f, l); return `<span class="bx sm" style="background:${hex(nb)};color:${hex(letterFor(nb))}">${g}</span>`; }).join('')).join('') + '</div>';
      rows.push({ s, tk, paper, cell, min: Math.min(...p.cols.map(c => c.cLetter)) });
    }
  }
  const T = (s, tk) => idx.find(x => x.spk === s && x.take === tk).traits;
  const html = `<!doctype html><meta charset="utf-8"><style>body{font:12px/1.3 Inter,system-ui,sans-serif;margin:16px;background:#fff;width:1080px}
  .r{display:grid;grid-template-columns:200px 1fr 1fr;gap:8px;align-items:center;margin-bottom:6px}.pp{padding:10px;border-radius:4px;display:flex;gap:4px;align-items:center}
  .bx{display:inline-flex;width:46px;height:46px;align-items:center;justify-content:center;font:600 30px 'Noto Sans','DejaVu Sans',sans-serif}.bx.sm{width:22px;height:46px;font-size:15px;margin-right:6px}
  h1{font-size:15px;margin:0 0 10px}small{color:#666}</style><h1>Proposed speaker palettes (OKLCH): 8 synthetic speakers × 2 takes, light and dark paper. Big box = colour (low / mid / high pitch third), small boxes = moment nudge (quiet back vowel u / loud front vowel i)</h1>` +
    spk.flatMap(s => [1, 2].map(tk => { const l = rows.find(x => x.s === s && x.tk === tk && x.paper === 'light'), d = rows.find(x => x.s === s && x.tk === tk && x.paper === 'dark'), t = T(s, tk);
      return `<div class="r"><div><b>${s}</b> take ${tk}<br><small>F0 ${(100 * 2 ** (t.f0st / 12)).toFixed(0)} Hz · bright ${t.centBark.toFixed(2)} Bark · CPP ${t.cpp.toFixed(1)} · IQR ${t.f0iqr.toFixed(1)} st<br>min letter contrast ${Math.min(l.min, d.min).toFixed(1)}:1</small></div>${l.cell}${d.cell}</div>`; })).join('');
  fs.writeFileSync(process.argv[3], html);
  fs.writeFileSync(process.argv[3].replace(/\.html$/, '.json'), JSON.stringify(data, null, 1));
  const mins = data.flatMap(d => d.cols.map(c => c.cLetter)), boxes = data.flatMap(d => d.cols.map(c => c.cBox));
  const nud = data.flatMap(d => d.cols.map(c => c.cNudged));
  console.log(`letters on moment-nudged boxes: min ${Math.min(...nud).toFixed(2)}:1, ${nud.filter(v => v < 4.5).length} of ${nud.length} below 4.5 (letter chosen per nudged box)`);
  console.log(`letters: min ${Math.min(...mins).toFixed(2)}:1, median ${mins.sort((a, b) => a - b)[mins.length >> 1].toFixed(2)}:1; box vs paper: min ${Math.min(...boxes).toFixed(2)}:1`);
  console.log(data.filter(d => d.paper === 'light' && d.take === 1).map(d => `${d.spk}: h0 ${d.h0.toFixed(0)}°, spread ±${d.spread.toFixed(0)}°, ${d.cols.map(c => c.box + '/' + c.letter).join(' ')}`).join('\n'));
}
