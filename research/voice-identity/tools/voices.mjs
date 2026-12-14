// Synthetic speaker set for the voice-identity research (dev only, not served; no audio is written to the repo).
// Built on tools/shape/synth.mjs (Klatt-style source-filter synth, 48 kHz). Adds per-speaker speech rate, F0 range
// and pause length, and per-take "day-to-day" jitter so within-speaker spread is not unrealistically small.
import { render, VOWELS, CONS, mulberry32, SR } from '../../../tools/shape/synth.mjs';
export { SR };

// 8 speakers. twin-a = mid-f with a longer vocal tract; twin-b = mid-m, breathier and slower.
export const SPEAKERS = [
  { name: 'low-m',    f0: 95,  vtl: 1.08, tilt: 0.45, breath: 0.05, rate: 3.8, range: 0.8, pause: 1.2 },
  { name: 'mid-m',    f0: 125, vtl: 1.00, tilt: 0.20, breath: 0.15, rate: 4.6, range: 1.2, pause: 1.0 },
  { name: 'bright-m', f0: 150, vtl: 0.95, tilt: 0.05, breath: 0.00, rate: 5.6, range: 1.6, pause: 0.7 },
  { name: 'low-f',    f0: 185, vtl: 0.87, tilt: 0.50, breath: 0.30, rate: 4.0, range: 0.7, pause: 1.4 },
  { name: 'mid-f',    f0: 220, vtl: 0.84, tilt: 0.15, breath: 0.10, rate: 5.0, range: 1.4, pause: 0.9 },
  { name: 'high-f',   f0: 270, vtl: 0.80, tilt: 0.30, breath: 0.20, rate: 6.0, range: 1.0, pause: 0.8 },
  { name: 'twin-a',   f0: 220, vtl: 0.92, tilt: 0.15, breath: 0.10, rate: 5.0, range: 1.4, pause: 0.9 },
  { name: 'twin-b',   f0: 125, vtl: 1.00, tilt: 0.20, breath: 0.45, rate: 3.6, range: 1.2, pause: 1.0 },
];

// v15.1 extended set (research/voice-identity/v15/neutral.md): the 8 above plus 6 so that voice quality varies
// independently of sex, all rendered with the synth's breath model v2 (open quotient + tilt + pulsed aspiration).
//   clear-m / breathy-m   same F0, tract and tilt, breath 0 vs 0.6 (men)
//   clear-f / breathy-f   the same for women
//   dark-f                a dark-tilt woman (tilt 0.65)       brightlo-m   a bright-tilt, low man (tilt 0)
export const SPEAKERS_X = [...SPEAKERS, 
  { name: 'clear-m',    f0: 110, vtl: 1.04, tilt: 0.25, breath: 0.00, rate: 4.2, range: 1.0, pause: 1.1 },
  { name: 'breathy-m',  f0: 110, vtl: 1.04, tilt: 0.25, breath: 0.60, rate: 4.4, range: 1.3, pause: 0.9 },
  { name: 'clear-f',    f0: 200, vtl: 0.86, tilt: 0.20, breath: 0.00, rate: 4.8, range: 1.1, pause: 1.0 },
  { name: 'breathy-f',  f0: 200, vtl: 0.86, tilt: 0.20, breath: 0.60, rate: 4.5, range: 1.5, pause: 1.1 },
  { name: 'dark-f',     f0: 235, vtl: 0.83, tilt: 0.65, breath: 0.10, rate: 4.4, range: 0.9, pause: 1.0 },
  { name: 'brightlo-m', f0: 100, vtl: 1.06, tilt: 0.00, breath: 0.05, rate: 4.0, range: 1.1, pause: 1.2 },
].map(s => ({ ...s, breathModel: 'v2' }));
export const MEN = ['low-m', 'mid-m', 'bright-m', 'twin-b', 'clear-m', 'breathy-m', 'brightlo-m'];
export const sexOf = name => (MEN.includes(name) ? 'm' : 'f');

const gauss = r => { let s = 0; for (let i = 0; i < 6; i++) s += r(); return (s - 3) / Math.sqrt(0.5); };

/** Per-take jitter: a real person is not identical across takes (F0 ±0.7 st, rate ±8 %, tilt, breath, range, VTL ±1.5 %). */
export function takeSpeaker(spk, take) {
  const r = mulberry32(1000 + take * 97 + spk.f0);
  return { ...spk, f0: spk.f0 * 2 ** (0.7 * gauss(r) / 12), rate: spk.rate * (1 + 0.08 * gauss(r)),
    tilt: Math.min(0.9, Math.max(0, spk.tilt + 0.05 * gauss(r))), breath: Math.max(0, spk.breath + 0.03 * gauss(r)),
    range: spk.range * (1 + 0.1 * gauss(r)), vtl: spk.vtl * (1 + 0.015 * gauss(r)), pause: spk.pause * (1 + 0.1 * gauss(r)) };
}

