"""
Instance-value attribute cache (docs/39). Under install(specialize=True), an attribute-form LOAD_ATTR whose receiver
stayed one ordinary (managed-dict) class tiers up to CPython's own LOAD_ATTR_INSTANCE_VALUE shape: guard the type's
version tag, the instance's inline values still valid, the value slot set; then take a new reference with the
free-threaded try-incref. Every miss falls back to the generic getattr.

Each case here is a way for a guard to have to fail - and the result must be exactly the interpreter's.
"""
import dis
import gc
import re
import sys
import threading
import time
import traceback

import pytest

from .. import get_code_state
from .. import get_compiled_metadata
from ..testing import jit_session
from ..testing import native_backend
from ..testing import wait_jit_idle


##


def _tier_up(fn, *args) -> dict:  # noqa: ANN001, ANN002
    deadline = time.monotonic() + 60.0
    while time.monotonic() < deadline:
        for _ in range(10):
            fn(*args)
        md = get_compiled_metadata(fn)
        if md is not None and md.get('kind') == 'optimized':
            return dict(md)
        time.sleep(0.01)
    raise AssertionError(f'{fn.__name__} never tiered up: {get_compiled_metadata(fn)}')


def _make():  # noqa: ANN202
    class Point:
        def __init__(self, x, y):  # noqa: ANN001
            self.x = x
            self.y = y

    def read(p):  # noqa: ANN001, ANN202
        return p.x, p.y

    return Point, read


@pytest.fixture(autouse=True)
def _native():  # noqa: ANN202
    if not native_backend():
        pytest.skip('no native backend for this arch')


def _jit():  # noqa: ANN202
    # installed in each test body, not a fixture (see testing.jit_session)
    return jit_session(threshold=1, specialize=True)


def test_hits_read_the_instance_values() -> None:
    with _jit():
        point, read = _make()
        big = 10 ** 30  # a non-immortal, non-deferred value: the owner-thread incref path
        md = _tier_up(read, point(1, big))
        assert len(md.get('attr_cache') or {}) == 2
        for i in range(100):
            assert read(point(i, big + i)) == (i, big + i)


def test_misses_fall_back_to_the_interpreters_answer() -> None:
    with _jit():
        point, read = _make()
        _tier_up(read, point(1, 2))

        sub = type('Sub', (point,), {})  # another type (different version): miss

        assert read(sub(3, 4)) == (3, 4)

        class Other:
            x = 'class-x'

            def __init__(self) -> None:
                self.y = 'inst-y'

        assert read(Other()) == ('class-x', 'inst-y')

        p = point(5, 6)
        del p.x  # the value slot is now NULL: miss, and the generic path raises the interpreter's error
        with pytest.raises(AttributeError):
            read(p)

        q = point(7, 8)
        q.__dict__['x'] = 70  # a write through the materialized dict
        assert read(q) == (70, 8)

        r = point(9, 10)
        r.__dict__ = {'x': 'dx', 'y': 'dy'}  # a replacement dict: the inline values are no longer valid
        assert read(r) == ('dx', 'dy')

        assert read(point(11, 12)) == (11, 12)  # and plain instances still hit afterwards


def test_a_class_descriptor_added_later_takes_over() -> None:
    with _jit():
        point, read = _make()
        _tier_up(read, point(1, 2))
        p = point(3, 4)
        assert read(p) == (3, 4)
        point.x = property(lambda self: 'from-property')  # a data descriptor now shadows the instance value
        assert read(p) == ('from-property', 4)
        del point.x
        assert read(p) == (3, 4)


def test_values_owned_by_another_thread() -> None:
    with _jit():
        # objects (and their attribute values) created on another thread are not owned by this one: the try-incref takes
        # the shared path through C
        point, read = _make()
        _tier_up(read, point(1, 2))
        made: list = []
        t = threading.Thread(target=lambda: made.extend(point(10 ** 30 + i, [i]) for i in range(200)))
        t.start()
        t.join()
        for i, p in enumerate(made):
            assert read(p) == (10 ** 30 + i, [i])


