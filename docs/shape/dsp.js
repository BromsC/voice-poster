// Voice Shape analysis core. Pure ES module: no DOM, no Web Audio, no random numbers.
// The same code runs in the browser (live mic and files) and in Node (tools/shape/*.test.mjs).
// Spec: tools/shape/SPEC.md sections 1-2.
//
//   const an = createAnalyser({ floor })      // floor in dBFS (file: fileFloor(levels)); null = live (median of 0.5 s)
//   const feat = analyseFrame(frame, an)      // frame: the newest 2048 samples at 48 kHz, called every 480 samples
//   const fp = createFingerprint({ halfLife }); fp.add(feat); fp.estimate()
//
// Frame k holds samples [(k + 1) * HOP - FRAME, (k + 1) * HOP), zero before the start, in live and file mode alike.

import { CONFIG, bark, clamp01 } from './config.js';

const C = CONFIG;
const N = C.FRAME, NB = N / 2 + 1, SR = C.SR, BIN = SR / N;
const LN10 = Math.LN10;

// ------------------------------------------------------------------------------------------------ FFT (radix 2)
export function makeFFT(n) {
  const lv = Math.round(Math.log2(n));
  const cs = new Float64Array(n / 2), sn = new Float64Array(n / 2), rev = new Uint32Array(n);
  for (let i = 0; i < n / 2; i++) { cs[i] = Math.cos(2 * Math.PI * i / n); sn[i] = Math.sin(2 * Math.PI * i / n); }
  for (let i = 0; i < n; i++) { let r = 0; for (let b = 0; b < lv; b++) r |= ((i >> b) & 1) << (lv - 1 - b); rev[i] = r; }
  return function fft(re, im) {           // in place, forward (e^-i)
    for (let i = 0; i < n; i++) { const j = rev[i]; if (j > i) { let t = re[i]; re[i] = re[j]; re[j] = t; t = im[i]; im[i] = im[j]; im[j] = t; } }
    for (let size = 2; size <= n; size <<= 1) {
      const half = size >> 1, step = n / size;
      for (let i = 0; i < n; i += size) {
        for (let j = 0, k = 0; j < half; j++, k += step) {
          const a = i + j, l = a + half, c = cs[k], s = sn[k];
          const tr = re[l] * c + im[l] * s, ti = im[l] * c - re[l] * s;
          re[l] = re[a] - tr; im[l] = im[a] - ti; re[a] += tr; im[a] += ti;
        }
      }
    }
  };
}

// ------------------------------------------------------------------------------------------------ fixed tables
const fft = makeFFT(N);
const CPP_M = Math.round(C.CPP_FMAX / (SR / N)), fftCPP = makeFFT(2 * CPP_M);   // CPP band 0-12 kHz = 512 bins
const HANN = new Float64Array(N);
for (let i = 0; i < N; i++) HANN[i] = 0.5 - 0.5 * Math.cos(2 * Math.PI * i / N);
let _w2 = 0; for (let i = 0; i < N; i++) _w2 += HANN[i] * HANN[i];
const PSCALE = 2 / (N * _w2);             // one-sided power -> mean square (a full-scale sine sums to 0.5)
const kOf = f => Math.round(f / BIN);
const K50 = kOf(50), K500 = kOf(500), K1K = kOf(1000), K3K = kOf(3000), K5K = kOf(5000), K8K = kOf(8000), K12K = kOf(12000);

// windowed-sinc low-pass (Blackman), 63 taps, unity DC gain
function lowpass(fc, taps = 63) {
  const h = new Float64Array(taps), m = (taps - 1) / 2; let s = 0;
  for (let i = 0; i < taps; i++) {
    const x = i - m, w = 0.42 - 0.5 * Math.cos(2 * Math.PI * i / (taps - 1)) + 0.08 * Math.cos(4 * Math.PI * i / (taps - 1));
    h[i] = (x === 0 ? 2 * fc / SR : Math.sin(2 * Math.PI * fc / SR * x) / (Math.PI * x)) * w; s += h[i];
  }
  for (let i = 0; i < taps; i++) h[i] /= s;
  return h;
}
const FIR16 = lowpass(7000), FIR12 = lowpass(5200), FIRM = 31;
const D16 = SR / C.YIN_SR, D12 = SR / C.LPC_SR;
const N16 = Math.floor((N - 1 - 2 * FIRM) / D16) + 1, N12 = Math.floor((N - 1 - 2 * FIRM) / D12) + 1;
function decimate(x, h, d, out) {
  for (let j = 0; j < out.length; j++) {
    const c = FIRM + d * j; let s = 0;
    for (let t = 0; t < h.length; t++) s += h[t] * x[c - FIRM + t];
    out[j] = s;
  }
  return out;
}

