# Phase 2 port status: visuals

Source of truth: `docs/index.html` (v11) + `docs/v3-live.html` (live colonies). Every setting of the web panel is listed
here. `[x]` = ported and checked against the web (`td/tests/RESULTS.md`), `[~]` = ported, check pending or partial,
`[ ]` = not yet, `[-]` = not ported (reason given).

## How it is built (short)

- `vp_core/jsmath.py`: `mulberry32`, `hashStr`, `vnoise`, `smooth`, `percentile`, JS rounding, bit-exact with the web
  (vectorised mulberry32: the value of call *k* is a hash of the counter, so a run of calls is one numpy expression).
- `vp_core/webfeat.py`: the web `analyse()` (16 kHz, 20 ms frames, same names, ranges, float32 storage) + resampler.
  Posters use these features so they match the browser; the phase-1 analyser keeps driving the debug panel and live input.
- `vp_core/organisms/*.py`: one module per organism, same maths and the same random-number order as the web, so the
  same voice + settings + Variation gives the same dots. Grain loops are vectorised in numpy.
- `vp_core/poster.py`: dots (6 grey buckets), budget, dust, tone, the numpy rasteriser (anti-aliased squares,
  exact source-over compositing), accumulation layer for playback, PNG writer.
- TouchDesigner: one Script TOP `poster` draws everything with numpy (the phase-1 debug panel proved this path).
  Text (title, keyword, IPA symbols) is rendered by a Text TOP into a glyph cache and composited in numpy.
- Validation: `td/tools/webref.js` renders the web tool headlessly and dumps its features, dots and PNG for the same
  sound + settings; `td/tests/test_webparity.py` compares (features, dot positions, image difference).

## Checklist

### 1. Renderer
- [x] Web analysis port (`analyse`: loud, silent, pitchN, hz, bright, flat, spec[48], mag, cen, pauses, onsets, stats, trim): bit-identical to the browser on 4 test sounds
- [~] Any sample rate → 16 kHz mono: exact for 16 kHz input; other rates use a windowed-sinc resampler (the browser uses its own, so posters from 44.1 / 48 kHz files can differ very slightly)
- [x] Seed = hashStr(voice key) XOR (Variation+1)·2654435761 (= web seed in every test); Variation ‹ › Shuffle
- [x] Dots `[x, y, size, t]` in 6 grey buckets, ALPHA `[0.22, 0.36, 0.5, 0.66, 0.82, 1]`, Grey depth
- [x] Budget `260000 · density / voices`; Layer all voices (seed + k·101): dots identical to the web (3 layered cases)
- [x] Dust (`30000 · dust` dots, t = 0): identical dots
- [x] Grain density, Grain size, Grey depth, Frequency contrast, Roughness (Grain page)
- [x] Tone light / dark / auto (median pitch < 165 Hz → dark)
- [x] Rasteriser: filled squares, min 0.6 px (1.5 px above 2000 px wide), anti-aliased (exact pixel coverage), source-over
- [x] Grain accumulation while playing: only new dots per frame into a persistent layer (feedback), sparse updates (~25 ms / frame at 800 px)
- [x] Shared 3D renderer `render3D` (normals, perspective, 500×707 depth buffer, crevice shadow, stipple). Mesh, depth buffer, blur and shading follow the web to the bit; the stipple is drawn with numpy in one go (same statistics, own random numbers): grain counts within 0.2 %, image difference = the grain's own noise

