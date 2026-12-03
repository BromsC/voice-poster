"""Accuracy tests for vp_core.analysis (RESEARCH.md section 7). Synthetic, deterministic signals only."""

import math
import time

import numpy as np
import pytest

import signals as S
from vp_core import analysis as A
from vp_core.analysis import Analyzer, Biquad, OneEuro, analyze

SR = 48000
HOP = 480


def frame_ends(r):
    return (np.arange(r.n) + 1) * r.hop


def truth_at(f_inst, samples):
    return f_inst[np.clip(samples, 0, f_inst.size - 1)]


def match_events(det, ref, tol):
    """Greedy one-to-one matching. Returns (hits, false, errors)."""
    det = np.asarray(det)
    used = np.zeros(det.size, bool)
    errs = []
    for t in ref:
        d = np.abs(det - t)
        d[used] = np.inf
        if d.size and d.min() <= tol:
            j = int(np.argmin(d))
            used[j] = True
            errs.append(det[j] - t)
    return len(errs), int((~used).sum()), np.array(errs)


# ----------------------------------------------------------------------------------------------- filters

def test_k_weighting_matches_bs1770_table(report):
    (b1, a1), (b2, a2) = A.k_weighting_coeffs(48000)
    ref1 = ([1.53512485958697, -2.69169618940638, 1.19839281085285], [1.0, -1.69065929318241, 0.73248077421585])
    ref2 = ([1.0, -2.0, 1.0], [1.0, -1.99004745483398, 0.99007225036621])
    err = max(np.abs(b1 - ref1[0]).max(), np.abs(a1 - ref1[1]).max(), np.abs(b2 - ref2[0]).max(),
              np.abs(a2 - ref2[1]).max())
    ok = err < 1e-8
    report('K-weighting biquads = BS.1770-4 table at 48 kHz (abs err < 1e-8)', '%.1e' % err, ok)
    assert ok


def test_biquad_blocks_equal_sample_loop(report):
    rng = np.random.default_rng(0)
    x = rng.standard_normal(5000)
    b, a = A.highpass_coeffs(60.0, SR)
    ref = np.zeros_like(x)
    x1 = x2 = y1 = y2 = 0.0
    for n, v in enumerate(x):
        y = b[0] * v + b[1] * x1 + b[2] * x2 - a[1] * y1 - a[2] * y2
        x2, x1, y2, y1 = x1, v, y1, y
        ref[n] = y
    bq = Biquad(b, a)
    out, i = [], 0
    while i < x.size:
        k = int(rng.integers(1, 700))
        out.append(bq.process(x[i:i + k]))
        i += k
    err = float(np.abs(np.concatenate(out) - ref).max())
    ok = err < 1e-10
    report('block IIR (random block sizes) = sample-by-sample biquad', 'max err %.1e' % err, ok)
    assert ok


# ----------------------------------------------------------------------------------------------- pitch

@pytest.mark.parametrize('sr', [48000, 44100])
@pytest.mark.parametrize('f', [82, 110, 220, 440, 880])
def test_sine_pitch(f, sr, report):
    r = analyze(S.sine(f, 1.5, sr), sr=sr, viterbi=False)
    sel = slice(6, None)                                # the 2048-sample window is full after 5 hops
    err_raw = np.abs(r.f['f0_raw'][sel] / f - 1).max()
    f0 = r.f['f0_hz'][sel]
    err = np.abs(f0 / f - 1).max() if (f0 > 0).all() else np.inf
    vmin = r.f['voicing'][sel].min()
    ok = err_raw < 0.005 and err < 0.005 and vmin > 0.9
    report('sine %d Hz @ %d: f0 within +-0.5 %%, voicing > 0.9 (every frame)' % (f, sr),
           'max err %.4f %% (raw %.4f %%), min voicing %.3f' % (100 * err, 100 * err_raw, vmin), ok)
    assert ok


