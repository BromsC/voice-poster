// Last video frame vs PNG: renders the on-screen p5 frame at the very end of playback (progress 0.9999, playing) and
// after stop() (what the video's 700 ms tail records), and compares both with renderFull() (the PNG path).
//   node finalframe.mjs some.wav
import fs from 'node:fs';
import { loadPlaywright, serveDocs } from '../../../tools/shape/browser.mjs';
const { chromium } = loadPlaywright();
const srv = await serveDocs(), b = await chromium.launch(), pg = await b.newPage({ viewport: { width: 1200, height: 900 } });
const errs = []; pg.on('pageerror', e => errs.push(e.message));
await pg.goto(srv.url + '/v14-stack.html');   // the v14 tool (index.html is v15)
await pg.waitForFunction(() => typeof state !== 'undefined' && state.voices.length > 0 && typeof P5 !== 'undefined', null, { timeout: 90000 });
const b64 = fs.readFileSync(process.argv[2]).toString('base64');
const res = await pg.evaluate(async b64 => {
  const bin = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  await addVoice(await actx().decodeAudioData(bin.buffer), 'test'); state.current = state.voices.length - 1;
  const base = { ...P }, out = {};
  const grab = () => { const c = P5.canvas, x = document.createElement('canvas'); x.width = c.width; x.height = c.height; x.getContext('2d').drawImage(c, 0, 0); return x.getContext('2d').getImageData(0, 0, x.width, x.height).data; };
  const full = () => { const c = P5.canvas, x = document.createElement('canvas'); x.width = c.width; x.height = c.height; const ctx = x.getContext('2d');
    ctx.scale(c.width / P5.width, c.height / P5.height); renderFull(ctx, P5.width, P5.height); return ctx.getImageData(0, 0, x.width, x.height).data; };
  const diff = (a, b) => { let s = 0, n = 0; for (let i = 0; i < a.length; i += 4) { const d = (Math.abs(a[i] - b[i]) + Math.abs(a[i + 1] - b[i + 1]) + Math.abs(a[i + 2] - b[i + 2])) / 3; s += d; if (d > 8) n++; } return { mad: +(s / (a.length / 4)).toFixed(2), pct: +(100 * n / (a.length / 4)).toFixed(2) }; };
  for (const [name, prm] of [['v14 defaults (Colonies)', { mode: 'bloom' }], ['v14, IPA highlights + captions', { mode: 'bloom', marks: 'ipa', colorMode: 'highlight' }],
    ['proposed: glow 0, pulse 0, no strip, captions off', { mode: 'bloom', glow: 0, pulse: 0, liveSpec: false, captions: 'off' }]]) {
    Object.assign(P, base, prm); simCache = { key: '', dots: null }; layerKey = '';
    const v = state.voices[state.current];
    // playing, at the very end
    const pp = playProgress; window.playProgress = () => 0.9999; state.playing = true; state.useEl = false; state.pulseV = 0.3;
    P5.redraw(); const end = grab();
    state.playing = false; window.playProgress = pp; layerKey = ''; P5.redraw(); const after = grab();
    const png = full();
    out[name] = { endVsPng: diff(end, png), afterStopVsPng: diff(after, png) };
  }
  return out;
}, b64);
console.log(JSON.stringify(res, null, 1), errs.length ? errs : 'no page errors');
await b.close(); await srv.close();