// mel filterbank (26 triangles, 50-8000 Hz) on the power spectrum
const mel = f => 2595 * Math.log10(1 + f / 700), imel = m => 700 * (10 ** (m / 2595) - 1);
const MEL = [];
{
  const m0 = mel(C.MEL_LO), m1 = mel(C.MEL_HI), pts = [];
  for (let i = 0; i < C.MEL_BANDS + 2; i++) pts.push(imel(m0 + (m1 - m0) * i / (C.MEL_BANDS + 1)));
  for (let b = 0; b < C.MEL_BANDS; b++) {
    const lo = pts[b], mid = pts[b + 1], hi = pts[b + 2], ks = [], ws = [];
    for (let k = Math.floor(lo / BIN); k <= Math.ceil(hi / BIN); k++) {
      const f = k * BIN, w = f <= lo || f >= hi ? 0 : f <= mid ? (f - lo) / (mid - lo) : (hi - f) / (hi - mid);
      if (w > 0) { ks.push(k); ws.push(w); }
    }
    MEL.push({ ks, ws });
  }
}
const DCT = [];  // orthonormal DCT-II rows 1..4
for (let n = 1; n <= 4; n++) {
  const row = new Float64Array(C.MEL_BANDS);
  for (let m = 0; m < C.MEL_BANDS; m++) row[m] = Math.sqrt(2 / C.MEL_BANDS) * Math.cos(Math.PI * n * (m + 0.5) / C.MEL_BANDS);
  DCT.push(row);
}
// LPC analysis window (Hamming) on the 12 kHz copy
const LW = Math.min(N12 - 1, Math.round(C.LPC_WIN_S * C.LPC_SR)), LOFF = (N12 - 1 - LW) >> 1;
const HAMM12 = new Float64Array(LW);
for (let i = 0; i < LW; i++) HAMM12[i] = 0.54 - 0.46 * Math.cos(2 * Math.PI * i / (LW - 1));

// ------------------------------------------------------------------------------------------------ helpers
export const db = p => (p > 1e-12 ? 10 * Math.log10(p) : -120);
export const hzToSt = f => 12 * Math.log2(f / 100);
export const stToHz = s => 100 * 2 ** (s / 12);
function median(a) {
  const s = Float64Array.from(a).sort(), n = s.length;
  return n ? (n & 1 ? s[(n - 1) >> 1] : 0.5 * (s[n / 2 - 1] + s[n / 2])) : NaN;
}
export function percentile(a, p) {
  const s = Float64Array.from(a).sort(), n = s.length;
  if (!n) return NaN;
  const r = (p / 100) * (n - 1), i = Math.floor(r), f = r - i;
  return i + 1 < n ? s[i] * (1 - f) + s[i + 1] * f : s[i];
}

/** Level of one frame (dBFS RMS of the central 20 ms). */
export function frameLevel(frame) {
  const a = (N - C.LEVEL_WIN) >> 1; let s = 0;
  for (let i = a; i < a + C.LEVEL_WIN; i++) s += frame[i] * frame[i];
  return db(s / C.LEVEL_WIN);
}

/** Copy frame k of a mono signal into buf (zeros before the start). */
export function frameAt(x, k, buf) {
  const end = (k + 1) * C.HOP, start = end - N;
  for (let i = 0; i < N; i++) { const j = start + i; buf[i] = j >= 0 && j < x.length ? x[j] : 0; }
  return buf;
}
export const frameCount = n => Math.floor(n / C.HOP);

/** File-mode noise floor: 10th percentile of all frame levels (gating only, never scaling). */
export function fileFloor(x) {
  const n = frameCount(x.length), buf = new Float64Array(N), lv = new Float64Array(n);
  for (let k = 0; k < n; k++) lv[k] = frameLevel(frameAt(x, k, buf));
  return Math.max(C.FLOOR_MIN, percentile(lv, C.FLOOR_PCT));
}

