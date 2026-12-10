// Proposed v15 trait extractor ("lean"): reuses the frames the current analyse() already makes (16 kHz, 1024-pt FFT,
// 20 ms hop: F.mag, F.hz, F.silent) and adds, per voiced frame, LPC formants (autocorrelation = inverse FFT of the
// power spectrum, so no second pass over the samples), CPP and the alpha ratio; syllable nuclei by prominence
// (de Jong & Wempe 2009 style: peaks in 300-2500 Hz band energy, >= 3 dB above the dip before them, voiced).
// Everything in absolute units (st, Hz, dB) - no per-clip percentiles. Pure JS, portable to numpy.
import { polyRoots, makeFFT } from '../../../docs/shape/dsp.js';

const SR = 16000, WIN = 1024, HB = 512, BIN = SR / WIN, FPS = 50;
const ifft = makeFFT(WIN);
const re = new Float64Array(WIN), im = new Float64Array(WIN);
const st = hz => 12 * Math.log2(hz / 100);
const q = (a, p) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.min(s.length - 1, Math.floor(p * s.length))] : NaN; };

function levinson(r, p) {
  const a = new Float64Array(p + 1); a[0] = 1; let e = r[0];
  for (let i = 1; i <= p; i++) { let k = -r[i]; for (let j = 1; j < i; j++) k -= a[j] * r[i - j]; k /= e;
    const t = a.slice(); for (let j = 1; j < i; j++) a[j] = t[j] + k * t[i - j]; a[i] = k; e *= 1 - k * k; if (e <= 0) break; }
  return a;
}

