// Voice Shape look: colour (Oklab) and glyphs. Pure, no DOM. Spec: tools/shape/SPEC.md sections 5-6.
import { CONFIG, bark, clamp01 } from './config.js';

const C = CONFIG;

// ------------------------------------------------------------------------------------------------ Oklab <-> sRGB
export function oklabToLinear(L, a, b) {
  const l_ = L + 0.3963377774 * a + 0.2158037573 * b, m_ = L - 0.1055613458 * a - 0.0638541728 * b, s_ = L - 0.0894841775 * a - 1.2914855480 * b;
  const l = l_ * l_ * l_, m = m_ * m_ * m_, s = s_ * s_ * s_;
  return [4.0767416621 * l - 3.3077115913 * m + 0.2309699292 * s,
    -1.2684380046 * l + 2.6097574011 * m - 0.3413193965 * s,
    -0.0041960863 * l - 0.7034186147 * m + 1.7076147010 * s];
}
export function linearToOklab(r, g, b) {
  const l = Math.cbrt(0.4122214708 * r + 0.5363325363 * g + 0.0514459929 * b);
  const m = Math.cbrt(0.2119034982 * r + 0.6806995451 * g + 0.1073969566 * b);
  const s = Math.cbrt(0.0883024619 * r + 0.2817188376 * g + 0.6299787005 * b);
  return [0.2104542553 * l + 0.7936177850 * m - 0.0040720468 * s,
    1.9779984951 * l - 2.4285922050 * m + 0.4505937099 * s,
    0.0259040371 * l + 0.7827717662 * m - 0.8086757660 * s];
}
const enc = v => (v <= 0.0031308 ? 12.92 * v : 1.055 * v ** (1 / 2.4) - 0.055);
const dec = v => (v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4);
const inGamut = rgb => rgb.every(v => v >= -1e-6 && v <= 1 + 1e-6);

/** Lower chroma (keep L and hue) until the colour is inside sRGB. Returns { L, a, b, rgb (linear) }. */
export function gamutClip(L, a, b) {
  let rgb = oklabToLinear(L, a, b);
  if (inGamut(rgb)) return { L, a, b, rgb };
  let lo = 0, hi = 1;
  for (let i = 0; i < 24; i++) { const t = (lo + hi) / 2; if (inGamut(oklabToLinear(L, a * t, b * t))) lo = t; else hi = t; }
  rgb = oklabToLinear(L, a * lo, b * lo).map(v => Math.min(1, Math.max(0, v)));
  return { L, a: a * lo, b: b * lo, rgb };
}
export function hex(rgbLin) {
  return '#' + rgbLin.map(v => Math.round(clamp01(enc(clamp01(v))) * 255).toString(16).padStart(2, '0')).join('');
}
export function hexToLinear(h) { return [1, 3, 5].map(i => dec(parseInt(h.slice(i, i + 2), 16) / 255)); }
export const luminance = rgbLin => 0.2126 * rgbLin[0] + 0.7152 * rgbLin[1] + 0.0722 * rgbLin[2];
/** WCAG 2 contrast ratio of two linear-sRGB colours. */
export function contrast(x, y) {
  // luminance from the 8-bit sRGB values that will actually be drawn
  const q = c => hexToLinear(hex(c)), l1 = luminance(q(x)), l2 = luminance(q(y));
  return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
}

