# ruff: noqa: ANN001, ANN201, ANN202, S101
"""
Globals and builtins read by code this engine compiled (docs/74): a LOAD_GLOBAL that stays a bytecode instruction
reads through the baseline's self-filling cell - the versions of the two dicts' keys compared, one load - and sees
whatever the program does to either dict afterwards.
"""
import builtins

from ... import get_compiled_metadata
from ...testing import wait_jit_idle
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
K = 3

def helper(x):
    return x * K

def use(n):
    t = 0
    for i in range(n):
        t += helper(i) + len('ab')
    return t
"""


def test_a_global_rebound_and_a_builtin_shadowed_are_seen() -> None:
    ns: dict = {'__builtins__': builtins}
    exec(compile(_SRC, '<hir-globals>', 'exec'), ns)  # noqa: S102
    use = ns['use']
    want = use(50)
    with hir_session():
        md = drive(use, [(50,)])
        assert md['kind'] == 'hir' and md['global_cells'] is not None, md
        for _ in range(100):
            assert use(50) == want
        ns['K'] = 4
        rebound = sum(i * 4 + 2 for i in range(50))
        assert [use(50) for _ in range(20)] == [rebound] * 20
        ns['len'] = lambda x: 10  # (a module global of the builtin's name)
        shadowed = sum(i * 4 + 10 for i in range(50))
        assert [use(50) for _ in range(20)] == [shadowed] * 20
        del ns['len']
        assert [use(50) for _ in range(20)] == [rebound] * 20
        ns['helper'] = lambda x: -x
        other = sum(-i + 2 for i in range(50))
        assert [use(50) for _ in range(20)] == [other] * 20
        del ns['K']
        ns['helper'] = None
        try:
            use(1)
        except TypeError:
            pass
        else:
            raise AssertionError('called None')
        assert (get_compiled_metadata(use) or {}).get('kind') in ('hir', 'optimized')


_HELPERS = """
class Box:
    def __init__(self, w, h):
        self.w = w
        self.h = h

def area(b):
    return b.w * b.h

def clamp(x, lo, hi):
    if x < lo:
        return lo
    if x > hi:
        return hi
    return x

def total(boxes):
    t = 0
    for b in boxes:
        t = t + clamp(area(b), 2, 50)
    return t

def other(b):
    return -1

def too_few(b):
    return clamp(area(b), 2)

def too_many(b):
    return area(b, b)

def as_method(boxes):
    # (a function read off a class is called with its receiver; read off a module, with what it is given)
    return [area(b) + Box.area2(b) + b.area2() for b in boxes]

Box.area2 = area
"""


def _helpers() -> dict:
    ns: dict = {'__builtins__': builtins}
    exec(compile(_HELPERS, '<hir-helpers>', 'exec'), ns)  # noqa: S102
    return ns


def _graph(fn) -> str:  # noqa: ANN001
    return graph_of(fn)


def test_a_function_called_through_a_global_is_its_body() -> None:
    ns = _helpers()
    total, box = ns['total'], ns['Box']
    boxes = [box(i % 9, i % 4 + 1) for i in range(30)]
    want = total(boxes)
    with hir_session():
        for _ in range(60):
            ns['area'](boxes[1])
            ns['clamp'](5, 2, 50)
            ns['clamp'](1, 2, 50)
            ns['clamp'](99, 2, 50)
        md = drive(total, [(boxes,)])
        assert md['kind'] == 'hir', md
        spliced = {ns['area'].__code__, ns['clamp'].__code__}
        for _ in range(30):
            if spliced <= set((get_compiled_metadata(total) or {}).get('callee_feedback', ())):
                break
            # (compiled before its callees had profiles: it asks to be compiled again, and is)
            for _ in range(80):
                assert total(boxes) == want
            assert wait_jit_idle()
        # both calls are their bodies: guards that the globals are still those functions, and nothing called
        text = _graph(total)
        assert text.count('GuardIs') == 2 and ' CALL ' not in text, text
        for _ in range(50):
            assert total(boxes) == want
        # ... and a global rebound is the function called from then on
        ns['area'] = ns['other']
        rebound = sum(2 for _ in boxes)
        assert [total(boxes) for _ in range(30)] == [rebound] * 30
        ns['clamp'] = lambda x, lo, hi: x * 10
        assert [total(boxes) for _ in range(30)] == [-10 * len(boxes)] * 30
        del ns['area']
        try:
            total(boxes)
        except NameError:
            pass
        else:
            raise AssertionError('called a name that is gone')


def test_spliced_through_globals_matches_the_interpreter() -> None:
    ns = _helpers()
    total, box = ns['total'], ns['Box']
    boxes = [box(i % 9, i % 4 + 1) for i in range(30)]
    with hir_session():
        for _ in range(60):
            ns['area'](boxes[1])
            ns['clamp'](5, 2, 50)
            ns['clamp'](1, 2, 50)
            ns['clamp'](99, 2, 50)
    md = check(total, [(boxes,)], [([],), ([box(2.5, 2)],), ([box('a', 2)],), ([box(2 ** 29, 4)],), ([None],)])
    assert md['kind'] == 'hir', md


def test_a_call_with_the_wrong_number_of_arguments_raises_as_it_does() -> None:
    ns = _helpers()
    box = ns['Box']
    b = box(3, 4)
    with hir_session():
        for _ in range(60):
            ns['area'](b)
            ns['clamp'](5, 2, 50)
    for name in ('too_few', 'too_many'):
        md = check(ns[name], [(b,)], [(box(2.5, 2),), (None,)])
        assert md['kind'] == 'hir', md
    boxes = [box(i % 9, i % 4 + 1) for i in range(12)]
    md = check(ns['as_method'], [(boxes,)], [([],), ([box(2.5, 2)],), ([None],)])
    assert md['kind'] == 'hir', md