// ------------------------------------------------------------------------------------------------ YIN (16 kHz)
function yin(x, st) {
  const tmin = Math.floor(C.YIN_SR / C.F0_MAX), tmax = Math.ceil(C.YIN_SR / C.F0_MIN) + 1;
  const W = x.length - tmax, d = st.yd, dp = st.ydp;
  let e0 = 0; for (let j = 0; j < W; j++) e0 += x[j] * x[j];
  if (e0 < 1e-10 * W) return { f0: 0, conf: 0, tau: 0 };
  d[0] = 0; dp[0] = 1; let cum = 0;
  for (let t = 1; t <= tmax; t++) {
    let s = 0;
    for (let j = 0; j < W; j++) { const v = x[j] - x[j + t]; s += v * v; }
    d[t] = s; cum += s; dp[t] = cum > 0 ? s * t / cum : 1;
  }
  let t = -1;
  for (let i = tmin; i < tmax; i++) if (dp[i] < C.YIN_THRESH) { t = i; while (t + 1 < tmax && dp[t + 1] < dp[t]) t++; break; }
  if (t < 0) { t = tmin; for (let i = tmin + 1; i < tmax; i++) if (dp[i] < dp[t]) t = i; }
  // sub-multiple check: a dip at t/m nearly as deep as the one at t is the real period (jitter / breath noise
  // make d'(T) miss the absolute threshold while d'(2T) passes, which gives octave-low errors)
  for (let m = 4; m >= 2; m--) {
    const alt = yinNear(st, t / m);
    if (alt && alt.tau >= tmin && st.ydp[alt.tau] < st.ydp[t] + C.YIN_SUB) return alt;
  }
  return interpYin(dp, t, tmax);
}
function interpYin(dp, t, tmax) {
  let tau = t;
  if (t > 0 && t < tmax) {
    const a = dp[t - 1], b = dp[t], c = dp[t + 1], den = a - 2 * b + c;
    if (den > 0) tau = t + Math.max(-1, Math.min(1, 0.5 * (a - c) / den));
  }
  return { f0: C.YIN_SR / tau, conf: clamp01(1 - dp[t]), tau: t };
}
// local minimum of d' within +-6% of lag `target`
function yinNear(st, target) {
  const tmin = Math.floor(C.YIN_SR / C.F0_MAX), tmax = Math.ceil(C.YIN_SR / C.F0_MIN) + 1, dp = st.ydp;
  const lo = Math.max(tmin, Math.floor(target * 0.94)), hi = Math.min(tmax - 1, Math.ceil(target * 1.06));
  if (lo > hi) return null;
  let t = lo; for (let i = lo + 1; i <= hi; i++) if (dp[i] < dp[t]) t = i;
  return interpYin(dp, t, tmax);
}

