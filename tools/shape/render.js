// Voice Shape contact sheet (dev tool, not served): the 6 synthetic speakers x whisper / normal / shout, the same take
// at -45 / -25 / -10 dBFS. Stills are computed here with the page's own modules (docs/shape/*.js, pure) and drawn by
// the page's drawPoster in headless Chromium, so fonts, glyphs and colours are what the page shows.
//
//   node tools/shape/render.js [out.png] [--glyphs ipa|geo|none] [--colour triad|cont] [--dur 20] [--cell 420]
//                              [--density 1] [--files a.wav b.wav ...]   (--files: one row per file, normal level only)
//
// Needs Playwright (pre-installed in Claude Code cloud sessions). Don't commit the PNG.
const fs = require('fs'), path = require('path'), http = require('http'), os = require('os'), { execSync } = require('child_process');
const DOCS = path.join(__dirname, '..', '..', 'docs');
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.woff2': 'font/woff2', '.css': 'text/css' };

function playwright() {
  try { return require('playwright'); } catch (e) { /* not local */ }
  return require(path.join(execSync('npm root -g', { encoding: 'utf8' }).trim(), 'playwright'));
}
function args() {
  const a = process.argv.slice(2), o = { out: path.join(os.tmpdir(), 'voice-shape-sheet.png'), glyphs: 'ipa', colour: 'triad', dur: 20, cell: 420, density: 1, files: [] };
  for (let i = 0; i < a.length; i++) {
    if (a[i] === '--files') { while (a[i + 1] && !a[i + 1].startsWith('--')) o.files.push(a[++i]); }
    else if (a[i].startsWith('--')) { const k = a[i].slice(2), v = a[++i]; o[k] = ['dur', 'cell', 'density'].includes(k) ? +v : v; }
    else o.out = a[i];
  }
  return o;
}
function readWav(f) {      // 16-bit / 32-bit float PCM wav -> mono Float32Array (must be 48 kHz)
  const b = fs.readFileSync(f);
  let o = 12, fmt = null, data = null;
  while (o + 8 <= b.length) { const id = b.toString('ascii', o, o + 4), n = b.readUInt32LE(o + 4); if (id === 'fmt ') fmt = o + 8; if (id === 'data') { data = [o + 8, n]; break; } o += 8 + n + (n & 1); }
  const code = b.readUInt16LE(fmt), ch = b.readUInt16LE(fmt + 2), sr = b.readUInt32LE(fmt + 4), bits = b.readUInt16LE(fmt + 14);
  if (sr !== 48000) throw new Error(`${f}: ${sr} Hz; resample to 48 kHz first (or drop it on the page)`);
  const bps = bits / 8, n = Math.floor(data[1] / (bps * ch)), x = new Float32Array(n);
  for (let i = 0; i < n; i++) for (let c = 0; c < ch; c++) {
    const p = data[0] + (i * ch + c) * bps;
    x[i] += (code === 3 ? b.readFloatLE(p) : bits === 16 ? b.readInt16LE(p) / 32768 : b.readInt32LE(p) / 2147483648) / ch;
  }
  return x;
}

(async () => {
  const o = args();
  const S = await import('./synth.mjs');
  const D = await import('../../docs/shape/dsp.js');
  const Fm = await import('../../docs/shape/form.js');
  const cells = [];
  const still = (x, label) => {
    const { frames } = D.analyseSignal(x, { floor: D.fileFloor(x) });
    const E = Fm.renderStill(frames, { density: o.density });
    const est = E.est, r = Math.sqrt(E.pts.reduce((s, q) => s + q.x * q.x + q.y * q.y, 0) / E.pts.length);
    cells.push({
      label, sub: `F0 ${est.raw.f0.toFixed(0)} Hz · N ${E.N} · rms r ${r.toFixed(2)} · m ${E.form.m.toFixed(1)} μ ${E.form.mu.toFixed(1)}`,
      E: { k: E.k, still: true, pts: E.pts.map(q => ({ x: q.x, y: q.y, ipa: q.ipa, geo: q.geo, tri: q.tri, cont: q.cont, born: q.born, retire: -1 })) },
    });
    process.stdout.write('.');
  };
  let cols;
  if (o.files.length) { cols = Math.min(3, o.files.length); for (const f of o.files) still(readWav(f), path.basename(f)); }
  else {
    cols = 3;
    S.SPEAKERS.forEach((spk, si) => {
      for (const [name, level] of [['whisper', -45], ['normal', -25], ['shout', -10]]) still(S.take(spk, { seed: 100 + si, dur: o.dur, level }), `${spk.name || 'speaker ' + si} · ${name} ${level} dBFS`);
    });
  }
  process.stdout.write('\n');

  const server = http.createServer((req, res) => {
    const f = path.join(DOCS, decodeURIComponent(req.url.split('?')[0]).replace(/\/$/, '/index.html'));
    if (!f.startsWith(DOCS) || !fs.existsSync(f)) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(res);
  }).listen(0);
  const browser = await playwright().chromium.launch();
  try {
    const page = await browser.newPage(), errs = [];
    page.on('pageerror', e => errs.push(e.message));
    await page.goto(`http://localhost:${server.address().port}/shape/`);
    await page.waitForFunction(() => window.voiceShape && window.voiceShape.st.fontsReady, null, { timeout: 30000 });
    const url = await page.evaluate(({ cells, cols, cw, glyphs, colour }) => {
      const scale = 2, W = cw * scale, H = Math.round(W * Math.SQRT2), lab = 44 * scale, rows = Math.ceil(cells.length / cols);
      const sheet = document.createElement('canvas'); sheet.width = cols * W; sheet.height = rows * (H + lab);
      const g = sheet.getContext('2d'), cell = document.createElement('canvas'); cell.width = W; cell.height = H;
      g.fillStyle = '#fff'; g.fillRect(0, 0, sheet.width, sheet.height);
      cells.forEach((c, n) => {
        voiceShape.drawPoster(cell.getContext('2d'), W, H, c.E, { glyphs, colour });
        const ox = (n % cols) * W, oy = Math.floor(n / cols) * (H + lab);
        g.drawImage(cell, ox, oy);
        g.strokeStyle = '#ddd'; g.strokeRect(ox + 0.5, oy + 0.5, W - 1, H - 1);
        g.fillStyle = '#222'; g.font = `${13 * scale}px sans-serif`; g.textAlign = 'left'; g.fillText(c.label, ox + 8, oy + H + 18 * scale);
        g.fillStyle = '#777'; g.font = `${11 * scale}px sans-serif`; g.fillText(c.sub, ox + 8, oy + H + 35 * scale);
      });
      return sheet.toDataURL('image/png');
    }, { cells, cols, cw: o.cell, glyphs: o.glyphs, colour: o.colour });
    fs.writeFileSync(o.out, Buffer.from(url.split(',')[1], 'base64'));
    if (errs.length) console.error('page errors:', errs);
    console.log('wrote', o.out);
  } finally { await browser.close(); server.close(); }
})().catch(e => { console.error(e); process.exit(1); });