def test_concurrent_writers() -> None:
    with _jit():
        # readers on the cache's fast path while other threads keep replacing (and so freeing) the attribute values:
        # every read sees a whole, live value
        point, read = _make()
        _tier_up(read, point(1, 2))
        shared = [point([0], (0,)) for _ in range(8)]
        stop = threading.Event()

        def writer() -> None:
            n = 0
            while not stop.is_set():
                for p in shared:
                    n += 1
                    p.x = [n]
                    p.y = (n,)

        errors: list = []

        def reader() -> None:
            try:
                for _ in range(3000):
                    for p in shared:
                        x, y = read(p)
                        assert type(x) is list and type(y) is tuple and len(x) == 1 and len(y) == 1
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        writers = [threading.Thread(target=writer) for _ in range(2)]
        readers = [threading.Thread(target=reader) for _ in range(2)]
        for th in writers + readers:
            th.start()
        for th in readers:
            th.join()
        stop.set()
        for th in writers:
            th.join()
        assert not errors, errors[:3]


def test_inlined_method_body_reads_inline_values() -> None:
    with _jit():
        # a zero-arg method on an ordinary class is method-cached and inlined; its body's self.attr reads are the same
        # instance-value cache, vstack-native. A miss inside the body is the inline deopt: ceval re-runs the whole call.
        class Order:
            def __init__(self, q, p):  # noqa: ANN001
                self.q = q
                self.p = p

            def total(self):  # noqa: ANN202
                return self.q * self.p

        def run(xs):  # noqa: ANN001, ANN202
            t = 0
            for o in xs:
                t += o.total()
            return t

        big = 10 ** 25
        xs = [Order(big + i, 3) for i in range(50)]
        expected = sum((big + i) * 3 for i in range(50))
        for _ in range(50):  # the callee runs hot first, so its own feedback exists when the caller tiers up
            Order(1, 2).total()
        md = _tier_up(run, xs)
        assert md.get('inlined'), md
        assert run(xs) == expected

        unset = Order(1, 2)
        del unset.q
        with pytest.raises(AttributeError):
            run([unset])

        replaced = Order(1, 2)
        replaced.__dict__ = {'q': 5, 'p': 7}
        assert run([replaced]) == 35

        shadowing = Order(1, 2)
        shadowing.total = lambda: 'instance'  # type: ignore[method-assign]
        with pytest.raises(TypeError):
            run([shadowing])  # 0 + 'instance' - the instance attribute was called, as in the interpreter

        assert run(xs) == expected


def _make_slotted():  # noqa: ANN202
    class Vec:
        __slots__ = ('x', 'y')

        def __init__(self, x, y):  # noqa: ANN001
            self.x = x
            self.y = y

    def read(v):  # noqa: ANN001, ANN202
        return v.x, v.y

    return Vec, read


def test_slot_reads_are_cached_and_every_miss_falls_back() -> None:
    # CPython's LOAD_ATTR_SLOT (docs/42): type version guard, member read, try-incref; misses take the generic getattr
    with _jit():
        vec, read = _make_slotted()
        big = 10 ** 30
        md = _tier_up(read, vec(1, big))
        entries = list((md.get('attr_cache') or {}).values())
        assert len(entries) == 2 and all(e.is_slot for e in entries), entries
        for i in range(50):
            assert read(vec(i, big + i)) == (i, big + i)

        unset = vec.__new__(vec)
        unset.x = 1
        with pytest.raises(AttributeError):
            read(unset)

        sub = type('Sub', (vec,), {'__slots__': ('z',)})
        assert read(sub(3, 4)) == (3, 4)

        v = vec(5, 6)
        vec.y = property(lambda self: 'shadowed')  # a class attribute replaces the member: the version moves
        assert read(v) == (5, 'shadowed')


def test_slot_with_dict_member_wins() -> None:
    with _jit():
        class Both:
            __slots__ = ('x', '__dict__')

            def __init__(self, x):  # noqa: ANN001
                self.x = x

        def read(b):  # noqa: ANN001, ANN202
            return b.x

        _tier_up(read, Both(1))
        b = Both(2)
        b.__dict__['x'] = 'from-dict'  # a member descriptor is a data descriptor: the slot still wins
        assert read(b) == 2


def test_slot_values_replaced_by_other_threads() -> None:
    with _jit():
        vec, read = _make_slotted()
        _tier_up(read, vec(1, 2))
        shared = [vec([0], (0,)) for _ in range(8)]
        stop = threading.Event()
        errors: list = []

        def writer() -> None:
            n = 0
            while not stop.is_set():
                for v in shared:
                    n += 1
                    v.x = [n]
                    v.y = (n,)

        def reader() -> None:
            try:
                while not stop.is_set():
                    for v in shared:
                        x, y = read(v)
                        if not (isinstance(x, list) and isinstance(y, tuple)):
                            errors.append((x, y))
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        threads = [threading.Thread(target=writer) for _ in range(2)]
        threads += [threading.Thread(target=reader) for _ in range(2)]
        for t in threads:
            t.start()
        time.sleep(1.0)
        stop.set()
        for t in threads:
            t.join()
        assert not errors, errors[:3]


