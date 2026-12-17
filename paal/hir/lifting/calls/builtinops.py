"""
Inline HIR emitters for specialized builtin functions and C method descriptors (`CallRules.builtin`).

Each method lowers one specific builtin or container method directly into scalar/typed HIR ops (avoiding callout
overhead) and returns `True` on success or `False` to fall through to general `CallRules.call`.
"""
import abc
import array
import builtins
import collections
import ctypes as ct
import sys
import types
import typing as ta
import weakref

from .... import _rt
from ....bytecode.decoding import DecodedInstr
from ....cpy.layout import object_layout
from ....sites.calls import _abc_shortcut
from ...ir.ops import MEMBER_STORE_LEAVES
from ...ir.ops import AbcToken
from ...ir.ops import ArrayAppendInt
from ...ir.ops import ArrayPopInt
from ...ir.ops import BoolNot
from ...ir.ops import BoxBool
from ...ir.ops import BuildEmptyDict
from ...ir.ops import BuildEmptySet
from ...ir.ops import BuildList
from ...ir.ops import BytesToInt
from ...ir.ops import Chr
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstInt
from ...ir.ops import DeleteField
from ...ir.ops import DictGet
from ...ir.ops import DictLookupTuple2
from ...ir.ops import DictPop
from ...ir.ops import Dup
from ...ir.ops import FloatAbs
from ...ir.ops import FloatBinary
from ...ir.ops import FloatSqrt
from ...ir.ops import FloatToInt
from ...ir.ops import FloatTrig
from ...ir.ops import GuardCFunction
from ...ir.ops import GuardClassVersion
from ...ir.ops import GuardFieldIs
from ...ir.ops import GuardIs
from ...ir.ops import IntAbs
from ...ir.ops import IntBinary
from ...ir.ops import IntBitCount
from ...ir.ops import IntBitLength
from ...ir.ops import IntCompare
from ...ir.ops import IntToFloat
from ...ir.ops import IntToStr
from ...ir.ops import IsInstance
from ...ir.ops import IsInstanceKnown
from ...ir.ops import IsNone
from ...ir.ops import IsSubclass
from ...ir.ops import IsSubclassKnown
from ...ir.ops import Length
from ...ir.ops import ListAppend
from ...ir.ops import ListExtend
from ...ir.ops import Ord
from ...ir.ops import ReadGlobal
from ...ir.ops import ResolveMethod
from ...ir.ops import SetAdd
from ...ir.ops import SetDiscard
from ...ir.ops import SetIsDisjoint
from ...ir.ops import StoreField
from ...ir.ops import StoreMember
from ...ir.ops import Truth
from ...ir.ops import TypeOf
from ...ir.ops import UnboxInt
from ...ir.ops import VirtualBoundMethod
from ...ir.ops import VirtualEmptyDict
from ...ir.ops import VirtualTuple
from ...ir.ops import WeakrefGet
from ...ir.ops import WeakrefNew
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.values import Value
from ...profiling.kinds.callees import Callee
from ...profiling.kinds.callees import Callees
from ...profiling.kinds.operand_types import OperandTypes
from ...profiling.kinds.operand_types import Seen
from ...profiling.profile import EmptyProfile
from ..attributes import can_unbox_for_member
from ..attributes import unbox_for_member
from ..builtins import TRUTHS
from ..builtins import is_pure_key_cls
from ..builtins import is_pure_or_tuple_key_cls
from ..plans import plan_delete_via_object
from ..plans import plan_dunder_method
from ..plans import plan_member_store
from ..rules import Lifting
from ..tracking import IMMUTABLE_TYPES
from ..tracking import NUMBERS
from ..tracking import SAFE
from ..tracking import Entry
from .purec import is_truthy_or_none


##


_OBJ = object_layout()
_NONE_TYPE = type(None)

_GETATTR_ML = ct.c_void_p.from_address(id(builtins.getattr) + _OBJ.cfunction_ml_offset).value or 0

_INT_FROM_BYTES_REF = int.from_bytes
_INT_FROM_BYTES_ML = ct.c_void_p.from_address(id(_INT_FROM_BYTES_REF) + _OBJ.cfunction_ml_offset).value or 0

_LENGTHS: frozenset[type] = frozenset({
    list,
    tuple,
    str,
    bytes,
    bytearray,
    dict,
    frozendict,
    set,
    frozenset,
    array.array,
    collections.deque,
})

_abc_inited = False


def ensure_abc_setup() -> None:
    global _abc_inited
    if not _abc_inited:
        _abc_shortcut()
        _abc_inited = True


def _plain_classes(asked: object) -> bool:
    """Whether `asked` is a class whose metaclass is `type`, or a tuple of nothing but such."""

    if type(asked) is tuple:
        return bool(asked) and all(type(item) is type for item in asked)
    return type(asked) is type


def _exact_plain_types(asked: object) -> tuple[type, ...]:
    if type(asked) is type:
        return (asked,)
    if type(asked) is tuple and 1 <= len(asked) <= 6 and all(type(item) is type for item in asked):
        return asked
    return ()


def _abc_or_sga_kind(asked: object) -> tuple[str, type] | None:
    if not _rt.abc_counter_addr():
        return None
    if type(asked) is abc.ABCMeta:
        return ('abc', ta.cast(type, asked))
    sga = getattr(ta, '_SpecialGenericAlias', None)
    if sga is not None and type(asked) is sga:
        origin = getattr(asked, '__origin__', None)
        if type(origin) is abc.ABCMeta:
            return ('sga_abc', ta.cast(type, origin))
    return None


def _len_kind(c: type | None) -> type | None:
    if c is None:
        return None
    if c in _LENGTHS:
        return c
    if issubclass(c, list) and getattr(c, '__len__', None) is list.__len__:
        return list
    if issubclass(c, tuple) and getattr(c, '__len__', None) is tuple.__len__:
        return tuple
    return None


##


