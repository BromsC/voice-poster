// Voice Shape analysis tests (SPEC.md section 9). Run: node --test tools/shape/
import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import * as S from './synth.mjs';
import { analyseSignal, createAnalyser, analyseFrame, frameAt, frameCount, createFingerprint, fpAdd, fpEstimate, FP_KEYS } from '../../docs/shape/dsp.js';

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..');
const med = a => { const s = a.filter(v => v != null && Number.isFinite(v)).sort((p, q) => p - q); return s[s.length >> 1]; };

test('YIN: sines 70-400 Hz within 1%', () => {
  for (const f of [70, 90, 120, 160, 220, 300, 400]) {
    const { frames } = analyseSignal(S.sine(f, { dur: 0.8 }), { floor: -80 });
    const v = frames.filter(x => x.voiced);
    assert.ok(v.length > 50, `sine ${f}: voiced frames ${v.length}`);
    const m = med(v.map(x => x.f0));
    assert.ok(Math.abs(m / f - 1) < 0.01, `sine ${f}: ${m}`);
  }
});

test('YIN: synthetic voices 70-400 Hz within 1%', () => {
  for (const f0 of [70, 100, 140, 200, 260, 330, 400]) for (const v of ['i', 'a', 'u']) {
    const spk = { ...S.SPEAKERS[1], f0, vtl: f0 > 180 ? 0.85 : 1 };
    const { frames } = analyseSignal(S.vowel(spk, v, { dur: 1.2 }), { floor: -80 });
    const vf = frames.filter(x => x.voiced && x.k > 40);
    assert.ok(vf.length > 60, `${v} ${f0}: voiced ${vf.length}`);
    const m = med(vf.map(x => x.f0));
    assert.ok(Math.abs(m / f0 - 1) < 0.01, `${v} ${f0}: median F0 ${m}`);
  }
});

test('YIN: noise is unvoiced', () => {
  for (const level of [-40, -20]) {
    const { frames } = analyseSignal(S.noise({ dur: 1.5, level }), { floor: -80 });
    assert.equal(frames.filter(x => x.voiced).length, 0, `noise ${level} dBFS`);
  }
});

// F0 <= 200 Hz: above that autocorrelation LPC snaps F1 toward a harmonic (synthetic 220 Hz /u/ reads +11%,
// 270 Hz voices -12%), a known limit of LPC on sparse harmonics; see SPEC.md.
test('LPC: synthetic /i a u/ give F1 and F2 within 10% (F0 95-185 Hz)', () => {
  for (const spk of [S.SPEAKERS[0], S.SPEAKERS[1], S.SPEAKERS[2], S.SPEAKERS[3]]) for (const v of ['i', 'a', 'u']) {
    const { frames } = analyseSignal(S.vowel(spk, v, { dur: 1 }), { floor: -80 });
    const vf = frames.filter(x => x.voiced && x.k > 40);
    const F1 = med(vf.map(x => x.F[0])), F2 = med(vf.map(x => x.F[1]));
    const t1 = S.VOWELS[v][0] / spk.vtl, t2 = S.VOWELS[v][1] / spk.vtl;
    assert.ok(Math.abs(F1 / t1 - 1) < 0.1, `${spk.name} /${v}/ F1 ${F1} vs ${t1}`);
    assert.ok(Math.abs(F2 / t2 - 1) < 0.1, `${spk.name} /${v}/ F2 ${F2} vs ${t2}`);
  }
});

test('onsets: a steady vowel with 0.03 dB ripple gives 0', () => {
  for (const v of ['a', 'i']) {
    const { frames } = analyseSignal(S.vowel(S.SPEAKERS[1], v, { dur: 3, ripple: 0.03, lead: 0 }), { floor: -80 });
    const n = frames.filter(x => x.onset && x.onset.frame > 30).length;   // after the (silence -> vowel) start
    assert.equal(n, 0, `/${v}/ onsets ${n}`);
  }
});

test('onsets: synthetic 4 syllables/s gives 4 +- 1 per second', () => {
  for (const spk of [S.SPEAKERS[0], S.SPEAKERS[4]]) {
    const dur = 6, { frames } = analyseSignal(S.syllables(spk, { rate: 4, dur }));
    const r = frames.filter(x => x.onset).length / dur;
    assert.ok(Math.abs(r - 4) <= 1, `${spk.name}: ${r} onsets/s`);
  }
});

