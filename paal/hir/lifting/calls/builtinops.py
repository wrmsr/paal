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
from ...ir.ops import VirtualFunc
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
from ..capabilities.coercer import ValueCoercer
from ..capabilities.effects import FrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
from ..tracking import IMMUTABLE_TYPES
from ..tracking import NUMBERS
from ..tracking import Entry
from ..tracking import type_in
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

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            coercer: ValueCoercer,
            effects: FrameEffects,
            splicer: Splicer,
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._coercer = coercer
        self._effects = effects
        self._splicer = splicer
        self._containers = BuiltinContainerEmitters(
            graph,
            scopes,
            policy,
            frames,
            coercer,
            effects,
            splicer,
        )

    @property
    def containers(self) -> BuiltinContainerEmitters:
        return self._containers

    def all_ref_args(self, nargs: int) -> bool:
        return all_ref_args(self._frames, nargs)

    def observed_call_args(
            self,
            offset: int,
            nargs: int,
            *,
            cal: Callee | None = None,
    ) -> tuple[Seen | None, ...]:
        """Recorded argument types for a CALL site from OperandTypes (1..2 args) / Callees.arg0_cls (1..3 args)."""

        return observed_call_args(self._scopes, offset, nargs, cal=cal)

    # Scalar / numeric / text inline emitters

    def int_bitop(self, instr: DecodedInstr, op_cls: type[IntBitLength | IntBitCount]) -> bool:
        frames = self._frames
        st = frames.state
        if self._policy.observed:
            return False

        recv = st.stack[-1]
        if recv.value.rep is Rep.INT:
            res_i = self._graph.emit(op_cls(args=[recv.value], unboxed=True, state=frames.frame_state(instr)))
            del st.stack[-2:]
            st.stack.append(Entry(res_i))
            return True

        if (
                recv.value.rep is Rep.REF and
                recv.local is None and
                ((rkt := frames.known_type(recv.value)) is int or rkt is bool)
        ):
            res_i = self._graph.emit(op_cls(args=[recv.value], unboxed=False, state=frames.frame_state(instr)))
            del st.stack[-2:]
            st.stack.append(Entry(res_i))
            if recv.owned:
                self._effects.release(instr, [recv.value])
            return True

        return False

    def math_sqrt(self, instr: DecodedInstr) -> bool:
        """Pure inline hardware `sqrtsd`/`fsqrt` for `math.sqrt(x)` on float, int, or polymorphic int|float inputs."""

        if self._policy.observed:
            return False

        frames = self._frames
        prof = self._scopes.profile
        st = frames.state
        arg = st.stack[-1]
        seen = prof.operand_types(instr.offset)
        at = frames.taken_for(arg, seen[0] if seen else None)
        nums = prof.operand_numbers(instr.offset)
        is_num = bool(nums and nums[0])
        if arg.value.rep not in (Rep.FLOAT, Rep.INT) and at is not float and at is not int and not is_num:
            return False

        state = frames.frame_state(instr)
        fval = (
            self._coercer.number_val(arg, at, state)
            if (is_num and at is None) else
            self._coercer.float_of(arg, at, state)
        )
        res = self._graph.emit(FloatSqrt(args=[fval], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(res))
        if arg.owned and arg.value.rep is Rep.REF:
            self._effects.release(instr, [arg.value])
        return True

    def math_trig(self, instr: DecodedInstr, op_name: str) -> bool:
        """Direct unboxed libm `sin`/`cos` for `math.sin(x)` / `math.cos(x)` on float, int, or int|float inputs."""

        if self._policy.observed:
            return False

        frames = self._frames
        prof = self._scopes.profile
        st = frames.state
        arg = st.stack[-1]
        seen = prof.operand_types(instr.offset)
        at = frames.taken_for(arg, seen[0] if seen else None)
        nums = prof.operand_numbers(instr.offset)
        is_num = bool(nums and nums[0])
        if arg.value.rep not in (Rep.FLOAT, Rep.INT) and at is not float and at is not int and not is_num:
            return False

        state = frames.frame_state(instr)
        fval = (
            self._coercer.number_val(arg, at, state)
            if (is_num and at is None) else
            self._coercer.float_of(arg, at, state)
        )
        res = self._graph.emit(FloatTrig(op=op_name, args=[fval], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(res))
        if arg.owned and arg.value.rep is Rep.REF:
            self._effects.release(instr, [arg.value])
        return True

    def abs_of(self, instr: DecodedInstr) -> bool:
        """Inline unboxed `abs(x)` for exact `int` (s59) or `float` (sign-bit clear)."""

        if self._policy.observed:
            return False

        frames = self._frames
        st = frames.state
        arg = st.stack[-1]
        seen = self._scopes.profile.operand_types(instr.offset)
        at = frames.taken_for(arg, seen[0] if seen else None)
        if arg.value.rep is Rep.INT or (arg.value.rep is Rep.REF and at is int):
            state = frames.frame_state(instr)
            iv = self._coercer.int_of(arg, state)
            res = self._graph.emit(IntAbs(args=[iv], state=state))

        elif arg.value.rep is Rep.FLOAT or (arg.value.rep is Rep.REF and at is float):
            state = frames.frame_state(instr)
            fv = self._coercer.float_of(arg, at, state)
            res = self._graph.emit(FloatAbs(args=[fv]))

        else:
            return False

        del st.stack[-3:]
        st.stack.append(Entry(res))
        if arg.owned and arg.value.rep is Rep.REF:
            self._effects.release(instr, [arg.value])
        return True

    def minmax2_of(self, instr: DecodedInstr, kind: str) -> bool:
        """Inline unboxed 2-arg `min(a, b)` / `max(a, b)` when both operands are exact `int` or both `float`."""

        if self._policy.observed:
            return False

        frames = self._frames
        st = frames.state
        left, right = st.stack[-2], st.stack[-1]
        seen = self._scopes.profile.operand_types(instr.offset)
        lt = frames.taken_for(left, seen[0] if seen and len(seen) >= 2 else None)
        rt = frames.taken_for(right, seen[1] if seen and len(seen) >= 2 else None)
        is_int_l = left.value.rep is Rep.INT or (left.value.rep is Rep.REF and lt is int)
        is_int_r = right.value.rep is Rep.INT or (right.value.rep is Rep.REF and rt is int)
        is_flt_l = left.value.rep is Rep.FLOAT or (left.value.rep is Rep.REF and lt is float)
        is_flt_r = right.value.rep is Rep.FLOAT or (right.value.rep is Rep.REF and rt is float)
        if is_int_l and is_int_r:
            state = frames.frame_state(instr)
            lv = self._coercer.int_of(left, state)
            rv = self._coercer.int_of(right, state)
            res = self._graph.emit(IntBinary(op=kind, args=[lv, rv], state=state))

        elif is_flt_l and is_flt_r:
            state = frames.frame_state(instr)
            lv = self._coercer.float_of(left, lt, state)
            rv = self._coercer.float_of(right, rt, state)
            res = self._graph.emit(FloatBinary(op=kind, args=[lv, rv], state=state))

        else:
            return False

        del st.stack[-4:]
        st.stack.append(Entry(res))
        rels = [e.value for e in (left, right) if e.owned and e.value.rep is Rep.REF]
        if rels:
            self._effects.release(instr, rels)
        return True

    def divmod_of(self, instr: DecodedInstr) -> bool:
        """Inline unboxed `divmod(a, b)` for exact `int` operands as `VirtualTuple(a // b, a % b)`."""

        scopes = self._scopes
        if (
                self._policy.observed or
                instr.offset in scopes.despecialized or
                instr.offset in scopes.big_ints or
                scopes.profile.operand_big_int(instr.offset)
        ):
            return False

        frames = self._frames
        st = frames.state
        left, right = st.stack[-2], st.stack[-1]
        if (
                (isinstance(right.value, ConstInt) and right.value.value <= 0) or
                (isinstance(right.value, Const) and type(right.value.obj) is int and right.value.obj <= 0)
        ):
            return False

        seen = scopes.profile.operand_types(instr.offset)
        lt = frames.taken_for(left, seen[0] if seen and len(seen) >= 2 else None)
        rt = frames.taken_for(right, seen[1] if seen and len(seen) >= 2 else None)
        is_int_l = left.value.rep is Rep.INT or (left.value.rep is Rep.REF and lt is int)
        is_int_r = right.value.rep is Rep.INT or (right.value.rep is Rep.REF and rt is int)
        if not (is_int_l and is_int_r):
            return False

        state = frames.frame_state(instr)
        lv = self._coercer.int_of(left, state)
        rv = self._coercer.int_of(right, state)
        q = self._graph.emit(IntBinary(op='floordiv', args=[lv, rv], state=state))
        r = self._graph.emit(IntBinary(op='mod', args=[lv, rv], state=state))
        vt = self._graph.emit(VirtualTuple(args=[q, r]))

        del st.stack[-4:]
        st.stack.append(Entry(vt, owned=False))
        rels = [e.value for e in (left, right) if e.owned and e.value.rep is Rep.REF]
        if rels:
            self._effects.release(instr, rels)
        return True

    def ord_of(self, instr: DecodedInstr) -> bool:
        """Inline `ord(c)` for 1-char compact `str` or 1-byte `bytes` returning unboxed `Rep.INT`."""

        if self._policy.observed or not self.all_ref_args(1):
            return False

        frames = self._frames
        st = frames.state
        arg = st.stack[-1]
        seen = self._scopes.profile.operand_types(instr.offset)
        at = frames.taken_for(arg, seen[0] if seen else None)
        if at is not None and at is not str and at is not bytes:
            return False

        state = frames.frame_state(instr)
        res = self._graph.emit(Ord(args=[arg.value], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(res))
        if arg.owned:
            self._effects.release(instr, [arg.value])
        return True

    def int_from_bytes(
            self,
            instr: DecodedInstr,
            *,
            guard_callee: tuple[Entry, object] | None = None,
    ) -> bool:
        """Unsigned `int.from_bytes(b[, 'big'|'little'])` on exact `bytes` -> unboxed `Rep.INT` (`BytesToInt`)."""

        frames = self._frames
        graph = self._graph
        st = frames.state
        nargs = instr.oparg
        if self._policy.observed or not self.all_ref_args(nargs):
            return False

        b_e = st.stack[-nargs]
        if (
            b_e.value.rep is not Rep.REF or
            b_e.local is not None or
            isinstance(b_e.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc))
        ):
            return False

        big_endian = True
        if nargs == 2:
            ord_e = st.stack[-1]
            if not (isinstance(ord_e.value, Const) and ord_e.value.obj in ('big', 'little')):
                return False
            big_endian = ord_e.value.obj == 'big'

        seen = self._scopes.profile.operand_types(instr.offset)
        bt = frames.taken_for(b_e, seen[0] if seen else None)
        if bt is not bytes:
            return False

        ver = _rt.type_version(bytes)
        if frames.known_type(b_e.value) is not bytes and not ver:
            return False

        state = frames.frame_state(instr)
        if guard_callee is not None:
            graph.pin(guard_callee[1])
            graph.emit(GuardCFunction(
                args=[guard_callee[0].value],
                func=guard_callee[1],
                state=state,
            ))

        if frames.known_type(b_e.value) is not bytes:
            frames.guard_type(b_e.value, bytes, ver, state)

        res = graph.emit(BytesToInt(big_endian=big_endian, args=[b_e.value], state=state))
        n_in = nargs + 2
        popped = st.stack[len(st.stack) - n_in:]
        del st.stack[len(st.stack) - n_in:]
        st.stack.append(Entry(res))
        rels = [e.value for e in popped if e.owned and e.value.rep is Rep.REF]
        if rels:
            self._effects.release(instr, rels)
        return True

    def int_from_bytes_classmethod(self, instr: DecodedInstr) -> bool:
        """Classmethod-descriptor `int.from_bytes(b[, 'big'|'little'])` when receiver is exact `int`."""

        st = self._frames.state
        recv = st.stack[-(instr.oparg + 1)]
        if not (isinstance(recv.value, Const) and recv.value.obj is int):
            return False
        return self.int_from_bytes(instr)

    def chr_of(self, instr: DecodedInstr) -> bool:
        """Inline `chr(i)` returning immortal ASCII singleton for `0 <= i < 128`."""

        if self._policy.observed:
            return False

        frames = self._frames
        st = frames.state
        arg = st.stack[-1]
        seen = self._scopes.profile.operand_types(instr.offset)
        at = frames.taken_for(arg, seen[0] if seen else None)
        if arg.value.rep is not Rep.INT and at is not int:
            return False

        state = frames.frame_state(instr)
        iv = self._coercer.int_of(arg, state)
        res = self._graph.emit(Chr(args=[iv], state=state))
        del st.stack[-3:]
        st.stack.append(Entry(res, owned=True))
        if arg.owned and arg.value.rep is Rep.REF:
            self._effects.release(instr, [arg.value])
        return True

    def identity_ctor(self, instr: DecodedInstr, cls: type) -> bool:
        """Pure identity fast-path for `str(s)`, `int(i)`, `float(f)`, `bytes(b)`, `tuple(t)`, and `float(int)`."""

        frames = self._frames
        graph = self._graph
        st = frames.state
        arg = st.stack[-1]
        v = arg.value

        if v.rep is Rep.INT:
            if cls is int:
                if arg.local is not None:
                    cur = frames.materialize_local(arg.local)
                    del st.stack[-3:]
                    st.stack.append(Entry(graph.emit(Dup(args=[cur], type=int)), owned=True))
                    return True
                del st.stack[-3:]
                st.stack.append(Entry(v))
                return True
            if cls is float:
                f = graph.emit(IntToFloat(args=[v]))
                del st.stack[-3:]
                st.stack.append(Entry(f))
                return True
            if cls is str:
                s = graph.emit(IntToStr(args=[v]))
                del st.stack[-3:]
                st.stack.append(Entry(s, owned=True))
                return True
            if cls is bytes:
                b_obj = graph.emit(BytesNew(args=[v], state=frames.frame_state(instr)))
                del st.stack[-3:]
                st.stack.append(Entry(b_obj, owned=True))
                return True
            if cls is bytearray:
                ba_obj = graph.emit(ByteArrayNew(args=[v], state=frames.frame_state(instr)))
                del st.stack[-3:]
                st.stack.append(Entry(ba_obj, owned=True))
                return True
            return False

        if v.rep is Rep.FLOAT:
            if cls is float:
                if arg.local is not None:
                    cur = frames.materialize_local(arg.local)
                    del st.stack[-3:]
                    st.stack.append(Entry(graph.emit(Dup(args=[cur], type=float)), owned=True))
                    return True
                del st.stack[-3:]
                st.stack.append(Entry(v))
                return True
            if cls is int:
                iv = graph.emit(FloatToInt(args=[v], state=frames.frame_state(instr)))
                del st.stack[-3:]
                st.stack.append(Entry(iv))
                return True
            return False

        if v.rep is not Rep.REF or isinstance(v, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)):
            return False

        known = frames.known_type(v)
        if known is None:
            cal = self._scopes.profile.read(Callees, instr.offset)
            seen_cls = cal.arg0_cls if cal is not None else None
        else:
            seen_cls = known

        if seen_cls is cls and cls is not bytearray:
            if known is not cls:
                ver = _rt.type_version(cls)
                if not ver:
                    return False
                frames.guard_type(v, cls, ver, frames.frame_state(instr))
            del st.stack[-3:]
            if arg.owned and arg.local is None:
                st.stack.append(arg)
            else:
                st.stack.append(Entry(graph.emit(Dup(args=[v], type=cls)), owned=True))
            return True

        if cls is float and seen_cls is int:
            u = graph.emit(UnboxInt(args=[v], state=frames.frame_state(instr)))
            f = graph.emit(IntToFloat(args=[u]))
            del st.stack[-3:]
            st.stack.append(Entry(f))
            if arg.owned:
                self._effects.release(instr, [v])
            return True

        if (cls is bytes or cls is bytearray) and seen_cls is int:
            state = frames.frame_state(instr)
            u = graph.emit(UnboxInt(args=[v], state=state))
            res_b = graph.emit((BytesNew if cls is bytes else ByteArrayNew)(args=[u], state=state))
            del st.stack[-3:]
            st.stack.append(Entry(res_b, owned=True))
            if arg.owned:
                self._effects.release(instr, [v])
            return True

        if cls is int and seen_cls is float:
            state = frames.frame_state(instr)
            fv = self._coercer.float_of(arg, float, state)
            iv = graph.emit(FloatToInt(args=[fv], state=state))
            del st.stack[-3:]
            st.stack.append(Entry(iv))
            if arg.owned:
                self._effects.release(instr, [v])
            return True

        if cls is str and seen_cls is int:
            if known is not int:
                ver = _rt.type_version(int)
                if not ver:
                    return False
                frames.guard_type(v, int, ver, frames.frame_state(instr))
            s = graph.emit(IntToStr(args=[v]))
            del st.stack[-3:]
            st.stack.append(Entry(s, owned=True))
            if arg.owned:
                self._effects.release(instr, [v])
            return True

        return False

    def bool_of(self, instr: DecodedInstr) -> bool:
        frames = self._frames
        graph = self._graph
        scopes = self._scopes
        st = frames.state
        x = st.stack[-1]
        if isinstance(x.value, VirtualTuple):
            del st.stack[-3:]
            st.stack.append(Entry(graph.emit(Const(obj=bool(x.value.args), type=bool))))
            return True

        if isinstance(x.value, VirtualEmptyDict):
            del st.stack[-3:]
            st.stack.append(Entry(graph.emit(Const(obj=False, type=bool))))
            return True

        if x.value.rep is Rep.INT:
            flag = graph.emit(IntCompare(
                cond='ne',
                args=[x.value, graph.emit(ConstInt(value=0))],
            ))
            del st.stack[-3:]
            st.stack.append(Entry(graph.emit(BoxBool(args=[flag]))))
            return True

        if x.value.rep is Rep.BOOL:
            del st.stack[-3:]
            st.stack.append(Entry(graph.emit(BoxBool(args=[x.value]))))
            return True

        if x.value.rep is not Rep.REF or x.local is not None:
            return False

        if is_truthy_or_none(x.value):
            flag = graph.emit(BoolNot(args=[graph.emit(IsNone(args=[x.value]))]))
            del st.stack[-3:]
            st.stack.append(Entry(graph.emit(BoxBool(args=[flag]))))
            if x.owned:
                self._effects.release(instr, [x.value])
            return True

        cls = frames.known_type(x.value)
        if cls is None and scopes.inline is None and not self._policy.observed:
            cal = scopes.profile.read(Callees, instr.offset)
            arg_cls = cal.arg0_cls if cal is not None else None
            if arg_cls is _NONE_TYPE:
                graph.emit(GuardIs(args=[x.value], obj=None, state=frames.frame_state(instr)))
                cls = _NONE_TYPE

            elif arg_cls is bool or (arg_cls is not None and type_in(arg_cls, TRUTHS)):
                ver = _rt.type_version(arg_cls)
                if ver:
                    frames.guard_type(x.value, arg_cls, ver, frames.frame_state(instr))
                    cls = arg_cls

        if cls is bool:
            del st.stack[-3:]
            st.stack.append(x)
            return True

        if cls is _NONE_TYPE:
            del st.stack[-3:]
            st.stack.append(Entry(graph.emit(Const(obj=False, type=bool))))
            if x.owned:
                self._effects.release(instr, [x.value])
            return True

        if type_in(cls, TRUTHS):
            flag = graph.emit(Truth(kind=cls, args=[x.value]))
            del st.stack[-3:]
            st.stack.append(Entry(graph.emit(BoxBool(args=[flag]))))
            if x.owned:
                self._effects.release(instr, [x.value])
            return True

        return False

    # Type queries, weakref, ABC, and dynamic callees

    def weakref_new(self, instr: DecodedInstr) -> bool:
        scopes = self._scopes
        if (
            self._policy.observed or
            (scopes.inline is not None and scopes.inline.resumed is None) or
            not self.all_ref_args(1)
        ):
            return False

        frames = self._frames
        st = frames.state
        arg = st.stack[-1]
        if isinstance(arg.value, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualFunc)):
            arg = st.stack[-1] = frames.as_object(arg)

        ref = self._graph.emit(WeakrefNew(
            args=[arg.value],
            instr=instr,
            type=weakref.ReferenceType,
            state=frames.frame_state(instr),
        ))
        del st.stack[-3:]
        st.stack.append(Entry(ref, owned=True))
        if arg.owned:
            self._effects.release(instr, [arg.value])
        return True

    def weakref_get(self, instr: DecodedInstr) -> bool:
        """A weak reference called with nothing: what it refers to, or None (`self._owner()`)."""

        frames = self._frames
        st = frames.state
        ref = st.stack[-2]
        version = _rt.type_version(weakref.ref)
        if ref.value.rep is not Rep.REF or ref.local is not None or not version:
            return False

        frames.guard_type(ref.value, weakref.ref, version, frames.frame_state(instr))
        got = self._graph.emit(WeakrefGet(args=[ref.value]))
        del st.stack[-2:]
        st.stack.append(Entry(got, owned=True))
        if ref.owned:
            self._effects.release(instr, [ref.value])
        return True

    def type_of(self, instr: DecodedInstr, callee: Entry | None = None) -> bool:
        frames = self._frames
        graph = self._graph
        st = frames.state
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
            st.stack.append(Entry(graph.emit(Const(obj=num_cls, type=type))))
            if callee is not None and callee.owned:
                graph.emit(Close(args=[callee.value]))
            return True

        if isinstance(x.value, VirtualTuple):
            del st.stack[-3:]
            st.stack.append(Entry(graph.emit(Const(obj=tuple, type=type))))
            if callee is not None and callee.owned:
                graph.emit(Close(args=[callee.value]))
            return True

        if isinstance(x.value, VirtualEmptyDict):
            del st.stack[-3:]
            st.stack.append(Entry(graph.emit(Const(obj=dict, type=type))))
            if callee is not None and callee.owned:
                graph.emit(Close(args=[callee.value]))
            return True

        known = frames.known_type(x.value)
        if known is None and isinstance(x.value, Const) and type(x.value.obj) is type:
            # A class whose metaclass is `type` cannot have its `__class__` reassigned in CPython.
            known = type

        if known is not None:
            graph.pin(known)
            del st.stack[-3:]
            st.stack.append(Entry(graph.emit(Const(obj=known, type=type))))
            if callee is not None and callee.owned:
                graph.emit(Close(args=[callee.value]))
            if x.owned:
                self._effects.release(instr, [x.value])
            return True

        found = graph.emit(TypeOf(args=[x.value]))
        del st.stack[-3:]
        st.stack.append(Entry(found, owned=True))
        if callee is not None and callee.owned:
            graph.emit(Close(args=[callee.value]))
        if x.owned:
            self._effects.release(instr, [x.value])
        return True

    def _guard_abc_types(self, origin: type, state: FrameState) -> bool:
        graph = self._graph
        meta_ver = _rt.type_version(abc.ABCMeta)
        abc_ver = _rt.type_version(origin)
        if not meta_ver or not abc_ver:
            return False

        graph.emit(GuardClassVersion(
            args=[graph.emit(Const(obj=abc.ABCMeta))],
            version=meta_ver,
            state=state,
        ))
        graph.emit(GuardClassVersion(
            args=[graph.emit(Const(obj=origin))],
            version=abc_ver,
            state=state,
        ))
        graph.pin(abc.ABCMeta)
        graph.pin(origin)
        return True

    def _kept(self, asked: Value, state: FrameState) -> tuple[bool, bool, tuple[type, ...]]:
        graph = self._graph
        frames = self._frames
        if isinstance(asked, Const):
            if _plain_classes(asked.obj):
                return True, False, _exact_plain_types(asked.obj)

            if (ak := _abc_or_sga_kind(asked.obj)) is not None:
                if ak[0] == 'abc' and self._guard_abc_types(ak[1], state):
                    return False, True, ()

                if ak[0] == 'sga_abc' and (lay := _rt.sga_origin_layout()) is not None:
                    if self._guard_abc_types(ak[1], state):
                        sga_ver, val_off, valid_off = lay
                        frames.guard_type(asked, type(asked.obj), sga_ver, state)
                        graph.emit(GuardFieldIs(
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
                graph.emit(GuardIs(args=[asked], obj=now, state=state))
                graph.pin(now)
                return True, False, _exact_plain_types(now)

            if (ak := _abc_or_sga_kind(now)) is not None:
                if ak[0] == 'abc' and _rt.type_version(abc.ABCMeta) and _rt.type_version(ak[1]):
                    graph.emit(GuardIs(args=[asked], obj=now, state=state))
                    graph.pin(now)
                    self._guard_abc_types(ak[1], state)
                    return False, True, ()

                if (
                    ak[0] == 'sga_abc' and
                    (lay := _rt.sga_origin_layout()) is not None and
                    _rt.type_version(abc.ABCMeta) and
                    _rt.type_version(ak[1])
                ):
                    sga_ver, val_off, valid_off = lay
                    graph.emit(GuardIs(args=[asked], obj=now, state=state))
                    graph.pin(now)
                    self._guard_abc_types(ak[1], state)
                    frames.guard_type(asked, type(now), sga_ver, state)
                    graph.emit(GuardFieldIs(
                        args=[asked],
                        offset=val_off,
                        valid_offset=valid_off,
                        obj=ak[1],
                        state=state,
                    ))
                    return False, True, ()

        return False, False, ()

    def is_instance(self, instr: DecodedInstr) -> bool:
        frames = self._frames
        graph = self._graph
        scopes = self._scopes
        effects = self._effects
        policy = self._policy
        st = frames.state
        if st.stack[-1].value.rep is not Rep.REF or st.stack[-1].local is not None:
            return False
        if (
            st.stack[-2].value.rep not in NUMBERS and
            (st.stack[-2].value.rep is not Rep.REF or st.stack[-2].local is not None)
        ):
            return False

        ensure_abc_setup()
        if isinstance(st.stack[-2].value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)):
            st.stack[-2] = frames.as_object(st.stack[-2])
        if isinstance(st.stack[-1].value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)):
            st.stack[-1] = frames.as_object(st.stack[-1])

        if not policy.observed:
            obj, cls = st.stack[-2], st.stack[-1]
            obj_t: type | None
            if obj.value.rep is Rep.INT:
                obj_t = int
            elif obj.value.rep is Rep.FLOAT:
                obj_t = float
            elif obj.value.rep is Rep.BOOL:
                obj_t = bool
            else:
                obj_t = frames.known_type(obj.value)

            if obj_t is not None and isinstance(cls.value, Const):
                target_cls = cls.value.obj
                plain_target = (
                    type(target_cls) is type or
                    (type(target_cls) is tuple and all(type(c) is type for c in target_cls))
                )
                if plain_target:
                    ans = issubclass(obj_t, target_cls)
                    if ans or type_in(obj_t, IMMUTABLE_TYPES):
                        answer = graph.emit(ConstBool(value=ans))
                        del st.stack[-4:]
                        st.stack.append(Entry(answer))
                        effects.release(
                            instr,
                            [e.value for e in (obj, cls) if e.owned and e.value.rep is Rep.REF],
                        )
                        return True

        if st.stack[-2].value.rep is not Rep.REF:
            return False

        if scopes.inline is not None:
            obj, cls = st.stack[-2], st.stack[-1]
            state = frames.frame_state(instr)
            cached, abc_cached, exact_types = self._kept(cls.value, state)
            answer = graph.emit(IsInstanceKnown(
                args=[obj.value, cls.value],
                cached=cached,
                abc_cached=abc_cached,
                exact_types=exact_types,
                state=state,
            ))
            del st.stack[-4:]
            st.stack.append(Entry(answer))
            effects.release(instr, [e.value for e in (obj, cls) if e.owned])
            return True

        if policy.observed:
            return False

        effects.call_out()
        obj, cls = st.stack[-2], st.stack[-1]
        state = frames.frame_state(instr)
        cached, abc_cached, exact_types = self._kept(cls.value, state)
        answer = graph.emit(IsInstance(
            args=[obj.value, cls.value],
            instr=instr,
            cached=cached,
            abc_cached=abc_cached,
            exact_types=exact_types,
            state=state,
        ))
        del st.stack[-4:]
        st.stack.append(Entry(answer))
        effects.release(instr, [e.value for e in (obj, cls) if e.owned])
        effects.ran_python(scopes.after(instr))
        return True

    def is_subclass(self, instr: DecodedInstr) -> bool:
        if not self.all_ref_args(2):
            return False

        ensure_abc_setup()
        frames = self._frames
        graph = self._graph
        scopes = self._scopes
        effects = self._effects
        st = frames.state
        if isinstance(st.stack[-2].value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)):
            st.stack[-2] = frames.as_object(st.stack[-2])
        if isinstance(st.stack[-1].value, (VirtualTuple, VirtualEmptyDict, VirtualFunc)):
            st.stack[-1] = frames.as_object(st.stack[-1])

        if scopes.inline is not None:
            derived, cls = st.stack[-2], st.stack[-1]
            state = frames.frame_state(instr)
            answer = graph.emit(IsSubclassKnown(args=[derived.value, cls.value], state=state))
            del st.stack[-4:]
            st.stack.append(Entry(answer))
            effects.release(instr, [e.value for e in (derived, cls) if e.owned])
            return True

        if self._policy.observed:
            return False

        effects.call_out()
        derived, cls = st.stack[-2], st.stack[-1]
        state = frames.frame_state(instr)
        answer = graph.emit(IsSubclass(args=[derived.value, cls.value], instr=instr, state=state))
        del st.stack[-4:]
        st.stack.append(Entry(answer))
        effects.release(instr, [e.value for e in (derived, cls) if e.owned])
        effects.ran_python(scopes.after(instr))
        return True

    def abc_cache_token(self, instr: DecodedInstr) -> bool:
        if self._policy.observed:
            return False

        ensure_abc_setup()
        counter_addr = _rt.abc_counter_addr()
        if not counter_addr:
            return False

        st = self._frames.state
        tok = self._graph.emit(AbcToken(addr=counter_addr, state=self._frames.frame_state(instr)))
        del st.stack[-2:]
        st.stack.append(Entry(tok))
        return True

    def dynamic_callee(self, instr: DecodedInstr, callee: Value) -> bool:
        """Profile-guarded inline lowering when a builtin arrives via closure cell or attribute rather than Const."""

        frames = self._frames
        graph = self._graph
        prof = self._scopes.profile
        policy = self._policy
        st = frames.state
        nargs = instr.oparg

        if nargs == 1 and st.stack[-1].value.rep in NUMBERS:
            if (
                callee.rep is Rep.REF and
                st.stack[-3].local is None and
                prof.called_class(instr.offset) is type
            ):
                held_t = st.stack[-3]
                graph.emit(GuardIs(args=[callee], obj=type, state=frames.frame_state(instr)))
                return self.type_of(instr, held_t)
            return False

        if not self.all_ref_args(nargs):
            return False

        held = st.stack[-(nargs + 2)]
        if callee.rep is not Rep.REF or held.local is not None:
            return False

        if nargs == 3 and not policy.observed:
            seen_callee = prof.read(Callees, instr.offset)
            if (
                seen_callee is not None and
                seen_callee.kind == 'instance' and
                seen_callee.cls is types.WrapperDescriptorType and
                seen_callee.addr == id(object.__setattr__)
            ):
                return self._containers.object_setattr(instr, guard_callee=(held, object.__setattr__))
            if seen_callee is not None and seen_callee.kind == 'builtin' and seen_callee.addr == _GETATTR_ML:
                return self._containers.getattr_default(instr, guard_callee=(held, builtins.getattr))

        if nargs in (1, 2) and not policy.observed:
            seen_callee = prof.read(Callees, instr.offset)
            if seen_callee is not None and seen_callee.kind == 'builtin' and seen_callee.addr == _INT_FROM_BYTES_ML:
                if self.int_from_bytes(instr, guard_callee=(held, _INT_FROM_BYTES_REF)):
                    return True

        if nargs == 2 and not policy.observed:
            seen_callee = prof.read(Callees, instr.offset)
            if seen_callee is not None and seen_callee.kind == 'builtin' and seen_callee.addr == _GETATTR_ML:
                return self._containers.getattr_method(instr, guard_callee=(held, builtins.getattr))

            if (
                seen_callee is not None and
                seen_callee.kind == 'instance' and
                seen_callee.cls is types.WrapperDescriptorType and
                seen_callee.addr == id(object.__getattribute__)
            ):
                return self._containers.object_getattribute(
                    instr,
                    is_method=False,
                    guard_callee=(held, object.__getattribute__),
                )

            if (
                seen_callee is not None and
                seen_callee.kind == 'instance' and
                seen_callee.cls is types.WrapperDescriptorType and
                seen_callee.addr == id(object.__delattr__)
            ):
                return self._containers.object_delattr(instr, guard_callee=(held, object.__delattr__))

        if nargs == 1 and prof.called_class(instr.offset) is type:
            graph.emit(GuardIs(args=[callee], obj=type, state=frames.frame_state(instr)))
            return self.type_of(instr, held)

        return False
