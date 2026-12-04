"""Custom parameters of /project1/voice_poster for the posters (phase 2), and how they map onto the web settings.

Each spec: (page, TD name, label, web key or None, kind, default, a, b, organisms)
  kind: float / int / toggle / menu / str / pulse / file / folder / rgb
  a, b: range (float / int) or menu names + labels (menu)
  organisms: None = always shown; a tuple of organism modes = shown on the Organism page only for those.
TD parameter names are a capital letter + lower-case letters / digits. The web keys are the names in docs/index.html.
"""

ORGANISMS = [('forms', 'Forms - abstract soft 3D bodies in space'), ('bodies', 'Bodies - soft folded volumes'),
             ('bloom', 'Colonies - each phrase blooms like a cell'),
             ('fungus', 'Fungus / flower - grows out from a clear centre'),
             ('chladni', 'Chladni - sand on a plate vibrating with the voice'),
             ('spectro', 'Spectrogram - frequency over time'),
             ('growth', 'Branching - the voice grows like roots / coral'),
             ('shell', 'Shell / horn - 3D, travels through space')]
_ON = [o for o, _ in ORGANISMS]

THEMES = [('custom', 'Custom'), ('riso', 'Riso'), ('ember', 'Ember'), ('ocean', 'Ocean'), ('forest', 'Forest'),
          ('signal', 'Signal'), ('pastel', 'Pastel'), ('mono', 'Mono')]
FORMATS = [('A6', 'A6'), ('A5', 'A5'), ('A4', 'A4'), ('A3', 'A3 (web export)'), ('A2', 'A2'), ('A1', 'A1'),
           ('A0', 'A0')]
# A-series, millimetres (width x height, portrait)
FORMAT_MM = {'A0': (841, 1189), 'A1': (594, 841), 'A2': (420, 594), 'A3': (297, 420), 'A4': (210, 297),
             'A5': (148, 210), 'A6': (105, 148)}

BR = ('growth', 'bodies')                       # Branching + Bodies use "Branching (syllables)"


def _m(*pairs):
    return [p[0] for p in pairs], [p[1] for p in pairs]