def test_store_attr_instance_values_and_every_miss() -> None:
    # CPython's STORE_ATTR_INSTANCE_VALUE (docs/43): planned from the owner's recorded type; each guard miss is the
    # generic setattr, and the result - values and their insertion order - must be the interpreter's.
    with _jit():
        point, _ = _make()

        def bump(p, v):  # noqa: ANN001, ANN202
            p.x = v
            p.y = v + 1
            return p

        md = _tier_up(bump, point(0, 0), 1)
        assert len(md.get('store_cache') or {}) == 2, md.get('store_cache')
        assert all(e.kind == 'values' for e in md['store_cache'].values())
        p = bump(point(0, 0), 5)
        assert (p.x, p.y) == (5, 6)

        q = point(1, 2)
        del q.x                       # the slot becomes NULL: a store re-adds it at the END of the insertion order
        bump(q, 7)
        assert list(vars(q)) == ['y', 'x'] and (q.x, q.y) == (7, 8)

        r = point(1, 2)
        _ = r.__dict__                # a materialized dict: the guard misses, the generic path writes the dict
        bump(r, 9)
        assert vars(r) == {'x': 9, 'y': 10}

        s = point(1, 2)
        s.__dict__ = {'z': 0}         # a replaced dict
        bump(s, 3)
        assert vars(s) == {'z': 0, 'x': 3, 'y': 4}

        sub = type('Sub', (point,), {})
        assert vars(bump(sub(0, 0), 2)) == {'x': 2, 'y': 3}

        seen: list = []
        point.y = property(lambda self: 'p', lambda self, v: seen.append(v))  # a data descriptor: the version moves
        t = bump(point.__new__(point), 4)
        assert seen == [5] and t.x == 4


def test_store_attr_slots() -> None:
    with _jit():
        vec, _ = _make_slotted()

        def setx(v, x):  # noqa: ANN001, ANN202
            v.x = x
            return v

        md = _tier_up(setx, vec(0, 0), 1)
        assert [e.kind for e in (md.get('store_cache') or {}).values()] == ['slot']
        big = 10 ** 30
        for i in range(20):
            assert setx(vec(0, 0), big + i).x == big + i
        unset = vec.__new__(vec)
        assert setx(unset, 3).x == 3      # storing into an unset slot
        sub = type('Sub', (vec,), {'__slots__': ()})
        assert setx(sub(1, 2), 5).x == 5


def test_store_attr_concurrent_writers() -> None:
    # several threads storing through the cache into shared instances while others read: every read sees a whole value
    # some writer stored, and nothing leaks or double-frees (the old values are released after unlocking)
    with _jit():
        point, read = _make()

        def store(p, v):  # noqa: ANN001, ANN202
            p.x = v
            p.y = (v,)

        _tier_up(store, point(0, 0), [0])
        _tier_up(read, point(0, 0))
        shared = [point([0], (0,)) for _ in range(8)]
        stop = threading.Event()
        errors: list = []

        def writer() -> None:
            n = 0
            while not stop.is_set():
                for p in shared:
                    n += 1
                    store(p, [n])

        def reader() -> None:
            try:
                while not stop.is_set():
                    for p in shared:
                        x, y = read(p)
                        if not (isinstance(x, list) and isinstance(y, tuple)):
                            errors.append((x, y))
            except Exception as e:  # noqa: BLE001
                errors.append(e)

        threads = [threading.Thread(target=writer) for _ in range(3)]
        threads += [threading.Thread(target=reader) for _ in range(2)]
        for t in threads:
            t.start()
        time.sleep(1.0)
        stop.set()
        for t in threads:
            t.join()
        assert not errors, errors[:3]


_DEFAULTS_SRC = """
import enum

class State(enum.Enum):
    NEW = 1
    READY = 2

class Pipe:
    depth = 0                 # a class default of an immutable type (int), shadowed by the instance value
    state = State.NEW         # one whose own type is mutable (an enum class): guarded by that type's version too
    LIMIT = 7                 # class constants read through the instance, set on no instance
    FLAG = False
    KINDS = frozenset({int})

    def __init__(self, depth, state):
        self.depth = depth
        self.state = state

def read_defaults(p):
    return p.depth, p.state

def read_constants(p):
    return p.LIMIT, p.FLAG, p.KINDS

def sum_limit(p, n):
    s = 0
    for i in range(n):
        s += p.LIMIT
    return s
"""