// ------------------------------------------------------------------------------------------------ LPC formants (12 kHz)
function lpc(x, p, a) {               // autocorrelation + Levinson-Durbin; a[0] = 1
  const r = new Float64Array(p + 1);
  for (let k = 0; k <= p; k++) { let s = 0; for (let i = k; i < x.length; i++) s += x[i] * x[i - k]; r[k] = s; }
  if (r[0] <= 1e-12) return false;
  r[0] *= 1 + 1e-6;
  a.fill(0); a[0] = 1; let err = r[0];
  const tmp = new Float64Array(p + 1);
  for (let i = 1; i <= p; i++) {
    let acc = r[i]; for (let j = 1; j < i; j++) acc += a[j] * r[i - j];
    const k = -acc / err;
    tmp.set(a);
    for (let j = 1; j < i; j++) a[j] = tmp[j] + k * tmp[i - j];
    a[i] = k; err *= 1 - k * k;
    if (err <= 0) return false;
  }
  return true;
}
/** Roots of z^n + c[1] z^(n-1) + ... + c[n] (Aberth-Ehrlich, fixed start points). Returns [re[], im[]]. */
export function polyRoots(c) {
  const n = c.length - 1, zr = new Float64Array(n), zi = new Float64Array(n);
  let rad = 0; for (let i = 1; i <= n; i++) rad = Math.max(rad, Math.abs(c[i]) ** (1 / i));
  rad = Math.min(Math.max(rad, 0.5), 2);
  for (let k = 0; k < n; k++) { const a = 2 * Math.PI * k / n + 0.4; zr[k] = rad * Math.cos(a); zi[k] = rad * Math.sin(a); }
  for (let it = 0; it < 200; it++) {
    let moved = 0;
    for (let k = 0; k < n; k++) {
      let pr = 1, pi = 0, dr = 0, di = 0; const xr = zr[k], xi = zi[k];
      for (let i = 1; i <= n; i++) {        // Horner: d = d*z + p, p = p*z + c
        const ndr = dr * xr - di * xi + pr, ndi = dr * xi + di * xr + pi;
        dr = ndr; di = ndi;
        const npr = pr * xr - pi * xi + c[i], npi = pr * xi + pi * xr;
        pr = npr; pi = npi;
      }
      const dd = dr * dr + di * di; if (dd === 0) continue;
      const qr = (pr * dr + pi * di) / dd, qi = (pi * dr - pr * di) / dd;   // p / p'
      let sr = 0, si = 0;
      for (let j = 0; j < n; j++) if (j !== k) {
        const ur = xr - zr[j], ui = xi - zi[j], uu = ur * ur + ui * ui || 1e-30;
        sr += ur / uu; si -= ui / uu;
      }
      const br = 1 - (qr * sr - qi * si), bi = -(qr * si + qi * sr), bb = br * br + bi * bi || 1e-30;
      const wr = (qr * br + qi * bi) / bb, wi = (qi * br - qr * bi) / bb;
      zr[k] -= wr; zi[k] -= wi;
      moved = Math.max(moved, Math.abs(wr) + Math.abs(wi));
    }
    if (moved < 1e-12) break;
  }
  return [zr, zi];
}
function formants(x12, st) {
  const y = st.lpcBuf, n = y.length;
  for (let i = 0; i < n; i++) y[i] = (x12[LOFF + i + 1] - C.PREEMPH * x12[LOFF + i]) * HAMM12[i];
  if (!lpc(y, C.LPC_ORDER, st.lpcA)) return null;
  const [zr, zi] = polyRoots(st.lpcA), out = [];
  for (let i = 0; i < zr.length; i++) {
    if (zi[i] <= 1e-9) continue;
    const mag = Math.hypot(zr[i], zi[i]); if (mag >= 1) continue;
    const f = Math.atan2(zi[i], zr[i]) * C.LPC_SR / (2 * Math.PI), bw = -Math.log(mag) * C.LPC_SR / Math.PI;
    if (f > C.FORMANT_MIN && f < C.LPC_SR / 2 - 100 && bw < C.BW_MAX) out.push(f);
  }
  out.sort((a, b) => a - b);
  return out;
}

// ------------------------------------------------------------------------------------------------ analyser
export function createAnalyser({ floor = null } = {}) {
  return {
    k: -1, floor: floor == null ? null : Math.max(C.FLOOR_MIN, floor), liveLevels: floor == null ? [] : null,
    re: new Float64Array(N), im: new Float64Array(N), P: new Float64Array(NB), cr: new Float64Array(2 * CPP_M), ci: new Float64Array(2 * CPP_M),
    logs: [new Float64Array(NB), new Float64Array(NB), new Float64Array(NB)],   // log spectra, ring of FLUX_LAG + 1
    x16: new Float64Array(N16), x12: new Float64Array(N12), lpcBuf: new Float64Array(LW), lpcA: new Float64Array(C.LPC_ORDER + 1),
    yd: new Float64Array(400), ydp: new Float64Array(400),
    guard: [], guardMiss: 0,  // recent voiced semitones (octave guard)
    vRun: 0, uRun: 0, voiced: false,
    hist: [],                 // last frames: {k, L, sf, flat, cent, voicedRaw}
    lastOnset: -1e9, onsetInfo: null,
    closRun: 0, closure: null, vadHold: 0,
  };
}

