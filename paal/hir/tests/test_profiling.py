# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
What this engine records of running code, and how it reads back (paal.hir.profiling, docs/84): the store, each
kind of profiling from the code that records it to the answer a compile gets, the answers in the terms the lifter
and the shared site planners ask in - and that a new kind is one class.
"""
import gc
import typing as ta
import weakref

import pytest

from ...bytecode.decoding import DecodedInstr
from ...bytecode.decoding import decode
from ...mir.nodes import Ty
from ..ir.values import Value
from ..lowering.assets import RuntimeAssets
from ..lowering.mirstate import MirEmitter
from ..profiling import probes
from ..profiling.kinds.callees import Callee
from ..profiling.kinds.callees import Callees
from ..profiling.kinds.operand_types import OperandTypes
from ..profiling.kinds.operand_types import Seen
from ..profiling.kinds.receivers import Receiver
from ..profiling.kinds.receivers import Receivers
from ..profiling.probes import Lookup
from ..profiling.probes import Probe
from ..profiling.profile import EmptyProfile
from ..profiling.reading import RecordedProfile
from ..profiling.reading import SiteReadout
from ..profiling.store import ProfileStore
from ..testing import hir_session
from ..testing import record


##


def _offsets(fn, opname: str) -> list[int]:
    return [i.offset for i in decode(fn.__code__).instrs if i.opinfo.name == opname]


##
# the store


def test_a_stores_words_are_given_once_start_at_zero_and_stay_where_they_are() -> None:
    store = ProfileStore()
    first = store.words('a', 10, 2)
    assert store.read('a', 10) == (0, 0)
    assert store.words('a', 10, 2) == first  # (asked again: the same words)
    seen = {first}
    for offset in range(0, 2000, 2):  # (more than a block of them: the earlier ones do not move)
        seen.add(store.words('b', offset, 3))
    assert len(seen) == 1001 and store.words('a', 10, 2) == first
    assert store.read('a', 10) == (0, 0) and store.read('b', 4) == (0, 0, 0)
    assert store.read('a', 12) is None and store.read('c', 10) is None
    assert store.offsets('a') == [10] and len(store.offsets('b')) == 1000 and len(store) == 3002
    with pytest.raises(ValueError, match='has 2 words'):
        store.words('a', 10, 3)


##
# operand types


def added(a, b):
    return a + b


def negated(x, flag):
    if flag:
        return -x
    return not x


def test_operand_types_are_one_type_or_several_an_operand() -> None:
    at, = _offsets(added, 'BINARY_OP')
    with hir_session():
        profile = record(added, [(1, 2), (3, 4)])
        assert profile.read(OperandTypes, at) == (Seen(1, int), Seen(1, int))
        assert profile.operand_types(at) == (int, int)
        profile = record(added, [(1, 2), (1, 2.5), (1, 'x')])
        assert profile.read(OperandTypes, at) == (Seen(1, int), Seen(2))
        assert profile.operand_types(at) == (int, None)
        assert profile.operand_numbers(at) == (False, False)
        profile = record(added, [(1, 2), (1.5, 2.5)])
        assert profile.read(OperandTypes, at) == (Seen(2, number=True), Seen(2, number=True))
        assert profile.operand_types(at) == (None, None)
        assert profile.operand_numbers(at) == (True, True)
        profile = record(added, [(1, 2), (1.5, 2)])
        assert profile.read(OperandTypes, at) == (Seen(2, number=True), Seen(1, int))
        assert profile.operand_numbers(at) == (True, False)


def test_an_instruction_that_never_ran_says_so_and_one_not_watched_says_nothing() -> None:
    neg, = _offsets(negated, 'UNARY_NEGATIVE')
    with hir_session():
        profile = record(negated, [(1.5, False)])
    assert profile.read(OperandTypes, neg) == (Seen(0),)
    assert profile.operand_types(neg) == (None,)
    ret = _offsets(negated, 'RETURN_VALUE')[0]
    assert profile.read(OperandTypes, ret) is None and profile.operand_types(ret) is None
    assert EmptyProfile().operand_types(neg) is None


def test_a_type_gone_by_the_time_of_the_readout_is_one_type_that_resolves_to_none() -> None:
    at, = _offsets(added, 'BINARY_OP')

    def once():
        class Num:
            def __add__(self, other):
                return 1

        return Num(), 2

    with hir_session():
        store = record(added, [once], calls=1).store
        for _ in range(3):
            gc.collect()
        late = RecordedProfile(store)
        seen = late.read(OperandTypes, at)
    assert seen == (Seen(1, None), Seen(1, int))
    assert late.operand_types(at) == (None, int)


##
# receivers


class Point:
    def __init__(self, x):
        self.x = x


class Other:
    x = 7


class Third:
    x = 8


class Fourth:
    x = 9


class Fifth:
    x = 10


class Color:
    RED = 1


class Shade:
    RED = 2


def read_x(p):
    return p.x


def read_red(c):
    return c.RED


def test_receivers_are_up_to_four_types_or_one_class_itself() -> None:
    at, = _offsets(read_x, 'LOAD_ATTR')
    red, = _offsets(read_red, 'LOAD_ATTR')
    with hir_session():
        one = record(read_x, [(Point(1),), (Point(2),)])
        assert one.read(Receivers, at) == Receiver(1, Point)
        assert one.operand_types(at) == (Point,) and one.receiver(at) is None
        two = record(read_x, [(Point(1),), (Other(),), (Point(3),)])
        assert two.read(Receivers, at) == Receiver(2, Point, Other, types=(Point, Other))
        assert two.receiver_types(at) == (Point, Other) and two.receiver_pair(at) == (Point, Other)
        assert two.operand_types(at) == (None,)
        three = record(read_x, [(Point(1),), (Other(),), (Third(),)])
        assert three.read(Receivers, at) == Receiver(3, Point, Other, types=(Point, Other, Third))
        assert three.receiver_types(at) == (Point, Other, Third) and three.receiver_pair(at) is None
        four = record(read_x, [(Point(1),), (Other(),), (Third(),), (Fourth(),)])
        assert four.read(Receivers, at) == Receiver(4, Point, Other, types=(Point, Other, Third, Fourth))
        assert four.receiver_types(at) == (Point, Other, Third, Fourth)
        five = record(read_x, [(Point(1),), (Other(),), (Third(),), (Fourth(),), (Fifth(),)])
        assert five.read(Receivers, at) == Receiver(5, Point, Other, types=(Point, Other, Third, Fourth, Fifth))
        assert five.receiver_types(at) == (Point, Other, Third, Fourth, Fifth)

        class Sixth:
            x = 6

        class Seventh:
            x = 7

        six = record(read_x, [(Point(1),), (Other(),), (Third(),), (Fourth(),), (Fifth(),), (Sixth(),)])
        assert six.read(Receivers, at) == Receiver(6, Point, Other, types=(Point, Other, Third, Fourth, Fifth, Sixth))
        assert six.receiver_types(at) == (Point, Other, Third, Fourth, Fifth, Sixth)
        seven = record(
            read_x, [(Point(1),), (Other(),), (Third(),), (Fourth(),), (Fifth(),), (Sixth(),), (Seventh(),)])
        assert seven.read(Receivers, at) == Receiver(7, Point, Other, types=(Point, Other, Third, Fourth, Fifth))
        assert seven.receiver_types(at) is None
        assert seven.receiver_sample_types(at) == (Point, Other, Third, Fourth, Fifth)
        itself = record(read_red, [(Color,), (Color,)])
        assert itself.read(Receivers, red) == Receiver(1, type, itself=Color)
        assert itself.receiver(red) is Color and itself.operand_types(red) == (type,)
        classes = record(read_red, [(Color,), (Shade,)])
        assert classes.read(Receivers, red) == Receiver(2, itself_classes=(Color, Shade))
        assert classes.receiver(red) is None and classes.receiver_classes(red) == (Color, Shade)
        many_cls = [type(f'C{i}', (), {'red': i}) for i in range(7)]
        many_classes = record(read_red, [(c,) for c in many_cls])
        assert many_classes.read(Receivers, red) == Receiver(7) and many_classes.receiver_classes(red) is None
        mixed = record(read_red, [(Color,), (Color(),)])
        assert mixed.read(Receivers, red) == Receiver(7)
        never = record(read_red, [])
        assert never.read(Receivers, red) == Receiver(0)


##
# callees


def helper(x):
    return x


class Callable:
    def __call__(self, x):
        return x

    def method(self, x):
        return x


def call(f, x):
    return f(x)


def test_what_a_call_called_is_recorded_by_what_stays_the_same() -> None:
    at, = _offsets(call, 'CALL')
    obj = Callable()
    target = weakref.ref(obj)
    with hir_session():
        record(helper, [(1,)])  # (the runtime knows the callee: a code object it holds resolves)
        record(Callable.method, [(obj, 1)])
        function = record(call, [(helper, 1), (helper, 2)]).read(Callees, at)
        assert function == Callee('function', code=helper.__code__)
        # a bound method is made anew at every read: what is recorded is its function's code
        bound = record(call, [lambda: (obj.method, 1), lambda: (obj.method, 2)]).read(Callees, at)
        assert bound == Callee('bound', code=Callable.method.__code__)
        builtin = record(call, [(len, 'ab'), (len, [1])]).read(Callees, at)
        assert builtin is not None and builtin.kind == 'builtin' and builtin.addr
        a_class = record(call, [(Point, 1), (Point, 2)]).read(Callees, at)
        assert a_class == Callee('class', cls=Point)
        instance = record(call, [(obj, 1), (Callable(), 2)])
        assert instance.read(Callees, at) == Callee('instance', cls=Callable)
        assert instance.called_instance(at) is Callable
        assert record(call, [(target,)]).read(Callees, at) == Callee('never')  # (a call that raised before it ran)
        several = record(call, [(helper, 1), (len, 'ab')])
        assert several.read(Callees, at) == Callee('several') and several.called_instance(at) is None


def call_none(f):
    return f()


def test_a_weakref_called_is_an_instance_of_its_type() -> None:
    at, = _offsets(call_none, 'CALL')
    obj = Callable()
    with hir_session():
        profile = record(call_none, [(weakref.ref(obj),), (weakref.ref(obj),)])
    assert profile.read(Callees, at) == Callee('instance', cls=weakref.ref)
    assert profile.called_instance(at) is weakref.ref


def test_a_function_the_runtime_does_not_hold_is_one_thing_that_does_not_resolve() -> None:
    at, = _offsets(call, 'CALL')

    def local(x):
        return x

    with hir_session():
        seen = record(call, [(local, 1), (local, 2)]).read(Callees, at)
    assert seen is not None and seen.kind == 'gone' and seen.addr == id(local.__code__)


##
# in the planners' terms


def planned(p, xs):
    return helper(p.x) + len(xs)


def test_the_readout_the_shared_planners_take_says_the_same_in_their_terms() -> None:
    code = decode(planned.__code__)
    attr, = _offsets(planned, 'LOAD_ATTR')
    calls = _offsets(planned, 'CALL')
    add, = _offsets(planned, 'BINARY_OP')
    with hir_session():
        record(helper, [(1,)])
        profile = record(planned, [(Point(1), [1, 2]), (Point(2), [])])
        sites = SiteReadout(profile, code).readout()
    assert sites[attr].op == 'LOAD_ATTR' and sites[attr].operands[0].is_monomorphic
    assert sites[attr].operands[0].type is Point
    assert sites[add].is_monomorphic and (sites[add].left.type, sites[add].right.type) == (int, int)
    first, second = (sites[at].operands[0] for at in calls)
    assert first.code is helper.__code__ and not first.bound
    assert second.builtin is len and second.c_function
    with hir_session():
        two = record(planned, [(Point(1), [1]), (Other(), [1])])
        owner = SiteReadout(two, code).readout()[attr].operands[0]
    assert owner.state == 'bimorphic' and (owner.type, owner.type2) == (Point, Other)


##
# a new kind


class Trips(Probe[int]):
    """How many times a loop went round (JUMP_BACKWARD): a count, of no operand."""

    name = 'test_trips'

    def watches(self, instr: DecodedInstr) -> ta.Sequence[int] | None:
        return () if instr.opinfo.name == 'JUMP_BACKWARD' else None

    def words(self, instr: DecodedInstr) -> int:
        return 1

    def record(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            seen: ta.Sequence[Value],
            words: int,
    ) -> None:
        b = mir.b
        w = b.copy(words)
        b.store(b.add(b.load(w, ty=Ty.L), 1), w, ty=Ty.L)

    def read(self, words: ta.Sequence[int], look: Lookup) -> int:
        return words[0]


def looped(n):
    t = 0
    for i in range(n):
        t += i
    return t


def test_a_new_kind_of_profiling_is_one_class(monkeypatch) -> None:
    # (registered for this test alone: what `@kind` does for a module of profiling.kinds)
    registry = dict(probes.kinds())
    monkeypatch.setattr(probes, '_KINDS', registry)
    probes.kind(Trips)
    assert 'test_trips' in probes.kinds() and probes.the(Trips).name == 'test_trips'
    back, = _offsets(looped, 'JUMP_BACKWARD')
    with hir_session():
        # recorded with every other kind, by a tier that records every kind there is
        profile = record(looped, [(5,), (3,)], calls=2)
        assert profile.read(Trips, back) == 2 * (5 + 3)
        assert profile.operand_types(_offsets(looped, 'BINARY_OP')[0]) == (int, int)
        # ... and alone
        alone = record(looped, [(4,)], probes=[probes.the(Trips)], calls=1)
        assert alone.read(Trips, back) == 4 and alone.store.offsets('operand_types') == []


def test_big_int_operand_profiling() -> None:
    """`OperandTypes` tags >= 2**60 (3+ digit) ints as `BIG_INT` while keeping 32-bit ints compact."""

    def mask_and(a, b):
        return a & b

    at, = _offsets(mask_and, 'BINARY_OP')
    with hir_session():
        # 32-bit unsigned ints (2 digits, < 2**59) stay compact (big_int=False)
        p_small = record(mask_and, [(0xFFFF_FFFF, 0x1234_5678), (42, 7)])
        assert p_small.operand_types(at) == (int, int)
        assert not p_small.operand_big_int(at)
        # 64-bit masks (3 digits, >= 2**60) immediately upgrade to big_int=True
        p_big = record(mask_and, [(42, 7), ((1 << 64) - 1, 0xFF)])
        assert p_big.operand_types(at) == (int, int)
        assert p_big.operand_big_int(at)
        # Transitioning big_int -> float still merges into NUMBER (not SEVERAL)

        def add_num(a, b):
            return a + b

        at_add, = _offsets(add_num, 'BINARY_OP')
        p_num = record(add_num, [((1 << 64) - 1, 1), (1.5, 2)])
        assert p_num.operand_numbers(at_add) == (True, False)


def test_impure_tuple_operand_and_callee_arg0_profiling() -> None:
    """
    Tuples containing elements with custom `__eq__`/`__hash__` must be tagged `IMPURE_TUPLE` in both
    `OperandTypes` (`d[k]`, `k in d`) and `Callees.arg0` (`d.get(k)`, `s.add(k)`) so pure-key fast paths are not
    speculated blindly and steady-state lookups incur zero deopts.
    """

    from ... import _rt
    from ..profiling.kinds.callees import Callees
    from ..profiling.kinds.operand_types import OperandTypes
    from ..testing import drive
    from ..testing import graph_of

    class _CustomKey:
        __slots__ = ('n',)

        def __init__(self, n: int) -> None:
            self.n = n

        def __hash__(self) -> int:
            return self.n

        def __eq__(self, other: object) -> bool:
            return isinstance(other, _CustomKey) and self.n == other.n

    def lookup_and_get(d, s, k):
        hit = k in d
        v = d[k]
        g = d.get(k, -1)
        s.add(k)
        return (hit, v + 1, g + 1, len(s))

    at_in, = _offsets(lookup_and_get, 'CONTAINS_OP')
    at_sub = _offsets(lookup_and_get, 'BINARY_OP')[0]
    calls = _offsets(lookup_and_get, 'CALL')
    at_get, at_add = calls[0], calls[1]

    pure_k = (1, 'a')
    impure_k = (1, _CustomKey(7))
    d_pure = {pure_k: 10}
    d_impure = {impure_k: 20}

    with hir_session():
        p_pure = record(lookup_and_get, [(d_pure, set(), pure_k)], calls=2)
        seen_sub_pure = p_pure.read(OperandTypes, at_sub)
        seen_in_pure = p_pure.read(OperandTypes, at_in)
        assert seen_sub_pure is not None and seen_sub_pure[1].cls is tuple and not seen_sub_pure[1].impure_tuple
        assert seen_in_pure is not None and seen_in_pure[0].cls is tuple and not seen_in_pure[0].impure_tuple
        c_get_pure = p_pure.read(Callees, at_get)
        c_add_pure = p_pure.read(Callees, at_add)
        assert c_get_pure is not None and c_get_pure.arg0_cls is tuple and not c_get_pure.arg0_impure_tuple
        assert c_add_pure is not None and c_add_pure.arg0_cls is tuple and not c_add_pure.arg0_impure_tuple

        p_imp = record(lookup_and_get, [(d_pure, set(), pure_k), (d_impure, set(), impure_k)], calls=2)
        seen_sub_imp = p_imp.read(OperandTypes, at_sub)
        seen_in_imp = p_imp.read(OperandTypes, at_in)
        assert seen_sub_imp is not None and seen_sub_imp[1].cls is tuple and seen_sub_imp[1].impure_tuple
        assert seen_in_imp is not None and seen_in_imp[0].cls is tuple and seen_in_imp[0].impure_tuple
        c_get_imp = p_imp.read(Callees, at_get)
        c_add_imp = p_imp.read(Callees, at_add)
        assert c_get_imp is not None and c_get_imp.arg0_cls is tuple and c_get_imp.arg0_impure_tuple
        assert c_add_imp is not None and c_add_imp.arg0_cls is tuple and c_add_imp.arg0_impure_tuple

    # Full optimizing compile must NOT speculate pure-key dict/set ops on impure tuple keys and must incur zero deopts.
    def lookup_loop(d, s, keys):
        tot = 0
        for k in keys:
            if k in d:
                tot += d[k] + d.get(k, 0)
            s.add(k)
        return tot + len(s)

    with hir_session():
        drive(lookup_loop, [lambda: (d_impure, set(), [(1, _CustomKey(7))])])
        g = graph_of(lookup_loop)
        assert 'DictGet' not in g and 'DictItem' not in g and 'SetAdd' not in g, g
        before = _rt.get_code_state(lookup_loop.__code__)['deopts']
        for _ in range(50):
            assert lookup_loop(d_impure, set(), [(1, _CustomKey(7)), (1, _CustomKey(7))]) == 81
        assert _rt.get_code_state(lookup_loop.__code__)['deopts'] - before == 0


def test_receivers_only_reprofile_multi_operand_sites() -> None:
    """
    Regression (docs/145 BUG-10): Vault reprofiling records only `Receivers` (not `OperandTypes`) on multi-operand
    sites (`CONTAINS_OP`, `BINARY_OP` SUBSCR, `LOAD_SUPER_ATTR`), causing `Profile.operand_types()` to return a
    1-tuple. Lifting those sites must not raise `IndexError` and must map the receiver type to the right operand.
    """

    from ..profiling.profile import Profile  # noqa: PLC0415
    from ..runtime.compiling import Inputs  # noqa: PLC0415
    from ..runtime.compiling import build_graph  # noqa: PLC0415
    from ..runtime.tiers import OPTIMIZING  # noqa: PLC0415

    class _ReceiversOnlyProfile(Profile):
        def __init__(self, table: dict[int, Receiver]) -> None:
            super().__init__()
            self._table = table

        def read(self, probe, offset: int):
            if probe is Receivers:
                return self._table.get(offset)
            return None

    class _Box:
        def __contains__(self, k):
            return k == 'a'

        def __getitem__(self, i):
            return i + 1

    class _SuperBase:
        def f(self, x):
            return x + 10

    class _SuperChild(_SuperBase):
        def f(self, x):
            return super().f(x) + 1

    def check_contains(k, h):
        return k in h

    def check_subscr(c, i):
        return c[i]

    in_off, = _offsets(check_contains, 'CONTAINS_OP')
    sub_off, = _offsets(check_subscr, 'BINARY_OP')
    sup_off, = _offsets(_SuperChild.f, 'LOAD_SUPER_ATTR')

    for target_cls in (dict, set, _Box):
        prof = _ReceiversOnlyProfile({in_off: Receiver(1, target_cls)})
        assert prof.operand_types(in_off) == (target_cls,)
        g = build_graph(check_contains.__code__, Inputs(tier=OPTIMIZING, profile=prof))
        assert g is not None

    for sub_cls in (dict, list, bytes, bytearray, _Box):
        prof = _ReceiversOnlyProfile({sub_off: Receiver(1, sub_cls)})
        assert prof.operand_types(sub_off) == (sub_cls,)
        g = build_graph(check_subscr.__code__, Inputs(tier=OPTIMIZING, profile=prof))
        assert g is not None

    prof_sup = _ReceiversOnlyProfile({sup_off: Receiver(1, _SuperChild)})
    assert prof_sup.operand_types(sup_off) == (_SuperChild,)
    g_sup = build_graph(_SuperChild.f.__code__, Inputs(tier=OPTIMIZING, profile=prof_sup))
    assert g_sup is not None
