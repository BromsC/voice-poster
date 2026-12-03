"""A small fake of the TouchDesigner Python API, enough to run td/build_voice_poster.py and drive the callbacks.

It checks the glue logic (network built, custom parameters, expressions evaluate, callbacks cook, audio flows,
pulses work, failures don't leave a half-built container). It cannot prove that the real TD parameter names are
right: those are checked inside TD by the build script itself (it reports unknown names with the closest real ones).
"""

import math
import types

import numpy as np

FPS = 60


class ParMode:
    CONSTANT = 'CONSTANT'
    EXPRESSION = 'EXPRESSION'
    EXPORT = 'EXPORT'
    BIND = 'BIND'


class AbsTime:
    def __init__(self):
        self.frame = 1

    @property
    def seconds(self):
        return (self.frame - 1) / FPS


# Built-in parameters per operator type (our best knowledge of TD 2025; strict=True makes others missing).
BUILTIN = {
    'containerCOMP': {'top': '', 'w': 100, 'h': 100},
    'audiodeviceinCHOP': {'active': 1, 'bufferlength': 0.1, 'device': ('default', ['default', 'mic2']),
                          'driver': ('default', ['default', 'asio'])},
    'audiofileinCHOP': {'file': '', 'play': 1, 'playmode': ('locked', ['locked', 'sequential', 'specify']),
                        'cuepulse': None, 'cue': 0},
    'audiooscillatorCHOP': {'wavetype': ('sine', ['sine', 'triangle', 'square', 'ramp', 'pulse']),
                            'frequency': 440.0, 'amp': 1.0, 'rate': 44100},
    'switchCHOP': {'index': 0},
    'audiodeviceoutCHOP': {'active': 1, 'volume': 1.0},
    'scriptCHOP': {'callbacks': ''},
    'scriptTOP': {'callbacks': ''},
    'nullCHOP': {},
    'textDAT': {},
    'executeDAT': {'framestart': 0, 'frameend': 0, 'active': 1},
    'parameterexecuteDAT': {'op': '', 'pars': '', 'onpulse': 0, 'valuechange': 1, 'active': 1},
}


class Par:
    def __init__(self, owner, name, val=0, menu=None):
        self.owner = owner
        self.name = name
        self.val = val
        self.expr = ''
        self.mode = ParMode.CONSTANT
        self.menuNames = list(menu or [])
        self.menuLabels = list(menu or [])
        self.default = val
        self.normMin, self.normMax = 0.0, 1.0
        self.label = name
        self.pulses = 0

    def eval(self):
        if self.mode == ParMode.EXPRESSION:
            g = self.owner.td_globals()
            return eval(self.expr, g)
        return self.val

    @property
    def menuIndex(self):
        return self.menuNames.index(self.eval())

    def pulse(self):
        self.pulses += 1

    def __setattr__(self, k, v):
        if k == 'val' and getattr(self, 'menuNames', None) and v not in self.menuNames:
            raise ValueError('%r is not in menu %s' % (v, self.menuNames))
        object.__setattr__(self, k, v)


class Pars:
    def __init__(self, owner):
        object.__setattr__(self, '_owner', owner)
        object.__setattr__(self, '_p', {})

    def _add(self, name, val=0, menu=None):
        p = Par(self._owner, name, val, menu)
        self._p[name] = p
        return p

    def __getattr__(self, name):
        if name.startswith('_'):
            raise AttributeError(name)
        return self._p.get(name)            # TD returns None for an unknown parameter name

    def __setattr__(self, name, value):
        p = self._p.get(name)
        if p is None:
            raise AttributeError('no parameter %s' % name)
        p.val = value


class Page:
    def __init__(self, owner, name):
        self.owner = owner
        self.name = name

    def _append(self, name, val, label=None):
        if not (name[:1].isupper() and name[1:].islower() or name[1:].isdigit() or len(name) == 1):
            if not (name[0].isupper() and all(c.islower() or c.isdigit() for c in name[1:])):
                raise ValueError('bad custom parameter name %s' % name)
        p = self.owner.par._add(name, val)
        p.label = label or name
        return [p]

    def appendFloat(self, name, label=None):
        return self._append(name, 0.0, label)

    def appendMenu(self, name, label=None):
        p = self._append(name, '', label)[0]
        object.__setattr__(p, 'menuNames', [])
        return [p]

    def appendToggle(self, name, label=None):
        return self._append(name, False, label)

    def appendPulse(self, name, label=None):
        return self._append(name, None, label)

    def appendFile(self, name, label=None):
        return self._append(name, '', label)


