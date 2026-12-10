// THROWAWAY PROTOTYPE (research only, not served, not a version): the proposed "voice body" mapping.
// Injected into docs/index.html by render.mjs; it replaces simBloom for the duration of a render, so the page's own
// grain renderer, tones and export path draw it. Reads window.__traits = { f0st, dF, centBark, cpp, nucRate }
// (absolute units, from lean.mjs) and the page's per-frame features F (loud, pitchN, silent).
//
// SPEAKER TRAITS -> one shape property each, fixed absolute bounds (u = 0..1, clamped):
//   dF (formant dispersion)  1300 -> 875 Hz   -> SIZE       longer vocal tract -> bigger body
//   F0 median                80 -> 300 Hz     -> LIFT       higher voice -> taller, sits higher
//   brightness (centroid of  4.5 -> 8.5 Bark -> POINT      brighter voice -> pointed lobes (kiki); darker -> round
//     the top 30 dB)
//   CPP                      13 -> 23 dB      -> EDGE       breathier voice (low CPP) -> soft hazy edge
//   syllable nuclei rate     2.5 -> 5.5 /s    -> LOBES      faster speech -> more lobes, 4 -> 8 (continuous count)
// (F0 range was tested as a 6th trait, SWIRL: within-speaker ICC ~0.5, so it is a moment signal instead.)
// MOMENT SIGNALS (<= 3): loudness (dB re the speaker's median, +-12 dB) -> grain weight of that growth ring;
//   pitch (st re median, +-9) -> the growth front leans up / down, and pitch MOVEMENT winds the lobes (swirl accumulates
//   with the melody: ~0.1 rad per semitone moved per voiced second, so it does not grow with clip length);
//   onsets -> marks (not drawn here).
// GROWTH: base form known from frame 1; time (voiced time, normalised to the clip) -> radius from a clear centre.
// (window.__growth = 'fill': same form, but every moment's grain lands anywhere in it - the 'fill a known form' model;
//  'hybrid': 30 % of each moment's grain lands anywhere in the form, 70 % on the growth front.)
// No seed, no rng() for layout: grain uses a golden-angle sequence + hash, so adding a syllable cannot reshuffle.
(function () {
  const U = (x, a, b) => Math.min(1, Math.max(0, (x - a) / (b - a)));
  const st = hz => 12 * Math.log2(hz / 100);
  window.voiceBodyForm = function (T) {
    const u = {
      size: U(T.dF, 1300, 875), lift: U(T.f0st, st(80), st(300)), point: U(T.centBark, 4.5, 8.5),
      edge: 1 - U(T.cpp, 13, 23), lobes: U(T.nucRate, 2.5, 5.5),
    };
    return { u, R: 0.21 + 0.17 * u.size, aspect: 0.78 + 0.5 * u.lift, lift: 0.1 * (u.lift - 0.5), p: 1 + 7 * u.point,
      soft: 0.004 + 0.07 * u.edge ** 1.3, k: 4 + 4 * u.lobes, depth: 0.32 };
  };
  const GOLD = Math.PI * (3 - Math.sqrt(5));
  const h = n => { const s = Math.sin(n * 127.1 + 311.7) * 43758.5453; return s - Math.floor(s); };
  // lobe profile with a continuous lobe count: blend of floor(k) and ceil(k); exponent p sharpens the tips
  const lobe = (th, k, p) => { const k0 = Math.floor(k), f = k - k0, g = kk => ((1 + Math.cos(kk * th)) / 2) ** p;
    return (1 - f) * g(k0) + f * g(k0 + 1); };
  window.simVoiceBody = function (F, seed, budget, dots) {
    const T = window.__traits; if (!T) return;
    const S = voiceBodyForm(T), N = F.N, TAU = Math.PI * 2, cx = 0.5, cy = AR / 2 - S.lift;
    // voiced-time clock (not energy): u(i) in 0..1; loudness in dB around the speaker's median voiced level
    const clk = new Float32Array(N + 1), vl = [];
    for (let i = 0; i < N; i++) { clk[i + 1] = clk[i] + (F.silent[i] ? 0 : 1); if (!F.silent[i]) vl.push(F.loud[i]); }
    // melody winding: accumulated |pitch movement| (st) on the voiced clock, per voiced second -> twist(u)
    const wind = new Float32Array(N + 1); for (let i = 0; i < N; i++) wind[i + 1] = wind[i] + (F.silent[i] || !i ? 0 : Math.min(1, Math.abs(F.pitchN[i] - F.pitchN[i - 1]) * 9));
    const vsec = Math.max(1, clk[N] / 50), twAt = i => 0.012 * 8 * (wind[i] - wind[N]) / vsec;   // relative to the end: the final rim always has a lobe tip straight up
    const tot = clk[N] || 1; vl.sort((a, b) => a - b); const lmed = vl.length ? vl[vl.length >> 1] : 0.5;
    const c0 = 0.26;                                           // clear centre
    const radius = (u, th, lean, twist) => {
      const rr = Math.sqrt(c0 * c0 + (1 - c0 * c0) * u);       // area grows linearly with voiced time
      const tw = th + Math.PI / 2 - twist;                                     // lobes spiral with the melody as they grow
      const shape = 1 - S.depth + S.depth * lobe(tw, S.k, S.p) * (0.35 + 0.65 * u);
      return S.R * rr * shape * (1 + lean * Math.sin(th) * -0.25);
    };
    const fill = window.__growth === 'fill', hyb = window.__growth === 'hybrid';
    const atU = u => { let lo = 0, hi = N - 1; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (clk[m] / tot <= u) lo = m; else hi = m - 1; } return lo; };
    let g = 0; const K = budget / tot;
    for (let i = 0; i < N; i++) {
      if (F.silent[i]) continue;
      const u0 = clk[i] / tot, u1 = clk[i + 1] / tot, t = i / N;
      const db = 40 * (F.loud[i] - lmed), w = Math.min(2.2, Math.max(0.3, 10 ** (db / 20)));   // +-12 dB -> x0.25..x4 (capped)
      const lean = F.pitchN[i];
      const n = Math.round(1.1 * K * w * (0.5 + u0));
      for (let j = 0; j < n; j++, g++) {
        const th = (g * GOLD) % TAU, uu = fill || (hyb && h(g * 2.9) < 0.3) ? h(g * 1.7) : u0 + (u1 - u0) * h(g * 1.7);   // hybrid: 30 % of each moment's grain lands anywhere in the form
        const fi = Math.abs(uu - u0) > 0.02 ? atU(uu) : i, r0 = radius(uu, th, F.pitchN[fi], twAt(fi));
        // depth: radial position inside the ring -> rim darker; shadow crescent lower right (light from upper left)
        const rho = Math.sqrt(h(g * 3.1)), r = r0 * (0.9 + 0.1 * rho), q = Math.sqrt(c0 * c0 + (1 - c0 * c0) * uu);
        const sx = Math.cos(th) * r, sy = Math.sin(th) * r * S.aspect;
        const lit = 0.5 + 0.5 * Math.cos(th - 1.25 * Math.PI);  // 1 on the lit side (upper left)
        const e = Math.min(1, 0.04 + 0.55 * q ** 6 + 0.75 * (1 - lit) ** 2 * q ** 2 + 0.15 * rho ** 4);
        if (h(g * 5.3) > 0.05 + 0.95 * e ** 1.4) continue;        // sparse where lit, dense at the rim + shadow side
        const blur = S.soft * (h(g * 7.7) ** 2) * (0.4 + uu);      // breathy: grain scatters outward
        pushDot(dots, cx + sx + Math.cos(th) * blur, cy + sy + Math.sin(th) * blur * S.aspect, 0.0011 * P.dot * (0.6 + 0.8 * h(g * 9.1)), t, e);
      }
    }
  };
})();
