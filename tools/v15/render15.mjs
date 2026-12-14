// v15 render harness (dev only, not served): loads docs/v15-voice.html headlessly, decodes WAVs (kept outside the repo,
// never committed) and renders posters with the page's own code at given growth progress.
//   node tools/v15/render15.mjs job.json
// job = { out: 'sheet.jpg' | null, vectors: 'vec.json' | null, cols, cellW = 220, scale = 1, full = false (renderFull:
//         type, outline, colour), mono = true (ink-only grain, for the ID vectors), base: {P overrides for all cells},
//         config: {CONFIG overrides, one level deep, e.g. { SHAPE: { soft: [0.004, 0.1] } }} (dev experiments),
//         cells: [{ wav, label, params: {}, config: {}, progress: [1] }] }
// vectors: each render reduced to a 24 x 34 grey image (ink coverage), as research/voice-identity/tools/render.mjs,
// plus the page's traits and timings per cell (traits, ms: analyse + traits, simMs).
import fs from 'node:fs';
import { loadPlaywright, serveDocs } from '../shape/browser.mjs';

const job = Object.assign({ cols: 4, cellW: 220, scale: 1, full: false, mono: true, base: {}, page: 'v15-voice.html' }, JSON.parse(fs.readFileSync(process.argv[2], 'utf8')));
const { chromium } = loadPlaywright();
const srv = await serveDocs(), b = await chromium.launch(), pg = await b.newPage({ viewport: { width: 1200, height: 900 } });
const errs = []; pg.on('pageerror', e => errs.push(e.message));
await pg.goto(srv.url + '/' + job.page);
await pg.waitForFunction(() => typeof state !== 'undefined' && state.ready && typeof P5 !== 'undefined', null, { timeout: 90000 });
await pg.evaluate(() => { window.__base = JSON.parse(JSON.stringify(DEFAULTS)); window.__cache = {}; window.__cfg0 = JSON.parse(JSON.stringify(CONFIG)); });
const results = [];
for (const [ci, c] of job.cells.entries()) {
  const b64 = fs.readFileSync(c.wav).toString('base64');
  const r = await pg.evaluate(async ({ c, b64, job }) => {
    let ms = null;
    if (!__cache[c.wav]) { const bin = Uint8Array.from(atob(b64), ch => ch.charCodeAt(0));
      const buf = await actx().decodeAudioData(bin.buffer), t0 = performance.now(), mono = await toMono16k(buf), t1 = performance.now();
      const F = analyse(mono), t2 = performance.now(), T = leanTraits(F), t3 = performance.now();
      ms = { decode: t1 - t0, analyse: t2 - t1, traits: t3 - t2, dur: F.durSec };
      await addVoice(buf, c.label || c.wav); __cache[c.wav] = state.voices[state.voices.length - 1]; }
    stop(true); state.current = state.voices.indexOf(__cache[c.wav]);
    if (job.config || c.config || window.__cfgDirty) {      // restore CONFIG, then apply the job's and the cell's overrides
      for (const k in __cfg0) if (__cfg0[k] && typeof __cfg0[k] === 'object' && !Array.isArray(__cfg0[k])) Object.assign(CONFIG[k], JSON.parse(JSON.stringify(__cfg0[k]))); else CONFIG[k] = JSON.parse(JSON.stringify(__cfg0[k]));
      for (const o of [job.config, c.config]) for (const [k, v] of Object.entries(o || {})) if (v && typeof v === 'object' && !Array.isArray(v)) Object.assign(CONFIG[k], v); else CONFIG[k] = v;
      window.__cfgDirty = !!(job.config || c.config); _simCache.clear(); }
    Object.assign(P, JSON.parse(JSON.stringify(__base)), job.mono ? { voicePalette: false, colorMode: 'mono', marks: 'dots', showMarks: true, tone: 'light', dust: 0 } : {}, job.base || {}, c.params || {});
    P.drivers = { ...allDrivers(), ...((job.base || {}).drivers || {}), ...((c.params || {}).drivers || {}) };
    const s0 = performance.now(); getDots(); const simMs = performance.now() - s0;
    const W = job.cellW * job.scale, H = Math.round(W * Math.SQRT2), out = [], v = activeVoices()[0];
    for (const p of c.progress || [1]) {
      const cv = document.createElement('canvas'); cv.width = W; cv.height = H; const ctx = cv.getContext('2d');
      const col = tone(v);
      if (job.full && p >= 1) renderFull(ctx, W, H);
      else { ctx.fillStyle = col.bg; ctx.fillRect(0, 0, W, H); drawDots(ctx, getDots(), W, col.fg, -1, p); if (job.full) drawType(ctx, W, H, col, v); }
      const sm = document.createElement('canvas'); sm.width = 24; sm.height = 34; const sx = sm.getContext('2d');
      sx.imageSmoothingEnabled = true; sx.imageSmoothingQuality = 'high'; sx.drawImage(cv, 0, 0, 24, 34);
      const d = sx.getImageData(0, 0, 24, 34).data, bg = parseInt(col.bg.slice(1, 3), 16), fg = parseInt(col.fg.slice(1, 3), 16), vec = [];
      for (let k = 0; k < d.length; k += 4) vec.push(Math.max(0, Math.min(1, (d[k] - bg) / (fg - bg))));
      out.push({ p, png: job.out ? cv.toDataURL('image/png') : null, vec });
    }
    const T = traitsOf(v), pal = paletteOf(v);
    return { out, traits: T, u: rawU(T), hue: pal.h0, hex: pal.hex, ms, simMs };
  }, { c, b64, job });
  results.push({ ...c, renders: r.out, traits: r.traits, u: r.u, hue: r.hue, hex: r.hex, ms: r.ms, simMs: r.simMs });
  process.stderr.write(`${ci + 1}/${job.cells.length} ${c.label || ''}\r`);
}
if (job.vectors) fs.writeFileSync(job.vectors, JSON.stringify(results.map(({ renders, ...c }) => ({ ...c, renders: renders.map(x => ({ p: x.p, vec: x.vec })) }))));
if (job.out) {
  const tiles = results.flatMap(c => c.renders.map(x => ({ png: x.png, label: (c.label || '') + (c.renders.length > 1 ? ` ${Math.round(x.p * 100)}%` : '') })));
  const url = await pg.evaluate(async ({ tiles, job }) => {
    const cw = job.cellW, ch = Math.round(cw * Math.SQRT2), cols = job.cols, rows = Math.ceil(tiles.length / cols), lh = 16;
    const s = document.createElement('canvas'); s.width = cols * cw; s.height = rows * (ch + lh); const x = s.getContext('2d');
    x.fillStyle = '#fff'; x.fillRect(0, 0, s.width, s.height); x.font = '11px monospace';
    for (let i = 0; i < tiles.length; i++) {
      const im = new Image(); im.src = tiles[i].png; await im.decode();
      const X = (i % cols) * cw, Y = Math.floor(i / cols) * (ch + lh);
      x.drawImage(im, X, Y, cw, ch); x.fillStyle = '#000'; x.fillText(tiles[i].label, X + 3, Y + ch + 12);
      x.strokeStyle = '#ccc'; x.strokeRect(X + 0.5, Y + 0.5, cw - 1, ch - 1);
    }
    return s.toDataURL('image/jpeg', job.quality || 0.8);
  }, { tiles, job });
  fs.writeFileSync(job.out, Buffer.from(url.split(',')[1], 'base64'));
}
console.log('\n' + (job.out || ''), job.vectors || '', errs.length ? 'PAGE ERRORS: ' + errs.join(' | ') : 'no page errors');
await b.close(); await srv.close();
