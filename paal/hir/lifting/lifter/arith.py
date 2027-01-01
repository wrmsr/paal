"""Arithmetic, bitwise, slicing, and comparison lifting rules."""
import typing as ta

from .... import _rt
from ....bytecode.decoding import DecodedInstr
from ....utils import check
from ...ir.ops import BoolBitop
from ...ir.ops import BoolNot
from ...ir.ops import BoolOf
from ...ir.ops import BoolToInt
from ...ir.ops import ByteArrayExtend
from ...ir.ops import ByteArraySlice
from ...ir.ops import BytesConcat
from ...ir.ops import BytesEqual
from ...ir.ops import BytesSlice
from ...ir.ops import Compare
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstInt
from ...ir.ops import Dup
from ...ir.ops import FloatBinary
from ...ir.ops import FloatCompare
from ...ir.ops import GuardClassVersion
from ...ir.ops import GuardIs
from ...ir.ops import IntArithObj
from ...ir.ops import IntBinary
from ...ir.ops import IntBitop
from ...ir.ops import IntCompare
from ...ir.ops import IntCompareObj
from ...ir.ops import IntMask
from ...ir.ops import IntUnary
from ...ir.ops import IsSame
from ...ir.ops import IsTrue
from ...ir.ops import IsTypeVersion
from ...ir.ops import Length
from ...ir.ops import ListRepeat
from ...ir.ops import ListSlice
from ...ir.ops import PolyEq
from ...ir.ops import ReadGlobal
from ...ir.ops import SetBinop
from ...ir.ops import SetCompare
from ...ir.ops import StoreListSlice
from ...ir.ops import StrConcat
from ...ir.ops import StrEqual
from ...ir.ops import StrRepeat
from ...ir.ops import StrSlice
from ...ir.ops import TupleCompare
from ...ir.ops import TupleConcat
from ...ir.ops import TupleEqual
from ...ir.ops import TupleSlice
from ...ir.ops import UnboxIntIndex
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Phi
from ...ir.values import Value
from ..builtins import SUBSCR
from ..capabilities.coercer import ValueCoercer
from ..capabilities.constants import _ARITH
from ..capabilities.constants import _COMPACT_LIMIT
from ..capabilities.constants import _COMPARE
from ..capabilities.constants import _DUNDER_BINOPS
from ..capabilities.constants import _DUNDER_COMPARES
from ..capabilities.constants import _IDENTITY_EQ_TYPES
from ..capabilities.constants import _INT_ARITH
from ..capabilities.constants import _INT_ONLY_OPS
from ..capabilities.constants import _POLY_EQ_BUILTINS
from ..capabilities.constants import _POLY_EQ_CONTAINER_SKIP
from ..capabilities.constants import _POLY_EQ_SAME_SKIP
from ..capabilities.constants import _SET_BINOPS
from ..capabilities.constants import is_plain_ref_entry
from ..capabilities.effects import FrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
from ..inlining.common import LiftInstrFn
from ..plans import plan_dunder_method
from ..tracking import Entry
from ..tracking import State
from ..tracking import TypeFact
from ..tracking import type_in


if ta.TYPE_CHECKING:
    from ..builtins import BuiltinRules
    from ..inlining.core import Splicer
    from ..leaves import LeafRules


##


_SLICE_OPS: ta.Mapping[
    type,
    tuple[type[BytesSlice | ByteArraySlice | TupleSlice | ListSlice], bool],
] = frozendict({
    bytes: (BytesSlice, True),
    bytearray: (ByteArraySlice, True),
    tuple: (TupleSlice, True),
    list: (ListSlice, False),
})


def _is_i64_int_const(v: Value) -> bool:
    return (
        isinstance(v, Const) and
        type(v.obj) is int and
        -(1 << 63) <= v.obj < (1 << 63)
    )


def _is_num_or_plain_ref(entry: Entry) -> bool:
    return entry.value.rep in (Rep.INT, Rep.FLOAT) or is_plain_ref_entry(entry)


def _compact_nonneg_mask(entry: Entry) -> int | None:
    v = entry.value
    if isinstance(v, Const) and type(v.obj) is int and 0 <= v.obj < _COMPACT_LIMIT:
        return v.obj
    if isinstance(v, ConstInt) and 0 <= v.value < _COMPACT_LIMIT:
        return v.value
    return None