class Connector:
    def __init__(self, owner):
        self.owner = owner

    def connect(self, target):
        target.inputs.append(self.owner)


class Chan:
    def __init__(self, name, n):
        self.name = name
        self.vals = [0.0] * n

    def __setitem__(self, i, v):
        self.vals[i] = float(v)

    def __getitem__(self, i):
        return self.vals[i]


class OP:
    def __init__(self, env, typ, name, parent, strict=False):
        self.env = env
        self.type = typ
        self.name = name
        self._parent = parent
        self.children = {}
        self.par = Pars(self)
        self.inputs = []
        self.outputConnectors = [Connector(self)]
        self.nodeX = self.nodeY = 0
        self.text = ''
        self._module = None
        self._module_text = None
        self.cook_count = 0
        self.image = None
        self.chans_ = []
        self.numSamples = 1
        for k, v in BUILTIN.get(typ, {}).items():
            if strict and k in env.missing.get(typ, ()):
                continue
            if isinstance(v, tuple):
                self.par._add(k, v[0], v[1])
            else:
                self.par._add(k, v)

    # -- tree
    @property
    def path(self):
        return '/' + self.name if self._parent is None or self._parent._parent is None and self._parent.name == '' \
            else self._parent.path.rstrip('/') + '/' + self.name

    def parent(self, n=1):
        p = self
        for _ in range(n):
            p = p._parent
        return p

    def create(self, typ, name):
        tname = typ.__name__
        if self.env.fail_create == tname:
            raise RuntimeError('fake: cannot create %s' % tname)
        while name in self.children:
            name = name + '1'
        o = OP(self.env, tname, name, self, self.env.strict)
        self.children[name] = o
        if tname in ('scriptCHOP', 'scriptTOP') and self.env.auto_callbacks:
            cb = OP(self.env, 'textDAT', name + '_callbacks', self)
            cb.text = '# default callbacks\n'
            self.children[cb.name] = cb
        return o

    def op(self, path):
        if path is None:
            return None
        if path.startswith('/'):
            node = self.env.root
            parts = [x for x in path.split('/') if x]
        else:
            node = self
            parts = [x for x in path.split('/') if x]
        for x in parts:
            if x == '..':
                node = node._parent
            elif x == '.':
                pass
            else:
                node = node.children.get(x)
            if node is None:
                return None
        return node

    def destroy(self):
        if self._parent is not None:
            self._parent.children.pop(self.name, None)

    def pars(self):
        return list(self.par._p.values())

    def appendCustomPage(self, name):
        return Page(self, name)

    def errors(self, recurse=False):
        return ''

    def warnings(self, recurse=False):
        return ''

    def __eq__(self, other):
        return self is other

    __hash__ = object.__hash__

    # -- python
    def td_globals(self, me=None):
        me = me or self
        base = me._parent if me._parent is not None else me
        g = {'op': base.op, 'me': me, 'parent': (lambda n=1: me.parent(n)), 'absTime': self.env.absTime,
             'ParMode': ParMode, 'run': self.env.run, 'math': math}
        g.update(self.env.types)
        return g

    @property
    def module(self):
        if self._module is None or self._module_text != self.text:
            m = types.ModuleType(self.name)
            m.__dict__.update(self.td_globals(self))
            exec(compile(self.text, self.path, 'exec'), m.__dict__)
            self._module, self._module_text = m, self.text
        return self._module

    # -- CHOP / TOP behaviour
    def cook(self, force=False, recurse=False):
        self.cook_count += 1
        if self.type in ('scriptCHOP', 'scriptTOP'):
            cb = self.op(self.par.callbacks.eval()) if self.par.callbacks else None
            if cb is not None:
                cb.module.onCook(self)

    # script CHOP
    def clear(self):
        self.chans_ = []

    def appendChan(self, name):
        c = Chan(name, self.numSamples)
        self.chans_.append(c)
        return c

    def __getitem__(self, name):
        for c in self.chans_:
            if c.name == name:
                return c
        raise KeyError(name)

    @property
    def numChans(self):
        if self.type == 'scriptCHOP':
            return len(self.chans_)
        a = self.audio()
        return 0 if a is None else a[0].shape[0]

    # script TOP
    def copyNumpyArray(self, arr):
        assert arr.ndim == 3 and arr.shape[2] == 4 and arr.flags['C_CONTIGUOUS']
        self.image = arr

    # audio sources: (array (chans, n), rate) for the current frame
    def audio(self):
        return self.env.audio_for(self)

    def numpyArray(self):
        return self.audio()[0].astype(np.float32)

    @property
    def rate(self):
        return self.audio()[1]

    @property
    def isTimeSlice(self):
        return True

    @property
    def numSamplesIn(self):
        return self.audio()[0].shape[1]