def test_missing_fundamental(report):
    r = analyze(S.harmonic(150, range(2, 9), 1.5), viterbi=False)
    f0 = r.f['f0_hz'][6:]
    err = np.abs(f0 / 150 - 1).max()
    ok = err < 0.005
    report('harmonics 2-8 of 150 Hz: f0 = 150 (not 300), every frame', 'max err %.3f %%, median %.2f Hz'
           % (100 * err, np.median(f0)), ok)
    assert ok


def test_glide(report):
    x, finst = S.glide(100, 400, 2.0, harmonics=(1, 2, 3))
    r = analyze(np.concatenate([x, np.zeros(2400)]))
    ends = frame_ends(r)
    rows = []
    worst = 0.0
    octave = 0
    for name, f0, lag in (('f0_raw', r.f['f0_raw'], 1024), ('f0_hz', r.f['f0_hz'], 1024 + 2 * HOP),
                          ('viterbi', r.f0_viterbi, 1024)):
        sel = (ends - lag >= 0) & (ends <= finst.size) & (np.arange(r.n) >= 6) & (f0 > 0)
        tr = truth_at(finst, ends - lag)[sel]
        e = f0[sel] / tr - 1
        octave += int((np.abs(np.log2(f0[sel] / tr)) > 0.5).sum())
        worst = max(worst, float(np.abs(e).max()))
        rows.append('%s %.2f %%' % (name, 100 * np.abs(e).max()))
    ok = worst < 0.01 and octave == 0
    report('glide 100->400 Hz in 2 s: no octave jumps, error < 1 % (vs true f0 at window centre)',
           'max err: ' + ', '.join(rows) + '; octave jumps %d' % octave, ok)
    assert ok


@pytest.mark.parametrize('f0', [90, 220])
@pytest.mark.parametrize('vname', ['a', 'i', 'u'])
def test_vowel(f0, vname, report):
    """Typical healthy voice: jitter 0.5 %, shimmer 3 % (below Praat's pathology thresholds 1.04 % / 3.81 %)."""
    x, fact = S.vowel(f0, 2.0, vname, jitter=0.005, shimmer=0.03)
    r = analyze(x)
    sel = np.arange(6, r.n - 1)
    f0h = r.f['f0_hz'][sel]
    within = float(np.mean(np.abs(f0h / f0 - 1) < 0.01))
    med_err = float(np.median(f0h / f0 - 1))
    v = r.f['voicing'][sel]
    vit = r.f0_viterbi[sel]
    vit_within = float(np.mean(np.abs(vit / f0 - 1) < 0.01))
    ok = within >= 0.95 and abs(med_err) < 0.003 and np.mean(v > 0.7) >= 0.95 and vit_within >= 0.95
    report('vowel /%s/ %d Hz: f0 +-1 %% (>=95 %% frames), voicing > 0.7' % (vname, f0),
           'within 1 %%: %.1f %% (Viterbi %.1f %%), median err %+.2f %%, voicing min %.2f / median %.2f'
           % (100 * within, 100 * vit_within, 100 * med_err, v.min(), np.median(v)), ok)
    assert ok


@pytest.mark.parametrize('f0', [90, 220])
def test_rough_vowel_tracks_true_periods(f0, report):
    """1 % jitter (rough voice): the true period really varies, so compare raw YIN with the actual jittered
    periods inside each analysis window."""
    x, fact = S.vowel(f0, 2.0, 'a', jitter=0.01, shimmer=0.05)
    r = analyze(x, viterbi=False)
    ends = frame_ends(r)
    sel = np.arange(6, r.n - 1)
    truth = np.array([np.median(fact[max(0, e - 2048):e]) for e in ends[sel]])
    e = np.abs(r.f['f0_raw'][sel] / truth - 1)
    within = float(np.mean(e < 0.01))
    ok = within >= 0.95
    report('rough vowel %d Hz (1 %% jitter): raw f0 within 1 %% of the true periods' % f0,
           '%.1f %% of frames (median err %.2f %%)' % (100 * within, 100 * np.median(e)), ok)
    assert ok


