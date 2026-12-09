// Voice Shape form / motion / look tests (SPEC.md section 9). Run: node --test tools/shape/
import test from 'node:test';
import assert from 'node:assert/strict';
import * as S from './synth.mjs';
import { CONFIG } from '../../docs/shape/config.js';
import { analyseSignal, FP_KEYS } from '../../docs/shape/dsp.js';
import { formParams, makeBody, home, createEngine, renderStill, finishFile, planFile, stillHash, stillPoints, slicedWasserstein, median } from '../../docs/shape/form.js';
import { colours, contrast, hexToLinear, ALL_IPA, ipaGlyph } from '../../docs/shape/look.js';

const cache = new Map();
function frames(key, make) { if (!cache.has(key)) cache.set(key, analyseSignal(make()).frames); return cache.get(key); }

test('determinism: the same input twice gives an identical still', () => {
  const x = S.take(S.SPEAKERS[2], { seed: 3, dur: 12 });
  const a = renderStill(analyseSignal(x).frames), b = renderStill(analyseSignal(Float32Array.from(x)).frames);
  assert.equal(stillHash(a), stillHash(b));
  assert.equal(a.pts.length, a.N);
});

test('determinism: "Render still" equals playback to the end', () => {
  const fr = frames('t2', () => S.take(S.SPEAKERS[4], { seed: 8, dur: 12 }));
  const still = renderStill(fr);
  // playback: the page steps the engine up to the audio clock's frame on every draw (uneven chunks), then settles
  const plan = planFile(fr), E = createEngine({ mode: 'file', N: plan.N, K: plan.K });
  let k = 0, draw = 0;
  while (k < fr.length) { const upto = Math.min(fr.length, k + 1 + ((draw++ * 7) % 5)); for (; k < upto; k++) E.step(fr[k]); void E.pts.length; }
  finishFile(E);
  while (!E.still) E.step(null);
  assert.equal(stillHash(E), stillHash(still));
});

test('append-only: emitting point N+1 leaves h_0..h_N unchanged', () => {
  const F = Object.fromEntries(FP_KEYS.map((k, i) => [k, 0.15 + 0.07 * i]));
  const body = makeBody(formParams(F));
  const N = 400, before = [];
  for (let i = 0; i <= N; i++) before.push(home(i, body));
  const after = []; for (let i = 0; i <= N + 1; i++) after.push(home(i, body));
  for (let i = 0; i <= N; i++) assert.deepEqual(after[i], before[i]);
  // and inside the engine: homes are recomputed from F only, never from the number of points
  const fr = frames('t1', () => S.take(S.SPEAKERS[1], { seed: 2, dur: 8 }));
  const E = createEngine({ mode: 'file', N: 500, K: 60 });
  for (const f of fr) E.step(f);
  for (const q of E.pts) { const h = home(q.i, E.body); assert.equal(q.hx, h[0]); assert.equal(q.hy, h[1]); }
});

test('continuity: perturbing every u by 0.01 moves the mean home by < 1% of the body size', () => {
  const N = 600;
  const meanHome = F => { const p = formParams(F), b = makeBody(p); let x = 0, y = 0; for (let i = 0; i < N; i++) { const h = home(i, b); x += h[0]; y += h[1] * p.aspect; } return [x / N, y / N]; };
  for (let s = 0; s < 12; s++) {
    const F = Object.fromEntries(FP_KEYS.map((k, i) => [k, ((s * 0.37 + i * 0.61) % 0.96) + 0.02]));
    for (const d of [0.01, -0.01]) {
      const G = Object.fromEntries(FP_KEYS.map(k => [k, F[k] + d]));
      const a = meanHome(F), b = meanHome(G), dist = Math.hypot(a[0] - b[0], a[1] - b[1]);
      assert.ok(dist < 0.01, `case ${s} (${d}): mean home moved ${dist.toFixed(4)} body radii`);
    }
  }
});

