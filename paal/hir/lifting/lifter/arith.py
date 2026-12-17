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
from ..plans import plan_dunder_method
from ..tracking import Entry
from ..tracking import State
from ..tracking import TypeFact
from .constants import _ARITH
from .constants import _COMPACT_LIMIT
from .constants import _COMPARE
from .constants import _DUNDER_BINOPS
from .constants import _DUNDER_COMPARES
from .constants import _IDENTITY_EQ_TYPES
from .constants import _INT_ARITH
from .constants import _INT_ONLY_OPS
from .constants import _POLY_EQ_BUILTINS
from .constants import _POLY_EQ_CONTAINER_SKIP
from .constants import _POLY_EQ_SAME_SKIP
from .constants import _SET_BINOPS
from .constants import is_plain_ref_entry


if ta.TYPE_CHECKING:
    from .core import Lifter


##


_SLICE_OPS: ta.Mapping[type, tuple[type[BytesSlice | ByteArraySlice | TupleSlice | ListSlice], bool]] = {
    bytes: (BytesSlice, True),
    bytearray: (ByteArraySlice, True),
    tuple: (TupleSlice, True),
    list: (ListSlice, False),
}


def _is_i64_int_const(v: Value) -> bool:
    return (
        isinstance(v, Const) and
        type(v.obj) is int and
        -(1 << 63) <= v.obj < (1 << 63)
    )


def _is_num_or_plain_ref(entry: Entry) -> bool:
    return entry.value.rep in (Rep.INT, Rep.FLOAT) or is_plain_ref_entry(entry)