@pytest.mark.parametrize('kind', ['white', 'pink'])
def test_noise_is_unvoiced(kind, report):
    vs, reported, onsets, vad = [], 0, 0, 0
    for seed in (1, 2, 3):
        x = S.white(5.0, seed=seed) if kind == 'white' else S.pink(5.0, seed=seed)
        r = analyze(x, viterbi=False)
        late = r.times > 1.0
        vs.append(r.f['voicing'][6:])
        reported += int((r.f['f0_hz'] > 0).sum())
        onsets += int(r.f['onset'][late].sum())
        vad += int(r.f['vad'][late].sum())
    v = np.concatenate(vs)
    p95, p99 = np.percentile(v, [95, 99])
    # pink noise has rare frames up to ~0.4 (low-frequency noise looks briefly periodic in a 43 ms window);
    # they stay below the 0.5 pitch gate, so no pitch is ever reported. Criterion: 95th percentile < 0.3.
    ok = p95 < 0.3 and reported == 0 and onsets == 0 and vad == 0
    report('%s noise (3 x 5 s): voicing < 0.3 (p95), no pitch, no VAD / onsets after 1 s' % kind,
           'voicing median %.2f, p95 %.2f, p99 %.2f, max %.2f; pitch frames %d; VAD frames %d; onsets %d'
           % (np.median(v), p95, p99, v.max(), reported, vad, onsets), ok)
    assert ok


# ----------------------------------------------------------------------------------------------- onsets

def test_click_train_onsets(report):
    x, clicks = S.click_train(4, 20.0, snr_db=10.0)
    r = analyze(x, viterbi=False)
    hits, false, errs = match_events(r.onset_times(), clicks, 0.05)
    recall = hits / len(clicks)
    ok = recall >= 0.95 and false <= 2 and np.abs(errs).max() <= 0.015
    report('click train 4 Hz + noise bed, SNR 10 dB, 20 s: recall >= 0.95, false <= 1 / 10 s, timing +-15 ms',
           'recall %.3f (%d/%d), false %d, timing mean %+.1f ms, max |err| %.1f ms'
           % (recall, hits, len(clicks), false, 1000 * errs.mean(), 1000 * np.abs(errs).max()), ok)
    assert ok


@pytest.mark.parametrize('seed', [21, 22, 23])
def test_syllables_flash_once(seed, report):
    d = S.speech_bursts(seed=seed)
    r = analyze(d['x'], viterbi=False)
    hits, false, errs = match_events(r.onset_times(), d['onsets'], 0.05)
    n = len(d['onsets'])
    ok = hits / n >= 0.95 and false <= 0.05 * n and np.abs(errs).max() <= 0.025
    report('speech bursts (seed %d): one onset per syllable' % seed,
           '%d syllables: %d hit, %d extra, timing mean %+.1f ms, max |err| %.1f ms'
           % (n, hits, false, 1000 * errs.mean(), 1000 * np.abs(errs).max()), ok)
    assert ok


# ----------------------------------------------------------------------------------------------- levels

def test_level_steps_and_lufs(report):
    steps = (-50.0, -30.0, -10.0)
    sine_err, noise_mean_err, noise_sd, lufs_err = 0.0, 0.0, 0.0, 0.0
    for kind in ('sine', 'white'):
        x = np.concatenate([S.sine(1000, 2.0, rms_db=db) if kind == 'sine' else S.white(2.0, rms_db=db, seed=5)
                            for db in steps])
        r = analyze(x, viterbi=False)
        for k, db in enumerate(steps):
            sel = (r.times > 2.0 * k + 1.0) & (r.times < 2.0 * k + 2.0)
            lvl = r.f['level_db'][sel]
            if kind == 'sine':
                sine_err = max(sine_err, float(np.abs(lvl - db).max()))
                lufs_err = max(lufs_err, float(np.abs(r.f['loudness_lufs'][sel] - db).max()))
            else:
                noise_mean_err = max(noise_mean_err, abs(float(lvl.mean()) - db))
                noise_sd = max(noise_sd, float(lvl.std()))
    expected_sd = 10 * math.log10(math.e) * math.sqrt(2.0 / 960)    # 20 ms RMS of white noise: chi-square spread
    ok1 = sine_err <= 0.5 and noise_mean_err <= 0.5 and noise_sd < 1.5 * expected_sd
    ok2 = lufs_err <= 0.2
    report('level steps -50/-30/-10 dBFS: level_db +-0.5 dB (sine: every frame; white noise: step mean)',
           'sine max err %.3f dB; noise mean err %.3f dB, frame spread %.2f dB (theory %.2f)'
           % (sine_err, noise_mean_err, noise_sd, expected_sd), ok1)
    report('1 kHz sine: LUFS = dBFS RMS +-0.2 (BS.1770: full-scale sine = -3.01 LUFS)', 'max err %.3f LU'
           % lufs_err, ok2)
    assert ok1 and ok2


