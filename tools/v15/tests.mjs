// v15 checks (dev only): node tools/v15/tests.mjs <wav dir> [--page v15-voice.html]
//   determinism   the same file loaded twice (and after a reload) → identical PNG hash
//   drivers       switching a driver off changes only its own property (and does change it), and the poster changes
//   final frame   after playback ends the canvas equals renderFull() (mean abs diff ≤ 1/255, < 0.5 % pixels > 8/255), 3 clips
//   contrast      every letter on every box colour ≥ 4.5:1 (all synthetic voices × light / dark / custom paper × moments)
//   compute       analyse + traits per 30 s clip < 1 s
//   traits        the page's leanTraits() within 1 % of research/voice-identity/tools/lean.mjs on the same frames (incl. the
//                 v15.1 measures cpp50, centFmtMean, centHz, F1m…F4m)
//   no forms      Pillows / Star are gone: a stored form: 'star' is ignored and the poster equals the default (Cell)
//   no mud        (v15.2) no palette colour of any voice in the folder — 3 colours × 5 vowel × 5 loudness variants, light / dark /
//                 custom paper — and no Theme hue (0–359°) is muddy: OKLCH h 50–130° with L < 0.80 or C < 0.75 of the gamut
//                 maximum at that L and h (measured on the hex that is drawn). Run it on the extended set (wavs.mjs --set x)
//   level         (v15.2) the page's level_dbfs / noise_dbfs equal lean.mjs levelDb / noiseDb; takes at −40 dBFS carry the
//                 'quiet' flag, −25 dBFS takes no flag, −10 dBFS takes (clipped, synthetic) 'clipped'
// WAVs (from research/voice-identity/tools/wavs.mjs) are never committed.
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { loadPlaywright, serveDocs, watchErrors } from '../shape/browser.mjs';
const dir = process.argv[2], pageName = process.argv.includes('--page') ? process.argv[process.argv.indexOf('--page') + 1] : 'v15-voice.html';
const wavs = fs.readdirSync(dir).filter(f => f.endsWith('.wav')).sort();
const { chromium } = loadPlaywright(), srv = await serveDocs();
const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] });
const page = await browser.newPage({ viewport: { width: 1300, height: 950 } }), errs = watchErrors(page);
let fails = 0; const check = (ok, msg) => { console.log((ok ? 'ok   ' : 'FAIL ') + msg); if (!ok) fails++; };
const load = async () => { await page.goto(srv.url + '/' + pageName, { waitUntil: 'load' });
  await page.waitForFunction(() => typeof state !== 'undefined' && state.ready, null, { timeout: 60000 }); };
await page.goto(srv.url + '/' + pageName); await page.evaluate(async () => { localStorage.clear(); for (const r of await VoiceStore.list()) await VoiceStore.remove(r.id); });
await load();
const add = (f, name) => page.evaluate(async ({ b64, name }) => { const bin = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  await addVoice(await actx().decodeAudioData(bin.buffer), name); return state.voices.length - 1; }, { b64: fs.readFileSync(path.join(dir, f)).toString('base64'), name });
const pngHash = (i, set = {}) => page.evaluate(({ i, set }) => { Object.assign(P, JSON.parse(JSON.stringify(DEFAULTS)), set); state.current = i;
  const c = document.createElement('canvas'); c.width = 600; c.height = Math.round(600 * AR); renderFull(c.getContext('2d'), c.width, c.height); return c.toDataURL('image/png'); }, { i, set })
  .then(u => crypto.createHash('sha1').update(u).digest('hex'));
const pick = s => wavs.find(f => f.startsWith(s));

// ---- determinism
const f1 = pick('mid-f_t1_-25_30s'), looks = [{}, { marks: 'ipa', wordMix: 0, voicePalette: false, colorMode: 'highlight' }, { organism: 'chladni' }, { tone: 'dark', outline: true }];
const i1 = await add(f1, 'a'), i2 = await add(f1, 'a'), h1 = [], h2 = [];
for (const L of looks) { h1.push(await pngHash(i1, L)); h2.push(await pngHash(i2, L)); }
await load(); const i3 = await add(f1, 'a'); const h3 = []; for (const L of looks) h3.push(await pngHash(i3, L));
console.log(h1.map((h,k)=>[h===h2[k],h===h3[k]].join("/")).join(" ")); check(h1.every((h, k) => h === h2[k] && h === h3[k]), `determinism: same file twice + after reload → identical PNG (${looks.length} looks)`);

