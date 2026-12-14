// Proposed v15 trait extractor ("lean"): reuses the frames the current analyse() already makes (16 kHz, 1024-pt FFT,
// 20 ms hop: F.mag, F.hz, F.silent) and adds, per voiced frame, LPC formants (autocorrelation = inverse FFT of the
// power spectrum, so no second pass over the samples), CPP and the alpha ratio; syllable nuclei by prominence
// (de Jong & Wempe 2009 style: peaks in 300-2500 Hz band energy, >= 3 dB above the dip before them, voiced).
// Everything in absolute units (st, Hz, dB) - no per-clip percentiles. Pure JS, portable to numpy.
// v15.1 adds pitch- and size-neutral candidates (research/voice-identity/v15/neutral.md), all from the same frames:
//   clarity    hnr (Boersma 1993 autocorrelation HNR, from the power spectrum ÷ the Hann window's autocorrelation),
//              hnrB (the same on the 1.5–5 kHz band), hnrS (harmonic peak / valley, 1.5–5 kHz), h1h2 (uncorrected),
//              h1h2c (H1*–H2*, formant-corrected after Iseli & Alwan 2004 with LPC F1, F2 and their bandwidths),
//              cppNF (CPP with no 30 dB floor, as Hillenbrand), cppB (CPP of the 1–5 kHz band of the dB spectrum)
//   brightness centHz (centroid of the top 30 dB, Hz), centRel = centHz / ΔF, centFmt = centroid − mean of F1–F3 (Bark),
//              ltas (LTAS slope 150 Hz – 5 kHz, dB/oct)
//   formants   F1m…F4m (medians, Hz) - raw values for re-fitting on a real cohort
// v15.2 adds the recording level (as docs/v15-voice.html): levelDb = median RMS level of the voiced frames (dBFS, RMS re
//   full scale = 1, so a full-scale sine is −3 dBFS: the synth's convention), noiseDb = 10th percentile of all frames (dBFS)
import { polyRoots, makeFFT } from '../../../docs/shape/dsp.js';

const SR = 16000, WIN = 1024, HB = 512, BIN = SR / WIN, FPS = 50;
const ifft = makeFFT(WIN);
const re = new Float64Array(WIN), im = new Float64Array(WIN);
const st = hz => 12 * Math.log2(hz / 100);
const bark = f => 26.81 * f / (1960 + f) - 0.53;
const HANN = Float64Array.from({ length: WIN }, (_, i) => 0.5 - 0.5 * Math.cos(2 * Math.PI * i / (WIN - 1)));   // analyse()'s window
const RW = Float64Array.from({ length: 401 }, (_, n) => { let s = 0; for (let i = 0; i < WIN; i++) s += HANN[i] * HANN[(i + n) % WIN]; return s; });   // its circular autocorrelation
// frame energy Σ|X_k|² (k = 1 … 511, Hann window) → RMS level of the frame in dBFS (Parseval; ÷ the window's power)
export const LEVEL_K = 10 * Math.log10(2 / (WIN * HANN.reduce((s, w) => s + w * w, 0)));
const BANDW = Float64Array.from({ length: HB + 1 }, (_, k) => (k * BIN >= 1500 && k * BIN <= 5000 ? 1 : 0));
const med = a => { const s = [...a].filter(Number.isFinite).sort((x, y) => x - y); return s.length ? s[s.length >> 1] : NaN; };
const avg = a => { const s = a.filter(Number.isFinite); return s.length ? s.reduce((x, y) => x + y, 0) / s.length : NaN; };
// autocorrelation HNR from re[] = IFFT(power): normalised r at the period (±15 %, parabolic peak) ÷ the window's
function acHNR(T) {
  const r0 = re[0] / RW[0], lo = Math.max(2, Math.floor(T * 0.85)), hi = Math.min(399, Math.ceil(T * 1.15));
  let bn = lo, bv = -Infinity; for (let n = lo; n <= hi; n++) { const v = re[n] / RW[n]; if (v > bv) { bv = v; bn = n; } }
  const a = re[bn - 1] / RW[bn - 1], c = re[bn + 1] / RW[bn + 1], d = a - 2 * bv + c, pk = d < 0 ? bv - 0.125 * (a - c) ** 2 / d : bv;
  const rr = Math.min(0.999999, Math.max(1e-6, pk / r0)); return 10 * Math.log10(rr / (1 - rr));
}
// CPP of a dB spectrum held in re[0..WIN) (already mirrored): peak 2–16.7 ms above the regression line over 1–20 ms
function cppOf() {
  ifft(re, im);
  const cdb = n => 20 * Math.log10(Math.abs(re[n] / WIN) + 1e-9);
  let sx = 0, sy = 0, sxx = 0, sxy = 0, c = 0; for (let n = 16; n <= 320; n++) { const y = cdb(n); sx += n; sy += y; sxx += n * n; sxy += n * y; c++; }
  const sl = (c * sxy - sx * sy) / (c * sxx - sx * sx), ic = (sy - sl * sx) / c;
  let best = -1e9, bn = 32; for (let n = 32; n <= 267; n++) { const y = cdb(n); if (y > best) { best = y; bn = n; } }
  return best - (sl * bn + ic);
}
// Iseli & Alwan (2004): |H(f)| of one formant resonance (F, B), normalised to 1 at 0 Hz, in dB
const resDb = (f, F, B) => { const r = Math.exp(-Math.PI * B / SR), th = 2 * Math.PI * F / SR, w = 2 * Math.PI * f / SR;
  return 20 * Math.log10((r * r - 2 * r * Math.cos(th) + 1) / Math.sqrt((r * r - 2 * r * Math.cos(th + w) + 1) * (r * r - 2 * r * Math.cos(th - w) + 1))); };
