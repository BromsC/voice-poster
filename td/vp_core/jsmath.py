"""JavaScript-compatible maths used by the web tool (docs/index.html), ported bit for bit.

The posters must come out the same as in the browser for the same voice, settings and Variation, so the random
numbers (mulberry32), hashes (hashStr, hash1, vnoise), smoothing, percentiles and rounding follow the JS exactly.

mulberry32 is a counter-based generator: call number k returns hash(seed + k * 0x6D2B79F5). So a run of n calls can
be computed at once with numpy (`Mulberry32.take(n)`), which is how the grain loops are vectorised without changing
the order of the random numbers.
"""

import math
from decimal import ROUND_HALF_UP, Decimal

import numpy as np

M32 = 0xFFFFFFFF
_INC = 0x6D2B79F5
TWO32 = 4294967296.0
AR = math.sqrt(2.0)                    # poster aspect (A-series): height = width * sqrt(2)
ALPHA = (0.22, 0.36, 0.5, 0.66, 0.82, 1.0)


def imul(a, b):
    return (a * b) & M32


def _mix(a):
    """mulberry32 output for counter value(s) a (python int or uint64 array), as uint32 value(s)."""
    if isinstance(a, np.ndarray):
        t = ((a ^ (a >> np.uint64(15))) * (a | np.uint64(1))) & np.uint64(M32)
        t = (((t + (((t ^ (t >> np.uint64(7))) * (t | np.uint64(61))) & np.uint64(M32))) & np.uint64(M32)) ^ t)
        return (t ^ (t >> np.uint64(14))) & np.uint64(M32)
    t = ((a ^ (a >> 15)) * (a | 1)) & M32
    t = ((t + (((t ^ (t >> 7)) * (t | 61)) & M32)) & M32) ^ t
    return (t ^ (t >> 14)) & M32


class Mulberry32:
    """rng = Mulberry32(seed); rng() -> float in [0, 1), identical to the JS mulberry32(seed)."""

    __slots__ = ('a',)

    def __init__(self, seed):
        self.a = int(seed) & M32

    def __call__(self):
        a = (self.a + _INC) & M32
        self.a = a
        t = ((a ^ (a >> 15)) * (a | 1)) & M32
        t = ((t + (((t ^ (t >> 7)) * (t | 61)) & M32)) & M32) ^ t
        return ((t ^ (t >> 14)) & M32) / TWO32

    def take(self, n):
        """The next n values as a float64 array (same as n calls)."""
        n = int(n)
        if n <= 0:
            return np.zeros(0)
        k = np.arange(1, n + 1, dtype=np.uint64)
        a = (np.uint64(self.a) + np.uint64(_INC) * k) & np.uint64(M32)
        self.a = (self.a + _INC * n) & M32
        return _mix(a).astype(np.float64) / TWO32

    def peek_at(self, k):
        """Value of call number k (1 = next call) without advancing; k may be an array."""
        if isinstance(k, np.ndarray):
            a = (np.uint64(self.a) + np.uint64(_INC) * k.astype(np.uint64)) & np.uint64(M32)
            return _mix(a).astype(np.float64) / TWO32
        return _mix((self.a + _INC * int(k)) & M32) / TWO32

    def skip(self, n):
        self.a = (self.a + _INC * int(n)) & M32


def hash_str(s):
    """FNV-1a over UTF-16 code units (JS hashStr)."""
    h = 2166136261
    b = s.encode('utf-16-le')
    for i in range(0, len(b), 2):
        h ^= b[i] | (b[i + 1] << 8)
        h = (h * 16777619) & M32
    return h


def hash1(n):
    s = np.sin(n * 127.1 + 311.7) * 43758.5453 if isinstance(n, np.ndarray) else math.sin(n * 127.1 + 311.7) * 43758.5453
    return s - np.floor(s) if isinstance(s, np.ndarray) else s - math.floor(s)


def vnoise(x, seed):
    o = (seed % 997) * 13.37
    if isinstance(x, np.ndarray):
        i = np.floor(x)
        f = x - i
        u = f * f * (3 - 2 * f)
        return hash1(i + o) * (1 - u) + hash1(i + 1 + o) * u
    i = math.floor(x)
    f = x - i
    u = f * f * (3 - 2 * f)
    return hash1(i + o) * (1 - u) + hash1(i + 1 + o) * u


def smooth(arr, r):
    """JS smooth(arr, r): box average over +-r (fewer at the ends), summed in the same order, stored as float32."""
    a = np.asarray(arr, dtype=np.float64)
    n = a.size
    s = np.zeros(n)
    c = np.zeros(n)
    idx = np.arange(n)
    for k in range(-r, r + 1):
        j = idx + k
        m = (j >= 0) & (j < n)
        s[m] += a[j[m]]
        c[m] += 1
    return (s / np.maximum(c, 1)).astype(np.float32)


def percentile(arr, p):
    a = np.sort(np.asarray(arr, dtype=np.float64).ravel(), kind='stable')
    if not a.size:
        return 0.0
    return float(a[int(math.floor(min(1.0, max(0.0, p)) * (a.size - 1)))])


def clamp(v, a, b):
    return min(b, max(a, v))


def ang_diff(a, b):
    return math.atan2(math.sin(a - b), math.cos(a - b))


def js_round(x):
    """Math.round: nearest integer, ties toward +infinity."""
    f = math.floor(x)
    return int(f + 1 if x - f >= 0.5 else f)


def js_round_arr(x):
    f = np.floor(x)
    return (f + (x - f >= 0.5)).astype(np.int64)


def to_fixed(x, d):
    """Number.prototype.toFixed(d) (round half up on the exact binary value)."""
    q = Decimal(1).scaleb(-d)
    return str(Decimal(float(x)).quantize(q, rounding=ROUND_HALF_UP))


def frac(x):
    """JS `x % 1` for x >= 0."""
    return math.fmod(x, 1.0)


def js_hypot(*vals):
    """Math.hypot(a, b, ...) as V8 computes it: scale by the largest, Kahan-compensated sum of squares.
    Works on python floats or numpy arrays (elementwise)."""
    arr = isinstance(vals[0], np.ndarray) or any(isinstance(v, np.ndarray) for v in vals)
    if not arr:
        ab = [abs(v) for v in vals]
        m = max(ab)
        if m == 0 or m == math.inf:
            return m
        s = comp = 0.0
        for a in ab:
            n = a / m
            summand = n * n - comp
            pre = s + summand
            comp = (pre - s) - summand
            s = pre
        return math.sqrt(s) * m
    ab = [np.abs(np.asarray(v, dtype=np.float64)) for v in vals]
    m = ab[0]
    for a in ab[1:]:
        m = np.maximum(m, a)
    safe = np.where(m > 0, m, 1.0)
    s = np.zeros_like(safe)
    comp = np.zeros_like(safe)
    for a in ab:
        n = a / safe
        summand = n * n - comp
        pre = s + summand
        comp = (pre - s) - summand
        s = pre
    return np.where(m > 0, np.sqrt(s) * m, 0.0)


def f32(x):
    """Math.fround / storing into a Float32Array (as a float64 array or python float)."""
    if isinstance(x, np.ndarray):
        return x.astype(np.float32).astype(np.float64)
    return float(np.float32(x))


def js_sign(x):
    return np.sign(x)