/** Analyse one 2048-sample frame. Returns the features of this frame; onsets are decided ONSET_AHEAD frames late. */
export function analyseFrame(frame, st) {
  const k = ++st.k, out = { k, t: (k + 1) * C.HOP / SR };
  // ---- level + noise floor
  const L = frameLevel(frame); out.L = L;
  if (st.floor == null) {
    st.liveLevels.push(L);
    if (st.liveLevels.length >= Math.round(C.FLOOR_LIVE_S * SR / C.HOP)) { st.floor = Math.max(C.FLOOR_MIN, median(st.liveLevels)); st.liveLevels = null; }
  }
  const floor = st.floor, gated = floor != null;
  out.floor = floor;
  // ---- spectrum
  const re = st.re, im = st.im, P = st.P;
  for (let i = 0; i < N; i++) { re[i] = frame[i] * HANN[i]; im[i] = 0; }
  fft(re, im);
  for (let i = 0; i < NB; i++) P[i] = (re[i] * re[i] + im[i] * im[i]) * PSCALE;
  // band energies, centroid
  let eTot = 0, e500 = 0, e1k = 0, e3k = 0, eA = 0, eB = 0, mag = 0, magF = 0, lsum = 0, pMax = 0;
  for (let i = K50; i <= K12K; i++) {
    const p = P[i]; eTot += p; lsum += Math.log(p + 1e-14); if (p > pMax) pMax = p;
    if (i >= K500) e500 += p; if (i >= K1K) e1k += p; if (i >= K3K) e3k += p;
    if (i < K1K) eB += p; else if (i <= K5K) eA += p;
    const m = Math.sqrt(p); mag += m; magF += m * i * BIN;
  }
  out.cent = mag > 0 ? magF / mag : 0;       // Hz, every bin (sound classes: a fricative is noise)
  // fingerprint centroid, MFCC and CPP only see the top SPEC_RANGE_DB of each frame's spectrum: bins further down are
  // clamped (or left out), so room noise under that range doesn't change them and they don't depend on the level
  const rng = 10 ** (-C.SPEC_RANGE_DB / 10), pThr = pMax * rng;
  { let m0 = 0, m1 = 0; for (let i = K50; i <= K12K; i++) if (P[i] >= pThr) { const m = Math.sqrt(P[i]); m0 += m; m1 += m * i * BIN; }
    out.centBark = bark(m0 > 0 ? m1 / m0 : out.cent); }
  out.hf500 = eTot > 0 ? e500 / eTot : 0;
  out.hf1k = eTot > 0 ? e1k / eTot : 0;
  out.hf3k = eTot > 0 ? e3k / eTot : 0;
  out.alpha = db(eA) - db(eB);
  // flatness (Wiener entropy): geometric / arithmetic mean of the power spectrum, 50 Hz - 12 kHz
  { const nn = K12K - K50 + 1, am = (eTot + 1e-14 * nn) / nn; out.flat = Math.exp(lsum / nn) / am; }
  // MFCC c1..c4
  const lm = st.lm || (st.lm = new Float64Array(C.MEL_BANDS));
  let lmMax = -Infinity;
  for (let b = 0; b < C.MEL_BANDS; b++) { let s = 0; const f = MEL[b]; for (let j = 0; j < f.ks.length; j++) s += P[f.ks[j]] * f.ws[j]; lm[b] = Math.log(s + 1e-30); if (lm[b] > lmMax) lmMax = lm[b]; }
  { const lo = lmMax - C.SPEC_RANGE_DB * Math.LN10 / 10; for (let b = 0; b < C.MEL_BANDS; b++) if (lm[b] < lo) lm[b] = lo; }
  out.mfcc = DCT.map(row => { let s = 0; for (let m = 0; m < C.MEL_BANDS; m++) s += row[m] * lm[m]; return s; });
  // spectral flux (log magnitude, SuperFlux max filter on the frame FLUX_LAG back). Bins are clamped at the
  // noise floor (+3 dB, spread over the bins): gating, so room noise and digital silence give no flux.
  const cur = st.logs[(k) % st.logs.length], prev = st.logs[(k + 1) % st.logs.length];
  const pfl = 10 ** (((floor ?? C.FLOOR_DEFAULT) + C.FLUX_FLOOR_DB) / 10) / (NB - 1);
  for (let i = 0; i < NB; i++) cur[i] = 10 * Math.log10(P[i] > pfl ? P[i] : pfl);
  let sf = 0;
  if (k >= C.FLUX_LAG) {
    for (let i = K50; i <= K12K; i++) {
      const pm = Math.max(prev[i - 1], prev[i], prev[i + 1]), dlt = cur[i] - pm;
      if (dlt > 0) sf += dlt;
    }
    sf /= K12K - K50 + 1;
  }
  out.sf = sf;
  // CPP: cepstrum of the dB spectrum 0-12 kHz (even extension, 1024 points), peak in 2-16.7 ms above a regression
  // line over 1-20 ms. Band-limited so the device's anti-alias roll-off above ~20 kHz doesn't change the value.
  {
    const M = CPP_M, L2 = 2 * M, cr = st.cr, ci = st.ci, QS = L2 * SR / N;   // quefrency bins per second
    let dMax = -Infinity;
    for (let i = 0; i <= M; i++) { cr[i] = 10 * Math.log10(P[i] + 1e-30); ci[i] = 0; if (cr[i] > dMax) dMax = cr[i]; }
    for (let i = 0; i <= M; i++) if (cr[i] < dMax - C.SPEC_RANGE_DB) cr[i] = dMax - C.SPEC_RANGE_DB;
    for (let i = M + 1; i < L2; i++) { cr[i] = cr[L2 - i]; ci[i] = 0; }
    fftCPP(cr, ci);
    const q0 = Math.round(C.CPP_FIT[0] * QS), q1 = Math.round(C.CPP_FIT[1] * QS);
    let sx = 0, sy = 0, sxx = 0, sxy = 0, n = 0;
    const cdb = q => 20 * Math.log10(Math.abs(cr[q] / L2) + 1e-9);
    for (let q = q0; q <= q1; q++) { const y = cdb(q); sx += q; sy += y; sxx += q * q; sxy += q * y; n++; }
    const slope = (n * sxy - sx * sy) / (n * sxx - sx * sx), icpt = (sy - slope * sx) / n;
    const p0 = Math.round(C.CPP_Q[0] * QS), p1 = Math.round(C.CPP_Q[1] * QS);
    let best = p0, bv = -1e9;
    for (let q = p0; q <= p1; q++) { const y = cdb(q); if (y > bv) { bv = y; best = q; } }
    out.cpp = bv - (slope * best + icpt);
  }
  // ---- pitch (YIN on 16 kHz) + octave guard
  const x16 = decimate(frame, FIR16, D16, st.x16);
  let py = yin(x16, st);
  if (py.conf > C.CONF_MIN && st.guard.length >= 20) {
    // octave guard: a jump of more than GUARD_ST from the running median is re-read at 2x / 0.5x the lag; if that
    // fails the frame is rejected. GUARD_RESET consecutive rejections mean a new voice: the median re-learns.
    const med = median(st.guard), s = hzToSt(py.f0);
    if (Math.abs(s - med) > C.GUARD_ST) {
      const alt = yinNear(st, s > med ? py.tau * 2 : py.tau / 2);
      if (alt && alt.conf > C.CONF_MIN && Math.abs(hzToSt(alt.f0) - med) <= C.GUARD_ST) { py = alt; st.guardMiss = 0; }
      else if (++st.guardMiss >= C.GUARD_RESET) { st.guard = []; st.guardMiss = 0; }
      else py = { f0: py.f0, conf: 0, tau: py.tau };
    } else st.guardMiss = 0;
  }
  const inRange = py.f0 >= C.F0_MIN * 0.97 && py.f0 <= C.F0_MAX * 1.03;
  out.f0 = py.conf > 0 ? py.f0 : 0;
  out.conf = inRange ? py.conf : 0;
  const vRaw = gated && out.conf > C.CONF_MIN && L > floor + C.VOICED_DB;
  out.voicedRaw = vRaw;
  if (vRaw) { st.vRun++; st.uRun = 0; st.lastF0 = out.f0; } else { st.uRun++; st.vRun = 0; }
  if (!st.voiced && st.vRun >= C.HYST) st.voiced = true;
  else if (st.voiced && st.uRun >= C.HYST) st.voiced = false;
  out.voiced = st.voiced;
  if (out.voiced && !vRaw) out.f0 = st.lastF0;     // hysteresis hold: keep the last confident pitch
  out.st = out.f0 > 0 ? hzToSt(out.f0) : 0;
  if (vRaw) { st.guard.push(out.st); if (st.guard.length > C.GUARD_N) st.guard.shift(); }
  // ---- formants (voiced frames only)
  out.F = [null, null, null, null];
  if (out.voiced) {
    const fm = formants(decimate(frame, FIR12, D12, st.x12), st);
    if (fm) for (let i = 0; i < 4 && i < fm.length; i++) out.F[i] = fm[i];
  }
  // ---- VAD (syllable-rate denominator): L > floor + 10 dB, held 200 ms
  const active = gated && L > floor + C.ONSET_DB;
  if (active) st.vadHold = C.VAD_HOLD; else if (st.vadHold > 0) st.vadHold--;
  out.vad = active || st.vadHold > 0;
  // ---- closures (plosives)
  const near = gated && L < floor + C.CLOSURE_DB;
  if (near) st.closRun++;
  else { if (st.closRun > 0) st.closure = { end: k, len: st.closRun }; st.closRun = 0; }
  // ---- onsets: frame j = k - ONSET_AHEAD
  st.hist.push({ k, L, sf, flat: out.flat, cent: out.cent, voicedRaw: vRaw });
  const HN = C.ONSET_PAST + C.ONSET_AHEAD + 1;
  if (st.hist.length > HN) st.hist.shift();
  out.onset = null;
  const jIdx = st.hist.length - 1 - C.ONSET_AHEAD;
  if (gated && jIdx >= 0) {
    const h = st.hist[jIdx], j = h.k;
    const thr = median(st.hist.map(r => r.sf)) + C.ONSET_DELTA;
    let isMax = h.sf > thr && h.L > floor + C.ONSET_DB && j - st.lastOnset >= C.ONSET_GAP;
    for (let i = Math.max(0, jIdx - C.ONSET_AHEAD); isMax && i < st.hist.length; i++) {
      if (i < jIdx && st.hist[i].sf >= h.sf) isMax = false;
      if (i > jIdx && st.hist[i].sf > h.sf) isMax = false;
    }
    if (isMax) {
      st.lastOnset = j;
      const cl = st.closure;
      const plosive = !!cl && cl.len >= C.CLOSURE_MIN && cl.len <= C.CLOSURE_MAX && j - cl.end >= -2 && j - cl.end <= C.PLOSIVE_WIN;
      const burst = h.flat > C.BURST_FLAT;
      const vot = st.hist.slice(jIdx, jIdx + 3).some(r => r.voicedRaw);
      st.onsetInfo = { frame: j, prom: Math.min(C.PROM_MAX, h.sf - thr), plosive, burst, burstCent: h.cent, voicedPlosive: vot };
      out.onset = st.onsetInfo;
    }
  }
  // ---- sound class of this frame
  const oi = st.onsetInfo;
  let cls = 'silence', info = null;
  if (gated) {
    if (oi && oi.plosive && k - oi.frame <= C.PLOSIVE_WIN) { cls = 'plosive'; info = oi; }
    else if (!out.voiced && out.flat > C.FLAT_MIN && L > floor + C.ONSET_DB) cls = 'vlfric';
    else if (out.voiced && out.hf3k > C.VFRIC_HF) cls = 'vdfric';
    else if (out.voiced && out.cent < C.NASAL_CENT && out.hf1k < C.NASAL_HF1K && out.hf500 < C.NASAL_HF500) cls = 'nasal';
    else if (out.voiced && out.F[0] && out.F[1]) cls = 'vowel';
    else if (out.voiced || L > floor + C.ONSET_DB) cls = 'other';
  }
  out.cls = cls; out.clsInfo = info;
  return out;
}

