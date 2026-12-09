# Voice Poster — handoff for the TouchDesigner port

Written 2026-12-03 by the Claude Code session that built the web tool (v4–v11). Read `td/RESEARCH.md` first: it covers
the analysis engine, the TD architecture, phases and tests. This file covers **what the visuals do**:

1. The shared model behind every organism
2. The sound features and how they drive the visuals
3. Every organism and what each of its settings does visually
4. Marks, colour, typography, animation, captions
5. What Caspar liked, rejected or asked to change
6. Known quirks and porting pitfalls

Source of truth: `docs/index.html` (= `docs/v11-chladni.html`). Function names below (`simBloom`, `render3D`, …) refer to
that file. Numbers are the web defaults; "frame" = one analysis frame of 20 ms (50 per second) unless noted.

---

## 1. The shared model

**Sheet.** Coordinates are normalised: x ∈ [0, 1] across the poster, y ∈ [0, √2] down (A-series, 1 : √2). Sizes are in
poster widths. Preview and the A3 export (3508 × 4961 px, 300 dpi) render the same dots at different scales.

**Dots.** Every organism outputs dots `[x, y, size, t]`. `t` ∈ (0, 1] is when the dot appears within the recording, used
for playback. The dots go into one of **6 grey buckets** with alpha `[0.22, 0.36, 0.5, 0.66, 0.82, 1]`.
- `pushDot(dots, x, y, size, t, e)` turns an energy `e` (0..1) into a bucket: `a = 1 − depth·(1 − e)`, then
  `bucket = floor((a − 0.2) / 0.8 · 6)`. **Grey depth** 0 = every dot full ink; 1 = grey follows energy fully.
- Dot size is almost always `0.0011 · dot · (0.5 + rnd)` (≈ 0.4–1.6 px on a 1000 px wide poster). Minimum drawn size is
  0.6 px on screen and 1.5 px at A3. Dots are drawn as filled squares, not circles.
- **Budget**: `260 000 · density / number_of_voices` dots per poster. Most organisms normalise their grain to this budget;
  Bodies and Chladni use per-area density instead (§3).
- **Dust**: `30 000 · dust` extra dots spread uniformly over the sheet, size `0.0009 · dot`, energy random 0..0.5, `t = 0`
  (always visible, also before playback starts). It gives the paper a printed, speckled feel.

**Tone.** Light = ink `#0e0e0e` on paper `#f0eee9`. Dark = `#efede8` on `#0c0c0c`. Auto = dark when the median pitch is
< 165 Hz. Light is the default and Caspar's usual choice. Chladni is the only built-in look that uses dark.

**Determinism.** All randomness is `mulberry32(seed)`. The seed is `hashStr("N|medHz|rate") XOR (variation+1)·2654435761`,
so the same recording + the same Variation number gives the same poster. "Shuffle" picks a random Variation.
`RESEARCH.md` asks for `mulberry32` / `vnoise` / `hashStr` to be ported bit-for-bit; that's what makes web and TD posters
comparable.

**Layer all voices.** Each voice runs the organism with `seed + k·101` and its share of the budget, into the same sheet.

**Reference images.** `node tools/render-test.js job.json` renders web posters headlessly as a contact sheet, either for
synthetic sounds (`steady`, `noise`, `speech`, `hum`, `demo`) or for a real file (`"sound": "file:/path.wav"`). Use it to
make reference images for side-by-side checks against the TD port. It needs the cloud environment `voice-poster`
(Playwright + CDN access); it's a dev tool and not part of TD.

---

## 2. Sound features and how they map to visuals

### 2.1 What the web analyses (`analyse()`)

16 kHz mono, FFT window 1024, hop 320 (20 ms). Leading/trailing silence is trimmed (±5 frames kept), so `t` and all
frame indices refer to the **trimmed** clip (`feat.startSec` = trim offset). `RESEARCH.md` §2 lists what's inaccurate
about this; the TD analyser keeps the same **names and ranges** so organism code ports 1:1.

| Name | Range | Definition (web) | Visual role, in short |
|---|---|---|---|
| `loud` | 0..1 | RMS dB in a 40 dB window under the clip's 98th percentile, smoothed ±1 | size, speed, width, thickness, ring radius |
| `silent` | 0/1 | `loud < 0.22` | pauses: new colonies / bodies, growth rings, ridges |
| `pauses` | list | silent runs ≥ 12 frames (240 ms) | Branching scatter, Fungus rings, Shell ridges |
| `onset` | 0/1 | peaks of smoothed `loud` > 0.35, ≥ 6 frames (120 ms) apart ≈ syllables | branching, lobes, twists, growth lines, IPA plosives |
| `pitchN` | −1..1 | semitones from the speaker's median pitch ÷ 9, clamped; held and decayed ×0.92 per frame when unvoiced; smoothed ±2 | steering, turning, lifting, spiral winding |
| `hz` | Hz / 0 | raw pitch (autocorrelation, 70–500 Hz), 0 = unvoiced | Chladni harmonics, IPA voicing |
| `bright` | 0..1 | spectral centroid mapped 400 → 3000 Hz, smoothed ±3 | Bodies harmonic-3 wobble, Forms flatness, Fungus ruffle |
| `flat` | 0..1 | spectral flatness, `√flat / 0.6`, smoothed ±3 = noisiness | grain scatter ("Roughness"), lumpiness |
| `spec[48]` | 0..1 | 48 log bands 80–7000 Hz, +4 dB/oct tilt re 250 Hz, 50 dB window under the 99.5th percentile, smoothed ±1 | grain amount and grey; band → position in Branching / Colonies / Spectrogram |
| `mag` | raw | full FFT magnitude per frame (512 bins) | Spectrogram, Chladni, phonetics |
| `cen` | Hz | raw centroid | phonetics |
| `stats` | — | `dur`, `medHz` (median pitch), `meanLoud`, `meanBright`, `silence` (fraction), `rate` (syllables per voiced second) | seed, keyword weight / tracking, data line, Auto tone |

`energy(i, b) = spec[i][b] ^ contrast` is what most organisms use. **Frequency contrast** sharpens the spectrum: high
values make the strongest bands dominate the grain, which in Colonies makes the band wedges more visible.

