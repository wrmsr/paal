# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
The body of a call spliced into its caller that cannot go on there (docs/79): a guard inside it missed, or it came
to an instruction the caller's code has no form for in a body. The caller's code does not leave for it. Where the
body has done nothing that can be seen, the call is made after all - the callee's own code runs it; where it has (a
store), the body says where it has got to (states.CalleeFrame), the runtime makes the frame it never had, and the
interpreter finishes the callee from there - what the body did before done once. Either way the caller's code goes
on, in its own generated code, with the result.
"""
import sys

import pytest

from ... import api
from ...testing import wait_jit_idle
from .. import testing
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
def make(n):
    out = []
    for i in range(n):
        out.append(i)
    return out


MADE = []


class Lazy:
    def __init__(self, n):
        self.n = n

    def value(self):
        try:
            return self._value
        except AttributeError:
            pass
        MADE.append(self.n)  # (not counted on the class: a store to a class changes it, and the caller's guard)
        self._value = make(self.n)
        return self._value

    def first(self):
        v = self.value()
        if not v:
            raise ValueError('empty')
        return v[0]


class Box:
    def __init__(self, v):
        self.v = v

    def get(self, default):
        if self.v is None:
            return make(default)
        return self.v

    def scaled(self, k):
        if self.v is None:
            raise KeyError('nothing')
        return self.v * k

    def twice(self, k):
        return self.scaled(k) + self.scaled(k)


def lazy(o):
    return o.value()


def lazy_len(o, base):
    return base + len(o.value()) * 2


def lazy_caught(o):
    try:
        return o.first()
    except ValueError:
        return 'empty'


def cold_call(b, d):
    return b.get(d)


def cold_raise(b, k):
    return b.scaled(k)


def cold_raise_caught(b, k):
    try:
        return b.scaled(k) + 1
    except KeyError as e:
        return str(e)


def nested(b, k):
    return b.twice(k)


def with_numbers(b, x, y):
    return x * 2.5 + b.scaled(y) + x
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_resumed'}
    exec(compile(_SRC, '<hir-resumed>', 'exec'), ns)  # noqa: S102
    return ns


def test_resumed_bodies_are_the_interpreters_on_every_way_out(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 10)
    ns = _ns()
    lz, box = ns['Lazy'], ns['Box']
    warm = lz(3)
    warm.value()
    cases: list[tuple[str, list, list]] = [
        ('lazy', [(warm,)], [lambda: (lz(2),), lambda: (lz(0),), (3,)]),
        ('lazy_len', [(warm, 1)], [lambda: (lz(4), 2), lambda: (lz(0), 1.5), (None, 1)]),
        ('lazy_caught', [(warm,)], [lambda: (lz(0),), lambda: (lz(2),), ('x',)]),
        ('cold_call', [(box(7), 2)], [(box(None), 3), (box(None), -1), (box(None), 'x'), (3, 3)]),
        ('cold_raise', [(box(7), 2)], [(box(None), 3), (box('ab'), 2), (box(2.5), 2)]),
        ('cold_raise_caught', [(box(7), 2)], [(box(None), 3), (box('ab'), 2)]),
        ('nested', [(box(7), 2)], [(box(None), 3), (box('ab'), 2), (box(2.5), 2)]),
        ('with_numbers', [(box(7), 2.0, 3)], [(box(None), 1.0, 2), (box(1.5), 2.0, 2), (box(7), 2, 3)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)


def test_the_callers_code_goes_on_and_what_the_body_did_is_done_once() -> None:
    ns = _ns()
    lz, lazy = ns['Lazy'], ns['lazy']
    warm = lz(3)
    warm.value()
    with hir_session():
        drive(lazy, [(warm,)])
        graph = graph_of(lazy)
        assert ' in value@' in graph and 'Resumed' in graph and 'CallKnown' not in graph, graph
        before = api.get_code_state(lazy)['deopts']
        made = ns['MADE']
        del made[:]
        fresh = [lz(n) for n in range(1, 30)]
        values = [lazy(o) for o in fresh]  # each a first use: the body cannot go on, and the interpreter finishes it
        assert values == [list(range(n)) for n in range(1, 30)]
        assert made == list(range(1, 30))  # (once each: nothing is made twice)
        assert [lazy(o) for o in fresh] == values and all(a is b._value for a, b in zip(values, fresh))
        assert made == list(range(1, 30))
        # ... and the caller never left its own code for it (each such ending is counted, as a leave is)
        assert api.get_code_state(lazy)['deopts'] == before + 29
        assert (api.get_compiled_metadata(lazy) or {})['kind'] == 'hir'


def test_a_callee_run_after_all_has_a_frame_of_its_own() -> None:
    # what the interpreter runs of the callee sees itself called from the caller, at the call
    src = """
