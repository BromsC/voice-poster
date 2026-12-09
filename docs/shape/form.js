// Voice Shape form + motion. Pure: fingerprint -> body + Chladni field + homes; one physics step per analysis frame;
// settle into the still. No DOM, no random numbers. Spec: tools/shape/SPEC.md sections 3-4.
import { CONFIG, clamp01 } from './config.js';
import { createFingerprint, fpAdd, fpEstimate, FP_KEYS } from './dsp.js';
import { colours, ipaGlyph, geoGlyph } from './look.js';

const C = CONFIG, DT = C.DT, TAU = 2 * Math.PI, GOLDEN = 2.39996323;

// ------------------------------------------------------------------------------------------------ fingerprint -> form
export function pointBudget(uRate, density) {
  const rate = C.BOUNDS.rate[0] + (C.BOUNDS.rate[1] - C.BOUNDS.rate[0]) * uRate;   // back to onsets / s (2-7)
  return Math.round(density * (250 + 100 * rate));
}
/** Visual parameters from the fingerprint u's (every mapping continuous). */
export function formParams(F, density = C.DENSITY) {
  return {
    m: 4 + 6 * F.dF,
    n1: 12 - 10 * F.tilt,
    n2: 1.5 + 4.5 * F.cpp,
    aspect: 0.75 + 0.6 * F.f0,
    wob: [F.mfcc1, F.mfcc2, F.mfcc3, F.mfcc4].map(u => 2 * u - 1),
    mu: 2.5 + 4.5 * F.cent,
    w2: 0.1 + 0.4 * F.f0iqr,
    N: pointBudget(F.rate, density),
  };
}
const sfr = (th, m, n1, n2) => {
  const t = m * th / 4;
  return (Math.abs(Math.cos(t)) ** n2 + Math.abs(Math.sin(t)) ** n2) ** (-1 / n1);
};
/** Body outline R(theta), max R = 1: superformula at the two nearest even m, lerped, times the MFCC wobble. */
export function makeBody(p) {
  const S = C.SF_SAMPLES, R = new Float64Array(S + 1);
  const mlo = 2 * Math.floor(p.m / 2), fr = (p.m - mlo) / 2;
  let mx = 0;
  for (let j = 0; j < S; j++) {
    const th = TAU * j / S;
    let r = (1 - fr) * sfr(th, mlo, p.n1, p.n2) + (fr > 0 ? fr * sfr(th, mlo + 2, p.n1, p.n2) : 0);
    let w = 0; for (let k = 0; k < 4; k++) w += p.wob[k] * Math.cos((k + 1) * th + C.WOBBLE_PHASE[k]);
    r *= 1 + C.WOBBLE * w;
    R[j] = r; if (r > mx) mx = r;
  }
  for (let j = 0; j < S; j++) R[j] /= mx;
  R[S] = R[0];
  return {
    p, R,
    at(th) { let u = (th / TAU) % 1; if (u < 0) u += 1; const f = u * S, j = Math.floor(f); return R[j] + (R[j + 1] - R[j]) * (f - j); },
  };
}

// Chladni field W and its gradient (body coordinates x, y in [-1, 1]); cos/sin(j pi x) by recurrence
const CX = new Float64Array(16), SX = new Float64Array(16), CY = new Float64Array(16), SY = new Float64Array(16);
function trig(v, c, s, n) {
  const c1 = Math.cos(Math.PI * v), s1 = Math.sin(Math.PI * v);
  c[0] = 1; s[0] = 0; c[1] = c1; s[1] = s1;
  for (let j = 2; j <= n; j++) { c[j] = c[j - 1] * c1 - s[j - 1] * s1; s[j] = s[j - 1] * c1 + c[j - 1] * s1; }
}
/** W = (1-w2)[(1-fr) w(a,a+2) + fr w(a+1,a+3)] + w2 [(1-fr) w(a+1,a+2) + fr w(a+2,a+3)]; returns [W, dW/dx, dW/dy]. */
export function chladni(x, y, mu, w2, out = [0, 0, 0]) {
  const a = Math.floor(mu), fr = mu - a;
  trig(x, CX, SX, a + 3); trig(y, CY, SY, a + 3);
  let W = 0, gx = 0, gy = 0;
  const term = (n, k, wt) => {
    if (wt === 0) return;
    W += wt * (CX[n] * CY[k] - CX[k] * CY[n]);
    gx += wt * Math.PI * (-n * SX[n] * CY[k] + k * SX[k] * CY[n]);
    gy += wt * Math.PI * (-k * CX[n] * SY[k] + n * CX[k] * SY[n]);
  };
  term(a, a + 2, (1 - w2) * (1 - fr)); term(a + 1, a + 3, (1 - w2) * fr);
  term(a + 1, a + 2, w2 * (1 - fr)); term(a + 2, a + 3, w2 * fr);
  out[0] = W; out[1] = gx; out[2] = gy;
  return out;
}

