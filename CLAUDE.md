# Instructions for Claude Code sessions in this repo

## Project
Beckmans graduation identity ("röst"/voice concept). A browser tool that turns a voice recording or sound file
into generative poster visuals. Owner: Caspar — designer/3D artist, direct and technical; keep explanations short.

## Hosting / how Caspar tests
- GitHub Pages serves `docs/` from the `main` branch: https://bromsc.github.io/voice-poster/
- ONLY `main` is live. Unless told otherwise, commit and push straight to `main` so Caspar can test right away.
  If you had to work on a branch, merge it into `main` (fast-forward) and push.
- After each push, end with the exact URL(s) to test, e.g. https://bromsc.github.io/voice-poster/v4-grain.html
  and a one-line note on what to try. Pages takes ~1 min to update; hard-refresh if it looks stale.

## Iterations
- `docs/index.html` is ALWAYS the newest version: after creating or changing the newest `v<N>` file, copy it over
  `docs/index.html` (they stay identical). Caspar tests via the main URL. (The pitch stage was removed.)
- For a new direction or bigger experiment, copy the current file to a new one: `docs/v<N>-<short-name>.html`
  (next free number; existing: v1-swiss, v2-before-live, v3-live, v4-looks, v5-bodies, v6-fungus, v7-shell, v8-ipa, v9-ipa-mix, v10-captions, v11-chladni). Each version gets its own URL so versions can be compared side by side.
- Add a link to every new version in the "Versions" list at the bottom of this file.
- Small fixes go straight into the file being worked on (and into index.html if it is the newest version).
- Add every new version to the header version menu (`#verSel`) of the newest version / index.html.
- Before pushing, load every changed page headlessly with saved settings in localStorage (a returning visitor)
  and check for page errors — one load-time exception leaves all buttons dead.
- Frozen snapshots (v1, v2, v3) are not edited unless asked.

## Code rules
- Everything served lives in `docs/`. No build step, no bundler, no npm. Plain HTML/JS, one self-contained file per version; CDN scripts are fine (p5.js 1.11.1 from cdnjs).
- All pages share saved recordings via `docs/voicestore.js` (IndexedDB `beckmans-voices`) and settings / looks via
  localStorage (`voice-poster:settings`, `voice-poster:looks`). Keep DB name and record shape backwards compatible or
  saved recordings disappear. New versions include `<script src="voicestore.js"></script>`.
- Relative links only, so it works on Pages (`/voice-poster/` subpath) and on localhost.
- Don't commit audio files.
- To check JS syntax without a browser: extract the inline <script> and run `node --check` on it.
- To check how a change looks: `node tools/render-test.js job.json` renders a PNG contact sheet of posters
  (settings × synthetic sounds, or `"sound": "file:/path.wav"`) headlessly. Job format at the top of the file. Dev tool only, not served.
- Transcription (v10+): Whisper via transformers.js 3.8.1 (jsdelivr) in a Web Worker, models `onnx-community/whisper-*_timestamped`
  from huggingface.co. Voice records may carry optional `words` / `wordsText` / `liveSegs` (added fields, old records still load).
- Cloud sessions: the `voice-poster` environment allows cdnjs, jsdelivr and the Hugging Face hosts, so p5 and Whisper work headlessly.

## Versions
- https://bromsc.github.io/voice-poster/ — current (index.html = v11)
- https://bromsc.github.io/voice-poster/v11-chladni.html — organism "Chladni": free-edged plate (Rayleigh–Ritz modes), voice harmonics excite resonances, sand physics
- https://bromsc.github.io/voice-poster/v10-captions.html — Whisper transcripts with word timing, captions while playing, 3-colour particles (pitch / loudness) with themes
- https://bromsc.github.io/voice-poster/v9-ipa-mix.html — IPA marks draw from the whole chart (phonetic spread), colour per symbol, transcript words in the mix
- https://bromsc.github.io/voice-poster/v8-ipa.html — "Forms" (abstract soft 3D bodies), IPA symbol marks (acoustic phonetic classifier), sound colour + complementary highlight
- https://bromsc.github.io/voice-poster/v7-shell.html — organism "Shell / horn": 3D tube coiling through space (Raup shell model)
- https://bromsc.github.io/voice-poster/v6-fungus.html — organism "Fungus / flower": spiral rose-curve growth from a clear centre
- https://bromsc.github.io/voice-poster/v5-bodies.html — new organism "Bodies": soft folded volumes, no frequency bands
- https://bromsc.github.io/voice-poster/v4-looks.html — Look presets (built-in + saved), remembers last settings
- https://bromsc.github.io/voice-poster/v3-live.html
- https://bromsc.github.io/voice-poster/v2-before-live.html
- https://bromsc.github.io/voice-poster/v1-swiss.html
