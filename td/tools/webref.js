// Web reference dumper for the TouchDesigner port (dev tool, not part of TD, not served).
// Loads docs/index.html headlessly (like tools/render-test.js), sets up a voice + settings, and writes what the web
// computes: the 16 kHz samples it analysed, the features, the dots of every grey level, and the poster PNG.
// td/tests/test_webparity.py runs it (cached in td/tests/webref/, which is gitignored) and compares with the port.
//
//   node td/tools/webref.js job.json
//   job: { out: "dir", cases: [{ id, sound = "demo", params = {}, variation = 0, transcript, keyword,
//          dump = ["samples", "feat", "dots", "png"], pngW = 600, notype = true, eval: { name: "js expression" } }] }
// Arrays are written as raw little-endian files (<id>.<name>.f32 / .f64 / .u8 / .i32) + <id>.json (shapes, scalars).
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path'), http = require('http'), os = require('os'), { execSync } = require('child_process');
const arg = process.argv[2] || '{}';
const job = JSON.parse(arg.trim().startsWith('{') ? arg : fs.readFileSync(arg, 'utf8'));
const ROOT = path.join(__dirname, '..', '..'), DOCS = path.join(ROOT, 'docs');
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png' };
const OUT = path.resolve(job.out || 'webref');
fs.mkdirSync(OUT, { recursive: true });

function localP5() {
  const dir = path.join(os.tmpdir(), 'p5-1.11.1'), f = path.join(dir, 'package', 'lib', 'p5.min.js');
  if (!fs.existsSync(f)) { fs.mkdirSync(dir, { recursive: true });
    execSync('npm pack p5@1.11.1 --silent && tar xzf p5-1.11.1.tgz', { cwd: dir, stdio: 'ignore' }); }
  return f;
}
// the synthetic sounds of tools/render-test.js (same code)
const rt = fs.readFileSync(path.join(ROOT, 'tools', 'render-test.js'), 'utf8');
const SOUNDS = rt.slice(rt.indexOf('window.__sounds'), rt.indexOf('};`;') + 2);

