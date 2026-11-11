"""
A store over a plain class attribute (docs/54): `self._state = s` where the class has `_state = NEW` as a default.
Nothing on the class intercepts the store - a plain value, or a non-data descriptor, has no __set__ - so it is the
instance-value store CPython's STORE_ATTR_INSTANCE_VALUE makes, pinned by the type's version. The default stays the
class's; a data descriptor arriving later moves the version and runs.
"""
import dis

from .. import _rt
from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import drive_to_optimized
from ..testing import jit_session


_SRC = """
class Pipe:
    _state = 'new'          # a class default
    _depth = 0
    def __init__(self):
        self._state = 'ready'
        self._depth = 0

def step(p, s):
    p._state = s
    p._depth += 1
    return p._depth
"""


def test_a_store_over_a_class_default_is_cached() -> None:
    ns: dict = {}
    exec(compile(_SRC, '<store-default>', 'exec'), ns)  # noqa: S102
    pipe_cls, step = ns['Pipe'], ns['step']
    p = pipe_cls()
    assert _rt.plan_store_attr(pipe_cls, '_state') is not None and _rt.plan_store_attr(pipe_cls, '_depth') is not None
    stores = [i.offset for i in dis.get_instructions(step) if i.opname == 'STORE_ATTR']
    with jit_session(threshold=1, specialize=True):
        md = drive_to_optimized(step, p, 'x')
        assert set(md.get('store_cache') or {}) >= set(stores), md
        base = get_code_state(step)['deopts']
        for i in range(200):
            assert step(p, f's{i}') == p._depth
        assert p._state == 's199' and pipe_cls._state == 'new' and pipe_cls._depth == 0
        assert get_code_state(step)['deopts'] == base
        # a data descriptor arrives on the class: the version moves, the cached store misses, the descriptor runs
        seen = []
        pipe_cls._state = property(lambda self: 'desc', lambda self, v: seen.append(v))
        step(p, 'through-the-setter')
        assert seen == ['through-the-setter'] and p._state == 'desc'
        assert (get_compiled_metadata(step) or {}).get('kind') == 'optimized'