SPECS = [
    # ---- Voices
    ('Voices', 'Voicesfolder', 'Voices folder', None, 'folder', '', None, None, None),
    ('Voices', 'Voice', 'Current voice', None, 'menu', 'none', ['none'], ['(no voices yet)'], None),
    ('Voices', 'Rescan', 'Rescan folder', None, 'pulse', None, None, None, None),
    ('Voices', 'Record', 'Record (microphone)', None, 'toggle', False, None, None, None),
    ('Voices', 'Addfile', 'Audio file to add', None, 'file', '', None, None, None),
    ('Voices', 'Add', 'Add audio file', None, 'pulse', None, None, None, None),
    ('Voices', 'Demo', 'Add demo voice', None, 'pulse', None, None, None, None),
    ('Voices', 'Delete', 'Delete current voice', None, 'pulse', None, None, None, None),
    ('Voices', 'Layerall', 'Layer all voices (collective)', 'layerAll', 'toggle', False, None, None, None),
    ('Voices', 'Voicename', 'Name', None, 'str', '', None, None, None),
    ('Voices', 'Keyword', 'Keyword (empty = from transcript)', None, 'str', '', None, None, None),
    ('Voices', 'Transcript', 'Transcript (typed)', None, 'str', '', None, None, None),
    ('Voices', 'Suggest', 'Suggest keyword', None, 'pulse', None, None, None, None),

    # ---- Live: the microphone drives the organism (Colonies grow per frame, the others are recomputed)
    ('Live', 'Live', 'Go live (microphone)', None, 'toggle', False, None, None, None),
    ('Live', 'Livemode', 'Live mode', 'liveMode', 'menu', 'rolling',
     *_m(('rolling', 'Rolling - always the last seconds, keeps reshaping'),
         ('session', 'Session - grows one poster until you stop')), None),
    ('Live', 'Livewindow', 'Rolling: window (s)', 'liveWin', 'float', 10.0, 3.0, 30.0, None),
    ('Live', 'Liveevery', 'Update every (s)', 'liveEvery', 'float', 1.5, 0.5, 5.0, None),
    ('Live', 'Livetrans', 'Transition', 'liveTrans', 'menu', 'grow',
     *_m(('grow', 'Grow - the new sound grows in'), ('fade', 'Crossfade')), None),
    ('Live', 'Livexfade', 'Crossfade time (s)', 'liveXfade', 'float', 0.6, 0.0, 3.0, None),
    ('Live', 'Livegate', 'Voice threshold (dBFS)', 'liveGate', 'float', -50.0, -80.0, -20.0, None),
    ('Live', 'Livegain', 'Mic gain (dB)', 'liveGain', 'float', 0.0, -20.0, 30.0, None),
    ('Live', 'Livestop', 'Session: stop after silence (s, 0 = never)', 'liveStop', 'float', 4.0, 0.0, 30.0, None),
    ('Live', 'Livetype', 'Show type (title, info, data line)', 'liveType', 'toggle', False, None, None, None),
    ('Live', 'Livemeter', 'Show mic meter + status', 'liveMeter', 'toggle', True, None, None, None),
    ('Live', 'Livesave', 'Save live audio as a voice', None, 'pulse', None, None, None, None),
    ('Live', 'Liveclear', 'Clear (start empty)', None, 'pulse', None, None, None, None),
    ('Live', 'Liveexit', 'Exit live view (back to the poster)', None, 'pulse', None, None, None, None),

    # ---- Organism
    ('Organism', 'Organism', 'Organism', 'mode', 'menu', 'forms', [o for o, _ in ORGANISMS],
     [lbl for _, lbl in ORGANISMS], None),
    ('Organism', 'Variation', 'Variation', None, 'int', 0, 0, 9999, None),
    ('Organism', 'Varprev', 'Variation <', None, 'pulse', None, None, None, None),
    ('Organism', 'Varnext', 'Variation >', None, 'pulse', None, None, None, None),
    ('Organism', 'Shuffle', 'Shuffle', None, 'pulse', None, None, None, None),
    ('Organism', 'Growth', 'Growth / size', 'growth', 'float', 1.0, 0.2, 3.0, tuple(o for o in _ON if o != 'spectro')),
    ('Organism', 'Chaos', 'Chaos', 'chaos', 'float', 1.0, 0.0, 3.0, ('forms', 'bodies', 'bloom', 'fungus', 'growth', 'shell')),
    ('Organism', 'Branch', 'Branching (syllables)', 'branch', 'float', 0.35, 0.0, 1.0, BR),
    ('Organism', 'Maxbranches', 'Max branches', 'maxBranches', 'int', 12, 1, 40, ('growth',)),
    ('Organism', 'Seeds', 'Start points', 'seeds', 'int', 2, 1, 6, ('growth',)),
    ('Organism', 'Scatter', 'Scatter after pauses', 'scatter', 'float', 0.5, 0.0, 1.0, ('forms', 'bodies', 'growth')),
    ('Organism', 'Avoid', 'Avoid crowding', 'avoid', 'float', 1.0, 0.0, 3.0, ('bodies', 'growth')),
    ('Organism', 'Pitchamp', 'Pitch steering (melody)', 'pitchAmp', 'float', 1.0, 0.0, 3.0,
     ('forms', 'bodies', 'bloom', 'fungus', 'growth', 'shell')),
    ('Organism', 'Weight', 'Width (loudness)', 'weight', 'float', 1.0, 0.1, 3.0, ('bodies', 'bloom', 'growth', 'shell')),
    # Forms
    ('Organism', 'Fmthick', 'Thickness', 'fmThick', 'float', 0.4, 0.1, 1.2, ('forms',)),
    ('Organism', 'Fmround', 'Edge (low = flat, 1 = egg)', 'fmRound', 'float', 0.45, 0.2, 1.2, ('forms',)),
    ('Organism', 'Fmtilt', 'Tilt toward the light (deg)', 'fmTilt', 'float', 40, 0, 85, ('forms',)),
    ('Organism', 'Fmspace', 'Spacing (overlap - apart)', 'fmSpace', 'float', 0.7, 0.2, 1.6, ('forms',)),
    ('Organism', 'Fmspread', 'Direction (depth - sideways)', 'fmSpread', 'float', 0.55, 0.0, 1.0, ('forms',)),
    ('Organism', 'Fmpersp', 'Perspective', 'fmPersp', 'float', 0.5, 0.0, 1.0, ('forms',)),
    ('Organism', 'Fmlight', 'Light (contrast)', 'fmLight', 'float', 0.85, 0.0, 1.0, ('forms',)),
    ('Organism', 'Fmao', 'Crevice shadow', 'fmAO', 'float', 1.2, 0.0, 3.0, ('forms',)),
    ('Organism', 'Fmsoft', 'Soft edge (grain scatter)', 'fmSoft', 'float', 1.0, 0.0, 4.0, ('forms',)),
    # Bodies
    ('Organism', 'Bdround', 'Roundness (light centre, dark rim)', 'bdRound', 'float', 1.0, 0.0, 2.0, ('bodies',)),
    ('Organism', 'Bdlight', 'Light (shadow side)', 'bdLight', 'float', 0.7, 0.0, 1.0, ('bodies',)),
    ('Organism', 'Bddrift', 'Drift (body travels as it grows)', 'bdDrift', 'float', 0.6, 0.0, 1.5, ('bodies',)),
    ('Organism', 'Bdlayer', 'Layering (front hides back)', 'bdLayer', 'float', 1.0, 0.0, 1.0, ('bodies',)),
    ('Organism', 'Bdshadow', 'Contact shadow', 'bdShadow', 'float', 1.0, 0.0, 3.0, ('bodies',)),
    ('Organism', 'Bdsoft', 'Soft edge', 'bdSoft', 'float', 1.0, 0.0, 3.0, ('bodies',)),
    # Colonies: live (v3); Go live / Clear / Exit are on the Live page
    ('Organism', 'Livefade', 'Live: fade', 'liveFade', 'float', 0.03, 0.0, 0.2, ('bloom',)),
    ('Organism', 'Livesens', 'Live: mic sensitivity', 'sens', 'float', 0.6, 0.0, 1.0, ('bloom',)),
    ('Organism', 'Livegap', 'Live: new speaker after silence (s)', 'speakerGap', 'float', 3.0, 0.5, 10.0, ('bloom',)),
    ('Organism', 'Livemain', 'Live: main colony size', 'mainSize', 'float', 1.0, 0.3, 2.5, ('bloom',)),
    ('Organism', 'Livetau', 'Live: main colony growth time (s)', 'mainTau', 'float', 12.0, 2.0, 40.0, ('bloom',)),
    ('Organism', 'Livesat', 'Live: satellite size', 'satSize', 'float', 1.0, 0.2, 3.0, ('bloom',)),
    ('Organism', 'Livespread', 'Live: satellite spread', 'satSpread', 'float', 1.0, 0.0, 3.0, ('bloom',)),
    # Fungus
    ('Organism', 'Fspetals', 'Petals (rose curve, 0 = none)', 'fsPetals', 'int', 3, 0, 12, ('fungus',)),
    ('Organism', 'Fsdepth', 'Petal depth', 'fsDepth', 'float', 0.8, 0.0, 2.0, ('fungus',)),
    ('Organism', 'Fstwist', 'Spiral twist', 'fsTwist', 'float', 1.0, -3.0, 3.0, ('fungus',)),
    ('Organism', 'Fscenter', 'Clear centre', 'fsCenter', 'float', 0.18, 0.0, 0.6, ('fungus',)),
    ('Organism', 'Fslobes', 'Syllable lobes', 'fsLobes', 'float', 1.0, 0.0, 3.0, ('fungus',)),
    ('Organism', 'Fsrings', 'Growth rings (pauses)', 'fsRings', 'float', 0.4, 0.0, 2.0, ('fungus',)),
    ('Organism', 'Fsrim', 'Rim darkness', 'fsRim', 'float', 1.0, 0.0, 2.0, ('fungus',)),
    ('Organism', 'Fslight', 'Light (shadow side)', 'fsLight', 'float', 0.5, 0.0, 1.0, ('fungus',)),
    ('Organism', 'Fssoft', 'Soft edge', 'fsSoft', 'float', 1.0, 0.0, 3.0, ('fungus',)),
    # Chladni
    ('Organism', 'Chplate', 'Plate', 'chPlate', 'menu', 'square', *_m(('square', 'Square'), ('poster', 'Poster format (1 : sqrt 2)')), ('chladni',)),
    ('Organism', 'Chmaterial', 'Material', 'chMaterial', 'menu', 'brass',
     *_m(('brass', 'Brass (nu 0.34)'), ('steel', 'Steel (nu 0.29)'), ('aluminium', 'Aluminium (nu 0.33)'), ('glass', 'Glass (nu 0.22)')), ('chladni',)),
    ('Organism', 'Chf1', 'Plate size: lowest note (Hz)', 'chF1', 'int', 60, 15, 400, ('chladni',)),
    ('Organism', 'Chq', 'Resonance sharpness (Q)', 'chQ', 'int', 60, 5, 300, ('chladni',)),
    ('Organism', 'Chdrive', 'Driven at', 'chDrive', 'menu', 'centre',
     *_m(('centre', 'Centre (shaker)'), ('edge', 'Edge (bowed)'), ('corner', 'Corner')), ('chladni',)),
    ('Organism', 'Chmemory', 'Pattern', 'chMemory', 'menu', 'live',
     *_m(('live', 'Real time (modes ring and fade)'), ('whole', 'The whole voice at once')), ('chladni',)),
    ('Organism', 'Chres', 'Resonances at once', 'chRes', 'int', 1, 1, 10, ('chladni',)),
    ('Organism', 'Chexposure', 'Exposure', 'chExposure', 'menu', 'final',
     *_m(('final', 'Final (sand left on the plate)'), ('long', 'Long exposure (every figure)')), ('chladni',)),
    ('Organism', 'Chgain', 'Volume (how hard it shakes)', 'chGain', 'float', 6.0, 1.2, 30.0, ('chladni',)),
    ('Organism', 'Chhops', 'Hops per frame (sand speed)', 'chHops', 'int', 3, 1, 12, ('chladni',)),
    ('Organism', 'Chsand', 'Sand (thousand grains)', 'chSand', 'int', 45, 5, 150, ('chladni',)),
    ('Organism', 'Chhop', 'Hop length', 'chHop', 'float', 1.0, 0.2, 3.0, ('chladni',)),
    ('Organism', 'Chdrift', 'Drift toward the still lines', 'chDrift', 'float', 1.0, 0.0, 2.0, ('chladni',)),
    ('Organism', 'Chcreep', 'Creep toward the still line', 'chCreep', 'float', 1.0, 0.0, 3.0, ('chladni',)),
    ('Organism', 'Chfall', 'Sand falls off the free edges', 'chFall', 'toggle', True, None, None, ('chladni',)),
    ('Organism', 'Chpowder', 'Fine powder (antinodes)', 'chPowder', 'toggle', False, None, None, ('chladni',)),
    ('Organism', 'Chedge', "Show the plate's edge", 'chEdge', 'toggle', True, None, None, ('chladni',)),
    # Spectrogram
    ('Organism', 'Sglayout', 'Layout', 'sgLayout', 'menu', 'linear',
     *_m(('linear', 'Linear (time runs across)'), ('rows', 'Rows (like lines of text)'), ('polar', 'Polar (around a circle)')), ('spectro',)),
    ('Organism', 'Sgstyle', 'Mark style', 'sgStyle', 'menu', 'grain',
     *_m(('grain', 'Grain'), ('lines', 'Lines (streaks along time)'), ('halftone', 'Halftone (one square per cell)')), ('spectro',)),
    ('Organism', 'Sgscale', 'Frequency scale', 'sgScale', 'menu', 'log',
     *_m(('log', 'Logarithmic (musical)'), ('mel', 'Mel (how we hear)'), ('linear', 'Linear (physical)')), ('spectro',)),
    ('Organism', 'Sgrotate', 'Rotate 90 (time runs downward)', 'sgRotate', 'toggle', False, None, None, ('spectro',)),
    ('Organism', 'Sgflip', 'Flip frequency axis', 'sgFlip', 'toggle', False, None, None, ('spectro',)),
    ('Organism', 'Sgmirror', 'Mirror (symmetric)', 'sgMirror', 'toggle', False, None, None, ('spectro',)),
    ('Organism', 'Sgskipsilence', 'Remove pauses', 'sgSkipSilence', 'toggle', False, None, None, ('spectro',)),
    ('Organism', 'Sgbands', 'Frequency bands', 'sgBands', 'int', 96, 8, 256, ('spectro',)),
    ('Organism', 'Sgcols', 'Time columns', 'sgCols', 'int', 360, 20, 800, ('spectro',)),
    ('Organism', 'Sgfmin', 'Lowest frequency (Hz)', 'sgFmin', 'float', 80, 40, 1000, ('spectro',)),
    ('Organism', 'Sgfmax', 'Highest frequency (Hz)', 'sgFmax', 'float', 7000, 1000, 8000, ('spectro',)),
    ('Organism', 'Sgrange', 'Dynamic range (dB)', 'sgRange', 'float', 60, 20, 100, ('spectro',)),
    ('Organism', 'Sggamma', 'Contrast (gamma)', 'sgGamma', 'float', 1.6, 0.3, 5.0, ('spectro',)),
    ('Organism', 'Sgthresh', 'Threshold (cut quiet energy)', 'sgThresh', 'float', 0.1, 0.0, 0.9, ('spectro',)),
    ('Organism', 'Sgtilt', 'High-frequency boost (dB/oct)', 'sgTilt', 'float', 4.0, 0.0, 10.0, ('spectro',)),
    ('Organism', 'Sgtsmooth', 'Time smoothing', 'sgTSmooth', 'int', 1, 0, 10, ('spectro',)),
    ('Organism', 'Sgfsmooth', 'Frequency smoothing', 'sgFSmooth', 'int', 0, 0, 6, ('spectro',)),
    ('Organism', 'Sgsize', 'Size', 'sgSize', 'float', 0.75, 0.2, 1.0, ('spectro',)),
    ('Organism', 'Sgmargin', 'Side margin', 'sgMargin', 'float', 0.06, 0.0, 0.25, ('spectro',)),
    ('Organism', 'Sgoffsety', 'Vertical position', 'sgOffsetY', 'float', 0.0, -0.5, 0.5, ('spectro',)),
    ('Organism', 'Sggap', 'Gap between bands', 'sgGap', 'float', 0.15, 0.0, 0.95, ('spectro',)),
    ('Organism', 'Sgrows', 'Rows (rows layout)', 'sgRows', 'int', 4, 1, 16, ('spectro',)),
    ('Organism', 'Sgrowgap', 'Row spacing (rows layout)', 'sgRowGap', 'float', 0.25, 0.0, 0.8, ('spectro',)),
    ('Organism', 'Sginner', 'Inner radius (polar)', 'sgInner', 'float', 0.25, 0.0, 0.9, ('spectro',)),
    ('Organism', 'Sgsweep', 'Sweep angle (polar)', 'sgSweep', 'float', 360, 30, 360, ('spectro',)),
    ('Organism', 'Sgstart', 'Start angle (polar)', 'sgStart', 'float', 0, 0, 360, ('spectro',)),
    ('Organism', 'Sgloud', 'Loudness scales height', 'sgLoud', 'float', 0.0, 0.0, 1.0, ('spectro',)),
    ('Organism', 'Sgwarppitch', 'Melody wave', 'sgWarpPitch', 'float', 0.0, 0.0, 3.0, ('spectro',)),
    ('Organism', 'Sgwarpnoise', 'Organic warp', 'sgWarpNoise', 'float', 0.0, 0.0, 3.0, ('spectro',)),
    ('Organism', 'Sgwarpfreq', 'Warp scale', 'sgWarpFreq', 'float', 4.0, 0.5, 20.0, ('spectro',)),
    ('Organism', 'Sgjitter', 'Grain scatter', 'sgJitter', 'float', 0.5, 0.0, 3.0, ('spectro',)),
    # Shell
    ('Organism', 'Shturns', 'Turns', 'shTurns', 'float', 1.6, 0.2, 4.0, ('shell',)),
    ('Organism', 'Shexpand', 'Expansion per turn', 'shExpand', 'float', 3.0, 1.1, 12.0, ('shell',)),
    ('Organism', 'Shopen', 'Clear centre (distance from axis)', 'shOpen', 'float', 0.3, 0.0, 0.9, ('shell',)),
    ('Organism', 'Shtravel', 'Travel along axis (0 = flat coil)', 'shTravel', 'float', 0.8, -3.0, 3.0, ('shell',)),
    ('Organism', 'Shtilt', 'View tilt (deg)', 'shTilt', 'float', 35, 0, 85, ('shell',)),
    ('Organism', 'Shrot', 'View rotate (deg)', 'shRot', 'float', 0, 0, 360, ('shell',)),
    ('Organism', 'Shlight', 'Light (contrast)', 'shLight', 'float', 0.85, 0.0, 1.0, ('shell',)),
    ('Organism', 'Shao', 'Crevice shadow', 'shAO', 'float', 1.0, 0.0, 3.0, ('shell',)),
    ('Organism', 'Shribs', 'Growth lines (syllables, pauses)', 'shRibs', 'float', 0.35, 0.0, 2.0, ('shell',)),

    # ---- Grain
    ('Grain', 'Tone', 'Tone', 'tone', 'menu', 'light',
     *_m(('light', 'Black on white'), ('dark', 'White on black'), ('auto', 'Auto (low voice = dark)')), None),
    ('Grain', 'Density', 'Grain density', 'density', 'float', 1.0, 0.1, 3.0, None),
    ('Grain', 'Dot', 'Grain size', 'dot', 'float', 1.0, 0.3, 4.0, None),
    ('Grain', 'Depth', 'Grey depth', 'depth', 'float', 0.6, 0.0, 1.0, None),
    ('Grain', 'Contrast', 'Frequency contrast', 'contrast', 'float', 1.6, 0.5, 4.0, None),
    ('Grain', 'Rough', 'Roughness (noisy sounds)', 'rough', 'float', 1.0, 0.0, 3.0, None),
    ('Grain', 'Dust', 'Dust', 'dust', 'float', 0.15, 0.0, 1.0, None),

    # ---- Marks
    ('Marks', 'Marks', 'Marks', 'marks', 'menu', 'dots',
     *_m(('dots', 'Dots (grain)'), ('ipa', 'IPA symbols (consonant of each moment)')), None),
    ('Marks', 'Ipasize', 'Symbol size', 'ipaSize', 'float', 14.0, 4.0, 40.0, None),
    ('Marks', 'Ipadensity', 'Symbol density', 'ipaDensity', 'float', 1.0, 0.1, 5.0, None),
    ('Marks', 'Ipaweight', 'Symbol weight', 'ipaWeight', 'menu', '600',
     *_m(('300', 'Light'), ('400', 'Regular'), ('600', 'Semibold'), ('800', 'Heavy')), None),
    ('Marks', 'Ipaspread', 'Phonetic spread (best match - whole chart)', 'ipaSpread', 'float', 0.45, 0.0, 1.0, None),
    ('Marks', 'Wordmix', 'Transcript words in the symbol mix', 'wordMix', 'float', 0.06, 0.0, 0.5, None),
    ('Marks', 'Ipaline', 'Show IPA line on the poster', 'ipaLine', 'toggle', False, None, None, None),

    # ---- Colour
    ('Colour', 'Colormode', 'Colour', 'colorMode', 'menu', 'mono',
     *_m(('mono', 'Mono'), ('sound', 'Sound colour'), ('highlight', 'Highlight (box + complementary letter)'),
         ('three', '3 colours (by pitch or loudness)')), None),
    ('Colour', 'Colorchroma', 'Colour strength', 'colorChroma', 'float', 1.0, 0.0, 2.0, None),
    ('Colour', 'Colorsymbol', "Colour per symbol (sound - symbol's place)", 'colorSymbol', 'float', 0.5, 0.0, 1.0, None),
    ('Colour', 'Threeby', 'Colour by', 'threeBy', 'menu', 'pitch',
     *_m(('pitch', 'Pitch (low, mid, high melody)'), ('loud', 'Loudness (soft, mid, loud)')), None),
    ('Colour', 'Theme', 'Theme', None, 'menu', 'riso', [t for t, _ in THEMES], [lbl for _, lbl in THEMES], None),
    ('Colour', 'Col1', 'Low colour', 'col1', 'rgb', '#0078bf', None, None, None),
    ('Colour', 'Col2', 'Mid colour', 'col2', 'rgb', '#ff48b0', None, None, None),
    ('Colour', 'Col3', 'High colour', 'col3', 'rgb', '#ffd400', None, None, None),
    ('Colour', 'Threedither', 'Dither (soft borders)', 'threeDither', 'float', 0.35, 0.0, 1.0, None),
    ('Colour', 'Colorkey', 'Show colour key on the poster', 'colorKey', 'toggle', True, None, None, None),

    # ---- Layout
    ('Layout', 'Title', 'Title (| = new line)', 'title', 'str', 'Beckmans|Examen 2027', None, None, None),
    ('Layout', 'Info', 'Info (| = new line)', 'info', 'str', 'Vårutställning|Stockholm', None, None, None),
    ('Layout', 'Showdata', 'Show voice data line', 'showData', 'toggle', True, None, None, None),
    ('Layout', 'Font', 'Typeface', 'font', 'menu', 'Inter',
     *_m(('Inter', 'Inter'), ('Space Grotesk', 'Space Grotesk'), ('Instrument Serif', 'Instrument Serif'),
         ('JetBrains Mono', 'JetBrains Mono')), None),
    ('Layout', 'Typescale', 'Keyword scale', 'typeScale', 'float', 0.7, 0.0, 2.0, None),
    ('Layout', 'Format', 'Format (A-series)', None, 'menu', 'A3', [f for f, _ in FORMATS], [lbl for _, lbl in FORMATS], None),

    # ---- Animation
    ('Animation', 'Animplay', 'Play', None, 'pulse', None, None, None, None),
    ('Animation', 'Animstop', 'Stop', None, 'pulse', None, None, None, None),
    ('Animation', 'Autoplay', 'Play automatically after recording', 'autoplay', 'toggle', True, None, None, None),
    ('Animation', 'Loop', 'Loop', 'loop', 'toggle', False, None, None, None),
    ('Animation', 'Speed', 'Speed', 'speed', 'float', 1.0, 0.25, 2.0, None),
    ('Animation', 'Glow', 'Afterglow (new grain flares up)', 'glow', 'float', 0.6, 0.0, 2.0, None),
    ('Animation', 'Trail', 'Trail fade (old growth fades)', 'trail', 'float', 0.0, 0.0, 1.0, None),
    ('Animation', 'Pulse', 'Pulse (breathes with loudness)', 'pulse', 'float', 0.4, 0.0, 2.0, None),
    ('Animation', 'Zoom', 'Camera push-in', 'zoom', 'float', 0.0, 0.0, 1.0, None),
    ('Animation', 'Livespec', 'Live frequency strip while playing', 'liveSpec', 'toggle', True, None, None, None),

    # ---- Output
    ('Output', 'View', 'Container shows', None, 'menu', 'poster',
     *_m(('poster', 'Poster'), ('live', 'Live output (out_live)'), ('debug', 'Analysis debug panel')), None),
    ('Output', 'Previewwidth', 'Preview width (px)', None, 'int', 800, 200, 2400, None),
    ('Output', 'Exportfolder', 'Export folder', None, 'folder', '', None, None, None),
    ('Output', 'Dpi', 'PNG resolution (dpi)', None, 'int', 300, 72, 600, None),
    ('Output', 'Exportpng', 'Export PNG (format, dpi)', None, 'pulse', None, None, None, None),
    ('Output', 'Videowidth', 'Video width (px)', None, 'int', 1080, 360, 2160, None),
    ('Output', 'Exportvideo', 'Export video + audio', None, 'pulse', None, None, None, None),
    ('Output', 'Saveaudio', 'Save audio (.wav) to export folder', None, 'pulse', None, None, None, None),
]