// ---- one form: a v15 visitor's saved form: 'star' / 'pillows' no longer changes anything
{ const base = await pngHash(i1, {}), st = await pngHash(i1, { form: 'star' }), pl = await pngHash(i1, { form: 'pillows' });
  const left = await page.evaluate(() => ['simStar', 'simPillows', 'render3D'].filter(n => typeof window[n] === 'function').concat(document.querySelector('[data-seg=form]') ? ['Form control'] : []));
  check(base === st && base === pl && !left.length, `one form: form 'star' / 'pillows' ignored, no Star / Pillows code or control left ${left.join(', ')}`); }

// ---- drivers: each switch changes only its own property
const props = await page.evaluate(async () => {
  const v = state.voices[state.current], F = v.feat, sig = a => { let h = 2166136261; for (let i = 0; i < a.length; i++) h = Math.imul(h ^ Math.round(a[i] * 1000), 16777619); return h >>> 0; };
  const snap = () => { _pal.clear(); F._mom = {}; F._fc = null; const u = uOf(v), S = formOf(u), pal = paletteOf(v), M = momentsOf(F), ph = phonetics(F), d = symDist(F), fc = frameColour(v);
    return { size: S.R, lift: [S.aspect, S.lift].join(), point: [S.k, S.p].join(), edge: S.soft, hue: pal.h0, light: pal.L0, chroma: pal.cf, spread: pal.spread,
      loud: sig(M.W) + ':' + sig(fc.lq), melody: sig(M.pst) + ':' + sig(M.wind), rhythm: sig(M.nuc), sound: sig(d.cdf.subarray(0, 50000)) + ':' + sig(fc.fq) }; };
  const out = {}, c = document.createElement('canvas'); c.width = 300; c.height = 424;
  const img = () => { renderFull(c.getContext('2d'), 300, 424); return c.toDataURL(); };
  Object.assign(P, JSON.parse(JSON.stringify(DEFAULTS)), { marks: 'ipa', wordMix: 0, showMarks: true }); const base = snap(), baseImg = img();
  for (const id of DRIVER_IDS) { P.drivers = { ...allDrivers(), [id]: false }; const s = snap();
    out[id] = { changed: Object.keys(s).filter(k => String(s[k]) !== String(base[k])), img: img() !== baseImg }; }
  P.drivers = allDrivers(); return out; });
const chl = await page.evaluate(() => { const c = document.createElement('canvas'); c.width = 300; c.height = 424;
  const img = () => { renderFull(c.getContext('2d'), 300, 424); return c.toDataURL(); };
  Object.assign(P, JSON.parse(JSON.stringify(DEFAULTS)), { organism: 'chladni' }); const base = img(), out = {};
  for (const id of ['size', 'lift', 'point', 'edge']) { P.drivers = { ...allDrivers(), [id]: false }; out[id] = img() !== base; }
  Object.assign(P, JSON.parse(JSON.stringify(DEFAULTS))); return out; });
check(Object.values(chl).every(Boolean), 'Chladni: Size / Lift / Point / Edge off each change the plate ' + JSON.stringify(chl));
for (const [id, r] of Object.entries(props)) check(r.changed.length === 1 && r.changed[0] === id && r.img, `driver ${id} off → changes ${r.changed.join(', ') || 'nothing'}; poster ${r.img ? 'changes' : 'SAME'}`);

// ---- final frame = PNG (3 short clips, played through to the end)
for (const s of ['low-m_t1_-25_6s', 'high-f_t1_-25_6s', 'twin-a_t1_-25_6s']) {
  const i = await add(pick(s), s);
  const r = await page.evaluate(async ({ i }) => {
    Object.assign(P, { captions: 'line', glow: 0.6, pulse: 1, zoom: 1, liveSpec: true, outline: true, outlineLive: true, marks: 'dots', voicePalette: true, colorMode: 'sound', autoplay: false });
    state.current = i; refreshVoiceUI(); state.voices[i].transcript = 'one two three four five six seven';
    await play(); const t0 = performance.now();
    await new Promise(res => { const k = setInterval(() => { if (!state.playing || performance.now() - t0 > 20000) { clearInterval(k); res(); } }, 100); });
    await new Promise(res => setTimeout(res, 300));
    const cv = P5.canvas, w = cv.width, h = cv.height, a = cv.getContext('2d').getImageData(0, 0, w, h).data;
    const o = document.createElement('canvas'); o.width = w; o.height = h; const x = o.getContext('2d'); x.scale(w / P5.width, h / P5.height);
    renderFull(x, P5.width, P5.height); const b = x.getImageData(0, 0, w, h).data;
    let sum = 0, big = 0; for (let k = 0; k < a.length; k += 4) { let m = 0; for (let j = 0; j < 3; j++) { const d = Math.abs(a[k + j] - b[k + j]); sum += d; m = Math.max(m, d); } if (m > 8) big++; }
    return { mad: sum / (a.length / 4 * 3), big: big / (a.length / 4), played: performance.now() - t0 }; }, { i });
  check(r.mad <= 1 && r.big < 0.005, `final frame ${s}: mean |Δ| ${r.mad.toFixed(3)}/255, ${(r.big * 100).toFixed(2)} % px > 8/255 (played ${(r.played / 1000).toFixed(1)} s)`);
}