import sys


def where():
    f = sys._getframe(1)
    return f.f_code.co_name, f.f_back.f_code.co_name, f.f_back.f_lineno


class Seen:
    def __init__(self, v):
        self.v = v

    def look(self):
        if self.v is None:
            return where()
        return self.v


def caller(s):
    x = s.look()
    return x
"""
    ns: dict = {'__name__': 'paal_hir_resumed_frames'}
    exec(compile(src, '<hir-resumed-frames>', 'exec'), ns)  # noqa: S102
    caller, seen = ns['caller'], ns['Seen']
    want = caller(seen(None))
    assert want[:2] == ('look', 'caller')
    with hir_session():
        drive(caller, [(seen(1),)])
        assert ' in look@' in graph_of(caller)
        assert caller(seen(None)) == want
        assert caller(seen(2)) == 2


def test_a_traceback_through_a_callee_run_after_all_is_the_interpreters() -> None:
    ns = _ns()
    box, cold_raise = ns['Box'], ns['cold_raise']

    def frames(fn, *args):
        try:
            fn(*args)
        except KeyError:
            tb = sys.exc_info()[2]
            out = []
            while tb is not None:
                out.append((tb.tb_frame.f_code.co_name, tb.tb_lineno))
                tb = tb.tb_next
            return out[1:]
        raise AssertionError('did not raise')

    want = frames(cold_raise, box(None), 2)
    with hir_session():
        drive(cold_raise, [(box(7), 2)])
        assert frames(cold_raise, box(None), 2) == want
    assert [name for name, _ in want] == ['cold_raise', 'scaled']


def test_a_body_that_never_goes_on_stops_being_spliced() -> None:
    # the bet is checked: a body the interpreter has to finish every time is a call made the slow way, and the
    # caller's code is made again with the call a call
    ns = _ns()
    box, cold_call = ns['Box'], ns['cold_call']
    with hir_session():
        drive(cold_call, [(box(7), 2)])
        assert ' in get@' in graph_of(cold_call)
        empty = box(None)
        md: dict = {}
        for _ in range(40):
            for _ in range(200):
                cold_call(empty, 1)
            assert wait_jit_idle()
            md = dict(api.get_compiled_metadata(cold_call) or {})
            if md.get('despecialized'):
                break
        assert md['kind'] == 'hir' and md['despecialized'], md
        graph = graph_of(cold_call)
        assert ' in get@' not in graph and 'CallKnown' in graph, graph
        assert cold_call(empty, 3) == [0, 1, 2] and cold_call(box(5), 3) == 5


_STORES = """
import sys


def make(n):
    out = []
    for i in range(n):
        out.append(i)
    return out


DROPPED = []


class Loud:
    def __init__(self, name):
        self.name = name

    def __del__(self):
        DROPPED.append((self.name, sys._getframe(1).f_code.co_name))


class Acc:
    __slots__ = ('total', 'last', 'scale', 'seen')

    def __init__(self, total=0, scale=2):
        self.total = total
        self.last = None
        self.scale = scale
        self.seen = 0

    def set_last(self, v):
        self.last = v
        return v

    def add(self, x):
        self.last = x
        return self.total + x * self.scale

    def push(self, x):
        self.last = x
        if x is None:
            return make(3)
        return x

    def both(self, x, y):
        self.last = x
        self.seen = y
        return self.total


class Plain:
    def __init__(self):
        self.a = 0
        self.b = None

    def put(self, a, b):
        self.a = a
        self.b = b
        return self


def use_set(a, v):
    return a.set_last(v), a.last


def use_add(a, x):
    return a.add(x), a.last


def use_push(a, x):
    return a.push(x), a.last


def use_both(a, x, y):
    return a.both(x, y), a.last, a.seen