### 2.2 Derived features used by Bodies / Fungus / Shell / Forms (`bodyFeatures`)

- `E[i]`: total band energy of a frame (all 48 bands summed, so no band structure survives).
- **Energy clock** `clk`: advances by `E[i] / mean(E)` per frame. Shape inputs (`pE` pitch, `bE` brightness, `fE`
  flatness) are smoothed **on this clock** (rate 0.06·step). So when the voice is quiet or paused, the shape doesn't
  change. This is what removed the seams and ribs (§6).
- `tw`: syllable twist. Each onset adds ±1 (random sign), eased in over 25 clock units, × `branch · 0.8`.
- Growth parameter `u` ∈ 0..1 = cumulative energy fraction. Shapes grow with **energy**, not with time.

### 2.3 Mapping overview

| Sound | Branching | Colonies | Bodies | Fungus | Shell | Forms | Chladni | Spectrogram |
|---|---|---|---|---|---|---|---|---|
| loudness | step speed + branch width | ring radius ±25 % and ring thickness | growth rate (energy clock) | growth rate | tube radius (× Width) | body size | drive level (how hard the sand is thrown) | optional height (Loudness scales height) |
| pauses | prune + new colony (Scatter) | split into phrases = new cells | split into bodies (Scatter) | soft growth ring | strong ridge | split into bodies | resonances ring down | gaps (or removed) |
| syllables | branch points | — | twist of the outline | new lobe at the next golden-angle position | fine ridge | — | — | — |
| pitch | steering (melody curls branches) | centre drift + warp | turns drift direction + rotates outline | winds the spiral tighter (only forward) | lifts the tube along the axis | turns the path into depth | harmonic frequencies → which modes ring | optional wave |
| brightness | — | — | 3-lobe wobble | ruffle of the rim | — | bright = flatter | — | — |
| noisiness | grain scatter | radial scatter | edge fuzz | edge fuzz | stipple jitter | lumpier outline | unvoiced frames = noise excitation | grain scatter (Grain scatter) |
| spectrum | grain across the branch: lows one edge, highs the other | grain around the ring: lows top, highs bottom (mirrored) | grey texture only | grey texture only | — | — | which modes ring (with pitch) | the image itself |

---

## 3. Organisms

Each section: concept, settings (default, range), what changes visually. Shared sliders listed per organism are the ones
in the Growth panel (`growth`, `chaos`, …) that this organism actually reads; the rest of that panel does nothing for it.

### 3.1 Branching (`mode: 'growth'`, `simGrowth`)

Walkers grow like roots or coral. Phase 1 grows paths ("stamps": position, heading, half-width). Phase 2 fills each stamp
with grain, with the spectrum laid **across** the branch: band 0 on one edge, band 47 on the other.

| Setting | Default (range) | Visual effect |
|---|---|---|
| Growth / size | 1 (0.2–3) | total path length (`step = growth · 2.6 / N · (0.25 + 1.5·loud)`); longer, more sprawling |
| Chaos | 1 (0–3) | noise wiggle in heading (`× 0.45`); 0 = smooth curves |
| Branching (syllables) | 0.35 (0–1) | chance that a syllable splits a branch (child turns 0.5–1.4 rad, 70–85 % width) |
| Max branches | 12 (1–40) | cap on live walkers (keeps the widest); more = bushier |
| Start points | 2 (1–6) | number of initial colonies, placed at the emptiest spots |
| Scatter after pauses | 0.5 (0–1) | chance a pause ≥ 240 ms prunes half the walkers and starts a new colony elsewhere |
| Avoid crowding | 1 (0–3) | look-ahead ±0.6 rad on a 56-cell occupancy grid steers away from grown areas; 0 = branches cross |
| Pitch steering | 1 (0–3) | `turn += Δpitch · 3 · amp · dir`: melody curls branches |
| Width (loudness) | 1 (0.1–3) | half-width `(0.003 + 0.03·loud·weight) · branchWidth` |

Soft walls 0.06 from the edge turn walkers back toward the centre. Roughness scatters grain across and along the branch.

### 3.2 Colonies (`mode: 'bloom'`, `simBloom`) + v3 live colonies

Each phrase (voiced run; gaps ≤ 160 ms are merged; ≥ 4 frames long) becomes a cell that **blooms outward like rings**.
Nucleus at the emptiest spot; radius `R = √(phrase length / N) · 0.42 · growth` (0.03–0.6, clipped at the edge).
Per frame the ring radius is `R · (0.06 + 0.94·u^0.65) · (0.75 + 0.5·loud)` and the ring thickness is
`dr · (0.4 + loud · weight)`.
Grain for band b is placed at angle `±(b + rnd)/48 · π` around the ring: **lows at the top pole, highs at the bottom,
mirrored left/right**.
Warp: value noise over angle and time × `chaos · 0.55`, plus `sin(3φ) · pitch · 0.08 · pitchAmp`. The centre drifts with
pitch (`0.05 · pitchAmp · chaos`).

Uses: Growth (cell size), Chaos (fold / warp strength), Pitch steering, Width (ring thickness with loudness),
Roughness (radial scatter, × 10 ring widths). It ignores Branching, Max branches, Start points, Scatter and Avoid.

Two visible artefacts come straight from this design, and they're why Caspar asked for Bodies (§5):
- **Wedges ("bands")**: a peaky spectrum puts grain at fixed angles.
- **Rings**: loudness changes make the radius jump.

With a steady broadband sound (flat spectrum, constant loudness, no syllables) both disappear, and Colonies at
Growth 2.5 / Chaos 2 gives the soft folded bodies of the reference poster ("Recording 2"). With the same steady sound and
lower growth it gives a spiral rosette with a clear eye, which became the starting point for Fungus.

**v3 live colonies** (`docs/v3-live.html`, `liveStep`) is the only live-mic mode on the web. The TD port has it, and
a live mode for every other organism (TD only, `vp_core/livepost.py`, Live page; see PORT_STATUS "Live").
- **Speaker colony**: the first sound after a long silence starts a main colony that keeps growing,
  `r = R · (0.06 + 0.94 · (1 − e^(−t/τ)))`.