// ---- contrast + compute + traits port on every synthetic clip
await load();
{ let src = fs.readFileSync(new URL('../../research/voice-identity/tools/lean.mjs', import.meta.url), 'utf8');
  src = src.replace(/^import .*dsp\.js';$/m, "import { polyRoots, makeFFT } from '/shape/dsp.js';").replace('export function leanTraits', 'function leanTraitsRef');
  await page.addScriptTag({ type: 'module', content: src + '\nwindow.leanTraitsRef = leanTraitsRef;' });
  await page.waitForFunction(() => window.leanTraitsRef); }
let tWorst = 0, tAt = '';
let worst = 99, worstAt = '', slow = 0, maxMs = 0; const mud = { n: 0, bad: 0, at: '' }, lvBad = [], lvSeen = {};
for (const f of wavs) {
  const r = await page.evaluate(async ({ b64 }) => {
    const bin = Uint8Array.from(atob(b64), c => c.charCodeAt(0)), buf = await actx().decodeAudioData(bin.buffer);
    const t0 = performance.now(), F = analyse(await toMono16k(buf)), T = leanTraits(F), ms = performance.now() - t0;
    const R = leanTraitsRef(F); let tw = 0, tk = '';
    for (const k of ['f0st', 'f0iqr', 'dF', 'cpp', 'centBark', 'voicedSec', 'alpha', 'nucRate', 'cpp50', 'centFmtMean', 'centHz', 'F1m', 'F2m', 'F3m', 'F4m', 'level_dbfs', 'noise_dbfs']) {
      const rk = { level_dbfs: 'levelDb', noise_dbfs: 'noiseDb' }[k] || k, e = Math.abs(T[k] - R[rk]) / Math.max(1e-9, Math.abs(R[rk])); if (!(e <= tw)) { tw = e; tk = k; } }
    T.clip_pct = clipPct(buf); const flags = levelFlags(T).map(f => f[0]).join(',');
    // muddy: OKLCH hue 50–130° and L < 0.80 or chroma < 0.75 of the gamut maximum at that L and h (on the drawn hex)
    const mud = hex => { const [L, C, h] = hexOk(hex); return h >= 50 && h <= 130 && (L < 0.80 || C < 0.75 * maxChroma(L, h)) ? [L, C, h, C / maxChroma(L, h)] : null; };
    let nMud = 0, mudAt = '', nCol = 0;
    const v = { feat: F, traits: T, uid: -1 }; let worst = 99, at = '';
    for (const tone of ['light', 'dark', 'custom']) for (const bg of tone === 'custom' ? ['#2a3fd6', '#ffd400', '#111111', '#ff5a1f'] : ['']) {
      Object.assign(P, { tone, bgColor: bg || P.bgColor }); _pal.clear(); const pal = paletteOf(v);
      for (const hx of pal.hex) { nCol++; const m = mud(hx); if (m) { nMud++; mudAt = `${tone}${bg} ${hx} L ${m[0].toFixed(3)} C/max ${m[3].toFixed(2)} h ${m[2].toFixed(0)}`; } }
      for (let k = 0; k < 3; k++) for (let fq = 0; fq < 5; fq++) for (let lq = 0; lq < 5; lq++) { const c = pal.nud(k, fq, lq), cr = okContrast(hexOk(c.letter), hexOk(c.box));
        nCol++; const m = mud(c.box); if (m) { nMud++; mudAt = `${tone}${bg} ${c.box} L ${m[0].toFixed(3)} C/max ${m[3].toFixed(2)} h ${m[2].toFixed(0)}`; }
        if (cr < worst) { worst = cr; at = `${tone}${bg} ${c.box}/${c.letter}`; } } }
    Object.assign(P, { tone: 'light' }); _pal.clear();
    return { ms, dur: F.durSec, worst, at, tw, tk, nMud, mudAt, nCol, level: T.level_dbfs, clip: T.clip_pct, flags, h0: paletteOf(v).h0 }; }, { b64: fs.readFileSync(path.join(dir, f)).toString('base64') });
  mud.n += r.nCol; if (r.nMud) { mud.bad += r.nMud; mud.at = f + ' ' + r.mudAt; }
  const lv = +(f.match(/_t\d_(-?\d+)_/) || [])[1];
  if (lv === -40 && !/quiet/.test(r.flags)) lvBad.push(`${f}: ${r.level.toFixed(1)} dBFS, no quiet flag`);
  if (lv === -25 && r.flags) lvBad.push(`${f}: ${r.level.toFixed(1)} dBFS, flags ${r.flags}`);
  if (lv === -10 && !/clipped/.test(r.flags)) lvBad.push(`${f}: clip ${r.clip.toFixed(3)} %, no clipped flag`);
  lvSeen[lv] = (lvSeen[lv] || 0) + 1;
  if (!(r.tw <= tWorst)) { tWorst = r.tw; tAt = f + ' ' + r.tk; }
  if (r.worst < worst) { worst = r.worst; worstAt = f + ' ' + r.at; }
  const per30 = r.ms / r.dur * 30; maxMs = Math.max(maxMs, per30); if (per30 >= 1000) slow++;
}
check(worst >= 4.5, `letter contrast: lowest ${worst.toFixed(2)}:1 over ${wavs.length} voices × 6 papers × 75 moment colours (${worstAt})`);
check(tWorst <= 0.01, `traits: page vs lean.mjs on the same frames, worst ${(tWorst * 100).toFixed(4)} % (${tAt})`);
check(mud.bad === 0, `no muddy colour: ${mud.bad} of ${mud.n} palette colours (${wavs.length} voices × 3 colours + 75 moment variants × 6 papers) ${mud.at}`);
{ const th = await page.evaluate(() => { const bad = []; let n = 0;   // the lightest / darkest, narrowest / widest voice
    const fake = (f0, iqr) => ({ feat: {}, uid: -2, traits: { v: TRAITS_V, f0st: st100(f0), f0iqr: iqr } });
    for (const v of [fake(80, 0.8), fake(80, 4), fake(300, 0.8), fake(300, 4)])
    for (const tone of ['light', 'dark']) for (let h = 0; h < 360; h += 1) { Object.assign(P, { tone, hueMode: 'theme', themeHue: h }); _pal.clear(); const pal = paletteOf(v);
      for (let k = 0; k < 3; k++) for (let fq = 0; fq < 5; fq++) for (let lq = 0; lq < 5; lq++) { const [L, C, hh] = hexOk(pal.nud(k, fq, lq).box); n++;
        if (hh >= 50 && hh <= 130 && (L < 0.80 || C < 0.75 * maxChroma(L, hh))) bad.push(`${tone} theme ${h}°: L ${L.toFixed(3)} h ${hh.toFixed(0)}`); } }
    Object.assign(P, JSON.parse(JSON.stringify(DEFAULTS))); _pal.clear(); return { n, bad }; });
  check(th.bad.length === 0, `no muddy colour with a Theme hue: ${th.bad.length} of ${th.n} (0–359° × 75 variants × light / dark × lowest / highest, narrowest / widest voice) ${th.bad.slice(0, 3).join(' | ')}`); }
check(lvBad.length === 0 && lvSeen[-40] && lvSeen[-25] && lvSeen[-10], `level flags: −40 dBFS takes quiet (${lvSeen[-40] || 0}), −25 none (${lvSeen[-25] || 0}), −10 clipped (${lvSeen[-10] || 0}) ${lvBad.slice(0, 3).join(' | ')}`);
check(slow === 0, `compute: analyse + traits ≤ ${Math.round(maxMs)} ms per 30 s of audio (limit 1000)`);
check(errs.length === 0, 'no page errors ' + errs.join(' | '));
await browser.close(); await srv.close();
console.log(fails ? `${fails} failed` : 'all passed'); process.exit(fails ? 1 : 0);
