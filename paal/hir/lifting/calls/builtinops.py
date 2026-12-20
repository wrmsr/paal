"""
Inline HIR emitters for specialized builtin functions and C method descriptors (`CallRules.builtin`).

Each method lowers one specific scalar, math, text, type, weakref, or ABC builtin directly into typed HIR ops
(avoiding callout overhead) and returns `True` on success or `False` to fall through to general `CallRules.call`.
Container and object-descriptor emitters live in `.builtincontainers`.
"""
import abc
import builtins
import ctypes as ct
import types
import typing as ta
import weakref

from .... import _rt
from ....bytecode.decoding import DecodedInstr
from ....cpy.layout import object_layout
from ....sites.calls import _abc_shortcut
from ...ir.ops import AbcToken
from ...ir.ops import BoolNot
from ...ir.ops import BoxBool
from ...ir.ops import ByteArrayNew
from ...ir.ops import BytesNew
from ...ir.ops import BytesToInt
from ...ir.ops import Chr
from ...ir.ops import Close
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstInt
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
from ...ir.ops import Ord
from ...ir.ops import ReadGlobal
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
from ...profiling.kinds.operand_types import Seen
from ..builtins import TRUTHS
from ..rules import Lifting
from ..tracking import IMMUTABLE_TYPES
from ..tracking import NUMBERS
from ..tracking import Entry
from .builtincontainers import BuiltinContainerEmitters
from .builtincontainers import all_ref_args
from .builtincontainers import observed_call_args
from .purec import is_truthy_or_none


if ta.TYPE_CHECKING:
    from ..inlining.core import Splicer


##


_OBJ = object_layout()
_NONE_TYPE = type(None)

_GETATTR_ML = ct.c_void_p.from_address(id(builtins.getattr) + _OBJ.cfunction_ml_offset).value or 0

_INT_FROM_BYTES_REF = int.from_bytes
_INT_FROM_BYTES_ML = ct.c_void_p.from_address(id(_INT_FROM_BYTES_REF) + _OBJ.cfunction_ml_offset).value or 0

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


##