/** Whole signal through the same per-frame path (tests, calibration, file pre-analysis without a progress bar). */
export function analyseSignal(x, { floor } = {}) {
  const fl = floor === undefined ? fileFloor(x) : floor;
  const st = createAnalyser({ floor: fl }), buf = new Float64Array(N), n = frameCount(x.length), frames = new Array(n);
  for (let k = 0; k < n; k++) frames[k] = analyseFrame(frameAt(x, k, buf), st);
  return { frames, floor: st.floor };
}

// ------------------------------------------------------------------------------------------------ fingerprint (section 2)
const ST_LO = hzToSt(C.BOUNDS.f0[0]), ST_HI = hzToSt(C.BOUNDS.f0[1]), ST_BIN = 0.25;
const ST_NB = Math.ceil((ST_HI - ST_LO) / ST_BIN);
const DF_LO = 400, DF_BIN = 5, DF_NB = 320;
export const FP_KEYS = ['f0', 'f0iqr', 'dF', 'tilt', 'cpp', 'mfcc1', 'mfcc2', 'mfcc3', 'mfcc4', 'cent', 'rate'];

function histQuantile(h, lo, bin, q) {
  let tot = 0; for (let i = 0; i < h.length; i++) tot += h[i];
  if (tot <= 0) return NaN;
  const target = q * tot; let acc = 0;
  for (let i = 0; i < h.length; i++) {
    if (acc + h[i] >= target && h[i] > 0) return lo + bin * (i + (target - acc) / h[i]);
    acc += h[i];
  }
  return lo + bin * h.length;
}
export const absU = (x, [lo, hi]) => clamp01((x - lo) / (hi - lo));
export const cohortU = (x, { mu, sigma }) => 0.5 * (1 + Math.tanh((x - mu) / sigma / 2));

