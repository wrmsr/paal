# ruff: noqa: ANN001, ANN201, ANN202, S101
"""
A method read the compiler emits in the plain form, with a PUSH_NULL after it (docs/76): `box.add(x)` where `box`
is bound by an import in the module. Where a CALL takes the pair, the read is what the method form's is - a guard on
the instance's type, then the function and the instance, no bound method made - and the PUSH_NULL is nothing; the
call's body can then be spliced in like any method's.
"""
import dis
import sys
import types

from ... import get_compiled_metadata
from ...testing import wait_jit_idle
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_HELPER = """
class Box:
    def __init__(self, k):
        self.k = k

    def add(self, x):
        return x + self.k

    def scaled(self, x, by=2):
        return (x + self.k) * by

box = Box(3)
"""

_USE = """
from {helper} import box

def total(n):
    t = 0
    for i in range(n):
        t += box.add(i)
    return t

def both(n):
    t = 0
    for i in range(n):
        t += box.add(i) + box.scaled(i, by=3)
    return t
"""


def _load(tag: str) -> tuple[types.ModuleType, dict]:
    name = f'paal_hir_fused_helper_{tag}'
    helper = types.ModuleType(name)
    exec(compile(_HELPER, f'<{name}>', 'exec'), helper.__dict__)  # noqa: S102
    sys.modules[name] = helper
    ns: dict = {'__name__': f'paal_hir_fused_use_{tag}'}
    exec(compile(_USE.format(helper=name), f'<hir-fused-{tag}>', 'exec'), ns)  # noqa: S102
    return helper, ns


def test_the_compiler_emits_the_plain_form_for_an_import_bound_name() -> None:
    # (what this file is about: if CPython stops doing this, the tests below test nothing)
    _, ns = _load('shape')
    names = [i.opname for i in dis.get_instructions(ns['total'])]
    at = names.index('LOAD_ATTR')
    assert names[at + 1] == 'PUSH_NULL', names
    load = next(i for i in dis.get_instructions(ns['total']) if i.opname == 'LOAD_ATTR')
    assert load.arg is not None and not (load.arg & 1)


def test_a_fused_method_read_is_one_instruction_and_no_bound_method() -> None:
    helper, ns = _load('one')
    total = ns['total']
    want = total(50)
    with hir_session():
        md = drive(total, [(50,)])
        assert md['kind'] == 'hir', md
        graph = graph_of(total)
        # the read is the engine's own - a guard, no instruction left for the built-in tier's cache - the PUSH_NULL
        # after it is not a value of its own (the one NULL in the graph is `range`'s, a global read with its own),
        # and the call is the method's body
        assert 'LOAD_ATTR' not in graph, graph
        assert 'GuardType' in graph and 'Box@' in graph, graph
        assert graph.count(' Null') <= 1, graph
        assert graph.count('= Call') == 0, graph  # (`range(n)` is also virtualized to `VirtualRangeIter`)
        assert 'VirtualRangeIter' in graph, graph
        for _ in range(50):
            assert total(50) == want
        # the method rebound on the class: seen
        helper.Box.add = lambda self, x: x - self.k
        assert [total(50) for _ in range(20)] == [sum(i - 3 for i in range(50))] * 20
        # ... and shadowed on the instance by something that is no method
        helper.box.add = lambda x: 1
        assert [total(50) for _ in range(20)] == [50] * 20
        del helper.box.add
        assert [total(50) for _ in range(20)] == [sum(i - 3 for i in range(50))] * 20
        assert wait_jit_idle()
        assert total(50) == sum(i - 3 for i in range(50))
        assert (get_compiled_metadata(total) or {}).get('kind') in ('hir', 'hir_first')


def test_fused_reads_match_the_interpreter_on_every_way_out() -> None:
    _, ns = _load('check')
    check(ns['total'], [(40,), (3,)])
    check(ns['both'], [(40,), (3,)])


def test_a_fused_read_of_something_else_each_time() -> None:
    # the cache's miss: the same site handed an instance of another class, and one whose attribute is a plain value
    helper, ns = _load('miss')
    total = ns['total']

    class Other:
        def add(self, x):
            return -x

    class Holder:
        def __init__(self):
            self.add = len

    want = total(30)
    with hir_session():
        md = drive(total, [(30,)])
        assert md['kind'] == 'hir', md
        saved = helper.box
        ns['box'] = Other()
        assert [total(30) for _ in range(20)] == [sum(-i for i in range(30))] * 20
        ns['box'] = saved
        assert [total(30) for _ in range(20)] == [want] * 20
        ns['box'] = Holder()
        try:
            total(3)
        except TypeError:
            pass  # (len(0): the interpreter's error, from the interpreter or from the code)
        else:
            raise AssertionError('len(0) did not raise')
        ns['box'] = saved
        assert wait_jit_idle()
        assert [total(30) for _ in range(20)] == [want] * 20


def test_a_body_spliced_twice_with_other_receivers_is_lifted_afresh_each_time() -> None:
    # One function's body spliced at two call sites of one caller: at one the receiver's attribute is a method (the
    # function, and the receiver for its self), at the other a callable kept in the instance (the value, and nothing
    # for its self). A body is lifted afresh at every site: what one lift of a read did - which of the instructions
    # after it it took the work of - says nothing of the next.
    src = """
class WithMethod:
    def get(self, x):
        return x + 1


class WithValue:
    def __init__(self):
        self.get = abs


m = WithMethod()
v = WithValue()


def through(box, x):
    return box.get(x)


def both(x):
    return through(m, x) + through(v, x)
"""
    ns: dict = {'__name__': 'paal_hir_fused_twice'}
    exec(compile(src, '<hir-fused-twice>', 'exec'), ns)  # noqa: S102
    for _ in range(80):
        ns['through'](ns['m'], 3)
        ns['through'](ns['v'], -3)
    check(ns['both'], [(3,), (-4,)], [(2.5,), ('a',)])