- **Satellites**: each phrase (silence > 0.24 s ends it) buds a small satellite cell next to the speaker colony.
- **Same rings**: rings are deposited with the same geometry as Colonies.

| Setting | Default | Effect |
|---|---|---|
| Fade | 0.03 | old dots fade by `(1 − fade)^age` |
| Mic sensitivity | 0.6 | silence gate `0.45 − 0.35·sens`, absolute floor `−75 + 25·(1 − sens)` dBFS |
| New speaker after silence | 3 s | silence longer than this starts a new main colony |
| Main colony size | 1 | main colony radius |
| Main colony growth time τ | 12 s | how slowly it reaches full size |
| Satellite size / spread | 1 / 1 | phrase-cell size and distance from the main colony |

### 3.3 Bodies (`mode: 'bodies'`, `simBodies` + `renderBodies`)

Soft rounded volumes, **no frequency bands**. Each phrase inflates one body; later bodies sit in front and cast a
contact shadow on earlier ones.

- **Split**: phrases split at pauses longer than `gapMax = 6 + (1 − scatter)² · 100` frames. Tiny runs (< 6 frames) join
  the previous body.
- **Size**: `R = 0.42 · growth · (energy share)^0.4`.
- **Placement**: each body overlaps the previous one's end, at distance `(prevR + R)(0.3 + 0.25·avoid)`. The spot is
  scored to stay on the sheet and away from other bodies (× Avoid). The drift direction leans 50 % toward the sheet centre.
- **Outline**: `R · ρ(u) · shape(θ)` around a drifting centre.
  - `ρ(u) = √(u · (1 + round·(1 − u)))`. It overshoots 1 before settling, which gives the **rim fold**.
  - `shape = 1 + Σ chaos·0.22 · amp_h · cos(hθ + phase + w·u·chaos + (pitch + twist)/h)` for h = 2, 3, 4 (harmonic 3 ×
    brightness), clamped ≥ 0.15.
- **Grain**: density per area is constant. The budget fills a disc of radius 0.36; extra bodies add grain, capped at
  2× budget. So Growth changes size, not tone.
  - **Angle**: sampled ∝ outline length × light `(1 + L·ρ·cos(θ − 45°))^(1+L)`. The light comes from the upper left, so
    the lower-right rims get dense.
  - **Grey**: from the light (shadow side darker), plus band energy as texture.
  - **Depth**: band b adds a hair of depth across the outline (lows inside, highs outside) × Width.

| Setting | Default (range) | Visual effect |
|---|---|---|
| Roundness | 1 (0–2) | 0 = flat disc fill; higher = light centre, dense rim, stronger rim fold |
| Light (shadow side) | 0.7 (0–1) | contrast between lit (upper left, sparse) and shadow side (lower right, dense) |
| Drift | 0.6 (0–1.5) | how far a body travels while it grows, in radii; 0 = concentric, more = smeared, lens-like volumes |
| Layering | 1 (0–1) | front bodies hide grain of earlier ones (mask from the filled outlines); 0 = transparent overlap |
| Contact shadow | 1 (0–3) | extra dense grain right next to a body in front (the dark crescents of the reference) |
| Soft edge | 1 (0–3) | edge fuzz; the lit side fades softly (×3), the shadow side stays crisp |

Shared sliders: Growth, Chaos (folding), Scatter (more bodies), Avoid (spacing), Pitch steering (turns the body),
Branching (syllable twist), Width (band depth), Roughness. Built-in look "Soft bodies": growth 1.2, chaos 1.6, scatter 0.7.

### 3.4 Fungus / flower (`mode: 'fungus'`, `simFungus`)

A rim grows out of a **clear centre**, like a fungal colony or a bud opening. Time runs outward: first sound = centre,
last sound = outer edge. The grain is laid **between successive rims**, so it's dense where the rim moves slowly and
light where it moves fast.

- **Base radius**: `R · (c0 + (1 − c0) · u^pw)`, with `R = 0.34 · growth` and `pw = 0.8 / (1 + 0.6 · rim)`.
- **Rose curve**: `1 + 0.5 · depth · cos(k · (θ − φ))`.
  - `φ = φ0 + twist · π · u + wind · pitchAmp · 1.5`, where `wind` = cumulative |Δpitch|. Melody only winds **forward**.
  - Because the rose keeps turning while it grows, every petal tip traces a spiral. Where a lobe moves away faster than
    the rim grows, the rim doubles back: that's the dark folds.
- **Lobes**: each syllable raises a lobe at the next **golden-angle** position (137.5°). The lobe swells over 8 % of the
  growth and then **stays**. Lobes are normalised so overall size stays put.
- **Ruffle**: 9-fold, `0.015 · chaos · (0.5 + bright)`, plus harmonics 1–3 × `0.2 · chaos`.

| Setting | Default (range) | Visual effect |
|---|---|---|
| Petals (rose curve) | 3 (0–12) | number of petals; 0 = round colony; 2 = a single curl (closest to the reference spiral) |
| Petal depth | 0.8 (0–2) | how deep the petals are; high = star / curl with strong folds |
| Spiral twist | 1 (−3..3) | how much the petals rotate while growing (sign = direction); 0 = straight petals |
| Clear centre | 0.18 (0–0.6) | radius of the empty eye at the start |
| Syllable lobes | 1 (0–3) | lobe strength per syllable |
| Growth rings (pauses) | 0.4 (0–2) | soft dark band just inside the rim at each pause |
| Rim darkness | 1 (0–2) | lower exponent `pw` piles grain toward the rim (darker rims, lighter inside) |
| Light (shadow side) | 0.5 (0–1) | upper-left light: shadow side denser |
| Soft edge | 1 (0–3) | radial fuzz, larger on the lit side |

Shared: Growth, Chaos, Pitch steering, Roughness. Looks: "Fungus spiral" (petals 3, depth 0.8, twist 1, growth 1.4) and
"Fungus curl" (petals 2, depth 0.9, twist 1, growth 1.5).

### 3.5 Shell / horn (`mode: 'shell'`, `simShell` + `render3D`)

