// Live/file parity: the page's live path (fake mic fed from a synthetic wav) must give the same features as the
// file path. Playwright Chromium with --use-file-for-fake-audio-capture; runs in real time (~28 s).
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import * as S from './synth.mjs';
import { loadPlaywright, serveDocs, watchErrors } from './browser.mjs';
import { analyseSignal, fileFloor, createFingerprint, fpAdd, fpEstimate, FP_KEYS } from '../../docs/shape/dsp.js';

const median = a => { const s = [...a].sort((x, y) => x - y), n = s.length; return n & 1 ? s[(n - 1) >> 1] : (s[n / 2 - 1] + s[n / 2]) / 2; };
function summary(frames) {
  const fp = createFingerprint();
  for (const f of frames) fpAdd(fp, f);
  return { st: median(frames.filter(f => f.voiced && f.st != null).map(f => f.st)), est: fpEstimate(fp) };
}

const pw = loadPlaywright();
test('live/file parity: fake mic vs file analysis (F0 median within 0.5 st, fingerprint u within 0.05)', { skip: pw ? false : 'playwright not installed', timeout: 120000 }, async () => {
  const x = S.take(S.SPEAKERS[1], { seed: 21, dur: 24, level: -25, lead: 1.2 });
  const wav = path.join(fs.mkdtempSync(path.join(os.tmpdir(), 'voice-shape-')), 'parity.wav');
  fs.writeFileSync(wav, S.wav16(x));
  const file = summary(analyseSignal(Float32Array.from(x), { floor: fileFloor(x) }).frames);

  const server = await serveDocs();
  const browser = await pw.chromium.launch({ args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream',
    `--use-file-for-fake-audio-capture=${wav}%noloop`, '--autoplay-policy=no-user-gesture-required'] });
  try {
    const page = await browser.newPage(), errs = watchErrors(page);
    await page.goto(`${server.url}/shape/?log=1`);
    await page.waitForFunction(() => window.voiceShape && window.voiceShape.startLive);
    await page.click('#liveStart');
    await page.waitForFunction(n => voiceShape.st.live && voiceShape.st.live.log && voiceShape.st.live.log.length >= n, Math.ceil(x.length / 480) + 100, { timeout: 60000, polling: 250 });
    const live = await page.evaluate(() => voiceShape.st.live.log.map(f => ({ ...f, clsInfo: null })));
    assert.deepEqual(errs, []);
    const L = summary(live);
    const dSt = Math.abs(L.st - file.st);
    const dU = Object.fromEntries(FP_KEYS.map(k => [k, Math.abs(L.est.run[k] - file.est.run[k])]));
    const worst = Math.max(...Object.values(dU));
    console.log(`# parity: F0 median live ${L.st.toFixed(2)} st vs file ${file.st.toFixed(2)} st; max |Δu| ${worst.toFixed(3)}`, JSON.stringify(Object.fromEntries(Object.entries(dU).map(([k, v]) => [k, +v.toFixed(3)]))));
    assert.ok(dSt < 0.5, `F0 median differs by ${dSt.toFixed(2)} st`);
    for (const k of FP_KEYS) assert.ok(dU[k] < 0.05, `${k}: live u ${L.est.run[k].toFixed(3)} vs file u ${file.est.run[k].toFixed(3)}`);
  } finally {
    await browser.close(); await server.close(); fs.rmSync(path.dirname(wav), { recursive: true, force: true });
  }
});