def use_put(p, a, b):
    q = p.put(a, b)
    return q is p, p.a, p.b


def replace_loud(a, name):
    a.set_last(Loud(name))
    a.set_last(None)
    return len(DROPPED)
"""


def _stores() -> dict:
    ns: dict = {'__name__': 'paal_hir_resumed_stores'}
    exec(compile(_STORES, '<hir-resumed-stores>', 'exec'), ns)  # noqa: S102
    return ns


def test_a_body_that_stores_is_spliced_and_is_the_interpreters_on_every_way_out(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 10)
    ns = _stores()
    acc, plain = ns['Acc'], ns['Plain']
    cases: list[tuple[str, list, list]] = [
        ('use_set', [lambda: (acc(), 3), lambda: (acc(), 'x')], [lambda: (acc(), None), lambda: (acc(), [1]), (3, 3)]),
        ('use_add', [lambda: (acc(), 3)], [
            lambda: (acc(), 2.5), lambda: (acc(), 'ab'), lambda: (acc(), None), lambda: (acc(1.5), 2),
            lambda: (acc(0, 'x'), 2)]),
        ('use_push', [lambda: (acc(), 3)], [lambda: (acc(), None), lambda: (acc(), 'x')]),
        ('use_both', [lambda: (acc(), 1, 2)], [lambda: (acc(), None, None), (3, 1, 2)]),
        ('use_put', [lambda: (plain(), 1, 'b')], [lambda: (plain(), None, None), (3, 1, 2)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)


def test_a_store_in_a_body_is_one_instruction_and_what_follows_it_goes_on_from_the_callee() -> None:
    ns = _stores()
    acc, use_add, use_set = ns['Acc'], ns['use_add'], ns['use_set']
    with hir_session():
        drive(use_set, [lambda: (acc(), 3), lambda: (acc(), 'x')])
        graph = graph_of(use_set)
        assert 'StoreField' in graph and 'Call' not in graph and 'STORE_ATTR' not in graph, graph
        drive(use_add, [lambda: (acc(), 3)])
        graph = graph_of(use_add)
        # the store, then the arithmetic's guards - which say the callee's frame: the store is not made again
        assert 'StoreField' in graph and ' in add@' in graph and 'CallKnown' not in graph, graph
        before = api.get_code_state(use_add)['deopts']
        a = acc()
        assert use_add(a, True) == (2, True) and a.last is True  # (a bool: the body cannot go on after its store)
        b = acc()
        with pytest.raises(TypeError):  # (0 + 'abab': raised by the interpreter, in `add`, after the store)
            use_add(b, 'ab')
        assert b.last == 'ab'
        # (each such ending is counted as a leave of the caller's code is - it is dear - though the code went on)
        assert api.get_code_state(use_add)['deopts'] == before + 2
        assert (api.get_compiled_metadata(use_add) or {})['kind'] == 'hir'


def test_what_a_store_in_a_body_replaces_is_given_up_after_the_body_in_the_caller() -> None:
    # (a finalizer is Python, and a spliced body has no frame for it to find: CAVEATS.md, "freed slightly later")
    ns = _stores()
    acc, replace_loud, dropped = ns['Acc'], ns['replace_loud'], ns['DROPPED']
    want = replace_loud(acc(), 'plain')
    assert want == 1 and dropped == [('plain', 'set_last')]
    with hir_session():
        drive(replace_loud, [lambda: (acc(), 'warm')])
        del dropped[:]
        assert 'StoreField' in graph_of(replace_loud)
        assert replace_loud(acc(), 'spliced') == 1
        assert dropped == [('spliced', 'replace_loud')]


def test_a_body_whose_parameters_take_their_defaults_is_spliced() -> None:
    src = """
class Scale:
    def __init__(self, k):
        self.k = k

    def by(self, x, extra=1, tag=None):
        if tag is not None:
            return tag
        return x * self.k + extra


def use(s, x):
    return s.by(x) + s.by(x, 10) + s.by(x, extra=2)


def tagged(s, x):
    return s.by(x, 5, 'tag')
