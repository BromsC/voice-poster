// Headless render test for the poster versions (dev tool — not served, not part of the site).
// Renders a contact sheet of posters for settings × synthetic sounds, so a change can be checked visually.
// Needs Node + Playwright (pre-installed in Claude Code cloud sessions).
//
//   node tools/render-test.js job.json
//   node tools/render-test.js '{"file":"v5-bodies.html","cells":[{"sound":"speech","params":{"mode":"bodies"}}]}'
//
// job: { file, out = "render-test.png", cols = 3, cellW = 400, scale = 2, crop = [0, 1],
//        cells: [{ sound = "demo", params = {}, variation = 0, label, transcript }] }
// sounds: "file:/path/to/audio.wav" (any format the browser decodes), or synthetic (args after ":" e.g. "speech:12"): steady = flat broadband noise (no pitch, no syllables),
//   noise = breathy swelling noise, speech = syllables through formants with pauses, hum = gliding tone, demo
// p5.js comes from cdnjs; if that host is blocked, it falls back to `npm pack p5@1.11.1` in the OS temp dir.
const { chromium } = require('playwright');
const fs = require('fs'), path = require('path'), http = require('http'), os = require('os'), { execSync } = require('child_process');
const arg = process.argv[2] || '{}';
const job = Object.assign({ out: 'render-test.png', cols: 3, cellW: 400, scale: 2, crop: [0, 1], cells: [{}] },
  JSON.parse(arg.trim().startsWith('{') ? arg : fs.readFileSync(arg, 'utf8')));
const DOCS = path.join(__dirname, '..', 'docs');
const MIME = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.png': 'image/png' };

function localP5() {
  const dir = path.join(os.tmpdir(), 'p5-1.11.1'), f = path.join(dir, 'package', 'lib', 'p5.min.js');
  if (!fs.existsSync(f)) { fs.mkdirSync(dir, { recursive: true });
    execSync('npm pack p5@1.11.1 --silent && tar xzf p5-1.11.1.tgz', { cwd: dir, stdio: 'ignore' }); }
  return f;
}

const SOUNDS = `
window.__sounds = {
  // breathy / wind noise, continuous, slow amplitude swell (like the reference "Recording 2")
  noise(seed=3, dur=8.9) { const SR=16000, n=dur*SR, b=new AudioBuffer({length:n,numberOfChannels:1,sampleRate:SR}), d=b.getChannelData(0), r=mulberry32(seed);
    let p1=0,p2=0,p3=0; for (let i=0;i<n;i++){ const w=r()*2-1; p1=0.997*p1+w*0.03; p2=0.96*p2+w*0.2; p3=0.5*p3+w*0.5;
      const t=i/SR, env=0.55+0.25*Math.sin(t*0.9+seed)+0.15*Math.sin(t*2.3); d[i]=(p1+p2*0.6+p3*0.4)*env*0.35; } return b; },
  // steady broadband noise (fan / "shhh"): loudness saturates, no pitch, no syllables
  steady(seed=3, dur=8.9) { const SR=16000, n=dur*SR, b=new AudioBuffer({length:n,numberOfChannels:1,sampleRate:SR}), d=b.getChannelData(0), r=mulberry32(seed);
    let p=0; for (let i=0;i<n;i++){ const w=r()*2-1; p=0.9*p+w*0.3; d[i]=(w*0.5+p)*0.3; } return b; },
  demo() { return demoBuffer(); },
  // speech-like: harmonic syllables through moving formants, with pauses and pitch contour
  speech(seed=11, dur=10) { const SR=16000, n=dur*SR, b=new AudioBuffer({length:n,numberOfChannels:1,sampleRate:SR}), d=b.getChannelData(0), r=mulberry32(seed);
    let t=0.25, ph=0; const F=[[700,1200],[400,2000],[300,2300],[600,900],[500,1700]];
    while (t < dur-0.4) { const words = 2+Math.floor(r()*5);
      for (let w=0; w<words && t<dur-0.4; w++) { const syl=1+Math.floor(r()*3);
        for (let s=0;s<syl;s++){ const sd=0.09+r()*0.16, f0=110+r()*70, glide=(r()-0.5)*40, fm=F[Math.floor(r()*F.length)], amp=0.3+r()*0.7, fric=r()<0.35;
          const s0=Math.floor(t*SR), s1=Math.min(n,Math.floor((t+sd)*SR));
          for (let k=s0;k<s1;k++){ const u=(k-s0)/(s1-s0), env=Math.sin(Math.PI*u)**0.6*amp, f=f0+glide*u; ph+=2*Math.PI*f/SR; let v=0;
            for (let h=1;h<=30;h++){ const fh=f*h; if(fh>7500)break; const g=Math.exp(-(((fh-fm[0])/180)**2))+0.6*Math.exp(-(((fh-fm[1])/250)**2))+0.15/h; v+=Math.sin(ph*h)*g; }
            if (fric && u<0.35) v=v*0.2+(r()*2-1)*1.5*(1-u/0.35); d[k]+=v*env*0.08; }
          t+=sd+r()*0.03; }
        t+=0.04+r()*0.12; }
      t+=0.3+r()*0.5; }
    return b; },
  // sustained hum with gliding pitch, no pauses
  hum(seed=5, dur=8) { const SR=16000, n=dur*SR, b=new AudioBuffer({length:n,numberOfChannels:1,sampleRate:SR}), d=b.getChannelData(0); let ph=0;
    for (let i=0;i<n;i++){ const t=i/SR, f=150*2**(Math.sin(t*0.8+seed)*0.4); ph+=2*Math.PI*f/SR; let v=0; for(let h=1;h<=10;h++) v+=Math.sin(ph*h)/h**1.5; d[i]=v*0.2*(0.6+0.4*Math.sin(t*1.3)); } return b; },
};`;

