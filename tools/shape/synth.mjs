// Synthetic voices for the Voice Shape tests (dev only, not served). Spec: tools/shape/SPEC.md section 9.
// A Klatt-style source-filter synth at 48 kHz: glottal pulse train (F0 contour, 1% jitter) -> glottal low-pass ->
// spectral tilt -> aspiration (breathiness) -> 5 cascade formant resonators scaled by a vocal-tract-length factor ->
// radiation; plus a parallel fricative noise branch, plosive closures + bursts, nasals, pauses and a noise floor.
//   speaker = { f0, vtl, tilt, breath }   (VTL factor 1 = adult male average; formants scale with 1 / vtl)
//   speaker.breathModel = 'v2' (opt-in, research/voice-identity): breath also changes the glottal source as in KLSYN88
//     (Klatt & Klatt 1990): open quotient 0.5 → 0.82 (KLGLOTT88 flow, H1–H2 rises), extra tilt on the voicing
//     (10 dB at 3 kHz × breath) and aspiration noise pulsed with the open phase, flat after radiation. `tilt` becomes a
//     Klatt TL too (20 dB at 3 kHz × tilt; in v1 the one-pole `tilt` moves 3 kHz by at most ~2.6 dB, too little to make
//     a voice dark or bright apart from its tract length).
//     Without it (default 'v1') the output is unchanged: breath only adds white aspiration noise.
//   take    = a phone sequence and rhythm drawn from a seed, rendered at a target level (dBFS RMS over voiced samples)
// Seeded PRNG here is fine: the no-Math.random rule covers docs/shape/ only.

export const SR = 48000;
const FRIC_DB = 12;   // fricatives sit 12 dB below the vowels (bursts follow their own amplitude)