Raup's shell-coiling model: a growing tube (circular cross-section) sweeps along a **logarithmic spiral**, seen through a
tilted orthographic camera. Time runs along the tube: first sound = the tip in the middle, last sound = the open mouth.
Mesh: 720 steps along × 72 around.

| Setting | Default (range) | Visual effect |
|---|---|---|
| Turns | 1.6 (0.2–4) | how many coils |
| Expansion per turn | 3 (1.1–12) | growth factor per turn (Variation nudges it ±15 %); high + few turns = horn |
| Clear centre | 0.3 (0–0.9) | distance of the tube from the axis, i.e. the open umbilicus; 0 = tightly wound |
| Travel along axis | 0.8 (−3..3) | 0 = flat ammonite coil; + = rises toward the viewer like a horn; − = away |
| View tilt ° | 35 (0–85) | camera tilt (Variation ±8°); 0 = top view |
| View rotate ° | 0 (0–360) | rotates the coil in its plane |
| Light (contrast) | 0.85 (0–1) | lit side sparse vs shadow dense |
| Crevice shadow | 1 (0–3) | darkening where the coil presses on itself (ambient occlusion from the depth buffer) |
| Growth lines | 0.35 (0–2) | ridges: fine at syllables (0.03), strong at pauses (0.09) |

Shared: Growth (scale on the sheet; > 1 bleeds off), Chaos (lobes 2/3/5 twisting along the tube), Pitch (lifts the tube
along the axis), Width (loudness swells the tube).

**`render3D`** (shared by Shell and Forms):
1. **Normals**.
2. **Projection**: optional perspective, then fit to the sheet (margin, × Growth).
3. **Depth buffer**: 500 × 707 px, rasterised triangles, plus a 2× box-blurred copy. Crevice shadow =
   `(blurred depth − depth) / 0.025 · ao`.
4. **Stipple**: candidate points per surface cell ∝ area × `(base + (1 − base) · dark^γ)`.
   - `dark = (1 − light)·0.5 + light·(1 − Lambert)`. Light direction ≈ (−0.5, −0.6, 0.62): upper left, in front.
   - Inner / back faces get 45 % light, so you see into the shell's mouth.
   - A point is kept only if nothing nearer covers it. Grey `0.35 + 0.65 · dark`.
   - Shell: `base 0.03, γ 2`. Forms: `base 0.1, γ 1.5`, plus soft scatter.

Caspar rejected the horn as the direction (§5), but liked that it was a 3D object. The renderer is the part worth porting.

### 3.6 Forms (`mode: 'forms'`, `simForms` + `render3D`)

Abstract soft 3D bodies **travelling away into space**, Caspar's direction after the horn.

- **Bodies**: each phrase becomes a thick, soft, rounded **superellipsoid "pillow"** (rounded rim, flattened in depth),
  leaning its top toward the light.
- **Order**: the first phrase is nearest; each next one moves away into space, under perspective, and tucks in behind.
- **Splitting**: phrases split at pauses (as Bodies) and long phrases are cut at `60 + (1 − scatter)·200` frames.
  At most 12 bodies; the weakest neighbours are merged.
- **Per body**:
  - size `R = (energy / max)^0.4`;
  - thickness `R · thick · (1.25 − 0.5·bright)`, so a bright voice gives flatter bodies;
  - lobes on harmonics 2/3, `0.1 · chaos · (0.6 + flatness)`, so a noisy voice gives lumpier bodies;
  - a random "wedge" (thicker on one side) `0.25 · chaos`.
- **Path**: each step `(prevR + R) · spacing` in direction `(cos a · s, sin a · s, −(1 − s) − 0.12)`, `s` = Direction.
  The angle `a` turns with Δpitch × 1.5 × Pitch steering, plus a little randomness.
- **Time**: each body draws from top to bottom while its phrase sounds.

| Setting | Default (range) | Visual effect |
|---|---|---|
| Thickness | 0.4 (0.1–1.2) | pillow depth; low = coin, high = boulder |
| Edge | 0.45 (0.2–1.2) | superellipse exponent; low = flat top with a tight rounded rim (the reference look), 1 = egg |
| Tilt toward the light ° | 40 (0–85, ±12 per body) | how much the top faces the upper-left light; shows the dark side wall as a crescent |
| Spacing | 0.7 (0.2–1.6) | overlap (low) ↔ apart (high) |
| Direction | 0.55 (0–1) | 0 = straight into depth (stacked), 1 = sideways (a row) |
| Perspective | 0.5 (0–1) | camera distance `(1 + extent) · (1.3 + 6 · (1 − p))`; high = strong size falloff |
| Light (contrast) | 0.85 (0–1) | lit tops sparse vs side walls dense |
| Crevice shadow | 1.2 (0–3) | dark where one body sits on / in front of another |
| Soft edge | 1 (0–4) | Gaussian scatter of every point (`× 0.004`); softer, more printed silhouettes |

Shared: Growth (scale; the look uses 1.15), Chaos, Scatter (more bodies), Pitch steering. Look "Forms": growth 1.15,
chaos 1, light tone. This is the closest so far to the reference poster.

### 3.7 Chladni (`mode: 'chladni'`, `chladniPlate`, `chladniGroups`, `simChladni`)

Sand on a plate vibrating with the voice, done physically, not with the cos·cos shortcut. This is the most expensive
organism (≈ 0.5 s per 10 s of voice in the browser).

**Plate**
- Thin free-edged Kirchhoff plate, side 1 × aspect.
- Modes by **Rayleigh–Ritz** with 12 × 12 free–free beam functions (Ritz 1909 / Warburton): bending-energy matrix →
  Jacobi eigensolver.
- Checked against Leissa (1969) for a free square plate at ν = 0.3: λ = 13.47, 19.6, 24.3, 34.8, 61.1 … within 0.5 %.
- The 3 rigid-body modes are dropped; ~90 elastic modes are kept, sampled on a 112-wide grid and cached per
  (aspect, ν).
- This part is pure math with no TD dependence, so port it straight to numpy (`numpy.linalg.eigh` replaces the Jacobi
  solver).