### 2. Organisms (all settings)
- [x] **Forms**: Thickness, Edge, Tilt toward the light, Spacing, Direction, Perspective, Light, Crevice shadow, Soft edge (+ Growth, Chaos, Scatter, Pitch steering, Roughness)
- [x] **Bodies**: Roundness, Light, Drift, Layering, Contact shadow, Soft edge (+ Growth, Chaos, Scatter, Avoid, Pitch, Branching, Width, Roughness). Dots identical to the web (same random numbers, same order)
- [x] **Colonies**: Growth, Chaos, Pitch steering, Width, Roughness, Frequency contrast. Dots identical to the web
- [x] **Live colonies (v3)**: Go live / Pause (`Live` toggle, switches the mic on), Clear, Exit live view, Fade, Mic sensitivity, New speaker after silence, Main colony size, Main colony growth time, Satellite size, Satellite spread; live frequency strip, pulse; Export PNG = snapshot (every stored dot, faded by age); Export video records the live view + the mic (press again to stop). The analyser node is emulated (Blackman window, 4096 FFT, smoothing 0.2). Fade is applied to the layer every frame (the web re-draws it every 1.2 s): same look, smoother
- [x] **Fungus / flower**: Petals, Petal depth, Spiral twist, Clear centre, Syllable lobes, Growth rings, Rim darkness, Light, Soft edge. Dots identical to the web
- [x] **Chladni**: Plate, Material, Plate size → lowest note, Q, Driven at, Pattern, Resonances at once, Exposure, Volume, Hops per frame, Sand, Hop length, Drift, Creep, Falls off edges, Fine powder, Show edge. Plate modes, resonances, excitation and motion field follow the web; the sand is simulated with numpy (statistically equal: grain counts within 0.5 %, density corr ≥ 0.999, image difference = the sand's own noise)
- [x] **Spectrogram**: Layout (linear / rows / polar), Mark style (grain / lines / halftone), Frequency scale (log / mel / linear), Rotate, Flip, Mirror, Remove pauses, Bands, Time columns, Fmin, Fmax, Dynamic range, Gamma, Threshold, HF boost, Time smoothing, Freq smoothing, Size, Side margin, Vertical position, Gap, Rows, Row spacing, Inner radius, Sweep, Start angle, Loudness scales height, Melody wave, Organic warp, Warp scale, Grain scatter. Dots identical to the web (mel scale: see below)
- [x] **Branching**: Growth, Chaos, Branching, Max branches, Start points, Scatter after pauses, Avoid crowding, Pitch steering, Width. Dots identical to the web
- [x] **Shell**: Turns, Expansion, Clear centre, Travel along axis, View tilt, View rotate, Light, Crevice shadow, Growth lines (+ Growth, Chaos, Pitch, Width). Tube mesh identical to the web; stipple via the shared 3D renderer (grain counts within 0.05 %, image difference = the grain's own noise)

### 3. Marks
- [x] Dots (grain): mono, sound colour, 3 colours (which dot gets which colour follows the web's hash of the dot's index)
- [x] IPA symbols: Symbol size, Symbol density, Symbol weight, Phonetic spread (59 consonants, similarity matrix).
  Same symbols, positions, sizes, colours and alpha as the web (every mark compared)
- [x] Phonetic classifier (manner / place / voicing per frame, F1/F2, noise peak): identical to the web per frame
- [x] Transcript words in the mix (typed Transcript parameter: words timed by syllables over the voiced frames, as
  the web does without Whisper word timing; no transcript → the Keyword)
- [x] IPA line on the poster (mono / sound / highlight / 3 colours)

### 4. Colour
- [x] Mono · Sound colour (CIELAB, Colour strength, Colour per symbol) · Highlight (box + complementary letter):
  colours identical to the web
- [x] 3 colours by pitch / loudness, Dither, themes Riso, Ember, Ocean, Forest, Signal, Pastel, Mono + custom colours
  (Theme fills Col1-3; editing a colour switches the menu to Custom), colour key
- Note: where coloured dots overlap inside one grey level, the port mixes their colours by coverage; the browser
  paints them one after another (last on top). Same colours, slightly softer overlaps; exact for single colours.

### 5. Poster layout
- [x] Title, Info (multi-line with |), knocked-out text (outline in the background colour, as the web's stroke)
- [x] Keyword (per voice, or Suggest keyword): weight ← loudness, tracking ← speech rate, Keyword scale, random
  placement per variation: same positions, sizes, weights and tracking as the web
- [x] Data line (name · Hz · syl/s · silence · s), Show voice data; live view shows the live data line
- [x] Typeface: Inter, Space Grotesk, Instrument Serif, JetBrains Mono. TD draws glyphs with a Text TOP
  (`glyph_text`) from the fonts installed on the computer (the web loads them from Google Fonts, the TD port is
  offline): install the four families. Symbols a font lacks (Inter has no ɴ ʀ ⱱ ɽ ʁ ʟ) fall back to Noto Sans /
  Segoe UI / Arial Unicode MS / Lucida Sans Unicode / DejaVu Sans, as the browser falls back.
  Type layout is compared with the web using the same fonts (PIL): fixed positions identical, width-dependent
  positions within a few px (font rasterisers differ).
- [x] A-series format for export (A3 default, A0-A6)

### 6. Animation
- [x] Play / Stop, Speed, Loop, Play automatically after recording
- [x] Afterglow, Trail fade, Pulse, Camera push-in (Transform TOP `camera`), Live frequency strip
- [x] Chladni live sand during playback (Exposure = final: the sand itself moves, snapshots that fade)

### 6b. Live (TD only: every organism driven by the microphone)
- [~] **Live page**: Go live, Live mode Rolling / Session, window, Update every, Transition Grow / Crossfade, Voice
  threshold, Mic gain, Session stop after silence, Show type, Show meter, Save live audio as a voice, Clear, Exit live
  view. Colonies keep the v3 per-frame live growth; every other organism is recomputed from the recent mic audio
  (`vp_core/livepost.py`) in a background thread (0.3-2 s per poster) and blended in. Main-thread frames stay
  < 0.1 s while a recompute runs (pytest). Needs a check in real TD (GIL load, frame rate).
- [~] **out_live** (Null TOP after `compose`): the clean live output; the container shows it while in live view
  (Output > Container shows = Live forces it).
- [~] Mic check: level meter, `MIC SENDS SILENCE` warning (Textport + on the output) after 3 s of digital zeros
  (macOS permission), in_mic device printed on Go live; the recorder takes each frame's time slice once (it could be
  fed twice when TD cooked it again in the same frame).
- [x] Export PNG / video in live view, Save live audio → a normal voice (poster, PNG, video from it)

### 7. Output
- [x] Preview at screen size (Output > Preview width, height = width · √2)
- [x] PNG export, A3 300 dpi (3508 × 4961), any A-format + dpi, rendered in strips with marks and type (strips are
  pixel-identical to a one-piece render)
- [~] Video export with audio (Movie File Out TOP `video_out`, real time): built, needs a check in TD
- [x] Voice data readout (Text DAT `voice_data`: duration, median f0, loudness, brightness, silence, rate, pauses,
  IPA line, manner mix)

### 8. Parameters on `voice_poster`
- [x] Pages Voices, Organism, Grain, Marks, Colour, Layout, Animation, Output (+ phase-1 Input, Analysis, Debug); a rebuild keeps the settings
- [x] Organism-specific settings show only for the selected organism (the others are removed and their values kept in storage)

### Voices (web "Voices" + "This voice" panels)
- [x] Voices folder (WAV / AIFF), current voice, Record (mic) → new WAV, Add audio file, Demo voice (bit-identical to the web demo), Delete (moves to voices/deleted)
- [x] Name, Keyword, Transcript per voice (saved next to the WAV), Suggest keyword

## Checking it in TouchDesigner

Once: install the fonts Inter, Space Grotesk, Instrument Serif and JetBrains Mono on the computer (free, Google
Fonts / JetBrains; TD only sees installed fonts and makes no downloads). Drag `td/build_voice_poster.py` into
/project1 → right-click → Run Script. Textport: `[voice_poster] built ...` and one line `glyph_text optional
parameters found: ...`; any `[voice_poster] WARNING` line → paste it back. Voices page → **Add demo voice**.
The container viewer shows the poster (Output > Container shows = Poster). Each step below: change the Organism
menu (Organism page) and look at the viewer; only that organism's settings show on the Organism page.

| Organism | Set | You should see |
|---|---|---|
| Forms | Organism = Forms | Grey grain stipple of a few soft rounded 3D bodies floating in space, lit from top left, darker in creases; Fmtilt / Fmpersp tilt the view, Fmthick makes them fatter |
| Bodies | Bodies | Folded soft volumes in grain, layered, with shadows; Bdlayer / Bdshadow change the layering and shade |
| Colonies | Colonies | Round cell-like blooms, one per phrase, dense centres and grainy rims |
| Live colonies | Colonies, Live page → Go live, speak | Mic opens; blooms grow while you speak, a new cell after each pause (Livegap s); Clear empties; Exit live view back to the poster |
| Live (any other organism) | Live page → Go live, speak | Viewer switches to `out_live`; meter bar moves; after ~2 s the organism appears and reshapes every 1.5-2.5 s while you talk |
| Fungus | Fungus / flower | Spiral rose-curve growth from a clear centre; Fspetals = number of petals, Fstwist twists, Fsrings rings |
| Chladni | Chladni | Sand lines of a vibrating plate (nodal lines), symmetric pattern; Chplate / Chmaterial change the figure; play (Animation > Play) moves the sand live |
| Spectrogram | Spectrogram | Frequency over time as grain (low at the bottom); Sglayout = rows / polar, Sgstyle = lines / halftone |
| Branching | Branching | Root / coral lines growing from Seeds start points, splitting more with Branch |
| Shell | Shell / horn | A 3D tube coiling from a small tip to a wide mouth, stippled with light and crevice shadow; Shturns = coils, Shtravel stretches it along the axis |

Then, with any organism:
- Marks page: Marks = IPA symbols → the grain becomes letters (ʃ, m, ŋ, …); Symbol size / density / weight change
  them; Ipaline on → a row of the voice's consonants above the data line. Transcript (Voices page, typed) + Wordmix
  → some marks become words.
- Colour page: Colour = Sound colour (each mark coloured by its sound), Highlight (coloured box + complementary letter;
  with Dots it looks like Sound colour), 3 colours (low / mid / high pitch or soft / loud; key at the bottom left).
  Theme = Ember etc. sets Low / Mid / High colour; editing a colour switches Theme to Custom.
- Layout page: Title / Info (| = new line) at the top, Keyword (Voices page) as a large word in the poster,
  data line at the bottom; Typeface changes all type.
- Animation page: Play → the poster grows in time with the voice and audio plays; Afterglow, Trail fade, Pulse,
  Camera push-in, live frequency strip at the bottom.
- Output page: Export PNG → `exports/poster_<voice>_<organism>_v<variation>_A3_300dpi.png` (3508 × 4961, about
  10-60 s); Export video + audio → plays once and writes the movie.

## Not ported
- [-] Whisper transcription, transcription language, Whisper model, auto-transcribe, Chrome live transcript: need a
  downloaded model or an online service (offline rule). The Transcript is typed.
- [-] Captions while playing: out of scope by Caspar's instruction (they depend on the transcript timing).
- [-] Looks / saved looks: no presets in TD (RESEARCH.md). The look values are listed in HANDOFF §3 as defaults.
- [-] Browser voice library (IndexedDB) and remembered settings (localStorage): TD keeps parameters in the .toe and
  voices as WAV files in the Voices folder.
- [-] MP3 / M4A / WebM decoding: Python has no decoder. Use WAV / AIFF, or play the file through Source = Audio file
  and Record it.
- [-] Exact grain of the 3D stipple (Forms, Shell): the web draws it in a data-dependent random-number order that only
  a per-grain Python loop could replay (seconds per poster in TD). The port draws the same statistics with numpy;
  same bodies, light, shadows and grain density, different individual grains.
- [~] Spectrogram, mel scale: the top band edge (7000 Hz) sits exactly on an FFT bin edge; Chromium's pow / log10
  round `imel(mel(7000))` to 7000.000000000001, Python (and Node) to 6999.999999999997, so the browser's top band
  reads one bin more. Same grains; a few cells land on a neighbouring grey level or get one grain more / less
  (99.995 % of dots identical in the test case).
- [-] Exact sand grains of Chladni: each grain's hops draw a data-dependent number of random numbers, one grain after
  the other (~24 M steps per poster in a Python loop). The port moves all grains at once with numpy: same plate, same
  figures, same counts, different individual grains.