def _defaults() -> dict:
    ns: dict = {}
    exec(compile(_DEFAULTS_SRC, '<defaults>', 'exec'), ns)  # noqa: S102
    return ns


def test_instance_values_shadowing_class_defaults() -> None:
    # CPython's `shadow` case (docs/52): a class attribute that is not a data descriptor loses to an instance value of
    # the name, so the instance-value cache applies - the slot being set is its guard. A default of a mutable type (an
    # enum member) could become a data descriptor through its own class, so that type's version is guarded as well.
    with _jit():
        ns = _defaults()
        pipe, state, read = ns['Pipe'], ns['State'], ns['read_defaults']
        md = _tier_up(read, pipe(3, state.READY))
        cache = md.get('attr_cache') or {}
        assert len(cache) == 2, md
        by_version = sorted(cache.values(), key=lambda e: e.descr_version)
        # both defaults ride along as the empty slot's answer; the enum member's type is guarded (its version), the
        # int's is immutable (0)
        assert by_version[0].descr_addr == id(0) and by_version[0].descr_version == 0 and by_version[0].fallback
        assert by_version[1].descr_addr == id(state.NEW) and by_version[1].descr_version and by_version[1].fallback
        new, ready = state.NEW, state.READY  # (taken now: a __get__ on the class below would answer for these too)
        p = pipe(5, ready)
        assert read(p) == (5, ready)
        bare = pipe.__new__(pipe)  # no instance values of the names: the class defaults, through the generic path
        assert read(bare) == (0, new)
        # the enum class gains a __get__: a non-data descriptor, the instance value still wins; then a __set__ too:
        # its members are data descriptors now and win over the instance values (the default's type version moved)
        state.__get__ = lambda self, obj, owner=None: ('got', self)
        assert read(p) == (5, ready)
        state.__set__ = lambda self, obj, value: None
        assert read(p) == (5, ('got', new))
        del state.__set__, state.__get__
        assert read(p) == (5, ready)
        pipe.depth = property(lambda self: 'prop')  # a data descriptor on the owner: that version moves
        assert read(p) == ('prop', ready)


def test_class_constants_through_an_instance() -> None:
    # CPython's LOAD_ATTR_NONDESCRIPTOR_WITH_VALUES (docs/52), with a new reference to the pinned value: identity,
    # balance, and every way the guards fail - an instance gaining the name (the shared keys move), the class rebinding
    # it (its version moves), an instance whose inline values were detached.
    with _jit():
        ns = _defaults()
        pipe, state, read = ns['Pipe'], ns['State'], ns['read_constants']
        p = pipe(1, state.NEW)
        md = _tier_up(read, p)
        assert len(md.get('class_value_cache') or {}) == 3, md
        kinds = pipe.KINDS
        assert read(p) == (7, False, kinds) and read(p)[2] is kinds
        before = sys.getrefcount(kinds)
        for _ in range(500):
            read(p)
        assert sys.getrefcount(kinds) == before
        q = pipe(2, state.NEW)
        q.FLAG = True  # an instance attribute of the name: no instance can hit any more; both answers stay right
        assert read(q) == (7, True, kinds) and read(p) == (7, False, kinds)
        pipe.KINDS = frozenset()  # the class rebinds it
        assert read(p)[2] == frozenset()
        r = pipe(3, state.NEW)
        r.__dict__ = {'LIMIT': 99}  # values detached into a real dict
        assert read(r) == (99, False, frozenset())
        # a read inside a carried int loop (the miss path flushes and deopts there)
        total = ns['sum_limit']
        md = _tier_up(total, p, 50)
        assert md.get('loop_carried') and md.get('class_value_cache'), md
        assert total(p, 50) == 350
        pipe.LIMIT = 10 ** 30
        assert total(p, 3) == 3 * 10 ** 30