class ArithLifter:
    """Lifts binary ops, comparisons, and slice operations on behalf of `Lifter`."""

    def __init__(self, lifter: Lifter) -> None:
        super().__init__()
        self._lf = lifter

    # static predicates

    @staticmethod
    def identity_const(entry: Entry, side: int) -> tuple[int, type, int] | None:
        if not isinstance(entry.value, Const):
            return None
        ct = type(entry.value.obj)
        if ct in _IDENTITY_EQ_TYPES:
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
            tp in _POLY_EQ_BUILTINS or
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
        if (lt is None and rt in _POLY_EQ_CONTAINER_SKIP) or (rt is None and lt in _POLY_EQ_CONTAINER_SKIP):
            return False
        if lt is not None and rt is not None:
            if lt is rt and lt in _POLY_EQ_SAME_SKIP:
                return False
            pair = {lt, rt}
            if (
                    pair <= {bytes, bytearray} or
                    pair <= {set, frozenset} or
                    pair <= {dict, frozendict} or
                    (float in pair and pair <= {int, bool, float})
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

        lf = self._lf
        r_cls = cls if rhs_cls is None else rhs_cls
        l_ver = _rt.type_version(cls)
        r_ver = l_ver if r_cls is cls else _rt.type_version(r_cls)
        if not l_ver or not r_ver or not is_plain_ref_entry(left) or not is_plain_ref_entry(right):
            return False

        for entry, want_cls, want_ver in (
                (left, cls, l_ver),
                (right, r_cls, r_ver),
        ):
            if lf._type_of(entry) is not want_cls:  # noqa: SLF001
                lf._guard_type(entry.value, want_cls, want_ver, state)  # noqa: SLF001

        return True

    def _finish_binary_num(self, left: Entry, right: Entry, result: Value, *, owned: bool = False) -> None:
        lf = self._lf
        del lf._state.stack[-2:]  # noqa: SLF001
        lf._release_number(left)  # noqa: SLF001
        lf._release_number(right)  # noqa: SLF001
        lf._state.stack.append(Entry(result, owned=owned))  # noqa: SLF001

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

        lf = self._lf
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
                lf.pin(float)
                return lf.emit(lf.arena.alloc(IsTypeVersion, args=[left.value], cls=float, version=fver))

            def arm_left_float() -> bool:
                st_arm = lf._state  # noqa: SLF001
                st_arm.types[left.value] = TypeFact(float, fver)
                if same_val:
                    st_arm.types[right.value] = TypeFact(float, fver)
                s = lf._frame_state(instr)  # noqa: SLF001
                al, ar = st_arm.stack[-2], st_arm.stack[-1]
                lv = lf._float_of(al, float, s)  # noqa: SLF001
                rv = lv if same_val else lf._number_val(ar, rt, s)  # noqa: SLF001
                res = lf._emit(lf._arena.alloc(FloatBinary, op=op, args=[lv, rv], state=s))  # noqa: SLF001
                self._finish_binary_num(al, ar, res)
                return True

            arms.append((cond_left, arm_left_float, f'num {op} lf'))

        if rt is None and not same_val:
            def cond_right() -> Value:
                lf.pin(float)
                return lf.emit(lf.arena.alloc(IsTypeVersion, args=[right.value], cls=float, version=fver))

            def arm_right_float() -> bool:
                st_arm = lf._state  # noqa: SLF001
                st_arm.types[right.value] = TypeFact(float, fver)
                s = lf._frame_state(instr)  # noqa: SLF001
                al, ar = st_arm.stack[-2], st_arm.stack[-1]
                lv = lf._int_to_float(lf._int_of(al, s))  # noqa: SLF001
                rv = lf._float_of(ar, float, s)  # noqa: SLF001
                res = lf._emit(lf._arena.alloc(FloatBinary, op=op, args=[lv, rv], state=s))  # noqa: SLF001
                self._finish_binary_num(al, ar, res)
                return True

            arms.append((cond_right, arm_right_float, f'num {op} rf'))

        def arm_both_int() -> bool:
            st_arm = lf._state  # noqa: SLF001
            s = lf._frame_state(instr)  # noqa: SLF001
            al, ar = st_arm.stack[-2], st_arm.stack[-1]
            lv = lf._int_of(al, s)  # noqa: SLF001
            rv = lv if same_val else lf._int_of(ar, s)  # noqa: SLF001
            res = lf._emit(lf._arena.alloc(IntBinary, op=op, args=[lv, rv], state=s))  # noqa: SLF001
            self._finish_binary_num(al, ar, res)
            return True

        arms.append((None, arm_both_int, f'num {op} ii'))
        return lf.split_polymorphic(arms, join_note=f'num {op} join')

    def _poly_num_both_unknown(
            self,
            instr: DecodedInstr,
            op: str,
            left: Entry,
            right: Entry,
    ) -> bool:
        lf = self._lf
        iver = _rt.type_version(int)
        if not iver:
            return False

        def cond_li() -> Value:
            return lf._emit(lf._arena.alloc(IsTypeVersion, args=[left.value], cls=int, version=iver))  # noqa: SLF001

        def cond_ri() -> Value:
            return lf._emit(lf._arena.alloc(IsTypeVersion, args=[right.value], cls=int, version=iver))  # noqa: SLF001

        def arm_ii() -> bool:
            st_arm = lf._state  # noqa: SLF001
            st_arm.types[left.value] = TypeFact(int, iver)
            st_arm.types[right.value] = TypeFact(int, iver)
            s = lf._frame_state(instr)  # noqa: SLF001
            al, ar = st_arm.stack[-2], st_arm.stack[-1]
            lv = lf._int_of(al, s)  # noqa: SLF001
            rv = lf._int_of(ar, s)  # noqa: SLF001
            res = lf._emit(lf._arena.alloc(IntBinary, op=op, args=[lv, rv], state=s))  # noqa: SLF001
            self._finish_binary_num(al, ar, res)
            return True

        def arm_ff() -> bool:
            st_arm = lf._state  # noqa: SLF001
            s = lf._frame_state(instr)  # noqa: SLF001
            al, ar = st_arm.stack[-2], st_arm.stack[-1]
            lv = lf._number_val(al, None, s)  # noqa: SLF001
            rv = lf._number_val(ar, None, s)  # noqa: SLF001
            res = lf._emit(lf._arena.alloc(FloatBinary, op=op, args=[lv, rv], state=s))  # noqa: SLF001
            self._finish_binary_num(al, ar, res)
            return True

        return lf._inliner.split_conjunction(  # noqa: SLF001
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
        lf = self._lf
        ar = lf._arena  # noqa: SLF001
        if lt is bool and rt is bool and int_only in ('and', 'or', 'xor'):
            lb_v = left.value if left.value.rep is Rep.BOOL else lf._emit(  # noqa: SLF001
                ar.alloc(BoolOf, args=[lf._boxed(left).value], state=state))  # noqa: SLF001
            rb_v = right.value if right.value.rep is Rep.BOOL else lf._emit(  # noqa: SLF001
                ar.alloc(BoolOf, args=[lf._boxed(right).value], state=state))  # noqa: SLF001
            res_bool = lf._emit(ar.alloc(BoolBitop, op=int_only, args=[lb_v, rb_v]))  # noqa: SLF001
            self._finish_binary_num(left, right, res_bool)
            return

        if lt is not int or rt is not int:
            lf._as_itself(instr)  # noqa: SLF001
            return

        is_big_input = force_big or self.is_big_int_val(left.value) or self.is_big_int_val(right.value)
        if int_only in ('floordiv', 'mod'):
            if is_big_input:
                lb = lf._boxed(left)  # noqa: SLF001
                rb = lf._boxed(right)  # noqa: SLF001
                res_a = lf.emit(ar.alloc(IntArithObj, op=int_only, args=[lb.value, rb.value], state=state))
                self._finish_binary_num(lb, rb, res_a, owned=True)
                return

            res = lf._emit(ar.alloc(  # noqa: SLF001
                IntBinary,
                op=int_only,
                args=[lf._int_of(left, state), lf._int_of(right, state)],  # noqa: SLF001
                state=state,
            ))
            self._finish_binary_num(left, right, res)
            return

        # 59-bit Rep.INT covers all 32-bit unsigned ints (AES/hashing) and register masks with zero boxing;
        # sites that see >59-bit ints (e.g. MASK64, 64-bit arm64 register masks, multi-word bignums) or
        # constant shifts outside 0..58 (e.g. `x64 >> 63`, `1 << 63`) are either caught statically or promoted
        # directly via `big_ints` -> `IntBitop`.
        bad_const_shift = False
        if int_only in ('lshift', 'rshift'):
            if isinstance(right.value, Const) and type(right.value.obj) is int:
                bad_const_shift = not (0 <= right.value.obj < 59)
            elif isinstance(right.value, ConstInt):
                bad_const_shift = not (0 <= right.value.value < 59)

        if not is_big_input and not bad_const_shift:
            lv = lf._int_of(left, state)  # noqa: SLF001
            rv = lf._int_of(right, state)  # noqa: SLF001
            no_leave = (
                lf._inline is not None and (  # noqa: SLF001
                    int_only in ('and', 'or', 'xor') or
                    (int_only == 'rshift' and isinstance(rv, ConstInt) and 0 <= rv.value < 59)
                )
            )
            res = lf._emit(ar.alloc(  # noqa: SLF001
                IntBinary,
                op=int_only,
                args=[lv, rv],
                checked=not no_leave,
                state=None if no_leave else state,
            ))
            self._finish_binary_num(left, right, res)
            return

        lb = lf._boxed(left)  # noqa: SLF001
        rb = lf._boxed(right)  # noqa: SLF001
        res_b = lf._emit(ar.alloc(IntBitop, op=int_only, args=[lb.value, rb.value], state=state))  # noqa: SLF001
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
        lf = self._lf
        seq_e, n_e = (left, right) if lt is seq_cls else (right, left)
        n_ok = (
            seq_cls is list or
            n_e.value.rep is Rep.INT or
            is_plain_ref_entry(n_e)
        )
        if is_plain_ref_entry(seq_e) and n_ok:
            ver = _rt.type_version(seq_cls)
            if lf._type_of(seq_e) is seq_cls or ver:  # noqa: SLF001
                if lf._type_of(seq_e) is not seq_cls:  # noqa: SLF001
                    lf._guard_type(seq_e.value, seq_cls, ver, state)  # noqa: SLF001
                n_val = lf._int_of(n_e, state)  # noqa: SLF001
                res = lf._emit(lf._arena.alloc(op_cls, args=[seq_e.value, n_val], state=state))  # noqa: SLF001
                self._finish_binary_num(left, right, res, owned=True)
                return

        lf._as_itself(instr)  # noqa: SLF001

    def _binary_bytearray_iadd(
            self,
            instr: DecodedInstr,
            left: Entry,
            right: Entry,
            state: FrameState,
    ) -> None:
        lf = self._lf
        ar = lf._arena  # noqa: SLF001
        st = lf._state  # noqa: SLF001
        ba_ver = _rt.type_version(bytearray)
        b_ver = _rt.type_version(bytes)
        if (lf._type_of(left) is bytearray or ba_ver) and (lf._type_of(right) is bytes or b_ver):  # noqa: SLF001
            if lf._type_of(left) is not bytearray:  # noqa: SLF001
                lf._guard_type(left.value, bytearray, ba_ver, state)  # noqa: SLF001
            if lf._type_of(right) is not bytes:  # noqa: SLF001
                lf._guard_type(right.value, bytes, b_ver, state)  # noqa: SLF001
            lf._emit(ar.alloc(ByteArrayExtend, args=[left.value, right.value], state=state))  # noqa: SLF001
            del st.stack[-2:]
            if right.owned:
                lf._release(instr, [right.value])  # noqa: SLF001
            if left.owned:
                st.stack.append(Entry(left.value, owned=True))
            else:
                st.stack.append(Entry(lf.emit(ar.alloc(Dup, args=[left.value], type=bytearray)), owned=True))
            if lf._inline is not None:  # noqa: SLF001
                lf._inline.done = True  # noqa: SLF001
            return

        lf._as_itself(instr)  # noqa: SLF001

    def _try_dunder_splice(
            self,
            instr: DecodedInstr,
            dunder_name: str,
            left: Entry,
            right: Entry,
            lt: type | None,
            rt: type | None,
    ) -> bool:
        lf = self._lf
        if (
                lf._observed or  # noqa: SLF001
                not lf.can_call_out(instr) or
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
        if right.value.rep is Rep.REF and right.local is None and lf._type_of(right) is not rt:  # noqa: SLF001
            rt_ver = _rt.type_version(rt)
            if not rt_ver:
                return False
            guard_other = (rt, rt_ver)

        if not lf.splice(
                instr,
                dunder.func,
                2,
                2,
                guard_self=(left.value, lt, dunder.version),
                guard_other=guard_other,
                forbid_not_implemented=True,
        ):
            return False

        lf.pin(lt)
        if guard_other is not None:
            lf.pin(rt)
        return True

    def binary_op(self, instr: DecodedInstr) -> None:
        lf = self._lf
        st = lf._state  # noqa: SLF001
        ar = lf._arena  # noqa: SLF001
        op = _ARITH.get(instr.oparg)
        int_only = _INT_ONLY_OPS.get(instr.oparg) if op is None else None
        if op is None and int_only is None:
            if instr.oparg != SUBSCR or not lf._builtins.subscript(instr):  # noqa: SLF001
                lf._as_itself(instr)  # noqa: SLF001
            return

        left, right = st.stack[-2], st.stack[-1]
        profiled = lf._profile.operand_types(instr.offset) or (None, None)  # noqa: SLF001
        lt, rt = lf._guess(left, profiled[0]), lf._guess(right, profiled[1])  # noqa: SLF001
        state = lf._frame_state(instr)  # noqa: SLF001

        set_op = _SET_BINOPS.get(instr.oparg)
        if (
                set_op is not None and
                lt is set and
                rt in (set, frozenset) and
                not lf._observed and  # noqa: SLF001
                self.exact_pair(left, right, set, state, rhs_cls=rt)
        ):
            res_set = lf.emit(ar.alloc(SetBinop, op=set_op, args=[left.value, right.value], state=state))
            self._finish_binary_num(left, right, res_set, owned=True)
            return

        force_big = instr.offset in lf._big_ints or lf._profile.operand_big_int(instr.offset)  # noqa: SLF001
        if int_only is not None:
            self._binary_int_only(instr, int_only, left, right, lt, rt, force_big, state)
            return

        op = check.not_none(op)
        if lt is int and rt is int and op in _INT_ARITH:
            if force_big or self.is_big_int_val(left.value) or self.is_big_int_val(right.value):
                lb = lf._boxed(left)  # noqa: SLF001
                rb = lf._boxed(right)  # noqa: SLF001
                res_a = lf._emit(ar.alloc(IntArithObj, op=op, args=[lb.value, rb.value], state=state))  # noqa: SLF001
                self._finish_binary_num(lb, rb, res_a, owned=True)
                return

            res = lf._emit(ar.alloc(  # noqa: SLF001
                IntBinary,
                op=op,
                args=[lf._int_of(left, state), lf._int_of(right, state)],  # noqa: SLF001
                state=state,
            ))
            self._finish_binary_num(left, right, res)
            return

        if {lt, rt} <= {int, bool} and bool in (lt, rt) and op in ('add', 'sub', 'mul'):
            lv = self._int_or_bool_val(left, lt, state)
            rv = self._int_or_bool_val(right, rt, state)
            res = lf._emit(ar.alloc(IntBinary, op=op, args=[lv, rv], state=state))  # noqa: SLF001
            self._finish_binary_num(left, right, res)
            return

        if (
                instr.oparg == 5 and
                not lf._observed and  # noqa: SLF001
                ((lt is list and rt is int) or (lt is int and rt is list))
        ):
            self._binary_seq_repeat(instr, left, right, lt, list, ListRepeat, state)
            return

        if (
                instr.oparg in (5, 18) and
                not lf._observed and  # noqa: SLF001
                ((lt is str and rt in (int, None)) or (lt in (int, None) and rt is str))
        ):
            self._binary_seq_repeat(instr, left, right, lt, str, StrRepeat, state)
            return

        if {lt, rt} <= {int, float} and (float in (lt, rt) or op == 'div'):
            exact_div = op == 'div' and lt is int and rt is int
            res = lf._emit(ar.alloc(  # noqa: SLF001
                FloatBinary,
                op=op,
                args=[
                    lf._float_of(left, lt, state, exact=exact_div),  # noqa: SLF001
                    lf._float_of(right, rt, state, exact=exact_div),  # noqa: SLF001
                ],
                state=state,
            ))
            self._finish_binary_num(left, right, res)
            return

        if op == 'add' and not lf._observed:  # noqa: SLF001
            if lt is str and rt is str and self.strs(left, right, state):
                res = lf._emit(ar.alloc(StrConcat, args=[left.value, right.value]))  # noqa: SLF001
                self._finish_binary_num(left, right, res, owned=True)
                return

            if lt is bytes and rt is bytes and self.exact_pair(left, right, bytes, state):
                res = lf._emit(ar.alloc(BytesConcat, args=[left.value, right.value]))  # noqa: SLF001
                self._finish_binary_num(left, right, res, owned=True)
                return

            if lt is tuple and rt is tuple and self.exact_pair(left, right, tuple, state):
                res_tc = lf._emit(ar.alloc(TupleConcat, args=[left.value, right.value], state=state))  # noqa: SLF001
                del st.stack[-2:]
                st.stack.append(Entry(res_tc, owned=True))
                to_rel = [e.value for e in (left, right) if e.owned and e.value.rep is Rep.REF]
                if to_rel:
                    lf._release(instr, to_rel)  # noqa: SLF001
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

        nums = lf._profile.operand_numbers(instr.offset)  # noqa: SLF001
        if (
                nums is not None and
                len(nums) == 2 and
                (lt in (int, float) or nums[0]) and
                (rt in (int, float) or nums[1]) and
                _is_num_or_plain_ref(left) and
                _is_num_or_plain_ref(right)
        ):
            if op == 'div' or lt is float or rt is float:
                exact_num = op == 'div'
                res = lf._emit(ar.alloc(  # noqa: SLF001
                    FloatBinary,
                    op=op,
                    args=[
                        lf._number_val(left, lt, state, exact=exact_num),  # noqa: SLF001
                        lf._number_val(right, rt, state, exact=exact_num),  # noqa: SLF001
                    ],
                    state=state,
                ))
                self._finish_binary_num(left, right, res)
                return

            if self._polymorphic_number_binary(instr, op, left, right, lt, rt):
                return

            lf._as_itself(instr)  # noqa: SLF001
            return

        if instr.oparg in _DUNDER_BINOPS and self._try_dunder_splice(
                instr, _DUNDER_BINOPS[instr.oparg], left, right, lt, rt,
        ):
            return

        lf._as_itself(instr)  # noqa: SLF001

    def _int_or_bool_val(self, entry: Entry, tp: type | None, state: FrameState) -> Value:
        lf = self._lf
        ar = lf._arena  # noqa: SLF001
        if tp is bool:
            bv = entry.value if entry.value.rep is Rep.BOOL else lf._emit(  # noqa: SLF001
                ar.alloc(BoolOf, args=[lf._boxed(entry).value], state=state))  # noqa: SLF001
            return lf._emit(ar.alloc(BoolToInt, args=[bv]))  # noqa: SLF001

        return lf._int_of(entry, state)  # noqa: SLF001

    # slices

    def binary_slice(self, instr: DecodedInstr) -> bool:
        lf = self._lf
        if lf._observed:  # noqa: SLF001
            return False
        st = lf._state  # noqa: SLF001
        ar = lf._arena  # noqa: SLF001
        container, start, stop = st.stack[-3], st.stack[-2], st.stack[-1]
        if not is_plain_ref_entry(container):
            return False

        profiled = lf._profile.operand_types(instr.offset) or (None, None, None)  # noqa: SLF001
        cls = lf._guess(container, profiled[0])  # noqa: SLF001
        if cls not in (str, list, bytes, bytearray, tuple):
            return False

        start_none = isinstance(start.value, Const) and start.value.obj is None
        stop_none = isinstance(stop.value, Const) and stop.value.obj is None
        st_t = None if start_none else lf._guess(start, profiled[1])  # noqa: SLF001
        sp_t = None if stop_none else lf._guess(stop, profiled[2])  # noqa: SLF001
        if (not start_none and st_t is not int) or (not stop_none and sp_t is not int):
            return False

        ver = _rt.type_version(cls)
        if not ver:
            return False

        state = lf._frame_state(instr)  # noqa: SLF001
        if lf._type_of(container) is not cls:  # noqa: SLF001
            lf._guard_type(container.value, cls, ver, state)  # noqa: SLF001

        start_v = lf._emit(ar.alloc(ConstInt, value=0)) if start_none else lf._int_of(start, state)  # noqa: SLF001
        if cls is str:
            stop_v = (
                lf._emit(ar.alloc(Length, kind=str, args=[container.value], state=state))  # noqa: SLF001
                if stop_none else
                lf._int_of(stop, state)  # noqa: SLF001
            )
            res: Value = lf._emit(ar.alloc(StrSlice, args=[container.value, start_v, stop_v]))  # noqa: SLF001
        else:
            stop_v = lf._emit(ar.alloc(ConstInt, value=0)) if stop_none else lf._int_of(stop, state)  # noqa: SLF001
            none_mask = (1 if start_none else 0) | (2 if stop_none else 0)
            op_cls, pass_state = _SLICE_OPS[cls]
            if pass_state:
                res = lf._emit(ar.alloc(  # noqa: SLF001
                    op_cls, args=[container.value, start_v, stop_v], none_mask=none_mask, state=state,
                ))
            else:
                res = lf._emit(ar.alloc(  # noqa: SLF001
                    op_cls, args=[container.value, start_v, stop_v], none_mask=none_mask,
                ))

        del st.stack[-3:]
        st.stack.append(Entry(res, owned=True))
        if container.owned:
            lf._release(instr, [container.value])  # noqa: SLF001
        if not start_none:
            lf._release_number(start)  # noqa: SLF001
        if not stop_none:
            lf._release_number(stop)  # noqa: SLF001
        return True

    def store_slice(self, instr: DecodedInstr) -> bool:
        lf = self._lf
        if lf._observed or lf._inline is not None:  # noqa: SLF001
            return False

        st = lf._state  # noqa: SLF001
        ar = lf._arena  # noqa: SLF001
        value, container, start, stop = st.stack[-4], st.stack[-3], st.stack[-2], st.stack[-1]
        if not is_plain_ref_entry(container) or not is_plain_ref_entry(value):
            return False

        profiled = lf._profile.operand_types(instr.offset)  # noqa: SLF001
        start_none = isinstance(start.value, Const) and start.value.obj is None
        stop_none = isinstance(stop.value, Const) and stop.value.obj is None
        st_t = None if start_none else lf._guess(start, profiled[2] if profiled else None)  # noqa: SLF001
        sp_t = None if stop_none else lf._guess(stop, profiled[3] if profiled else None)  # noqa: SLF001
        if (not start_none and st_t not in (None, int)) or (not stop_none and sp_t not in (None, int)):
            return False

        cls = lf._type_of(container)  # noqa: SLF001
        if cls is not None and cls is not list:
            return False
        if cls is None and profiled is not None and profiled[1] is not None and profiled[1] is not list:
            return False

        ver = _rt.type_version(list)
        if not ver:
            return False

        state = lf._frame_state(instr)  # noqa: SLF001
        if cls is not list:
            lf._guard_type(container.value, list, ver, state)  # noqa: SLF001

        start_v = lf._emit(ar.alloc(ConstInt, value=0)) if start_none else lf._int_of(start, state)  # noqa: SLF001
        stop_v = lf._emit(ar.alloc(ConstInt, value=0)) if stop_none else lf._int_of(stop, state)  # noqa: SLF001
        none_mask = (1 if start_none else 0) | (2 if stop_none else 0)
        lf._emit(ar.alloc(  # noqa: SLF001
            StoreListSlice,
            args=[container.value, start_v, stop_v, value.value],
            none_mask=none_mask,
            state=state,
        ))
        del st.stack[-4:]
        to_rel = [e.value for e in (value, container) if e.owned]
        if to_rel:
            lf._release(instr, to_rel)  # noqa: SLF001
        if not start_none:
            lf._release_number(start)  # noqa: SLF001
        if not stop_none:
            lf._release_number(stop)  # noqa: SLF001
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
        lf = self._lf
        st = lf._state  # noqa: SLF001
        ar = lf._arena  # noqa: SLF001
        is_big_cmp = (
            instr.offset in lf._big_ints or  # noqa: SLF001
            lf._profile.operand_big_int(instr.offset) or  # noqa: SLF001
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
                    lf._int_of(left, state) if l_unbox else  # noqa: SLF001
                    lf._emit(ar.alloc(ConstInt, value=ta.cast(Const, left.value).obj))  # noqa: SLF001
                )
                rv = (
                    lf._int_of(right, state) if r_unbox else  # noqa: SLF001
                    lf._emit(ar.alloc(ConstInt, value=ta.cast(Const, right.value).obj))  # noqa: SLF001
                )
                res = lf._emit(ar.alloc(IntCompare, cond=cond, args=[lv, rv]))  # noqa: SLF001
                self._finish_binary_num(left, right, res)
                return

            lb = lf._boxed(left)  # noqa: SLF001
            rb = lf._boxed(right)  # noqa: SLF001
            res = lf._emit(ar.alloc(  # noqa: SLF001
                IntCompareObj, cond=cond, cls_l=int, cls_r=int, args=[lb.value, rb.value], state=state,
            ))
            self._finish_binary_num(lb, rb, res)
            return

        # Straight-line `UnboxInt + IntCompare` by default: zero call-clobber diamonds, caches unboxed ints in
        # `st.ints` across `if/elif` chains, and enables `Release -> Close` demotion. Sites that actually see
        # big ints (>= 2**30) or >64-bit literals promote directly via `big_ints` -> `IntCompareObj`.
        has_huge_const = any(
            isinstance(e.value, Const) and
            type(e.value.obj) is int and
            not (-(1 << 63) <= e.value.obj < (1 << 63))
            for e in (left, right)
        )
        if has_huge_const and is_plain_ref_entry(left) and is_plain_ref_entry(right):
            res = lf._emit(ar.alloc(  # noqa: SLF001
                IntCompareObj, cond=cond, cls_l=int, cls_r=int, args=[left.value, right.value], state=state,
            ))
            self._finish_binary_num(left, right, res)
            return

        lv = (
            lf._emit(ar.alloc(ConstInt, value=ta.cast(Const, left.value).obj))  # noqa: SLF001
            if l_i64_const else
            lf._int_of(left, state)  # noqa: SLF001
        )
        rv = (
            lf._emit(ar.alloc(ConstInt, value=ta.cast(Const, right.value).obj))  # noqa: SLF001
            if r_i64_const else
            lf._int_of(right, state)  # noqa: SLF001
        )
        res = lf._emit(ar.alloc(IntCompare, cond=cond, args=[lv, rv]))  # noqa: SLF001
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
        lf = self._lf
        st = lf._state  # noqa: SLF001
        ar = lf._arena  # noqa: SLF001
        plain_hints = tuple(dict.fromkeys(
            c_hint for c_hint in (lt, rt)
            if c_hint is not None and c_hint not in (int, bool)
        ))
        vers: list[tuple[type, int]] = []
        for c_hint in plain_hints:
            ver = _rt.type_version(c_hint)
            if not ver:
                lf._as_itself(instr)  # noqa: SLF001
                return
            vers.append((c_hint, ver))

        for c_hint, ver in vers:
            lf._emit(ar.alloc(  # noqa: SLF001
                GuardClassVersion,
                args=[lf._emit(ar.alloc(Const, obj=c_hint, type=type))],  # noqa: SLF001
                version=ver,
                state=state,
            ))
            lf.pin(c_hint)

        has_unboxed = any(e.value.rep in (Rep.INT, Rep.BOOL) or e.value in st.ints for e in (left, right))
        is_big_cmp = (
            instr.offset in lf._big_ints or  # noqa: SLF001
            lf._profile.operand_big_int(instr.offset) or  # noqa: SLF001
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
            res = lf._emit(ar.alloc(IntCompare, cond=cond, args=[lv, rv]))  # noqa: SLF001
            del st.stack[-2:]
            owned_sub = [
                e.value
                for e, tp in ((left, lt), (right, rt))
                if e.owned and e.value.rep is Rep.REF and tp not in (int, bool)
            ]
            if owned_sub:
                st.stack.append(Entry(res))
                for e, tp in ((left, lt), (right, rt)):
                    if e.owned and e.value.rep is Rep.REF and tp in (int, bool):
                        lf._release_number(e)  # noqa: SLF001
                lf._release(instr, owned_sub)  # noqa: SLF001
            else:
                lf._release_number(left)  # noqa: SLF001
                lf._release_number(right)  # noqa: SLF001
                st.stack.append(Entry(res))
            return

        lb = lf._boxed(left) if left.value.rep is not Rep.REF else left  # noqa: SLF001
        rb = lf._boxed(right) if right.value.rep is not Rep.REF else right  # noqa: SLF001
        res = lf._emit(ar.alloc(  # noqa: SLF001
            IntCompareObj,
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
        lf = self._lf
        ar = lf._arena  # noqa: SLF001
        if entry.value.rep is Rep.INT or entry.value in lf._state.ints:  # noqa: SLF001
            return lf._int_of(entry, state)  # noqa: SLF001
        if entry.value.rep is Rep.BOOL:
            return lf._emit(ar.alloc(BoolToInt, args=[entry.value]))  # noqa: SLF001
        if (
                isinstance(entry.value, Const) and
                self.is_plain_int_cmp(type(entry.value.obj)) and
                -(1 << 63) <= int(entry.value.obj) < (1 << 63)
        ):
            return lf._emit(ar.alloc(ConstInt, value=int(entry.value.obj)))  # noqa: SLF001
        if tp is int:
            return lf._int_of(entry, state)  # noqa: SLF001
        cls_hint = tp if tp is not None else other_tp
        return lf._emit(ar.alloc(UnboxIntIndex, cls=cls_hint, args=[entry.value], state=state))  # noqa: SLF001

    def _compare_fallbacks(
            self,
            instr: DecodedInstr,
            cond: str | None,
            left: Entry,
            right: Entry,
            lt: type | None,
            rt: type | None,
            state: FrameState,
    ) -> None:
        lf = self._lf
        st = lf._state  # noqa: SLF001
        ar = lf._arena  # noqa: SLF001
        if (
                cond is not None and
                cond in _DUNDER_COMPARES and
                self._try_dunder_splice(instr, _DUNDER_COMPARES[cond], left, right, lt, rt)
        ):
            if instr.oparg & 16:
                top = st.stack[-1]
                if top.value.rep is not Rep.BOOL:
                    if isinstance(top.value, Const):
                        st.stack[-1] = Entry(lf._emit(ar.alloc(ConstBool, value=bool(top.value.obj))))  # noqa: SLF001
                    else:
                        st.stack[-1] = Entry(lf._emit(ar.alloc(IsTrue, args=[top.value])))  # noqa: SLF001
            return

        if (
                cond in ('eq', 'ne') and
                not lf._observed and  # noqa: SLF001
                bool(instr.oparg & 16) and
                lf._inline is None and  # noqa: SLF001
                lf.can_call_out(instr) and
                is_plain_ref_entry(left) and
                is_plain_ref_entry(right) and
                (id_info := self.identity_const(right, 1) or self.identity_const(left, 0)) is not None
        ):
            side, const_cls, const_ver = id_info
            if const_ver:
                const_v = right.value if side == 1 else left.value
                lf._guard_type(const_v, const_cls, const_ver, state)  # noqa: SLF001
                lf.pin(const_cls)

            lf.call_out()
            left, right = st.stack[-2], st.stack[-1]
            then = lf._after(instr)  # noqa: SLF001
            res = lf._emit(ar.alloc(  # noqa: SLF001
                Compare,
                args=[left.value, right.value],
                instr=instr,
                op=instr.oparg >> 5,
                as_bool=True,
                identity_side=side,
                state=lf._frame_state(instr),  # noqa: SLF001
                rep=Rep.BOOL,
            ))
            del st.stack[-2:]
            st.stack.append(Entry(res))
            lf._release(instr, [e.value for e in (left, right) if e.owned and e.value.rep is Rep.REF])  # noqa: SLF001
            lf.ran_python(then)
            return

        despec = lf._callee_despecialized if lf._inline is not None else lf._despecialized  # noqa: SLF001
        if (
                cond in ('eq', 'ne') and
                not lf._observed and  # noqa: SLF001
                lf._speculates and  # noqa: SLF001
                instr.offset not in despec and
                is_plain_ref_entry(left) and
                is_plain_ref_entry(right) and
                self.can_poly_eq(lt, rt)
        ):
            self._emit_poly_eq(instr, cond == 'ne', left, right, state)
            return

        if lf._inline is not None and lf.can_call_out(instr):  # noqa: SLF001
            lf.call_out()
            left, right = st.stack[-2], st.stack[-1]
            as_bool = bool(instr.oparg & 16)
            then = lf._after(instr)  # noqa: SLF001
            res = lf._emit(ar.alloc(  # noqa: SLF001
                Compare,
                args=[left.value, right.value],
                instr=instr,
                op=instr.oparg >> 5,
                as_bool=as_bool,
                state=lf._frame_state(instr, next_instr=then),  # noqa: SLF001
                rep=Rep.BOOL if as_bool else Rep.REF,
            ))
            del st.stack[-2:]
            st.stack.append(Entry(res, owned=not as_bool))
            lf._release(instr, [e.value for e in (left, right) if e.owned and e.value.rep is Rep.REF])  # noqa: SLF001
            lf.ran_python(then)
            return

        lf._as_itself(instr)  # noqa: SLF001

    def _emit_poly_eq(
            self,
            instr: DecodedInstr,
            neg: bool,
            left: Entry,
            right: Entry,
            state: FrameState,
    ) -> None:
        lf = self._lf
        st = lf._state  # noqa: SLF001
        ar = lf._arena  # noqa: SLF001
        if isinstance(right.value, Const) and right.value.obj is None:
            res_pe = lf.emit(ar.alloc(PolyEq, mode='none', negate=neg, args=[left.value], state=state))
        elif isinstance(left.value, Const) and left.value.obj is None:
            res_pe = lf.emit(ar.alloc(PolyEq, mode='none', negate=neg, args=[right.value], state=state))
        elif lf.known_type(right.value) is str:
            res_pe = lf.emit(ar.alloc(PolyEq, mode='str', negate=neg, args=[left.value, right.value], state=state))
        elif lf.known_type(left.value) is str:
            res_pe = lf.emit(ar.alloc(PolyEq, mode='str', negate=neg, args=[right.value, left.value], state=state))
        else:
            res_pe = lf.emit(ar.alloc(PolyEq, mode='obj', negate=neg, args=[left.value, right.value], state=state))
        del st.stack[-2:]
        st.stack.append(Entry(res_pe))
        lf._release(instr, [e.value for e in (left, right) if e.owned])  # noqa: SLF001

    def compare_op(self, instr: DecodedInstr) -> None:
        lf = self._lf
        st = lf._state  # noqa: SLF001
        ar = lf._arena  # noqa: SLF001
        cond = _COMPARE.get(instr.oparg >> 5)
        left, right = st.stack[-2], st.stack[-1]
        profiled = lf._profile.operand_types(instr.offset) or (None, None)  # noqa: SLF001
        lt, rt = lf._guess(left, profiled[0]), lf._guess(right, profiled[1])  # noqa: SLF001
        state = lf._frame_state(instr)  # noqa: SLF001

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

        if cond is not None and {lt, rt} <= {int, float} and float in (lt, rt):
            res = lf._emit(ar.alloc(  # noqa: SLF001
                FloatCompare,
                cond=cond,
                args=[
                    lf._float_of(left, lt, state, exact=True),  # noqa: SLF001
                    lf._float_of(right, rt, state, exact=True),  # noqa: SLF001
                ],
            ))
            self._finish_binary_num(left, right, res)
            return

        nums = lf._profile.operand_numbers(instr.offset)  # noqa: SLF001
        if (
                cond is not None and
                nums is not None and
                len(nums) == 2 and
                (lt in (int, float) or nums[0]) and
                (rt in (int, float) or nums[1]) and
                _is_num_or_plain_ref(left) and
                _is_num_or_plain_ref(right)
        ):
            res = lf._emit(ar.alloc(  # noqa: SLF001
                FloatCompare,
                cond=cond,
                args=[
                    lf._number_val(left, lt, state, exact=True),  # noqa: SLF001
                    lf._number_val(right, rt, state, exact=True),  # noqa: SLF001
                ],
            ))
            self._finish_binary_num(left, right, res)
            return

        if cond in ('eq', 'ne') and lt is str and rt is str and self.strs(left, right, state):
            # two strs, equal or not (docs/86): a flag, the operands where they are - and giving a str up runs nothing
            res = lf._emit(ar.alloc(StrEqual, negate=cond == 'ne', args=[left.value, right.value]))  # noqa: SLF001
            self._finish_binary_num(left, right, res)
            return

        if cond in ('eq', 'ne') and lt is bytes and rt is bytes and self.exact_pair(left, right, bytes, state):
            res = lf._emit(ar.alloc(BytesEqual, negate=cond == 'ne', args=[left.value, right.value]))  # noqa: SLF001
            self._finish_binary_num(left, right, res)
            return

        if cond is not None and lt is tuple and rt is tuple and self.exact_pair(left, right, tuple, state):
            if cond in ('eq', 'ne'):
                res = lf._emit(ar.alloc(  # noqa: SLF001
                    TupleEqual, negate=cond == 'ne', args=[left.value, right.value], state=state,
                ))
            else:
                res = lf.emit(ar.alloc(TupleCompare, op=cond, args=[left.value, right.value], state=state))
            del st.stack[-2:]
            st.stack.append(Entry(res))
            lf._release(instr, [e.value for e in (left, right) if e.owned])  # noqa: SLF001
            return

        if (
                cond in ('eq', 'ne') and
                lt is type(None) and
                rt is type(None) and
                is_plain_ref_entry(left) and
                is_plain_ref_entry(right)
        ):
            if lf._type_of(left) is not type(None):  # noqa: SLF001
                lf._emit(ar.alloc(GuardIs, args=[left.value], obj=None, state=state))  # noqa: SLF001
            if lf._type_of(right) is not type(None):  # noqa: SLF001
                lf._emit(ar.alloc(GuardIs, args=[right.value], obj=None, state=state))  # noqa: SLF001
            res = lf._emit(ar.alloc(ConstBool, value=(cond == 'eq')))  # noqa: SLF001
            del st.stack[-2:]
            st.stack.append(Entry(res))
            lf._release(instr, [e.value for e in (left, right) if e.owned])  # noqa: SLF001
            return

        if (
                cond in ('eq', 'ne') and
                lt is not None and
                lt is rt and
                lt not in (int, float, str) and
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
            # Two instances of a single type whose __eq__/__ne__ is object's identity comparison (e.g. enum.Enum).
            if lf._type_of(left) is not lt:  # noqa: SLF001
                lf._guard_type(left.value, lt, ver, state)  # noqa: SLF001
            if lf._type_of(right) is not lt:  # noqa: SLF001
                lf._guard_type(right.value, lt, ver, state)  # noqa: SLF001
            same = lf._emit(ar.alloc(IsSame, args=[left.value, right.value]))  # noqa: SLF001
            res = lf._emit(ar.alloc(BoolNot, args=[same])) if cond == 'ne' else same  # noqa: SLF001
            del st.stack[-2:]
            st.stack.append(Entry(res))
            lf._release(instr, [e.value for e in (left, right) if e.owned])  # noqa: SLF001
            return

        self._compare_fallbacks(instr, cond, left, right, lt, rt, state)