export function mulberry32(a) {
  return function () {
    a |= 0; a = (a + 0x6D2B79F5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// male reference formants F1-F4 (Hz)
export const VOWELS = {
  i: [280, 2250, 2900, 3500], ɪ: [400, 1950, 2600, 3500], e: [400, 2100, 2700, 3500], ɛ: [580, 1800, 2550, 3500],
  æ: [680, 1700, 2450, 3500], a: [750, 1250, 2500, 3500], ɑ: [730, 1100, 2450, 3500], ɔ: [570, 850, 2450, 3500],
  o: [430, 800, 2400, 3500], ʊ: [430, 1050, 2300, 3400], u: [300, 750, 2300, 3400], ə: [520, 1400, 2450, 3500],
  y: [280, 1900, 2300, 3300], ø: [400, 1650, 2300, 3400],
};
const BW = [70, 90, 130, 180, 250];
// consonants: kind, noise centre / bandwidth (Hz, male; scaled by 1/vtl), formant locus
export const CONS = {
  p: { kind: 'plos', fc: 900, bw: 1200, voiced: false }, b: { kind: 'plos', fc: 900, bw: 1200, voiced: true },
  t: { kind: 'plos', fc: 4500, bw: 2500, voiced: false }, d: { kind: 'plos', fc: 4500, bw: 2500, voiced: true },
  k: { kind: 'plos', fc: 2200, bw: 900, voiced: false }, g: { kind: 'plos', fc: 2200, bw: 900, voiced: true },
  s: { kind: 'fric', fc: 7000, bw: 3000, voiced: false }, ʃ: { kind: 'fric', fc: 3600, bw: 1600, voiced: false },
  f: { kind: 'fric', fc: 5500, bw: 7000, voiced: false, amp: 0.35 }, z: { kind: 'fric', fc: 6500, bw: 3000, voiced: true, amp: 0.45 },
  v: { kind: 'fric', fc: 5000, bw: 6000, voiced: true, amp: 0.3 },
  m: { kind: 'nasal', F: [250, 1000, 2200, 3300] }, n: { kind: 'nasal', F: [250, 1500, 2500, 3400] },
  l: { kind: 'approx', F: [360, 1300, 2700, 3500] },
};

/** Resonator (Klatt): y = A x + B y1 + C y2. */
function resCoef(f, bw) {
  const C = -Math.exp(-2 * Math.PI * bw / SR), B = 2 * Math.exp(-Math.PI * bw / SR) * Math.cos(2 * Math.PI * f / SR);
  return [1 - B - C, B, C];
}

/**
 * Render a list of segments. seg = { kind: 'sil'|'vowel'|'nasal'|'approx'|'fric'|'closure'|'burst'|'asp', dur,
 *   F (formants, already scaled), fc/bw (noise), av (voicing amp), an (noise amp), accent (st) }.
 */
export function render(spk, segs, { seed = 1, level = -25, noiseDb = -80, f0Contour = null, ripple = 0 } = {}) {
  const r = mulberry32(seed * 7919 + 17);
  let total = 0; for (const s of segs) total += s.dur;
  const n = Math.round(total * SR), y = new Float32Array(n), yn = new Float32Array(n), vmask = new Uint8Array(n), nmask = new Uint8Array(n);
  // per-sample segment lookup
  const bounds = []; { let t = 0; for (const s of segs) { bounds.push(Math.round(t * SR)); t += s.dur; } }
  // smoothed parameters
  let F = (segs.find(s => s.F) || { F: [500, 1500, 2500, 3500] }).F.slice(), av = 0, an = 0, ana = 0, fc = 3000, bwn = 2000, acc = 0;
  const res = [0, 0, 0, 0, 0].map(() => ({ y1: 0, y2: 0 })), nres = { y1: 0, y2: 0 }, gl = { y1: 0, y2: 0 };
  const [gA, gB, gC] = resCoef(0, 100);
  let coefs = null, ncoef = null, tiltY = 0, radX = 0, phase = 1, period = SR / spk.f0, si = 0;
  const tiltA = spk.tilt;     // one-pole low-pass coefficient (0 = flat, 0.6 = strong tilt)
  // breath model v2: open quotient, extra voicing tilt (one-pole, `tl` dB down at 3 kHz), low-passed aspiration noise
  const v2 = spk.breathModel === 'v2', br = spk.breath || 0, OQ = Math.min(0.9, 0.5 + 0.4 * br);
  const tlDb = 20 * spk.tilt + 10 * br;           // v2: speaker tilt and breath as one Klatt TL (dB down at 3 kHz)
  const tlB = (() => { const g = 10 ** (-tlDb / 20), c = Math.cos(2 * Math.PI * 3000 / SR); if (!v2 || tlDb <= 0) return 0;
    // solve (1 − b)² = g² (1 + b² − 2 b c) for b in [0, 1)
    const A = 1 - g * g, B = -2 + 2 * g * g * c, C = 1 - g * g; return (-B - Math.sqrt(B * B - 4 * A * C)) / (2 * A); })();
  const nB = Math.exp(-2 * Math.PI * 600 / SR);   // aspiration noise: −6 dB/oct above 600 Hz, so flat after radiation
  let tlY = 0, nLP = 0;
  for (let i = 0; i < n; i++) {
    while (si + 1 < segs.length && i >= bounds[si + 1]) si++;
    const s = segs[si];
    if ((i & 31) === 0) {     // parameter smoothing + coefficients every 32 samples
      const a = 1 - Math.exp(-32 / (0.006 * SR)), af = 1 - Math.exp(-32 / (0.018 * SR));
      av += ((s.av || 0) - av) * a; an += ((s.an || 0) - an) * a; ana += ((s.asp || 0) - ana) * a;
      if (s.F) for (let j = 0; j < 4; j++) F[j] += (s.F[j] - F[j]) * af;
      if (s.fc) { fc = s.fc; bwn = s.bw; }
      acc += ((s.accent || 0) - acc) * af * 0.5;
      const sc = 1 / spk.vtl;
      coefs = [F[0], F[1], F[2], F[3], 4500 * sc].map((f, j) => resCoef(f, BW[j] * (j === 0 && s.kind === 'nasal' ? 1.2 : 1)));
      ncoef = resCoef(fc, bwn);
    }
    // glottal pulses
    let src = 0;
    phase += 1;
    if (phase >= period) {
      phase -= period;
      const t = i / SR, base = f0Contour ? f0Contour(t) : spk.f0;
      const f0 = base * 2 ** (acc / 12);
      period = SR / f0 * (1 + 0.017 * (2 * r() - 1));   // ~1% rms jitter
      src = 1 - phase; // fractional placement: split over two samples
      gl.pend = phase;
    } else if (gl.pend !== undefined) { src = gl.pend; gl.pend = undefined; }
    let x;
    if (!v2) {
      let g = gA * src * av * 60 + gB * gl.y1 + gC * gl.y2; gl.y2 = gl.y1; gl.y1 = g;
      tiltY = (1 - tiltA) * g + tiltA * tiltY;
      x = tiltY;
      // aspiration: breathiness (gated to the open phase) + voiceless aspiration segments
      const wn = 2 * r() - 1;
      x += wn * (spk.breath * av * (phase < period * 0.5 ? 1 : 0.3) * 0.015 + ana * 0.05);
    } else {
      // KLGLOTT88 flow: U = τ²(1 − τ) over the open phase (τ = 0…1 over OQ · period), 0 when closed; peak 0.15 · av
      const tau = phase / (OQ * period), U = tau < 1 ? 6.75 * tau * tau * (1 - tau) : 0;
      tlY = (1 - tlB) * (0.15 * av * U) + tlB * tlY;
      x = tlY;
      const wn = 2 * r() - 1;
      nLP = (1 - nB) * wn + nB * nLP;
      x += nLP * br * av * (tau < 1 ? 1 : 0.25) * 0.065 * (spk.aspGain ?? 1) + wn * ana * 0.05;   // aspGain: 0 = harmonic part only (measurement)
    }
    for (let j = 0; j < 5; j++) {
      const c = coefs[j], o = res[j], v = c[0] * x + c[1] * o.y1 + c[2] * o.y2;
      o.y2 = o.y1; o.y1 = v; x = v;
    }
    const rad = x - radX; radX = x;
    // fricative / burst noise branch
    const nv = ncoef[0] * (2 * r() - 1) + ncoef[1] * nres.y1 + ncoef[2] * nres.y2; nres.y2 = nres.y1; nres.y1 = nv;
    const rip = ripple ? 10 ** (ripple / 20 * Math.sin(2 * Math.PI * 3 * i / SR)) : 1;
    y[i] = rad * rip; yn[i] = nv * an;
    if (s.av > 0.3 && (s.kind === 'vowel' || s.kind === 'nasal' || s.kind === 'approx') && i - bounds[si] > 0.03 * SR) vmask[i] = 1;
    if (s.kind === 'fric' && (s.an || 0) >= 0.5 && i - bounds[si] > 0.02 * SR) nmask[i] = 1;
  }
  // level: voice branch RMS over vowel samples -> target dBFS; fricative noise RMS -> target - FRIC_DB; noise floor
  const rms = (a, m) => { let e = 0, c = 0; for (let i = 0; i < n; i++) if (!m || m[i]) { e += a[i] * a[i]; c++; } return Math.sqrt(e / (c || 1)) || 1e-10; };
  const gv = 10 ** (level / 20) / rms(y, vmask.some(v => v) ? vmask : null);
  const gn = 10 ** ((level - FRIC_DB) / 20) / (nmask.some(v => v) ? rms(yn, nmask) : rms(yn, null) * 4);
  const nf = 10 ** (noiseDb / 20) * Math.sqrt(3);
  const rn = mulberry32(seed * 31 + 5);
  for (let i = 0; i < n; i++) y[i] = y[i] * gv + yn[i] * gn + nf * (2 * rn() - 1);
  return y;
}

const scaleF = (F, vtl) => F.map(f => f / vtl);

/** A take: phrases of CV(C) syllables with pauses, drawn from `seed`. rate = syllables per second inside phrases. */
export function take(spk, { seed = 1, dur = 20, level = -25, rate = 4.5, lead = 0.6, noiseDb = -80 } = {}) {
  const r = mulberry32(seed);
  const vw = Object.keys(VOWELS), onsets = ['p', 'b', 't', 'd', 'k', 'g', 's', 'ʃ', 'f', 'z', 'v', 'm', 'n', 'l'];
  const codas = ['n', 'm', 's', 't', 'k', 'l'];
  const segs = [{ kind: 'sil', dur: lead }];
  let t = lead, phraseStart = [], syl = 0;
  const accents = [];
  while (t < dur - 0.9) {
    const ns = 3 + Math.floor(r() * 7), ph0 = t;
    phraseStart.push(t);
    for (let k = 0; k < ns && t < dur - 0.6; k++) {
      const sd = (1 / rate) * (0.75 + 0.5 * r()), v = vw[Math.floor(r() * vw.length)], VF = scaleF(VOWELS[v], spk.vtl);
      const stress = 0.55 + 0.45 * r(), accent = r() < 0.3 ? 2 + 2 * r() : 0;
      let used = 0;
      if (r() < 0.75) {
        const c = onsets[Math.floor(r() * onsets.length)], cd = CONS[c];
        if (cd.kind === 'plos') {
          const cl = 0.04 + 0.04 * r(), bu = 0.012, asp = cd.voiced ? 0.008 : 0.035;
          segs.push({ kind: 'closure', dur: cl, F: VF, av: cd.voiced ? 0.0 : 0 });
          segs.push({ kind: 'burst', dur: bu, F: VF, an: 0.6 * stress, fc: cd.fc / spk.vtl, bw: cd.bw / spk.vtl, av: 0 });
          segs.push({ kind: 'asp', dur: asp, F: VF, asp: 1.2 * stress, av: cd.voiced ? 0.5 * stress : 0, accent });
          used = cl + bu + asp;
        } else if (cd.kind === 'fric') {
          const fd = 0.07 + 0.05 * r();
          segs.push({ kind: 'fric', dur: fd, F: VF, an: (cd.amp || 1) * stress, fc: cd.fc / spk.vtl, bw: cd.bw / spk.vtl, av: cd.voiced ? 0.7 * stress : 0, accent });
          used = fd;
        } else {
          const nd = 0.05 + 0.04 * r();
          segs.push({ kind: cd.kind, dur: nd, F: scaleF(cd.F, spk.vtl), av: 0.8 * stress, accent });
          used = nd;
        }
      }
      const vd = Math.max(0.06, sd * 0.78 - used);
      segs.push({ kind: 'vowel', dur: vd, F: VF, av: stress, accent });
      accents.push(accent);
      used += vd;
      if (r() < 0.25) {
        const c = codas[Math.floor(r() * codas.length)], cd = CONS[c];
        if (cd.kind === 'plos') { segs.push({ kind: 'closure', dur: 0.05, F: VF }); segs.push({ kind: 'burst', dur: 0.01, an: 0.8 * stress, fc: cd.fc / spk.vtl, bw: cd.bw / spk.vtl, F: VF }); used += 0.06; }
        else if (cd.kind === 'fric') { segs.push({ kind: 'fric', dur: 0.08, F: VF, an: (cd.amp || 1) * stress, fc: cd.fc / spk.vtl, bw: cd.bw / spk.vtl }); used += 0.08; }
        else { segs.push({ kind: cd.kind, dur: 0.06, F: scaleF(cd.F, spk.vtl), av: 0.7 * stress }); used += 0.06; }
      }
      if (sd - used > 0.005) { segs.push({ kind: 'sil', dur: Math.min(0.03, sd - used), F: VF }); used += Math.min(0.03, sd - used); }
      t += used; syl++;
    }
    const pause = 0.25 + 0.5 * r();
    segs.push({ kind: 'sil', dur: pause }); t += pause;
    void ph0;
  }
  // F0 contour: phrase declination (+1 -> -2 st) and slow wander; accents ride on top inside render()
  const starts = phraseStart, wander = 1 + r() * 6;
  const contour = tt => {
    let p = 0; for (let i = 0; i < starts.length; i++) if (starts[i] <= tt) p = i;
    const into = tt - starts[p];
    return spk.f0 * 2 ** ((1 - 1.2 * into + 0.6 * Math.sin(tt * 1.3 + wander)) / 12);
  };
  return render(spk, segs, { seed, level, noiseDb, f0Contour: contour });
}

/** Steady vowel (optionally with level ripple in dB), with a lead-in of silence. */
export function vowel(spk, v, { dur = 2, level = -25, lead = 0.3, ripple = 0, seed = 3 } = {}) {
  const F = scaleF(VOWELS[v], spk.vtl);
  return render(spk, [{ kind: 'sil', dur: lead, F }, { kind: 'vowel', dur, F, av: 1 }], { seed, level, ripple });
}

/** Syllable train: `rate` CV syllables per second ([ta], [ka], [pa] ...), `dur` seconds. */
export function syllables(spk, { rate = 4, dur = 5, level = -25, lead = 0.5, seed = 5 } = {}) {
  const segs = [{ kind: 'sil', dur: lead }], cs = ['t', 'k', 'p', 'd', 'b', 'g'], vs = ['a', 'i', 'o', 'e', 'u'];
  const r = mulberry32(seed);
  for (let i = 0; i < Math.round(rate * dur); i++) {
    const cd = CONS[cs[i % cs.length]], F = scaleF(VOWELS[vs[i % vs.length]], spk.vtl), sd = 1 / rate;
    segs.push({ kind: 'closure', dur: 0.05, F });
    segs.push({ kind: 'burst', dur: 0.012, an: 1.2, fc: cd.fc, bw: cd.bw, F });
    segs.push({ kind: 'asp', dur: 0.02, asp: 1, F });
    segs.push({ kind: 'vowel', dur: sd - 0.082 - 0.03 * r(), F, av: 1 });
    segs.push({ kind: 'sil', dur: 0.0 + 0.03 * r(), F });
  }
  segs.push({ kind: 'sil', dur: 0.3 });
  return render(spk, segs, { seed, level });
}

export function sine(f, { dur = 1, level = -20 } = {}) {
  const n = Math.round(dur * SR), y = new Float32Array(n), a = 10 ** (level / 20) * Math.SQRT2;
  for (let i = 0; i < n; i++) y[i] = a * Math.sin(2 * Math.PI * f * i / SR);
  return y;
}
export function noise({ dur = 1, level = -20, seed = 9 } = {}) {
  const n = Math.round(dur * SR), y = new Float32Array(n), r = mulberry32(seed), a = 10 ** (level / 20) * Math.sqrt(3);
  for (let i = 0; i < n; i++) y[i] = a * (2 * r() - 1);
  return y;
}
export function scaleTo(y, db) {   // rescale (same take, other level): multiply by 10^(db/20)
  const g = 10 ** (db / 20), o = new Float32Array(y.length);
  for (let i = 0; i < y.length; i++) o[i] = y[i] * g;
  return o;
}

/** Six synthetic speakers: (F0 median, VTL factor, tilt, breathiness). */
export const SPEAKERS = [
  { name: 'low-m', f0: 95, vtl: 1.08, tilt: 0.45, breath: 0.05 },
  { name: 'mid-m', f0: 125, vtl: 1.0, tilt: 0.2, breath: 0.15 },
  { name: 'bright-m', f0: 150, vtl: 0.95, tilt: 0.05, breath: 0.0 },
  { name: 'low-f', f0: 185, vtl: 0.87, tilt: 0.5, breath: 0.3 },
  { name: 'mid-f', f0: 220, vtl: 0.84, tilt: 0.15, breath: 0.1 },
  { name: 'high-f', f0: 270, vtl: 0.8, tilt: 0.3, breath: 0.2 },
];

/** WAV bytes (16-bit PCM, mono). */
export function wav16(y, sr = SR) {
  const n = y.length, b = Buffer.alloc(44 + n * 2);
  b.write('RIFF', 0); b.writeUInt32LE(36 + n * 2, 4); b.write('WAVE', 8); b.write('fmt ', 12);
  b.writeUInt32LE(16, 16); b.writeUInt16LE(1, 20); b.writeUInt16LE(1, 22); b.writeUInt32LE(sr, 24);
  b.writeUInt32LE(sr * 2, 28); b.writeUInt16LE(2, 32); b.writeUInt16LE(16, 34); b.write('data', 36); b.writeUInt32LE(n * 2, 40);
  for (let i = 0; i < n; i++) b.writeInt16LE(Math.max(-32768, Math.min(32767, Math.round(y[i] * 32767))), 44 + i * 2);
  return b;
}