class BuiltinOpEmitters:
    """Focused inline emitters for specialized builtins and scalar/type/ABC/weakref descriptors."""

    def __init__(self, lifting: Lifting, splicer: Splicer) -> None:
        super().__init__()

        self._l = lifting
        self._splicer = splicer
        self._containers = BuiltinContainerEmitters(lifting, splicer)

    @property
    def lifting(self) -> Lifting:
        return self._l

    @property
    def containers(self) -> BuiltinContainerEmitters:
        return self._containers

    def all_ref_args(self, nargs: int) -> bool:
        return all_ref_args(self._l, nargs)

    def observed_call_args(
            self,
            offset: int,
            nargs: int,
            *,
            cal: Callee | None = None,
    ) -> tuple[Seen | None, ...]:
        """Recorded argument types for a CALL site from OperandTypes (1..2 args) / Callees.arg0_cls (1..3 args)."""

        return observed_call_args(self._l, offset, nargs, cal=cal)

    # Scalar / numeric / text inline emitters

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
        res = lf.emit(FloatSqrt(args=[fval], state=state))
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
        res = lf.emit(FloatTrig(op=op_name, args=[fval], state=state))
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
            res = lf.emit(IntAbs(args=[iv], state=state))

        elif arg.value.rep is Rep.FLOAT or (arg.value.rep is Rep.REF and at is float):
            state = lf.frame_state(instr)
            fv = lf.float_of(arg, at, state)
            res = lf.emit(FloatAbs(args=[fv]))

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
            res = lf.emit(IntBinary(op=kind, args=[lv, rv], state=state))

        elif is_flt_l and is_flt_r:
            state = lf.frame_state(instr)
            lv = lf.float_of(left, lt, state)
            rv = lf.float_of(right, rt, state)
            res = lf.emit(FloatBinary(op=kind, args=[lv, rv], state=state))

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
        res = lf.emit(Ord(args=[arg.value], state=state))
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
            lf.emit(GuardCFunction(
                args=[guard_callee[0].value],
                func=guard_callee[1],
                state=state,
            ))

        if lf.known_type(b_e.value) is not bytes:
            lf.guard_type(b_e.value, bytes, ver, state)

        res = lf.emit(BytesToInt(big_endian=big_endian, args=[b_e.value], state=state))
        n_in = nargs + 2
        popped = st.stack[len(st.stack) - n_in:]
        del st.stack[len(st.stack) - n_in:]
        st.stack.append(Entry(res))
        rels = [e.value for e in popped if e.owned and e.value.rep is Rep.REF]
        if rels:
            lf.release(instr, rels)
        return True

    def int_from_bytes_classmethod(self, instr: DecodedInstr) -> bool:
        """Classmethod-descriptor `int.from_bytes(b[, 'big'|'little'])` when receiver is exact `int`."""

        st = self._l.state
        recv = st.stack[-(instr.oparg + 1)]
        if not (isinstance(recv.value, Const) and recv.value.obj is int):
            return False
        return self.int_from_bytes(instr)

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
        res = lf.emit(Chr(args=[iv], state=state))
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
                f = lf.emit(IntToFloat(args=[v]))
                del st.stack[-3:]
                st.stack.append(Entry(f))
                return True
            if cls is str:
                s = lf.emit(IntToStr(args=[v]))
                del st.stack[-3:]
                st.stack.append(Entry(s, owned=True))
                return True
            if cls is bytes:
                b_obj = lf.emit(BytesNew(args=[v], state=lf.frame_state(instr)))
                del st.stack[-3:]
                st.stack.append(Entry(b_obj, owned=True))
                return True
            if cls is bytearray:
                ba_obj = lf.emit(ByteArrayNew(args=[v], state=lf.frame_state(instr)))
                del st.stack[-3:]
                st.stack.append(Entry(ba_obj, owned=True))
                return True
            return False

        if v.rep is Rep.FLOAT:
            if cls is float:
                del st.stack[-3:]
                st.stack.append(arg)
                return True
            if cls is int:
                iv = lf.emit(FloatToInt(args=[v], state=lf.frame_state(instr)))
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

        if seen_cls is cls and cls is not bytearray:
            if known is not cls:
                ver = _rt.type_version(cls)
                if not ver:
                    return False
                lf.guard_type(v, cls, ver, lf.frame_state(instr))
            del st.stack[-3:]
            if arg.owned:
                st.stack.append(arg)
            else:
                st.stack.append(Entry(lf.emit(Dup(args=[v], type=cls)), owned=True))
            return True

        if cls is float and seen_cls is int:
            u = lf.emit(UnboxInt(args=[v], state=lf.frame_state(instr)))
            f = lf.emit(IntToFloat(args=[u]))
            del st.stack[-3:]
            st.stack.append(Entry(f))
            if arg.owned:
                lf.release(instr, [v])
            return True

        if cls in (bytes, bytearray) and seen_cls is int:
            state = lf.frame_state(instr)
            u = lf.emit(UnboxInt(args=[v], state=state))
            res_b = lf.emit((BytesNew if cls is bytes else ByteArrayNew)(args=[u], state=state))
            del st.stack[-3:]
            st.stack.append(Entry(res_b, owned=True))
            if arg.owned:
                lf.release(instr, [v])
            return True

        if cls is int and seen_cls is float:
            state = lf.frame_state(instr)
            fv = lf.float_of(arg, float, state)
            iv = lf.emit(FloatToInt(args=[fv], state=state))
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
            s = lf.emit(IntToStr(args=[v]))
            del st.stack[-3:]
            st.stack.append(Entry(s, owned=True))
            if arg.owned:
                lf.release(instr, [v])
            return True

        return False

    def bool_of(self, instr: DecodedInstr) -> bool:
        lf = self._l
        st = lf.state
        x = st.stack[-1]
        if isinstance(x.value, VirtualTuple):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(Const(obj=bool(x.value.args), type=bool))))
            return True

        if isinstance(x.value, VirtualEmptyDict):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(Const(obj=False, type=bool))))
            return True

        if x.value.rep is Rep.INT:
            flag = lf.emit(IntCompare(
                cond='ne',
                args=[x.value, lf.emit(ConstInt(value=0))],
            ))
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(BoxBool(args=[flag]))))
            return True

        if x.value.rep is Rep.BOOL:
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(BoxBool(args=[x.value]))))
            return True

        if x.value.rep is not Rep.REF or x.local is not None:
            return False

        if is_truthy_or_none(x.value):
            flag = lf.emit(BoolNot(args=[lf.emit(IsNone(args=[x.value]))]))
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(BoxBool(args=[flag]))))
            if x.owned:
                lf.release(instr, [x.value])
            return True

        cls = lf.known_type(x.value)
        if cls is None and lf.inline is None and not lf.observed:
            cal = lf.profile.read(Callees, instr.offset)
            arg_cls = cal.arg0_cls if cal is not None else None
            if arg_cls is _NONE_TYPE:
                lf.emit(GuardIs(args=[x.value], obj=None, state=lf.frame_state(instr)))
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
            st.stack.append(Entry(lf.emit(Const(obj=False, type=bool))))
            if x.owned:
                lf.release(instr, [x.value])
            return True

        if cls in TRUTHS:
            flag = lf.emit(Truth(kind=cls, args=[x.value]))
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(BoxBool(args=[flag]))))
            if x.owned:
                lf.release(instr, [x.value])
            return True

        return False

    # Type queries, weakref, ABC, and dynamic callees

    def weakref_new(self, instr: DecodedInstr) -> bool:
        lf = self._l
        if lf.observed or (lf.inline is not None and lf.inline.resumed is None) or not self.all_ref_args(1):
            return False

        st = lf.state
        arg = st.stack[-1]
        if isinstance(arg.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod)):
            arg = st.stack[-1] = lf.as_object(arg)

        ref = lf.emit(WeakrefNew(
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

    def weakref_get(self, instr: DecodedInstr) -> bool:
        """A weak reference called with nothing: what it refers to, or None (`self._owner()`)."""

        lf = self._l
        st = lf.state
        ref = st.stack[-2]
        version = _rt.type_version(weakref.ref)
        if ref.value.rep is not Rep.REF or ref.local is not None or not version:
            return False

        lf.guard_type(ref.value, weakref.ref, version, lf.frame_state(instr))
        got = lf.emit(WeakrefGet(args=[ref.value]))
        del st.stack[-2:]
        st.stack.append(Entry(got, owned=True))
        if ref.owned:
            lf.release(instr, [ref.value])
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
            st.stack.append(Entry(lf.emit(Const(obj=num_cls, type=type))))
            if callee is not None and callee.owned:
                lf.emit(Close(args=[callee.value]))
            return True

        if isinstance(x.value, VirtualTuple):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(Const(obj=tuple, type=type))))
            if callee is not None and callee.owned:
                lf.emit(Close(args=[callee.value]))
            return True

        if isinstance(x.value, VirtualEmptyDict):
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(Const(obj=dict, type=type))))
            if callee is not None and callee.owned:
                lf.emit(Close(args=[callee.value]))
            return True

        known = lf.known_type(x.value)
        if known is None and isinstance(x.value, Const) and type(x.value.obj) is type:
            # A class whose metaclass is `type` cannot have its `__class__` reassigned in CPython.
            known = type

        if known is not None:
            lf.pin(known)
            del st.stack[-3:]
            st.stack.append(Entry(lf.emit(Const(obj=known, type=type))))
            if callee is not None and callee.owned:
                lf.emit(Close(args=[callee.value]))
            if x.owned:
                lf.release(instr, [x.value])
            return True

        found = lf.emit(TypeOf(args=[x.value]))
        del st.stack[-3:]
        st.stack.append(Entry(found, owned=True))
        if callee is not None and callee.owned:
            lf.emit(Close(args=[callee.value]))
        if x.owned:
            lf.release(instr, [x.value])
        return True

    def _guard_abc_types(self, origin: type, state: FrameState) -> bool:
        lf = self._l
        meta_ver = _rt.type_version(abc.ABCMeta)
        abc_ver = _rt.type_version(origin)
        if not meta_ver or not abc_ver:
            return False

        lf.emit(GuardClassVersion(
            args=[lf.emit(Const(obj=abc.ABCMeta))],
            version=meta_ver,
            state=state,
        ))
        lf.emit(GuardClassVersion(
            args=[lf.emit(Const(obj=origin))],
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
                        lf.emit(GuardFieldIs(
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
                lf.emit(GuardIs(args=[asked], obj=now, state=state))
                lf.pin(now)
                return True, False, _exact_plain_types(now)

            if (ak := _abc_or_sga_kind(now)) is not None:
                if ak[0] == 'abc' and _rt.type_version(abc.ABCMeta) and _rt.type_version(ak[1]):
                    lf.emit(GuardIs(args=[asked], obj=now, state=state))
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
                    lf.emit(GuardIs(args=[asked], obj=now, state=state))
                    lf.pin(now)
                    self._guard_abc_types(ak[1], state)
                    lf.guard_type(asked, type(now), sga_ver, state)
                    lf.emit(GuardFieldIs(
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
                        answer = lf.emit(ConstBool(value=ans))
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
            answer = lf.emit(IsInstanceKnown(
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
        answer = lf.emit(IsInstance(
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
            answer = lf.emit(IsSubclassKnown(args=[derived.value, cls.value], state=state))
            del st.stack[-4:]
            st.stack.append(Entry(answer))
            lf.release(instr, [e.value for e in (derived, cls) if e.owned])
            return True

        if lf.observed:
            return False

        lf.call_out()
        derived, cls = st.stack[-2], st.stack[-1]
        state = lf.frame_state(instr)
        answer = lf.emit(IsSubclass(args=[derived.value, cls.value], instr=instr, state=state))
        del st.stack[-4:]
        st.stack.append(Entry(answer))
        lf.release(instr, [e.value for e in (derived, cls) if e.owned])
        lf.ran_python(lf.after(instr))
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
        tok = lf.emit(AbcToken(addr=counter_addr, state=lf.frame_state(instr)))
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
                lf.emit(GuardIs(args=[callee], obj=type, state=lf.frame_state(instr)))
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
                return self._containers.object_setattr(instr, guard_callee=(held, object.__setattr__))

        if nargs in (1, 2) and not lf.observed:
            seen_callee = lf.profile.read(Callees, instr.offset)
            if seen_callee is not None and seen_callee.kind == 'builtin' and seen_callee.addr == _INT_FROM_BYTES_ML:
                if self.int_from_bytes(instr, guard_callee=(held, _INT_FROM_BYTES_REF)):
                    return True

        if nargs == 2 and not lf.observed:
            seen_callee = lf.profile.read(Callees, instr.offset)
            if seen_callee is not None and seen_callee.kind == 'builtin' and seen_callee.addr == _GETATTR_ML:
                return self._containers.getattr_method(instr, guard_callee=(held, builtins.getattr))

            if (
                seen_callee is not None and
                seen_callee.kind == 'instance' and
                seen_callee.cls is types.WrapperDescriptorType and
                seen_callee.addr == id(object.__delattr__)
            ):
                return self._containers.object_delattr(instr, guard_callee=(held, object.__delattr__))

        if nargs == 1 and lf.profile.called_class(instr.offset) is type:
            lf.emit(GuardIs(args=[callee], obj=type, state=lf.frame_state(instr)))
            return self.type_of(instr, held)

        return False
