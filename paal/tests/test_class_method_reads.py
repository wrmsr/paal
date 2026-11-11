"""
Method reads on a class receiver (docs/54): `Cls.cm(x)` with a classmethod pushes (its function, Cls), `Cls.sm(x)`
with a staticmethod and `Cls.fn(x)` with a plain function push (the function, NULL) - no bound method, no lookup -
guarded by the class's identity and version. Rebinding the attribute moves the version: the generic path answers.
"""
import dis

from .. import _rt
from .. import diag
from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session
from ..testing import wait_jit_idle


_SRC = """
class Codec:
    @classmethod
    def decode(cls, o):
        try:
            return (cls.__name__, o)
        except Exception:
            raise

    @staticmethod
    def scale(x):
        try:
            return x * 2
        except Exception:
            raise

    def plain(x):  # noqa: N805  (a plain function stored on the class, called off it)
        try:
            return x + 1
        except Exception:
            raise

def use(o):
    return Codec.decode(o), Codec.scale(o), Codec.plain(o)
"""


def _generic_reads(code, offsets) -> int:  # noqa: ANN001
    return sum(m[5] for m in diag.attr_misses() if m[0] == code.co_qualname and m[3] in offsets)


def test_class_receiver_method_reads_are_cached() -> None:
    ns: dict = {}
    exec(compile(_SRC, '<class-methods>', 'exec'), ns)  # noqa: S102
    use, codec = ns['use'], ns['Codec']
    sites = [i.offset for i in dis.get_instructions(use) if i.opname == 'LOAD_ATTR' and i.argval != '__name__']
    assert len(sites) == 3
    with jit_session(threshold=1, specialize=True):
        for f in (codec.decode, codec.scale, codec.plain):
            drive_to_optimized(f, 7)
        md = drive_to_optimized(use, 7)
        for _ in range(8):
            if set(md.get('method_cache') or {}) >= set(sites):
                break
            for _ in range(100):
                use(7)
            wait_jit_idle()
            md = dict(get_compiled_metadata(use) or {})
        assert set(md.get('method_cache') or {}) >= set(sites), md
        assert md.get('known_calls'), md  # the calls behind them: the functions the feedback named
        assert use(7) == (('Codec', 7), 14, 8)
        _rt.set_diagnostics(attr_misses=True)
        _rt.get_attr_misses(True)
        base = get_code_state(use)['deopts']
        for _ in range(200):
            assert use(7) == (('Codec', 7), 14, 8)
        assert _generic_reads(use.__code__, set(sites)) == 0
        _rt.set_diagnostics(attr_misses=False)
        assert get_code_state(use)['deopts'] == base
        # the classmethod rebound: the class's version moves, the generic path answers the new one
        codec.decode = classmethod(lambda cls, o: ('other', o))
        assert use(7) == (('other', 7), 14, 8)
        codec.scale = staticmethod(lambda x: x * 3)
        assert use(7) == (('other', 7), 21, 8)


_SRC_MORE = """
import abc

class Messages:
    class Error:
        def __init__(self, v):
            self.v = v

class Frozen:
    def __init__(self, x):
        object.__setattr__(self, 'x', x)

class Meta(abc.ABCMeta):
    pass

class Abstract(metaclass=abc.ABCMeta):
    @classmethod
    def make(cls, o):
        try:
            return (cls.__name__, o)
        except Exception:
            raise

class Odd(metaclass=Meta):
    @classmethod
    def make(cls, o):
        try:
            return (cls.__name__, o)
        except Exception:
            raise

def nested(v):
    return Messages.Error(v).v

def frozen(x):
    return Frozen(x).x

def abstract(o):
    return Abstract.make(o)

def odd(o):
    return Odd.make(o)
"""


def _cached(fn, sites, *args):  # noqa: ANN001, ANN002, ANN202
    md = drive_to_optimized(fn, *args)
    for _ in range(8):
        if set(md.get('method_cache') or {}) >= set(sites):
            break
        for _ in range(100):
            fn(*args)
        wait_jit_idle()
        md = dict(get_compiled_metadata(fn) or {})
    return md


def _loads(fn, name):  # noqa: ANN001, ANN202
    return [i.offset for i in dis.get_instructions(fn) if i.opname == 'LOAD_ATTR' and i.argval == name]


def test_what_a_class_hands_back_as_it_stands() -> None:
    # docs/55: a nested class and a slot wrapper read off a class in the method form are pushed with NULL - guarded
    # by the class's identity and version - where the generic class lookup ran
    ns: dict = {}
    exec(compile(_SRC_MORE, '<class-values>', 'exec'), ns)  # noqa: S102
    nested, frozen = ns['nested'], ns['frozen']
    init = ns['Frozen'].__init__
    with jit_session(threshold=1, specialize=True):
        md = _cached(nested, _loads(nested, 'Error'), 3)
        assert set(md.get('method_cache') or {}) >= set(_loads(nested, 'Error')), md
        drive_to_optimized(frozen, 3)
        imd = _cached(init, _loads(init, '__setattr__'), ns['Frozen'](1), 2)
        assert set(imd.get('method_cache') or {}) >= set(_loads(init, '__setattr__')), imd
        _rt.set_diagnostics(attr_misses=True)
        _rt.get_attr_misses(True)
        for i in range(200):
            assert nested(i) == i
            assert frozen(i) == i
        assert _generic_reads(nested.__code__, set(_loads(nested, 'Error'))) == 0
        assert _generic_reads(init.__code__, set(_loads(init, '__setattr__'))) == 0
        _rt.set_diagnostics(attr_misses=False)
        # the nested class replaced: the outer class's version moves, the generic path answers the new one

        class Other:
            def __init__(self, v) -> None:  # noqa: ANN001
                self.v = ('other', v)

        ns['Messages'].Error = Other
        assert nested(5) == ('other', 5)


def test_a_class_with_another_metaclass() -> None:
    # docs/55: CPython's LOAD_ATTR_CLASS_WITH_METACLASS_CHECK - the metaclass has nothing of the name and is guarded
    # by its version too; a metaclass attribute of the name appearing later wins, as the class lookup has it
    ns: dict = {}
    exec(compile(_SRC_MORE, '<class-meta>', 'exec'), ns)  # noqa: S102
    abstract, odd = ns['abstract'], ns['odd']
    with jit_session(threshold=1, specialize=True):
        drive_to_optimized(ns['Abstract'].make, 1)
        drive_to_optimized(ns['Odd'].make, 1)
        md = _cached(abstract, _loads(abstract, 'make'), 1)
        omd = _cached(odd, _loads(odd, 'make'), 1)
        assert set(md.get('method_cache') or {}) >= set(_loads(abstract, 'make')), md
        assert set(omd.get('method_cache') or {}) >= set(_loads(odd, 'make')), omd
        for i in range(200):
            assert abstract(i) == ('Abstract', i)
            assert odd(i) == ('Odd', i)
        # a data descriptor of the name on the metaclass now wins over the class's own classmethod
        ns['Meta'].make = property(lambda cls: lambda o: ('meta', o))
        assert odd(4) == ('meta', 4)
        assert abstract(4) == ('Abstract', 4)  # (another metaclass: untouched)
        del ns['Meta'].make
        assert odd(4) == ('Odd', 4)