_CLASS_SRC = """
import enum

class Color(enum.Enum):
    RED = 1
    BLUE = 2

class Outer:
    LIMIT = 3
    class Inner:
        pass
    State = Color
    def helper(self):
        return 'helper'

class Pipe:
    _invalidated = False            # a plain class default: most instances never set it, a few do
    def __init__(self, invalidate=False):
        self.n = 0
        if invalidate:
            self._invalidated = True

def read_class(cls):
    return cls.LIMIT, cls.Inner, cls.State, cls.helper

from paal.utils.check import check  # import-bound: the plain-form read (docs/52)

def star_call(xs):
    out = []
    for x in xs:
        out.append(check.not_none(*(x,)))  # CALL_FUNCTION_EX consumes the pair: no self slot, so no fusion
    return out

def read_member(color_cls):
    return color_cls.RED

def read_nested():
    return Outer.State.BLUE

def invalidated(p):
    return p._invalidated
"""


def _classes() -> dict:
    ns: dict = {}
    exec(compile(_CLASS_SRC, '<classes>', 'exec'), ns)  # noqa: S102
    return ns


def test_class_receivers() -> None:
    # CPython's LOAD_ATTR_CLASS (docs/52): the receiver is the class itself, recorded as such by feedback; a nested
    # class, a constant, a function read on its class, an enum member (its type mutable: that type's version guarded
    # too, where CPython gives up). Misses: another class, the class rebinding the name, an instance instead.
    with _jit():
        ns = _classes()
        outer, color, read = ns['Outer'], ns['Color'], ns['read_class']
        md = _tier_up(read, outer)
        assert len(md.get('class_attr_cache') or {}) == 4, md
        assert read(outer) == (3, outer.Inner, color, outer.helper)
        inner = outer.Inner
        for _ in range(5):  # (a window no compile lands in: a re-tier pins the class and the helper once more)
            wait_jit_idle()
            retired = get_code_state(read)['retired']
            before = sys.getrefcount(inner), sys.getrefcount(outer.helper)
            for _ in range(500):
                read(outer)
            if get_code_state(read)['retired'] == retired:
                break
        assert (sys.getrefcount(inner), sys.getrefcount(outer.helper)) == before

        class Other:
            LIMIT, Inner, State, helper = 9, int, str, len

        assert read(Other) == (9, int, str, len)  # another class: the version differs
        outer.LIMIT = 4  # the class rebinds a name: its version moves
        assert read(outer) == (4, inner, color, outer.helper)
        got = read(outer())  # an instance receiver: the generic path, a bound method in the last place
        assert got[:3] == (4, inner, color) and got[3].__func__ is outer.helper

        md = _tier_up(ns['read_member'], color)
        assert md.get('class_attr_cache'), md
        assert ns['read_member'](color) is color.RED
        md = _tier_up(ns['read_nested'])
        assert len(md.get('class_attr_cache') or {}) == 2, md  # Outer.State, then .BLUE on the enum class
        assert ns['read_nested']() is color.BLUE


def test_a_star_call_after_a_plain_method_read_is_not_fused() -> None:
    # `self._lock.__exit__(*args)` (threading.Condition) deadlocked the test suite when the fused pair met
    # CALL_FUNCTION_EX, whose second slot is not a self slot (docs/52): the receiver was dropped
    with _jit():
        ns = _classes()
        md = _tier_up(ns['star_call'], [1, 2, 3])
        assert md.get('fused_nulls') is None, md
        assert ns['star_call']([4, 5]) == [4, 5]
        with pytest.raises(ValueError, match='None'):
            ns['star_call']([None])


def test_a_class_default_answers_for_the_empty_slot() -> None:
    # `_invalidated = False` on the class, True on the few instances that set it (docs/52): one instance-value cache
    # serves both - the slot when set, the pinned default when not - and no read takes the generic path
    with _jit():
        ns = _classes()
        pipe, read = ns['Pipe'], ns['invalidated']
        plain, flagged = pipe(), pipe(invalidate=True)
        md = _tier_up(read, plain)
        entry = next(iter((md.get('attr_cache') or {}).values()), None)
        assert entry is not None and entry.fallback and entry.descr_addr == id(False), md
        assert read(plain) is False and read(flagged) is True
        plain._invalidated = True
        assert read(plain) is True
        del plain._invalidated
        assert read(plain) is False
        pipe._invalidated = None  # the class rebinds the default: the version moves
        assert read(plain) is None and read(flagged) is True


