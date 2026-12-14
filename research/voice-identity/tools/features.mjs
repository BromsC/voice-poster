// Candidate speaker traits, computed three ways (dev only):
//  tool  - the v14 tool's analyse() (docs/v14-stack.html; index.html is v15 since 6a9921a), extracted from the page source and run unchanged at 16 kHz
//  dsp   - docs/shape/dsp.js analyseSignal() + fingerprint at 48 kHz (YIN, LPC formants, CPP, MFCC, spectral-flux onsets)
//  extra - H1-H2, LTAS slope, loudness spread, pause ratio, nPVI, from the dsp frames + own FFT
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { analyseSignal, createFingerprint, fpAdd, fpEstimate, makeFFT, frameAt, frameCount } from '../../../docs/shape/dsp.js';
import { CONFIG } from '../../../docs/shape/config.js';
import { to16k } from './voices.mjs';

const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..', '..');
const html = fs.readFileSync(path.join(ROOT, 'docs', 'v14-stack.html'), 'utf8');
const src = html.slice(html.indexOf('const SR = 16000'), html.indexOf('async function addVoice'));
export const toolAnalyse = new Function('document', 'window', src + '\nreturn { analyse, hashStr };')({}, {});
const { analyse, hashStr } = toolAnalyse;

export function toolFeat(x48) {
  const x = to16k(x48), F = analyse(x), s = F.stats;
  const key = `${F.N}|${s.medHz.toFixed(1)}|${s.rate.toFixed(2)}`;
  return { F, medHz: s.medHz, toolRate: s.rate, silence: s.silence, meanBright: s.meanBright, meanLoud: s.meanLoud,
    seed: (hashStr(key) ^ Math.imul(1, 2654435761)) >>> 0 };
}

const N = CONFIG.FRAME, SR = CONFIG.SR, BIN = SR / N, fft = makeFFT(N);
const HANN = Float64Array.from({ length: N }, (_, i) => 0.5 - 0.5 * Math.cos(2 * Math.PI * i / N));
const median = a => { const s = [...a].sort((p, q) => p - q); return s.length ? s[s.length >> 1] : NaN; };
const sd = a => { const m = a.reduce((x, y) => x + y, 0) / a.length; return Math.sqrt(a.reduce((x, y) => x + (y - m) ** 2, 0) / Math.max(1, a.length - 1)); };

export function dspFeat(x48) {
  const t0 = performance.now();
  const { frames } = analyseSignal(x48);
  const fp = createFingerprint(); for (const f of frames) fpAdd(fp, f);
  const est = fpEstimate(fp), raw = est.raw;
  const tDsp = performance.now() - t0;
  // ---- extras
  const t1 = performance.now();
  const re = new Float64Array(N), im = new Float64Array(N), buf = new Float64Array(N), ltas = new Float64Array(N / 2 + 1);
  const h12 = []; let nl = 0;
  frames.forEach((f, k) => {
    if (!f.voiced || !(f.f0 > 0) || f.cls !== 'vowel') return;
    frameAt(x48, k, buf);
    for (let i = 0; i < N; i++) { re[i] = buf[i] * HANN[i]; im[i] = 0; }
    fft(re, im);
    const P = i => re[i] * re[i] + im[i] * im[i];
    for (let i = 0; i <= N / 2; i++) ltas[i] += P(i); nl++;
    const pk = fh => { let m = 0; for (let i = Math.max(1, Math.floor((fh * 0.8) / BIN)); i <= Math.ceil((fh * 1.2) / BIN); i++) m = Math.max(m, P(i)); return 10 * Math.log10(m + 1e-20); };
    h12.push(pk(f.f0) - pk(2 * f.f0));
  });
  // LTAS slope, dB/octave, 150 Hz - 5 kHz, over voiced vowel frames
  let sx = 0, sy = 0, sxx = 0, sxy = 0, c = 0;
  for (let i = Math.ceil(150 / BIN); i <= Math.floor(5000 / BIN); i++) { const xx = Math.log2(i * BIN), yy = 10 * Math.log10(ltas[i] / Math.max(1, nl) + 1e-20); sx += xx; sy += yy; sxx += xx * xx; sxy += xx * yy; c++; }
  const ltasSlope = (c * sxy - sx * sy) / (c * sxx - sx * sx);
  // loudness spread (dB) over voiced frames; pause ratio between first and last VAD frame; nPVI of inter-onset intervals
  const Lv = frames.filter(f => f.voiced).map(f => f.L);
  const vk = frames.map(f => f.vad ? 1 : 0); const a = vk.indexOf(1), b = vk.lastIndexOf(1);
  let quiet = 0; for (let k = a; k <= b; k++) if (!vk[k]) quiet++;
  const ons = frames.filter(f => f.onset).map(f => f.k * CONFIG.DT), ioi = [];
  for (let i = 1; i < ons.length; i++) { const d = ons[i] - ons[i - 1]; if (d < 0.6) ioi.push(d); }
  let pvi = 0; for (let i = 1; i < ioi.length; i++) pvi += Math.abs(ioi[i] - ioi[i - 1]) / ((ioi[i] + ioi[i - 1]) / 2);
  const tExtra = performance.now() - t1;
  return {
    f0st: raw.f0st, f0iqr: raw.f0iqr, dF: raw.dF, vtl: raw.dF > 0 ? 35000 / (2 * raw.dF) : NaN, alpha: raw.tilt, cpp: raw.cpp, centBark: raw.cent,
    mfcc1: raw.mfcc1, mfcc2: raw.mfcc2, mfcc3: raw.mfcc3, mfcc4: raw.mfcc4, onsetRate: raw.rate,
    h1h2: median(h12), ltasSlope, loudSD: sd(Lv), pauseRatio: b > a ? quiet / (b - a + 1) : NaN, npvi: ioi.length > 2 ? 100 * pvi / (ioi.length - 1) : NaN,
    voicedSec: est.voicedSec, ms: { dsp: tDsp, extra: tExtra }, frames,
  };
}
