// v15.2 recording level guard, end to end (dev only): Chromium's fake microphone plays a synthetic WAV into the page's own
// recorder (getUserMedia → ScriptProcessor PCM), and the badge, the saved traits and the flags are read back.
//   node tools/v15/recguard.mjs <wav dir> [--page index.html]       (~40 s; WAVs from research/voice-identity/tools/wavs.mjs)
// quiet  take 1 at −40 dBFS  → badge "Too quiet", saved level_dbfs < CONFIG.LEVEL.quiet, 'quiet' flag in the readout
// normal take 1 at −25 dBFS  → no warning, no flag, level within 4 dB of what the page measures on the file itself
// loud   take 1 at −10 dBFS  → badge "Too loud: clipping", clip_pct > CONFIG.LEVEL.clipPct, 'clipped' flag
import fs from 'node:fs';
import path from 'node:path';
import { loadPlaywright, serveDocs, watchErrors } from '../shape/browser.mjs';
const dir = process.argv[2], pageName = process.argv.includes('--page') ? process.argv[process.argv.indexOf('--page') + 1] : 'v15-voice.html';
const wavs = fs.readdirSync(dir).filter(f => f.endsWith('.wav')), pick = s => path.join(dir, wavs.find(f => f.startsWith(s)));
const { chromium } = loadPlaywright(), srv = await serveDocs();
let fails = 0; const check = (ok, msg) => { console.log((ok ? 'ok   ' : 'FAIL ') + msg); if (!ok) fails++; };
const cases = [['quiet', 'mid-f_t1_-40_30s'], ['normal', 'mid-f_t1_-25_30s'], ['loud', 'mid-f_t1_-10_30s']];
for (const [kind, name] of cases) {
  const browser = await chromium.launch({ args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream', `--use-file-for-fake-audio-capture=${pick(name)}`,
    '--autoplay-policy=no-user-gesture-required'] });
  const page = await browser.newPage({ viewport: { width: 1300, height: 900 } }), errs = watchErrors(page);
  await page.goto(srv.url + '/' + pageName);
  await page.evaluate(async () => { localStorage.clear(); for (const r of await VoiceStore.list()) await VoiceStore.remove(r.id); });
  await page.reload({ waitUntil: 'load' }); await page.waitForFunction(() => typeof state !== 'undefined' && state.ready, null, { timeout: 60000 });
  await page.evaluate(() => { P.autoplay = false; P.asrAuto = false; });
  await page.click('#btnRecEmpty');
  await page.waitForTimeout(9000);
  const badge = await page.evaluate(() => ({ text: $('recBadge').innerText, live: state.live && state.live.traits && { level: state.live.traits.level_dbfs, clip: state.live.traits.clip_pct, vs: state.live.traits.voicedSec } }));
  await page.evaluate(() => toggleRecord());
  await page.waitForFunction(() => state.voices.length > 0 && state.voices[state.current].id, null, { timeout: 20000 });
  await page.waitForTimeout(300);
  const saved = await page.evaluate(async () => { const v = state.voices[state.current], T = v.traits, rec = (await VoiceStore.list()).find(r => r.id === v.id);
    return { level: T.level_dbfs, noise: T.noise_dbfs, clip: T.clip_pct, flags: levelFlags(T).map(f => f[0]), note: $('provNote').innerText, stored: rec && rec.traits && rec.traits.level_dbfs != null && rec.traits.clip_pct != null }; });
  // the same file through the page's file path (decode → analyse → traits), for the level the recording should show
  const file = await page.evaluate(async b64 => { const bin = Uint8Array.from(atob(b64), c => c.charCodeAt(0)), buf = await actx().decodeAudioData(bin.buffer);
    const T = leanTraits(analyse(await toMono16k(buf))); return { level: T.level_dbfs, clip: clipPct(buf) }; }, fs.readFileSync(pick(name)).toString('base64'));
  const L = await page.evaluate(() => CONFIG.LEVEL);
  console.log(`  ${kind}: badge "${badge.text.replace(/\n/g, ' / ')}" · saved ${saved.level.toFixed(1)} dBFS (noise ${saved.noise.toFixed(1)}), clip ${saved.clip.toFixed(3)} % · file ${file.level.toFixed(1)} dBFS, clip ${file.clip.toFixed(3)} %`);
  const quietB = /Too quiet/.test(badge.text), loudB = /Too loud: clipping/.test(badge.text), lvl = /level −?\d+ dBFS/.test(badge.text);
  if (kind === 'quiet') check(quietB && !loudB && lvl && saved.level < L.quiet && saved.flags.includes('quiet') && /QUIET|quiet/.test(saved.note), 'quiet take: badge "Too quiet", saved level under the threshold, quiet flag in the readout');
  if (kind === 'normal') check(!quietB && !loudB && lvl && !saved.flags.length && Math.abs(saved.level - file.level) < 4, 'normal take: no warning, no flag, level ≈ the file\'s');
  if (kind === 'loud') check(loudB && saved.clip > L.clipPct && saved.flags.includes('clipped'), 'loud take: badge "Too loud: clipping", clip_pct over the limit, clipped flag');
  check(saved.stored, `${kind}: level_dbfs and clip_pct stored with the traits`);
  check(errs.length === 0, `${kind}: no page errors ${errs.join(' | ')}`);
  await browser.close();
}
await srv.close();
console.log(fails ? `${fails} failed` : 'all passed'); process.exit(fails ? 1 : 0);
