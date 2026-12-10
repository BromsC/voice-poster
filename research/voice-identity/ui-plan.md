# UI plan for v15

Everything here is a **[proposal]** unless it says otherwise.
- Control counts are **[measured]**: a Playwright DOM dump of `docs/index.html` (v14). Scripts: `tools/inventory.mjs` and `tools/ui-inventory.mjs`.
- Static mockup: https://bromsc.github.io/voice-poster/research/ui-mockup.html (`docs/research/ui-mockup.html`), screenshot `evidence/07-ui-mockup.jpg`.

## 1. Layout

```
┌ header: name · Poster | Compare · [● Record] [Upload…] [Export] ───────────────────────┐
├ sidebar 320 px ───────────┬ stage ───────────────────────────────────────────────────────┤
│ 1 VOICE                   │                                                             │
│   saved voices (list)     │              poster (A-ratio, fills height)                 │
│   readout: Size Lift      │                                                             │
│   Point Edge Lobes        │                                                             │
│   ▸ More                  │   [▶] waveform timeline ───────────────▮  28.6 s            │
│ 2 SHAPE   ▸ More          │                                                             │
│ 3 COLOUR  ▸ More          │                                                             │
│ 4 TYPE    ▸ More          │                                                             │
│ 5 EXPORT  ▸ More          │                                                             │
└───────────────────────────┴─────────────────────────────────────────────────────────────┘
```

- The sections run top to bottom in working order: Voice → Shape → Colour → Type → Export.
- Each section shows only its primary controls. "More" opens a closed sub-panel: all Advanced controls, plus organism-specific ones only when that organism is active.
- The header's Record / Upload / Export are the three verbs. Export opens section 5.

## 2. The 10 primary controls

| # | section | control | type | range (default) | replaces in v14 |
|---|---|---|---|---|---|
| 1 | Shape | Organism | segmented | Voice body / Chladni (Voice body) | `mode` (9 options) |
| 2 | Shape | Size | slider | ×0.6–1.4, step 0.05 (1.0); one factor for every voice, so relative sizes stay true | `growth`, `chGain` |
| 3 | Shape | Organic | slider | 0–2, step 0.05 (1.0): fold and wobble amount | `chaos`, `fsDepth` |
| 4 | Shape | Density | slider | 0.25–3, step 0.05 (1.0) | `density`, `chSand`, `ipaDensity` |
| 5 | Shape | Marks | segmented | Grain / IPA / IPA + words / None (Grain) | `marks`, `wordMix`, `showMarks` |
| 6 | Colour | Colour | segmented | Mono / Voice / Highlights (Voice) | `colorMode`, `threeBox`, outline and fill colours |
| 7 | Colour | Paper | segmented + swatch | Light / Dark / Custom (Light) | `tone`, `bgColor` |
| 8 | Type | Typeface | segmented | Inter / Space Grotesk / Instrument Serif / JetBrains Mono (Inter) | `font` |
| 9 | Type | Title / Info | 2 text fields | free text (empty → voice name and date) | `title`, `info` |
| 10 | Type | Captions | segmented | Off / Line / Words (Off) | `captions` |

The Voice and Export sections have no primary sliders. Voice holds the voice list, the readout and the Transcribe action. Export holds PNG, Video and Compare sheet.

## 3. Voice readout

One bar per trait, labelled with the shape property it drives, not with the acoustic measure. The measure is shown small underneath:

| bar | small text | u = 0 … 1 | provisional until |
|---|---|---|---|
| Size | vocal tract ≈ c/(2ΔF) cm · ΔF Hz | 1300 → 875 Hz | 6 s of recording |
| Lift | pitch · Hz | 80 → 300 Hz (semitones) | 3 s |
| Point | brightness · Bark | 4.5 → 8.5 | 20 s |
| Edge | breathy ← → clear · CPP dB | 23 → 13 dB | 15 s |
| Lobes | tempo · nuclei/s | 2.5 → 5.5 | 30 s; always marked "weak" |

- **Provisional state.**
  - The bar is hatched, not solid. The thresholds are the measured "s to stable" (`measurements.md` §2).
  - While recording live, each trait is blended from a neutral prior (u = 0.5) by `w = min(1, t / threshold)`, so the form morphs smoothly and locks.
  - A clip shorter than a threshold keeps that bar hatched in the saved poster's readout. The poster itself is drawn normally.
