# Voice identity: research and plan for v15

Research only. Nothing in the tool (`docs/index.html`, `docs/v*.html`, `docs/voicestore.js`, `docs/shape/`, `td/`) was changed.
Tags: **[lit]** = published source (list at the end) · **[measured]** = run in this repo on synthetic voices (`measurements.md`) ·
**[proposal]** = design decision, not evidence. Everything measured is on **synthetic** voices (limits in `measurements.md` §8).
Other files: [`measurements.md`](measurements.md) (all numbers) · [`ui-plan.md`](ui-plan.md) (171-control inventory and UI spec) ·
[`evidence/`](evidence/) (8 JPEGs) · mockup: https://bromsc.github.io/voice-poster/research/ui-mockup.html · tools: [`tools/`](tools/).

---

## One-page summary

**Finding.** The current poster cannot tell people apart. Of the 24 posters (8 synthetic speakers × 3 takes), only 1–2 had another
take of the same speaker as their nearest neighbour: 4–8 %, about chance (9 %). The cause is the random seed: 18 of 18 versions of
the same take got different seeds. A seed-free shape driven by 5 traits identified 75 %, and 72 % across length and level changes. **[measured]**

**Trait → shape** (one property per trait, monotonic, fixed absolute bounds) **[proposal]**, prototype in `tools/proto-organism.js`:

| speaker trait | measure (bounds) | ICC | s to stable | shape property | what you'll see |
|---|---|---|---|---|---|
| Vocal-tract length | formant dispersion ΔF, 1300 → 875 Hz | 0.96 | 6 | **SIZE** radius 21 → 38 % of width | Longer vocal tract → bigger body. |
| Pitch | F0 median, 80 → 300 Hz | 0.98 | 3 | **LIFT** aspect 0.78 → 1.28, centre ±5 % | Higher voice → taller body that sits higher. |
| Brightness | centroid of the top 30 dB, 4.5 → 8.5 Bark | 0.91 | 20 | **POINT** lobe exponent 1 → 8 | Brighter, sharper voice → pointed lobes; darker → round. |
| Clarity | CPP, 23 → 13 dB | 0.93 | 15 | **EDGE** rim softness | Clear voice → crisp rim; breathy voice → soft, dusty edge. |
| Tempo | syllable nuclei per s, 2.5 → 5.5 | 0.86 | >30 | **LOBES** 4 → 8 (continuous) | Faster talker → more lobes. |

Moment signals (≤ 3): **loudness** → grain weight and chroma · **pitch** → lean, lobe winding, colour third · **sound class** → IPA mark. **[proposal]**

**Colour.** **[proposal]**, `tools/palette.mjs`; letter contrast **[measured]**:
- Each voice gets an analogous 3-colour palette in OKLCH. Hue comes from brightness (cool → warm), the hue spread from pitch range, lightness from F0, and chroma from clarity.
- Each moment's box takes one of the three colours by pitch (below / at / above the speaker's median). Front vowels are lighter and loud moments more saturated.
- Each letter takes the complementary hue at a lightness with WCAG contrast ≥ 4.5:1, falling back to near-black or near-white. All 96 letter/box pairs pass.

**Growth: hybrid.**
- The shape's outline is fixed from the speaker's traits before playback starts. Each moment puts 70 % of its grain on the growing front and 30 % anywhere inside the shape.
- At 25 % of playback the frame already correlates r = 0.85 with the final poster, and the last video frame equals the PNG. **[measured]**

**Organisms.** Keep two:
- **Voice body**: a new merge of Colonies (clear centre, lobes) and Bodies/Forms (soft folded shading, dark crescent).
- **Chladni**, changed to a persistent exposure with the plate tuned to the speaker's F0.

Retire the other 7 from v15 (their versions stay online). **[proposal]**

**UI in 5 lines.** **[proposal]**, details in `ui-plan.md`:
1. A sidebar in 5 sections: Voice → Shape → Colour → Type → Export.
2. Of 171 controls, 10 are primary, 25 merge into others, 70 move to "More", and 66 are removed.
3. A voice readout shows 5 bars named after what they do (Size, Lift, Point, Edge, Lobes). Each is marked *provisional* until there are enough voiced seconds.
4. A compare view shows 2–6 saved voices side by side under the same settings.
5. Saved recordings and settings still load. Removed keys are ignored, never deleted.

**Top open decisions for Caspar:** see §H at the end.

---

## A. Which voice traits carry identity

Question: what stays the same within a person and differs between people, how many seconds it needs, how robust it is, and what it costs.

