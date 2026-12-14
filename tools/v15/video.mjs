// Real video export vs PNG (dev only): node tools/v15/video.mjs some.wav [out dir] [--page v15-voice.html]
// Loads the page in headless Chromium, adds the clip, runs the page's own exportVideo() (canvas.captureStream +
// MediaRecorder, as the Export ▸ Video button), catches the file it would download, decodes it with ffmpeg and compares
// its LAST frame with renderFull() (the PNG path) at the same size: mean |Δ| (/255) and % of pixels off by > 8/255.
// The video frame has codec loss (VP8/VP9 / H.264), so the bound is looser than the canvas test in tests.mjs.
import fs from 'node:fs';
import path from 'node:path';
import { execFileSync } from 'node:child_process';
import { loadPlaywright, serveDocs, watchErrors } from '../shape/browser.mjs';
const wav = process.argv[2], outDir = process.argv[3] && !process.argv[3].startsWith('--') ? process.argv[3] : fs.mkdtempSync('/tmp/v15-video-');
const pageName = process.argv.includes('--page') ? process.argv[process.argv.indexOf('--page') + 1] : 'v15-voice.html';
fs.mkdirSync(outDir, { recursive: true });
const { chromium } = loadPlaywright(), srv = await serveDocs();
const browser = await chromium.launch({ args: ['--autoplay-policy=no-user-gesture-required'] });
const page = await browser.newPage({ viewport: { width: 1300, height: 950 } }), errs = watchErrors(page);
await page.goto(srv.url + '/' + pageName); await page.waitForFunction(() => typeof state !== 'undefined' && state.ready, null, { timeout: 60000 });
const r = await page.evaluate(async b64 => {
  const bin = Uint8Array.from(atob(b64), c => c.charCodeAt(0));
  await addVoice(await actx().decodeAudioData(bin.buffer), 'video test'); state.current = state.voices.length - 1;
  Object.assign(P, { autoplay: false, outline: true, outlineLive: true, captions: 'off', glow: 0.3, pulse: 0, liveSpec: false });
  refreshVoiceUI();
  const supported = typeof MediaRecorder !== 'undefined' && !!P5.canvas.captureStream;
  if (!supported) return { supported };
  const got = new Promise(res => { window.download = (blob, name) => res({ blob, name }); });
  exportVideo();
  const { blob, name } = await Promise.race([got, new Promise((_, rej) => setTimeout(() => rej(new Error('no video after 60 s')), 60000))]);
  const buf = new Uint8Array(await blob.arrayBuffer()); let s = ''; for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode(...buf.subarray(i, i + 0x8000));
  // the PNG path at the canvas's pixel size
  const cv = P5.canvas, o = document.createElement('canvas'); o.width = cv.width; o.height = cv.height; const x = o.getContext('2d');
  x.scale(cv.width / P5.width, cv.height / P5.height); renderFull(x, P5.width, P5.height);
  return { supported, name, type: blob.type, size: blob.size, b64: btoa(s), png: o.toDataURL('image/png'), w: cv.width, h: cv.height };
}, fs.readFileSync(wav).toString('base64'));
if (!r.supported) { console.log('MediaRecorder / captureStream not available in this headless Chromium'); process.exit(2); }
const vid = path.join(outDir, r.name), png = path.join(outDir, 'renderFull.png');
fs.writeFileSync(vid, Buffer.from(r.b64, 'base64')); fs.writeFileSync(png, Buffer.from(r.png.split(',')[1], 'base64'));
// decode every frame (MediaRecorder WebM has no duration / cues, so seek-from-end is unreliable), keep the last
const fdir = path.join(outDir, 'frames'); fs.rmSync(fdir, { recursive: true, force: true }); fs.mkdirSync(fdir);
execFileSync('ffmpeg', ['-v', 'quiet', '-i', vid, '-vsync', '0', '-pix_fmt', 'rgb24', path.join(fdir, '%05d.png')]);
const frames = fs.readdirSync(fdir).sort(), last = path.join(fdir, frames[frames.length - 1]);
const probe = execFileSync('ffprobe', ['-v', 'error', '-select_streams', 'v:0', '-show_entries', 'stream=codec_name,width,height', '-of', 'csv=p=0', vid]).toString().trim();
// compare in the page (same decoder for both PNGs)
const cmp = await page.evaluate(async ({ a, b }) => {
  const load = async u => { const im = new Image(); im.src = u; await im.decode(); const c = document.createElement('canvas'); c.width = im.width; c.height = im.height; const x = c.getContext('2d'); x.drawImage(im, 0, 0); return { w: im.width, h: im.height, d: x.getImageData(0, 0, im.width, im.height).data }; };
  const A = await load(a), B = await load(b); if (A.w !== B.w || A.h !== B.h) return { sizeMismatch: [A.w, A.h, B.w, B.h] };
  let sum = 0, big = 0; for (let k = 0; k < A.d.length; k += 4) { let m = 0; for (let j = 0; j < 3; j++) { const d = Math.abs(A.d[k + j] - B.d[k + j]); sum += d; m = Math.max(m, d); } if (m > 8) big++; }
  return { mad: sum / (A.d.length / 4 * 3), big: big / (A.d.length / 4) };
}, { a: 'data:image/png;base64,' + fs.readFileSync(last).toString('base64'), b: r.png });
// codec loss vs content: the same comparison after a 4× area downscale (grain-level detail averaged out, layout kept),
// and the last two frames against each other (0 = the video had stopped changing)
const raw = (f, w, h) => execFileSync('ffmpeg', ['-v', 'error', '-i', f, '-vf', `scale=${w}:${h}:flags=area`, '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-'], { maxBuffer: 1 << 28 });
const diff = (a, b) => { let s = 0, big = 0; for (let k = 0; k < a.length; k += 3) { let m = 0; for (let j = 0; j < 3; j++) { const d = Math.abs(a[k + j] - b[k + j]); s += d; m = Math.max(m, d); } if (m > 8) big++; } return { mad: +(s / a.length).toFixed(3), big: +(big / (a.length / 3)).toFixed(4) }; };
const w4 = Math.round(r.w / 4), h4 = Math.round(r.h / 4);
const down4 = diff(raw(last, w4, h4), raw(png, w4, h4));
const lastTwo = frames.length > 1 ? diff(raw(path.join(fdir, frames[frames.length - 2]), r.w, r.h), raw(last, r.w, r.h)) : null;
// codec baseline: the PNG itself as a 2 s VP9 clip at the same 8 Mbit/s and 4:2:0, decoded, last frame vs the PNG
let baseline = null;
try { const bv = path.join(outDir, 'baseline.webm'), bp = path.join(outDir, 'baseline-last.png');
  execFileSync('ffmpeg', ['-v', 'quiet', '-y', '-loop', '1', '-i', png, '-t', '2', '-r', '30', '-c:v', 'libvpx-vp9', '-b:v', '8M', '-pix_fmt', 'yuv420p', bv]);
  execFileSync('ffmpeg', ['-v', 'quiet', '-y', '-sseof', '-0.2', '-i', bv, '-update', '1', '-frames:v', '1', bp]);
  baseline = { full: diff(raw(bp, r.w, r.h), raw(png, r.w, r.h)), down4: diff(raw(bp, w4, h4), raw(png, w4, h4)) }; } catch (e) { baseline = 'ffmpeg libvpx-vp9 not available'; }
const full = diff(raw(last, r.w, r.h), raw(png, r.w, r.h));
console.log(JSON.stringify({ file: vid, mime: r.type, bytes: r.size, codec: probe, frames: frames.length, lastFrame: last, png, canvas: [r.w, r.h],
  full, down4, lastTwoFrames: lastTwo, codecBaseline_PNGthroughVP9: baseline }, null, 1));
void cmp;
console.log(errs.length ? 'PAGE ERRORS: ' + errs.join(' | ') : 'no page errors');
await browser.close(); await srv.close();