export function radicalInverse2(n) {
  let r = 0, f = 0.5;
  while (n > 0) { if (n & 1) r += f; f *= 0.5; n >>>= 1; }
  return r;
}
const G = [0, 0, 0];
/** Home of point i (body coordinates, before the aspect scale). Depends on i and the form only. */
export function home(i, body) {
  const p = body.p, th = i * GOLDEN, rho = Math.sqrt(radicalInverse2(i + 1)), R0 = body.at(th);
  const px = rho * R0 * Math.cos(th), py = rho * R0 * Math.sin(th);
  let x = px, y = py;
  for (let s = 0; s < C.RELAX_STEPS; s++) {
    chladni(x, y, p.mu, p.w2, G);
    const gg = G[1] * G[1] + G[2] * G[2] + 1e-9;
    let dx = -C.RELAX_GAIN * G[0] * G[1] / gg, dy = -C.RELAX_GAIN * G[0] * G[2] / gg;
    const len = Math.hypot(dx, dy);
    if (len > C.RELAX_MAXSTEP) { dx *= C.RELAX_MAXSTEP / len; dy *= C.RELAX_MAXSTEP / len; }
    x += dx; y += dy;
    const r = Math.hypot(x, y), lim = 0.98 * body.at(Math.atan2(y, x));
    if (r > lim) { x *= lim / r; y *= lim / r; }
  }
  return [px + (x - px) * C.PULL, py + (y - py) * C.PULL];
}

// ------------------------------------------------------------------------------------------------ motion
function hash(i, j) {     // integer hash -> [-1, 1] (value noise; not a random-number generator)
  let h = Math.imul(i | 0, 0x27d4eb2d) ^ Math.imul(j | 0, 0x165667b1) ^ 0x5bd1e995;
  h = Math.imul(h ^ (h >>> 15), 0x85ebca6b); h ^= h >>> 13; h = Math.imul(h, 0xc2b2ae35); h ^= h >>> 16;
  return (h >>> 0) / 4294967295 * 2 - 1;
}
function vnoise(i, t) {
  const f = Math.floor(t), u = t - f, s = u * u * (3 - 2 * u);
  return hash(i, f) * (1 - s) + hash(i, f + 1) * s;
}
const priorF = () => Object.fromEntries(FP_KEYS.map(k => [k, C.PRIOR_U]));

/** Emission weight of one frame (seconds of voiced-equivalent): voiced dt + EMIT_ONSET * prominence at onsets. */
export const emitWeight = f => (f.voiced ? DT : 0) + (f.onset ? C.EMIT_ONSET * f.onset.prom : 0);

/** File mode: from the pre-analysis, the final fingerprint, N and the emission scale K (N points over the file). */
export function planFile(frames, density = C.DENSITY) {
  const fp = createFingerprint(); let w = 0;
  for (const f of frames) { fpAdd(fp, f); w += emitWeight(f); }
  const est = fpEstimate(fp), N = pointBudget(est.hat.rate, density);
  return { N, K: w > 0 ? N / w : 0, est, totalWeight: w };
}