_PROPERTY_SRC = """
import enum

from paal.utils.check import check

class Ref:
    def __init__(self, p, n=3):
        self._p = p
        self._n = n

    @property
    def pipeline(self):       # the real program's shape: a checked read of an instance value, through a global
        return check.not_none(self._p)

    @property
    def doubled(self):
        return self._n * 2

    @property
    def loud(self):
        print('side effect')  # a call the body cannot splice: not pure, never planned
        return self._n

class Mode(enum.Enum):
    OFF = 0
    ON = 1

class Switch:
    _mode = Mode.OFF           # an enum default (a mutable type): the body's read guards that type's version too
    def __init__(self, mode=None):
        if mode is not None:
            self._mode = mode
    @property
    def mode(self):
        return self._mode

def read(r):
    return r.pipeline, r.doubled

def read_mode(s):
    return s.mode

def read_loud(r):
    return r.loud

def sum_doubled(rs):
    s = 0
    for r in rs:
        s = s + r.doubled
    return s
"""


def _properties() -> dict:
    ns: dict = {}
    exec(compile(_PROPERTY_SRC, '<properties>', 'exec'), ns)  # noqa: S102
    return ns


def test_property_getters_are_spliced() -> None:
    # CPython's LOAD_ATTR_PROPERTY, inlined (docs/52): the getter's body at the read, guarded by the type's version
    # (a property is a data descriptor: nothing on the instance shadows it); its deopt re-runs the read in the
    # interpreter, so a raise inside the getter has the getter's frame; replacing the property takes over; a getter
    # with a side effect is not pure and keeps the generic path
    ns = _properties()
    ref, read = ns['Ref'], ns['read']
    # (before the session: at threshold 1, dis and the regex compiler would be compiled too - sre_parse._parse alone
    # takes the JIT thread half a minute - and the queue would starve the functions under test)
    offsets = {i.argval: i.offset for i in dis.get_instructions(read) if i.opname == 'LOAD_ATTR'}
    re.compile('None')
    with _jit():
        r = ref('P')
        md = _tier_up(read, r)
        for _ in range(8):  # the getters' own feedback fills in after their first compile: the bounded re-tiers
            if len(md.get('properties') or ()) == 2:
                break
            for _ in range(80):
                read(r)
            wait_jit_idle()
            md = dict(get_compiled_metadata(read) or {})
        # both getters are spliced: `pipeline`'s body has the plain-form method read `check.not_none` - the fused
        # shape, inside a body since docs/53 - with the raise as its cold path
        spliced = set(md.get('properties') or ())
        assert spliced == {offsets['doubled'], offsets['pipeline']}, (spliced, offsets)
        assert read(r) == ('P', 6)
        base = get_code_state(read)['deopts']
        before = sys.getrefcount(r), sys.getrefcount(r._p)
        for _ in range(300):
            assert read(r) == ('P', 6)
        assert get_code_state(read)['deopts'] == base
        assert (sys.getrefcount(r), sys.getrefcount(r._p)) == before
        with pytest.raises(ValueError, match='None') as info:
            read(ref(None))
        assert [f.name for f in traceback.extract_tb(info.value.__traceback__)][1:3] == ['read', 'pipeline']
        md = _tier_up(ns['read_loud'], r)
        assert not md.get('properties'), md
        assert ns['read_loud'](r) == 3

        rs = [ref('x', 2)] * 10
        md = _tier_up(ns['sum_doubled'], rs)
        assert ns['sum_doubled'](rs) == 40

        ref.doubled = property(lambda self: 'replaced')  # the type's version moves: the new getter, generically
        assert read(r) == ('P', 'replaced')

        # a getter over an enum-defaulted field (the real program's `state`): the body's read pins the default and
        # guards its type; an instance without the value misses (the inline deopt) to the class default
        switch, mode, read_mode = ns['Switch'], ns['Mode'], ns['read_mode']
        on, off = mode.ON, mode.OFF
        md = _tier_up(read_mode, switch(on))
        for _ in range(8):
            if md.get('properties'):
                break
            for _ in range(80):
                read_mode(switch(on))
            wait_jit_idle()
            md = dict(get_compiled_metadata(read_mode) or {})
        assert md.get('properties'), md
        assert read_mode(switch(on)) is on and read_mode(switch()) is off
        base = get_code_state(read_mode)['deopts']
        for _ in range(50):
            assert read_mode(switch()) is off  # the unset instance reads the class default inside the body: no deopt
        assert get_code_state(read_mode)['deopts'] == base
        # balanced references - measured in a window no recompile lands in: each compile's metadata pins the default
        # (docs/50's bounded retention), so a re-tier inside the window would show as drift
        for _ in range(4):
            wait_jit_idle()
            retired = get_code_state(read_mode)['retired']
            off_refs = sys.getrefcount(off)
            for _ in range(200):
                read_mode(switch(on))
                read_mode(switch())
            if get_code_state(read_mode)['retired'] == retired:
                assert sys.getrefcount(off) == off_refs
                break
        else:
            pytest.fail('a compile landed in every window')
        mode.__get__ = lambda self, obj, owner=None: ('got', self)
        mode.__set__ = lambda self, obj, value: None  # the default's type: a data descriptor now, it wins
        assert read_mode(switch(on)) == ('got', off)