PAGES = ['Voices', 'Live', 'Organism', 'Grain', 'Marks', 'Colour', 'Layout', 'Animation', 'Output']
BY_NAME = {s[1]: s for s in SPECS}
WEB = {s[1]: s[3] for s in SPECS if s[3]}
PULSES = [s[1] for s in SPECS if s[4] == 'pulse']
ORG_SPECIFIC = [s for s in SPECS if s[8] is not None]


def visible(spec, mode):
    return spec[8] is None or mode in spec[8]


def page_specs(page, mode=None):
    """The specs on a page; on the Organism page only the selected organism's settings."""
    return [s for s in SPECS if s[0] == page and (mode is None or visible(s, mode))]


def defaults():
    """{TD name: default} for every value parameter."""
    return {s[1]: s[5] for s in SPECS if s[4] not in ('pulse',)}


def rgb_hex(v):
    """(r, g, b) 0..1 -> '#rrggbb'."""
    r, g, b = [max(0, min(255, int(round(float(c) * 255)))) for c in v]
    return '#%02x%02x%02x' % (r, g, b)


def hex_rgb01(h):
    h = h.lstrip('#')
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def to_web(values):
    """{TD name: value} -> the web settings dict P (missing ones keep the web defaults)."""
    P = {}
    for name, key in WEB.items():
        if name not in values:
            continue
        s = BY_NAME[name]
        v = values[name]
        kind = s[4]
        if kind == 'toggle':
            v = bool(v)
        elif kind == 'int':
            v = int(round(float(v)))
        elif kind == 'float':
            v = float(v)
        elif kind == 'rgb':
            v = v if isinstance(v, str) else rgb_hex(v)
        elif kind == 'str':
            v = str(v).replace('\\n', '\n').replace('|', '\n')
        elif kind == 'menu':
            v = str(v)
        P[key] = v
    return P


def page_text():
    """Readable list of the parameters per page (for HANDOFF / PORT_STATUS)."""
    out = []
    for pg in PAGES:
        out.append('## ' + pg)
        for s in SPECS:
            if s[0] == pg:
                org = '' if s[8] is None else '  [%s]' % ', '.join(s[8])
                out.append('- %s (`%s`)%s' % (s[2], s[1], org))
    return '\n'.join(out)