| candidate | lit: speaker or moment? | ICC [measured] | s to stable [measured] | level drift −40 dBFS [measured] | cost / 30 s | decision |
|---|---|---|---|---|---|---|
| F0 median (st) | speaker, axis 1 of voice space [lit: Baumann10, Latinus13]; stable after ~3 s [lit: Arantes14] | 0.98 | 3 | 0.00 SD | in analyse() | **trait → LIFT** |
| Formant dispersion ΔF | speaker; best body-size cue [lit: Pisanski14, SmithPatterson05]; LTF discriminant [lit: GoldFrenchHarrison13] | 0.96 (lean) · 0.97 (48 kHz) | 6 | 0.09 SD | +LPC, in 100 ms | **trait → SIZE** |
| CPP (clarity / breathiness) | speaker; harmonic/noise balance is the largest between-speaker factor [lit: Lee19]; rises with loudness [lit: BrockmannBauser] | 0.93 | 15 | 0.04 SD | +cepstrum | **trait → EDGE** |
| Brightness (centroid of top 30 dB, Bark) | speaker with an effort caveat [lit: SundbergNordenberg06]; timbre → angular shape [lit: Adeli14, Gurman21] | 0.91 | 20 | 0.21 SD | in analyse() | **trait → POINT** |
| Syllable-nucleus rate (3 dB prominence, after de Jong & Wempe) | weak speaker trait [lit: Künzel97, Leemann14]; language and task shift it [lit: Pellegrino11] | 0.86 | >30 | 1.02 SD | in analyse() | **trait → LOBES** (weakest) |
| Alpha ratio | speaker, but strongly effort-dependent [lit: SundbergNordenberg06] | 0.80 | >30 (0.67 SD at 6 s) | 0.30 SD | cheap | drop (brightness covers it) |
| F0 IQR (pitch range) | style/moment [lit: Lee22, Mennen12] | 0.44–0.51 | >30 | — | free | **moment** (spread of hues, winding) |
| Current syllable rate (`analyse()`) | — | 0.46; all levels −0.01 | >30 | 7.5 SD | — | replace |
| Current silence share | pause ratio is task-dependent [lit: Künzel97] | 0.39 | >30 | 11.8 SD | — | drop |
| Current loudness (per-clip normalised) | moment; absolute level carries no speaker info [lit: unverified, physics] | 0.59 | — | 5.6 SD | — | moment only |
| MFCC c1 | channel-confounded, uninterpretable [lit: KinnunenLi10] | 0.96 | 6 | 0.11 SD | cheap | not shown (could check calibration) |
| H1–H2, HNR, jitter, shimmer | fragile on phone mics [lit: Fahed, Murton20, Iseli07] | H1–H2 0.86 | >30 | — | — | drop |
| nPVI, %V (rhythm) | sentence material dominates [lit: Wiget10] | 0.59 | >30 | 0.96 SD | needs segments | drop |

Notes:
- ICC is ICC(1) over 8 speakers × 3 takes at −25 dBFS and 30 s. "s to stable" is the shortest length whose mean drift from the 30 s value is < 0.25 between-speaker SD. Level drift is in between-speaker SDs. **[measured]**
- Compute for 30 s of audio: current `analyse()` 562 ms + lean traits 100 ms = **0.66 s** (budget 1 s). The `docs/shape/dsp.js` fingerprint takes 1.38 s, over budget. **[measured]**
- **Speaker vs moment.** Long-term medians of F0, ΔF, CPP and brightness are the speaker. Frame-level loudness, pitch movement, onsets and sound class are the moment. The literature agrees that identity is a long-term average with a lot of variation inside a person [lit: LavanKnight19, Lavan19PBR, Kreiman15].
- **Correlated traits.** In the synthetic set F0 correlates with CPP (r = −0.99) and with ΔF (0.92). This is partly how the voices were built and partly physics. Real voices are expected to decorrelate ΔF from F0 within each sex [lit: Pisanski14]. Calibration on real voices is an open item. **[measured]**

## B. Predictable mapping