/** Running voice fingerprint. halfLife (s of contributing speech) > 0 forgets exponentially (live mode). */
export function createFingerprint({ halfLife = 0 } = {}) {
  const d = halfLife > 0 ? 0.5 ** (1 / (halfLife / C.DT)) : 1;
  const fp = {
    d, stH: new Float64Array(ST_NB), dfH: new Float64Array(DF_NB),
    w: {}, mean: {}, m2: {}, nV: 0, nDF: 0, vadW: 0, onW: 0, voicedFrames: 0, frozen: false,
  };
  for (const key of ['tilt', 'cpp', 'mfcc1', 'mfcc2', 'mfcc3', 'mfcc4', 'cent']) { fp.w[key] = 0; fp.mean[key] = 0; fp.m2[key] = 0; }
  return fp;
}
function ew(fp, key, x) {             // exponentially weighted Welford
  const W = fp.w[key] = fp.d * fp.w[key] + 1, dl = x - fp.mean[key];
  fp.mean[key] += dl / W;
  fp.m2[key] = fp.d * fp.m2[key] + dl * (x - fp.mean[key]);
}
export function fpAdd(fp, f) {
  if (fp.frozen) return;
  if (f.voiced) {
    fp.voicedFrames++;
    fp.nV = fp.d * fp.nV + 1;
    if (fp.d < 1) for (let i = 0; i < ST_NB; i++) fp.stH[i] *= fp.d;
    const b = Math.floor((f.st - ST_LO) / ST_BIN);
    fp.stH[b < 0 ? 0 : b >= ST_NB ? ST_NB - 1 : b] += 1;
    ew(fp, 'tilt', f.alpha); ew(fp, 'cpp', f.cpp); ew(fp, 'cent', f.centBark);
    for (let i = 0; i < 4; i++) ew(fp, 'mfcc' + (i + 1), f.mfcc[i]);
    if (f.F[3] != null) {
      fp.nDF = fp.d * fp.nDF + 1;
      if (fp.d < 1) for (let i = 0; i < DF_NB; i++) fp.dfH[i] *= fp.d;
      const b2 = Math.floor(((f.F[3] - f.F[0]) / 3 - DF_LO) / DF_BIN);
      fp.dfH[b2 < 0 ? 0 : b2 >= DF_NB ? DF_NB - 1 : b2] += 1;
    }
  }
  if (f.vad) { fp.vadW = fp.d * fp.vadW + 1; fp.onW *= fp.d; }
  if (f.onset) fp.onW += 1;
}
/** Raw values, run u (no prior), blended estimate f-hat, and the n behind each. */
export function fpEstimate(fp) {
  const raw = {}, run = {}, n = {}, hat = {};
  const med = histQuantile(fp.stH, ST_LO, ST_BIN, 0.5);
  raw.f0 = Number.isNaN(med) ? NaN : stToHz(med); raw.f0st = med;
  raw.f0iqr = histQuantile(fp.stH, ST_LO, ST_BIN, 0.75) - histQuantile(fp.stH, ST_LO, ST_BIN, 0.25);
  raw.dF = histQuantile(fp.dfH, DF_LO, DF_BIN, 0.5);
  raw.tilt = fp.mean.tilt; raw.cpp = fp.mean.cpp; raw.cent = fp.mean.cent;
  for (let i = 1; i <= 4; i++) raw['mfcc' + i] = fp.mean['mfcc' + i];
  raw.rate = fp.vadW > 0 ? fp.onW / (fp.vadW * C.DT) : NaN;
  const B = C.BOUNDS, H = C.COHORT;
  run.f0 = absU(med, [ST_LO, ST_HI]); run.f0iqr = absU(raw.f0iqr, B.f0iqr); run.dF = absU(raw.dF, B.dF);
  run.tilt = absU(raw.tilt, B.tilt); run.cpp = cohortU(raw.cpp, H.cpp); run.cent = absU(raw.cent, B.cent);
  for (let i = 1; i <= 4; i++) run['mfcc' + i] = cohortU(raw['mfcc' + i], H['mfcc' + i]);
  run.rate = absU(raw.rate, B.rate);
  for (const key of FP_KEYS) {
    n[key] = key === 'dF' ? fp.nDF : key === 'rate' ? fp.vadW : fp.nV;
    const u = Number.isFinite(run[key]) ? run[key] : C.PRIOR_U, nn = Number.isFinite(run[key]) ? n[key] : 0;
    hat[key] = (C.PRIOR_N * C.PRIOR_U + nn * u) / (C.PRIOR_N + nn);
  }
  return { raw, run, hat, n, voicedSec: fp.voicedFrames * C.DT, provisional: fp.voicedFrames * C.DT < C.PROVISIONAL_S };
}