# ----------------------------------------------------------------------------------------------- VAD

@pytest.mark.parametrize('seed', [21, 22, 23])
def test_vad_bursts(seed, report):
    d = S.speech_bursts(seed=seed)
    r = analyze(d['x'], viterbi=False)
    mask = d['mask'][np.clip(frame_ends(r) - 1, 0, d['mask'].size - 1)]
    vad = r.f['vad'] > 0
    t = r.times
    care = np.ones(r.n, bool)                 # designed lags: 30 ms attack (+ analysis), 120 ms release
    on_delay, off_delay, toggles = [], [], []
    for t0, t1 in d['bursts']:
        care[(t >= t0) & (t < t0 + 0.06)] = False
        care[(t >= t1) & (t < t1 + 0.20)] = False
        s = (t >= t0 - 0.1) & (t < t1 + 0.4)
        toggles.append(int(np.abs(np.diff(vad[s].astype(int))).sum()))
        on = t[(t >= t0) & vad]
        on_delay.append(on[0] - t0 if on.size else np.inf)
        off = t[(t >= t1) & ~vad]
        off_delay.append(off[0] - t1 if off.size else np.inf)
    acc = float((vad == mask)[care].mean())
    raw = float((vad == mask).mean())
    ok = acc >= 0.95 and max(toggles) <= 2 and max(on_delay) <= 0.06 and max(off_delay) <= 0.2
    report('room tone + speech bursts (seed %d): VAD = burst mask >= 95 %%, <= 2 toggles / burst' % seed,
           'match %.1f %% outside attack/release windows (%.1f %% all frames); toggles max %d; '
           'on delay max %.0f ms, off delay max %.0f ms'
           % (100 * acc, 100 * raw, max(toggles), 1000 * max(on_delay), 1000 * max(off_delay)), ok)
    assert ok


def test_calibrate_and_lock(report):
    room = S.pink(3.0, rms_db=-50.0, seed=8)
    d = S.speech_bursts(seed=24, room_db=-50.0)
    an = Analyzer(SR)
    an.calibrate(3.0)
    fr = an.process(room)
    cal = an.calibrated_db
    an.set_params(noise_lock=True)
    fr2 = an.process(d['x'])
    nd = np.array([f['noise_db'] for f in fr2])
    room_level = float(np.median([f['level_db'] for f in fr[50:]]))
    ok = cal is not None and abs(cal - room_level) < 1.5 and np.ptp(nd) == 0.0 and all(f['vad'] == 0 for f in fr)
    report('Calibrate on 3 s room tone (-50 dBFS pink), then lock', 'floor %.1f dB (room median %.1f), '
           'locked range %.2f dB, VAD off while calibrating' % (cal, room_level, np.ptp(nd)), ok)
    assert ok


