// Does the synth's `breath` make a breathy voice? (dev only)   node breath.mjs [--model v1|v2]
// A held /a/ (2 s, F0 fixed + 1 % jitter) per breath level, at a male and a female F0. The aspiration component is
// isolated exactly: the same take is rendered with breath b, and again without its aspiration noise (v1: breath 0; v2:
// the same source with aspGain 0; the same random stream, so the same pulses and jitter); noise = y_b − α·y_h (α by
// least squares). Reported:
//   HNR per band  harmonic (y_0 part) vs aspiration energy, 0–1 / 1–2 / 2–5 / 5–8 kHz (dB)
//   HNR (Boersma) autocorrelation HNR of the whole signal, 40 ms windows, median (dB) — what Praat reports
//   H1–H2         first two harmonic amplitudes of the long-term spectrum (dB, uncorrected)
//   CPP           the v15 lean CPP (tool frames at 16 kHz), median over voiced frames
import { render, VOWELS, SR } from '../../../tools/shape/synth.mjs';
import { to16k } from './voices.mjs';
import { toolAnalyse } from './features.mjs';
import { leanTraits } from './lean.mjs';

const model = process.argv.includes('--model') ? process.argv[process.argv.indexOf('--model') + 1] : 'v1';
const vowel = (spk, dur = 2) => { const F = VOWELS.a.map(f => f / spk.vtl);
  return render({ breathModel: model, ...spk }, [{ kind: 'sil', dur: 0.2, F }, { kind: 'vowel', dur, F, av: 1 }], { seed: 3, level: -25, noiseDb: -200 }); };

// power spectrum of a long segment (Hann, zero-padded FFT via a simple radix-2)
function fft(re, im) { const n = re.length;
  for (let i = 1, j = 0; i < n; i++) { let bit = n >> 1; for (; j & bit; bit >>= 1) j ^= bit; j ^= bit; if (i < j) { [re[i], re[j]] = [re[j], re[i]]; [im[i], im[j]] = [im[j], im[i]]; } }
  for (let len = 2; len <= n; len <<= 1) { const a = -2 * Math.PI / len, wr = Math.cos(a), wi = Math.sin(a);
    for (let i = 0; i < n; i += len) { let cr = 1, ci = 0; for (let j = 0; j < len / 2; j++) { const ur = re[i + j], ui = im[i + j], vr = re[i + j + len / 2] * cr - im[i + j + len / 2] * ci, vi = re[i + j + len / 2] * ci + im[i + j + len / 2] * cr;
      re[i + j] = ur + vr; im[i + j] = ui + vi; re[i + j + len / 2] = ur - vr; im[i + j + len / 2] = ui - vi; const t = cr * wr - ci * wi; ci = cr * wi + ci * wr; cr = t; } } } }
function psd(x, a, b, n = 1 << 17) { const re = new Float64Array(n), im = new Float64Array(n), L = b - a;
  for (let i = 0; i < L && i < n; i++) re[i] = x[a + i] * (0.5 - 0.5 * Math.cos(2 * Math.PI * i / L)); fft(re, im);
  return Float64Array.from({ length: n / 2 }, (_, k) => re[k] * re[k] + im[k] * im[k]); }
const band = (P, lo, hi, n = 1 << 17) => { let s = 0; for (let k = Math.ceil(lo * n / SR); k < hi * n / SR; k++) s += P[k]; return s; };
const db = v => 10 * Math.log10(v + 1e-30);

function boersmaHNR(x, sr, f0) {          // Boersma (1993): r(T) of the windowed signal / r of the window, 40 ms windows
  const W = Math.round(0.04 * sr), out = [], hann = Float64Array.from({ length: W }, (_, i) => 0.5 - 0.5 * Math.cos(2 * Math.PI * i / W));
  const rw = l => { let s = 0; for (let i = 0; i + l < W; i++) s += hann[i] * hann[i + l]; return s; };
  for (let a = Math.round(0.3 * sr); a + W < x.length - Math.round(0.05 * sr); a += Math.round(0.02 * sr)) {
    const s = Float64Array.from({ length: W }, (_, i) => x[a + i] * hann[i]); let m = 0; for (const v of s) m += v; m /= W;
    const r0 = s.reduce((p, v) => p + (v - m) ** 2, 0), T = sr / f0; let best = 0;
    for (let l = Math.floor(T * 0.8); l <= Math.ceil(T * 1.2); l++) { let c = 0; for (let i = 0; i + l < W; i++) c += (s[i] - m) * (s[i + l] - m); best = Math.max(best, (c / r0) / (rw(l) / rw(0))); }
    best = Math.min(best, 0.99999); out.push(10 * Math.log10(best / (1 - best)));
  }
  out.sort((p, q) => p - q); return out[out.length >> 1];
}
function h1h2(P, f0, n = 1 << 17) { const pk = f => { let m = 0; for (let k = Math.floor(f * 0.9 * n / SR); k <= Math.ceil(f * 1.1 * n / SR); k++) m = Math.max(m, P[k]); return m; }; return db(pk(f0)) - db(pk(2 * f0)); }

const SPK = [{ name: 'male 125 Hz', f0: 125, vtl: 1.0, tilt: 0.2 }, { name: 'female 220 Hz', f0: 220, vtl: 0.84, tilt: 0.15 }];
console.log(`breath model ${model}\n`);
console.log('| voice | breath | HNR 0–1 kHz | 1–2 | 2–5 | 5–8 | HNR (Boersma) | H1–H2 | CPP (lean) | centroid (lean, Bark) |');
console.log('|---|---|---|---|---|---|---|---|---|---|');
for (const spk of SPK) {
  for (const br of [0, 0.15, 0.3, 0.45, 0.6, 0.8]) {
    const y = vowel({ ...spk, breath: br }), y0 = model === 'v2' ? vowel({ ...spk, breath: br, aspGain: 0 }) : vowel({ ...spk, breath: 0 });
    const a = Math.round(0.4 * SR), b = y0.length - Math.round(0.1 * SR);
    let yy = 0, y0y = 0; for (let i = a; i < b; i++) { yy += y[i] * y0[i]; y0y += y0[i] * y0[i]; }
    const al = yy / y0y, h = Float32Array.from(y0, v => al * v), nz = Float32Array.from(y, (v, i) => v - h[i]);
    const Ph = psd(h, a, b), Pn = psd(nz, a, b), Py = psd(y, a, b);
    const bh = [[0, 1000], [1000, 2000], [2000, 5000], [5000, 8000]].map(([lo, hi]) => br ? (db(band(Ph, lo, hi)) - db(band(Pn, lo, hi))).toFixed(1) : '∞');
    const x16 = to16k(y), F = toolAnalyse.analyse(x16), T = leanTraits(F);
    console.log(`| ${spk.name} | ${br} | ${bh.join(' | ')} | ${boersmaHNR(x16, 16000, spk.f0).toFixed(1)} | ${h1h2(Py, spk.f0).toFixed(1)} | ${T.cpp.toFixed(2)} | ${T.centBark.toFixed(2)} |`);
  }
}