class BuiltinOpEmitters:
    """Focused inline emitters for specialized builtins and container/descriptor methods."""

    def __init__(self, lifting: Lifting) -> None:
        super().__init__()

        self._l = lifting

    @property
    def lifting(self) -> Lifting:
        return self._l

    def all_ref_args(self, nargs: int) -> bool:
        st = self._l.state
        return not any(e.value.rep is not Rep.REF or e.local is not None for e in st.stack[len(st.stack) - nargs:])

    def observed_call_args(
            self,
            offset: int,
            nargs: int,
            *,
            cal: Callee | None = None,
    ) -> tuple[Seen | None, ...]:
        """Recorded argument types for a CALL site from OperandTypes (1..2 args) / Callees.arg0_cls (1..3 args)."""

        lf = self._l
        if nargs in (1, 2):
            seen_ops = lf.profile.read(OperandTypes, offset)
            if seen_ops is not None:
                return seen_ops
        if nargs in (1, 2, 3):
            if cal is None:
                cal = lf.profile.read(Callees, offset)
            if cal is not None and cal.arg0_cls is not None:
                return (Seen(1, cal.arg0_cls),)
        return ()

    # Method-call inline emitters (`not may_be_null(nothing, st)`)

    def object_init(self, instr: DecodedInstr) -> bool:
        st = self._l.state
        self_entry = st.stack[-1]
        del st.stack[-2:]
        st.stack.append(Entry(self._l.emit(self._l.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
        if self_entry.owned and self_entry.value.rep is Rep.REF:
            self._l.release(instr, [self_entry.value])
        return True

    def list_append(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        if (
            lf.observed or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            (recv_cls := lf.known_type(st.stack[-2].value)) is None or
            not issubclass(recv_cls, list)
        ):
            return False

        recv = st.stack[-2]
        arg_entry = lf.as_object(st.stack[-1])
        lf.emit(lf.arena.alloc(ListAppend, args=[recv.value, arg_entry.value], owned=arg_entry.owned))
        del st.stack[-3:]
        st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
        if lf.inline is not None:
            lf.inline.done = True
        if recv.owned:
            lf.release(instr, [recv.value])
        return True

    def array_append(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        if (
            lf.observed or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            lf.known_type(st.stack[-2].value) is not array.array
        ):
            return False

        recv = st.stack[-2]
        arg_e = st.stack[-1]
        ival: Value | None = None
        state = lf.frame_state(instr)

        if arg_e.value.rep is Rep.INT:
            ival = arg_e.value
        elif arg_e.value.rep is Rep.REF and arg_e.local is None:
            arg_cls = lf.known_type(arg_e.value)
            obs = self.observed_call_args(instr.offset, 1) if arg_cls is None else ()
            if (
                arg_cls is int or
                (obs and obs[0] is not None and obs[0].one is int and not obs[0].big_int)
            ):
                ival = lf.emit(lf.arena.alloc(UnboxInt, args=[arg_e.value], state=state))

        if ival is None:
            return False

        lf.emit(lf.arena.alloc(ArrayAppendInt, args=[recv.value, ival], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
        if lf.inline is not None:
            lf.inline.done = True
        rel = [e.value for e in (recv, arg_e) if e.owned and e.value.rep is Rep.REF]
        if rel:
            lf.release(instr, rel)
        return True

    def array_pop(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        if (
            lf.observed or
            st.stack[-1].value.rep is not Rep.REF or
            st.stack[-1].local is not None or
            lf.known_type(st.stack[-1].value) is not array.array
        ):
            return False

        recv = st.stack[-1]
        pop_v = lf.emit(lf.arena.alloc(ArrayPopInt, args=[recv.value], state=lf.frame_state(instr)))
        del st.stack[-2:]
        st.stack.append(Entry(pop_v))
        if lf.inline is not None:
            lf.inline.done = True
        if recv.owned:
            lf.release(instr, [recv.value])
        return True

    def list_extend(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        if (
            lf.observed or
            (lf.inline is not None and lf.inline.resumed is None) or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            st.stack[-1].value.rep is not Rep.REF or
            st.stack[-1].local is not None or
            (recv_cls := lf.known_type(st.stack[-2].value)) is None or
            not issubclass(recv_cls, list) or
            not (
                isinstance(st.stack[-1].value, VirtualTuple) or
                lf.known_type(st.stack[-1].value) in (list, tuple)
            )
        ):
            return False

        recv, arg_entry = st.stack[-2], st.stack[-1]
        state = lf.frame_state(instr)
        if isinstance(arg_entry.value, VirtualTuple):
            for elem in arg_entry.value.args:
                obj = lf.as_object(Entry(elem, owned=False))
                lf.emit(lf.arena.alloc(ListAppend, args=[recv.value, obj.value], owned=obj.owned))
        else:
            lf.emit(lf.arena.alloc(ListExtend, args=[recv.value, arg_entry.value], state=state))

        del st.stack[-3:]
        st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
        if lf.inline is not None:
            lf.inline.done = True
        lf.release(instr, [e.value for e in (recv, arg_entry) if e.owned and e.value.rep is Rep.REF])
        return True

    def set_isdisjoint(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        if (
            lf.observed or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            lf.known_type(st.stack[-2].value) not in (set, frozenset) or
            st.stack[-1].value.rep is not Rep.REF or
            st.stack[-1].local is not None or
            isinstance(st.stack[-1].value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) or
            lf.known_type(st.stack[-1].value) not in (None, set, frozenset)
        ):
            return False

        recv, arg_e = st.stack[-2], st.stack[-1]
        res_dj = lf.emit(lf.arena.alloc(
            SetIsDisjoint,
            args=[recv.value, arg_e.value],
            state=lf.frame_state(instr),
        ))
        del st.stack[-3:]
        st.stack.append(Entry(res_dj))
        lf.release(instr, [e.value for e in (recv, arg_e) if e.owned and e.value.rep is Rep.REF])
        return True

    def int_bitop(self, instr: DecodedInstr, op_cls: type[IntBitLength | IntBitCount]) -> bool:
        lf = self._l
        st = lf.state
        if lf.observed:
            return False
        recv = st.stack[-1]
        if recv.value.rep is Rep.INT:
            res_i = lf.emit(op_cls(args=[recv.value], unboxed=True, state=lf.frame_state(instr)))
            del st.stack[-2:]
            st.stack.append(Entry(res_i))
            return True
        if recv.value.rep is Rep.REF and recv.local is None and lf.known_type(recv.value) in (int, bool):
            res_i = lf.emit(op_cls(args=[recv.value], unboxed=False, state=lf.frame_state(instr)))
            del st.stack[-2:]
            st.stack.append(Entry(res_i))
            if recv.owned:
                lf.release(instr, [recv.value])
            return True
        return False

    def set_mut(self, instr: DecodedInstr, *, is_add: bool) -> bool:
        lf = self._l
        st = lf.state
        if (
            lf.observed or
            st.stack[-2].value.rep is not Rep.REF or
            st.stack[-2].local is not None or
            lf.known_type(st.stack[-2].value) is not set
        ):
            return False

        recv = st.stack[-2]
        key_e = st.stack[-1]
        if key_e.value.rep is Rep.INT:
            state = lf.frame_state(instr)
            if is_add:
                lf.emit(lf.arena.alloc(SetAdd, key_type=int, args=[recv.value, key_e.value], state=state))
                del st.stack[-3:]
                st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
                if lf.inline is not None:
                    lf.inline.done = True
                if recv.owned:
                    lf.release(instr, [recv.value])
                return True

            was = lf.emit(lf.arena.alloc(SetDiscard, key_type=int, args=[recv.value, key_e.value], state=state))
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
            if lf.inline is not None:
                lf.inline.done = True
            rel_list: list[Value | None] = [was]
            if recv.owned:
                rel_list.append(recv.value)
            lf.release(instr, rel_list)
            return True

        if not self._allow_pure_call_key(instr, key_e):
            return False

        if (
            key_e.value.rep is not Rep.REF or
            key_e.local is not None or
            isinstance(key_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            key_e = st.stack[-1] = lf.as_object(key_e)

        state = lf.frame_state(instr)
        if is_add:
            lf.emit(lf.arena.alloc(SetAdd, args=[recv.value, key_e.value], state=state))
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
            if lf.inline is not None:
                lf.inline.done = True
            lf.release(instr, [e.value for e in (recv, key_e) if e.owned and e.value.rep is Rep.REF])
            return True

        was = lf.emit(lf.arena.alloc(SetDiscard, args=[recv.value, key_e.value], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
        if lf.inline is not None:
            lf.inline.done = True
        rel_list = [was]
        rel_list.extend(e.value for e in (recv, key_e) if e.owned and e.value.rep is Rep.REF)
        lf.release(instr, rel_list)
        return True

    # Plain-call inline emitters (`isinstance(nothing, Null)`)

    def math_sqrt(self, instr: DecodedInstr) -> bool:
        """Pure inline hardware `sqrtsd`/`fsqrt` for `math.sqrt(x)` on float, int, or polymorphic int|float inputs."""

        lf = self._l
        if lf.observed:
            return False
        st = lf.state
        arg = st.stack[-1]
        seen = lf.profile.operand_types(instr.offset)
        at = lf.taken_for(arg, seen[0] if seen else None)
        nums = lf.profile.operand_numbers(instr.offset)
        is_num = bool(nums and nums[0])
        if arg.value.rep not in (Rep.FLOAT, Rep.INT) and at not in (float, int) and not is_num:
            return False
        state = lf.frame_state(instr)
        fval = lf.number_val(arg, at, state) if (is_num and at is None) else lf.float_of(arg, at, state)
        res = lf.emit(lf.arena.alloc(FloatSqrt, args=[fval], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(res))
        if arg.owned and arg.value.rep is Rep.REF:
            lf.release(instr, [arg.value])
        return True

    def math_trig(self, instr: DecodedInstr, op_name: str) -> bool:
        """Direct unboxed libm `sin`/`cos` for `math.sin(x)` / `math.cos(x)` on float, int, or int|float inputs."""

        lf = self._l
        if lf.observed:
            return False
        st = lf.state
        arg = st.stack[-1]
        seen = lf.profile.operand_types(instr.offset)
        at = lf.taken_for(arg, seen[0] if seen else None)
        nums = lf.profile.operand_numbers(instr.offset)
        is_num = bool(nums and nums[0])
        if arg.value.rep not in (Rep.FLOAT, Rep.INT) and at not in (float, int) and not is_num:
            return False
        state = lf.frame_state(instr)
        fval = lf.number_val(arg, at, state) if (is_num and at is None) else lf.float_of(arg, at, state)
        res = lf.emit(lf.arena.alloc(FloatTrig, op=op_name, args=[fval], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(res))
        if arg.owned and arg.value.rep is Rep.REF:
            lf.release(instr, [arg.value])
        return True

    def abs_of(self, instr: DecodedInstr) -> bool:
        """Inline unboxed `abs(x)` for exact `int` (s59) or `float` (sign-bit clear)."""

        lf = self._l
        if lf.observed:
            return False
        st = lf.state
        arg = st.stack[-1]
        seen = lf.profile.operand_types(instr.offset)
        at = lf.taken_for(arg, seen[0] if seen else None)
        if arg.value.rep is Rep.INT or (arg.value.rep is Rep.REF and at is int):
            state = lf.frame_state(instr)
            iv = lf.int_of(arg, state)
            res = lf.emit(lf.arena.alloc(IntAbs, args=[iv], state=state))
        elif arg.value.rep is Rep.FLOAT or (arg.value.rep is Rep.REF and at is float):
            state = lf.frame_state(instr)
            fv = lf.float_of(arg, at, state)
            res = lf.emit(lf.arena.alloc(FloatAbs, args=[fv]))
        else:
            return False

        del st.stack[-3:]
        st.stack.append(Entry(res))
        if arg.owned and arg.value.rep is Rep.REF:
            lf.release(instr, [arg.value])
        return True

    def minmax2_of(self, instr: DecodedInstr, kind: str) -> bool:
        """Inline unboxed 2-arg `min(a, b)` / `max(a, b)` when both operands are exact `int` or both `float`."""

        lf = self._l
        if lf.observed:
            return False
        st = lf.state
        left, right = st.stack[-2], st.stack[-1]
        seen = lf.profile.operand_types(instr.offset)
        lt = lf.taken_for(left, seen[0] if seen and len(seen) >= 2 else None)
        rt = lf.taken_for(right, seen[1] if seen and len(seen) >= 2 else None)
        is_int_l = left.value.rep is Rep.INT or (left.value.rep is Rep.REF and lt is int)
        is_int_r = right.value.rep is Rep.INT or (right.value.rep is Rep.REF and rt is int)
        is_flt_l = left.value.rep is Rep.FLOAT or (left.value.rep is Rep.REF and lt is float)
        is_flt_r = right.value.rep is Rep.FLOAT or (right.value.rep is Rep.REF and rt is float)
        if is_int_l and is_int_r:
            state = lf.frame_state(instr)
            lv = lf.int_of(left, state)
            rv = lf.int_of(right, state)
            res = lf.emit(lf.arena.alloc(IntBinary, op=kind, args=[lv, rv], state=state))
        elif is_flt_l and is_flt_r:
            state = lf.frame_state(instr)
            lv = lf.float_of(left, lt, state)
            rv = lf.float_of(right, rt, state)
            res = lf.emit(lf.arena.alloc(FloatBinary, op=kind, args=[lv, rv], state=state))
        else:
            return False

        del st.stack[-4:]
        st.stack.append(Entry(res))
        rels = [e.value for e in (left, right) if e.owned and e.value.rep is Rep.REF]
        if rels:
            lf.release(instr, rels)
        return True

    def ord_of(self, instr: DecodedInstr) -> bool:
        """Inline `ord(c)` for 1-char compact `str` or 1-byte `bytes` returning unboxed `Rep.INT`."""

        lf = self._l
        if lf.observed or not self.all_ref_args(1):
            return False
        st = lf.state
        arg = st.stack[-1]
        seen = lf.profile.operand_types(instr.offset)
        at = lf.taken_for(arg, seen[0] if seen else None)
        if at is not None and at not in (str, bytes):
            return False
        state = lf.frame_state(instr)
        res = lf.emit(lf.arena.alloc(Ord, args=[arg.value], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(res))
        if arg.owned:
            lf.release(instr, [arg.value])
        return True

    def int_from_bytes(
            self,
            instr: DecodedInstr,
            *,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        """Unsigned `int.from_bytes(b[, 'big'|'little'])` on exact `bytes` -> unboxed `Rep.INT` (`BytesToInt`)."""

        lf = self._l
        st = lf.state
        nargs = instr.oparg
        if lf.observed or not self.all_ref_args(nargs):
            return False
        b_e = st.stack[-nargs]
        if (
            b_e.value.rep is not Rep.REF or
            b_e.local is not None or
            isinstance(b_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            return False

        big_endian = True
        if nargs == 2:
            ord_e = st.stack[-1]
            if not (isinstance(ord_e.value, Const) and ord_e.value.obj in ('big', 'little')):
                return False
            big_endian = ord_e.value.obj == 'big'

        seen = lf.profile.operand_types(instr.offset)
        bt = lf.taken_for(b_e, seen[0] if seen else None)
        if bt is not bytes:
            return False

        ver = _rt.type_version(bytes)
        if lf.known_type(b_e.value) is not bytes and not ver:
            return False

        state = lf.frame_state(instr)
        if guard_callee is not None:
            lf.pin(guard_callee[1])
            lf.emit(lf.arena.alloc(
                GuardCFunction, args=[guard_callee[0].value], func=guard_callee[1], state=state,
            ))

        if lf.known_type(b_e.value) is not bytes:
            lf.guard_type(b_e.value, bytes, ver, state)

        res = lf.emit(lf.arena.alloc(BytesToInt, big_endian=big_endian, args=[b_e.value], state=state))
        n_in = nargs + 2
        popped = st.stack[len(st.stack) - n_in:]
        del st.stack[len(st.stack) - n_in:]
        st.stack.append(Entry(res))
        rels = [e.value for e in popped if e.owned and e.value.rep is Rep.REF]
        if rels:
            lf.release(instr, rels)
        return True

    def chr_of(self, instr: DecodedInstr) -> bool:
        """Inline `chr(i)` returning immortal ASCII singleton for `0 <= i < 128`."""

        lf = self._l
        if lf.observed:
            return False
        st = lf.state
        arg = st.stack[-1]
        seen = lf.profile.operand_types(instr.offset)
        at = lf.taken_for(arg, seen[0] if seen else None)
        if arg.value.rep is not Rep.INT and at is not int:
            return False
        state = lf.frame_state(instr)
        iv = lf.int_of(arg, state)
        res = lf.emit(lf.arena.alloc(Chr, args=[iv], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(res, owned=True))
        if arg.owned and arg.value.rep is Rep.REF:
            lf.release(instr, [arg.value])
        return True

    def identity_ctor(self, instr: DecodedInstr, cls: type) -> bool:
        """Pure identity fast-path for `str(s)`, `int(i)`, `float(f)`, `bytes(b)`, `tuple(t)`, and `float(int)`."""

        lf = self._l
        st = lf.state
        arg = st.stack[-1]
        v = arg.value
        if arg.local is not None:
            return False

        if v.rep is Rep.INT:
            if cls is int:
                del st.stack[-3:]
                st.stack.append(arg)
                return True
            if cls is float:
                f = lf.emit(lf.arena.alloc(IntToFloat, args=[v]))
                del st.stack[-3:]
                st.stack.append(Entry(f))
                return True
            if cls is str:
                s = lf.emit(lf.arena.alloc(IntToStr, args=[v]))
                del st.stack[-3:]
                st.stack.append(Entry(s, owned=True))
                return True
            return False

        if v.rep is Rep.FLOAT:
            if cls is float:
                del st.stack[-3:]
                st.stack.append(arg)
                return True
            if cls is int:
                iv = lf.emit(lf.arena.alloc(FloatToInt, args=[v], state=lf.frame_state(instr)))
                del st.stack[-3:]
                st.stack.append(Entry(iv))
                return True
            return False

        if v.rep is not Rep.REF or isinstance(v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            return False
        known = lf.known_type(v)
        if known is None:
            cal = lf.profile.read(Callees, instr.offset)
            seen_cls = cal.arg0_cls if cal is not None else None
        else:
            seen_cls = known

        if seen_cls is cls:
            if known is not cls:
                ver = _rt.type_version(cls)
                if not ver:
                    return False
                lf.guard_type(v, cls, ver, lf.frame_state(instr))
            del st.stack[-3:]
            if arg.owned:
                st.stack.append(arg)
            else:
                st.stack.append(Entry(lf.emit(lf.arena.alloc(Dup, args=[v], type=cls)), owned=True))
            return True

        if cls is float and seen_cls is int:
            u = lf.emit(lf.arena.alloc(UnboxInt, args=[v], state=lf.frame_state(instr)))
            f = lf.emit(lf.arena.alloc(IntToFloat, args=[u]))
            del st.stack[-3:]
            st.stack.append(Entry(f))
            if arg.owned:
                lf.release(instr, [v])
            return True

        if cls is int and seen_cls is float:
            state = lf.frame_state(instr)
            fv = lf.float_of(arg, float, state)
            iv = lf.emit(lf.arena.alloc(FloatToInt, args=[fv], state=state))
            del st.stack[-3:]
            st.stack.append(Entry(iv))
            if arg.owned:
                lf.release(instr, [v])
            return True

        if cls is str and seen_cls is int:
            if known is not int:
                ver = _rt.type_version(int)
                if not ver:
                    return False
                lf.guard_type(v, int, ver, lf.frame_state(instr))
            s = lf.emit(lf.arena.alloc(IntToStr, args=[v]))
            del st.stack[-3:]
            st.stack.append(Entry(s, owned=True))
            if arg.owned:
                lf.release(instr, [v])
            return True

        return False

    def weakref_new(self, instr: DecodedInstr) -> bool:
        lf = self._l
        if lf.observed or (lf.inline is not None and lf.inline.resumed is None) or not self.all_ref_args(1):
            return False
        st = lf.state
        arg = st.stack[-1]
        if isinstance(arg.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            arg = st.stack[-1] = lf.as_object(arg)
        ref = lf.emit(lf.arena.alloc(
            WeakrefNew,
            args=[arg.value],
            instr=instr,
            type=weakref.ReferenceType,
            state=lf.frame_state(instr),
        ))
        del st.stack[-3:]
        st.stack.append(Entry(ref, owned=True))
        if arg.owned:
            lf.release(instr, [arg.value])
        return True

    def getattr_method(
            self,
            instr: DecodedInstr,
            *,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        """
        Fused `getattr(obj, name)(*args, **kwargs)` or `getattr(obj, name)(a, b)`: resolve the method directly in
        pure C without allocating a `PyMethodObject`.
        """

        lf = self._l
        if lf.observed or not self.all_ref_args(2):
            return False
        st = lf.state
        obj_e, name_e = st.stack[-2], st.stack[-1]
        if (
            obj_e.value.rep is not Rep.REF or
            obj_e.local is not None or
            isinstance(obj_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) or
            name_e.value.rep is not Rep.REF or
            name_e.local is not None or
            isinstance(name_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod))
        ):
            return False

        name_cls = lf.known_type(name_e.value)
        if name_cls is not None and name_cls is not str:
            return False
        cur = lf.next_in_block(instr)
        if cur is None or cur.opinfo.name != 'PUSH_NULL':
            return False
        rel = 1
        saw_ex_args = False
        saw_ex_kw = False
        matched = False
        for _ in range(12):
            cur = lf.next_in_block(cur)
            if cur is None:
                break
            opname = cur.opinfo.name
            if opname in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
                lv = st.locals[cur.oparg]
                if lv is None or lv is SAFE:
                    if rel == 1:
                        saw_ex_args = True
                elif not isinstance(lv, Value):
                    break
                elif rel == 1 and isinstance(lv, VirtualTuple):
                    if len(lv.args) <= 8 and all(a.rep not in NUMBERS for a in lv.args):
                        saw_ex_args = True
                elif rel == 1 and lv.rep is Rep.REF and not isinstance(lv, (VirtualEmptyDict, VirtualBoundMethod)):
                    saw_ex_args = True
                elif lv.rep is not Rep.REF or isinstance(lv, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
                    break
                rel += 1
            elif opname in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
                lv1, lv2 = st.locals[cur.oparg >> 4], st.locals[cur.oparg & 15]
                if not (
                    (lv1 is None or lv1 is SAFE or (isinstance(lv1, Value) and lv1.rep is Rep.REF)) and
                    (lv2 is None or lv2 is SAFE or (isinstance(lv2, Value) and lv2.rep is Rep.REF))
                ):
                    break
                rel += 2
            elif opname in ('LOAD_CONST', 'LOAD_SMALL_INT', 'LOAD_COMMON_CONSTANT', 'PUSH_NULL'):
                if opname == 'PUSH_NULL' and rel == 2:
                    saw_ex_kw = True
                rel += 1
            elif opname == 'BUILD_MAP' and cur.oparg == 0:
                if rel == 2 and saw_ex_args and lf.can_elide_empty_kwargs(cur):
                    matched = True
                break
            elif opname == 'CALL_FUNCTION_EX':
                matched = rel == 3 and saw_ex_args and saw_ex_kw
                break
            elif opname == 'CALL':
                matched = rel == cur.oparg + 1
                break
            else:
                break

        if not matched:
            return False
        state = lf.frame_state(instr)
        if guard_callee is not None:
            held_e, expected = guard_callee
            lf.emit(lf.arena.alloc(GuardIs, args=[held_e.value], obj=expected, state=state))

        fn = lf.emit(lf.arena.alloc(ResolveMethod, args=[obj_e.value, name_e.value], state=state))
        vbm = lf.emit(lf.arena.alloc(VirtualBoundMethod, args=[fn, obj_e.value], obj_owned=obj_e.owned))
        del st.stack[-4:]
        st.stack.append(Entry(vbm, owned=False))
        if guard_callee is not None and guard_callee[0].owned:
            lf.emit(lf.arena.alloc(Close, args=[guard_callee[0].value]))
        if name_e.owned:
            lf.release(instr, [name_e.value])
        return True

    def _call_arg0_impure_tuple(self, offset: int) -> bool:
        lf = self._l
        seen_raw = lf.profile.read(OperandTypes, offset)
        if seen_raw is not None and len(seen_raw) >= 1 and seen_raw[0].impure_tuple:
            return True
        cal = lf.profile.read(Callees, offset)
        return cal is not None and cal.arg0_impure_tuple

    def _allow_pure_call_key(self, instr: DecodedInstr, key_e: Entry) -> bool:
        lf = self._l
        if self._call_arg0_impure_tuple(instr.offset):
            return False
        key_cls = lf.known_type(key_e.value)
        if key_cls is not None:
            return is_pure_or_tuple_key_cls(key_cls)
        seen_ops = lf.profile.operand_types(instr.offset)
        obs_cls = seen_ops[0] if seen_ops else None
        cal = lf.profile.read(Callees, instr.offset)
        if obs_cls is None and cal is not None:
            obs_cls = cal.arg0_cls
        if obs_cls is not None:
            return is_pure_or_tuple_key_cls(obs_cls)
        seen_raw = lf.profile.read(OperandTypes, instr.offset)
        if (
            not lf.speculates or
            (lf.inline is not None and isinstance(lf.profile, EmptyProfile)) or
            (cal is not None and cal.kind == 'never') or
            (seen_raw is not None and len(seen_raw) >= 1 and seen_raw[0].types == 0)
        ):
            return False
        return True

    def dict_get(self, instr: DecodedInstr, *, frozen: bool = False) -> bool:
        lf = self._l
        if lf.observed:
            return False
        st = lf.state
        nargs = instr.oparg
        n_in = nargs + 2
        recv = st.stack[-n_in + 1]
        key_e = st.stack[-n_in + 2]
        want_cls = frozendict if frozen else dict
        if recv.value.rep is not Rep.REF or recv.local is not None or lf.known_type(recv.value) is not want_cls:
            return False
        if (
            not self._call_arg0_impure_tuple(instr.offset) and
            isinstance(key_e.value, VirtualTuple) and
            len(key_e.value.args) == 2
        ):
            k0_v, k1_v = key_e.value.args
            k0_cls = lf.known_type(k0_v)
            k1_cls = lf.known_type(k1_v)
            if (
                k0_v.rep is Rep.REF and
                k1_v.rep is Rep.REF and
                not isinstance(k0_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                not isinstance(k1_v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)) and
                (k0_cls is None or is_pure_key_cls(k0_cls)) and
                (k1_cls is None or is_pure_key_cls(k1_cls))
            ):
                if nargs == 1:
                    def_e = Entry(lf.emit(lf.arena.alloc(Const, obj=None, type=_NONE_TYPE)))
                else:
                    def_e = st.stack[-1] = lf.as_object(st.stack[-1])
                val = lf.emit(lf.arena.alloc(
                    DictLookupTuple2,
                    mode='get',
                    frozen=frozen,
                    k0_cls=k0_cls,
                    k1_cls=k1_cls,
                    args=[recv.value, k0_v, k1_v, def_e.value],
                    state=lf.frame_state(instr),
                ))
                del st.stack[-n_in:]
                st.stack.append(Entry(val, owned=True))
                lf.release(instr, [e.value for e in (recv, def_e) if e.owned and e.value.rep is Rep.REF])
                return True

        if isinstance(key_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            return False
        use_int_key = key_e.value.rep is Rep.INT
        if not use_int_key and not self._allow_pure_call_key(instr, key_e):
            return False
        if not use_int_key and (key_e.value.rep is not Rep.REF or key_e.local is not None):
            key_e = st.stack[-n_in + 2] = lf.as_object(key_e)

        if nargs == 1:
            def_e = Entry(lf.emit(lf.arena.alloc(Const, obj=None, type=_NONE_TYPE)))
        else:
            def_e = st.stack[-1] = lf.as_object(st.stack[-1])

        val = lf.emit(lf.arena.alloc(
            DictGet,
            args=[recv.value, key_e.value, def_e.value],
            frozen=frozen,
            state=lf.frame_state(instr),
        ))
        del st.stack[-n_in:]
        st.stack.append(Entry(val, owned=True))
        lf.release(instr, [e.value for e in (recv, key_e, def_e) if e.owned and e.value.rep is Rep.REF])
        return True

    def dict_pop(self, instr: DecodedInstr) -> bool:
        lf = self._l
        if lf.observed:
            return False
        st = lf.state
        nargs = instr.oparg
        n_in = nargs + 2
        recv = st.stack[-n_in + 1]
        key_e = st.stack[-n_in + 2]
        if recv.value.rep is not Rep.REF or recv.local is not None or lf.known_type(recv.value) is not dict:
            return False
        if isinstance(key_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            return False
        if not self._allow_pure_call_key(instr, key_e):
            return False
        if key_e.value.rep is not Rep.REF or key_e.local is not None:
            key_e = st.stack[-n_in + 2] = lf.as_object(key_e)

        if nargs == 1:
            args = [recv.value, key_e.value]
            rel_entries: tuple[Entry, ...] = (recv, key_e)
        else:
            def_e = st.stack[-1] = lf.as_object(st.stack[-1])
            args = [recv.value, key_e.value, def_e.value]
            rel_entries = (recv, key_e, def_e)

        val = lf.emit(lf.arena.alloc(DictPop, args=args, has_default=nargs == 2, state=lf.frame_state(instr)))
        del st.stack[-n_in:]
        st.stack.append(Entry(val, owned=True))
        if lf.inline is not None:
            lf.inline.done = True
        lf.release(instr, [e.value for e in rel_entries if e.owned and e.value.rep is Rep.REF])
        return True

    def object_setattr(
            self,
            instr: DecodedInstr,
            *,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        lf = self._l
        if lf.observed:
            return False
        st = lf.state
        body = lf.inline
        if body is not None and body.resumed is None:
            return False
        owner, name_e, val_e = st.stack[-3], st.stack[-2], st.stack[-1]
        if not (isinstance(name_e.value, Const) and type(name_e.value.obj) is str):
            return False
        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False
        cls = lf.known_type(owner.value)
        if cls is None and body is None:
            cal = lf.profile.read(Callees, instr.offset)
            cls = cal.arg0_cls if cal is not None else None
        if cls is None:
            return False

        iname = sys.intern(name_e.value.obj)
        planned = _rt.plan_field_store(cls, iname, True)
        if planned is None:
            mplan = plan_member_store(cls, iname, via_object_setattr=True)
            if mplan is None or not can_unbox_for_member(lf, val_e, mplan.kind):
                return False
            state = lf.frame_state(instr)
            if guard_callee is not None:
                gc_e, gc_obj = guard_callee
                lf.emit(lf.arena.alloc(GuardIs, args=[gc_e.value], obj=gc_obj, state=state))
                lf.pin(gc_obj)
            lf.guard_type(owner.value, cls, mplan.version, state)
            raw_val = unbox_for_member(lf, val_e, mplan.kind, state)
            lf.emit(lf.arena.alloc(
                StoreMember,
                args=[owner.value, raw_val],
                offset=mplan.offset,
                kind=mplan.kind,
                attr=iname,
                cls=cls,
                via_object_setattr=True,
                state=state if mplan.kind in MEMBER_STORE_LEAVES else None,
            ))
            lf.pin(cls)
            del st.stack[-5:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=None, type=_NONE_TYPE))))
            if body is not None and not (not body.in_loop and owner.value is body.ctor_inst):
                body.done = True
            rel_m: list[Value | None] = [
                e.value for e in (owner, val_e) if e.owned and e.value.rep is Rep.REF
            ]
            if guard_callee is not None and guard_callee[0].owned:
                rel_m.append(guard_callee[0].value)
            if rel_m:
                lf.release(instr, rel_m)
            return True

        if val_e.local is not None:
            return False
        kind, version, offset = planned
        slot = kind == 'slot'
        if guard_callee is not None:
            gc_e, gc_obj = guard_callee
            lf.emit(lf.arena.alloc(GuardIs, args=[gc_e.value], obj=gc_obj, state=lf.frame_state(instr)))
            lf.pin(gc_obj)

        rel_inputs = [owner.value] if owner.owned else []
        if guard_callee is not None and guard_callee[0].owned:
            rel_inputs.append(guard_callee[0].value)

        if val_e.value.rep is not Rep.REF or isinstance(val_e.value, (VirtualTuple, VirtualEmptyDict)):
            st.stack[-1] = val_e = lf.as_object(val_e)
        steal = val_e.owned and val_e.value is not owner.value
        if val_e.owned and not steal:
            rel_inputs.append(val_e.value)
        was = lf.emit(lf.arena.alloc(
            StoreField,
            args=[owner.value, val_e.value],
            instr=instr,
            version=version,
            offset=offset,
            slot=slot,
            keeps=True,
            owned=steal,
            rep=Rep.REF,
            state=lf.frame_state(instr),
        ))
        lf.pin(cls)
        del st.stack[-5:]
        st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=None, type=_NONE_TYPE))))

        if body is not None:
            if not (not body.in_loop and owner.value is body.ctor_inst):
                body.done = True
            if body.in_loop:
                lf.release(instr, [was, *rel_inputs])
            else:
                body.deferred.append(was)
                lf.release(instr, rel_inputs)
        else:
            lf.release(instr, [was, *rel_inputs])
        return True

    def object_delattr(
            self,
            instr: DecodedInstr,
            *,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        lf = self._l
        if lf.observed:
            return False
        st = lf.state
        if not lf.can_call_out(instr):
            return False
        owner, name_e = st.stack[-2], st.stack[-1]
        if not (isinstance(name_e.value, Const) and type(name_e.value.obj) is str):
            return False
        if owner.value.rep is not Rep.REF or owner.local is not None:
            return False
        cls = lf.known_type(owner.value)
        if cls is None and lf.inline is None:
            cal = lf.profile.read(Callees, instr.offset)
            cls = cal.arg0_cls if cal is not None else None
        if cls is None:
            return False
        attr = sys.intern(name_e.value.obj)
        plan = plan_delete_via_object(cls, attr)
        if plan is None:
            return False

        if guard_callee is not None:
            gc_e, gc_obj = guard_callee
            lf.emit(lf.arena.alloc(GuardIs, args=[gc_e.value], obj=gc_obj, state=lf.frame_state(instr)))
            lf.pin(gc_obj)

        lf.call_out()
        owner = st.stack[-2]
        then = lf.after(instr)
        state = lf.frame_state(instr, next_instr=then)
        lf.guard_type(owner.value, cls, plan.version, state)
        lf.pin(attr)
        res = lf.emit(lf.arena.alloc(
            DeleteField,
            args=[owner.value],
            instr=instr,
            attr=attr,
            offset=plan.offset,
            valid_offset=plan.valid_offset,
            consumed=4,
            via_object_delattr=True,
            rep=Rep.REF,
            type=_NONE_TYPE,
            state=state,
        ))
        del st.stack[-4:]
        st.stack.append(Entry(res, owned=False))
        rel = [owner.value] if owner.owned else []
        if guard_callee is not None and guard_callee[0].owned:
            rel.append(guard_callee[0].value)
        if rel:
            lf.release(instr, rel)
        lf.ran_python(then)
        return True

    def bool_of(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        x = st.stack[-1]
        if isinstance(x.value, VirtualTuple):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=bool(x.value.args), type=bool))))
            return True

        if isinstance(x.value, VirtualEmptyDict):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=False, type=bool))))
            return True

        if x.value.rep is Rep.INT:
            flag = lf.emit(lf.arena.alloc(
                IntCompare, cond='ne', args=[x.value, lf.emit(lf.arena.alloc(ConstInt, value=0))],
            ))
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(BoxBool, args=[flag]))))
            return True

        if x.value.rep is Rep.BOOL:
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(BoxBool, args=[x.value]))))
            return True

        if x.value.rep is not Rep.REF or x.local is not None:
            return False

        if is_truthy_or_none(x.value):
            flag = lf.emit(lf.arena.alloc(BoolNot, args=[lf.emit(lf.arena.alloc(IsNone, args=[x.value]))]))
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(BoxBool, args=[flag]))))
            if x.owned:
                lf.release(instr, [x.value])
            return True

        cls = lf.known_type(x.value)
        if cls is None and lf.inline is None and not lf.observed:
            cal = lf.profile.read(Callees, instr.offset)
            arg_cls = cal.arg0_cls if cal is not None else None
            if arg_cls is _NONE_TYPE:
                lf.emit(lf.arena.alloc(GuardIs, args=[x.value], obj=None, state=lf.frame_state(instr)))
                cls = _NONE_TYPE
            elif arg_cls is bool or (arg_cls is not None and arg_cls in TRUTHS):
                ver = _rt.type_version(arg_cls)
                if ver:
                    lf.guard_type(x.value, arg_cls, ver, lf.frame_state(instr))
                    cls = arg_cls

        if cls is bool:
            del st.stack[-3:]
            st.stack.append(x)
            return True

        if cls is _NONE_TYPE:
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=False, type=bool))))
            if x.owned:
                lf.release(instr, [x.value])
            return True

        if cls in TRUTHS:
            flag = lf.emit(lf.arena.alloc(Truth, kind=cls, args=[x.value]))
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(BoxBool, args=[flag]))))
            if x.owned:
                lf.release(instr, [x.value])
            return True

        return False

    def len_of(self, instr: DecodedInstr) -> bool:
        lf = self._l
        if not self.all_ref_args(1):
            return False
        st = lf.state
        x = st.stack[-1]
        if isinstance(x.value, VirtualTuple):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(ConstInt, value=len(x.value.args)))))
            return True

        if isinstance(x.value, VirtualEmptyDict):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(ConstInt, value=0))))
            return True

        cls = lf.known_type(x.value)
        kind = _len_kind(cls)
        target_cls = cls
        if kind is None and not lf.observed:
            if target_cls is None:
                cal = lf.profile.read(Callees, instr.offset)
                target_cls = cal.arg0_cls if cal is not None else None
            if target_cls is not None:
                arg_kind = _len_kind(target_cls)
                if arg_kind is not None:
                    ver = _rt.type_version(target_cls)
                    if ver:
                        lf.guard_type(x.value, target_cls, ver, lf.frame_state(instr))
                        kind = arg_kind
                elif lf.speculates and lf.can_call_out(instr):
                    dunder = plan_dunder_method(target_cls, '__len__')
                    if dunder is not None and lf.splice(
                        instr,
                        dunder.func,
                        1,
                        3,
                        guard_self=(x.value, target_cls, dunder.version),
                        require_nonneg_int=True,
                    ):
                        lf.pin(target_cls)
                        return True

        if kind is None and lf.inline is None:
            return False
        length = lf.emit(lf.arena.alloc(Length, kind=kind, args=[x.value], state=lf.frame_state(instr)))
        del st.stack[-3:]
        st.stack.append(Entry(length))
        if x.owned:
            lf.release(instr, [x.value])
        return True

    def type_of(self, instr: DecodedInstr, callee: Entry | None = None) -> bool:
        lf = self._l
        st = lf.state
        x = st.stack[-1]
        if x.value.rep not in NUMBERS and (x.value.rep is not Rep.REF or x.local is not None):
            return False

        if x.value.rep is Rep.INT:
            num_cls: type | None = int
        elif x.value.rep is Rep.FLOAT:
            num_cls = float
        elif x.value.rep is Rep.BOOL:
            num_cls = bool
        else:
            num_cls = None
        if num_cls is not None:
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=num_cls, type=type))))
            if callee is not None and callee.owned:
                lf.emit(lf.arena.alloc(Close, args=[callee.value]))
            return True

        if isinstance(x.value, VirtualTuple):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=tuple, type=type))))
            if callee is not None and callee.owned:
                lf.emit(lf.arena.alloc(Close, args=[callee.value]))
            return True

        if isinstance(x.value, VirtualEmptyDict):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=dict, type=type))))
            if callee is not None and callee.owned:
                lf.emit(lf.arena.alloc(Close, args=[callee.value]))
            return True

        known = lf.known_type(x.value)
        if known is None and isinstance(x.value, Const) and type(x.value.obj) is type:
            # A class whose metaclass is `type` cannot have its `__class__` reassigned in CPython.
            known = type

        if known is not None:
            lf.pin(known)
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(lf.arena.alloc(Const, obj=known, type=type))))
            if callee is not None and callee.owned:
                lf.emit(lf.arena.alloc(Close, args=[callee.value]))
            if x.owned:
                lf.release(instr, [x.value])
            return True

        found = lf.emit(lf.arena.alloc(TypeOf, args=[x.value]))
        del st.stack[-3:]
        st.stack.append(Entry(found, owned=True))
        if callee is not None and callee.owned:
            lf.emit(lf.arena.alloc(Close, args=[callee.value]))
        if x.owned:
            lf.release(instr, [x.value])
        return True

    def weakref_get(self, instr: DecodedInstr) -> bool:
        """A weak reference called with nothing: what it refers to, or None (`self._owner()`)."""

        lf = self._l
        st = lf.state
        ref = st.stack[-2]
        version = _rt.type_version(weakref.ref)
        if ref.value.rep is not Rep.REF or ref.local is not None or not version:
            return False
        lf.guard_type(ref.value, weakref.ref, version, lf.frame_state(instr))
        got = lf.emit(lf.arena.alloc(WeakrefGet, args=[ref.value]))
        del st.stack[-2:]
        st.stack.append(Entry(got, owned=True))
        if ref.owned:
            lf.release(instr, [ref.value])
        return True

    def _guard_abc_types(self, origin: type, state: FrameState) -> bool:
        lf = self._l
        meta_ver = _rt.type_version(abc.ABCMeta)
        abc_ver = _rt.type_version(origin)
        if not meta_ver or not abc_ver:
            return False
        lf.emit(lf.arena.alloc(
            GuardClassVersion,
            args=[lf.emit(lf.arena.alloc(Const, obj=abc.ABCMeta))],
            version=meta_ver,
            state=state,
        ))
        lf.emit(lf.arena.alloc(
            GuardClassVersion,
            args=[lf.emit(lf.arena.alloc(Const, obj=origin))],
            version=abc_ver,
            state=state,
        ))
        lf.pin(abc.ABCMeta)
        lf.pin(origin)
        return True

    def _kept(self, asked: Value, state: FrameState) -> tuple[bool, bool, tuple[type, ...]]:
        lf = self._l
        if isinstance(asked, Const):
            if _plain_classes(asked.obj):
                return True, False, _exact_plain_types(asked.obj)

            if (ak := _abc_or_sga_kind(asked.obj)) is not None:
                if ak[0] == 'abc' and self._guard_abc_types(ak[1], state):
                    return False, True, ()
                if ak[0] == 'sga_abc' and (lay := _rt.sga_origin_layout()) is not None:
                    if self._guard_abc_types(ak[1], state):
                        sga_ver, val_off, valid_off = lay
                        lf.guard_type(asked, type(asked.obj), sga_ver, state)
                        lf.emit(lf.arena.alloc(
                            GuardFieldIs,
                            args=[asked],
                            offset=val_off,
                            valid_offset=valid_off,
                            obj=ak[1],
                            state=state,
                        ))
                        return False, True, ()
            return False, False, ()

        if isinstance(asked, ReadGlobal):
            now = asked.globals.get(asked.global_name, asked.builtins.get(asked.global_name))
            if _plain_classes(now):
                lf.emit(lf.arena.alloc(GuardIs, args=[asked], obj=now, state=state))
                lf.pin(now)
                return True, False, _exact_plain_types(now)

            if (ak := _abc_or_sga_kind(now)) is not None:
                if ak[0] == 'abc' and _rt.type_version(abc.ABCMeta) and _rt.type_version(ak[1]):
                    lf.emit(lf.arena.alloc(GuardIs, args=[asked], obj=now, state=state))
                    lf.pin(now)
                    self._guard_abc_types(ak[1], state)
                    return False, True, ()
                if (
                    ak[0] == 'sga_abc' and
                    (lay := _rt.sga_origin_layout()) is not None and
                    _rt.type_version(abc.ABCMeta) and
                    _rt.type_version(ak[1])
                ):
                    sga_ver, val_off, valid_off = lay
                    lf.emit(lf.arena.alloc(GuardIs, args=[asked], obj=now, state=state))
                    lf.pin(now)
                    self._guard_abc_types(ak[1], state)
                    lf.guard_type(asked, type(now), sga_ver, state)
                    lf.emit(lf.arena.alloc(
                        GuardFieldIs,
                        args=[asked],
                        offset=val_off,
                        valid_offset=valid_off,
                        obj=ak[1],
                        state=state,
                    ))
                    return False, True, ()

        return False, False, ()

    def is_instance(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        if st.stack[-1].value.rep is not Rep.REF or st.stack[-1].local is not None:
            return False
        if (
            st.stack[-2].value.rep not in NUMBERS and
            (st.stack[-2].value.rep is not Rep.REF or st.stack[-2].local is not None)
        ):
            return False

        ensure_abc_setup()
        if isinstance(st.stack[-2].value, (VirtualTuple, VirtualEmptyDict)):
            st.stack[-2] = lf.as_object(st.stack[-2])
        if isinstance(st.stack[-1].value, (VirtualTuple, VirtualEmptyDict)):
            st.stack[-1] = lf.as_object(st.stack[-1])

        if not lf.observed:
            obj, cls = st.stack[-2], st.stack[-1]
            obj_t: type | None
            if obj.value.rep is Rep.INT:
                obj_t = int
            elif obj.value.rep is Rep.FLOAT:
                obj_t = float
            elif obj.value.rep is Rep.BOOL:
                obj_t = bool
            else:
                obj_t = lf.known_type(obj.value)
            if obj_t is not None and isinstance(cls.value, Const):
                target_cls = cls.value.obj
                plain_target = (
                    type(target_cls) is type or
                    (type(target_cls) is tuple and all(type(c) is type for c in target_cls))
                )
                if plain_target:
                    ans = issubclass(obj_t, target_cls)
                    if ans or obj_t in IMMUTABLE_TYPES:
                        answer = lf.emit(lf.arena.alloc(ConstBool, value=ans))
                        del st.stack[-4:]
                        st.stack.append(Entry(answer))
                        lf.release(
                            instr,
                            [e.value for e in (obj, cls) if e.owned and e.value.rep is Rep.REF],
                        )
                        return True

        if st.stack[-2].value.rep is not Rep.REF:
            return False

        if lf.inline is not None:
            obj, cls = st.stack[-2], st.stack[-1]
            state = lf.frame_state(instr)
            cached, abc_cached, exact_types = self._kept(cls.value, state)
            answer = lf.emit(lf.arena.alloc(
                IsInstanceKnown,
                args=[obj.value, cls.value],
                cached=cached,
                abc_cached=abc_cached,
                exact_types=exact_types,
                state=state,
            ))
            del st.stack[-4:]
            st.stack.append(Entry(answer))
            lf.release(instr, [e.value for e in (obj, cls) if e.owned])
            return True

        if lf.observed:
            return False

        lf.call_out()
        obj, cls = st.stack[-2], st.stack[-1]
        state = lf.frame_state(instr)
        cached, abc_cached, exact_types = self._kept(cls.value, state)
        answer = lf.emit(lf.arena.alloc(
            IsInstance,
            args=[obj.value, cls.value],
            instr=instr,
            cached=cached,
            abc_cached=abc_cached,
            exact_types=exact_types,
            state=state,
        ))
        del st.stack[-4:]
        st.stack.append(Entry(answer))
        lf.release(instr, [e.value for e in (obj, cls) if e.owned])
        lf.ran_python(lf.after(instr))
        return True

    def is_subclass(self, instr: DecodedInstr) -> bool:
        if not self.all_ref_args(2):
            return False
        ensure_abc_setup()
        lf = self._l
        st = lf.state
        if isinstance(st.stack[-2].value, (VirtualTuple, VirtualEmptyDict)):
            st.stack[-2] = lf.as_object(st.stack[-2])
        if isinstance(st.stack[-1].value, (VirtualTuple, VirtualEmptyDict)):
            st.stack[-1] = lf.as_object(st.stack[-1])

        if lf.inline is not None:
            derived, cls = st.stack[-2], st.stack[-1]
            state = lf.frame_state(instr)
            answer = lf.emit(lf.arena.alloc(IsSubclassKnown, args=[derived.value, cls.value], state=state))
            del st.stack[-4:]
            st.stack.append(Entry(answer))
            lf.release(instr, [e.value for e in (derived, cls) if e.owned])
            return True

        if lf.observed:
            return False
        lf.call_out()
        derived, cls = st.stack[-2], st.stack[-1]
        state = lf.frame_state(instr)
        answer = lf.emit(lf.arena.alloc(IsSubclass, args=[derived.value, cls.value], instr=instr, state=state))
        del st.stack[-4:]
        st.stack.append(Entry(answer))
        lf.release(instr, [e.value for e in (derived, cls) if e.owned])
        lf.ran_python(lf.after(instr))
        return True

    def empty_container(self, cls: type) -> bool:
        lf = self._l
        if lf.observed:
            return False
        st = lf.state
        if cls is list:
            made: Value = lf.emit(lf.arena.alloc(BuildList, args=[], owned=()))
            owned = True
        elif cls is dict:
            made = lf.emit(lf.arena.alloc(BuildEmptyDict))
            owned = True
        elif cls is set:
            made = lf.emit(lf.arena.alloc(BuildEmptySet))
            owned = True
        else:
            made = lf.emit(lf.arena.alloc(Const, obj=(), type=tuple))
            owned = False
        del st.stack[-2:]
        st.stack.append(Entry(made, owned=owned))
        return True

    def abc_cache_token(self, instr: DecodedInstr) -> bool:
        lf = self._l
        if lf.observed:
            return False
        ensure_abc_setup()
        counter_addr = _rt.abc_counter_addr()
        if not counter_addr:
            return False
        st = lf.state
        tok = lf.emit(lf.arena.alloc(AbcToken, addr=counter_addr, state=lf.frame_state(instr)))
        del st.stack[-2:]
        st.stack.append(Entry(tok))
        return True

    def dynamic_callee(self, instr: DecodedInstr, callee: Value) -> bool:
        """Profile-guarded inline lowering when a builtin arrives via closure cell or attribute rather than Const."""

        lf = self._l
        st = lf.state
        nargs = instr.oparg

        if nargs == 1 and st.stack[-1].value.rep in NUMBERS:
            if (
                callee.rep is Rep.REF and
                st.stack[-3].local is None and
                lf.profile.called_class(instr.offset) is type
            ):
                held_t = st.stack[-3]
                lf.emit(lf.arena.alloc(GuardIs, args=[callee], obj=type, state=lf.frame_state(instr)))
                return self.type_of(instr, held_t)
            return False

        if not self.all_ref_args(nargs):
            return False

        held = st.stack[-(nargs + 2)]
        if callee.rep is not Rep.REF or held.local is not None:
            return False

        if nargs == 3 and not lf.observed:
            seen_callee = lf.profile.read(Callees, instr.offset)
            if (
                seen_callee is not None and
                seen_callee.kind == 'instance' and
                seen_callee.cls is types.WrapperDescriptorType and
                seen_callee.addr == id(object.__setattr__)
            ):
                return self.object_setattr(instr, guard_callee=(held, object.__setattr__))

        if nargs in (1, 2) and not lf.observed:
            seen_callee = lf.profile.read(Callees, instr.offset)
            if seen_callee is not None and seen_callee.kind == 'builtin' and seen_callee.addr == _INT_FROM_BYTES_ML:
                if self.int_from_bytes(instr, guard_callee=(held, _INT_FROM_BYTES_REF)):
                    return True

        if nargs == 2 and not lf.observed:
            seen_callee = lf.profile.read(Callees, instr.offset)
            if seen_callee is not None and seen_callee.kind == 'builtin' and seen_callee.addr == _GETATTR_ML:
                return self.getattr_method(instr, guard_callee=(held, builtins.getattr))
            if (
                seen_callee is not None and
                seen_callee.kind == 'instance' and
                seen_callee.cls is types.WrapperDescriptorType and
                seen_callee.addr == id(object.__delattr__)
            ):
                return self.object_delattr(instr, guard_callee=(held, object.__delattr__))

        if nargs == 1 and lf.profile.called_class(instr.offset) is type:
            lf.emit(lf.arena.alloc(GuardIs, args=[callee], obj=type, state=lf.frame_state(instr)))
            return self.type_of(instr, held)

        return False