// ------------------------------------------------------------------------------------------------ vowel colour
const B1 = C.F1_RANGE.map(bark), B2 = C.F2_RANGE.map(bark);
export const vowelU = (F1, F2) => [clamp01((bark(F1) - B1[0]) / (B1[1] - B1[0])), clamp01((bark(F2) - B2[0]) / (B2[1] - B2[0]))];
/** Oklab (a, b) direction of a vowel before chroma: (2u2 - 1, 1 - 2u1) rotated by HUE_ROT. */
export function vowelDir(F1, F2) {
  const [u1, u2] = vowelU(F1, F2), x = 2 * u2 - 1, y = 1 - 2 * u1, c = Math.cos(C.HUE_ROT), s = Math.sin(C.HUE_ROT);
  return [x * c - y * s, x * s + y * c];
}
export const chroma = flat => C.C_MAX - C.C_FLAT * clamp01(flat / 0.5);
const ANCHOR_U = ['i', 'a', 'u'].map(k => vowelU(...C.ANCHORS[k]));
const ANCHOR_DIR = ['i', 'a', 'u'].map(k => vowelDir(...C.ANCHORS[k]));
/** Index (0 /i/, 1 /a/, 2 /u/) of the triad corner with the largest barycentric weight. */
export function triadCorner(F1, F2) {
  const p = vowelU(F1, F2), [A, B, D] = ANCHOR_U;
  const det = (B[1] - D[1]) * (A[0] - D[0]) + (D[0] - B[0]) * (A[1] - D[1]);
  const w0 = ((B[1] - D[1]) * (p[0] - D[0]) + (D[0] - B[0]) * (p[1] - D[1])) / det;
  const w1 = ((D[1] - A[1]) * (p[0] - D[0]) + (A[0] - D[0]) * (p[1] - D[1])) / det;
  const w = [w0, w1, 1 - w0 - w1];
  return w[0] >= w[1] && w[0] >= w[2] ? 0 : w[1] >= w[2] ? 1 : 2;
}
/** Glyph colour: Oklab complement, L flipped, then pushed until the WCAG contrast is >= 4.5. */
export function glyphColour(hl) {
  const dark = hl.L >= 0.6;
  let L = dark ? C.GLYPH_L_DARK : C.GLYPH_L_LIGHT, g = gamutClip(L, -hl.a, -hl.b);
  for (let i = 0; i < 40 && contrast(g.rgb, hl.rgb) < C.CONTRAST; i++) {
    L = dark ? Math.max(0, L - 0.02) : Math.min(1, L + 0.02);
    g = gamutClip(L, -hl.a, -hl.b);
  }
  return g;
}
/** Highlight + glyph colour for one emission. mode 'triad' | 'continuous'. Returns { bg, fg } hex strings. */
export function colours(F1, F2, flat, mode) {
  const dir = mode === 'triad' ? ANCHOR_DIR[triadCorner(F1, F2)] : vowelDir(F1, F2), Cc = chroma(flat);
  const hl = gamutClip(C.HL_L, Cc * dir[0], Cc * dir[1]), fg = glyphColour(hl);
  return { bg: hex(hl.rgb), fg: hex(fg.rgb) };
}

