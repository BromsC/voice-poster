"""WAV / AIFF reading and WAV writing with numpy only (no `td` imports, no external libraries).

read_audio(path) -> (samples float64 (channels, n) in -1..1, sample rate). PCM 8/16/24/32-bit and float32/64 WAV
(incl. WAVE_FORMAT_EXTENSIBLE), PCM AIFF and AIFF-C 'NONE'/'sowt'/'fl32'. MP3 / M4A / WebM need a decoder Python
doesn't have: record them through TouchDesigner instead (see PORT_STATUS.md).
"""

import math
import struct

import numpy as np


class AudioError(Exception):
    pass


def read_audio(path):
    with open(path, 'rb') as fh:
        data = fh.read()
    if data[:4] == b'RIFF' and data[8:12] == b'WAVE':
        return _read_wav(data)
    if data[:4] == b'FORM' and data[8:12] in (b'AIFF', b'AIFC'):
        return _read_aiff(data)
    raise AudioError('%s: not a WAV or AIFF file (MP3 / M4A / WebM cannot be read here)' % path)


def _pcm(raw, bits, ch, big=False, fmt=1):
    if fmt == 3:
        dt = np.dtype('>f%d' % (bits // 8)) if big else np.dtype('<f%d' % (bits // 8))
        x = np.frombuffer(raw[:len(raw) // dt.itemsize * dt.itemsize], dt).astype(np.float64)
    elif bits == 8:
        x = np.frombuffer(raw, np.uint8).astype(np.float64)
        x = (x - 128) / 128 if not big else np.frombuffer(raw, np.int8).astype(np.float64) / 128
    elif bits == 16:
        x = np.frombuffer(raw[:len(raw) // 2 * 2], '>i2' if big else '<i2').astype(np.float64) / 32768
    elif bits == 24:
        b = np.frombuffer(raw[:len(raw) // 3 * 3], np.uint8).reshape(-1, 3).astype(np.int32)
        v = (b[:, 0] << 16 | b[:, 1] << 8 | b[:, 2]) if big else (b[:, 2] << 16 | b[:, 1] << 8 | b[:, 0])
        v = np.where(v >= 1 << 23, v - (1 << 24), v)
        x = v.astype(np.float64) / (1 << 23)
    elif bits == 32:
        x = np.frombuffer(raw[:len(raw) // 4 * 4], '>i4' if big else '<i4').astype(np.float64) / 2147483648.0
    else:
        raise AudioError('unsupported sample size %d bits' % bits)
    n = x.size // ch
    return x[:n * ch].reshape(n, ch).T.copy()


def _read_wav(data):
    pos, fmt, bits, ch, sr, raw = 12, None, 16, 1, 44100, None
    while pos + 8 <= len(data):
        tag, n = data[pos:pos + 4], struct.unpack('<I', data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + n]
        if tag == b'fmt ':
            fmt, ch, sr = struct.unpack('<HHI', body[:8])
            bits = struct.unpack('<H', body[14:16])[0]
            if fmt == 0xFFFE and len(body) >= 26:
                fmt = struct.unpack('<H', body[24:26])[0]
        elif tag == b'data':
            raw = body
        pos += 8 + n + (n & 1)
    if fmt is None or raw is None:
        raise AudioError('WAV without fmt / data chunk')
    if fmt not in (1, 3):
        raise AudioError('WAV format %d is compressed; save it as PCM WAV' % fmt)
    return _pcm(raw, bits, ch, False, fmt), float(sr)


def _ext80(b):
    exp = ((b[0] & 0x7F) << 8) | b[1]
    mant = int.from_bytes(b[2:10], 'big')
    if exp == 0 and mant == 0:
        return 0.0
    return mant * 2.0 ** (exp - 16383 - 63)


def _read_aiff(data):
    aifc = data[8:12] == b'AIFC'
    pos, ch, bits, sr, raw, comp = 12, 1, 16, 44100.0, None, b'NONE'
    while pos + 8 <= len(data):
        tag, n = data[pos:pos + 4], struct.unpack('>I', data[pos + 4:pos + 8])[0]
        body = data[pos + 8:pos + 8 + n]
        if tag == b'COMM':
            ch, _, bits = struct.unpack('>HIH', body[:8])
            sr = _ext80(body[8:18])
            if aifc and len(body) >= 22:
                comp = body[18:22]
        elif tag == b'SSND':
            off = struct.unpack('>I', body[:4])[0]
            raw = body[8 + off:]
        pos += 8 + n + (n & 1)
    if raw is None:
        raise AudioError('AIFF without sound data')
    if comp in (b'NONE', b'twos'):
        return _pcm(raw, bits, ch, True), sr
    if comp == b'sowt':
        return _pcm(raw, bits, ch, False), sr
    if comp in (b'fl32', b'FL32'):
        return _pcm(raw, 32, ch, True, 3), sr
    if comp in (b'fl64', b'FL64'):
        return _pcm(raw, 64, ch, True, 3), sr
    raise AudioError('AIFF-C compression %r is not supported' % comp)


def write_wav(path, x, sr, float32=False):
    """Mono or (channels, n) float audio -> 16-bit PCM WAV (as the web's Save audio), or 32-bit float WAV (exact)."""
    x = np.asarray(x, np.float64)
    if x.ndim == 1:
        x = x[None, :]
    ch, n = x.shape
    sr = int(round(sr))
    if float32:
        data = x.astype('<f4').T.ravel()
        fmt, bits = 3, 32
    else:
        data = (np.clip(x, -1, 1) * 32767).astype('<i2').T.ravel()
        fmt, bits = 1, 16
    nb = bits // 8
    hdr = b'RIFF' + struct.pack('<I', 36 + data.nbytes) + b'WAVE' + b'fmt ' + \
        struct.pack('<IHHIIHH', 16, fmt, ch, sr, sr * ch * nb, ch * nb, bits) + b'data' + struct.pack('<I', data.nbytes)
    with open(path, 'wb') as fh:
        fh.write(hdr)
        fh.write(data.tobytes())


def duration(x, sr):
    return np.asarray(x).shape[-1] / float(sr) if sr else 0.0


def db(x):
    return 20 * math.log10(max(1e-9, float(np.sqrt(np.mean(np.square(x))))))
