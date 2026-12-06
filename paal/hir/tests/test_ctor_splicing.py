# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Milestone 6 tests: general heap-class constructor splicing (AllocInstance + spliced `__init__` for positional,
default, keyword `CALL_KW`, `CALL_FUNCTION_EX`, `super().__init__()`, `ABCMeta` subclasses, and 0-arg
`object.__init__`), exact tracebacks / `sys._getframe()` / deopt / refcount soundness, and top-level
`DictItem` / `Contains(dict)`.
"""
import sys

from .. import testing
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_CTOR_SRC = """
import abc
import sys


class Empty:
    pass


class Base:
    def __init__(self, x):
        self.x = x


class Child(Base):
    def __init__(self, x, y=10, *, tag='ok'):
        super().__init__(x)
        self.y = y
        self.tag = tag
        self.items = []


class AbcItem(abc.ABC):
    def __init__(self, name, count=1):
        self.name = name
        self.count = count

    @abc.abstractmethod
    def render(self):
        raise NotImplementedError


class ConcreteItem(AbcItem):
    def render(self):
        return f'{self.name}:{self.count}'


class Validated:
    def __init__(self, x):
        if x < 0:
            raise ValueError(x)
        self.x = x
        self.doubled = x * 2


class GuardedInit:
    def __init__(self, a, b):
        self.a = a
        self.s = a + b


class CallsOut:
    def __init__(self, x, fn):
        self.x = x
        self.y = fn(x)


class BadReturn:
    def __init__(self, x):
        self.x = x
        return 42


class WithDel:
    destroyed = 0

    def __init__(self, x):
        self.x = x

    def __del__(self):
        WithDel.destroyed += 1


def make_empty():
    e = Empty()
    return type(e).__name__


def make_child_pos(x):
    c = Child(x)
    return (c.x, c.y, c.tag, len(c.items))


def make_child_kw(x, y):
    c = Child(x, y, tag='custom')
    return (c.x, c.y, c.tag, len(c.items))


def make_concrete(name, n):
    c = ConcreteItem(name, count=n)
    return c.render()


def make_validated(x):
    return Validated(x).doubled


def make_guarded(a, b):
    g = GuardedInit(a, b)
    return (g.a, g.s)


def make_calls_out(x, fn):
    o = CallsOut(x, fn)
    return (o.x, o.y)


def make_bad_return(x):
    return BadReturn(x)


def make_with_del(x):
    return WithDel(x).x


def wrap_empty(*args, **kwargs):
    return Empty(*args, **kwargs)


def call_wrap_empty():
    return type(wrap_empty()).__name__


def wrap_ctor(*args, **kwargs):
    return Child(*args, **kwargs)


def call_wrap_ctor(x, y):
    c = wrap_ctor(x, y)
    return (c.x, c.y, c.tag)


class VarArgsBox:
    def __init__(self, *args):
        self.args = args


def make_varargs_box(a, b):
    return VarArgsBox(a, b).args


def top_dict_ops(d, k):
    if k in d:
        return d[k]
    return -1


def try_dict_get(d, k):
    try:
        return d[k]
    except KeyError:
        return -1
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_ctor_splicing'}
    exec(compile(_CTOR_SRC, '<paal_hir_ctor_splicing>', 'exec'), ns)  # noqa: S102
    return ns