**Drive point**
- Modes vibrating at the same frequency (the symmetric pairs of a square plate) respond **together, in phase**.
- Each resonance group therefore has one shape `ψ = Σ φ_k(x_drive) · φ_k(x)` from mass-normalised modes.
- Groups the drive point can't excite are dropped. Example: the centre can't drive modes with a node at the centre.

**Voice → plate**
- Group g rings at `f = f1 · λ_g / λ_1`, with half-power bandwidth `f / Q`.
- **Voiced frames**: harmonics `h · f0` (measured pitch) through a Lorentzian `|S(h·f0)|² / (1 + ((h·f0 − f)/bw)²)`.
- **Unvoiced frames**: noise power density at f.
- At resonance the plate's *acceleration* is ∝ force · Q at any frequency, so there's no extra frequency weighting.
- In "Real time", every group rings down with energy time constant `τ = Q / (2π f)`.
- Groups at different frequencies add in energy: `A(x) = √Σ E_g ψ_g(x)²`. Only the strongest `chRes` groups are used.
- **Reference level** = the 85th percentile of the plate's peak motion over the clip. Volume = how many times gravity the
  peak acceleration reaches in loud moments.

**Sand** (`np` grains, start uniform; plate updated every 3 frames, longer clips less often, at most ~240 updates)
- **Thrown**: a grain is thrown when local acceleration `A · scale > 1 g`. It hops a random distance
  `0.008 · hop · min(acc − 1, 4)`, plus a kick **down the slope of the motion**, away from antinodes (× Drift).
- **Creeping**: if `acc ≤ 1` it creeps toward the still line (× Creep). This is why real Chladni lines are thinner than
  the quiet band.
- **Edges**: grains that hop past a free edge fall off.
- **Fine powder** reverses the drift and goes to the antinodes (Faraday).

| Setting | Default (range) | Visual effect |
|---|---|---|
| Plate | Square | Square or 1 : √2 poster plate (less symmetric, less clean figures) |
| Material | Brass (ν 0.34) | Poisson's ratio: small shifts in which modes / figures appear |
| Plate size → lowest note f1 | 60 Hz (15–400) | low = big plate = higher modes hit by the voice = more, finer lines; high = few, simple figures |
| Resonance sharpness Q | 60 (5–300) | high = only near-exact harmonic matches ring (cleaner, sparser); low = more modes at once |
| Driven at | Centre | Centre (shaker) / Edge (bow, at (0.5, 0.015)) / Corner: which family of figures is possible |
| Pattern | Real time | Real time = modes ring and fade, sand keeps moving · Whole = average excitation of the whole voice (static field) |
| Resonances at once | 1 (1–10) | 1 = each moment only the strongest resonance shapes the sand → clean figures. More = the full superposition (with speech: clumps at points that are still for all modes) |
| Exposure | Final | Final = the sand left on the plate (playback shows it moving) · Long exposure = sand that just came to rest is recorded at every moment, all figures overlaid |
| Volume | 6 (1.2–30) | how hard the plate is shaken; higher = narrower quiet bands = thinner lines, more sand thrown off |
| Hops per frame | 3 (1–12) | sand speed / settling per update |
| Sand (thousand grains) | 45 (5–150) | grain count; each grain draws as 1–4 dots |
| Hop length | 1 (0.2–3) | longer hops: faster, messier |
| Drift toward still lines | 1 (0–2) | lift-off kick away from antinodes: finds the lines faster |
| Creep | 1 (0–3) | thins the lines |
| Sand falls off free edges | on | off = grains clamp at the edge |
| Fine powder | off | sand collects at the antinodes instead (inverse figure) |
| Show plate edge | on | faint outline of the plate |

Shared: Growth = plate size on the sheet. Look "Chladni plate": dark tone, dots, mono.

### 3.8 Spectrogram (`mode: 'spectro'`, `simSpectro`)

Frequency (across) over time (along), fully customisable. It uses the raw spectrum `mag`, not `spec`.
- **Pipeline**: frames → `sgCols` time columns × `sgBands` bands (log / mel / linear between Fmin and Fmax, +`sgTilt`
  dB/oct) → box blur → tone map (window `sgRange` dB under the 99.5th percentile → threshold → gamma) → geometry → marks.

| Group | Setting (default) | Visual effect |
|---|---|---|
| Layout | Layout (Linear) | Linear: time across · Rows: wrapped like lines of text · Polar: time around a circle |
| | Mark style (Grain) | Grain (random dots per cell) · Lines (streaks along time) · Halftone (one square per cell, size ∝ √value) |
| | Frequency scale (Log) | Log (musical) · Mel (heard) · Linear (physical) |
| | Rotate 90° / Flip / Mirror / Remove pauses | time runs down · lows on top · symmetric about the centre · drop silent frames |
| Resolution | Bands 96 (8–256), Time columns 360 (20–800), Fmin 80 Hz, Fmax 7000 Hz | grid fineness and frequency span |
| Tone mapping | Dynamic range 60 dB, Gamma 1.6, Threshold 0.1, HF boost 4 dB/oct, Time smoothing 1, Freq smoothing 0 | contrast and how much quiet energy shows |
| Geometry | Size 0.75, Side margin 0.06, Vertical position 0, Gap between bands 0.15, Rows 4, Row spacing 0.25, Inner radius 0.25, Sweep 360°, Start 0° | placement on the sheet |
| Distortion | Loudness scales height 0, Melody wave 0, Organic warp 0, Warp scale 4, Grain scatter 0.5 | quiet columns shrink · pitch lifts columns · value-noise warp · noisiness scatters grain |

Tone, density, dot, depth and roughness also apply.

---

## 4. Marks, colour, typography, animation, captions

`RESEARCH.md` puts IPA / colour in phase 4 and rules out anything needing a downloaded model (Whisper). Documented here so
the port can reproduce the behaviour later.

### 4.1 Grain settings (all organisms)

