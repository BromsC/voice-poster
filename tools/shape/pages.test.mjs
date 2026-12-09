// The pages load headlessly with no errors (also for a returning visitor with saved or broken settings), the poster
// page renders a still, and calibrate.html turns synthetic speakers into a cohort and a within/between ratio.
import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import * as S from './synth.mjs';
import { loadPlaywright, serveDocs, watchErrors } from './browser.mjs';

const pw = loadPlaywright(), skip = pw ? false : 'playwright not installed';

test('index.html: loads with fresh, saved and broken settings; renders a still; exports', { skip, timeout: 120000 }, async () => {
  const server = await serveDocs(), browser = await pw.chromium.launch();
  try {
    const saved = [null, JSON.stringify({ glyphs: 'geo', colour: 'cont', density: 1.7, format: 'A2', debug: false, lLift: -28 }), '{not json', JSON.stringify({ glyphs: 'x', density: 'y', format: 'A9' })];
    for (const s of saved) {
      const ctx = await browser.newContext({ acceptDownloads: true });
      if (s != null) await ctx.addInitScript(v => localStorage.setItem('voice-shape:settings', v), s);
      const page = await ctx.newPage(), errs = watchErrors(page);
      await page.goto(`${server.url}/shape/`);
      await page.waitForFunction(() => window.voiceShape && window.voiceShape.st.fontsReady, null, { timeout: 30000 });
      await page.waitForTimeout(300);
      assert.deepEqual(errs, [], `settings ${s}`);
      if (s == null) {
        const x = S.take(S.SPEAKERS[2], { seed: 9, dur: 8, level: -25 });
        await page.evaluate(a => voiceShape.analyseSamples(new Float32Array(a)), Array.from(x));
        const r = await page.evaluate(() => ({ still: voiceShape.st.E.still, n: voiceShape.st.E.pts.length, N: voiceShape.st.E.N, report: voiceShape.st.glyphReport }));
        assert.ok(r.still && r.n === r.N && r.n > 100, JSON.stringify(r));
        assert.match(r.report, /^all \d+ glyphs covered/);
        for (const btn of ['#expPng', '#expSvg']) {
          const [d] = await Promise.all([page.waitForEvent('download', { timeout: 60000 }), page.click(btn)]);
          assert.match(d.suggestedFilename(), btn === '#expPng' ? /\.png$/ : /\.svg$/);
        }
        await page.click('#filePlay'); await page.waitForTimeout(1500);
        assert.deepEqual(errs, []);
      }
      await ctx.close();
    }
  } finally { await browser.close(); await server.close(); }
});

test('calibrate.html: 3 speakers x 2 takes give a cohort, a ratio and rho', { skip, timeout: 180000 }, async () => {
  const dir = fs.mkdtempSync(path.join(os.tmpdir(), 'voice-shape-cal-')), paths = [];
  for (const [si, spk] of S.SPEAKERS.slice(0, 6).entries()) {
    if (si % 2) continue;
    for (let t = 1; t <= 2; t++) {
      const p = path.join(dir, `${spk.name}_${t}.wav`);
      fs.writeFileSync(p, S.wav16(S.take(spk, { seed: 300 + 11 * si + t, dur: 15, rate: 3.8 + 0.6 * t })));
      paths.push(p);
    }
  }
  const server = await serveDocs(), browser = await pw.chromium.launch();
  try {
    const page = await browser.newPage(), errs = watchErrors(page);
    await page.goto(`${server.url}/shape/calibrate.html`);
    await page.setInputFiles('#fileIn', paths);
    await page.waitForFunction(() => window.voiceShapeCalibrate.report() && !window.voiceShapeCalibrate.busy(), null, { timeout: 150000, polling: 500 });
    const R = await page.evaluate(() => voiceShapeCalibrate.report());
    assert.deepEqual(errs, []);
    assert.equal(R.files.length, 6);
    for (const k of ['cpp', 'mfcc1', 'mfcc2', 'mfcc3', 'mfcc4']) assert.ok(Number.isFinite(R.cohort[k].mu) && R.cohort[k].sigma > 0, k);
    assert.equal(R.pairsWithin, 3);
    console.log(`# calibrate: ratio ${R.ratio.toFixed(3)}, rho ${R.rho.toFixed(3)}`);
    // plumbing check (3 speakers, 15 s, cohort from 3 values): same speaker closer than different speakers.
    // The < 0.5 target itself is tested in form.test.mjs on 6 speakers x 3 takes of 30 s.
    assert.ok(R.ratio < 0.8, `ratio ${R.ratio}`);
    assert.ok(await page.$eval('#cohortJson', el => /^COHORT: \{/.test(el.value)));
  } finally { await browser.close(); await server.close(); fs.rmSync(dir, { recursive: true, force: true }); }
});