def test_ctor_splicing_and_top_level_dict_shapes() -> None:
    ns = _ns()
    with hir_session():
        # 1. 0-arg object.__init__ -> AllocInstance, zero Call.
        drive(ns['make_empty'], [()])
        g_e = graph_of(ns['make_empty'])
        assert 'AllocInstance Empty' in g_e and 'Call' not in g_e, g_e

        # 2. Subclass with super().__init__(), default args, kwonly defaults, BuildList -> spliced!
        drive(ns['make_child_pos'], [(3,)])
        g_cp = graph_of(ns['make_child_pos'])
        assert 'AllocInstance Child' in g_cp and 'GuardFunction Child.__init__' in g_cp, g_cp
        assert 'GuardFunction Base.__init__' in g_cp and 'Call ' not in g_cp and 'CallKnown' not in g_cp, g_cp

        # 3. CALL_KW constructor -> AllocInstance + spliced __init__, zero Call kw!
        drive(ns['make_child_kw'], [(3, 4)])
        g_ck = graph_of(ns['make_child_kw'])
        assert 'AllocInstance Child' in g_ck and 'Call kw' not in g_ck, g_ck

        # 4. ABCMeta concrete subclass with CALL_KW -> AllocInstance + spliced __init__!
        drive(ns['make_concrete'], [('hi', 2)])
        g_ab = graph_of(ns['make_concrete'])
        assert 'AllocInstance ConcreteItem' in g_ab and 'GuardFunction AbcItem.__init__' in g_ab, g_ab

        # 5. CALL_FUNCTION_EX 0-arg constructor through *args/**kwargs wrapper -> AllocInstance, zero Call!
        drive(ns['call_wrap_empty'], [()])
        g_ex = graph_of(ns['call_wrap_empty'])
        assert 'AllocInstance Empty' in g_ex and 'Call' not in g_ex, g_ex

        # 6. Class with __del__ is NOT constructor-spliced (plan_ctor_alloc returns False).
        drive(ns['make_with_del'], [(7,)])
        g_wd = graph_of(ns['make_with_del'])
        assert 'AllocInstance' not in g_wd, g_wd

        # 7. Top-level dict membership & lookup use pure Contains(dict) and DictItem; elidable `except KeyError:`
        # uses DictItem with a Landing instead of raising KeyError.
        drive(ns['top_dict_ops'], [({'a': 1, 'b': 2}, 'a'), ({'a': 1}, 'z')])
        g_d = graph_of(ns['top_dict_ops'])
        assert 'Contains dict' in g_d and 'DictItem' in g_d, g_d
        assert 'Leaf CONTAINS_OP' not in g_d and 'Leaf BINARY_OP' not in g_d, g_d

        drive(ns['try_dict_get'], [({'a': 1}, 'a'), ({'a': 1}, 'z')])
        g_td = graph_of(ns['try_dict_get'])
        assert 'DictItem or land in ' in g_td, g_td

        # 8. Storing a VirtualTuple (`*args`) to an attribute inside a spliced __init__ materializes cleanly!
        drive(ns['make_varargs_box'], [(1, 2)])
        g_vb = graph_of(ns['make_varargs_box'])
        assert 'AllocInstance VarArgsBox' in g_vb and 'BuildTuple 2' in g_vb, g_vb