test('absolute level: -45 / -25 / -10 dBFS give increasing radial dispersion; -45 has ~zero hop', () => {
  // the same take (same phones, same mic noise at -80 dBFS) spoken at three levels
  const fr = [-45, -25, -10].map(lv => analyseSignal(S.take(S.SPEAKERS[1], { seed: 21, dur: 16, level: lv })).frames);
  const res = fr.map(f => renderStill(f));
  // radial dispersion: RMS radius of the still around the poster centre
  const disp = E => Math.sqrt(E.pts.reduce((s, q) => s + q.x * q.x + q.y * q.y, 0) / E.pts.length);
  const d = res.map(disp);
  assert.ok(d[0] < d[1] && d[1] < d[2], `dispersion ${d.map(v => v.toFixed(4)).join(' < ')}`);
  const hop = CONFIG.HOP_SIGMA; CONFIG.HOP_SIGMA = 0;
  const noHop = renderStill(fr[0]);
  CONFIG.HOP_SIGMA = hop;
  let m = 0; for (let i = 0; i < noHop.pts.length; i++) m = Math.max(m, Math.hypot(noHop.pts[i].x - res[0].pts[i].x, noHop.pts[i].y - res[0].pts[i].y));
  assert.ok(m < 0.01, `-45 dBFS hop displacement ${m} body radii`);   // only a few plosive peaks pass L_lift
});

test('speaker vs take: 6 synthetic speakers x 3 takes, within / between sliced Wasserstein < 0.5', () => {
  const clouds = [];
  for (const [si, spk] of S.SPEAKERS.entries()) for (let t = 0; t < 3; t++) {
    const x = S.take(spk, { seed: 1000 + 17 * si + 5 * t, dur: 30, rate: 3.6 + 0.5 * t });
    clouds.push({ si, pts: stillPoints(renderStill(analyseSignal(x).frames)) });
  }
  const within = [], between = [];
  for (let a = 0; a < clouds.length; a++) for (let b = a + 1; b < clouds.length; b++) {
    const d = slicedWasserstein(clouds[a].pts, clouds[b].pts);
    (clouds[a].si === clouds[b].si ? within : between).push(d);
  }
  const ratio = median(within) / median(between);
  console.log(`# within/between = ${ratio.toFixed(3)} (median within ${median(within).toFixed(4)}, between ${median(between).toFixed(4)})`);
  assert.ok(ratio < 0.5, `ratio ${ratio}`);
});

test('colour: glyph contrast >= 4.5 on every highlight; triad has three colours', () => {
  const seen = new Set();
  for (let f1 = 250; f1 <= 1000; f1 += 50) for (let f2 = 600; f2 <= 2800; f2 += 100) for (const fl of [0, 0.2, 0.6]) {
    for (const mode of ['triad', 'continuous']) {
      const c = colours(f1, f2, fl, mode);
      assert.ok(contrast(hexToLinear(c.fg), hexToLinear(c.bg)) >= 4.5, `${f1}/${f2}/${fl} ${mode}: ${c.bg} vs ${c.fg}`);
      if (mode === 'triad' && fl === 0) seen.add(c.bg);
    }
  }
  assert.equal(seen.size, 3);
});

test('glyphs: every class maps into the IPA chart', () => {
  const g = new Set();
  for (let f1 = 250; f1 <= 900; f1 += 10) for (let f2 = 700; f2 <= 2400; f2 += 25) g.add(ipaGlyph({ cls: 'vowel', F1: f1, F2: f2 }));
  for (let c = 500; c < 9000; c += 50) { g.add(ipaGlyph({ cls: 'vlfric', cent: c })); g.add(ipaGlyph({ cls: 'vdfric', cent: c })); g.add(ipaGlyph({ cls: 'nasal', F2: c / 4 + 600, cent: c })); }
  for (let i = 0; i < 400; i++) g.add(ipaGlyph({ cls: 'other', i, fpScalar: 0.3 }));
  for (const c of [1000, 2000, 3000, 4000, 5000, 6000]) for (const v of [false, true]) g.add(ipaGlyph({ cls: 'plosive', info: { burst: true, burstCent: c, voicedPlosive: v } }));
  g.add(ipaGlyph({ cls: 'plosive', info: { burst: false } }));
  for (const x of g) assert.ok(ALL_IPA.includes(x), x);
  assert.ok(g.size > 80, `only ${g.size} glyphs reachable`);
});