| rule | how it is met **[proposal]** |
|---|---|
| ≤ 6 traits, ≤ 3 moment signals | 5 traits (table above) and 3 moment signals. F0 range was tried as a 6th trait (SWIRL) and dropped: ICC about 0.5. |
| One shape property per trait | size, lift, point, edge, lobes: each in a separate geometric parameter of one form. |
| Monotonic, fixed absolute bounds | `u = clamp((x − a)/(b − a))` with fixed a and b (table above). No per-clip or per-cohort normalisation, so a value means the same thing on every poster. |
| The poster is predictable from the readout | the readout bars show u (0–1) under the property names. Bounds cover adult voices: ΔF 875–1300 Hz is a 13.5–20 cm vocal tract [lit: Fitch97, c/2ΔF]. |
| Remove fragile randomness | no seed and no `rng()` for layout. Grain positions follow a golden-angle sequence plus an index hash, so adding a syllable cannot reshuffle the poster. Today one dropped frame changes the seed (18/18 distinct) **[measured]**. |
| Variation | **removed**. It only re-rolled the seed. If an art seed is wanted, it may only jitter grain, never the form. |
| Art knobs are separate | **Size** (×0.6–1.4, the same factor for every voice, so relative sizes survive), **Organic** (fold/wobble), **Density**; under "More": Light, Shadow, Softness, Melody strength, Loudness strength. |

How strongly the literature supports each mapping:

| mapping | support |
|---|---|
| ΔF → size | strong: vocal-tract length dominates perceived speaker size [lit: SmithPatterson05, Pisanski14] |
| F0 → height | strong: pitch ↔ elevation is among the most robust correspondences [lit: ET10, PKE14, Spence11]. (High pitch ↔ small size is also robust [lit: PS09], which is why SIZE comes from ΔF, not F0.) |
| Brightness → pointed | moderate: harsh/bright timbre → angular [lit: Adeli14, Gurman21]; bouba/kiki agreement is about 70 % across 25 languages [lit: Cwiek22] |
| Breathiness → soft edge | **no direct study** [lit gap]. Rough noise goes the other way, toward spiky [lit: Liew18]. Present it as a design choice. |
| Tempo → number of lobes | **no direct study** [lit gap]. The nearest evidence is tempo → motion speed [lit: Kussner14]. It is an analogy. |
| Relative vs absolute | correspondences are judged relatively [lit: Marks87]. Fixed bounds keep posters comparable; the cohort calibration (G, phase 5) sets the bounds from real voices. |

Measured on the prototype **[measured]** (`evidence/02`, `03`, `08`):
- Same speaker, 3 takes → visibly the same body.
- Twins that share F0 (twin-a/mid-f, twin-b/mid-m) are told apart by size (ΔF) and lobes.
- The body stays the same at 6 / 15 / 30 s and at −40 / −25 / −10 dBFS, while Colonies changes completely (`evidence/08`).

## C. Accumulation: the last frame is the person

| model | idea | early ID 25 / 50 / 75 % | correlation with own final @25 / 50 / 75 % | reads as |
|---|---|---|---|---|
| current Colonies / Stack | new colony per phrase, random placement | 4–25 % | 0.49–0.52 / 0.70 / 0.86–0.87 | a person only at the end, and a different one each take |
| grow-out | form from the centre outward with voiced time | 13 / 13 / 25 % | 0.39 / 0.63 / 0.85 | growth, but the outline arrives late |
| fill | the whole form is known; each moment's grain lands anywhere inside it | 75 / 83 / 75 % | 0.94 / 0.98 / 1.00 | the person from second one; little growth |
| **hybrid** (70 % front, 30 % anywhere) | grow-out + a faint full outline | 38 / 42 / 58 % | 0.85 / 0.93 / 0.97 | growth, with the person readable early |

Early ID = the partial frame's nearest neighbour among the other takes' finals is the same speaker (chance 9 %). All rows **[measured]**, `evidence/04`.

- **Particles never die.** In the prototype nothing is removed or faded. Glow and pulse are transient layers drawn on top and are zero in the final frame. **[proposal]**
- **Final video frame = PNG.** **[measured]**, `tools/finalframe.mjs`:
  - With v14 defaults, the last playing frame differs from `renderFull()` on 24 % of pixels (mean absolute difference 13.7/255).
  - Even after stop() it still differs on 23 %, because the decayed pulse leaves the scale off 1. The video records that frame for 700 ms after stop().
  - With glow 0, pulse 0, no live strip and captions off, the difference is 0.11/255, with 0 % of pixels over 8/255.
- **Tolerance for v15:**
  - mean absolute difference ≤ 1/255, and < 0.5 % of pixels differ by > 8/255.
  - The last 700 ms of video draw `renderFull()` itself.
  - Captions and live strips are either burned into both or into neither. **[proposal]**
