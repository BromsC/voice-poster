// Headless smoke test of docs/v15-voice.html (and docs/index.html with --page index.html): a returning v14 visitor
// (voice-poster:settings with mode 'shell' + sg* keys), a saved recording without `traits` and one with v15 (version 1) traits. Loads, checks for page
// errors, clicks every button / segment / switch, checks the record got its traits. Usage: node tools/v15/smoke.mjs [--page x.html]
// v15.2: then a returning v15.1 visitor (drivers saved with chroma: false, a record with version-2 traits): no Chroma switch,
// the stale key is dropped, the record gets level_dbfs / noise_dbfs / clip_pct.
import { loadPlaywright, serveDocs, watchErrors } from '../shape/browser.mjs';
const pageName = process.argv.includes('--page') ? process.argv[process.argv.indexOf('--page') + 1] : 'v15-voice.html';
const { chromium } = loadPlaywright(), srv = await serveDocs(), browser = await chromium.launch();
const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 } }), page = await ctx.newPage(), errs = watchErrors(page);
let fails = 0; const check = (ok, msg) => { console.log((ok ? 'ok   ' : 'FAIL ') + msg); if (!ok) fails++; };
// 1. seed: v14-era settings + a stored voice without traits (written through voicestore.js on a blank page of the same origin)
await page.goto(srv.url + '/v14-stack.html', { waitUntil: 'domcontentloaded' }).catch(() => {});
await page.evaluate(async () => {
  localStorage.setItem('voice-poster:settings', JSON.stringify({ look: 'Classic', settings: { mode: 'shell', sgBands: 64, sgGain: 1.2, sgFloor: 0.1,
    growth: 1.2, chaos: 1, colorMode: 'three', threeBox: true, marks: 'ipa', wordMix: 0.1, outlineFill: 'three', tone: 'dark', variation: 3, trail: 0.5 } }));
  const sr = 16000, n = sr * 6, buf = new AudioBuffer({ length: n, numberOfChannels: 1, sampleRate: sr }), d = buf.getChannelData(0);
  let ph = 0; for (let i = 0; i < n; i++) { const t = i / sr, f = 140 + 30 * Math.sin(t * 2), env = Math.max(0, Math.sin(t * Math.PI * 3)) ** 0.5; ph += 2 * Math.PI * f / sr;
    let v = 0; for (let h = 1; h <= 10; h++) v += Math.sin(ph * h) / h; d[i] = 0.3 * v * env; }
  for (const r of await VoiceStore.list()) await VoiceStore.remove(r.id);
  await VoiceStore.add({ name: 'Old record', transcript: 'hej hopp', keyword: '', audio: VoiceStore.encodeWav(buf), dur: 6, source: 'poster' });
  // a v15 record: traits cached as version 1 (no cpp50 / centFmtMean) → v15.1 must recompute and store version 2
  await VoiceStore.add({ name: 'v15 record', transcript: '', keyword: '', audio: VoiceStore.encodeWav(buf), dur: 6, source: 'poster',
    traits: { v: 1, f0st: 5, f0iqr: 2, dF: 1000, alpha: -15, cpp: 20, centBark: 6, nucRate: 4, voicedSec: 3 } });
});
const errs0 = errs.length;
// 2. load v15
await page.goto(srv.url + '/' + pageName, { waitUntil: 'load' });
await page.waitForFunction(() => typeof state !== 'undefined' && state.ready, null, { timeout: 30000 });
check(errs.length === errs0, 'load without page errors ' + errs.slice(errs0).join(' | '));
check(await page.evaluate(() => state.voices.length === 2 && state.voices.every(v => v.traits && v.traits.v === TRAITS_V && v.traits.cpp50 != null)), 'stored records loaded, traits computed (old record: none; v15 record: version 1 → recomputed)');
await page.waitForTimeout(800);
check(await page.evaluate(async () => (await VoiceStore.list()).every(r => r.traits && r.traits.v === TRAITS_V)), 'traits (version ' + await page.evaluate(() => TRAITS_V) + ') cached on both records');
check(await page.evaluate(() => P.organism === 'voicebody' && colourUI() !== 'mono'), 'v14 settings migrated (organism, colour)');
const st = await page.evaluate(() => JSON.parse(localStorage.getItem('voice-poster:settings')));
// 3. click everything visible: buttons, segments, driver switches, chips
const clickAll = async sel => { const els = await page.$$(sel); let n = 0;
  for (const e of els) { if (!(await e.isVisible()) || await e.isDisabled()) continue;
    const id = await e.evaluate(x => x.id); if (['btnRec', 'btnRecEmpty', 'btnDel', 'btnTranscribe', 'btnUpload', 'btnUpload2', 'btnVideo', 'btnPlay'].includes(id)) continue;
    await e.click({ timeout: 3000 }).catch(err => { errs.push('click ' + id + ': ' + err.message.split('\n')[0]); }); n++; await page.waitForTimeout(30); }
  return n; };
