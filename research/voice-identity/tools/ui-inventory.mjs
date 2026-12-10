// Control inventory: every data-p of docs/index.html (inv.json from inventory.mjs) -> Keep / Merge / Advanced / Remove.
//   node ui-inventory.mjs inv.json > table.md
import fs from 'node:fs';
const inv = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const K = 'Keep', M = 'Merge', A = 'Advanced', R = 'Remove';
// [decision, v15 control it becomes (or —), reason]
const D = {
  layerAll: [A, 'Voice ▸ More ▸ Layer all voices', 'collective poster is a separate use; off by default'],
  lang: [A, 'Voice ▸ More ▸ Language', 'set once (sv by default)'], asrModel: [A, 'Voice ▸ More ▸ Whisper model', 'set once'],
  asrAuto: [M, 'Voice ▸ Transcribe (auto)', 'transcribe after every recording by default; one button to redo'],
  mode: [K, 'Shape ▸ Organism (Voice body / Chladni)', '9 organisms → 2 (section D)'],
  growth: [K, 'Shape ▸ Size', 'art-direction scale ×0.6–1.4 on top of the voice-driven size (voices keep their relative sizes)'],
  chaos: [K, 'Shape ▸ Organic', 'one art knob for fold / wobble amount (merges Chaos, Petal depth, Fold)'],
  branch: [R, '—', 'Branching retired; syllable rate now sets the LOBES trait'], maxBranches: [R, '—', 'Branching retired'], seeds: [R, '—', 'Branching retired; start points were random'],
  scatter: [R, '—', 'pauses no longer spawn randomly placed bodies (layout from traits)'], avoid: [R, '—', 'random placement removed'],
  pitchAmp: [A, 'Shape ▸ More ▸ Melody strength', 'gain of the pitch moment signal (default 1)'],
  weight: [A, 'Shape ▸ More ▸ Loudness strength', 'gain of the loudness moment signal (default 1)'],
  stOverlap: [R, '—', 'Colony stack retired (layer-per-phrase reads as a person late, section C)'], stWander: [R, '—', 'Colony stack retired'], stSpread: [R, '—', 'Colony stack retired'],
  chPlate: [A, 'Shape ▸ More (Chladni) ▸ Plate', 'Chladni kept as second organism'], chMaterial: [A, 'Chladni ▸ Material', 'physics detail'],
  chF1: [M, 'Chladni ▸ (from voice)', 'proposal: plate tuned so the speaker’s F0 median sits on a fixed mode (identity), override in More'],
  chQ: [A, 'Chladni ▸ Resonance sharpness', 'physics detail'], chDrive: [A, 'Chladni ▸ Driven at', 'physics detail'], chMemory: [A, 'Chladni ▸ Pattern', 'physics detail'],
  chRes: [A, 'Chladni ▸ Resonances at once', 'physics detail'],
  chExposure: [R, '—', 'always the persistent exposure: the last frame = the poster'],
  chGain: [M, 'Shape ▸ Size (Chladni: drive)', 'one size/energy knob per organism'], chHops: [A, 'Chladni ▸ Sand speed', 'sim tuning'], chSand: [M, 'Shape ▸ Density', 'same meaning as grain density'],
  chHop: [A, 'Chladni ▸ Hop length', 'sim tuning'], chDrift: [A, 'Chladni ▸ Drift', 'sim tuning'], chCreep: [A, 'Chladni ▸ Creep', 'sim tuning'],
  chFall: [A, 'Chladni ▸ Sand falls off', 'physics detail'], chPowder: [A, 'Chladni ▸ Fine powder', 'physics detail'], chEdge: [A, 'Chladni ▸ Plate edge', 'drawing detail'],
  fmThick: [R, '—', 'thickness now follows Organic + traits'], fmRound: [R, '—', 'roundness ↔ pointed lobes is the POINT trait (brightness)'], fmTilt: [M, 'Shape ▸ More ▸ Light', 'one light control for the merged body'],
  fmSpace: [R, '—', 'body spacing came from the random phrase path'], fmSpread: [R, '—', 'random path removed'], fmPersp: [R, '—', 'single body, no depth path'],
  fmLight: [M, 'Shape ▸ More ▸ Light', 'four Light sliders (Forms, Shell, Fungus, Bodies) → one'], fmAO: [M, 'Shape ▸ More ▸ Shadow', 'crevice/contact/rim shadow → one'], fmSoft: [M, 'Shape ▸ More ▸ Softness', 'art multiplier on the EDGE trait'],
  shTurns: [R, '—', 'Shell / horn rejected'], shExpand: [R, '—', 'Shell rejected'], shOpen: [R, '—', 'Shell rejected'], shTravel: [R, '—', 'Shell rejected'], shTilt: [R, '—', 'Shell rejected'],
  shRot: [R, '—', 'Shell rejected'], shLight: [R, '—', 'Shell rejected'], shAO: [R, '—', 'Shell rejected'], shRibs: [R, '—', 'Shell rejected'],
  fsPetals: [R, '—', 'lobe count is the LOBES trait (speech rate)'], fsDepth: [M, 'Shape ▸ Organic', 'lobe depth is part of Organic'], fsTwist: [R, '—', 'twist is the SWIRL trait (F0 range)'],
  fsCenter: [A, 'Shape ▸ More ▸ Clear centre', 'liked; fixed default 0.26'], fsLobes: [R, '—', 'syllable lobes → LOBES trait'], fsRings: [A, 'Shape ▸ More ▸ Pause rings', 'optional growth rings at pauses (default off)'],
  fsRim: [M, 'Shape ▸ More ▸ Shadow', 'rim darkness = shadow'], fsLight: [M, 'Shape ▸ More ▸ Light', 'one light'], fsSoft: [M, 'Shape ▸ More ▸ Softness', 'one softness'],
  bdRound: [R, '—', 'POINT trait'], bdLight: [M, 'Shape ▸ More ▸ Light', 'one light'], bdDrift: [R, '—', 'drift direction was random'], bdLayer: [R, '—', 'one body'],
  bdShadow: [M, 'Shape ▸ More ▸ Shadow', 'one shadow'], bdSoft: [M, 'Shape ▸ More ▸ Softness', 'one softness'],
  tone: [K, 'Colour ▸ Paper (light / dark / custom)', 'primary'], bgColor: [M, 'Colour ▸ Paper (custom swatch)', 'shown only for custom paper'],
  inkColor: [A, 'Colour ▸ More ▸ Ink', 'auto by default'], inkAuto: [A, 'Colour ▸ More ▸ Ink follows paper', 'on by default'],
  density: [K, 'Shape ▸ Density', 'primary art knob'], dot: [A, 'Shape ▸ More ▸ Grain size', 'detail'], depth: [A, 'Shape ▸ More ▸ Grey depth', 'detail'],
  contrast: [R, '—', 'per-band "frequency contrast" makes wedges/rings (rejected); new body has no bands'], rough: [A, 'Shape ▸ More ▸ Roughness', 'noise → scatter detail'], dust: [A, 'Shape ▸ More ▸ Dust', 'texture'],
  showMarks: [M, 'Marks ▸ None', 'a "None" option of Marks'], marks: [K, 'Shape ▸ Marks (grain / IPA / IPA + words / none)', 'primary'],
  symSet: [A, 'Marks ▸ More ▸ Custom symbols', 'v12 feature'], symPick: [A, 'Marks ▸ More ▸ Symbol choice', 'v12 feature'], ipaGrid: [A, 'Marks ▸ More ▸ Grid', 'v12 feature'],
  gridCols: [A, 'Marks ▸ More ▸ Grid size', 'grid only'], gridGap: [A, 'Marks ▸ More ▸ Grid gap', 'grid only'], ipaSize: [A, 'Marks ▸ More ▸ Symbol size', 'detail'],
  ipaDensity: [M, 'Shape ▸ Density', 'one density for grain and symbols'], ipaWeight: [A, 'Type ▸ More ▸ Symbol weight', 'type detail'], ipaSpread: [A, 'Marks ▸ More ▸ Phonetic spread', 'default 0.45 (whole chart present)'],
  wordMix: [M, 'Marks = "IPA + words"', 'option of Marks; amount in More'], colorMode: [K, 'Colour ▸ Colour (mono / voice palette / highlights)', 'primary'],
  threeBy: [R, '—', 'colour = pitch third against the speaker’s own median (fixed ±2 st), not rank'], col1: [A, 'Colour ▸ More ▸ Override palette', 'palette comes from the voice'], col2: [A, 'Colour ▸ More ▸ Override palette', 'as col1'], col3: [A, 'Colour ▸ More ▸ Override palette', 'as col1'],
  threeDither: [A, 'Colour ▸ More ▸ Dither', 'detail'], colorKey: [A, 'Colour ▸ More ▸ Colour key', 'detail'], threeBox: [M, 'Colour = Highlights', 'highlight is a Colour option'],
  gradBox: [A, 'Colour ▸ More ▸ Gradient highlights', 'v13 feature'], gradSpan: [A, 'Colour ▸ More ▸ Gradient span', 'gradient only'], gradAngle: [A, 'Colour ▸ More ▸ Gradient direction', 'gradient only'],
  colorChroma: [A, 'Colour ▸ More ▸ Colour strength', 'default from CPP (clarity)'], colorSymbol: [A, 'Colour ▸ More ▸ Colour per symbol', 'detail'], ipaLine: [A, 'Type ▸ More ▸ IPA line', 'detail'],
  outline: [A, 'Shape ▸ More ▸ Outline', 'v13/v14 line + fill, kept as an advanced group'], outlineLive: [A, 'Outline ▸ Live', 'outline group'], outlineDraw: [A, 'Outline ▸ Trace time', 'outline group; last frame must equal PNG → trace ends before the video ends'],
  outlineSplit: [A, 'Outline ▸ Shapes', 'outline group'], outlineFit: [A, 'Outline ▸ Line runs', 'outline group'], outlineGap: [A, 'Outline ▸ Distance', 'outline group'], outlineSmooth: [A, 'Outline ▸ Smoothness', 'outline group'],
  outlineRound: [A, 'Outline ▸ Simplify', 'outline group'], outlineStray: [R, '—', 'fixed default'], outlineLine: [A, 'Outline ▸ Draw line', 'outline group'], outlineWidth: [A, 'Outline ▸ Width', 'outline group'],
  outlineColor: [M, 'Colour (palette / ink)', 'line colour from the palette by default'], outlineFill: [A, 'Outline ▸ Fill', 'outline group'], fillBool: [A, 'Outline ▸ Overlaps', 'outline group'],
  fillColor: [M, 'Colour (palette)', 'fill from the palette by default'], fillColor2: [M, 'Colour (palette)', 'as fillColor'], fillDir: [A, 'Outline ▸ Gradient', 'outline group'], fillAngle: [A, 'Outline ▸ Gradient direction', 'outline group'],
  fillAlpha: [A, 'Outline ▸ Fill opacity', 'outline group'], fillPos: [A, 'Outline ▸ Fill sits', 'outline group'], fillCut: [A, 'Outline ▸ Marks only inside', 'outline group'],
  font: [K, 'Type ▸ Typeface', 'primary'], typeScale: [A, 'Type ▸ More ▸ Keyword scale', 'detail'], title: [K, 'Type ▸ Title / Info (text)', 'content'], info: [M, 'Type ▸ Title / Info (text)', 'same text block as Title'],
  showData: [M, 'Type ▸ Voice data line', 'checkbox under the text; shows the readout values on the poster'],
  autoplay: [A, 'Voice ▸ More ▸ Play after recording', 'on by default'], loop: [A, 'Export ▸ More ▸ Loop', 'detail'], speed: [A, 'Export ▸ More ▸ Speed', 'detail'],
  glow: [A, 'Export ▸ More ▸ Afterglow', 'new grain flares then stays (persistence holds); default 0.3'], trail: [R, '—', 'old growth fading contradicts "every mark stays"'],
  pulse: [R, '—', 'camera scale makes the last video frame differ from the PNG'], zoom: [A, 'Export ▸ More ▸ Push-in', 'ends at scale 1, so the last frame still equals the PNG'],
  liveSpec: [R, '—', 'the strip exists only while playing → last frame ≠ PNG; the readout shows the moment instead'],
  captions: [K, 'Type ▸ Captions (off / line / words)', 'primary for video'], capPos: [A, 'Type ▸ More ▸ Caption position', 'detail'], capSize: [A, 'Type ▸ More ▸ Caption size', 'detail'],
};
const sgReason = 'Spectrogram organism retired (frequency wedges / loudness rings rejected); stays in v14';
const rows = inv.map(r => { const d = D[r.p] || (r.p.startsWith('sg') ? [R, '—', sgReason] : ['?', '?', 'unclassified']); return { ...r, cat: d[0], to: d[1], why: d[2] }; });
const count = c => rows.filter(r => r.cat === c).length;
const fmt = r => r.type === 'range' ? `${r.min}–${r.max} (${r.value})` : r.type === 'select' ? `${(r.opts || []).join(' / ')} (${r.value})` : r.type === 'checkbox' ? `on/off (${r.value ? 'on' : 'off'})` : r.type === 'color' ? `colour (${r.value})` : 'text';
const out = [`Total ${rows.length} bound controls: **Keep ${count(K)}** · **Merge ${count(M)}** · **Advanced ${count(A)}** · **Remove ${count(R)}**${count('?') ? ' · unclassified ' + count('?') : ''}.`, ''];
let panel = '';
for (const r of rows) {
  if (r.panel !== panel) { panel = r.panel; const n = rows.filter(x => x.panel === panel).length; out.push('', `#### ${panel} (${n})`, '', '| control | label | range (default) | decision | becomes | reason |', '|---|---|---|---|---|---|'); }
  out.push(`| \`${r.p}\`${r.sub ? ' <sub>' + r.sub + '</sub>' : ''} | ${r.label.replace(/\|/g, '/').slice(0, 60)} | ${fmt(r).replace(/\|/g, '/').replace(/\n/g, ' ')} | **${r.cat}** | ${r.to} | ${r.why} |`);
}
console.log(out.join('\n'));
