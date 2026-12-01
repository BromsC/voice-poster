// Shared voice library for the Beckmans voice tool (index.html and every vN version page).
// Recordings are kept in IndexedDB, so they survive reloads and show up on every page of the site
// (same origin). A BroadcastChannel tells other open tabs about changes.
//
// record: { id, name, transcript, keyword, created, dur, source, audio: Blob (mono WAV) }
//   optional (v10+): words [{ w, t0, t1 }], wordsText, liveSegs — older pages simply ignore them
(function () {
  const DB = 'beckmans-voices', ST = 'voices';
  let dbp = null;
  function open() {
    if (!dbp) dbp = new Promise((res, rej) => {
      const r = indexedDB.open(DB, 1);
      r.onupgradeneeded = () => r.result.createObjectStore(ST, { keyPath: 'id' });
      r.onsuccess = () => res(r.result);
      r.onerror = () => rej(r.error);
    });
    return dbp;
  }
  async function run(mode, fn) {
    const db = await open();
    return new Promise((res, rej) => {
      const t = db.transaction(ST, mode), req = fn(t.objectStore(ST));
      t.oncomplete = () => res(req ? req.result : undefined);
      t.onerror = t.onabort = () => rej(t.error);
    });
  }
  const bc = typeof BroadcastChannel !== 'undefined' ? new BroadcastChannel('beckmans-voices') : null;
  const listeners = [];
  if (bc) bc.onmessage = e => listeners.forEach(f => f(e.data));
  const ping = m => { if (bc) bc.postMessage(m); };
  const uid = () => (self.crypto && crypto.randomUUID ? crypto.randomUUID()
    : Date.now().toString(36) + Math.random().toString(36).slice(2));

  // AudioBuffer → mono 16-bit WAV Blob (all channels mixed down)
  function encodeWav(buf) {
    const nc = buf.numberOfChannels, n = buf.length, sr = buf.sampleRate;
    const chs = Array.from({ length: nc }, (_, c) => buf.getChannelData(c));
    const ab = new ArrayBuffer(44 + n * 2), d = new DataView(ab);
    const w = (o, s) => { for (let i = 0; i < s.length; i++) d.setUint8(o + i, s.charCodeAt(i)); };
    w(0, 'RIFF'); d.setUint32(4, 36 + n * 2, true); w(8, 'WAVE'); w(12, 'fmt '); d.setUint32(16, 16, true);
    d.setUint16(20, 1, true); d.setUint16(22, 1, true); d.setUint32(24, sr, true); d.setUint32(28, sr * 2, true);
    d.setUint16(32, 2, true); d.setUint16(34, 16, true); w(36, 'data'); d.setUint32(40, n * 2, true);
    for (let i = 0; i < n; i++) {
      let s = 0; for (let c = 0; c < nc; c++) s += chs[c][i];
      s = Math.max(-1, Math.min(1, s / nc));
      d.setInt16(44 + i * 2, s * 32767, true);
    }
    return new Blob([ab], { type: 'audio/wav' });
  }

  window.VoiceStore = {
    async list() { const a = await run('readonly', s => s.getAll()); return (a || []).sort((x, y) => x.created - y.created); },
    get: id => run('readonly', s => s.get(id)),
    async add(rec) {
      rec = Object.assign({ id: uid(), created: Date.now(), name: 'Voice', transcript: '', keyword: '' }, rec);
      await run('readwrite', s => s.put(rec)); ping({ type: 'add', id: rec.id }); return rec;
    },
    async update(id, patch) {
      const r = await this.get(id); if (!r) return;
      Object.assign(r, patch); await run('readwrite', s => s.put(r)); ping({ type: 'update', id, patch });
    },
    async remove(id) { await run('readwrite', s => s.delete(id)); ping({ type: 'remove', id }); },
    onChange(fn) { listeners.push(fn); },
    encodeWav,
  };
})();