let n = 0;
await page.evaluate(() => document.querySelectorAll('details').forEach(d => d.open = true));
n += await clickAll('[data-seg] button');
n += await clickAll('#readout .sw, #readout .chip');
n += await clickAll('#btnAllOn');
n += await clickAll('aside button');
await page.click('#tabCompare'); await page.waitForTimeout(500); n += await clickAll('#cmpPick .chip');
await page.click('#tabPoster'); await page.waitForTimeout(200);
await page.click('#btnPlay'); await page.waitForTimeout(1500); await page.click('#btnPlay'); await page.waitForTimeout(300);
check(errs.length === errs0, `clicked ${n} controls without errors ` + errs.slice(errs0).join(' | '));
const st2 = await page.evaluate(() => JSON.parse(localStorage.getItem('voice-poster:settings')));
check(st2.settings.sgBands === 64 && st2.settings.mode === 'shell' && st2.look === 'Classic', 'v14 keys kept in the merged settings');
check(st2.settings.drivers && typeof st2.settings.drivers.size === 'boolean', 'drivers saved');
// 4. reload as a returning v15 visitor
await page.reload({ waitUntil: 'load' }); await page.waitForFunction(() => typeof state !== 'undefined' && state.ready, null, { timeout: 30000 });
check(errs.length === errs0, 'reload without errors ' + errs.slice(errs0).join(' | '));
// 5. a returning v15.1 visitor: Chroma was a driver (saved off), traits version 2 on a stored record
await page.evaluate(async () => {
  const s = JSON.parse(localStorage.getItem('voice-poster:settings')); s.settings.drivers = { ...s.settings.drivers, chroma: false, edge: false };
  localStorage.setItem('voice-poster:settings', JSON.stringify(s));
  const r = (await VoiceStore.list())[0]; await VoiceStore.update(r.id, { traits: { ...r.traits, v: 2, level_dbfs: undefined, clip_pct: undefined } }); });
await page.reload({ waitUntil: 'load' }); await page.waitForFunction(() => typeof state !== 'undefined' && state.ready, null, { timeout: 30000 });
check(errs.length === errs0, 'v15.1 visitor (chroma: false saved) loads without errors ' + errs.slice(errs0).join(' | '));
check(await page.evaluate(() => !DRIVER_IDS.includes('chroma') && !document.querySelector('#readout [data-d=chroma]') && !('chroma' in P.drivers) && P.drivers.edge === false),
  'no Chroma switch; the saved chroma key is dropped, the other switches kept');
check(await page.evaluate(() => state.voices.every(v => v.traits.v === TRAITS_V && Number.isFinite(v.traits.level_dbfs) && Number.isFinite(v.traits.noise_dbfs) && Number.isFinite(v.traits.clip_pct))),
  'every voice has level_dbfs / noise_dbfs / clip_pct (version-2 traits recomputed)');
await page.click('#tabCompare'); await page.waitForTimeout(500); await page.click('#tabPoster'); await page.waitForTimeout(200);
check(errs.length === errs0, 'Compare with level flags without errors ' + errs.slice(errs0).join(' | '));
await page.evaluate(() => setDrivers(allDrivers()));
await page.screenshot({ path: process.env.SHOT || '/tmp/v15-smoke.png' });
await browser.close(); await srv.close();
console.log(fails ? `${fails} failed` : 'all passed'); process.exit(fails ? 1 : 0);