const q = (a, p) => { const s = [...a].sort((x, y) => x - y); return s.length ? s[Math.min(s.length - 1, Math.floor(p * s.length))] : NaN; };

function levinson(r, p) {
  const a = new Float64Array(p + 1); a[0] = 1; let e = r[0];
  for (let i = 1; i <= p; i++) { let k = -r[i]; for (let j = 1; j < i; j++) k -= a[j] * r[i - j]; k /= e;
    const t = a.slice(); for (let j = 1; j < i; j++) a[j] = t[j] + k * t[i - j]; a[i] = k; e *= 1 - k * k; if (e <= 0) break; }
  return a;
}

/** Frame mask of the voiced frames leanTraits() counts (same gate), for cutting prefixes by voiced seconds. */
export function voicedMask(F) {
  const N = F.N, mag = F.mag, lev = new Float32Array(N), v = new Uint8Array(N);
  for (let i = 0; i < N; i++) { let e = 0; for (let k = 1; k < HB; k++) e += mag[i * HB + k] ** 2; lev[i] = 10 * Math.log10(e + 1e-12); }
  const floor = Math.min(q(lev, 0.1), q(lev, 0.95) - 30);
  for (let i = 0; i < N; i++) v[i] = lev[i] > floor + 12 && F.hz[i] > 60 && F.hz[i] < 500 ? 1 : 0;
  return v;
}