test('flatness: white noise > 0.4, vowel < 0.1', () => {
  const n = analyseSignal(S.noise({ dur: 1, level: -25 }), { floor: -80 }).frames.slice(10);
  assert.ok(med(n.map(x => x.flat)) > 0.4, 'noise flatness');
  for (const v of ['i', 'a', 'u']) {
    const f = analyseSignal(S.vowel(S.SPEAKERS[1], v, { dur: 1 }), { floor: -80 }).frames.filter(x => x.voiced);
    assert.ok(med(f.map(x => x.flat)) < 0.1, `/${v}/ flatness`);
  }
});

test('live and file framing give identical frames (ring buffer in 128-sample blocks)', () => {
  const x = S.take(S.SPEAKERS[2], { seed: 4, dur: 4 });
  const fileF = analyseSignal(x, { floor: -80 }).frames;
  // live: blocks of 128 into a ring, analyse the last 2048 every 480 new samples
  const st = createAnalyser({ floor: -80 }), ring = new Float64Array(2048), live = [];
  let fresh = 0;
  for (let i = 0; i + 128 <= x.length; i += 128) {
    for (let j = 0; j < 128; j++) { ring.copyWithin(0, 1); ring[2047] = x[i + j]; if (++fresh === 480) { fresh = 0; live.push(analyseFrame(ring, st)); } }
  }
  assert.ok(live.length > 300);
  for (let k = 0; k < live.length; k++) {
    assert.equal(live[k].L, fileF[k].L); assert.equal(live[k].f0, fileF[k].f0); assert.equal(live[k].cls, fileF[k].cls);
  }
});

test('fingerprint: after 15 s of voiced speech within 0.05 u of its value at 30 s', () => {
  for (const spk of [S.SPEAKERS[0], S.SPEAKERS[3], S.SPEAKERS[5]]) {
    const x = S.take(spk, { seed: 77, dur: 100 });
    const { frames } = analyseSignal(x);
    const fp = createFingerprint();
    let at15 = null, at30 = null;
    for (const f of frames) {
      fpAdd(fp, f);
      const vs = fp.voicedFrames / 100;
      if (!at15 && vs >= 15) at15 = fpEstimate(fp).hat;
      if (!at30 && vs >= 30) at30 = fpEstimate(fp).hat;
    }
    assert.ok(at15 && at30, `${spk.name}: not enough voiced speech`);
    for (const key of FP_KEYS) assert.ok(Math.abs(at15[key] - at30[key]) < 0.05, `${spk.name} ${key}: ${at15[key].toFixed(3)} vs ${at30[key].toFixed(3)}`);
  }
});

test('fingerprint: live forgetting re-converges to a new speaker', () => {
  const a = analyseSignal(S.take(S.SPEAKERS[0], { seed: 5, dur: 40 })).frames;
  const b = analyseSignal(S.take(S.SPEAKERS[5], { seed: 6, dur: 300 })).frames;
  const fpB = createFingerprint(); b.forEach(f => fpAdd(fpB, f));
  const live = createFingerprint({ halfLife: 60 }); a.forEach(f => fpAdd(live, f)); b.forEach(f => fpAdd(live, f));
  const eB = fpEstimate(fpB).hat, eL = fpEstimate(live).hat;
  assert.ok(Math.abs(eB.f0 - eL.f0) < 0.05, `f0 ${eB.f0} vs ${eL.f0}`);
  assert.ok(Math.abs(eB.dF - eL.dF) < 0.05, `dF ${eB.dF} vs ${eL.dF}`);
});

test('performance: analyseFrame averages < 2 ms in Node', () => {
  const x = S.take(S.SPEAKERS[1], { seed: 9, dur: 12 });
  analyseSignal(x.subarray(0, 48000));   // warm up
  const st = createAnalyser({ floor: -80 }), buf = new Float64Array(2048), n = frameCount(x.length);
  const t0 = performance.now();
  for (let k = 0; k < n; k++) analyseFrame(frameAt(x, k, buf), st);
  const ms = (performance.now() - t0) / n;
  assert.ok(ms < 2, `${ms.toFixed(3)} ms per frame`);
});

test('no Math.random and no seeded RNG in docs/shape/', () => {
  const dir = path.join(ROOT, 'docs', 'shape');
  for (const f of fs.readdirSync(dir)) {
    if (!/\.(js|mjs|html)$/.test(f)) continue;
    const s = fs.readFileSync(path.join(dir, f), 'utf8');
    assert.ok(!/Math\.random/.test(s), `${f} uses Math.random`);
    assert.ok(!/mulberry|xorshift|seedrandom|randomSeed/i.test(s), `${f} uses a seeded RNG`);
  }
});