- **Length comparability.**
  - The clock is the share of *voiced* time, and the form comes from the traits, so 6 s and 30 s give the same body (`evidence/08`) **[measured]**.
  - Shorter clips have noisier traits: CPP needs about 15 s and brightness about 20 s **[measured]**.
  - Proposal: a **standard recording of 20–30 s** (fixed sentence plus free speech; protocol below). Anything under 15 s voiced is marked *provisional* in the readout. **[proposal]**
- **Live mic (provisional state).**
  - Traits are computed as running medians. Each is blended from a neutral prior (u = 0.5) by `w = min(1, t / threshold)`, with the measured times to stable as thresholds: F0 3 s, ΔF 6 s, CPP 15 s, brightness 20 s, tempo 30 s.
  - The form morphs smoothly as w rises and locks at the end. A readout bar stays hatched ("provisional") until its w = 1. **[proposal]**

## D. Organisms: score and keep 1–2

ID columns **[measured]** (defaults, 8 speakers × 3 takes; robust = take 1 at 6 s / 15 s / −40 / −10 dBFS matched to takes 2–3). The taste column is from Caspar's notes.

| organism | still ID | W/B dist. | ~final @50 % | robust | taste | verdict |
|---|---|---|---|---|---|---|
| Branching (growth) | 4 % | 1.00 | 0.63 | 28 % | neutral | retire |
| Colonies (bloom) | 8 % | 1.04 | 0.70 | 16 % | **liked** (clear centre, folded grain) | **merge into Voice body** |
| Colony stack | 8 % | 0.95 | 0.70 | 6 % | neutral | retire |
| Bodies | 8 % | 1.11 | 0.72 | 13 % | **liked** (soft folded volumes) | **merge into Voice body** (shading) |
| Fungus / flower | 8 % | 1.19 | 0.78 | 22 % | liked centre | retire (rose lobes → LOBES) |
| Shell / horn | 8 % | 1.09 | 0.26 | 19 % | rejected | retire |
| Forms | 4 % | 1.00 | 0.75 | 6 % | **liked** (dark crescent) | **merge into Voice body** (shading) |
| Chladni | 25 % | 0.66 | 0.06 | 28 % | **liked** (physics) | **keep**, with persistent exposure and plate tuned to F0 |
| Spectrogram | 46 % | 0.44 | 0.57 | 44 % | rejected (frequency wedges) | retire |
| **Voice body prototype** (hybrid) | **75 %** | **0.15** | **0.93** | **72 %** | carries the liked traits | **new main organism** |

- The low ID of the 7 grain organisms comes mostly from the seed and random placement, not from their forms. **[measured]**: the seed changes with every take.
- Chladni's ~final @50 % of 0.06 is its "live" pattern, which keeps redrawing. A persistent exposure would fix the C requirement. **[proposal]**
- W/B distance = median within-speaker / median between-speaker image distance (lower is better). **[measured]**

## E. Colour

**What the literature supports [lit]:**
- Lightness is the robust sound–colour channel: high pitch and front vowels /i e/ are lighter [Marks74, Marks75, Ward06, Kim18, Anikin19].
- Loudness goes with saliency or chroma [HF17, Anikin19].
- Hue is the weakest channel and the evidence conflicts [HF17 vs Anikin19]. Only a coarse warm/cool axis is defensible: harsh/bright → warm, soft → cool [Adeli14, Palmer13].
- Analogous (hue-similar) colours are judged more harmonious than complementary ones; complementary contrast helps figure–ground salience [SP11, OuLuo06].
- Equal-lightness complementary pairs vibrate and fail contrast. A lightness gap is needed [Legge90; ΔL_OK ≳ 0.40 for 4.5:1, computed].
- In OKLCH, yellows need high L (low L turns olive) and blues low L. One shared L muddies one or the other [Ottosson20, computed].

**System [proposal]** (`tools/palette.mjs`, used in `evidence/05`, `06`):

| colour property | from | range |
|---|---|---|
| base hue h0 | brightness (centBark 4.5 → 8.5) along a cool → warm path 250° → 290° → 330° → 10° → 50° → 90° | coarse, warm = bright |
| hue spread (analogous) | F0 IQR 0.8 → 4 st | ±22° → ±60° |
| lightness L of the 3 colours | F0 median 80 → 300 Hz: L0 = 0.58 → 0.80; colours L0 − 0.1, L0, L0 + 0.1; pulled 40 % toward each hue's cusp | light paper ≤ 0.88; dark paper ≥ 0.62 |
| chroma | CPP: 60 → 100 % of the gamut maximum at that L and h | gamut mapping by chroma bisection, CSS Color 4 style |
| which of the 3 per mark | moment pitch vs speaker median: < −1 st / ±1 / > +1 st | low → dark colour, high → light |
| moment nudge | front vowel L + 0.05, back vowel − 0.05; loud C × 1.25, soft × 0.75 | |
| letter (symbol in box) | complementary hue (h + 180°), L stepped until WCAG ≥ 4.5:1; fallback near-black or near-white | 96/96 pass, min 4.50 **[measured]** |

