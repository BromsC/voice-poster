# Voice Poster — Beckmans graduation identity

Browser tool that turns a voice / sound file into generative poster visuals (spectral growth system).
Static site: plain HTML + JS, p5.js from CDN, no build step.

**Live:** https://bromsc.github.io/voice-poster/ (GitHub Pages, served from `main` → `/docs`, updates ~1 min after each push)

## Pages (all in `docs/`)
| File | URL | What it is |
|---|---|---|
| `index.html` | `/voice-poster/` | Main tool — Voice → Poster generator (current version) |
| `pitch.html` | `/voice-poster/pitch.html` | Pitch stage — shares the voice library with index |
| `voicestore.js` | — | Shared voice library (IndexedDB + BroadcastChannel) |
| `v1-swiss.html`, `v2-before-live.html`, `v3-live.html` | `/voice-poster/<file>` | Earlier snapshots, kept for comparison |

## Notes
- Microphone needs HTTPS or localhost — the Pages URL is HTTPS, so mic works there.
- Recordings live in the browser's IndexedDB, per browser and per URL. Not in this repo, no sync between devices.
- Run locally (optional): `python3 -m http.server 8137 -d docs` → http://localhost:8137