// ------------------------------------------------------------------------------------------------ glyphs
// cardinal-vowel targets (F1, F2 Hz) covering the whole IPA chart; matched in Bark
export const VOWEL_TABLE = [
  ['i', 280, 2250], ['y', 280, 1900], ['ɨ', 300, 1650], ['ʉ', 300, 1450], ['ɯ', 300, 1150], ['u', 300, 750],
  ['ɪ', 380, 2000], ['ʏ', 380, 1750], ['ʊ', 400, 1000],
  ['e', 400, 2100], ['ø', 400, 1700], ['ɘ', 420, 1550], ['ɵ', 420, 1350], ['ɤ', 430, 1100], ['o', 430, 800],
  ['ə', 520, 1400],
  ['ɛ', 580, 1850], ['œ', 580, 1600], ['ɜ', 580, 1500], ['ɞ', 580, 1300], ['ʌ', 620, 1150], ['ɔ', 580, 880],
  ['æ', 690, 1700], ['ɐ', 700, 1400], ['a', 800, 1550], ['ɶ', 780, 1350], ['ɑ', 750, 1100], ['ɒ', 700, 950],
].map(([g, f1, f2]) => ({ g, b1: bark(f1), b2: bark(f2) }));
export const VLFRIC_LOW = ['ħ', 'χ', 'x', 'h', 'ɸ', 'f', 'θ', 'ɬ'];      // < 3 kHz, by centroid (Bark bins)
export const VLFRIC_MID = ['ʃ', 'ɕ', 'ç'];                              // 3-6 kHz
export const VDFRIC = ['ʕ', 'ʁ', 'ɣ', 'ɦ', 'β', 'v', 'ð', 'ɮ', 'ʝ', 'ʒ', 'z'];   // by centroid, low -> high
export const NASALS = ['ɴ', 'ŋ', 'm', 'ɱ', 'n', 'ɳ', 'ɲ'];             // by F2, low -> high
export const OTHER = ['ɹ', 'ɾ', 'ʀ', 'r', 'l', 'ʎ', 'ʟ', 'j', 'w', 'ɰ', 'ɺ', 'ɽ', 'ʋ', 'ɻ', 'ʘ', 'ǀ', 'ǃ', 'ǂ', 'ǁ', 'ɓ', 'ɗ', 'ʄ', 'ɠ', 'ʛ', 'ʙ', 'ʜ', 'ʢ', 'ʡ'];
export const PLOSIVES = ['p', 'b', 'k', 'g', 'q', 'ɢ', 't', 'd', 'ʈ', 'ɖ', 'c', 'ɟ', 'ʔ'];
export const GEO = { vowel: '●', vlfric: '△', vdfric: '▲', nasal: '■', plosive: '◆', other: '○' };
export const ALL_IPA = [...VOWEL_TABLE.map(v => v.g), 's', ...VLFRIC_MID, ...VLFRIC_LOW, ...VDFRIC, ...NASALS, ...PLOSIVES, ...OTHER];

const binOf = (v, lo, hi, n) => Math.max(0, Math.min(n - 1, Math.floor((v - lo) / (hi - lo) * n)));
export function nearestVowel(F1, F2) {
  const b1 = bark(F1), b2 = bark(F2); let best = VOWEL_TABLE[0], bd = 1e9;
  for (const v of VOWEL_TABLE) { const d = (v.b1 - b1) ** 2 + (v.b2 - b2) ** 2; if (d < bd) { bd = d; best = v; } }
  return best.g;
}
/**
 * IPA glyph for a point. e = { cls, F1, F2, cent, info, i, fpScalar }.
 * cls: vowel | vlfric | vdfric | nasal | plosive | other (silence counts as other).
 */
export function ipaGlyph(e) {
  switch (e.cls) {
    case 'vowel': return nearestVowel(e.F1, e.F2);
    case 'vlfric':
      if (e.cent > 6000) return 's';
      if (e.cent >= 3000) return VLFRIC_MID[binOf(e.cent, 3000, 6000, 3)];
      return VLFRIC_LOW[binOf(bark(e.cent), bark(600), bark(3000), VLFRIC_LOW.length)];
    case 'vdfric': return VDFRIC[binOf(bark(e.cent), bark(1000), bark(6000), VDFRIC.length)];
    case 'nasal': return NASALS[binOf(bark(e.F2 || e.cent * 2), bark(800), bark(2000), NASALS.length)];
    case 'plosive': {
      const o = e.info; if (!o || !o.burst) return 'ʔ';
      const v = o.voicedPlosive ? 1 : 0, c = o.burstCent;
      if (c < 1800) return ['p', 'b'][v];
      if (c < 3500) return (c < 2600 ? ['q', 'ɢ'] : ['k', 'g'])[v];
      return (c < 4300 ? ['ʈ', 'ɖ'] : c < 5500 ? ['t', 'd'] : ['c', 'ɟ'])[v];
    }
    default: {
      const t = e.i * 0.6180339887498949 + e.fpScalar;
      return OTHER[Math.floor((t - Math.floor(t)) * OTHER.length) % OTHER.length];
    }
  }
}
export const geoGlyph = cls => GEO[cls] || GEO.other;
