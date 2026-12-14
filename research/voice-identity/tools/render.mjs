// Research render harness (dev only, not served). Loads docs/v14-stack.html (the v14 tool) headlessly, decodes WAVs (from the
// scratchpad, never committed), and renders posters with the page's own renderer at given growth progress.
//   node render.mjs job.json
// job = { out: 'sheet.png' | null, vectors: 'vec.json' | null, cols, cellW = 220, scale = 1, type = false,
//         tiles: dir | null (one JPEG per render),
//         cells: [{ wav, label, params: {}, proto: false, traits: {...}, progress: [1] }] }
// A cell with proto = true is drawn by tools/proto-organism.js (the proposed mapping) instead of the current organism;
// palette = true colours the highlight boxes with the proposed speaker palette (palette.mjs).
// vectors: each render is also reduced to a 24 x 34 grey image (ink coverage) for the similarity measurements.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadPlaywright, serveDocs } from '../../../tools/shape/browser.mjs';

const HERE = path.dirname(fileURLToPath(import.meta.url));
const job = Object.assign({ cols: 4, cellW: 220, scale: 1, type: false }, JSON.parse(fs.readFileSync(process.argv[2], 'utf8')));
const { chromium } = loadPlaywright();
const srv = await serveDocs(), b = await chromium.launch(), pg = await b.newPage({ viewport: { width: 1200, height: 900 } });
const errs = []; pg.on('pageerror', e => errs.push(e.message));
await pg.goto(srv.url + '/v14-stack.html');   // the v14 tool (index.html is v15)
await pg.waitForFunction(() => typeof state !== 'undefined' && state.voices.length > 0 && typeof P5 !== 'undefined', null, { timeout: 90000 });
await pg.addScriptTag({ content: fs.readFileSync(path.join(HERE, 'proto-organism.js'), 'utf8') });
{ // the palette proposal (palette.mjs) as a browser script: window.VPAL
  let src = fs.readFileSync(path.join(HERE, 'palette.mjs'), 'utf8');
  src = src.slice(0, src.indexOf('if (process.argv[2])')).replace(/^import .*$/m, '').replace(/^export /gm, '');
  await pg.addScriptTag({ content: `window.VPAL = (() => { ${src}; return { speakerPalette, hex, momentNudge }; })();` });
}
await pg.evaluate(() => { window.__origBoxColors = boxColors; });
await pg.evaluate(() => { window.__origBloom = simBloom; window.__base = { ...P }; window.__cache = {}; });
const results = [];
for (const [ci, c] of job.cells.entries()) {
  const b64 = fs.readFileSync(c.wav).toString('base64');
  const r = await pg.evaluate(async ({ c, b64, job }) => {
    if (!__cache[c.wav]) { const bin = Uint8Array.from(atob(b64), ch => ch.charCodeAt(0));
      await addVoice(await actx().decodeAudioData(bin.buffer), c.label || c.wav); __cache[c.wav] = state.voices[state.voices.length - 1]; }
    stop(true); state.current = state.voices.indexOf(__cache[c.wav]); state.variation = c.variation || 0;
    Object.assign(P, __base, { dust: 0 }, c.params || {});
    window.__growth = c.growth || ''; if (c.proto) { window.__traits = c.traits; simBloom = simVoiceBody; P.mode = 'bloom'; } else simBloom = __origBloom;
    boxColors = __origBoxColors;
    if (c.palette) {          // proposed palette: colour = pitch third against the speaker's own median (+-1 st), letter = its complement
      const dark = hexLab(tone(activeVoices()[0]).bg)[0] < 50, pal = VPAL.speakerPalette(c.traits, dark ? 'dark' : 'light');
      const cols = pal.cols.map(x => [VPAL.hex(x.box), VPAL.hex(x.letter)]);
      boxColors = (F, gp, fi) => { const p = F.pitchN[fi] * 9, k = p < -1 ? 0 : p > 1 ? 2 : 1; return [cols[k][0], null, cols[k][1]]; };
    }
    simCache = { key: '', dots: null };
    const W = job.cellW * job.scale, H = Math.round(W * Math.SQRT2), out = [];
    for (const p of c.progress || [1]) {
      const cv = document.createElement('canvas'); cv.width = W; cv.height = H; const ctx = cv.getContext('2d');
      const v = activeVoices()[0], col = tone(v);
      ctx.fillStyle = col.bg; ctx.fillRect(0, 0, W, H);
      drawDots(ctx, getDots(), W, col.fg, -1, p);
      if (job.type) drawType(ctx, W, H, col, v, seedFor([v]));
      // 24 x 34 ink coverage (0 = paper, 1 = full ink)
      const sm = document.createElement('canvas'); sm.width = 24; sm.height = 34; const sx = sm.getContext('2d');
      sx.imageSmoothingEnabled = true; sx.imageSmoothingQuality = 'high'; sx.drawImage(cv, 0, 0, 24, 34);
      const d = sx.getImageData(0, 0, 24, 34).data, bg = parseInt(col.bg.slice(1, 3), 16), fg = parseInt(col.fg.slice(1, 3), 16), vec = [];
      for (let k = 0; k < d.length; k += 4) vec.push(Math.max(0, Math.min(1, (d[k] - bg) / (fg - bg))));
      out.push({ p, png: job.out ? cv.toDataURL('image/png') : null, jpg: job.tiles ? cv.toDataURL('image/jpeg', 0.8) : null, vec });
    }
    simBloom = __origBloom; boxColors = __origBoxColors;
    return out;
  }, { c, b64, job });
  results.push({ ...c, renders: r });
  process.stderr.write(`${ci + 1}/${job.cells.length} ${c.label || ''}\n`);
}
// tiles: each render also written as its own JPEG (tiles/<cell index>-<progress>.jpg), e.g. for the UI mockup
if (job.tiles) { fs.mkdirSync(job.tiles, { recursive: true });
  results.forEach((c, i) => c.renders.forEach(x => fs.writeFileSync(path.join(job.tiles, `${i}-${Math.round(x.p * 100)}.jpg`), Buffer.from(x.jpg.split(',')[1], 'base64')))); }