Measured **[measured]**:
- Hue stability: the median |Δh0| between takes of one speaker is 17°; between speakers it is 41°.
- Box vs paper contrast falls to 1.44:1 for yellow-orange boxes on cream paper. Boxes are a graphic object, and WCAG 1.4.11 asks 3:1. On light paper, boxes need a hairline or a darker L cap (≤ 0.75). Open item.
- 4 of the 8 synthetic speakers land in the pink-magenta band (h0 327–352°). The brightness spread of real voices may be wider or narrower: calibrate before trusting the hue path.

## F. UI overhaul

Full inventory (all 171 controls, each with a decision and reason) and spec: [`ui-plan.md`](ui-plan.md). Mockup: `docs/research/ui-mockup.html` (`evidence/07`).

| | count | notes |
|---|---|---|
| Keep (primary) | 10 | Organism, Size, Organic, Density, Marks, Colour, Paper, Typeface, Title/Info, Captions |
| Merge | 25 | e.g. four Light sliders → one; chSand → Density |
| Advanced ("More") | 70 | Chladni physics, Whisper model, outline details, export sizes |
| Remove | 66 | Branching/Stack/Shell/Fungus/Spectrogram controls, Variation, scatter/avoid, all spectrogram sg* controls |

## G. v15 plan

| phase | work | carries over from v14 | done when |
|---|---|---|---|
| 0 | `traits` block in the page: port of `tools/lean.mjs` (ΔF via LPC, CPP, brightness, nuclei, absolute gate), on top of `analyse()` | `analyse()`, frames, Whisper worker | traits within 1 % of `lean.mjs` on the synthetic set; < 1 s per 30 s |
| 1 | `v15-voice-body.html`: Voice body organism from `tools/proto-organism.js`; Colonies' clear centre and Forms/Bodies shading; no seed, no Variation; hybrid growth | grain renderer, tones, `renderFull()`, export | ID ≥ 70 % on the synthetic set (`tools/idstats.mjs`); final frame within tolerance |
| 2 | colour system (`palette.mjs` inside the page), IPA boxes coloured by pitch third, letters via `letterFor` | IPA classifier, full IPA chart and transcript words (v9/v10), highlight boxes (v12/v13) | 0 letters below 4.5:1 |
| 3 | UI per `ui-plan.md`: sidebar, readout, provisional state, compare view, settings migration | voicestore.js, looks storage (read-only) | headless load with old settings and records, no page errors |
| 4 | Chladni: persistent exposure, plate tuned to F0 median | Rayleigh–Ritz modes, sand physics (v11) | ~final @50 % ≥ 0.6 |
| 5 | calibration on real recordings (protocol below): set the trait bounds and the hue path from data | `docs/shape/calibrate.html` approach | within/between < 0.5 on real voices |

**What the TouchDesigner port needs [proposal]:**
- `vp_core/traits.py`: numpy port of the lean traits.
  - LPC roots via `numpy.roots`. Root solving is not bit-identical, so test with a tolerance (ΔF ±2 Hz), not equality.
- `vp_core/voicebody.py`:
  - No mulberry32 is needed, because there is no seed.
  - Replace the prototype's `sin`-based hash with an integer hash (e.g. a 32-bit xorshift on the grain index). JS and numpy then agree bit-for-bit, while `Math.sin` may differ between engines.
- `vp_core/palette.py`: OKLCH maths in plain numpy.
- Parity:
  - Add the new organism to `MODE_MODULES`, `PORTED` and `MODULES`.
  - Extend `td/tools/webref.js` to dump traits and dots, and add the case to `test_webparity.py`.
  - Recordings stay offline. TD needs no Whisper for the shape, only for marks.

### Recording protocol for real voices [proposal]