def test_ctor_splicing_matches_interpreter_and_refs(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    ns = _ns()
    inc = lambda x: x + 1  # noqa: E731

    def boom(x):
        raise RuntimeError(f'boom:{x}')

    cases: list[tuple[str, list, list]] = [
        ('make_empty', [()], []),
        ('make_child_pos', [(3,)], [(0,), ('s',)]),
        ('make_child_kw', [(3, 4)], [('a', 'b'), (None, 1)]),
        ('make_concrete', [('hi', 2)], [('', 0), (1, 2)]),
        # Pre-done exception (x < 0) and normal path
        ('make_validated', [(5,)], [(-1,), (0,), ('bad',)]),
        # Post-done guard miss (`self.a = a` runs, then `a + b` deopts -> finishes __init__ in interpreter!)
        ('make_guarded', [(1, 2)], [(1.5, 2.5), ('x', 'y'), ('x', 1)]),
        # Call-out inside __init__ (normal return AND exception raising inside call-out!)
        ('make_calls_out', [(3, inc)], [(3, boom), (3, lambda v: v * 10)]),
        # __init__ returning non-None must NOT splice and must raise TypeError
        ('make_bad_return', [(1,)], [(2,)]),
        ('call_wrap_empty', [()], []),
        ('call_wrap_ctor', [(5, 6)], [('a', 'b')]),
        ('make_varargs_box', [(1, 2)], [('x', None)]),
        ('top_dict_ops', [({'a': 1, 'b': 2}, 'a'), ({'a': 1}, 'z')], [({}, 'a'), ({1: 99}, 1), ({}, [])]),
        ('try_dict_get', [({'a': 1}, 'a'), ({'a': 1}, 'z')], [({}, 'a'), ({1: 99}, 1)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)


def test_ctor_splicing_traceback_getframe_and_mutation() -> None:
    ns = _ns()
    make_validated = ns['make_validated']
    make_calls_out = ns['make_calls_out']
    make_child_pos = ns['make_child_pos']
    child_cls = ns['Child']

    def inspect_caller(x):
        f = sys._getframe(1)
        return (f.f_code.co_name, f.f_locals['x'], type(f.f_locals['self']).__name__, x + 1)

    def tb_names(fn, *args):
        try:
            fn(*args)
        except ValueError:
            tb = sys.exc_info()[2]
            out = []
            while tb is not None:
                out.append((tb.tb_frame.f_code.co_name, tb.tb_lineno))
                tb = tb.tb_next
            return out[1:]
        raise AssertionError('did not raise')

    want_tb = tb_names(make_validated, -5)
    want_frame = make_calls_out(7, inspect_caller)
    with hir_session():
        drive(make_validated, [(5,)])
        assert tb_names(make_validated, -5) == want_tb

        drive(make_calls_out, [(3, lambda x: x + 1)])
        assert make_calls_out(7, inspect_caller) == want_frame

        # Mutating Child.__init__ invalidates GuardClassVersion immediately!
        drive(make_child_pos, [(3,)])
        assert make_child_pos(3) == (3, 10, 'ok', 0)

        def new_init(self, x):
            self.x = x * 100
            self.y = 99
            self.tag = 'mut'
            self.items = [1]

        child_cls.__init__ = new_init
        assert make_child_pos(3) == (300, 99, 'mut', 1)
    assert [n for n, _ in want_tb] == ['make_validated', '__init__']
    assert want_frame == (7, ('__init__', 7, 'CallsOut', 8))


def test_dataclass_default_factory_and_empty_container_splicing(monkeypatch) -> None:
    """
    Dataclasses with `default_factory=list/dict/set` splice into straight-line `AllocInstance` +
    `BuildList 0`/`BuildEmptyDict`/`BuildEmptySet` + `StoreField` with zero calls, zero branches, and frameless=True;
    0-arg `list()`, `dict()`, `set()`, `tuple()` lower to pure container ops.
    """

    from ... import api  # noqa: PLC0415

    src = """
import dataclasses as dc

@dc.dataclass(slots=True)
class Node:
    tag: int
    items: list[int] = dc.field(default_factory=list)
    meta: dict[str, int] = dc.field(default_factory=dict)
    seen: set[int] = dc.field(default_factory=set)

def make_node_default(tag: int) -> Node:
    return Node(tag)

def make_node_explicit(tag: int, items: list[int], meta: dict[str, int], seen: set[int]) -> Node:
    return Node(tag, items, meta, seen)

def make_empty_containers() -> tuple[list[int], dict[str, int], set[int], tuple[int, ...]]:
    return (list(), dict(), set(), tuple())
"""
    ns: dict = {'__name__': 'paal_hir_dc_default_factory'}
    exec(compile(src, '<paal_hir_dc_default_factory>', 'exec'), ns)  # noqa: S102
    make_node_default = ns['make_node_default']
    make_node_explicit = ns['make_node_explicit']
    make_empty_containers = ns['make_empty_containers']

    with hir_session():
        drive(make_node_default, [(1,), (2,)])
        gd = graph_of(make_node_default)
        assert 'AllocInstance Node' in gd, gd
        assert 'BuildList 0' in gd and 'BuildEmptyDict' in gd and 'BuildEmptySet' in gd, gd
        assert 'Call ' not in gd and 'CallKnown' not in gd and 'CallC' not in gd, gd
        assert (api.get_compiled_metadata(make_node_default.__code__) or {}).get('frameless_offset') is not None, gd

        # Each call must allocate fresh independent containers (no aliasing!).
        n1 = make_node_default(10)
        n2 = make_node_default(20)
        n1.items.append(1)
        n1.meta['a'] = 2
        n1.seen.add(3)
        assert n2.items == [] and n2.meta == {} and n2.seen == set()

        drive(make_empty_containers, [()])
        ge = graph_of(make_empty_containers)
        assert 'BuildList 0' in ge and 'BuildEmptyDict' in ge and 'BuildEmptySet' in ge, ge
        assert 'Call ' not in ge and 'CallC' not in ge, ge
        assert (api.get_compiled_metadata(make_empty_containers.__code__) or {}).get('frameless_offset') is not None, ge

    monkeypatch.setattr(testing, 'REFS_CALLS', 8)
    check(make_node_default, [(1,), (2,)], [(0,), (-9,)])
    check(
        make_node_explicit,
        [lambda: (1, [10], {'k': 1}, {2}), lambda: (2, [], {}, set())],
        [lambda: (3, [1, 2], {'a': 3}, {4, 5})],
    )
    check(make_empty_containers, [()], [()])