if (job.vectors) fs.writeFileSync(job.vectors, JSON.stringify(results.map(({ renders, traits, ...c }) => ({ ...c, renders: renders.map(x => ({ p: x.p, vec: x.vec })) }))));
if (job.out) {
  // contact sheet: one tile per (cell, progress), labels underneath
  const tiles = results.flatMap(c => c.renders.map(x => ({ png: x.png, label: (c.label || '') + (c.renders.length > 1 ? ` ${Math.round(x.p * 100)}%` : '') })));
  const url = await pg.evaluate(async ({ tiles, job }) => {
    const cw = job.cellW, ch = Math.round(cw * Math.SQRT2), cols = job.cols, rows = Math.ceil(tiles.length / cols), lh = 18;
    const s = document.createElement('canvas'); s.width = cols * cw; s.height = rows * (ch + lh); const x = s.getContext('2d');
    x.fillStyle = '#fff'; x.fillRect(0, 0, s.width, s.height); x.font = '12px monospace'; x.fillStyle = '#000';
    for (let i = 0; i < tiles.length; i++) {
      const im = new Image(); im.src = tiles[i].png; await im.decode();
      const X = (i % cols) * cw, Y = Math.floor(i / cols) * (ch + lh);
      x.drawImage(im, X, Y, cw, ch); x.fillStyle = '#000'; x.fillText(tiles[i].label, X + 3, Y + ch + 13);
      x.strokeStyle = '#ccc'; x.strokeRect(X + 0.5, Y + 0.5, cw - 1, ch - 1);
    }
    return s.toDataURL('image/jpeg', 0.82);
  }, { tiles, job });
  fs.writeFileSync(job.out, Buffer.from(url.split(',')[1], 'base64'));
}
console.log(job.out || '', job.vectors || '', errs.length ? 'PAGE ERRORS: ' + errs.join(' | ') : 'no page errors');
await b.close(); await srv.close();