export function leanTraits(F) {
  const t0 = performance.now(), N = F.N, mag = F.mag;
  const f0s = [], dfs = [], alphas = [], cpps = [], cents = [], bandDb = new Float32Array(N), voiced = new Uint8Array(N);
  const C = { hnr: [], hnrB: [], hnrS: [], h1h2: [], h1h2c: [], cppNF: [], cpp40: [], cpp50: [], cpp60: [], cppB: [], centHz: [], centFmt: [], centFmt4: [], cfFrame: [], a13c: [], tiltSrc: [], F1: [], F2: [], F3: [], F4: [] }, ltas = new Float64Array(HB + 1);
  // absolute gate (not the tool's per-clip loudness): frame level in dB, noise floor = 10th percentile (at most 30 dB under the loud frames: the tool trims silence), sound = floor + 12 dB; gating only
  const lev = new Float32Array(N);
  for (let i = 0; i < N; i++) { let e = 0; for (let k = 1; k < HB; k++) e += mag[i * HB + k] ** 2; lev[i] = 10 * Math.log10(e + 1e-12); }
  const floor = Math.min(q(lev, 0.1), q(lev, 0.95) - 30), sound = Uint8Array.from(lev, v => v > floor + 12 ? 1 : 0);
  const pre = Float64Array.from({ length: HB + 1 }, (_, k) => 1 + 0.97 * 0.97 - 2 * 0.97 * Math.cos(2 * Math.PI * k / WIN)); // pre-emphasis |1-0.97z^-1|^2
  const levV = [];
  for (let i = 0; i < N; i++) {
    const o = i * HB; let eB = 0, eA = 0, eV = 0, eMax = 0;
    for (let k = 1; k < HB; k++) { const p = mag[o + k] ** 2, f = k * BIN; if (f >= 50 && f < 1000) eB += p; else if (f >= 1000 && f <= 5000) eA += p;
      if (f >= 300 && f <= 2500) eV += p; if (p > eMax) eMax = p; }
    bandDb[i] = 10 * Math.log10(eV + 1e-12);
    const hz = F.hz[i];
    if (!sound[i] || !(hz > 60 && hz < 500)) continue;
    voiced[i] = 1; f0s.push(st(hz)); levV.push(lev[i] + LEVEL_K);
    // brightness: centroid of the bins within 30 dB of the frame's peak (level-free), in Bark
    let fc = 0;
    { let m0 = 0, m1 = 0; for (let k = 2; k < HB; k++) { const p = mag[o + k] ** 2; if (p >= eMax * 1e-3) { const m = mag[o + k]; m0 += m; m1 += m * k * BIN; } }
      fc = m0 > 0 ? m1 / m0 : 0; cents.push(26.81 * fc / (1960 + fc) - 0.53); } alphas.push(10 * Math.log10((eA + 1e-12) / (eB + 1e-12)));
    C.centHz.push(fc);
    for (let k = 1; k < HB; k++) ltas[k] += mag[o + k] ** 2;
    // HNR (full band and 1.5–5 kHz) from the autocorrelation = IFFT of the power spectrum
    for (const bw of [null, BANDW]) {
      for (let k = 0; k <= HB; k++) { const p = (mag[o + Math.min(k, HB - 1)] ** 2) * (bw ? bw[k] : 1); re[k] = p; im[k] = 0; if (k > 0 && k < HB) { re[WIN - k] = p; im[WIN - k] = 0; } }
      ifft(re, im); (bw ? C.hnrB : C.hnr).push(acHNR(SR / hz));
    }
    // harmonic peak / valley (dB), harmonics in 1.5–5 kHz
    { const sp = hz / BIN; let sum = 0, nh = 0;
      for (let h = Math.ceil(1500 / hz); h * hz <= 5000; h++) {
        let pk = 0; for (let k = Math.round((h - 0.25) * sp); k <= Math.round((h + 0.25) * sp); k++) pk = Math.max(pk, mag[o + k] ** 2);
        let vs = 0, vn = 0; for (let k = Math.round((h + 0.4) * sp); k <= Math.round((h + 0.6) * sp); k++) { vs += mag[o + k] ** 2; vn++; }
        if (vn) { sum += 10 * Math.log10((pk + 1e-20) / (vs / vn + 1e-20)); nh++; } }
      if (nh) C.hnrS.push(sum / nh); }
    // H1, H2 (dB, peaks within ±10 % of F0 and 2·F0)
    const pkDb = f => { let m = 0; for (let k = Math.max(1, Math.floor(f * 0.9 / BIN)); k <= Math.min(HB - 1, Math.ceil(f * 1.1 / BIN)); k++) m = Math.max(m, mag[o + k]); return 20 * Math.log10(m + 1e-12); };
    const H1 = pkDb(hz), H2 = pkDb(2 * hz); C.h1h2.push(H1 - H2);
    // CPP with no floor, and CPP of the 1–5 kHz band (dB spectrum of the band, linear trend removed, zero-padded)
    for (let k = 0; k <= HB; k++) { const d = 10 * Math.log10((mag[o + Math.min(k, HB - 1)] ** 2) + 1e-20); re[k] = d; im[k] = 0; if (k > 0 && k < HB) { re[WIN - k] = d; im[WIN - k] = 0; } }
    C.cppNF.push(cppOf());
    { let mx = -1e9; for (let k = 1; k < HB; k++) mx = Math.max(mx, 10 * Math.log10(mag[o + k] ** 2 + 1e-20));
      for (const fl of [40, 50, 60]) { for (let k = 0; k <= HB; k++) { const d = Math.max(mx - fl, 10 * Math.log10((mag[o + Math.min(k, HB - 1)] ** 2) + 1e-20)); re[k] = d; im[k] = 0; if (k > 0 && k < HB) { re[WIN - k] = d; im[WIN - k] = 0; } }
        C['cpp' + fl].push(cppOf()); } }
    { const k1 = Math.round(1000 / BIN), k2 = Math.round(5000 / BIN), L = k2 - k1 + 1; let sx = 0, sy = 0, sxx = 0, sxy = 0;
      const dB = k => 10 * Math.log10(mag[o + k] ** 2 + 1e-20);
      for (let k = k1; k <= k2; k++) { const y = dB(k); sx += k; sy += y; sxx += k * k; sxy += k * y; }
      const sl = (L * sxy - sx * sy) / (L * sxx - sx * sx), ic = (sy - sl * sx) / L;
      re.fill(0); im.fill(0);
      for (let j = 0; j < L; j++) { const k = k1 + j, w = 0.5 - 0.5 * Math.cos(2 * Math.PI * (j + 0.5) / L); re[j] = (dB(k) - sl * k - ic) * w * (WIN / 2) / L; }
      // the band is a WIN/2-bin spectrum stretched over L bins: the quefrency of a harmonic ripple stays at index SR / F0 when the
      // band is read at its native bin spacing, so take a WIN-point FFT of the band laid out at bin spacing (j = bin offset)
      const cr = re.slice(), ci = im.slice(); for (let j = 0; j < WIN; j++) { re[j] = cr[j]; im[j] = ci[j]; }
      ifft(re, im);
      const cdb = n => 20 * Math.log10(Math.hypot(re[n], im[n]) / WIN + 1e-9);
      let qx = 0, qy = 0, qxx = 0, qxy = 0, c = 0; for (let n = 16; n <= 320; n++) { const y = cdb(n); qx += n; qy += y; qxx += n * n; qxy += n * y; c++; }
      const qs = (c * qxy - qx * qy) / (c * qxx - qx * qx), qi = (qy - qs * qx) / c;
      let best = -1e9, bn = 32; for (let n = 32; n <= 267; n++) { const y = cdb(n); if (y > best) { best = y; bn = n; } }
      C.cppB.push(best - (qs * bn + qi)); }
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
    const a = levinson(r, 16), [zr, zi] = polyRoots(Array.from(a)), fm = [], fb = [];
    for (let j = 0; j < zr.length; j++) { if (zi[j] <= 1e-9) continue; const m = Math.hypot(zr[j], zi[j]); if (m >= 1) continue;
      const f = Math.atan2(zi[j], zr[j]) * SR / (2 * Math.PI), bw = -Math.log(m) * SR / Math.PI; if (f > 200 && f < 5000 && bw < 500) { fm.push(f); fb.push([f, bw]); } }
    fm.sort((x, y) => x - y); fb.sort((x, y) => x[0] - y[0]);
    if (fm.length >= 4) dfs.push((fm[3] - fm[0]) / 3);
    for (let j = 0; j < 4; j++) if (fm.length > j) C['F' + (j + 1)].push(fm[j]);
    if (fm.length >= 3) { const cf = bark(fc) - (bark(fm[0]) + bark(fm[1]) + bark(fm[2])) / 3; C.centFmt.push(cf); C.cfFrame.push([i, cf]); }
    if (fm.length >= 4) C.centFmt4.push(bark(fc) - (bark(fm[0]) + bark(fm[1]) + bark(fm[2]) + bark(fm[3])) / 4);
    // source tilt: harmonics nearest F1 and F3, each corrected for the F1–F4 resonances (Iseli & Alwan; Hanson 1997 A1*, A3*)
    if (fb.length >= 4 && fb[0][0] > hz * 1.2) { const B = j => Math.min(400, Math.max(40, fb[j][1])), G = f => { let g = 0; for (let j = 0; j < 4; j++) g += resDb(f, fb[j][0], B(j)); return g; };
      const at = F => { const h = Math.max(1, Math.round(F / hz)); let m = 0, mk = 1; for (let k = Math.max(1, Math.round((h - 0.3) * hz / BIN)); k <= Math.min(HB - 1, Math.round((h + 0.3) * hz / BIN)); k++) if (mag[o + k] > m) { m = mag[o + k]; mk = k; } return [mk * BIN, 20 * Math.log10(m + 1e-12)]; };
      const [f1, a1] = at(fb[0][0]), [f3, a3] = at(fb[2][0]); if (f3 > f1 * 1.5) { const s1 = a1 - G(f1), s3 = a3 - G(f3); C.a13c.push(s3 - s1); C.tiltSrc.push((s3 - s1) / Math.log2(f3 / f1)); } }
    if (fb.length >= 2) { const B = j => Math.min(400, Math.max(40, fb[j][1])), cor = f => resDb(f, fb[0][0], B(0)) + resDb(f, fb[1][0], B(1));
      C.h1h2c.push((H1 - cor(hz)) - (H2 - cor(2 * hz))); }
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
  // candidates (medians over voiced frames; LTAS slope from the summed power spectrum)
  for (const k of ['hnr', 'hnrB', 'hnrS', 'h1h2', 'h1h2c', 'cppNF', 'cpp40', 'cpp50', 'cpp60', 'cppB', 'centFmt', 'centFmt4', 'a13c', 'tiltSrc']) out[k] = med(C[k]);
  out.centFmtMean = avg(C.centFmt);
  { // nucleus frames only: band energy within 6 dB of the loudest frame within ±5 frames (steady vowel parts)
    const nk = C.cfFrame.filter(([i]) => { let m = -1e9; for (let j = Math.max(0, i - 5); j <= Math.min(N - 1, i + 5); j++) m = Math.max(m, bandDb[j]); return bandDb[i] >= m - 6; }).map(x => x[1]);
    out.centFmtNuc = med(nk);
    const sv = C.cfFrame.map(x => x[1]).sort((a, b) => a - b), lo = Math.floor(sv.length * 0.1), hi = Math.ceil(sv.length * 0.9);
    out.centFmtTrim = avg(sv.slice(lo, hi));
    let ws = 0, wv = 0; for (const [i, v] of C.cfFrame) { const w = 10 ** (bandDb[i] / 10); ws += w; wv += w * v; } out.centFmtW = wv / ws;
    let ws2 = 0, wv2 = 0; for (const [i, v] of C.cfFrame) { const w = 10 ** (bandDb[i] / 20); ws2 += w; wv2 += w * v; } out.centFmtW2 = wv2 / ws2; }
  out.levelDb = q(levV, 0.5); out.noiseDb = q(lev, 0.1) + LEVEL_K;
  out.centHz = avg(C.centHz); out.centRel = out.centHz / out.dF;
  for (let j = 1; j <= 4; j++) out['F' + j + 'm'] = med(C['F' + j]);
  { let sx = 0, sy = 0, sxx = 0, sxy = 0, c = 0; for (let k = Math.ceil(150 / BIN); k <= Math.floor(5000 / BIN); k++) { const x = Math.log2(k * BIN), y = 10 * Math.log10(ltas[k] + 1e-20); sx += x; sy += y; sxx += x * x; sxy += x * y; c++; }
    out.ltas = (c * sxy - sx * sy) / (c * sxx - sx * sx); }
  // size-scaled: the same band × ΔF / 1000 Hz (a tract scaled by s moves every formant by s, so the band follows it)
  { const s = Number.isFinite(out.dF) ? out.dF / 1000 : 1; let sx = 0, sy = 0, sxx = 0, sxy = 0, c = 0;
    for (let k = Math.ceil(150 * s / BIN); k <= Math.min(HB - 1, Math.floor(5000 * s / BIN)); k++) { const x = Math.log2(k * BIN), y = 10 * Math.log10(ltas[k] + 1e-20); sx += x; sy += y; sxx += x * x; sxy += x * y; c++; }
    out.ltasRel = (c * sxy - sx * sy) / (c * sxx - sx * sx);
    let lo = 0, hi = 0; for (let k = 1; k < HB; k++) { const f = k * BIN / s; if (f >= 50 && f < 1000) lo += ltas[k]; else if (f >= 1000 && f <= 5000) hi += ltas[k]; }
    out.alphaRel = 10 * Math.log10((hi + 1e-20) / (lo + 1e-20));
    out.centFmtT = bark(out.centHz) - (bark(out.F1m) + bark(out.F2m) + bark(out.F3m)) / 3; }
  out.ms = performance.now() - t0; return out;
}