def test_a_plain_method_read_fused_across_a_branch() -> None:
    # `check.state(a and b)` (docs/53): the `and` branches between the read and its CALL; both arms reach the CALL
    # with the pair below them, so the read is fused all the same - and a raise inside the spliced body is right
    ns: dict = {}
    exec(compile(
        'from paal.utils.check import check\n'
        'def both(xs):\n'
        '    n = 0\n'
        '    for a, b in xs:\n'
        '        check.state(a is not None and b > 0)\n'
        '        n += 1\n'
        '    return n\n', '<fused-branch>', 'exec'), ns)  # noqa: S102
    with _jit():
        md = _tier_up(ns['both'], [(1, 2), (3, 4)] * 10)
        assert md.get('fused_nulls'), md
        assert ns['both']([(1, 2)] * 5) == 5
        with pytest.raises(ValueError, match='State'):
            ns['both']([(1, 2), (None, 1)])
        with pytest.raises(ValueError, match='State'):
            ns['both']([(1, 0)])


_WEAKREF_SRC = """
import weakref

from paal.utils.check import check

class Pipe:
    pass

class Ctx:
    def __init__(self, pipe):
        self.__ref = weakref.ref(pipe)
        self.n = 1

    @property
    def pipeline(self):          # the real program's `_pipeline` / `_p`: a checked weakref call
        return check.not_none(self.__ref())

    @property
    def maybe(self):             # the weakref call alone
        return self.__ref()

def read(c):
    return c.pipeline

def read_maybe(c):
    return c.maybe
"""


def test_a_weakref_call_inside_a_spliced_getter() -> None:
    # docs/53: a body may call a weakref (PyWeakref_GetRef in C, no Python) and read a method in the plain form fused
    # with its PUSH_NULL (`check.not_none`, its raise the cold path); the instance value is read in the method form
    # (`self.__ref()`), CPython's NULL pushed above it. Results, the dead referent, the raise, and balance.
    ns: dict = {}
    exec(compile(_WEAKREF_SRC, '<weakref-getter>', 'exec'), ns)  # noqa: S102
    pipe = ns['Pipe']()
    c = ns['Ctx'](pipe)
    with _jit():
        for name in ('read', 'read_maybe'):
            fn = ns[name]
            md = _tier_up(fn, c)
            for _ in range(8):
                if md.get('properties'):
                    break
                for _ in range(80):
                    fn(c)
                wait_jit_idle()
                md = dict(get_compiled_metadata(fn) or {})
            assert md.get('properties'), (name, md)
            assert fn(c) is pipe
            base = get_code_state(fn)['deopts']
            before = sys.getrefcount(pipe), sys.getrefcount(c)
            for _ in range(200):
                assert fn(c) is pipe
            assert get_code_state(fn)['deopts'] == base
            assert (sys.getrefcount(pipe), sys.getrefcount(c)) == before
        dead = ns['Ctx'](ns['Pipe']())  # its referent is gone
        assert ns['read_maybe'](dead) is None
        with pytest.raises(ValueError, match='None') as info:
            ns['read'](dead)
        assert [f.name for f in traceback.extract_tb(info.value.__traceback__)][1:3] == ['read', 'pipeline']


_WALRUS_SRC = """
import weakref

class Ref:
    def __init__(self, ctx):
        self.ctx = ctx

class Ctx:
    def __init__(self):
        self.__ref_ref = None
        self.a = 7

    @property
    def ref(self):        # the real program's `ref`: two walrus temporaries, a weakref call, a cold tail that rebuilds
        if (ref_ref := self.__ref_ref) is not None and (ref := ref_ref()) is not None:
            return ref
        ref = Ref(self)
        self.__ref_ref = weakref.ref(ref)
        return ref

    @property
    def first(self):      # a walrus over a plain value
        if (x := self.a) is not None:
            return x
        return 0

def read_ref(c):
    return c.ref

def read_first(c):
    return c.first
"""