/** One take (content drawn from `seed`), rendered at -25 dBFS with no noise floor. Variant of synth.take(). */
export function take(spk, { seed = 1, dur = 30, lead = 0.6, info = null } = {}) {
  const r = mulberry32(seed), rate = spk.rate;
  const vw = Object.keys(VOWELS), onsets = ['p', 'b', 't', 'd', 'k', 'g', 's', 'ʃ', 'f', 'z', 'v', 'm', 'n', 'l'];
  const codas = ['n', 'm', 's', 't', 'k', 'l'], segs = [{ kind: 'sil', dur: lead }], starts = [];
  const sc = F => F.map(f => f / spk.vtl);
  let t = lead;
  while (t < dur - 0.9) {
    const ns = 3 + Math.floor(r() * 7); starts.push(t);
    for (let k = 0; k < ns && t < dur - 0.6; k++) {
      const sd = (1 / rate) * (0.75 + 0.5 * r()), VF = sc(VOWELS[vw[Math.floor(r() * vw.length)]]);
      const stress = 0.55 + 0.45 * r(), accent = r() < 0.3 ? (2 + 2 * r()) * spk.range : 0;
      let used = 0;
      if (r() < 0.75) {
        const cd = CONS[onsets[Math.floor(r() * onsets.length)]];
        if (cd.kind === 'plos') {
          const cl = 0.04 + 0.04 * r(), asp = cd.voiced ? 0.008 : 0.035;
          segs.push({ kind: 'closure', dur: cl, F: VF, av: 0 }, { kind: 'burst', dur: 0.012, F: VF, an: 0.6 * stress, fc: cd.fc / spk.vtl, bw: cd.bw / spk.vtl, av: 0 },
            { kind: 'asp', dur: asp, F: VF, asp: 1.2 * stress, av: cd.voiced ? 0.5 * stress : 0, accent });
          used = cl + 0.012 + asp;
        } else if (cd.kind === 'fric') {
          const fd = 0.07 + 0.05 * r();
          segs.push({ kind: 'fric', dur: fd, F: VF, an: (cd.amp || 1) * stress, fc: cd.fc / spk.vtl, bw: cd.bw / spk.vtl, av: cd.voiced ? 0.7 * stress : 0, accent });
          used = fd;
        } else { const nd = 0.05 + 0.04 * r(); segs.push({ kind: cd.kind, dur: nd, F: sc(cd.F), av: 0.8 * stress, accent }); used = nd; }
      }
      const vd = Math.max(0.06, sd * 0.78 - used);
      segs.push({ kind: 'vowel', dur: vd, F: VF, av: stress, accent }); used += vd;
      if (info) (info.syl = info.syl || []).push(t + used - vd);   // syllable (vowel) onsets, s
      if (r() < 0.25) {
        const cd = CONS[codas[Math.floor(r() * codas.length)]];
        if (cd.kind === 'plos') { segs.push({ kind: 'closure', dur: 0.05, F: VF }, { kind: 'burst', dur: 0.01, an: 0.8 * stress, fc: cd.fc / spk.vtl, bw: cd.bw / spk.vtl, F: VF }); used += 0.06; }
        else if (cd.kind === 'fric') { segs.push({ kind: 'fric', dur: 0.08, F: VF, an: (cd.amp || 1) * stress, fc: cd.fc / spk.vtl, bw: cd.bw / spk.vtl }); used += 0.08; }
        else { segs.push({ kind: cd.kind, dur: 0.06, F: sc(cd.F), av: 0.7 * stress }); used += 0.06; }
      }
      if (sd - used > 0.005) { const g = Math.min(0.03, sd - used); segs.push({ kind: 'sil', dur: g, F: VF }); used += g; }
      t += used;
    }
    const pause = (0.25 + 0.5 * r()) * spk.pause;
    segs.push({ kind: 'sil', dur: pause }); t += pause;
  }
  const wander = 1 + r() * 6;
  const contour = tt => { let p = 0; for (let i = 0; i < starts.length; i++) if (starts[i] <= tt) p = i;
    return spk.f0 * 2 ** (spk.range * (1 - 1.2 * (tt - starts[p]) + 0.6 * Math.sin(tt * 1.3 + wander)) / 12); };
  return render(spk, segs, { seed, level: -25, noiseDb: -200, f0Contour: contour });
}

/** Re-level a -25 dBFS take to `level`, add a fixed room/mic noise floor (-62 dBFS, pinkish) and clip at full scale. */
export function atLevel(y, level, seed = 7) {
  const g = 10 ** ((level + 25) / 20), nf = 10 ** (-62 / 20), r = mulberry32(seed), o = new Float32Array(y.length);
  let p = 0;
  for (let i = 0; i < y.length; i++) { const w = 2 * r() - 1; p = 0.97 * p + 0.25 * w;
    o[i] = Math.max(-1, Math.min(1, y[i] * g + nf * (0.6 * w + p) * 1.2)); }
  return o;
}

/** 48 kHz -> 16 kHz (63-tap windowed-sinc low-pass at 7 kHz, decimate by 3). */
export function to16k(x) {
  const T = 63, h = new Float64Array(T), fc = 7000 / SR; let s = 0;
  for (let i = 0; i < T; i++) { const m = i - (T - 1) / 2; h[i] = (m === 0 ? 2 * fc : Math.sin(2 * Math.PI * fc * m) / (Math.PI * m)) * (0.54 - 0.46 * Math.cos(2 * Math.PI * i / (T - 1))); s += h[i]; }
  for (let i = 0; i < T; i++) h[i] /= s;
  const n = Math.floor(x.length / 3), o = new Float32Array(n);
  for (let j = 0; j < n; j++) { let a = 0; const c = j * 3; for (let i = 0; i < T; i++) { const k = c + i - 31; if (k >= 0 && k < x.length) a += h[i] * x[k]; } o[j] = a; }
  return o;
}
