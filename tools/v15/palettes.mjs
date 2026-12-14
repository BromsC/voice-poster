// v15.2 palette sheet (dev only): every voice's 3 colours + their loudness variants as swatches, on light and dark paper,
// with hue / L / C printed, next to the same voice's v15.1 colours (from git: docs/v15-voice.html at --old <rev>).
//   node tools/v15/palettes.mjs <wav dir> out.jpg [--old 4aa0519] [--suffix _t1_-25_40s.wav]
// Red slash = muddy: OKLCH h 50–130° with L < 0.80 or C < 0.75 of the gamut maximum at that L and h (the hex as drawn).
import fs from 'node:fs';
import path from 'node:path';
import { execSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import { loadPlaywright, serveDocs, watchErrors } from '../shape/browser.mjs';
const arg = (k, d) => (process.argv.includes(k) ? process.argv[process.argv.indexOf(k) + 1] : d);
const dir = process.argv[2], out = process.argv[3], rev = arg('--old', '4aa0519'), suffix = arg('--suffix', '_t1_-25_40s.wav');
const ORDER = ['low-m', 'clear-m', 'brightlo-m', 'mid-m', 'bright-m', 'twin-b', 'breathy-m', 'dark-f', 'clear-f', 'mid-f', 'high-f', 'twin-a', 'low-f', 'breathy-f'];
const files = ORDER.map(s => [s, path.join(dir, s + suffix)]).filter(([, f]) => fs.existsSync(f));
const ROOT = path.join(path.dirname(fileURLToPath(import.meta.url)), '..', '..'), oldName = '_palettes-old.html', oldPath = path.join(ROOT, 'docs', oldName);
fs.writeFileSync(oldPath, execSync(`git -C "${ROOT}" show ${rev}:docs/v15-voice.html`));
const { chromium } = loadPlaywright(), srv = await serveDocs(), browser = await chromium.launch();
try {
  // the palettes of every voice on a page: light and dark paper, base colours + all 75 moment variants
  const palettes = async name => {
    const page = await browser.newPage(), errs = watchErrors(page);
    await page.goto(srv.url + '/' + name); await page.evaluate(async () => { for (const r of await VoiceStore.list()) await VoiceStore.remove(r.id); });
    await page.reload(); await page.waitForFunction(() => typeof state !== 'undefined' && state.ready, null, { timeout: 60000 });
    const res = [];
    for (const [spk, f] of files) res.push(await page.evaluate(async ({ b64, spk }) => {
      const bin = Uint8Array.from(atob(b64), c => c.charCodeAt(0)); await addVoice(await actx().decodeAudioData(bin.buffer), spk);
      const v = state.voices[state.voices.length - 1], o = { spk, sex: spk.endsWith('-m') ? 'm' : 'f' };
      for (const tone of ['light', 'dark']) { Object.assign(P, JSON.parse(JSON.stringify(DEFAULTS)), { tone }); _pal.clear(); const pal = paletteOf(v);
        o[tone] = { h0: pal.h0, hex: pal.hex, nud: [0, 1, 2].map(k => [0, 1, 2, 3, 4].map(l => pal.nud(k, 2, l).box)),
          all: [0, 1, 2].flatMap(k => [0, 1, 2, 3, 4].flatMap(f => [0, 1, 2, 3, 4].map(l => pal.nud(k, f, l).box))) }; }
      return o; }, { b64: fs.readFileSync(f).toString('base64'), spk }));
    if (errs.length) throw new Error(name + ': ' + errs.join(' | '));
    await page.close(); return res;
  };
  const NEW = await palettes('v15-voice.html'), OLD = await palettes(oldName);
  const page = await browser.newPage(); await page.goto(srv.url + '/v15-voice.html'); await page.waitForFunction(() => typeof state !== 'undefined' && state.ready, null, { timeout: 60000 });
  const url = await page.evaluate(async ({ NEW, OLD }) => {
    const rowH = 58, top = 92, padL = 16, nameW = 138, oldW = 3 * 15 + 8, baseW = 118, varW = 16, gap = 14, grpW = baseW + 5 * varW + gap;
    const panelW = padL + nameW + oldW + 3 * grpW + 10, W = panelW * 2, H = top + NEW.length * rowH + 40;
    const c = document.createElement('canvas'); c.width = W; c.height = H; const x = c.getContext('2d');
    const mud = hex => { const [L, C, h] = hexOk(hex); return h >= 50 && h <= 130 && (L < 0.80 || C < 0.75 * maxChroma(L, h)); };
    const slash = (X, Y, w, h) => { x.save(); x.strokeStyle = '#ff1f1f'; x.lineWidth = 2.5; x.beginPath(); x.moveTo(X + 1, Y + h - 1); x.lineTo(X + w - 1, Y + 1); x.stroke(); x.restore(); };
    let mudNew = 0, mudOld = 0;
    for (const [pi, tone] of ['light', 'dark'].entries()) {
      const X0 = pi * panelW, bg = tone === 'light' ? '#f0eee9' : '#0c0c0c', fg = tone === 'light' ? '#0e0e0e' : '#efede8', mu = tone === 'light' ? '#6a6862' : '#8a8882';
      x.fillStyle = bg; x.fillRect(X0, 0, panelW, H);
      x.fillStyle = fg; x.font = '600 17px Inter, sans-serif'; x.fillText(`v15.2 palettes · ${tone} paper`, X0 + padL, 28);
      x.font = '11px "JetBrains Mono", monospace'; x.fillStyle = mu;
      x.fillText('voice · hue of the voice      v15.1      low / mid / high pitch colour (h · L · C), each + loudness soft → loud (C 0.80 → 1.00 of max)', X0 + padL, 50);
      x.fillText('red slash = muddy (h 50–130° and L < 0.80 or C < 0.75 of the gamut maximum)', X0 + padL, 66);
      NEW.forEach((o, r) => {
        const Y = top + r * rowH, n = o[tone], od = OLD[r][tone];
        x.fillStyle = fg; x.font = '600 13px Inter, sans-serif'; x.fillText(o.spk, X0 + padL, Y + 18);
        x.font = '11px "JetBrains Mono", monospace'; x.fillStyle = mu; x.fillText(`${Math.round(n.h0)}° (was ${Math.round(od.h0)}°)`, X0 + padL, Y + 34);
        let X = X0 + padL + nameW;
        od.hex.forEach((h, k) => { x.fillStyle = h; x.fillRect(X + k * 15, Y + 4, 13, 40); if (mud(h)) slash(X + k * 15, Y + 4, 13, 40); });
        if (od.all.some(mud)) mudOld++;
        X += oldW;
        n.hex.forEach((h, k) => {
          const [L, C, hh] = hexOk(h), gx = X + k * grpW;
          x.fillStyle = h; x.fillRect(gx, Y + 4, baseW, 40); if (mud(h)) slash(gx, Y + 4, baseW, 40);
          x.fillStyle = okHex(letterFor(hexOk(h))); x.font = '600 11px "JetBrains Mono", monospace';
          x.fillText(`h ${Math.round(hh)}°`, gx + 6, Y + 19); x.font = '11px "JetBrains Mono", monospace'; x.fillText(`L ${L.toFixed(2)} C ${C.toFixed(3)}`, gx + 6, Y + 35);
          n.nud[k].forEach((vh, l) => { x.fillStyle = vh; x.fillRect(gx + baseW + 2 + l * varW, Y + 4, varW - 2, 40); if (mud(vh)) slash(gx + baseW + 2 + l * varW, Y + 4, varW - 2, 40); });
        });
        if (n.all.some(mud)) mudNew++;
      });
      x.fillStyle = mu; x.font = '11px "JetBrains Mono", monospace';
      x.fillText(`voices with a muddy colour (any of 75 moment variants): v15.1 ${mudOld - (pi ? 0 : 0)} · v15.2 ${mudNew}`, X0 + padL, H - 16);
      mudNew = 0; mudOld = 0;
    }
    return c.toDataURL('image/jpeg', 0.9);
  }, { NEW, OLD });
  fs.writeFileSync(out, Buffer.from(url.split(',')[1], 'base64'));
  console.log(out, fs.statSync(out).size, 'bytes');
  console.log(NEW.map((o, i) => `${o.spk}: ${Math.round(o.light.h0)}° ${o.light.hex.join(' ')} (v15.1 ${OLD[i].light.hex.join(' ')})`).join('\n'));
} finally { fs.unlinkSync(oldPath); await browser.close(); await srv.close(); }