| Setting | Default | Effect |
|---|---|---|
| Tone | Black on white | light / dark / auto (median pitch < 165 Hz → dark) |
| Grain density | 1 (0.1–3) | budget multiplier (more dots, darker overall) |
| Grain size | 1 (0.3–4) | dot size |
| Grey depth | 0.6 (0–1) | how much energy modulates grey (§1) |
| Frequency contrast | 1.6 (0.5–4) | exponent on band energy (sharper spectral structure) |
| Roughness (noisy sounds) | 1 (0–3) | noisiness → grain scatter / edge fuzz |
| Dust | 0.15 (0–1) | background speckle |

### 4.2 IPA symbol marks (`marks: 'ipa'`, `phonetics`, `symDist`, `drawMarks`)

A deterministic subset of the dots (fewer when symbols are bigger: `keep = density · 1.4 · (1.1/size)²`) is drawn as
**consonants from the IPA pulmonic chart** (Caspar's list: all plosives, nasals, trills, taps, fricatives, lateral
fricatives, approximants, lateral approximants; 59 symbols). Darker grain buckets draw slightly bigger letters.
Dust dots become random symbols at 30 % of the rate.

**Rule-based classifier per frame** (acoustic phonetics; not speech recognition):
- **Manner**:
  - plosive = a jump > 0.18 in loudness right after two quiet frames (a burst after a closure); it lasts 2 frames.
  - fricative = noise: high-band ratio > 0.3 with HF flatness > 0.2, or unvoiced with flatness > 0.28.
  - lateral fricative = noise peaking at 2–3.2 kHz with low-band energy.
  - unvoiced and not noisy = breath → h.
  - tap = a short voiced dip < 70 % of the neighbours ±2 frames.
  - trill = ≥ 4 loudness slope reversals in 7 frames.
  - nasal = low-band ratio > 0.55, highs < 0.06, centroid < 800 Hz, not very loud.
  - lateral approximant = F1 < 420 and F2 < 1500.
  - otherwise approximant.
  - Steady classes get a 3-frame majority vote.
- **Voicing** = a pitch was found.
- **Place**:
  - fricatives by the noise-peak frequency: > 5.5 kHz s, > 4.2k ʃ, > 3.2k ʂ, > 2.4k ç, > 1.6k x, > 1.1k χ, > 700 ħ,
    else h. Weak, diffuse noise → θ / f / ɸ.
  - bursts by peak: > 4k t, > 2.6k ʈ, > 1.6k k, > 1.1k q, else p. No highs and voiced → ʔ.
  - sonorants by F2: > 2100 palatal, > 1650 alveolar, > 1250 retroflex, > 950 velar, else uvular (F1 > 550) or bilabial.
- **F1 / F2**: peaks of a ±125 Hz smoothed log spectrum (F1 250–900 Hz, F2 > F1 + 250 up to 2.8 kHz). A real LPC
  formant tracker in TD would be better (`RESEARCH.md` phase 4). The web caps at 8 kHz, so /s/ is blunted; 48 kHz fixes
  that.

**Phonetic spread (0.45)**: each mark draws its symbol from a distribution over the **whole chart**, centred on the
reading. Related manners share by a similarity matrix (`M_SIM`: plosive ↔ fricative 0.5, nasal ↔ lateral 0.6,
approximant ↔ lateral 0.8, tap ↔ trill 0.8 …). Neighbouring places share by a Gaussian (σ `0.5 + 3.5·spread`), voicing
flips with `0.04 + 0.4·spread`, and a floor `0.03 + 0.16·spread` keeps every consonant present (58–59 of 59 at the default).
**Transcript words in the mix (0.06)**: that fraction of the marks becomes the word being said at that moment (from the
timed transcript), styled like the symbols. Weight: Light / Regular / **Semibold** / Heavy. Font: the poster font, with
Noto Sans as fallback (needed for ⱱ and some IPA glyphs).

### 4.3 Colour (`colorMode`)

- **Mono**.
- **Sound colour**: built in CIELAB/LCh from where the moment sits in vowel space. Based on Moos et al. 2014
  (lower F1 → greener / yellower, lower F2 → redder / bluer) and crossmodal correspondences (pitch → lightness,
  loudness → saturation).
  - **Hue** = angle in (F1, F2) space: i yellow · e orange · a red · ɑ magenta · o purple · u blue · central close vowels
    cyan → green. For noise, "F2" = `800 + (peak − 1000)·0.33`, so sibilants go yellow.
  - **Chroma** = `(22 + 48 · distance from centre) · (0.5 + 0.7·loud)` × Colour strength.
  - **Lightness** = `48 + 14·F2n + 10·pitchN`. Gamut mapping lowers chroma until the colour fits sRGB.
  - **Colour per symbol (0.5)**: pulls the hue toward the symbol's **place-of-articulation hue**: lips red 35° → teeth /
    ridge yellow → palate cyan 200° → velum blue 245° → throat magenta 320–350°. Manner and voicing nudge lightness.
- **Highlight**: each symbol sits on a box in the light, saturated sound colour (L + 18, chroma × 1.25). The letter is its
  **complement**: opposite a* / b*, lightness −50 or +36. Caspar specifically asked for "each highlight colour is
  complement to the letter".
- **3 colours**: every frame gets a value from pitch or loudness, **ranked within the recording**, so all three colours
  are always used. Thirds pick colour 1 / 2 / 3, with a dither of `±0.5 · threeDither` at the borders. Each grain stays
  one pure ink (riso-like).
  - Themes: Riso `#0078bf #ff48b0 #ffd400` · Ember `#2b1a6b #e0245e #ff9f1c` · Ocean `#023e8a #00a6d6 #8fd8ec` ·
    Forest `#1b4332 #40916c #a7c957` · Signal `#111111 #ff3b30 #0a6cff` · Pastel `#8e9bd6 #f2a0b8 #f4d35e` · Mono greys.
    Three colour pickers make a custom theme.
  - Optional colour key "low ■■■ high pitch" next to the name.
- **IPA line** (optional): the recording as one row of symbols at 91.5 % of the height. Highlight mode makes it a type
  specimen of coloured boxes; this is Caspar's second reference screenshot.

### 4.4 Typography / poster layout (`drawType`)