/**
 * The simulation. opts: { mode: 'file' | 'live', density, N, K (file mode, from planFile), lLift, halfLife }.
 * engine.step(feat) once per analysis frame; engine.startSettle(); engine.step(null) during the settle.
 */
export function createEngine(opts = {}) {
  const mode = opts.mode || 'file', density = opts.density ?? C.DENSITY, lLift = opts.lLift ?? C.L_LIFT;
  const fp = createFingerprint({ halfLife: mode === 'live' ? (opts.halfLife ?? C.LIVE_HALFLIFE) : 0 });
  const E = {
    mode, density, lLift, fp, k: -1, F: priorF(), est: null, phi: 0, gamma: 0,
    form: null, body: null, formF: null, pts: [], emitted: 0, acc: 0,
    N: opts.N ?? pointBudget(C.PRIOR_U, density), K: opts.K ?? 0, pending: [],
    lastVowel: [500, 1500], settling: false, settleK: 0, still: false, frozen: false, last: null,
  };
  E.easeA = 1 - Math.exp(-DT / C.EASE_TAU);
  rebuild(E, true);
  E.step = f => step(E, f);
  E.startSettle = () => { if (!E.settling && !E.still) { E.settling = true; E.settleK = 0; E.fp.frozen = true; } };
  E.freeze = () => { E.fp.frozen = true; E.frozen = true; E.startSettle(); };
  E.settleFrames = Math.round(C.SETTLE_S / DT);
  return E;
}
function rebuild(E, force) {
  if (!force && E.formF && !FP_KEYS.some(k => Math.abs(E.F[k] - E.formF[k]) > C.HOME_EPS)) return;
  E.formF = { ...E.F };
  E.form = formParams(E.F, E.density);
  E.body = makeBody(E.form);
  for (const q of E.pts) { const h = home(q.i, E.body); q.hx = h[0]; q.hy = h[1]; }
}
function emit(E, f) {
  const i = E.emitted++, h = home(i, E.body), a = E.form.aspect;
  const voc = f.voiced && f.F[0] && f.F[1] ? [f.F[0], f.F[1]] : E.lastVowel;
  const cls = f.cls === 'silence' ? 'other' : f.cls;
  const g = { cls, F1: f.F[0] || voc[0], F2: f.F[1], cent: f.cent, info: f.clsInfo, i, fpScalar: E.F.f0 + E.F.dF };
  const q = {
    i, born: E.k, hx: h[0], hy: h[1], ma: 0, mr: 0, vx: 0, vy: 0, retire: -1,
    cls, ipa: ipaGlyph(g), geo: geoGlyph(cls),
    tri: colours(voc[0], voc[1], f.flat, 'triad'), cont: colours(voc[0], voc[1], f.flat, 'continuous'),
  };
  const c = Math.cos(E.phi), s = Math.sin(E.phi), hy = h[1] * a;
  q.x = c * h[0] - s * hy; q.y = s * h[0] + c * hy;
  for (const o of E.pending) if (Math.abs(E.k - o.frame) <= C.IMPULSE_WIN) kick(q, o.prom);
  E.pts.push(q);
}
function kick(q, prom) {
  const r = Math.hypot(q.x, q.y) || 1;
  q.vx += C.J * prom * q.x / r; q.vy += C.J * prom * q.y / r;
}
function step(E, f) {
  const k = ++E.k, live = !!f && !E.settling && !E.still;
  if (live) {
    E.last = f;
    fpAdd(E.fp, f);
    E.est = fpEstimate(E.fp);
    for (const key of FP_KEYS) E.F[key] += (E.est.hat[key] - E.F[key]) * E.easeA;
    if (k % C.HOME_EVERY === 0) rebuild(E, false);
    if (f.voiced && Number.isFinite(E.est.raw.f0st)) {
      const d = Math.max(-C.SWIRL_MAX_ST, Math.min(C.SWIRL_MAX_ST, f.st - E.est.raw.f0st));
      E.phi = C.SWIRL * (Math.PI / 12) * d;
    }
    if (f.voiced && f.F[0] && f.F[1]) E.lastVowel = [f.F[0], f.F[1]];
    E.gamma = 10 ** ((f.L - E.lLift) / 20);
    // emission
    if (E.mode === 'live') { E.N = pointBudget(E.F.rate, E.density); E.K = E.N / C.LIVE_EMIT_S; }
    E.acc += E.K * emitWeight(f);
    const target = E.mode === 'file' ? Math.min(E.N, Math.floor(E.acc + 1e-9)) : Math.floor(E.acc + 1e-9);
    if (f.onset) E.pending.push({ frame: f.onset.frame, prom: f.onset.prom });
    while (E.emitted < target) emit(E, f);
    if (f.onset) for (const q of E.pts) if (q.born < k && Math.abs(q.born - f.onset.frame) <= C.IMPULSE_WIN) kick(q, f.onset.prom);
    E.pending = E.pending.filter(o => k - o.frame < C.IMPULSE_WIN);
    // live: retire the oldest points beyond N (they fade out over 1 s)
    if (E.mode === 'live') {
      const fadeK = Math.round(C.FADE_OUT_S / DT);
      for (const q of E.pts) if (q.retire < 0 && q.i < E.emitted - E.N) q.retire = k;
      if (E.pts.length && E.pts[0].retire >= 0) E.pts = E.pts.filter(q => q.retire < 0 || k - q.retire < fadeK);
    }
  } else if (E.settling) E.settleK++;
  // physics
  const a = E.form.aspect, sk = Math.sqrt(C.K);
  const damp = E.settling ? sk * (C.DAMP + (C.DAMP_SETTLE - C.DAMP) * Math.min(1, E.settleK / E.settleFrames)) : C.DAMP * sk;
  const hop = live ? C.HOP_SIGMA * Math.sqrt(Math.max(0, E.gamma - 1)) : 0;
  const activeK = Math.round(C.ACTIVE_S / DT), c = Math.cos(E.phi), s = Math.sin(E.phi), nt = k / C.HOP_NOISE_T;
  for (const q of E.pts) {
    const hx = q.hx, hy = q.hy * a, active = live && k - q.born < activeK;
    let tx, ty;
    if (active) { tx = c * hx - s * hy; ty = s * hx + c * hy; } else { const t = memTarget(q, hx, hy); tx = t[0]; ty = t[1]; }
    let ax = C.K * (tx - q.x) - damp * q.vx, ay = C.K * (ty - q.y) - damp * q.vy;
    if (hop > 0) {
      const r = Math.hypot(q.x, q.y) || 1;
      ax += hop * (vnoise(2 * q.i, nt) + C.HOP_BIAS * q.x / r);
      ay += hop * (vnoise(2 * q.i + 1, nt) + C.HOP_BIAS * q.y / r);
    }
    q.vx += ax * DT; q.vy += ay * DT; q.x += q.vx * DT; q.y += q.vy * DT;
    if (active) {        // memory in polar form: angle (pitch) and radius (loudness, onsets) relative to the home
      let da = Math.atan2(q.y, q.x) - Math.atan2(hy, hx);
      da -= TAU * Math.round(da / TAU);
      q.ma += C.LAMBDA * (da - q.ma) * DT;
      q.mr += C.LAMBDA * ((Math.hypot(q.x, q.y) - Math.hypot(hx, hy)) - q.mr) * DT;
    }
  }
  if (E.settling && E.settleK >= E.settleFrames) snapStill(E);
}
/** h + m: the home turned by the remembered angle, at the home radius plus the remembered radial offset. */
function memTarget(q, hx, hy) {
  const r = Math.hypot(hx, hy), rr = Math.max(0, r + q.mr), a = Math.atan2(hy, hx) + q.ma;
  return [rr * Math.cos(a), rr * Math.sin(a)];
}
/** End of the settle: the fingerprint at the end, homes from it, every point at h + m. */
function snapStill(E) {
  if (E.est) for (const key of FP_KEYS) E.F[key] = E.est.hat[key];
  rebuild(E, true);
  if (E.mode === 'live') E.pts = E.pts.filter(q => q.retire < 0);
  const a = E.form.aspect;
  for (const q of E.pts) { const t = memTarget(q, q.hx, q.hy * a); q.x = t[0]; q.y = t[1]; q.vx = q.vy = 0; }
  E.settling = false; E.still = true;
}