def test_noise_floor_adapts_to_new_noise(report):
    """Initial assumption -70 dBFS; a fan starts (pink noise, -40 dBFS): the floor must learn it and VAD must stay
    off. Reference = the fan's long-term level after the analyser's own 60 Hz high-pass (pink noise from this
    generator has about half its power below 60 Hz, which the analyser removes on purpose)."""
    fan = S.pink(8.0, rms_db=-40.0, seed=10)
    x = np.concatenate([S.white(1.0, rms_db=-75.0, seed=9), fan])
    b, a = A.highpass_coeffs(60.0, SR)
    hp = S._filt(fan, b, a)[SR:]
    ref = 10 * math.log10(float(np.mean(hp * hp)))
    r = analyze(x, viterbi=False)
    late = r.times > 7.0
    nd = float(np.median(r.f['noise_db'][late]))
    vad_late = float(r.f['vad'][late].mean())
    ok = abs(nd - ref) < 1.5 and vad_late == 0.0
    report('steady noise appears (pink, -40 dBFS): floor learns it, VAD stays off',
           'floor after 6 s %.1f dB (fan level after 60 Hz high-pass %.1f dB), VAD on %.0f %% of the last 2 s'
           % (nd, ref, 100 * vad_late), ok)
    assert ok


# ----------------------------------------------------------------------------------------------- streaming

@pytest.mark.parametrize('sr', [48000, 44100])
def test_streaming_equals_batch(sr, report):
    rng = np.random.default_rng(42)
    v1, _ = S.vowel(140, 1.2, 'a', sr=sr)
    v2, _ = S.vowel(210, 0.8, 'i', sr=sr)
    clicks, _ = S.click_train(4, 2.0, 12.0, sr=sr)
    x = np.concatenate([S.pink(0.7, sr, -55, 3), v1, S.white(0.4, sr, -50, 4), v2, clicks, S.white(0.5, sr, -60)])
    batch = analyze(x, sr=sr, viterbi=False)
    an = Analyzer(sr)
    frames, i = [], 0
    while i < x.size:
        k = int(rng.integers(64, 2049))
        frames.extend(an.process(x[i:i + k]))
        i += k
    assert len(frames) == batch.n
    worst = 0.0
    for k in A.SCALARS:
        worst = max(worst, float(np.abs(np.array([f[k] for f in frames]) - batch.f[k]).max()))
    worst = max(worst, float(np.abs(np.array([f['spec'] for f in frames]) - batch.spec).max()))
    ok = worst <= 1e-5
    report('streaming with random chunks 64-2048 = batch (sr %d), all %d features + 48 bands'
           % (sr, len(A.SCALARS)), 'max diff %.1e over %d frames' % (worst, batch.n), ok)
    assert ok


# ----------------------------------------------------------------------------------------------- batch extras

def test_batch_pauses_and_stats(report):
    d = S.speech_bursts(seed=25)
    r = analyze(d['x'])
    gaps = [(a[1], b[0]) for a, b in zip(d['bursts'][:-1], d['bursts'][1:])]
    hits, worst = 0, 0.0
    for g0, g1 in gaps:
        m = [p for p in r.pauses if abs(p[0] - g0) < 0.08 and abs(p[1] - g1) < 0.08]
        if m:
            hits += 1
            worst = max(worst, abs(m[0][0] - g0), abs(m[0][1] - g1))
    extra = len(r.pauses) - hits
    speak = sum(t1 - t0 for t0, t1 in d['bursts'])
    true_rate = len(d['onsets']) / speak
    rate_err = abs(r.stats['rate'] / true_rate - 1)
    ok = hits == len(gaps) and extra == 0 and abs(r.start_s - d['bursts'][0][0]) < 0.1 and rate_err < 0.2
    report('batch: exact pauses between bursts, trim, syllable rate',
           'pauses %d/%d (extra %d, edge err max %.0f ms), start %.2f s (true %.2f), rate %.2f syl/s (true %.2f)'
           % (hits, len(gaps), extra, 1000 * worst, r.start_s, d['bursts'][0][0], r.stats['rate'], true_rate), ok)
    assert ok