| item | choice |
|---|---|
| people | 12–20, mixed ages and sexes; Swedish and English speakers |
| takes | 3 per person: 2 on the same day, 1 on another day; one of them soft and one loud (calibrates level drift) |
| text | 1) "Nordanvinden och solen" (Swedish) or "The North Wind and the Sun" (English), the standard phonetics passage, about 20 s; 2) 20 s free speech ("how did you get here today?") |
| devices | the same laptop for all + one phone for 1 take (device drift) |
| setup | quiet room, mouth 30–50 cm from the mic; `getUserMedia` with `autoGainControl`, `noiseSuppression` and `echoCancellation` set to false (v14 uses `{audio: true}`, where the browser's AGC and noise suppression stay on by default) |
| files | `speaker_take.wav` (as for `docs/shape/calibrate.html`); never committed |
| analysis | `tools/measure.mjs` and `tools/stats.mjs` on the real set: ICC, s to stable, level and device drift; then reset the bounds to the cohort's 5th–95th percentiles |

---

## H. Decisions needed from Caspar

1. **Growth model:** hybrid (recommended: grows outward, readable early), fill (the person from second one, little growth), or grow-out (most growth, readable late)?
2. **Organisms:** keep only Voice body + Chladni in v15 and retire the other 7 (they stay at their version URLs)?
3. **Standard recording:** require a fixed 20–30 s script (comparable posters), or accept any length and mark < 15 s as provisional?
4. **Absolute size:** should a deep voice always make a bigger body than a high one across posters (identity), with Size as one global factor? Or should every poster fill the frame equally (layout)?
5. **Hue:** take hue from voice brightness (identity, but the cool → warm path needs real-voice calibration), or let Caspar pick a theme hue per series, with the voice setting only lightness, spread and chroma?

---

## Sources

The literature was checked through search-engine abstracts and repository records. Publisher and PMC full texts could not be opened from this session.
"(sec.)" = known only through a citing paper. "unverified" = not confirmed here.

**Speaker traits**
- [Arantes14] Arantes, P., & Eriksson, A. (2014). Temporal stability of long-term measures of fundamental frequency. *Speech Prosody 2014*. https://www.superlectures.com/speechprosody2014/temporal-stability-of-long-term-measures-of-fundamental-frequency
- [Baumann10] Baumann, O., & Belin, P. (2010). Perceptual scaling of voice identity. *Psychological Research*, 74(1), 110–120. https://doi.org/10.1007/s00426-008-0185-z
- [BrockmannBauser] Brockmann-Bauser, M., et al. Effects of vocal intensity and F0 on cepstral peak prominence. *Journal of Voice*. https://pmc.ncbi.nlm.nih.gov/articles/PMC7295673 (year unverified)
- [deJongWempe09] de Jong, N. H., & Wempe, T. (2009). Praat script to detect syllable nuclei and measure speech rate automatically. *Behavior Research Methods*, 41(2), 385–390. https://doi.org/10.3758/BRM.41.2.385
- [Eyben16] Eyben, F., et al. (2016). The Geneva Minimalistic Acoustic Parameter Set (GeMAPS). *IEEE Trans. Affective Computing*, 7(2), 190–202. https://doi.org/10.1109/TAFFC.2015.2457417 ; configs: https://github.com/audeering/opensmile/tree/master/config/egemaps/v02
- [Fahed] Fahed, V. S., et al. Acoustic voice features from mobile devices vs studio microphone. *Journal of Voice*. https://orca.cardiff.ac.uk/id/eprint/153682 (title partly unverified)
- [Fitch97] Fitch, W. T. (1997). Vocal tract length and formant frequency dispersion correlate with body size in rhesus macaques. *JASA*, 102(2), 1213–1222. https://doi.org/10.1121/1.421048
- [GoldFrenchHarrison13] Gold, E., French, P., & Harrison, P. (2013). Long-term formant distributions as a discriminant in forensic speaker comparisons. *POMA*, 19, 060041. https://eprints.hud.ac.uk/id/eprint/29294
- [Iseli07] Iseli, M., Shue, Y.-L., & Alwan, A. (2007). Age, sex, and vowel dependencies of acoustic measures related to the voice source. *JASA*, 121(4), 2283–2295. https://doi.org/10.1121/1.2697522
- [KinnunenLi10] Kinnunen, T., & Li, H. (2010). An overview of text-independent speaker recognition. *Speech Communication*, 52(1), 12–40. https://doi.org/10.1016/j.specom.2009.08.009
- [Kreiman15] Kreiman, J., Park, S. J., Keating, P. A., & Alwan, A. (2015). Acoustic and perceived intraspeaker variability in voice quality. *Interspeech 2015*. https://www.isca-archive.org/interspeech_2015/kreiman15_interspeech.html
- [Künzel97] Künzel, H. J. (1997). Some general phonetic and forensic aspects of speaking tempo. *Forensic Linguistics*, 4(1), 48–83. https://doi.org/10.1558/ijsll.v4i1.48
- [Latinus13] Latinus, M., McAleer, P., Bestelmeyer, P. E. G., & Belin, P. (2013). Norm-based coding of voice identity in human auditory cortex. *Current Biology*, 23(12), 1075–1080. https://doi.org/10.1016/j.cub.2013.04.055
- [Lavan19PBR] Lavan, N., Burton, A. M., Scott, S. K., & McGettigan, C. (2019). Flexible voices: identity perception from variable vocal signals. *Psychonomic Bulletin & Review*, 26(1), 90–102. https://doi.org/10.3758/s13423-018-1497-7
- [LavanKnight19] Lavan, N., Knight, S., & McGettigan, C. (2019). Listeners form average-based representations of individual voice identities. *Nature Communications*, 10, 2404. https://doi.org/10.1038/s41467-019-10295-w
- [Lee19] Lee, Y., Keating, P., & Kreiman, J. (2019). Acoustic voice variation within and between speakers. *JASA*, 146(3), 1568–1579. https://doi.org/10.1121/1.5125134
- [Lee22] Lee, Y., & Kreiman, J. (2022). Acoustic voice variation in spontaneous speech. *JASA*, 151(5). https://pmc.ncbi.nlm.nih.gov/articles/PMC9135459/
- [Leemann14] Leemann, A., Kolly, M.-J., & Dellwo, V. (2014). Speaker-individuality in suprasegmental temporal features. *Forensic Science International*, 238, 59–67. https://doi.org/10.1016/j.forsciint.2014.02.019
- [Mennen12] Mennen, I., Schaeffler, F., & Docherty, G. (2012). Cross-language differences in F0 range: English and German. *JASA*, 131(3), 2249–2260. https://doi.org/10.1121/1.3681950 (DOI unverified)
- [Murton20] Murton, O., Hillman, R., & Mehta, D. (2020). Cepstral peak prominence values for clinical voice evaluation. *AJSLP*, 29(3). https://doi.org/10.1044/2020_AJSLP-20-00001
- [Pellegrino11] Pellegrino, F., Coupé, C., & Marsico, E. (2011). A cross-language perspective on speech information rate. *Language*, 87(3), 539–558. https://www.cambridge.org/core/journals/language/article/abs/crosslanguage-perspective-on-speech-information-rate/73064B3F77E7CE81C42CAB29B4393F80
- [Pierce21] Pierce, J. L., et al. (2021). Acoustic variability in the healthy female voice within and across days. *JSLHR*. https://doi.org/10.1044/2021_JSLHR-21-00018
- [Pisanski14] Pisanski, K., et al. (2014). Vocal indicators of body size in men and women: a meta-analysis. *Animal Behaviour*, 95, 89–99. https://doi.org/10.1016/j.anbehav.2014.06.011
- [SmithPatterson05] Smith, D. R. R., & Patterson, R. D. (2005). Glottal-pulse rate and vocal-tract length in judgements of speaker size, sex, and age. *JASA*, 118(5), 3177–3186. https://doi.org/10.1121/1.2047107
- [SundbergNordenberg06] Sundberg, J., & Nordenberg, M. (2006). Effects of vocal loudness variation on spectrum balance (alpha measure). *JASA*, 120(1), 453–457. https://doi.org/10.1121/1.2208451 (DOI unverified)
- [Wiget10] Wiget, L., et al. (2010). How stable are acoustic metrics of contrastive speech rhythm? *JASA*, 127(3), 1559–1569. https://lands.cls.ru.nl/literature/schuppler.2010.1.pdf

**Crossmodal, colour, contrast**
- [Adeli14] Adeli, M., Rouat, J., & Molotchnikoff, S. (2014). Audiovisual correspondence between musical timbre and visual shapes. *Frontiers in Human Neuroscience*, 8, 352. https://doi.org/10.3389/fnhum.2014.00352
- [Anikin19] Anikin, A., & Johansson, N. (2019). Implicit associations between individual properties of color and sound. *Attention, Perception, & Psychophysics*, 81(3), 764–777. https://doi.org/10.3758/s13414-018-01639-7
- [CSSColor4] W3C. CSS Color Module Level 4, gamut mapping. https://www.w3.org/TR/css-color-4/#gamut-mapping
- [Cwiek22] Ćwiek, A., et al. (2022). The bouba/kiki effect is robust across cultures and writing systems. *Phil. Trans. R. Soc. B*, 377, 20200390. https://doi.org/10.1098/rstb.2020.0390
- [ET10] Evans, K. K., & Treisman, A. (2010). Natural cross-modal mappings between visual and auditory features. *Journal of Vision*, 10(1):6. https://doi.org/10.1167/10.1.6
- [Gurman21] Gurman, D., McCormick, C. R., & Klein, R. M. (2021). Crossmodal correspondence between auditory timbre and visual shape. *Multisensory Research*, 35(3), 221–241. https://doi.org/10.1163/22134808-bja10067
- [HF17] Hamilton-Fletcher, G., Witzel, C., Reby, D., & Ward, J. (2017). Sound properties associated with equiluminant colours. *Multisensory Research*, 30(3–5), 337–362. https://doi.org/10.1163/22134808-00002567
- [Kim18] Kim, H.-W., Nam, H., & Kim, C.-Y. (2018). [i] is lighter and more greenish than [o]. *Multisensory Research*, 31(5), 419–437. https://doi.org/10.1163/22134808-00002581
- [Knoeferle17] Knoeferle, K., Li, J., Maggioni, E., & Spence, C. (2017). What drives sound symbolism? *Scientific Reports*, 7, 5562. https://doi.org/10.1038/s41598-017-05965-y
- [Kussner14] Küssner, M. B., et al. (2014). Gestural cross-modal mappings of pitch, loudness and tempo in real-time. *Frontiers in Psychology*, 5, 789. https://doi.org/10.3389/fpsyg.2014.00789
- [Legge90] Legge, G. E., Parish, D. H., Luebker, A., & Wurm, L. H. (1990). Psychophysics of reading XI: comparing color contrast and luminance contrast. *JOSA A*, 7(10), 2002–2010. https://doi.org/10.1364/JOSAA.7.002002
- [Liew18] Liew, K., Lindborg, P., Rodrigues, R., & Styles, S. J. (2018). Audiences generate spiky shapes in response to auditory roughness. *Frontiers in Psychology*, 9, 178. https://doi.org/10.3389/fpsyg.2018.00178
- [Marks74] Marks, L. E. (1974). On associations of light and sound. *American Journal of Psychology*, 87(1–2), 173–188. https://doi.org/10.2307/1422011
- [Marks75] Marks, L. E. (1975). On colored-hearing synesthesia. *Psychological Bulletin*, 82(3), 303–331. https://doi.org/10.1037/0033-2909.82.3.303
- [Marks87] Marks, L. E. (1987). On cross-modal similarity: auditory–visual interactions in speeded discrimination. *JEP: HPP*, 13(3), 384–394. https://doi.org/10.1037/0096-1523.13.3.384
- [OuLuo06] Ou, L.-C., & Luo, M. R. (2006). A colour harmony model for two-colour combinations. *Color Research & Application*, 31(3), 191–204. https://doi.org/10.1002/col.20208
- [Ottosson20] Ottosson, B. (2020). A perceptual color space for image processing (Oklab). https://bottosson.github.io/posts/oklab/
- [Palmer13] Palmer, S. E., Schloss, K. B., Xu, Z., & Prado-León, L. R. (2013). Music–color associations are mediated by emotion. *PNAS*, 110(22), 8836–8841. https://doi.org/10.1073/pnas.1212562110
- [PKE14] Parise, C. V., Knorre, K., & Ernst, M. O. (2014). Natural auditory scene statistics shapes human spatial hearing. *PNAS*, 111(16), 6104–6108. https://doi.org/10.1073/pnas.1322705111
- [PS09] Parise, C. V., & Spence, C. (2009). Synesthetic correspondences modulate audiovisual integration. *PLoS ONE*, 4(5), e5664. https://doi.org/10.1371/journal.pone.0005664
- [SP11] Schloss, K. B., & Palmer, S. E. (2011). Aesthetic response to color combinations: preference, harmony, and similarity. *Attention, Perception, & Psychophysics*, 73(2), 551–571. https://doi.org/10.3758/s13414-010-0027-0
- [Spence11] Spence, C. (2011). Crossmodal correspondences: a tutorial review. *Attention, Perception, & Psychophysics*, 73(4), 971–995. https://doi.org/10.3758/s13414-010-0073-7
- [Ward06] Ward, J., Huckstep, B., & Tsakanikos, E. (2006). Sound-colour synaesthesia. *Cortex*, 42(2), 264–280. https://doi.org/10.1016/S0010-9452(08)70352-6
- [WCAG22] W3C (2023). WCAG 2.2, SC 1.4.3 and 1.4.11. https://www.w3.org/TR/WCAG22/#contrast-minimum