/** File mode in one go: every frame through the sim, then the settle. Returns the engine (E.still === true). */
export function renderStill(frames, opts = {}) {
  const plan = opts.plan || planFile(frames, opts.density);
  const E = createEngine({ ...opts, mode: 'file', N: plan.N, K: plan.K });
  for (const f of frames) E.step(f);
  finishFile(E);
  while (!E.still) E.step(null);
  return E;
}
/** After the last frame of a file: top up to exactly N points (float rounding), then settle. */
export function finishFile(E) {
  if (E.mode === 'file' && E.last) while (E.emitted < E.N) emit(E, E.last);
  E.startSettle();
}

/** Point positions of a still in poster-width units (centre 0, y up). */
export function stillPoints(E) {
  return E.pts.map(q => [q.x * C.BODY, q.y * C.BODY]);
}
/** FNV-1a hash of the still (positions, glyphs, colours) for determinism checks. */
export function stillHash(E) {
  let h = 0x811c9dc5;
  const add = s => { for (let i = 0; i < s.length; i++) { h ^= s.charCodeAt(i); h = Math.imul(h, 0x01000193); } };
  for (const q of E.pts) add(`${q.i},${q.x},${q.y},${q.ipa},${q.tri.bg},${q.cont.bg};`);
  return (h >>> 0).toString(16);
}