class ArithLifter:
    """Lifts binary ops, comparisons, and slice operations on behalf of `Lifter`."""

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            coercer: ValueCoercer,
            effects: FrameEffects,
            splicer: Splicer,
            builtins: BuiltinRules,
            leaves: LeafRules,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._coercer = coercer
        self._effects = effects
        self._splicer = splicer
        self._builtins = builtins
        self._leaves = leaves

    # static predicates

    @staticmethod
    def identity_const(entry: Entry, side: int) -> tuple[int, type, int] | None:
        if not isinstance(entry.value, Const):
            return None
        ct = type(entry.value.obj)
        if type_in(ct, _IDENTITY_EQ_TYPES):
            return side, ct, 0

        if getattr(ct, '__eq__', None) is object.__eq__ and getattr(ct, '__ne__', None) is object.__ne__:
            ver = _rt.type_version(ct)
            if ver:
                return side, ct, ver

        return None

    @staticmethod
    def is_plain_int_cmp(tp: type | None) -> bool:
        if tp is None:
            return False
        if tp is int or tp is bool:
            return True
        return (
            issubclass(tp, int) and
            getattr(tp, '__eq__', None) is int.__eq__ and
            getattr(tp, '__ne__', None) is int.__ne__ and
            getattr(tp, '__lt__', None) is int.__lt__ and
            getattr(tp, '__le__', None) is int.__le__ and
            getattr(tp, '__gt__', None) is int.__gt__ and
            getattr(tp, '__ge__', None) is int.__ge__
        )

    @staticmethod
    def is_big_int_val(v: Value) -> bool:
        if isinstance(v, (IntBitop, IntUnary, IntArithObj)):
            return True
        if isinstance(v, Const) and type(v.obj) is int and not (-_COMPACT_LIMIT < v.obj < _COMPACT_LIMIT):
            return True

        if isinstance(v, ReadGlobal) and type(v.globals) is dict:
            gval = dict.get(v.globals, v.global_name)
            if type(gval) is int and not (-_COMPACT_LIMIT < gval < _COMPACT_LIMIT):
                return True

        if isinstance(v, Phi):
            return any(
                isinstance(x, (IntBitop, IntUnary, IntArithObj)) or
                (
                    isinstance(x, Const) and
                    type(x.obj) is int and
                    not (-_COMPACT_LIMIT < x.obj < _COMPACT_LIMIT)
                )
                for x in v.incoming
            )

        return False

    @staticmethod
    def is_poly_eq_safe_cls(tp: type) -> bool:
        return (
            type_in(tp, _POLY_EQ_BUILTINS) or
            (
                getattr(tp, '__eq__', None) is object.__eq__ and
                getattr(tp, '__ne__', None) is object.__ne__
            )
        )

    @classmethod
    def can_poly_eq(cls, lt: type | None, rt: type | None) -> bool:
        if lt is not None and not cls.is_poly_eq_safe_cls(lt):
            return False
        if rt is not None and not cls.is_poly_eq_safe_cls(rt):
            return False
        if (
                (lt is None and type_in(rt, _POLY_EQ_CONTAINER_SKIP)) or
                (rt is None and type_in(lt, _POLY_EQ_CONTAINER_SKIP))
        ):
            return False
        if lt is not None and rt is not None:
            if lt is rt and type_in(lt, _POLY_EQ_SAME_SKIP):
                return False
            if (
                    ((lt is bytes or lt is bytearray) and (rt is bytes or rt is bytearray)) or
                    ((lt is set or lt is frozenset) and (rt is set or rt is frozenset)) or
                    ((lt is dict or lt is frozendict) and (rt is dict or rt is frozendict)) or
                    (
                        (lt is float or rt is float) and
                        (lt is int or lt is bool or lt is float) and
                        (rt is int or rt is bool or rt is float)
                    )
            ):
                return False
        return True

    @staticmethod
    def is_compact_entry(entry: Entry, st: State) -> bool:
        return (
            entry.value.rep is Rep.INT or
            entry.value in st.ints or
            (
                isinstance(entry.value, Const) and
                type(entry.value.obj) is int and
                -_COMPACT_LIMIT < entry.value.obj < _COMPACT_LIMIT
            )
        )

    # pair guarding

    def strs(self, left: Entry, right: Entry, state: FrameState) -> bool:
        """Hold two operands to being exactly strs - a guard for each not known to be one. False: not here."""

        return self.exact_pair(left, right, str, state)

    def exact_pair(
            self,
            left: Entry,
            right: Entry,
            cls: type,
            state: FrameState,
            *,
            rhs_cls: type | None = None,
    ) -> bool:
        """Hold two REF operands to being exact instances of `cls` (and optional `rhs_cls`). False if unguardable."""

        frames = self._frames
        r_cls = cls if rhs_cls is None else rhs_cls
        l_ver = _rt.type_version(cls)
        r_ver = l_ver if r_cls is cls else _rt.type_version(r_cls)
        if not l_ver or not r_ver or not is_plain_ref_entry(left) or not is_plain_ref_entry(right):
            return False

        for entry, want_cls, want_ver in (
                (left, cls, l_ver),
                (right, r_cls, r_ver),
        ):
            if frames.type_of(entry) is not want_cls:
                frames.guard_type(entry.value, want_cls, want_ver, state)

        return True

    def _finish_binary_num(self, left: Entry, right: Entry, result: Value, *, owned: bool = False) -> None:
        st = self._frames.state
        coercer = self._coercer
        del st.stack[-2:]
        coercer.release_number(left)
        coercer.release_number(right)
        st.stack.append(Entry(result, owned=owned))

    # binary ops

    def _polymorphic_number_binary(
            self,
            instr: DecodedInstr,
            op: str,
            left: Entry,
            right: Entry,
            lt: type | None,
            rt: type | None,
    ) -> bool:
        """Polymorphic `int | float` `+`, `-`, `*` preserving exact Python result type (`int` iff both `int`)."""

        graph = self._graph
        frames = self._frames
        coercer = self._coercer
        fver = _rt.type_version(float)
        if not fver:
            return False

        if any(not is_plain_ref_entry(e) for e, t in ((left, lt), (right, rt)) if t is None):
            return False

        same_val = (
            lt is None and
            rt is None and
            (
                left.value is right.value or
                (isinstance(right.value, Dup) and right.value.args[0] is left.value) or
                (isinstance(left.value, Dup) and left.value.args[0] is right.value)
            )
        )
        if lt is None and rt is None and not same_val:
            return self._poly_num_both_unknown(instr, op, left, right)

        arms: list[tuple[ta.Callable[[], Value] | None, ta.Callable[[], bool], str]] = []
        if lt is None:
            def cond_left() -> Value:
                graph.pin(float)
                return graph.emit(IsTypeVersion(args=[left.value], cls=float, version=fver))

            def arm_left_float() -> bool:
                st_arm = frames.state
                st_arm.types[left.value] = TypeFact(float, fver)
                if same_val:
                    st_arm.types[right.value] = TypeFact(float, fver)
                s = frames.frame_state(instr)
                al, ar = st_arm.stack[-2], st_arm.stack[-1]
                lv = coercer.float_of(al, float, s)
                rv = lv if same_val else coercer.number_val(ar, rt, s)
                res = graph.emit(FloatBinary(op=op, args=[lv, rv], state=s))
                self._finish_binary_num(al, ar, res)
                return True

            arms.append((cond_left, arm_left_float, f'num {op} lf'))

        if rt is None and not same_val:
            def cond_right() -> Value:
                graph.pin(float)
                return graph.emit(IsTypeVersion(args=[right.value], cls=float, version=fver))

            def arm_right_float() -> bool:
                st_arm = frames.state
                st_arm.types[right.value] = TypeFact(float, fver)
                s = frames.frame_state(instr)
                al, ar = st_arm.stack[-2], st_arm.stack[-1]
                lv = coercer.int_to_float(coercer.int_of(al, s))
                rv = coercer.float_of(ar, float, s)
                res = graph.emit(FloatBinary(op=op, args=[lv, rv], state=s))
                self._finish_binary_num(al, ar, res)
                return True

            arms.append((cond_right, arm_right_float, f'num {op} rf'))

        def arm_both_int() -> bool:
            st_arm = frames.state
            s = frames.frame_state(instr)
            al, ar = st_arm.stack[-2], st_arm.stack[-1]
            lv = coercer.int_of(al, s)
            rv = lv if same_val else coercer.int_of(ar, s)
            res = graph.emit(IntBinary(op=op, args=[lv, rv], state=s))
            self._finish_binary_num(al, ar, res)
            return True

        arms.append((None, arm_both_int, f'num {op} ii'))
        return self._splicer.split_polymorphic(arms, join_note=f'num {op} join')

    def _poly_num_both_unknown(
            self,
            instr: DecodedInstr,
            op: str,
            left: Entry,
            right: Entry,
    ) -> bool:
        graph = self._graph
        frames = self._frames
        coercer = self._coercer
        iver = _rt.type_version(int)
        if not iver:
            return False

        def cond_li() -> Value:
            return graph.emit(IsTypeVersion(args=[left.value], cls=int, version=iver))

        def cond_ri() -> Value:
            return graph.emit(IsTypeVersion(args=[right.value], cls=int, version=iver))

        def arm_ii() -> bool:
            st_arm = frames.state
            st_arm.types[left.value] = TypeFact(int, iver)
            st_arm.types[right.value] = TypeFact(int, iver)
            s = frames.frame_state(instr)
            al, ar = st_arm.stack[-2], st_arm.stack[-1]
            lv = coercer.int_of(al, s)
            rv = coercer.int_of(ar, s)
            res = graph.emit(IntBinary(op=op, args=[lv, rv], state=s))
            self._finish_binary_num(al, ar, res)
            return True

        def arm_ff() -> bool:
            st_arm = frames.state
            s = frames.frame_state(instr)
            al, ar = st_arm.stack[-2], st_arm.stack[-1]
            lv = coercer.number_val(al, None, s)
            rv = coercer.number_val(ar, None, s)
            res = graph.emit(FloatBinary(op=op, args=[lv, rv], state=s))
            self._finish_binary_num(al, ar, res)
            return True

        return self._splicer.split_conjunction(
            (cond_li, cond_ri),
            arm_ii,
            arm_ff,
            then_note=f'num {op} ii',
            else_note=f'num {op} ff',
            join_note=f'num {op} join',
        )

    def _binary_int_only(
            self,
            instr: DecodedInstr,
            int_only: str,
            left: Entry,
            right: Entry,
            lt: type | None,
            rt: type | None,
            force_big: bool,
            state: FrameState,
    ) -> None:
        graph = self._graph
        frames = self._frames
        coercer = self._coercer
        if lt is bool and rt is bool and int_only in ('and', 'or', 'xor'):
            lb_v = left.value if left.value.rep is Rep.BOOL else graph.emit(
                BoolOf(args=[frames.boxed(left).value], state=state),
            )
            rb_v = right.value if right.value.rep is Rep.BOOL else graph.emit(
                BoolOf(args=[frames.boxed(right).value], state=state),
            )
            res_bool = graph.emit(BoolBitop(op=int_only, args=[lb_v, rb_v]))
            self._finish_binary_num(left, right, res_bool)
            return

        if lt is not int or rt is not int:
            self._leaves.as_itself(instr)
            return

        is_big_input = force_big or self.is_big_int_val(left.value) or self.is_big_int_val(right.value)
        if int_only in ('floordiv', 'mod'):
            if is_big_input:
                lb = frames.boxed(left)
                rb = frames.boxed(right)
                res_a = graph.emit(IntArithObj(op=int_only, args=[lb.value, rb.value], state=state))
                self._finish_binary_num(lb, rb, res_a, owned=True)
                return

            res = graph.emit(IntBinary(
                op=int_only,
                args=[coercer.int_of(left, state), coercer.int_of(right, state)],
                state=state,
            ))
            self._finish_binary_num(left, right, res)
            return

        bad_const_shift = False
        if int_only in ('lshift', 'rshift'):
            if isinstance(right.value, Const) and type(right.value.obj) is int:
                bad_const_shift = not (0 <= right.value.obj < 59)
            elif isinstance(right.value, ConstInt):
                bad_const_shift = not (0 <= right.value.value < 59)

        if not is_big_input and not bad_const_shift:
            lv = coercer.int_of(left, state)
            rv = coercer.int_of(right, state)
            no_leave = (
                self._scopes.inline is not None and (
                    int_only in ('and', 'or', 'xor') or
                    (int_only == 'rshift' and isinstance(rv, ConstInt) and 0 <= rv.value < 59)
                )
            )
            res = graph.emit(IntBinary(
                op=int_only,
                args=[lv, rv],
                checked=not no_leave,
                state=None if no_leave else state,
            ))
            self._finish_binary_num(left, right, res)
            return

        if int_only == 'and':
            if (mask_r := _compact_nonneg_mask(right)) is not None:
                lb = frames.boxed(left)
                res_m = graph.emit(IntMask(mask=mask_r, args=[lb.value], state=state))
                self._finish_binary_num(lb, right, res_m)
                return

            if (mask_l := _compact_nonneg_mask(left)) is not None:
                rb = frames.boxed(right)
                res_m = graph.emit(IntMask(mask=mask_l, args=[rb.value], state=state))
                self._finish_binary_num(left, rb, res_m)
                return

        lb = frames.boxed(left)
        rb = frames.boxed(right)
        res_b = graph.emit(IntBitop(op=int_only, args=[lb.value, rb.value], state=state))
        self._finish_binary_num(lb, rb, res_b, owned=True)

    def _binary_seq_repeat(
            self,
            instr: DecodedInstr,
            left: Entry,
            right: Entry,
            lt: type | None,
            seq_cls: type,
            op_cls: type[ListRepeat | StrRepeat],
            state: FrameState,
    ) -> None:
        frames = self._frames
        seq_e, n_e = (left, right) if lt is seq_cls else (right, left)
        n_ok = (
            seq_cls is list or
            n_e.value.rep is Rep.INT or
            is_plain_ref_entry(n_e)
        )
        if is_plain_ref_entry(seq_e) and n_ok:
            ver = _rt.type_version(seq_cls)
            if frames.type_of(seq_e) is seq_cls or ver:
                if frames.type_of(seq_e) is not seq_cls:
                    frames.guard_type(seq_e.value, seq_cls, ver, state)
                n_val = self._coercer.int_of(n_e, state)
                res = self._graph.emit(op_cls(args=[seq_e.value, n_val], state=state))
                self._finish_binary_num(left, right, res, owned=True)
                return

        self._leaves.as_itself(instr)

    def _binary_bytearray_iadd(
            self,
            instr: DecodedInstr,
            left: Entry,
            right: Entry,
            state: FrameState,
    ) -> None:
        frames = self._frames
        graph = self._graph
        st = frames.state
        ba_ver = _rt.type_version(bytearray)
        b_ver = _rt.type_version(bytes)
        if (frames.type_of(left) is bytearray or ba_ver) and (frames.type_of(right) is bytes or b_ver):
            if frames.type_of(left) is not bytearray:
                frames.guard_type(left.value, bytearray, ba_ver, state)
            if frames.type_of(right) is not bytes:
                frames.guard_type(right.value, bytes, b_ver, state)
            graph.emit(ByteArrayExtend(args=[left.value, right.value], state=state))
            del st.stack[-2:]
            if right.owned:
                self._effects.release(instr, [right.value])
            if left.owned:
                st.stack.append(Entry(left.value, owned=True))
            else:
                st.stack.append(Entry(graph.emit(Dup(args=[left.value], type=bytearray)), owned=True))
            if self._scopes.inline is not None:
                self._scopes.inline.done = True
            return

        self._leaves.as_itself(instr)

    def _try_dunder_splice(
            self,
            instr: DecodedInstr,
            dunder_name: str,
            left: Entry,
            right: Entry,
            lt: type | None,
            rt: type | None,
            lift_instr: LiftInstrFn,
    ) -> bool:
        policy = self._policy
        graph = self._graph
        if (
                policy.observed or
                not policy.can_call_out(instr) or
                lt is None or
                rt is None or
                (rt is not lt and issubclass(rt, lt)) or
                not is_plain_ref_entry(left)
        ):
            return False

        dunder = plan_dunder_method(lt, dunder_name)
        if dunder is None:
            return False

        guard_other: tuple[type, int] | None = None
        if right.value.rep is Rep.REF and right.local is None and self._frames.type_of(right) is not rt:
            rt_ver = _rt.type_version(rt)
            if not rt_ver:
                return False
            guard_other = (rt, rt_ver)

        if not self._splicer.splice(
                instr,
                dunder.func,
                2,
                2,
                lift_instr=lift_instr,
                guard_self=(left.value, lt, dunder.version),
                guard_other=guard_other,
                forbid_not_implemented=True,
        ):
            return False

        graph.pin(lt)
        graph.record_class_assumption('dunder', lt, dunder_name, dunder.func)
        if guard_other is not None:
            graph.pin(rt)
        return True

    def binary_op(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> None:
        graph = self._graph
        scopes = self._scopes
        policy = self._policy
        frames = self._frames
        coercer = self._coercer
        st = frames.state
        op = _ARITH.get(instr.oparg)
        int_only = _INT_ONLY_OPS.get(instr.oparg) if op is None else None
        if op is None and int_only is None:
            if instr.oparg != SUBSCR or not self._builtins.subscript(instr, lift_instr):
                self._leaves.as_itself(instr)
            return

        left, right = st.stack[-2], st.stack[-1]
        profiled = scopes.profile.operand_types(instr.offset) or (None, None)
        lt, rt = frames.taken_for(left, profiled[0]), frames.taken_for(right, profiled[1])
        state = frames.frame_state(instr)

        set_op = _SET_BINOPS.get(instr.oparg)
        if (
                set_op is not None and
                (lt is set or lt is frozenset) and
                (rt is set or rt is frozenset) and
                not policy.observed and
                self.exact_pair(left, right, lt, state, rhs_cls=rt)
        ):
            actual_op = set_op[1:] if (lt is frozenset and set_op.startswith('i')) else set_op
            res_set = graph.emit(SetBinop(op=actual_op, type=lt, args=[left.value, right.value], state=state))
            self._finish_binary_num(left, right, res_set, owned=True)
            return

        force_big = (
            instr.offset in scopes.big_ints or
            (instr.offset not in scopes.wide_chain_sites and scopes.profile.operand_big_int(instr.offset))
        )
        if int_only is not None:
            self._binary_int_only(instr, int_only, left, right, lt, rt, force_big, state)
            return

        op = check.not_none(op)
        if lt is int and rt is int and op in _INT_ARITH:
            if force_big or self.is_big_int_val(left.value) or self.is_big_int_val(right.value):
                lb = frames.boxed(left)
                rb = frames.boxed(right)
                res_a = graph.emit(IntArithObj(op=op, args=[lb.value, rb.value], state=state))
                self._finish_binary_num(lb, rb, res_a, owned=True)
                return

            res = graph.emit(IntBinary(
                op=op,
                args=[coercer.int_of(left, state), coercer.int_of(right, state)],
                state=state,
            ))
            self._finish_binary_num(left, right, res)
            return

        if (
                (lt is int or lt is bool) and
                (rt is int or rt is bool) and
                (lt is bool or rt is bool) and
                op in ('add', 'sub', 'mul')
        ):
            lv = self._int_or_bool_val(left, lt, state)
            rv = self._int_or_bool_val(right, rt, state)
            res = graph.emit(IntBinary(op=op, args=[lv, rv], state=state))
            self._finish_binary_num(left, right, res)
            return

        if (
                instr.oparg == 5 and
                not policy.observed and
                ((lt is list and rt is int) or (lt is int and rt is list))
        ):
            self._binary_seq_repeat(instr, left, right, lt, list, ListRepeat, state)
            return

        if (
                instr.oparg in (5, 18) and
                not policy.observed and
                ((lt is str and (rt is int or rt is None)) or ((lt is int or lt is None) and rt is str))
        ):
            self._binary_seq_repeat(instr, left, right, lt, str, StrRepeat, state)
            return

        if (lt is int or lt is float) and (rt is int or rt is float) and (lt is float or rt is float or op == 'div'):
            exact_div = op == 'div' and lt is int and rt is int
            res = graph.emit(FloatBinary(
                op=op,
                args=[
                    coercer.float_of(left, lt, state, exact=exact_div),
                    coercer.float_of(right, rt, state, exact=exact_div),
                ],
                state=state,
            ))
            self._finish_binary_num(left, right, res)
            return

        if op == 'add' and not policy.observed:
            if lt is str and rt is str and self.strs(left, right, state):
                res = graph.emit(StrConcat(args=[left.value, right.value]))
                self._finish_binary_num(left, right, res, owned=True)
                return

            if lt is bytes and rt is bytes and self.exact_pair(left, right, bytes, state):
                res = graph.emit(BytesConcat(args=[left.value, right.value]))
                self._finish_binary_num(left, right, res, owned=True)
                return

            if lt is tuple and rt is tuple and self.exact_pair(left, right, tuple, state):
                res_tc = graph.emit(TupleConcat(args=[left.value, right.value], state=state))
                del st.stack[-2:]
                st.stack.append(Entry(res_tc, owned=True))
                to_rel = [e.value for e in (left, right) if e.owned and e.value.rep is Rep.REF]
                if to_rel:
                    self._effects.release(instr, to_rel)
                return

            if (
                    instr.oparg == 13 and
                    lt is bytearray and
                    rt is bytes and
                    is_plain_ref_entry(left) and
                    is_plain_ref_entry(right)
            ):
                self._binary_bytearray_iadd(instr, left, right, state)
                return

        nums = scopes.profile.operand_numbers(instr.offset)
        if (
                nums is not None and
                len(nums) == 2 and
                (lt is int or lt is float or nums[0]) and
                (rt is int or rt is float or nums[1]) and
                _is_num_or_plain_ref(left) and
                _is_num_or_plain_ref(right)
        ):
            if op == 'div' or lt is float or rt is float:
                exact_num = op == 'div'
                res = graph.emit(FloatBinary(
                    op=op,
                    args=[
                        coercer.number_val(left, lt, state, exact=exact_num),
                        coercer.number_val(right, rt, state, exact=exact_num),
                    ],
                    state=state,
                ))
                self._finish_binary_num(left, right, res)
                return

            if self._polymorphic_number_binary(instr, op, left, right, lt, rt):
                return

            self._leaves.as_itself(instr)
            return

        if instr.oparg in _DUNDER_BINOPS and self._try_dunder_splice(
                instr,
                _DUNDER_BINOPS[instr.oparg],
                left,
                right,
                lt,
                rt,
                lift_instr,
        ):
            return

        self._leaves.as_itself(instr)

    def _int_or_bool_val(self, entry: Entry, tp: type | None, state: FrameState) -> Value:
        if tp is bool:
            bv = entry.value if entry.value.rep is Rep.BOOL else self._graph.emit(
                BoolOf(args=[self._frames.boxed(entry).value], state=state),
            )
            return self._graph.emit(BoolToInt(args=[bv]))

        return self._coercer.int_of(entry, state)

    # slices

    def binary_slice(self, instr: DecodedInstr) -> bool:
        if self._policy.observed:
            return False
        graph = self._graph
        frames = self._frames
        coercer = self._coercer
        st = frames.state
        container, start, stop = st.stack[-3], st.stack[-2], st.stack[-1]
        if not is_plain_ref_entry(container):
            return False

        profiled = self._scopes.profile.operand_types(instr.offset) or (None, None, None)
        cls = frames.taken_for(container, profiled[0])
        if not type_in(cls, (str, list, bytes, bytearray, tuple)):
            return False

        start_none = isinstance(start.value, Const) and start.value.obj is None
        stop_none = isinstance(stop.value, Const) and stop.value.obj is None
        st_t = None if start_none else frames.taken_for(start, profiled[1])
        sp_t = None if stop_none else frames.taken_for(stop, profiled[2])
        if (not start_none and st_t is not int) or (not stop_none and sp_t is not int):
            return False

        ver = _rt.type_version(cls)
        if not ver:
            return False

        state = frames.frame_state(instr)
        if frames.type_of(container) is not cls:
            frames.guard_type(container.value, cls, ver, state)

        start_v = graph.emit(ConstInt(value=0)) if start_none else coercer.int_of(start, state)
        if cls is str:
            stop_v = (
                graph.emit(Length(kind=str, args=[container.value], state=state))
                if stop_none else
                coercer.int_of(stop, state)
            )
            res: Value = graph.emit(StrSlice(args=[container.value, start_v, stop_v]))
        else:
            stop_v = graph.emit(ConstInt(value=0)) if stop_none else coercer.int_of(stop, state)
            none_mask = (1 if start_none else 0) | (2 if stop_none else 0)
            op_cls, pass_state = _SLICE_OPS[cls]
            if pass_state:
                res = graph.emit(op_cls(
                    args=[container.value, start_v, stop_v], none_mask=none_mask, state=state,
                ))
            else:
                res = graph.emit(op_cls(
                    args=[container.value, start_v, stop_v], none_mask=none_mask,
                ))

        del st.stack[-3:]
        st.stack.append(Entry(res, owned=True))
        if container.owned:
            self._effects.release(instr, [container.value])
        if not start_none:
            coercer.release_number(start)
        if not stop_none:
            coercer.release_number(stop)
        return True

    def store_slice(self, instr: DecodedInstr) -> bool:
        scopes = self._scopes
        if self._policy.observed or scopes.inline is not None:
            return False

        graph = self._graph
        frames = self._frames
        coercer = self._coercer
        st = frames.state
        value, container, start, stop = st.stack[-4], st.stack[-3], st.stack[-2], st.stack[-1]
        if not is_plain_ref_entry(container) or not is_plain_ref_entry(value):
            return False

        profiled = scopes.profile.operand_types(instr.offset)
        start_none = isinstance(start.value, Const) and start.value.obj is None
        stop_none = isinstance(stop.value, Const) and stop.value.obj is None
        st_t = None if start_none else frames.taken_for(start, profiled[2] if profiled else None)
        sp_t = None if stop_none else frames.taken_for(stop, profiled[3] if profiled else None)
        if (
                (not start_none and st_t is not None and st_t is not int) or
                (not stop_none and sp_t is not None and sp_t is not int)
        ):
            return False

        cls = frames.type_of(container)
        if cls is not None and cls is not list:
            return False
        if cls is None and profiled is not None and profiled[1] is not None and profiled[1] is not list:
            return False

        ver = _rt.type_version(list)
        if not ver:
            return False

        state = frames.frame_state(instr)
        if cls is not list:
            frames.guard_type(container.value, list, ver, state)

        start_v = graph.emit(ConstInt(value=0)) if start_none else coercer.int_of(start, state)
        stop_v = graph.emit(ConstInt(value=0)) if stop_none else coercer.int_of(stop, state)
        none_mask = (1 if start_none else 0) | (2 if stop_none else 0)
        graph.emit(StoreListSlice(
            args=[container.value, start_v, stop_v, value.value],
            none_mask=none_mask,
            state=state,
        ))
        del st.stack[-4:]
        to_rel = [e.value for e in (value, container) if e.owned]
        if to_rel:
            self._effects.release(instr, to_rel)
        if not start_none:
            coercer.release_number(start)
        if not stop_none:
            coercer.release_number(stop)
        return True

    # comparisons

    def _compare_ints(
            self,
            instr: DecodedInstr,
            cond: str,
            left: Entry,
            right: Entry,
            state: FrameState,
    ) -> None:
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        coercer = self._coercer
        st = frames.state
        is_big_cmp = (
            instr.offset in scopes.big_ints or
            scopes.profile.operand_big_int(instr.offset) or
            self.is_big_int_val(left.value) or
            self.is_big_int_val(right.value)
        )
        l_i64_const = _is_i64_int_const(left.value)
        r_i64_const = _is_i64_int_const(right.value)
        if is_big_cmp:
            l_unbox = left.value.rep is Rep.INT or left.value in st.ints
            r_unbox = right.value.rep is Rep.INT or right.value in st.ints
            if (l_unbox and r_i64_const) or (r_unbox and l_i64_const):
                lv = (
                    coercer.int_of(left, state) if l_unbox else
                    graph.emit(ConstInt(value=ta.cast(Const, left.value).obj))
                )
                rv = (
                    coercer.int_of(right, state) if r_unbox else
                    graph.emit(ConstInt(value=ta.cast(Const, right.value).obj))
                )
                res = graph.emit(IntCompare(cond=cond, args=[lv, rv]))
                self._finish_binary_num(left, right, res)
                return

            lb = frames.boxed(left)
            rb = frames.boxed(right)
            res = graph.emit(IntCompareObj(
                cond=cond,
                cls_l=int,
                cls_r=int,
                args=[lb.value, rb.value],
                state=state,
            ))
            self._finish_binary_num(lb, rb, res)
            return

        has_huge_const = any(
            isinstance(e.value, Const) and
            type(e.value.obj) is int and
            not (-(1 << 63) <= e.value.obj < (1 << 63))
            for e in (left, right)
        )
        if has_huge_const and is_plain_ref_entry(left) and is_plain_ref_entry(right):
            res = graph.emit(IntCompareObj(
                cond=cond,
                cls_l=int,
                cls_r=int,
                args=[left.value, right.value],
                state=state,
            ))
            self._finish_binary_num(left, right, res)
            return

        lv = (
            graph.emit(ConstInt(value=ta.cast(Const, left.value).obj))
            if l_i64_const else
            coercer.int_of(left, state)
        )
        rv = (
            graph.emit(ConstInt(value=ta.cast(Const, right.value).obj))
            if r_i64_const else
            coercer.int_of(right, state)
        )
        res = graph.emit(IntCompare(cond=cond, args=[lv, rv]))
        self._finish_binary_num(left, right, res)

    def _compare_plain_int_subclasses(
            self,
            instr: DecodedInstr,
            cond: str,
            left: Entry,
            right: Entry,
            lt: type | None,
            rt: type | None,
            state: FrameState,
    ) -> None:
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        coercer = self._coercer
        st = frames.state
        plain_hints: list[type] = []
        for c_hint in (lt, rt):
            if c_hint is not None and c_hint is not int and c_hint is not bool:
                if not any(h is c_hint for h in plain_hints):
                    plain_hints.append(c_hint)
        vers: list[tuple[type, int]] = []
        for c_hint in plain_hints:
            ver = _rt.type_version(c_hint)
            if not ver:
                self._leaves.as_itself(instr)
                return
            vers.append((c_hint, ver))

        for c_hint, ver in vers:
            graph.emit(GuardClassVersion(
                args=[graph.emit(Const(obj=c_hint, type=type))],
                version=ver,
                state=state,
            ))
            graph.pin(c_hint)

        has_unboxed = any(e.value.rep in (Rep.INT, Rep.BOOL) or e.value in st.ints for e in (left, right))
        is_big_cmp = (
            instr.offset in scopes.big_ints or
            scopes.profile.operand_big_int(instr.offset) or
            self.is_big_int_val(left.value) or
            self.is_big_int_val(right.value)
        )
        has_huge_const = any(
            isinstance(e.value, Const) and
            isinstance(e.value.obj, int) and
            not (-(1 << 63) <= int(e.value.obj) < (1 << 63))
            for e in (left, right)
        )
        if has_unboxed and not is_big_cmp and not has_huge_const:
            lv = self._unbox_plain_int_cmp(left, lt, rt, state)
            rv = self._unbox_plain_int_cmp(right, rt, lt, state)
            res = graph.emit(IntCompare(cond=cond, args=[lv, rv]))
            del st.stack[-2:]
            owned_sub = [
                e.value
                for e, tp in ((left, lt), (right, rt))
                if e.owned and e.value.rep is Rep.REF and tp is not int and tp is not bool
            ]
            if owned_sub:
                st.stack.append(Entry(res))
                for e, tp in ((left, lt), (right, rt)):
                    if e.owned and e.value.rep is Rep.REF and (tp is int or tp is bool):
                        coercer.release_number(e)
                self._effects.release(instr, owned_sub)
            else:
                coercer.release_number(left)
                coercer.release_number(right)
                st.stack.append(Entry(res))
            return

        lb = frames.boxed(left) if left.value.rep is not Rep.REF else left
        rb = frames.boxed(right) if right.value.rep is not Rep.REF else right
        res = graph.emit(IntCompareObj(
            cond=cond,
            cls_l=lt if lt is not None else rt,
            cls_r=rt if rt is not None else lt,
            args=[lb.value, rb.value],
            state=state,
        ))
        self._finish_binary_num(lb, rb, res)

    def _unbox_plain_int_cmp(
            self,
            entry: Entry,
            tp: type | None,
            other_tp: type | None,
            state: FrameState,
    ) -> Value:
        graph = self._graph
        coercer = self._coercer
        if entry.value.rep is Rep.INT or entry.value in self._frames.state.ints:
            return coercer.int_of(entry, state)
        if entry.value.rep is Rep.BOOL:
            return graph.emit(BoolToInt(args=[entry.value]))
        if (
                isinstance(entry.value, Const) and
                self.is_plain_int_cmp(type(entry.value.obj)) and
                -(1 << 63) <= int(entry.value.obj) < (1 << 63)
        ):
            return graph.emit(ConstInt(value=int(entry.value.obj)))
        if tp is int:
            return coercer.int_of(entry, state)
        cls_hint = tp if tp is not None else other_tp
        return graph.emit(UnboxIntIndex(cls=cls_hint, args=[entry.value], state=state))

    def _compare_fallbacks(
            self,
            instr: DecodedInstr,
            cond: str | None,
            left: Entry,
            right: Entry,
            lt: type | None,
            rt: type | None,
            state: FrameState,
            lift_instr: LiftInstrFn,
    ) -> None:
        graph = self._graph
        scopes = self._scopes
        policy = self._policy
        frames = self._frames
        effects = self._effects
        st = frames.state
        if (
                cond is not None and
                cond in _DUNDER_COMPARES and
                self._try_dunder_splice(instr, _DUNDER_COMPARES[cond], left, right, lt, rt, lift_instr)
        ):
            if instr.oparg & 16:
                top = st.stack[-1]
                if top.value.rep is not Rep.BOOL:
                    if isinstance(top.value, Const):
                        st.stack[-1] = Entry(graph.emit(ConstBool(value=bool(top.value.obj))))
                    else:
                        st.stack[-1] = Entry(graph.emit(IsTrue(args=[top.value])))
            return

        if (
                cond in ('eq', 'ne') and
                not policy.observed and
                bool(instr.oparg & 16) and
                scopes.inline is None and
                policy.can_call_out(instr) and
                is_plain_ref_entry(left) and
                is_plain_ref_entry(right) and
                (id_info := self.identity_const(right, 1) or self.identity_const(left, 0)) is not None
        ):
            side, const_cls, const_ver = id_info
            if const_ver:
                const_v = right.value if side == 1 else left.value
                frames.guard_type(const_v, const_cls, const_ver, state)
                graph.pin(const_cls)

            effects.call_out()
            left, right = st.stack[-2], st.stack[-1]
            then = scopes.after(instr)
            res = graph.emit(Compare(
                args=[left.value, right.value],
                instr=instr,
                op=instr.oparg >> 5,
                as_bool=True,
                identity_side=side,
                state=frames.frame_state(instr),
                rep=Rep.BOOL,
            ))
            del st.stack[-2:]
            st.stack.append(Entry(res))
            effects.release(instr, [e.value for e in (left, right) if e.owned and e.value.rep is Rep.REF])
            effects.ran_python(then)
            return

        if (
                cond in ('eq', 'ne') and
                not policy.observed and
                policy.speculates and
                instr.offset not in scopes.despecialized and
                is_plain_ref_entry(left) and
                is_plain_ref_entry(right) and
                self.can_poly_eq(lt, rt)
        ):
            self._emit_poly_eq(instr, cond == 'ne', left, right, state)
            return

        if scopes.inline is not None and policy.can_call_out(instr):
            effects.call_out()
            left, right = st.stack[-2], st.stack[-1]
            as_bool = bool(instr.oparg & 16)
            then = scopes.after(instr)
            res = graph.emit(Compare(
                args=[left.value, right.value],
                instr=instr,
                op=instr.oparg >> 5,
                as_bool=as_bool,
                state=frames.frame_state(instr, next_instr=then),
                rep=Rep.BOOL if as_bool else Rep.REF,
            ))
            del st.stack[-2:]
            st.stack.append(Entry(res, owned=not as_bool))
            effects.release(instr, [e.value for e in (left, right) if e.owned and e.value.rep is Rep.REF])
            effects.ran_python(then)
            return

        self._leaves.as_itself(instr)

    def _emit_poly_eq(
            self,
            instr: DecodedInstr,
            neg: bool,
            left: Entry,
            right: Entry,
            state: FrameState,
    ) -> None:
        graph = self._graph
        frames = self._frames
        st = frames.state
        if isinstance(right.value, Const) and right.value.obj is None:
            res_pe = graph.emit(PolyEq(mode='none', negate=neg, args=[left.value], state=state))
        elif isinstance(left.value, Const) and left.value.obj is None:
            res_pe = graph.emit(PolyEq(mode='none', negate=neg, args=[right.value], state=state))
        elif frames.known_type(right.value) is str:
            res_pe = graph.emit(PolyEq(mode='str', negate=neg, args=[left.value, right.value], state=state))
        elif frames.known_type(left.value) is str:
            res_pe = graph.emit(PolyEq(mode='str', negate=neg, args=[right.value, left.value], state=state))
        else:
            res_pe = graph.emit(PolyEq(mode='obj', negate=neg, args=[left.value, right.value], state=state))
        del st.stack[-2:]
        st.stack.append(Entry(res_pe))
        self._effects.release(instr, [e.value for e in (left, right) if e.owned])

    def compare_op(self, instr: DecodedInstr, lift_instr: LiftInstrFn) -> None:
        graph = self._graph
        scopes = self._scopes
        frames = self._frames
        coercer = self._coercer
        effects = self._effects
        st = frames.state
        cond = _COMPARE.get(instr.oparg >> 5)
        left, right = st.stack[-2], st.stack[-1]
        profiled = scopes.profile.operand_types(instr.offset) or (None, None)
        lt, rt = frames.taken_for(left, profiled[0]), frames.taken_for(right, profiled[1])
        state = frames.frame_state(instr)

        if cond is not None and lt is int and rt is int:
            self._compare_ints(instr, cond, left, right, state)
            return

        if (
                cond is not None and
                (
                    (self.is_plain_int_cmp(lt) and self.is_plain_int_cmp(rt)) or
                    (lt is not None and lt is not int and self.is_plain_int_cmp(lt) and rt is None) or
                    (rt is not None and rt is not int and self.is_plain_int_cmp(rt) and lt is None)
                ) and
                all(e.value.rep in (Rep.INT, Rep.BOOL) or is_plain_ref_entry(e) for e in (left, right))
        ):
            self._compare_plain_int_subclasses(instr, cond, left, right, lt, rt, state)
            return

        if (
                cond is not None and
                (lt is int or lt is float) and
                (rt is int or rt is float) and
                (lt is float or rt is float)
        ):
            res = graph.emit(FloatCompare(
                cond=cond,
                args=[
                    coercer.float_of(left, lt, state, exact=True),
                    coercer.float_of(right, rt, state, exact=True),
                ],
            ))
            self._finish_binary_num(left, right, res)
            return

        nums = scopes.profile.operand_numbers(instr.offset)
        if (
                cond is not None and
                nums is not None and
                len(nums) == 2 and
                (lt is int or lt is float or nums[0]) and
                (rt is int or rt is float or nums[1]) and
                _is_num_or_plain_ref(left) and
                _is_num_or_plain_ref(right)
        ):
            res = graph.emit(FloatCompare(
                cond=cond,
                args=[
                    coercer.number_val(left, lt, state, exact=True),
                    coercer.number_val(right, rt, state, exact=True),
                ],
            ))
            self._finish_binary_num(left, right, res)
            return

        if cond in ('eq', 'ne') and lt is str and rt is str and self.strs(left, right, state):
            res = graph.emit(StrEqual(negate=cond == 'ne', args=[left.value, right.value]))
            self._finish_binary_num(left, right, res)
            return

        if cond in ('eq', 'ne') and lt is bytes and rt is bytes and self.exact_pair(left, right, bytes, state):
            res = graph.emit(BytesEqual(negate=cond == 'ne', args=[left.value, right.value]))
            self._finish_binary_num(left, right, res)
            return

        if cond is not None and lt is tuple and rt is tuple and self.exact_pair(left, right, tuple, state):
            if cond in ('eq', 'ne'):
                res = graph.emit(TupleEqual(
                    negate=cond == 'ne', args=[left.value, right.value], state=state,
                ))
            else:
                res = graph.emit(TupleCompare(op=cond, args=[left.value, right.value], state=state))
            del st.stack[-2:]
            st.stack.append(Entry(res))
            effects.release(instr, [e.value for e in (left, right) if e.owned])
            return

        if (
                cond is not None and
                (lt is set or lt is frozenset) and
                (rt is set or rt is frozenset) and
                not self._policy.observed and
                self.exact_pair(left, right, lt, state, rhs_cls=rt)
        ):
            if cond == 'ge':
                res = graph.emit(SetCompare(cond='le', args=[right.value, left.value], state=state))
            elif cond == 'gt':
                res = graph.emit(SetCompare(cond='lt', args=[right.value, left.value], state=state))
            else:
                res = graph.emit(SetCompare(cond=cond, args=[left.value, right.value], state=state))
            del st.stack[-2:]
            st.stack.append(Entry(res))
            effects.release(instr, [e.value for e in (left, right) if e.owned])
            return

        if (
                cond in ('eq', 'ne') and
                lt is type(None) and
                rt is type(None) and
                is_plain_ref_entry(left) and
                is_plain_ref_entry(right)
        ):
            if frames.type_of(left) is not type(None):
                graph.emit(GuardIs(args=[left.value], obj=None, state=state))
            if frames.type_of(right) is not type(None):
                graph.emit(GuardIs(args=[right.value], obj=None, state=state))
            res = graph.emit(ConstBool(value=(cond == 'eq')))
            del st.stack[-2:]
            st.stack.append(Entry(res))
            effects.release(instr, [e.value for e in (left, right) if e.owned])
            return

        if (
                cond in ('eq', 'ne') and
                lt is not None and
                lt is rt and
                lt is not int and lt is not float and lt is not str and
                (
                    lt is sentinel or
                    (
                        getattr(lt, '__eq__', None) is object.__eq__ and
                        getattr(lt, '__ne__', None) is object.__ne__
                    )
                ) and
                is_plain_ref_entry(left) and
                is_plain_ref_entry(right) and
                (ver := _rt.type_version(lt))
        ):
            if frames.type_of(left) is not lt:
                frames.guard_type(left.value, lt, ver, state)
            if frames.type_of(right) is not lt:
                frames.guard_type(right.value, lt, ver, state)
            same = graph.emit(IsSame(args=[left.value, right.value]))
            res = graph.emit(BoolNot(args=[same])) if cond == 'ne' else same
            del st.stack[-2:]
            st.stack.append(Entry(res))
            effects.release(instr, [e.value for e in (left, right) if e.owned])
            return

        self._compare_fallbacks(instr, cond, left, right, lt, rt, state, lift_instr)