"""
    ns: dict = {'__name__': 'paal_hir_resumed_defaults'}
    exec(compile(src, '<hir-resumed-defaults>', 'exec'), ns)  # noqa: S102
    scale, use, tagged = ns['Scale'], ns['use'], ns['tagged']
    check(use, [(scale(3), 2)], [(scale(2.5), 2), (scale(3), 'a'), (scale('a'), 2), (None, 1)])
    check(tagged, [(scale(3), 2)], [(scale(None), None)])
    # (the shape, on code of its own: every way out the cases above took was counted against these call sites)
    ns = {'__name__': 'paal_hir_resumed_defaults'}
    exec(compile(src, '<hir-resumed-defaults>', 'exec'), ns)  # noqa: S102
    scale, use = ns['Scale'], ns['use']
    with hir_session():
        drive(use, [(scale(3), 2)])
        graph = graph_of(use)
        # (all three calls - including the keyword call - are spliced, with defaults as constants;
        # pure leaf splicing lets EliminateGuards deduplicate the three identical GuardFunction Scale.by guards,
        # FoldConstants lower the default `1` to `ConstInt 1`, and CSE deduplicate `x * self.k` across all three calls)
        assert (
            'GuardFunction Scale.by' in graph
            and 'Call' not in graph
            and ('ConstInt 1' in graph or 'Const 1  <int>' in graph)
            and ('ConstInt 10' in graph or 'Const 10  <int>' in graph)
            and ('ConstInt 2' in graph or 'Const 2  <int>' in graph)
            and 1 <= graph.count('IntBinary mul') <= 3
            and graph.count('IntBinary add') == 5
        ), graph
        assert use(scale(3), 2) == 7 + 16 + 8
        # the defaults assigned: the function is not the one the bodies were made from
        scale.by.__defaults__ = (100, None)
        assert use(scale(3), 2) == 106 + 16 + 8
        assert use(scale(3), 2) == 106 + 16 + 8


def test_a_way_out_seldom_taken_is_counted_once_and_the_splice_kept() -> None:
    # (docs/81) A storm of ways out is not the end of the splice: the caller is made again to count the site's
    # executions as well, and where few of them took the way out the splice stays - for good, its ways out not
    # counted again. Settled code counts nothing.
    ns = _ns()
    box, cold_call = ns['Box'], ns['cold_call']
    with hir_session():
        drive(cold_call, [(box(7), 2)])
        assert ' in get@' in graph_of(cold_call)
        full, empty = box(7), box(None)
        md: dict = {}
        counting = 0
        for _ in range(80):
            for i in range(400):
                cold_call(empty if i % 20 == 0 else full, 1)  # one in twenty
            assert wait_jit_idle()
            md = dict(api.get_compiled_metadata(cold_call) or {})
            counting += bool(md.get('counted_sites'))
            if md.get('quiet_sites'):
                break
        assert md['kind'] == 'hir' and md.get('quiet_sites') and not md.get('despecialized'), md
        assert not md.get('counted_sites'), md
        graph = graph_of(cold_call)
        assert ' in get@' in graph and 'Record executions' not in graph and 'CallKnown' not in graph, graph
        # ... not counted: no more leaves of this code, however many take the way out
        before = api.get_code_state(cold_call)['deopts']
        for _ in range(300):
            assert cold_call(empty, 3) == [0, 1, 2]
        assert wait_jit_idle()
        assert api.get_code_state(cold_call)['deopts'] == before
        assert dict(api.get_compiled_metadata(cold_call) or {}).get('quiet_sites') == md['quiet_sites']
        assert cold_call(full, 3) == 7 and cold_call(empty, 2) == [0, 1]


def test_a_body_the_interpreter_keeps_finishing_stops_being_spliced() -> None:
    # (the dear way out is counted as a leave of the caller's code is: a storm of them and the call is a call)
    ns = _stores()
    acc, use_push = ns['Acc'], ns['use_push']
    with hir_session():
        drive(use_push, [lambda: (acc(), 3)])
        assert ' in push@' in graph_of(use_push)
        md: dict = {}
        for _ in range(40):
            for _ in range(200):
                assert use_push(acc(), None) == ([0, 1, 2], None)
            assert wait_jit_idle()
            md = dict(api.get_compiled_metadata(use_push) or {})
            if md.get('despecialized'):
                break
        assert md['kind'] == 'hir' and md['despecialized'], md
        assert ' in push@' not in graph_of(use_push)
        assert use_push(acc(), None) == ([0, 1, 2], None) and use_push(acc(), 4) == (4, 4)


_PROPS = """
def make(n):
    out = []
    for i in range(n):
        out.append(i)
    return out