(async () => {
  const server = http.createServer((req, res) => {
    const f = path.join(DOCS, decodeURIComponent(req.url.split('?')[0]));
    if (!f.startsWith(DOCS) || !fs.existsSync(f) || fs.statSync(f).isDirectory()) { res.writeHead(404); return res.end(); }
    res.writeHead(200, { 'Content-Type': MIME[path.extname(f)] || 'application/octet-stream' }); fs.createReadStream(f).pipe(res);
  }).listen(0);
  const port = server.address().port;
  const b = await chromium.launch();
  const pg = await b.newPage({ viewport: { width: 1300, height: 900 } });
  await pg.route('**/p5.min.js', async r => {
    try { const resp = await r.fetch(); if (resp.ok()) return r.fulfill({ response: resp }); } catch (e) {}
    r.fulfill({ path: localP5(), contentType: 'text/javascript' });
  });
  const errs = []; pg.on('pageerror', e => errs.push(e.message));
  await pg.goto(`http://localhost:${port}/${job.file || 'index.html'}`);
  await pg.waitForFunction(() => typeof state !== 'undefined' && state.voices.length > 0, null, { timeout: 60000 });
  await pg.evaluate(SOUNDS);
  // real audio files: read here, decoded in the page
  job.files = {};
  for (const c of job.cells) if ((c.sound || '').startsWith('file:')) { const f = c.sound.slice(5); job.files[f] = fs.readFileSync(f).toString('base64'); }
  const url = await pg.evaluate(async job => {
    const cache = {}, base = { ...P }, cw = job.cellW, ch = Math.round(cw * Math.SQRT2), cr = job.crop;
    const chc = Math.round(ch * (cr[1] - cr[0])), cols = job.cols, rows = Math.ceil(job.cells.length / cols);
    const sheet = document.createElement('canvas'); sheet.width = cols * cw; sheet.height = rows * (chc + 22);
    const sx = sheet.getContext('2d'); sx.fillStyle = '#fff'; sx.fillRect(0, 0, sheet.width, sheet.height);
    for (let i = 0; i < job.cells.length; i++) {
      const c = job.cells[i], key = c.sound || 'demo';
      if (!cache[key]) {
        if (key.startsWith('file:')) { const f = key.slice(5), bin = Uint8Array.from(atob(job.files[f]), ch => ch.charCodeAt(0));
          await addVoice(await actx().decodeAudioData(bin.buffer), f.split('/').pop()); }
        else { const [nm, ...a] = key.split(':'); await addVoice(__sounds[nm](...a.map(Number)), key); }
        cache[key] = state.voices[state.voices.length - 1]; }
      stop(true); state.current = state.voices.indexOf(cache[key]);
      if (c.transcript != null) cache[key].transcript = c.transcript;
      Object.assign(P, base, c.params || {}); state.variation = c.variation || 0;
      const W = cw * job.scale, H = Math.round(W * Math.SQRT2), cv = document.createElement('canvas'); cv.width = W; cv.height = H;
      const t = performance.now(); renderFull(cv.getContext('2d'), W, H); const ms = Math.round(performance.now() - t);
      const x = (i % cols) * cw, y = Math.floor(i / cols) * (chc + 22);
      sx.drawImage(cv, 0, cr[0] * H, W, (cr[1] - cr[0]) * H, x, y, cw, chc);
      sx.fillStyle = '#000'; sx.font = '13px monospace';
      sx.fillText((c.label || `${key} #${c.variation || 0}`) + `  ${ms}ms`, x + 4, y + chc + 15);
    }
    return sheet.toDataURL('image/png');
  }, job);
  fs.writeFileSync(job.out, Buffer.from(url.split(',')[1], 'base64'));
  console.log('wrote', job.out, errs.length ? errs : '');
  await b.close(); server.close();
})();