export function leanTraits(F) {
  const t0 = performance.now(), N = F.N, mag = F.mag;
  const f0s = [], dfs = [], alphas = [], cpps = [], cents = [], bandDb = new Float32Array(N), voiced = new Uint8Array(N);
  // absolute gate (not the tool's per-clip loudness): frame level in dB, noise floor = 10th percentile (at most 30 dB under the loud frames: the tool trims silence), sound = floor + 12 dB; gating only
  const lev = new Float32Array(N);
  for (let i = 0; i < N; i++) { let e = 0; for (let k = 1; k < HB; k++) e += mag[i * HB + k] ** 2; lev[i] = 10 * Math.log10(e + 1e-12); }
  const floor = Math.min(q(lev, 0.1), q(lev, 0.95) - 30), sound = Uint8Array.from(lev, v => v > floor + 12 ? 1 : 0);
  const pre = Float64Array.from({ length: HB + 1 }, (_, k) => 1 + 0.97 * 0.97 - 2 * 0.97 * Math.cos(2 * Math.PI * k / WIN)); // pre-emphasis |1-0.97z^-1|^2
  for (let i = 0; i < N; i++) {
    const o = i * HB; let eB = 0, eA = 0, eV = 0, eMax = 0;
    for (let k = 1; k < HB; k++) { const p = mag[o + k] ** 2, f = k * BIN; if (f >= 50 && f < 1000) eB += p; else if (f >= 1000 && f <= 5000) eA += p;
      if (f >= 300 && f <= 2500) eV += p; if (p > eMax) eMax = p; }
    bandDb[i] = 10 * Math.log10(eV + 1e-12);
    const hz = F.hz[i];
    if (!sound[i] || !(hz > 60 && hz < 500)) continue;
    voiced[i] = 1; f0s.push(st(hz));
    // brightness: centroid of the bins within 30 dB of the frame's peak (level-free), in Bark
    { let m0 = 0, m1 = 0; for (let k = 2; k < HB; k++) { const p = mag[o + k] ** 2; if (p >= eMax * 1e-3) { const m = mag[o + k]; m0 += m; m1 += m * k * BIN; } }
      const fc = m0 > 0 ? m1 / m0 : 0; cents.push(26.81 * fc / (1960 + fc) - 0.53); } alphas.push(10 * Math.log10((eA + 1e-12) / (eB + 1e-12)));
    // CPP: real cepstrum of the dB spectrum (top 30 dB), peak in 2-16.7 ms above the regression line over 1-20 ms
    const lo = 10 * Math.log10(eMax + 1e-20) - 30;
    for (let k = 0; k <= HB; k++) { const d = Math.max(lo, 10 * Math.log10((mag[o + Math.min(k, HB - 1)] ** 2) + 1e-20)); re[k] = d; im[k] = 0; if (k > 0 && k < HB) { re[WIN - k] = d; im[WIN - k] = 0; } }
    ifft(re, im);
    const cdb = n => 20 * Math.log10(Math.abs(re[n] / WIN) + 1e-9);
    let sx = 0, sy = 0, sxx = 0, sxy = 0, c = 0; for (let n = 16; n <= 320; n++) { const y = cdb(n); sx += n; sy += y; sxx += n * n; sxy += n * y; c++; }
    const sl = (c * sxy - sx * sy) / (c * sxx - sx * sx), ic = (sy - sl * sx) / c;
    let best = -1e9, bn = 32; for (let n = 32; n <= 267; n++) { const y = cdb(n); if (y > best) { best = y; bn = n; } }
    cpps.push(best - (sl * bn + ic));
    // LPC (order 16) from the pre-emphasised power spectrum -> formants F1..F4 -> dispersion (F4 - F1) / 3
    for (let k = 0; k <= HB; k++) { const p = (mag[o + Math.min(k, HB - 1)] ** 2) * pre[k]; re[k] = p; im[k] = 0; if (k > 0 && k < HB) { re[WIN - k] = p; im[WIN - k] = 0; } }
    ifft(re, im);
    const r = new Float64Array(17); for (let n = 0; n <= 16; n++) r[n] = re[n] * Math.exp(-0.5 * (2 * Math.PI * 40 * n / SR) ** 2); // lag window
    r[0] *= 1.0001;
    const a = levinson(r, 16), [zr, zi] = polyRoots(Array.from(a)), fm = [];
    for (let j = 0; j < zr.length; j++) { if (zi[j] <= 1e-9) continue; const m = Math.hypot(zr[j], zi[j]); if (m >= 1) continue;
      const f = Math.atan2(zi[j], zr[j]) * SR / (2 * Math.PI), bw = -Math.log(m) * SR / Math.PI; if (f > 200 && f < 5000 && bw < 500) fm.push(f); }
    fm.sort((x, y) => x - y);
    if (fm.length >= 4) dfs.push((fm[3] - fm[0]) / 3);
  }
  // syllable nuclei: band-energy peaks, voiced, >= 3 dB above the lowest point since the previous nucleus, >= 100 ms apart
  const sm = Float32Array.from(bandDb, (_, i) => (bandDb[Math.max(0, i - 1)] + bandDb[i] + bandDb[Math.min(N - 1, i + 1)]) / 3);
  let nuc = 0, dip = Infinity, last = -99, speech = 0;
  for (let i = 1; i < N - 1; i++) {
    dip = Math.min(dip, sm[i]);
    if (voiced[i] && sm[i] >= sm[i - 1] && sm[i] > sm[i + 1] && sm[i] - dip >= 3 && i - last >= 5) { nuc++; last = i; dip = Infinity; }
    if (sound[i]) speech++;
  }
  // pause ratio: quiet frames between the first and last sounding frame
  const out = { f0st: q(f0s, 0.5), f0iqr: q(f0s, 0.75) - q(f0s, 0.25), dF: q(dfs, 0.5), alpha: alphas.reduce((x, y) => x + y, 0) / Math.max(1, alphas.length),
    cpp: q(cpps, 0.5), centBark: cents.reduce((x, y) => x + y, 0) / Math.max(1, cents.length), nucRate: speech ? nuc / (speech / FPS) : NaN, pauseRatio: (() => { let a = sound.indexOf(1), b = sound.lastIndexOf(1); return b > a ? 1 - speech / (b - a + 1) : NaN; })(), voicedSec: f0s.length / FPS };
  out.ms = performance.now() - t0; return out;
}