class Node:
    def __init__(self, value, parent=None):
        self._value = value
        self._parent = parent

    @property
    def value(self):
        return self._value

    @property
    def parent(self):
        if self._parent is None:
            raise LookupError('no parent')
        return self._parent

    @property
    def items(self):
        try:
            return self._items
        except AttributeError:
            pass
        self._items = make(self._value)
        return self._items

    @property
    def twice(self):
        return self.value * 2

    @property
    def scaler(self):
        return self._scale

    def _scale(self, k):
        return self._value * k


def read(n):
    return n.value + 1


def read_twice(n):
    return n.twice, n.value


def read_parent(n):
    try:
        return n.parent.value
    except LookupError as e:
        return str(e)


def read_items(n):
    return len(n.items)


def call_through(n, k):
    return n.scaler(k)
"""


def _props() -> dict:
    ns: dict = {'__name__': 'paal_hir_resumed_props'}
    exec(compile(_PROPS, '<hir-resumed-props>', 'exec'), ns)  # noqa: S102
    return ns


def test_a_property_read_is_its_getters_body_on_every_way_out(monkeypatch) -> None:
    monkeypatch.setattr(testing, 'REFS_CALLS', 10)
    ns = _props()
    node = ns['Node']
    root = node(3)
    warm = node(4)
    _ = warm.items
    cases: list[tuple[str, list, list]] = [
        ('read', [(root,)], [(node(2.5),), (node('a'),), (3,), (None,)]),
        ('read_twice', [(root,)], [(node(2.5),), (node('ab'),), (node(None),)]),
        ('read_parent', [(node(1, root),)], [(root,), (node(1, node('x')),), (3,)]),
        ('read_items', [(warm,)], [lambda: (node(2),), lambda: (node(0),), lambda: (node('x'),)]),
        ('call_through', [(root, 2)], [(node('ab'), 2), (node(3), None)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)


def test_a_property_read_is_spliced_and_seen_when_the_class_changes() -> None:
    ns = _props()
    node, read, read_items = ns['Node'], ns['read'], ns['read_items']
    warm = node(4)
    _ = warm.items
    with hir_session():
        drive(read, [(node(3),)])
        graph = graph_of(read)
        assert 'GuardFunction Node.value' in graph and 'LOAD_ATTR' not in graph and 'Call' not in graph, graph
        drive(read_items, [(warm,)])
        graph = graph_of(read_items)
        assert 'GuardFunction Node.items' in graph and 'Resumed' in graph, graph
        before = api.get_code_state(read_items)['deopts']
        assert [read_items(node(n)) for n in range(1, 20)] == list(range(1, 20))  # (each a first use)
        assert api.get_code_state(read_items)['deopts'] == before + 19  # (counted; the code was not left)
        assert (api.get_compiled_metadata(read_items) or {})['kind'] == 'hir'
        # the property replaced on the class: the guard on the class's version sees it
        node.value = property(lambda self: 100)
        assert read(node(3)) == 101
        assert read(node(3)) == 101


_KNOWN = """
import weakref


class Owner:
    def __init__(self, n):
        self.n = n


class Part:
    def __init__(self, owner):
        self._owner = weakref.ref(owner)

    @property
    def owner(self):
        return not_none(self._owner())

    def owner_n(self):
        o = self._owner()
        if o is None:
            return -1
        return o.n


class Base:
    pass


class Sub(Base):
    pass


def not_none(v):
    if v is None:
        raise ValueError('must not be None')
    return v


def of_type(v, cls):
    if not isinstance(v, cls):
        raise TypeError(type(v).__name__)
    return v


def use_owner(p):
    return p.owner.n


def use_owner_n(p):
    return p.owner_n() + 1


def use_of_type(v):
    return of_type(v, Base) is v


def call_weak(r):
    return r()


class Checks:
    # (a checker as a library writes one: the way that fails is a call - of what raises - not a `raise`)
    def not_none(self, v, msg=None, /):
        if v is None:
            self._raise(ValueError, 'must not be None', msg)
        return v

    def _raise(self, exception_type, default_message, message):
        raise exception_type(message or default_message)