- **Hover** on a bar shows one sentence: "Longer vocal tract → bigger body" and so on (README trait table).
- The readout is drawn from the analysed traits only, never from the settings. The same voice always shows the same bars.

## 4. Compare view

- The header tab "Compare" shows a grid of 2–6 saved voices with the current settings. Each card has its poster, its readout and its length.
- Sizes stay absolute: the same Size factor applies to all, so a bigger body means a longer vocal tract.
- Clicking a card makes it the current voice and returns to Poster.
- "Compare sheet" in Export saves the grid as one PNG.

## 5. States

| state | what is shown | the one obvious action | disabled |
|---|---|---|---|
| empty (no voices) | stage: Record button + "or drop a sound file"; the optional script (Nordanvinden och solen, about 20 s) | Record | Export, Compare |
| recording | live poster, provisional (form morphs, hatched bars), red timer, level meter | Stop | Organism, Export |
| analysing | progress bar on the stage; < 1 s for 30 s of audio | (none) | everything |
| ready | final poster = last frame | Play / Export | (none) |
| playing | grain accumulates; outline faint from the start (hybrid); captions if on | Stop | Organism and Marks are locked until stop, so a play cannot change the form mid-way |
| exporting | progress; controls dim | Cancel | everything else |
| transcribing (background) | small status in Voice; marks switch to IPA + words when ready | (none) | (none) |
| error | mic denied, decode failed, model download failed: one line, plus a retry | Retry | (none) |

## 6. Persistence and backward compatibility

| store | v15 rule |
|---|---|
| IndexedDB `beckmans-voices`, store `voices` (keyPath `id`, `docs/voicestore.js`) | unchanged; read and written through `voicestore.js`. v15 may cache traits on the record as an **added optional field** `traits: {v:1, f0st, dF, cpp, centBark, nucRate, voicedSec}`, recomputed if missing or `v` differs. Old records load as they are. Old pages ignore the field. |
| localStorage `voice-poster:settings` (shared by all versions) | read the whole object and write it back **merged**: `{...stored, ...v15keys}`. Keys v15 does not know are kept, never deleted, so v14 and older keep their settings. |
| key clashes | v15 must not write a value an older page cannot show. The new organism is stored as `organism: 'voicebody' \| 'chladni'` (new key), **not** in `mode`; size as `size` (×0.6–1.4), not in `growth`. On first load, `organism` defaults from `mode` (`chladni` → Chladni, anything else → Voice body). The other primary keys (`density`, `marks`, `colorMode`, `tone`, `bgColor`, `font`, `title`, `info`, `captions`) keep their v14 names and meanings. The new values `marks: 'ipawords'`, `'none'` and `colorMode: 'voice'` are stored as v14-compatible pairs (`marks: 'ipa'` + `wordMix`, `showMarks: false`, and a new key `voicePalette: true` with `colorMode` left as is). |
| localStorage `voice-poster:looks` | read as is. A look's keys that v15 knows are applied; the others are ignored. Looks for retired organisms are listed greyed out ("opens in v14"). New looks saved from v15 carry `v: 15` and only v15 keys. |
| Variation number | no longer read or written. v14's value stays in storage for v14. |
| Headless check (CLAUDE.md) | before every push, load v15 with a v14-era `voice-poster:settings` (e.g. `mode: 'shell'`, Spectrogram keys) and a saved record without `traits`: no page errors, every button works. |

## 7. What moves where (summary)

| | count | where |
|---|---|---|
| Keep | 10 | primary (table §2) |
| Merge | 25 | into a primary control or one shared "More" control (four Light sliders → one Light; three Shadow → one Shadow) |
| Advanced | 70 | under "More" in their section; organism-specific ones only when active |
| Remove | 66 | retired organisms' controls (Branching, Stack, Fungus, Shell, Spectrogram `sg*`), Variation, scatter/avoid, random placement |

## 8. Full inventory (all 171 controls)

Generated by `tools/inventory.mjs` → `tools/ui-inventory.mjs` from the live DOM of v14. "becomes" is the v15 place.
Panels are v14's fieldsets. `<sub>` = the v14 visibility class (shown only for that organism or mode).

Total 171 bound controls: **Keep 10** · **Merge 25** · **Advanced 70** · **Remove 66**.


#### Voices (1)

| control | label | range (default) | decision | becomes | reason |
|---|---|---|---|---|---|
| `layerAll` | Layer all voices (collective) | on/off (off) | **Advanced** | Voice ▸ More ▸ Layer all voices | collective poster is a separate use; off by default |

