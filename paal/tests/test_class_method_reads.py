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
