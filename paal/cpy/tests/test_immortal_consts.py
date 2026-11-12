"""
Objects known immortal when the code is compiled (docs/56): None, small ints, code constants - which this build
interns and immortalizes, all but nested code objects. Where one reaches a refcount op as a constant the op expands to
nothing: `return None` is the address of None. At the MIR level (an immortal constant through copies and a frame
slot, against a pinned constant that is not immortal), and end to end against the interpreter with every count
checked.
"""
import sys

import pytest

from ...mir.nodes import Call
from ...mir.nodes import Load
from ...mir.nodes import Store
from ...mir.nodes import Ty
from ...testing import drive_to_optimized
from ...testing import jit_session
from ...testing import native_backend
from ...testing import wait_jit_idle
from ..builder import FrameFunctionBuilder
from ..pipeline import legalize


##


_SYMS = {name: 0x1000 + i * 16 for i, name in enumerate((
    'Py_IncRef', 'Py_DecRef', 'paal_sr_dup', 'paal_sr_new', 'paal_sr_close', 'paal_sr_as_object_steal',
    'paal_try_incref_compare', 'paal_try_incref_compare_strong',
))}


def _build(*, immortal: bool):  # noqa: ANN202
    obj = object()  # (only its address is used)
    b = FrameFunctionBuilder('t')
    b.block('start')
    lp = b.localsplus()
    b.fn.meta['localsplus'] = lp
    b.fn.meta['nlocalsplus'] = 1
    ref = b.sr_pinned(id(obj), immortal=immortal)
    slot = b.add(lp, 8)
    b.store(ref, slot, ty=Ty.L)             # LOAD_CONST: the eager lowering's store ...
    back = b.load(slot, ty=Ty.L)            # ... and the next instruction's reload (forwarded to a copy)
    dup = b.sr_dup(back)
    owned = b.sr_as_obj_steal(back)         # RETURN_VALUE / a store into the heap
    b.incref(owned)
    b.decref(owned)
    b.sr_close(dup)
    b.ret(owned)
    return obj, legalize(b.fn, _SYMS)


def _memory_ops(fn) -> tuple[int, int, int]:  # noqa: ANN001
    insts = [i for blk in fn.blocks for i in blk.insts]
    return (
        sum(isinstance(i, Load) for i in insts),
        sum(isinstance(i, Store) for i in insts),
        sum(isinstance(i, Call) for i in insts),
    )


def test_an_immortal_constant_needs_no_refcount_code() -> None:
    _, fn = _build(immortal=True)
    assert len(fn.blocks) == 1                    # no branch: nothing is tested at run time
    assert _memory_ops(fn) == (0, 1, 0)           # the slot's store, and that is all
    _, plain = _build(immortal=False)
    loads, stores, calls = _memory_ops(plain)     # the same code with a merely pinned constant counts
    assert len(plain.blocks) > 1 and loads >= 2 and stores >= 2 and calls >= 1


def test_only_declared_objects_are_folded() -> None:
    # two constants, one declared: the other's ops are untouched
    a, b_ = object(), object()
    b = FrameFunctionBuilder('t')
    b.block('start')
    b.note_immortal(id(a))
    assert b.fn.meta['immortal'] == {id(a)}
    b.incref(b.copy(id(a)))
    b.incref(b.copy(id(b_)))
    b.ret()
    fn = legalize(b.fn, _SYMS)
    loads, _, _ = _memory_ops(fn)
    assert loads == 2                             # one object's count and owner, not two objects'


_SRC = """
class C:
    def __init__(self):
        self.a = None
        self.b = 'a name'
        self.c = False
        self.d = 2.5
        self.e = (1, 'two')

def consts(x):
    if x == 0:
        return None
    if x == 1:
        return 'handled'
    if x == 2:
        return 10 ** 30 if False else 1267650600228229401496703205376
    if x == 3:
        return (1, 2, 'three')
    if x == 4:
        return b'bytes'
    return ...

def make():
    c = C()
    return [c.a, c.b, c.c, c.d, c.e, 'tail', None, True, 7, 4.25]

def nested():
    return (lambda: 'inner')   # (a code object is the one constant that is not immortal)

def default(d, k):
    return d.get(k, 'missing')
"""


def _make() -> dict:
    ns: dict = {}
    exec(compile(_SRC, '<immortal_consts>', 'exec'), ns)  # noqa: S102
    return ns


def test_constants_returned_and_stored_match_the_interpreter() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    ns, ref = _make(), _make()
    with jit_session(threshold=1, specialize=True):
        for fn, args in (('consts', (0,)), ('make', ()), ('nested', ()), ('default', ({}, 'k'))):
            md = drive_to_optimized(ns[fn], *args)
            assert md.get('kind') == 'optimized', fn
        drive_to_optimized(ns['C'].__init__, ns['C']())
        for x in range(6):
            assert ns['consts'](x) == ref['consts'](x)
            assert type(ns['consts'](x)) is type(ref['consts'](x))
        assert ns['consts'](0) is None and ns['consts'](5) is ...
        assert ns['make']() == ref['make']()
        assert ns['nested']()() == 'inner'
        assert ns['default']({}, 'k') == 'missing' and ns['default']({'k': 1}, 'k') == 1

        # every count stays where it was: the immortals' (nothing may touch them) and the code object's (taken and
        # given back by each lambda made and dropped)
        inner_code = next(c for c in ns['nested'].__code__.co_consts if hasattr(c, 'co_code'))
        assert not sys._is_immortal(inner_code)  # noqa: SLF001
        tracked = [None, 'handled', 'a name', False, True, inner_code, ...]
        for _ in range(300):
            ns['consts'](1)
            ns['make']()
            ns['nested']()
        wait_jit_idle()  # (a recompile in flight pins what it compiles)
        before = [sys.getrefcount(o) for o in tracked]
        for i in range(3000):
            ns['consts'](i % 6)
            ns['make']()
            ns['nested']()
            ns['default']({}, 'k')
        assert [sys.getrefcount(o) for o in tracked] == before