#### This voice (3)

| control | label | range (default) | decision | becomes | reason |
|---|---|---|---|---|---|
| `lang` | Transcription language | sv-SE / en-US / auto (sv-SE) | **Advanced** | Voice ▸ More ▸ Language | set once (sv by default) |
| `asrModel` | Whisper model | tiny / base / small (base) | **Advanced** | Voice ▸ More ▸ Whisper model | set once |
| `asrAuto` | Transcribe automatically after recording / upload | on/off (off) | **Merge** | Voice ▸ Transcribe (auto) | transcribe after every recording by default; one button to redo |

#### Growth (63)

| control | label | range (default) | decision | becomes | reason |
|---|---|---|---|---|---|
| `mode` | Organism | growth / bloom / stack / bodies / fungus / shell / forms / chladni / spectro (growth) | **Keep** | Shape ▸ Organism (Voice body / Chladni) | 9 organisms → 2 (section D) |
| `growth` <sub>growthOnly</sub> | Growth / size | 0.2–3 (1) | **Keep** | Shape ▸ Size | art-direction scale ×0.6–1.4 on top of the voice-driven size (voices keep their relative sizes) |
| `chaos` <sub>growthOnly</sub> | Chaos | 0–3 (1) | **Keep** | Shape ▸ Organic | one art knob for fold / wobble amount (merges Chaos, Petal depth, Fold) |
| `branch` <sub>growthOnly</sub> | Branching (syllables) | 0–1 (0.35) | **Remove** | — | Branching retired; syllable rate now sets the LOBES trait |
| `maxBranches` <sub>growthOnly</sub> | Max branches | 1–40 (12) | **Remove** | — | Branching retired |
| `seeds` <sub>growthOnly</sub> | Start points | 1–6 (2) | **Remove** | — | Branching retired; start points were random |
| `scatter` <sub>growthOnly</sub> | Scatter after pauses | 0–1 (0.5) | **Remove** | — | pauses no longer spawn randomly placed bodies (layout from traits) |
| `avoid` <sub>growthOnly</sub> | Avoid crowding | 0–3 (1) | **Remove** | — | random placement removed |
| `pitchAmp` <sub>growthOnly</sub> | Pitch steering (melody) | 0–3 (1) | **Advanced** | Shape ▸ More ▸ Melody strength | gain of the pitch moment signal (default 1) |
| `weight` <sub>growthOnly</sub> | Width (loudness) | 0.1–3 (1) | **Advanced** | Shape ▸ More ▸ Loudness strength | gain of the loudness moment signal (default 1) |
| `stOverlap` <sub>stackOnly</sub> | Overlap (touching ← → on top of each other) | 0–1 (0.45) | **Remove** | — | Colony stack retired (layer-per-phrase reads as a person late, section C) |
| `stWander` <sub>stackOnly</sub> | Wander (stays centred ← → follows the melody) | 0–1 (0.5) | **Remove** | — | Colony stack retired |
| `stSpread` <sub>stackOnly</sub> | Size difference between colonies | 0–1 (0.5) | **Remove** | — | Colony stack retired |
| `chPlate` <sub>chladniOnly</sub> | Plate | square / poster (square) | **Advanced** | Shape ▸ More (Chladni) ▸ Plate | Chladni kept as second organism |
| `chMaterial` <sub>chladniOnly</sub> | Material | brass / steel / aluminium / glass (brass) | **Advanced** | Chladni ▸ Material | physics detail |
| `chF1` <sub>chladniOnly</sub> | Plate size → lowest note (Hz; bigger plate = lower = more li | 15–400 (60) | **Merge** | Chladni ▸ (from voice) | proposal: plate tuned so the speaker’s F0 median sits on a fixed mode (identity), override in More |
| `chQ` <sub>chladniOnly</sub> | Resonance sharpness (Q) | 5–300 (60) | **Advanced** | Chladni ▸ Resonance sharpness | physics detail |
| `chDrive` <sub>chladniOnly</sub> | Driven at | centre / edge / corner (centre) | **Advanced** | Chladni ▸ Driven at | physics detail |
| `chMemory` <sub>chladniOnly</sub> | Pattern | live / whole (live) | **Advanced** | Chladni ▸ Pattern | physics detail |
| `chRes` <sub>chladniOnly</sub> | Resonances at once (1 = clean figure of the strongest note) | 1–10 (1) | **Advanced** | Chladni ▸ Resonances at once | physics detail |
| `chExposure` <sub>chladniOnly</sub> | Exposure | final / long (final) | **Remove** | — | always the persistent exposure: the last frame = the poster |
| `chGain` <sub>chladniOnly</sub> | Volume (how hard the voice shakes the plate) | 1.2–30 (6) | **Merge** | Shape ▸ Size (Chladni: drive) | one size/energy knob per organism |
| `chHops` <sub>chladniOnly</sub> | Hops per frame (sand speed) | 1–12 (3) | **Advanced** | Chladni ▸ Sand speed | sim tuning |
| `chSand` <sub>chladniOnly</sub> | Sand (thousand grains) | 5–150 (45) | **Merge** | Shape ▸ Density | same meaning as grain density |
| `chHop` <sub>chladniOnly</sub> | Hop length | 0.2–3 (1) | **Advanced** | Chladni ▸ Hop length | sim tuning |
| `chDrift` <sub>chladniOnly</sub> | Drift toward the still lines (sand finds them faster) | 0–2 (1) | **Advanced** | Chladni ▸ Drift | sim tuning |
| `chCreep` <sub>chladniOnly</sub> | Creep toward the still line (thinner lines) | 0–3 (1) | **Advanced** | Chladni ▸ Creep | sim tuning |
| `chFall` <sub>chladniOnly</sub> | Sand falls off the free edges | on/off (on) | **Advanced** | Chladni ▸ Sand falls off | physics detail |
| `chPowder` <sub>chladniOnly</sub> | Fine powder — gathers at the antinodes (Faraday) | on/off (off) | **Advanced** | Chladni ▸ Fine powder | physics detail |
| `chEdge` <sub>chladniOnly</sub> | Show the plate's edge | on/off (on) | **Advanced** | Chladni ▸ Plate edge | drawing detail |
| `fmThick` <sub>formsOnly</sub> | Thickness | 0.1–1.2 (0.4) | **Remove** | — | thickness now follows Organic + traits |
| `fmRound` <sub>formsOnly</sub> | Edge (low = flat with tight rim, 1 = egg) | 0.2–1.2 (0.45) | **Remove** | — | roundness ↔ pointed lobes is the POINT trait (brightness) |
| `fmTilt` <sub>formsOnly</sub> | Tilt toward the light ° | 0–85 (40) | **Merge** | Shape ▸ More ▸ Light | one light control for the merged body |
| `fmSpace` <sub>formsOnly</sub> | Spacing (overlap ← → apart) | 0.2–1.6 (0.7) | **Remove** | — | body spacing came from the random phrase path |
| `fmSpread` <sub>formsOnly</sub> | Direction (into depth ← → sideways) | 0–1 (0.55) | **Remove** | — | random path removed |
| `fmPersp` <sub>formsOnly</sub> | Perspective | 0–1 (0.5) | **Remove** | — | single body, no depth path |
| `fmLight` <sub>formsOnly</sub> | Light (contrast) | 0–1 (0.85) | **Merge** | Shape ▸ More ▸ Light | four Light sliders (Forms, Shell, Fungus, Bodies) → one |
| `fmAO` <sub>formsOnly</sub> | Crevice shadow | 0–3 (1.2) | **Merge** | Shape ▸ More ▸ Shadow | crevice/contact/rim shadow → one |
| `fmSoft` <sub>formsOnly</sub> | Soft edge (grain scatter) | 0–4 (1) | **Merge** | Shape ▸ More ▸ Softness | art multiplier on the EDGE trait |
| `shTurns` <sub>shellOnly</sub> | Turns | 0.2–4 (1.6) | **Remove** | — | Shell / horn rejected |
| `shExpand` <sub>shellOnly</sub> | Expansion per turn | 1.1–12 (3) | **Remove** | — | Shell rejected |
| `shOpen` <sub>shellOnly</sub> | Clear centre (distance from axis) | 0–0.9 (0.3) | **Remove** | — | Shell rejected |
| `shTravel` <sub>shellOnly</sub> | Travel along axis (0 = flat coil) | -3–3 (0.8) | **Remove** | — | Shell rejected |
| `shTilt` <sub>shellOnly</sub> | View tilt ° | 0–85 (35) | **Remove** | — | Shell rejected |
| `shRot` <sub>shellOnly</sub> | View rotate ° | 0–360 (0) | **Remove** | — | Shell rejected |
| `shLight` <sub>shellOnly</sub> | Light (contrast) | 0–1 (0.85) | **Remove** | — | Shell rejected |
| `shAO` <sub>shellOnly</sub> | Crevice shadow | 0–3 (1) | **Remove** | — | Shell rejected |
| `shRibs` <sub>shellOnly</sub> | Growth lines (syllables, pauses) | 0–2 (0.35) | **Remove** | — | Shell rejected |
| `fsPetals` <sub>fungusOnly</sub> | Petals (rose curve, 0 = none) | 0–12 (3) | **Remove** | — | lobe count is the LOBES trait (speech rate) |
| `fsDepth` <sub>fungusOnly</sub> | Petal depth | 0–2 (0.8) | **Merge** | Shape ▸ Organic | lobe depth is part of Organic |
| `fsTwist` <sub>fungusOnly</sub> | Spiral twist | -3–3 (1) | **Remove** | — | twist is the SWIRL trait (F0 range) |
| `fsCenter` <sub>fungusOnly</sub> | Clear centre | 0–0.6 (0.18) | **Advanced** | Shape ▸ More ▸ Clear centre | liked; fixed default 0.26 |
| `fsLobes` <sub>fungusOnly</sub> | Syllable lobes | 0–3 (1) | **Remove** | — | syllable lobes → LOBES trait |
| `fsRings` <sub>fungusOnly</sub> | Growth rings (pauses) | 0–2 (0.4) | **Advanced** | Shape ▸ More ▸ Pause rings | optional growth rings at pauses (default off) |
| `fsRim` <sub>fungusOnly</sub> | Rim darkness | 0–2 (1) | **Merge** | Shape ▸ More ▸ Shadow | rim darkness = shadow |
| `fsLight` <sub>fungusOnly</sub> | Light (shadow side) | 0–1 (0.5) | **Merge** | Shape ▸ More ▸ Light | one light |
| `fsSoft` <sub>fungusOnly</sub> | Soft edge | 0–3 (1) | **Merge** | Shape ▸ More ▸ Softness | one softness |
| `bdRound` <sub>bodiesOnly</sub> | Roundness (light centre, dark rim) | 0–2 (1) | **Remove** | — | POINT trait |
| `bdLight` <sub>bodiesOnly</sub> | Light (shadow side) | 0–1 (0.7) | **Merge** | Shape ▸ More ▸ Light | one light |
| `bdDrift` <sub>bdDriftRow</sub> | Drift (body travels as it grows) | 0–1.5 (0.6) | **Remove** | — | drift direction was random |
| `bdLayer` <sub>bodiesOnly</sub> | Layering (front bodies hide back ones) | 0–1 (1) | **Remove** | — | one body |
| `bdShadow` <sub>bodiesOnly</sub> | Contact shadow | 0–3 (1) | **Merge** | Shape ▸ More ▸ Shadow | one shadow |
| `bdSoft` <sub>bodiesOnly</sub> | Soft edge | 0–3 (1) | **Merge** | Shape ▸ More ▸ Softness | one softness |

#### Spectrogram (31)

| control | label | range (default) | decision | becomes | reason |
|---|---|---|---|---|---|
| `sgLayout` | Layout | linear / rows / polar (linear) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgStyle` | Mark style | grain / lines / halftone (grain) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgScale` | Frequency scale | log / mel / linear (log) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgRotate` | Rotate 90° (time runs downward) | on/off (off) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgFlip` | Flip frequency axis | on/off (off) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgMirror` | Mirror (symmetric) | on/off (off) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgSkipSilence` | Remove pauses | on/off (off) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgBands` | Frequency bands | 8–256 (96) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgCols` | Time columns | 20–800 (360) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgFmin` | Lowest frequency (Hz) | 40–1000 (80) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgFmax` | Highest frequency (Hz) | 1000–8000 (7000) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgRange` | Dynamic range (dB) | 20–100 (60) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgGamma` | Contrast (gamma) | 0.3–5 (1.6) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgThresh` | Threshold (cut quiet energy) | 0–0.9 (0.1) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgTilt` | High-frequency boost (dB/oct) | 0–10 (4) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgTSmooth` | Time smoothing | 0–10 (1) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgFSmooth` | Frequency smoothing | 0–6 (0) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgSize` | Size | 0.2–1 (0.75) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgMargin` | Side margin | 0–0.25 (0.06) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgOffsetY` | Vertical position | -0.5–0.5 (0) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgGap` | Gap between bands | 0–0.95 (0.15) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgRows` | Rows (rows layout) | 1–16 (4) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgRowGap` | Row spacing (rows layout) | 0–0.8 (0.25) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgInner` | Inner radius (polar) | 0–0.9 (0.25) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgSweep` | Sweep angle (polar) | 30–360 (360) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgStart` | Start angle (polar) | 0–360 (0) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgLoud` | Loudness scales height | 0–1 (0) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgWarpPitch` | Melody wave | 0–3 (0) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgWarpNoise` | Organic warp | 0–3 (0) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgWarpFreq` | Warp scale | 0.5–20 (4) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |
| `sgJitter` | Grain scatter | 0–3 (0.5) | **Remove** | — | Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14 |

#### Spectral grain (10)

| control | label | range (default) | decision | becomes | reason |
|---|---|---|---|---|---|
| `tone` | Tone | light / dark / auto / custom (light) | **Keep** | Colour ▸ Paper (light / dark / custom) | primary |
| `bgColor` <sub>customTone</sub> | background | colour (#2a3fd6) | **Merge** | Colour ▸ Paper (custom swatch) | shown only for custom paper |
| `inkColor` <sub>inkWrap</sub> | ink | colour (#f4f1ea) | **Advanced** | Colour ▸ More ▸ Ink | auto by default |
| `inkAuto` <sub>customTone</sub> | Ink follows the background (black or white) | on/off (on) | **Advanced** | Colour ▸ More ▸ Ink follows paper | on by default |
| `density` | Grain density | 0.1–3 (1) | **Keep** | Shape ▸ Density | primary art knob |
| `dot` | Grain size | 0.3–4 (1) | **Advanced** | Shape ▸ More ▸ Grain size | detail |
| `depth` | Grey depth | 0–1 (0.6) | **Advanced** | Shape ▸ More ▸ Grey depth | detail |
| `contrast` | Frequency contrast | 0.5–4 (1.6) | **Remove** | — | per-band "frequency contrast" makes wedges/rings (rejected); new body has no bands |
| `rough` | Roughness (noisy sounds) | 0–3 (1) | **Advanced** | Shape ▸ More ▸ Roughness | noise → scatter detail |
| `dust` | Dust | 0–1 (0.15) | **Advanced** | Shape ▸ More ▸ Dust | texture |

#### Marks & colour (26)

| control | label | range (default) | decision | becomes | reason |
|---|---|---|---|---|---|
| `showMarks` | Show the marks (grain / symbols / highlights) — off leaves t | on/off (on) | **Merge** | Marks ▸ None | a "None" option of Marks |
| `marks` | Marks | dots / ipa (dots) | **Keep** | Shape ▸ Marks (grain / IPA / IPA + words / none) | primary |
| `symSet` | Symbols in the marks (any characters, e.g. ●⌃◼︎⎮ · empty = I | text | **Advanced** | Marks ▸ More ▸ Custom symbols | v12 feature |
| `symPick` <sub>symOnly</sub> | Which symbol a mark gets | sound / mix (sound) | **Advanced** | Marks ▸ More ▸ Symbol choice | v12 feature |
| `ipaGrid` | Grid — IPA marks sit in a fixed grid (highlights become equa | on/off (off) | **Advanced** | Marks ▸ More ▸ Grid | v12 feature |
| `gridCols` <sub>gridOnly</sub> | Grid size (columns across the poster) | 8–120 (48) | **Advanced** | Marks ▸ More ▸ Grid size | grid only |
| `gridGap` <sub>gridOnly</sub> | Gap between cells | 0–0.5 (0.12) | **Advanced** | Marks ▸ More ▸ Grid gap | grid only |
| `ipaSize` <sub>sizeOnly</sub> | Symbol size | 4–40 (14) | **Advanced** | Marks ▸ More ▸ Symbol size | detail |
| `ipaDensity` | Symbol density | 0.1–5 (1) | **Merge** | Shape ▸ Density | one density for grain and symbols |
| `ipaWeight` | Symbol weight | 300 / 400 / 600 / 800 (600) | **Advanced** | Type ▸ More ▸ Symbol weight | type detail |
| `ipaSpread` | Phonetic spread (best match ← → whole chart) | 0–1 (0.45) | **Advanced** | Marks ▸ More ▸ Phonetic spread | default 0.45 (whole chart present) |
| `wordMix` | Transcript words in the symbol mix | 0–0.5 (0.06) | **Merge** | Marks = "IPA + words" | option of Marks; amount in More |
| `colorMode` | Colour | mono / sound / highlight / three (mono) | **Keep** | Colour ▸ Colour (mono / voice palette / highlights) | primary |
| `threeBy` <sub>threeOnly</sub> | Colour by | pitch / loud (pitch) | **Remove** | — | colour = pitch third against the speaker’s own median (fixed ±2 st), not rank |
| `col1` <sub>threeOnly</sub> | low | colour (#0078bf) | **Advanced** | Colour ▸ More ▸ Override palette | palette comes from the voice |
| `col2` <sub>threeOnly</sub> | mid | colour (#ff48b0) | **Advanced** | Colour ▸ More ▸ Override palette | as col1 |
| `col3` <sub>threeOnly</sub> | high | colour (#ffd400) | **Advanced** | Colour ▸ More ▸ Override palette | as col1 |
| `threeDither` <sub>threeOnly</sub> | Dither (soft borders between the colours) | 0–1 (0.35) | **Advanced** | Colour ▸ More ▸ Dither | detail |
| `colorKey` <sub>threeOnly</sub> | Show colour key on the poster | on/off (on) | **Advanced** | Colour ▸ More ▸ Colour key | detail |
| `threeBox` <sub>threeOnly</sub> | As highlights — box in the colour, symbol in its complement | on/off (off) | **Merge** | Colour = Highlights | highlight is a Colour option |
| `gradBox` <sub>gradAny</sub> | Gradient highlights — each box is a 2-point gradient: its mo | on/off (off) | **Advanced** | Colour ▸ More ▸ Gradient highlights | v13 feature |
| `gradSpan` <sub>gradOnly</sub> | Gradient span (seconds later in the voice) | 0.1–4 (0.8) | **Advanced** | Colour ▸ More ▸ Gradient span | gradient only |
| `gradAngle` <sub>gradOnly</sub> | Gradient direction (° — 0 left → right, 90 top → bottom) | 0–360 (90) | **Advanced** | Colour ▸ More ▸ Gradient direction | gradient only |
| `colorChroma` <sub>soundOnly</sub> | Colour strength | 0–2 (1) | **Advanced** | Colour ▸ More ▸ Colour strength | default from CPP (clarity) |
| `colorSymbol` <sub>soundOnly</sub> | Colour per symbol (sound ← → symbol's place) | 0–1 (0.5) | **Advanced** | Colour ▸ More ▸ Colour per symbol | detail |
| `ipaLine` | Show IPA line on the poster | on/off (off) | **Advanced** | Type ▸ More ▸ IPA line | detail |

#### Outline & shape (21)

| control | label | range (default) | decision | becomes | reason |
|---|---|---|---|---|---|
| `outline` | Outline — a smooth closed line around the shape | on/off (off) | **Advanced** | Shape ▸ More ▸ Outline | v13/v14 line + fill, kept as an advanced group |
| `outlineLive` <sub>outlineOnly</sub> | Live — the line follows the shape while it plays | on/off (on) | **Advanced** | Outline ▸ Live | outline group |
| `outlineDraw` <sub>traceOnly</sub> | Trace time after the voice ends (s, 0 = at once) | 0–5 (1.6) | **Advanced** | Outline ▸ Trace time | outline group; last frame must equal PNG → trace ends before the video ends |
| `outlineSplit` <sub>outlineOnly</sub> | Shapes | auto / whole / phrase (auto) | **Advanced** | Outline ▸ Shapes | outline group |
| `outlineFit` <sub>outlineOnly</sub> | The line runs | auto / around / centres (auto) | **Advanced** | Outline ▸ Line runs | outline group |
| `outlineGap` <sub>outlineOnly</sub> | Distance from the shape (around) | 0–60 (10) | **Advanced** | Outline ▸ Distance | outline group |
| `outlineSmooth` <sub>outlineOnly</sub> | Smoothness (every outer point ← → soft hull) | 0–1 (0.45) | **Advanced** | Outline ▸ Smoothness | outline group |
| `outlineRound` <sub>outlineOnly</sub> | Simplify (the shape ← → a circle) | 0–1 (0) | **Advanced** | Outline ▸ Simplify | outline group |
| `outlineStray` <sub>outlineOnly</sub> | Ignore stray grain (small islands, lone dots) | 0–1 (0.35) | **Remove** | — | fixed default |
| `outlineLine` <sub>outlineOnly</sub> | Draw the line | on/off (on) | **Advanced** | Outline ▸ Draw line | outline group |
| `outlineWidth` <sub>outlineOnly</sub> | Line width | 0.5–15 (4) | **Advanced** | Outline ▸ Width | outline group |
| `outlineColor` <sub>outlineOnly</sub> | line colour | colour (#ffffff) | **Merge** | Colour (palette / ink) | line colour from the palette by default |
| `outlineFill` <sub>outlineOnly</sub> | Line width | none / solid / two / voice / three (none) | **Advanced** | Outline ▸ Fill | outline group |
| `fillBool` <sub>fillOnly</sub> | Where shapes overlap | xor / union (xor) | **Advanced** | Outline ▸ Overlaps | outline group |
| `fillColor` <sub>fillCols</sub> | fill | colour (#ff5a1f) | **Merge** | Colour (palette) | fill from the palette by default |
| `fillColor2` <sub>fillCol2</sub> | to | colour (#2a3fd6) | **Merge** | Colour (palette) | as fillColor |
| `fillDir` <sub>fillGrad</sub> | Gradient | linear / radial (linear) | **Advanced** | Outline ▸ Gradient | outline group |
| `fillAngle` <sub>fillGrad</sub> | Gradient direction (°) | 0–360 (90) | **Advanced** | Outline ▸ Gradient direction | outline group |
| `fillAlpha` <sub>fillOnly</sub> | Fill opacity | 0–1 (1) | **Advanced** | Outline ▸ Fill opacity | outline group |
| `fillPos` <sub>fillOnly</sub> | The fill sits | behind / over (behind) | **Advanced** | Outline ▸ Fill sits | outline group |
| `fillCut` <sub>outlineOnly</sub> | Marks only inside the shape (the overlaps cut them too) | on/off (off) | **Advanced** | Outline ▸ Marks only inside | outline group |

#### Typography (5)

| control | label | range (default) | decision | becomes | reason |
|---|---|---|---|---|---|
| `font` | Typeface | Inter / Space Grotesk / Instrument Serif / JetBrains Mono (Inter) | **Keep** | Type ▸ Typeface | primary |
| `typeScale` | Keyword scale | 0–2 (0.7) | **Advanced** | Type ▸ More ▸ Keyword scale | detail |
| `title` | Title | text | **Keep** | Type ▸ Title / Info (text) | content |
| `info` | Info | text | **Merge** | Type ▸ Title / Info (text) | same text block as Title |
| `showData` | Show voice data line | on/off (on) | **Merge** | Type ▸ Voice data line | checkbox under the text; shows the readout values on the poster |

#### Animation (11)

| control | label | range (default) | decision | becomes | reason |
|---|---|---|---|---|---|
| `autoplay` | Play automatically after recording | on/off (on) | **Advanced** | Voice ▸ More ▸ Play after recording | on by default |
| `loop` | Loop | on/off (off) | **Advanced** | Export ▸ More ▸ Loop | detail |
| `speed` | Speed | 0.25–2 (1) | **Advanced** | Export ▸ More ▸ Speed | detail |
| `glow` | Afterglow (new grain flares up) | 0–2 (0.6) | **Advanced** | Export ▸ More ▸ Afterglow | new grain flares then stays (persistence holds); default 0.3 |
| `trail` | Trail fade (old growth fades) | 0–1 (0) | **Remove** | — | old growth fading contradicts "every mark stays" |
| `pulse` | Pulse (breathes with loudness) | 0–2 (0.4) | **Remove** | — | camera scale makes the last video frame differ from the PNG |
| `zoom` | Camera push-in | 0–1 (0) | **Advanced** | Export ▸ More ▸ Push-in | ends at scale 1, so the last frame still equals the PNG |
| `liveSpec` | Live frequency strip while playing | on/off (on) | **Remove** | — | the strip exists only while playing → last frame ≠ PNG; the readout shows the moment instead |
| `captions` | Captions (from the transcript) | line / words / off (line) | **Keep** | Type ▸ Captions (off / line / words) | primary for video |
| `capPos` | Caption position | bottom / middle / growth (bottom) | **Advanced** | Type ▸ More ▸ Caption position | detail |
| `capSize` | Caption size | 14–70 (30) | **Advanced** | Type ▸ More ▸ Caption size | detail |