def test_viterbi_in_noise(report):
    """Noisy vowel (white noise 10 dB below): the two-pass Viterbi path must not be worse than streaming."""
    f0 = 120.0
    x, _ = S.vowel(f0, 3.0, 'o', jitter=0.005, shimmer=0.03)
    x = x + S.white(3.0, rms_db=-30.0, seed=12)
    r = analyze(x)
    sel = np.arange(6, r.n - 1)
    gross = lambda f: int(np.sum((f[sel] > 0) & (np.abs(np.log2(np.maximum(f[sel], 1e-9) / f0)) > 0.1)))
    cover = lambda f: float(np.mean(f[sel] > 0))
    g_s, g_v = gross(r.f['f0_hz']), gross(r.f0_viterbi)
    ok = g_v <= g_s and cover(r.f0_viterbi) >= 0.95 and g_v == 0
    report('vowel 120 Hz + white noise at -10 dB: Viterbi path', 'gross errors Viterbi %d / streaming %d, '
           'voiced coverage %.0f %% / %.0f %%' % (g_v, g_s, 100 * cover(r.f0_viterbi), 100 * cover(r.f['f0_hz'])), ok)
    assert ok


def test_against_librosa_pyin(report):
    librosa = pytest.importorskip('librosa')
    rows, worst = [], 0.0
    for f0, vn in ((90, 'a'), (220, 'i'), (150, 'u')):
        x, _ = S.vowel(f0, 2.0, vn, jitter=0.005, shimmer=0.03)
        r = analyze(x)
        lf, lv, _ = librosa.pyin(x, fmin=60, fmax=900, sr=SR, frame_length=2048, hop_length=HOP, center=False)
        n = min(lf.size, r.n)
        ours = r.f0_viterbi[:n]
        ok_frames = (ours > 0) & lv[:n] & np.isfinite(lf[:n])
        cents = np.abs(1200 * np.log2(ours[ok_frames] / lf[:n][ok_frames]))
        med = float(np.median(cents))
        worst = max(worst, med)
        rows.append('%d Hz /%s/ %.1f' % (f0, vn, med))
    ok = worst < 20
    report('cross-check vs librosa.pyin on synthetic vowels: median cent error < 20',
           'median |cents|: ' + ', '.join(rows), ok)
    assert ok


# ----------------------------------------------------------------------------------------------- misc

def test_one_euro(report):
    """Steady value: jitter is smoothed like a 2 Hz low-pass. Fast movement: the beta term opens the cutoff, so a step
    settles much faster than with that fixed low-pass (the reason to use One Euro)."""
    rng = np.random.default_rng(3)
    f = OneEuro(100, min_cutoff=2.0, beta=0.5)
    noisy = 0.5 + 0.02 * rng.standard_normal(2000)
    out = np.array([float(f(v)) for v in noisy])
    ratio = float(np.std(noisy[500:]) / np.std(out[500:]))
    f2 = OneEuro(100, min_cutoff=2.0, beta=0.5)
    step = np.array([float(f2(v)) for v in np.r_[np.zeros(100), np.ones(200)]])
    t90 = int(np.argmax(step[100:] >= 0.9))
    a = 1.0 / (1.0 + 100 / (2 * math.pi * 2.0))
    t90_fixed = math.ceil(math.log(0.1) / math.log(1 - a))
    ok = ratio > 3.5 and t90 <= 0.5 * t90_fixed
    report('One Euro (2 Hz, beta 0.5): smooths a steady value, follows a step fast',
           'noise std / %.1f; step reaches 90 %% in %d ms (fixed 2 Hz low-pass: %d ms)'
           % (ratio, 10 * t90, 10 * t90_fixed), ok)
    assert ok


def test_params_are_checked():
    with pytest.raises(KeyError):
        Analyzer(SR, not_a_param=1)
    an = Analyzer(SR)
    an.set_params(f0_min=80.0, hp_hz=0.0, smooth=0.0)
    an.process(S.sine(220, 0.3))
    assert an._yin.tau_max == math.ceil(SR / 80.0) + 1


def test_realtime_factor(report):
    x, _ = S.vowel(150, 10.0, 'a')
    an = Analyzer(SR)
    t = time.perf_counter()
    for i in range(0, x.size, 800):                  # like TD at 60 fps
        an.process(x[i:i + 800])
    dt = time.perf_counter() - t
    rtf = dt / 10.0
    report('CPU: 10 s of audio fed in 800-sample chunks (60 fps)', '%.2f s -> %.1f %% of one core' % (dt, 100 * rtf),
           rtf < 0.3)
    assert rtf < 0.3