// ------------------------------------------------------------------------------------------------ comparison
/** Sliced Wasserstein-2 distance between two 2D point clouds (fixed, evenly spaced projections; any sizes). */
export function slicedWasserstein(A, B, nProj = 64, nQ = 256) {
  if (!A.length || !B.length) return NaN;
  let sum = 0;
  const pa = new Float64Array(A.length), pb = new Float64Array(B.length);
  const q = (arr, t) => { const r = t * (arr.length - 1), i = Math.floor(r), f = r - i; return i + 1 < arr.length ? arr[i] * (1 - f) + arr[i + 1] * f : arr[i]; };
  for (let j = 0; j < nProj; j++) {
    const th = Math.PI * j / nProj, c = Math.cos(th), s = Math.sin(th);
    for (let i = 0; i < A.length; i++) pa[i] = A[i][0] * c + A[i][1] * s;
    for (let i = 0; i < B.length; i++) pb[i] = B[i][0] * c + B[i][1] * s;
    pa.sort(); pb.sort();
    let acc = 0;
    for (let t = 0; t < nQ; t++) { const u = (t + 0.5) / nQ, d = q(pa, u) - q(pb, u); acc += d * d; }
    sum += acc / nQ;
  }
  return Math.sqrt(sum / nProj);
}
export const median = a => { const s = [...a].sort((x, y) => x - y), n = s.length; return n ? (n & 1 ? s[(n - 1) >> 1] : (s[n / 2 - 1] + s[n / 2]) / 2) : NaN; };
export function spearman(x, y) {
  const rank = v => { const idx = v.map((_, i) => i).sort((a, b) => v[a] - v[b]), r = new Array(v.length); for (let i = 0; i < idx.length;) { let j = i; while (j + 1 < idx.length && v[idx[j + 1]] === v[idx[i]]) j++; for (let t = i; t <= j; t++) r[idx[t]] = (i + j) / 2; i = j + 1; } return r; };
  const rx = rank(x), ry = rank(y), n = x.length, mx = rx.reduce((a, b) => a + b) / n, my = ry.reduce((a, b) => a + b) / n;
  let sxy = 0, sxx = 0, syy = 0;
  for (let i = 0; i < n; i++) { sxy += (rx[i] - mx) * (ry[i] - my); sxx += (rx[i] - mx) ** 2; syy += (ry[i] - my) ** 2; }
  return sxy / Math.sqrt(sxx * syy);
}
export { clamp01 };