check = Checks()


class Wired:
    def __init__(self, owner):
        self._owner = weakref.ref(owner)
        self.asked = 0

    @property
    def owner(self):
        return check.not_none(self._owner())

    def counted_owner(self):
        self.asked = self.asked + 1
        return check.not_none(self._owner())


def use_wired(p):
    return p.owner.n


def use_counted(p):
    return p.counted_owner().n, p.asked
"""


def _known() -> dict:
    ns: dict = {'__name__': 'paal_hir_resumed_known'}
    exec(compile(_KNOWN, '<hir-resumed-known>', 'exec'), ns)  # noqa: S102
    return ns


def test_a_weakref_called_and_an_isinstance_known_are_instructions_a_body_may_hold(monkeypatch) -> None:
    import weakref

    monkeypatch.setattr(testing, 'REFS_CALLS', 10)
    ns = _known()
    owner, part, base, sub = ns['Owner'], ns['Part'], ns['Base'], ns['Sub']
    kept = owner(3)
    live = part(kept)
    dead = part(owner(4))  # (its owner is gone at once)
    cases: list[tuple[str, list, list]] = [
        ('use_owner', [(live,)], [(dead,), (3,), (part(owner),)]),
        ('use_owner_n', [(live,)], [(dead,), (None,)]),
        ('use_of_type', [(base(),), (sub(),)], [(3,), (None,), ('x',)]),
        ('call_weak', [(weakref.ref(kept),)], [(live._owner,), (dead._owner,), (len,), (lambda: 5,)]),  # noqa: SLF001
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)
    # (the shapes, on code of its own: every way out the cases above took was counted against these call sites)
    ns = _known()
    owner, part, base, sub = ns['Owner'], ns['Part'], ns['Base'], ns['Sub']
    live = part(kept := owner(3))
    with hir_session():
        drive(ns['use_owner'], [(live,)])
        graph = graph_of(ns['use_owner'])
        # the property, its weak reference called, the check spliced into it: no call is left, and no read
        assert 'WeakrefGet' in graph and 'Call' not in graph and 'LOAD_ATTR' not in graph, graph
        drive(ns['use_of_type'], [(base(),), (sub(),)])
        graph = graph_of(ns['use_of_type'])
        assert 'IsInstanceKnown' in graph and 'Call' not in graph, graph


def test_a_body_inside_a_body_may_end_one_way_in_a_call(monkeypatch) -> None:
    # `check.not_none(x)` inside a property: the checker's failing way calls what raises, and a body inside a body
    # has no frame to make that call from - that way out is its own call made again, by the interpreter, from the
    # frame of the body it is in (docs/87). Before, the one call stopped the property from being spliced at all.
    monkeypatch.setattr(testing, 'REFS_CALLS', 10)
    ns = _known()
    owner, wired = ns['Owner'], ns['Wired']
    kept = owner(3)
    cases: list[tuple[str, list, list]] = [
        ('use_wired', [(wired(kept),)], [(wired(owner(4)),), (3,), (None,)]),
        ('use_counted', [(lambda: (wired(kept),))], [(lambda: (wired(owner(4)),)), (lambda: (3,))]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)
    ns = _known()
    owner, wired = ns['Owner'], ns['Wired']
    kept = owner(3)
    with hir_session():
        for _ in range(300):
            wired(kept).owner  # noqa: B018
            wired(kept).counted_owner()
        drive(ns['use_wired'], [(wired(kept),)])
        graph = graph_of(ns['use_wired'])
        # the property and the check in it: a weak reference called, a test - no call is left, and no read
        assert 'WeakrefGet' in graph and 'IsNone' in graph and 'Call' not in graph and 'LOAD_ATTR' not in graph, graph
        drive(ns['use_counted'], [(lambda: (wired(kept),))])
        assert 'StoreField' in graph_of(ns['use_counted']), graph_of(ns['use_counted'])
        for _ in range(20):
            gone = wired(owner(4))
            with pytest.raises(ValueError, match='must not be None'):
                ns['use_counted'](gone)
            assert gone.asked == 1  # (what the body did before the check was done once)
            assert ns['use_counted'](wired(kept)) == (3, 1)