All text is "knocked out": a stroke in the background colour around the glyph keeps it readable over grain.
- **Title** (default "Beckmans\nExamen 2027"): top left, weight 600, size `0.036·W`, margin `0.06·W`.
- **Info** ("Vårutställning\nStockholm"): top right, weight 400, `0.016·W`.
- **Keyword** (Keyword field, else the longest non-stop-word of the transcript):
  - size `0.14·W · Keyword scale` (default 0.7), shrinks to fit;
  - weight `150 + 800 · meanLoud`, so a loud voice gives heavy type (Instrument Serif fixed at 400);
  - tracking `(3.5 − syllable rate) · 0.02 · size`, clamped −0.06..0.08 em, so fast speech gives tight type;
  - position random from the seed, y between 25 % and 85 % of the height.
- **Data line** at 96 % height, JetBrains Mono `0.0125·W`: the name on the left, `medHz Hz · rate syl/s · silence % · dur s`
  on the right.
- **Fonts**: Inter (default), Space Grotesk, Instrument Serif, JetBrains Mono.

### 4.5 Animation (playback reveals the poster)

The audio clock gives progress `p` = 0..1 over the trimmed clip. Dots with `t ≤ p` are drawn **incrementally** into an
accumulation layer; this is the same idea as the Feedback TOP plan in `RESEARCH.md`.

| Setting | Default | Effect |
|---|---|---|
| Speed | 1 | playback rate (pitch preserved) |
| Afterglow | 0.6 (0–2) | dots younger than `0.8 s · glow` are drawn bigger: `× (1 + 2.5·glow·(1 − age/window))`, so new grain flares up |
| Trail fade | 0 (0–1) | each frame erases `trail · 6 %` of the layer, so old growth fades |
| Pulse | 0.4 (0–2) | whole image scales `1 + 0.05 · pulse · loud` (loud smoothed 0.7 / 0.3) |
| Camera push-in | 0 (0–1) | extra scale `0.35 · zoom · (1 − p)²`: starts close, pulls back |
| Live frequency strip | on | 48 columns of stacked dots near the bottom showing the current spectrum |
| Loop / Autoplay after recording | off / on | |

Chladni plays differently: during playback it shows **sand positions over time** (7 000 grains per plate update, forced
trail ≈ 0.9), so the sand visibly jumps and settles. On stop, the final poster is drawn. Video export = canvas at 30 fps
+ audio, MP4 or WebM, 8 Mbit/s.

### 4.6 Transcript and captions (web only; TD needs a bundled offline model, if ever)

- **Transcript sources**: Whisper in the browser (word timestamps), or Chrome live recognition (phrase time windows), or
  typed. Without timings, words are **aligned to the audio**: speech segments split at pauses ≥ 0.2 s, words distributed
  over segments by dynamic programming on syllable counts, then by syllables inside a segment. About 0.4 s error on a
  single short phrase; much worse on long talks.
- **Captions while playing**:
  - Mode: line (current word on a highlight box) or word-by-word.
  - Position: bottom / middle / follow the growth (centroid of the newest grain, smoothed).
  - Size 30 ‰ of the width. Fade in 0.2 s, hold 1.2 s after the line ends.
  - A new line starts at pauses > 0.6 s, at sentence ends, or when the line is full.
  - The highlight box uses the active colour mode.

---

### 4.7 TD live mode (Live page, all organisms; TD only)

| Setting | Default | What it does |
|---|---|---|
| Go live (`Live`) | off | Mic on. Colonies grow per frame (v3); every other organism is recomputed from the mic in a background thread. Off = stop listening, the live view stays (Export PNG, Save) |
| Live mode | Rolling | Rolling: drawn from the last *window* seconds, keeps reshaping. Session: everything since Go live (max 90 s), stops by itself after *stop after silence* s |
| Rolling: window | 10 s | how much recent voice the rolling poster is made from |
| Update every | 1.5 s | minimum time between recomputes (each takes ~0.3-2 s, so updates come every 1.5-2.5 s) |
| Transition | Grow | Grow: the part already shown appears at once, the new sound grows in (like Play). Crossfade: blend over *Crossfade time* |
| Voice threshold | -50 dBFS | level (smoothed 0.15 s) that counts as voice; no poster is made from room noise. Tick on the meter |
| Mic gain | 0 dB | applied before everything (also Colonies) |
| Show type / meter | off / on | title, info, data line on the live output; level bar + status line bottom left |
| Save live audio as a voice / Clear / Exit live view | | WAV into the voices folder; start empty; back to the current voice's poster |

## 5. What Caspar liked, rejected or asked to change

This covers the sessions that built v4–v11 (Nov 30 – Dec 3, 2026). Earlier history (v1 swiss, v2, v3 live) happened in
other sessions and isn't covered here. Quotes are his, lightly cleaned up.

| # | What he said / did | Read as | Result |
|---|---|---|---|
| 1 | Asked for a Look system with built-in **"Folded bodies" = Colonies, growth 2.5, chaos 2, light tone** | His favourite Colonies setting | v4 |
| 2 | Sent a poster made with Colonies on a steady noisy sound ("Recording 2": 150 Hz, 0.0 syl/s, 0 % silence, 8.9 s): *"I can't get a setting to look like this … it is like the bands aren't there … more rounded and soft looking like this"* | **Target aesthetic**: soft, rounded, folded volumes; dark crescent shadow edges; overlapping bodies; light paper. **Rejected**: visible frequency wedges and loudness rings | v5 Bodies |
| 3 | Replied with my Colonies + steady-noise test (a spiral rosette with a white eye): *"more like it, but make it more organic … a mathematical algorithm … grow like a flower … a clear centre … reminds me a lot of fungus growing"* | Wants growth logic that is organic and mathematical, with a clear centre. Bodies alone wasn't it | v6 Fungus |
| 4 | Mid-task: *"more like travelling through space so it looks like a 3D shape or like the original reference, you are getting there"* | Wants depth / 3D and movement into space | v7 Shell |
| 5 | *"The horn isn't really the right approach, but I like the inclusion of a 3D object … more like this abstract 3D shape"* (re-sent the Recording 2 reference) | **Rejected**: horn / shell form. **Liked**: 3D rendering. Target: abstract soft 3D pillows | v8 Forms |
| 6 | Asked for IPA symbols as marks (gave the full consonant list) and colour derived "smartly" from the sound (research), *"each phonetic symbol has a letter and each highlight colour is complement to that"*; screenshot of coloured boxes with contrasting letters | Typographic layer; colour must come from the sound and be complementary per symbol | v8 IPA, colour |
| 7 | *"A step in the right direction, but … all of the phonetics isn't present … it would be fun if the transcript is scattered around in the mix"* | **Rejected**: only a few symbols showing up. Wants the whole chart visible, plus words mixed in | v9 |
| 8 | *"Okay great, let's continue from here"*; asked for a better transcript, **captions while playing "so you see the captions as the shape is revealed"**, particle colour by pitch or amplitude, *"keep it to 3 colours"*, changeable theme | Approved v9; wants playback to be a piece in itself; restrained palette | v10 |
| 9 | *"Remove pitch stage from the website, always have the main html as the current version, when I press the link none of the buttons work"* | Wants one URL that is always current, and reliability | fix + index = newest |
| 10 | *"Add Chladni figures as organism, make accurate to real life"* | Physical accuracy matters to him, not just a look-alike | v11 |
| 11 | TouchDesigner port, fully offline, analysis that "reads the sound true" (`RESEARCH.md`) | He finds the web analysis untrue / relative | this doc |