def _numsamples_get(self):
    if self.type == 'scriptCHOP':
        return self.__dict__.get('_ns', 1)
    a = self.audio()
    return 0 if a is None else a[0].shape[1]


def _numsamples_set(self, v):
    self.__dict__['_ns'] = v


OP.numSamples = property(_numsamples_get, _numsamples_set)


class Env:
    """One fake TouchDesigner session. Feed audio with env.mic = callable(frame) -> (array (chans, n), rate)."""

    def __init__(self, strict=False, missing=None, auto_callbacks=False, fail_create=None):
        self.strict = strict
        self.missing = missing or {}
        self.auto_callbacks = auto_callbacks
        self.fail_create = fail_create
        self.absTime = AbsTime()
        self.ran = []
        names = set(BUILTIN) | {'textDAT'}
        self.types = {n: type(n, (), {}) for n in names}
        self.root = OP(self, 'root', '', None)
        self.project = OP(self, 'containerCOMP', 'project1', self.root)
        self.root.children['project1'] = self.project
        self.mic = None
        self.file = None
        self._phase = {}
        self._cache = {}

    def run(self, script, delayFrames=0, **kw):
        self.ran.append((script, delayFrames))

    def exec_script(self, text, name='build_voice_poster'):
        dat = OP(self, 'textDAT', name, self.project)
        self.project.children[name] = dat
        dat.text = text
        g = dat.td_globals(dat)
        g['__name__'] = '__main__'
        exec(compile(text, name, 'exec'), g)
        return g

    def step(self):
        """Advance one TD frame: frame_exec.onFrameStart (cooks analyzer + debug view)."""
        self.absTime.frame += 1
        self._cache = {}
        fx = self.root.op('/project1/voice_poster/frame_exec')
        fx.module.onFrameStart(self.absTime.frame)

    def audio_for(self, o):
        key = (o.path, self.absTime.frame)
        if key in self._cache:
            return self._cache[key]
        res = None
        if o.type == 'switchCHOP':
            idx = int(o.par.index.eval())
            src = o.inputs[min(idx, len(o.inputs) - 1)]
            res = src.audio()
        elif o.type == 'audiodeviceinCHOP':
            res = self.mic(self.absTime.frame) if self.mic and o.par.active.eval() else (np.zeros((1, 800)), 48000)
        elif o.type == 'audiofileinCHOP':
            res = self.file(self.absTime.frame) if self.file else (np.zeros((2, 800)), 48000)
        elif o.type == 'audiooscillatorCHOP':
            rate = int(o.par.rate.eval())
            n = rate // FPS
            f = float(o.par.frequency.eval())
            amp = float(o.par.amp.eval())
            ph0 = self._phase.get(o.path, 0.0)
            ph = ph0 + 2 * math.pi * f * np.arange(1, n + 1) / rate
            self._phase[o.path] = float(ph[-1] % (2 * math.pi))
            wt = o.par.wavetype.eval()
            if wt == 'ramp':
                x = amp * (2.0 * ((ph / (2 * math.pi)) % 1.0) - 1.0)
            else:
                x = amp * np.sin(ph)
            res = (x[None, :], rate)
        self._cache[key] = res
        return res


def chunker(signal, rate, channels=1):
    """Feed a 1-D signal as TD would: rate / 60 new samples per frame."""
    n = rate // FPS
    state = {'i': 0}

    def get(frame):
        i = state['i']
        x = signal[i:i + n]
        state['i'] = i + n
        if x.size < n:
            x = np.concatenate([x, np.zeros(n - x.size)])
        return np.vstack([x] * channels), rate
    return get