def test_walrus_temporaries_inside_a_spliced_getter() -> None:
    # docs/53: a body's locals beyond its arguments (walrus temporaries, each stored once) live in the scratch frame -
    # NULL at entry, released at the end and on a deopt. The dead referent takes the cold tail through the deopt once
    # and the rebuilt Ref is answered from then on; references balanced throughout.
    ns: dict = {}
    exec(compile(_WALRUS_SRC, '<walrus-getter>', 'exec'), ns)  # noqa: S102
    c = ns['Ctx']()
    keep = c.ref  # the cold tail ran once: the weakref answers now
    assert c.ref is keep
    with _jit():
        for name, want in (('read_ref', keep), ('read_first', 7)):
            fn = ns[name]
            md = _tier_up(fn, c)
            for _ in range(8):
                if md.get('properties'):
                    break
                for _ in range(80):
                    fn(c)
                wait_jit_idle()
                md = dict(get_compiled_metadata(fn) or {})
            assert md.get('properties'), (name, md)
            assert fn(c) == want
            base = get_code_state(fn)['deopts']
            before = sys.getrefcount(keep), sys.getrefcount(c)
            for _ in range(200):
                assert fn(c) == want
            assert get_code_state(fn)['deopts'] == base
            assert (sys.getrefcount(keep), sys.getrefcount(c)) == before
        del keep
        gc.collect()
        r2 = ns['read_ref'](c)
        assert type(r2).__name__ == 'Ref' and ns['read_ref'](c) is r2
        before = sys.getrefcount(r2), sys.getrefcount(c)
        for _ in range(200):
            assert ns['read_ref'](c) is r2
        assert (sys.getrefcount(r2), sys.getrefcount(c)) == before


_CLASS_ATTR_SRC = """
import enum

class IoPipeline:
    class State(enum.Enum):
        NEW = 'new'
        READY = 'ready'

    class K:
        LIMIT = 10

    def __init__(self):
        self._state = IoPipeline.State.READY
        self.n = 3

    @property
    def is_ready(self):        # the real program's is_ready: a global, then two class-receiver reads (an Enum class)
        return self._state is IoPipeline.State.READY

    @property
    def under(self):           # a plain nested class's constant, reassigned later
        return self.n < IoPipeline.K.LIMIT

def read_ready(p):
    return p.is_ready

def read_under(p):
    return p.under
"""


def test_class_receiver_reads_inside_a_spliced_getter() -> None:
    # docs/53: a body's LOAD_ATTR whose receiver was one class, itself, is planned as a caller's is (docs/52) - the
    # class at its version, a mutable metaclass at its version, an enum member at its type's version - with the inline
    # deopt as its miss. Reassigning the constant moves the class's version: the read answers the new value.
    ns: dict = {}
    exec(compile(_CLASS_ATTR_SRC, '<class-attr-getter>', 'exec'), ns)  # noqa: S102
    p = ns['IoPipeline']()
    ready = ns['IoPipeline'].State.READY
    with _jit():
        for name in ('read_ready', 'read_under'):
            fn = ns[name]
            md = _tier_up(fn, p)
            for _ in range(16):  # (the re-tiers' fuses grow - docs/50 - and which compile lands first is the thread's)
                if md.get('properties'):
                    break
                for _ in range(200):
                    fn(p)
                wait_jit_idle()
                md = dict(get_compiled_metadata(fn) or {})
            assert md.get('properties'), (name, md)
            assert fn(p) is True
            for _ in range(5):
                # (a re-tier landing inside the window pins the member once more - a reference the new compile's
                # keepalive holds, not a leak: measure a window no compile landed in)
                wait_jit_idle()
                retired = get_code_state(fn)['retired']
                base = get_code_state(fn)['deopts']
                before = sys.getrefcount(p), sys.getrefcount(ready)
                for _ in range(200):
                    assert fn(p) is True
                if get_code_state(fn)['retired'] == retired:
                    break
            assert get_code_state(fn)['deopts'] == base
            assert (sys.getrefcount(p), sys.getrefcount(ready)) == before
        ns['IoPipeline'].K.LIMIT = 2
        assert ns['read_under'](p) is False
        p._state = ns['IoPipeline'].State.NEW
        assert ns['read_ready'](p) is False