No explicit feedback yet on: v5 Bodies (superseded), v8 Forms as a shape, v10's 3 colours and captions, v11 Chladni.

**General preferences seen throughout:**
- Soft, printed, grainy stipple on light paper.
- Organic and mathematical growth, with a clear centre or structure.
- Depth and shadow (crescent rims, contact shadows).
- Accuracy and truthfulness to the sound and physics; he notices when it's faked.
- Short, direct explanations.
- **No Looks / presets in TD** (`RESEARCH.md`). The look values above are still useful as **default parameter sets**.

---

## 6. Known quirks and porting pitfalls

**Analysis**
1. **Every analysis value is relative to the recording** (loudness, spectrum, 3-colour ranking, Chladni volume
   reference). A whisper and a shout look the same size. This is the core of `RESEARCH.md` §2. When you switch TD to
   absolute levels, posters will change: loud voices get bigger and denser. Expect to retune `growth` / `density` defaults.
2. **Trimmed silence**: `t` and frame indices are relative to the trimmed clip. Audio playback must seek to `startSec`.
3. **Pitch floor 70 Hz**: Chladni's lowest mode (60 Hz at default) sits below it, so it's only excited as "noise".

**Organisms**

4. **Colonies wedges / rings** are by design (§3.2). Don't "fix" them in the Colonies port; Bodies / Forms exist for the
   band-free look.
5. **Seams and ribs**: shapes driven by per-frame features jump at pauses and syllables and leave white seams and grain
   ribs. The cure used everywhere since v5: drive shape by the **energy clock**, interpolate *within* each frame, and
   only let syllable effects **accumulate** (twist, lobes that stay) rather than bulge and retreat. In Fungus, pitch winds
   by cumulative |Δpitch| for the same reason: back-and-forth turning folds the rim on every syllable.
6. **Bodies layering during playback**: the hide-mask is built from final outlines, front to back. While playing,
   earlier bodies already show holes where later bodies *will* be. Same for **Shell / Forms**: the depth buffer holds the
   whole final geometry, so playback reveals pieces (the inner coil is hidden by an outer turn that isn't drawn yet).
   In TD's live mode, build the depth / mask incrementally, or accept it for file mode.
7. **Bodies grain is per area** (`budget` fills a 0.36-radius disc, capped at 2×). Growth must not change tone.
8. **Forms poles**: superellipsoid rows collapse to a point at the poles, which have no normal. Use the neighbouring
   row's normal, or the poles render as noise.
9. **Forms caps at 12 bodies** (merges the weakest neighbours); long speech gives fewer, bigger bodies.
10. **Chladni with real speech**: the full superposition (all resonances, incoherent) drives sand to the few points still
    for *all* modes, so you get clumps, not figures. That's physically right but ugly. Hence **Resonances at once = 1**
    by default (the strongest resonance per moment). Also: degenerate mode pairs must combine **coherently** (the ψ sum),
    or you get rings around isolated points. Sharp Q needs the exact harmonic positions from the pitch; sampling the FFT
    at bin centres misses them (bins are 15.6 Hz at 16 kHz / 1024).
11. **Chladni cost**: ~0.5 s per 10 s voice in JS. It's dominated by the grain loop and the field rebuild; precompute
    ψ², upsample the field once per update, and look up the slope on the coarse grid. In numpy, vectorise over grains.
    The plate solve is ~0.1 s and cached; the excitation is cached per (voice, plate, drive, f1, Q).
12. **Chladni playback ≠ poster**: playback uses separate snapshot dots (where the sand is right now) with a forced trail.
    The plate edge isn't drawn during playback. The 1 : √2 plate gives less clean figures than the square.
13. **render3D cost / look**: the 500 × 707 depth buffer and box blur set how soft the crevice shadow looks. A higher
    resolution makes it crisper and different. Stipple acceptance is per surface cell with corner-interpolated AO;
    per-cell AO gave blocky shadows.

**Marks, colour, captions**

14. **IPA is a heuristic**: plausible symbols that follow the sound, not a transcription. The synthetic Demo voice reads
    mostly as nasals (m / ŋ). The test clip (JFK) reads as approximants / fricatives.
15. **3 colours always use all three**: it's a rank, not absolute pitch, so a monotone voice still gets three colour
    zones. Decide in TD whether to keep it relative or map absolute semitones.
16. **Fonts**: the canvas must wait for fonts (including Noto Sans for IPA) before drawing, or the first poster uses
    fallback glyph widths.

**General**

17. **State restore must never crash the build**: in the web, one bad saved setting threw on load and left every button
    dead. In TD: the build script and Script CHOP callbacks should catch and report errors, never half-build.
18. **Variation behaviour depends on the rng order**: adding an `rng()` call anywhere in an organism changes every
    existing poster for that seed. When porting bit-for-bit, keep the call order identical, or accept new variations.