(async () => {
  const server = http.createServer((req, res) => {
    const f = path.join(DOCS, decodeURIComponent(req.url.split('?')[0]));
    if (!f.startsWith(DOCS) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(res);
  }).listen(0);
  const b = await chromium.launch();
  const pg = await b.newPage({ viewport: { width: 1300, height: 900 } });
  await pg.route('**/p5.min.js', async r => {
    try { const resp = await r.fetch(); if (resp.ok()) return r.fulfill({ response: resp }); } catch (e) {}
    r.fulfill({ path: localP5(), contentType: 'text/javascript' });
  });
  await pg.route('**/fonts.googleapis.com/**', r => r.abort());       // offline fonts: system fonts, deterministic
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${server.address().port}/${job.file || 'index.html'}`);
  await pg.waitForFunction(() => typeof state !== 'undefined' && state.voices.length > 0, null, { timeout: 60000 });
  await pg.evaluate(SOUNDS);
  const files = {};
  for (const c of job.cases) if ((c.sound || '').startsWith('file:')) { const f = c.sound.slice(5); files[f] = fs.readFileSync(f).toString('base64'); }
  await pg.evaluate(() => { window.__base = { ...P }; window.__cache = {}; });
  for (const c of job.cases) {
    const res = await pg.evaluate(async ({ c, files }) => {
      const key = c.sound || 'demo';
      const enc = a => { const u = new Uint8Array(a.buffer, a.byteOffset, a.byteLength); let s = '';
        for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000)); return btoa(s); };
      const load = async key => {
        if (__cache[key]) return;
        let buf;
        if (key.startsWith('file:')) { const bin = Uint8Array.from(atob(files[key.slice(5)]), ch => ch.charCodeAt(0)); buf = await actx().decodeAudioData(bin.buffer); }
        else if (key === 'demo') buf = demoBuffer();
        else { const [nm, ...a] = key.split(':'); buf = __sounds[nm](...a.map(Number)); }
        await addVoice(buf, key, c.transcript || '');
        __cache[key] = state.voices[state.voices.length - 1];
        __cache[key]._mono = await toMono16k(buf);
      };
      if (window.__all) state.voices = window.__all;          // undo a previous case's layer list
      await load(key);
      for (const k of c.layer || []) await load(k);
      window.__all = state.voices;
      if (c.layer) state.voices = c.layer.map(k => __cache[k]);   // Layer all voices: exactly these voices, in order
      const v = __cache[key];
      stop(true); state.current = state.voices.indexOf(v);
      v.transcript = c.transcript != null ? c.transcript : v.transcript; v.keyword = c.keyword || '';
      if (c.name != null) v.name = c.name;
      Object.assign(P, __base, c.notype === false ? {} : { title: '', info: '', showData: false, typeScale: 0, ipaLine: false }, c.params || {});
      state.variation = c.variation || 0;
      const out = { arrays: {}, json: {} }, put = (name, a) => {
        const t = a instanceof Float32Array ? 'f32' : a instanceof Float64Array ? 'f64' : a instanceof Uint8Array ? 'u8' : a instanceof Int8Array ? 'i8'
          : a instanceof Int32Array ? 'i32' : a instanceof Uint32Array ? 'u32' : a instanceof Int16Array ? 'i16' : null;
        if (t) out.arrays[name] = { t, n: a.length, b64: enc(a) };
        else if (Array.isArray(a) && a.every(x => typeof x === 'number')) out.arrays[name] = { t: 'f64', n: a.length, b64: enc(Float64Array.from(a)) };
        else out.json[name] = a;
      };
      const dump = c.dump || ['samples', 'feat', 'dots', 'png'];
      const list = activeVoices();
      out.json.seed = list.length ? seedFor(list) : 1;
      if (dump.includes('samples')) put('samples', v._mono);
      if (c.layer) list.forEach((lv, i) => put('lsamples' + i, lv._mono));
      if (dump.includes('feat')) { const F = v.feat;
        for (const k of ['loud', 'silent', 'pitchN', 'bright', 'flat', 'onset', 'spec', 'mag', 'hz', 'cen']) put('F_' + k, F[k]);
        out.json.F = { N: F.N, startSec: F.startSec, durSec: F.durSec, pauses: F.pauses, stats: F.stats }; }
      if (dump.includes('dots')) { simCache = { key: '' }; const t0 = performance.now(); const d = getDots(); out.json.simMs = performance.now() - t0;
        d.forEach((a, L) => put('dots' + L, Float64Array.from(a)));
        if (simCache.playDots) simCache.playDots.forEach((a, L) => put('play' + L, Float64Array.from(a))); }
      for (const [name, ex] of Object.entries(c.eval || {})) put(name, eval(ex));
      if (dump.includes('png')) {
        const W = c.pngW || 600, H = Math.round(W * Math.SQRT2), cv = document.createElement('canvas'); cv.width = W; cv.height = H;
        renderFull(cv.getContext('2d'), W, H); out.png = cv.toDataURL('image/png').split(',')[1];
      }
      return out;
    }, { c, files });
    const meta = { id: c.id, sound: c.sound || 'demo', params: c.params || {}, variation: c.variation || 0, json: res.json, arrays: {} };
    for (const [name, a] of Object.entries(res.arrays)) {
      const f = `${c.id}.${name}.${a.t}`; fs.writeFileSync(path.join(OUT, f), Buffer.from(a.b64, 'base64'));
      meta.arrays[name] = { file: f, t: a.t, n: a.n };
    }
    if (res.png) { fs.writeFileSync(path.join(OUT, c.id + '.png'), Buffer.from(res.png, 'base64')); meta.png = c.id + '.png'; }
    fs.writeFileSync(path.join(OUT, c.id + '.json'), JSON.stringify(meta));
  }
  console.log('webref: wrote', job.cases.length, 'cases to', OUT, errs.length ? errs : '');
  await b.close(); server.close();
})();
