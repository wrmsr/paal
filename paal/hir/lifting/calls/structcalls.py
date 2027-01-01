"""
Constant-format `struct.{pack,pack_into,unpack,unpack_from}` and `Struct.{...}` call specialization.

Lowers fixed-format struct operations directly to scalar HIR ops (`StructPack`, `StructPackInto`,
`StructCheckOffset` + `StructUnpackBytes`, `StructUnpackByteArray`) wrapped in `VirtualTuple` for unpack.
"""
import struct
import types
import typing as ta

from .... import _rt
from ....bytecode.decoding import DecodedInstr
from ....cpy.layout import object_layout
from ...ir.ops import MEMBER_FLOAT_KINDS
from ...ir.ops import MEMBER_INT_KINDS
from ...ir.ops import MEMBER_LOAD_LEAVES
from ...ir.ops import BoolOf
from ...ir.ops import BoolToInt
from ...ir.ops import Const
from ...ir.ops import ConstBool
from ...ir.ops import ConstFloat
from ...ir.ops import ConstInt
from ...ir.ops import IntCompare
from ...ir.ops import IntToFloat
from ...ir.ops import Null
from ...ir.ops import StructCheckOffset
from ...ir.ops import StructPack
from ...ir.ops import StructPackInto
from ...ir.ops import StructUnpackByteArray
from ...ir.ops import StructUnpackBytes
from ...ir.ops import VirtualTuple
from ...ir.ops import is_s59_int
from ...ir.optraits import VIRTUAL_STATIC_VALUE_OPS
from ...ir.reps import Rep
from ...ir.states import FrameState
from ...ir.structs import StructPlan
from ...ir.structs import parse_struct_format
from ...ir.values import Value
from ...profiling.kinds.callees import Callees
from ...profiling.kinds.operand_types import Seen
from ..capabilities.coercer import ValueCoercer
from ..capabilities.effects import FrameEffects
from ..capabilities.framemodel import FrameStateModel
from ..capabilities.graphemit import GraphEmitter
from ..capabilities.policy import CompilePolicy
from ..capabilities.scopes import LiftScopeStack
from ..tracking import Entry


##


_OBJ = object_layout()
_NONE_TYPE = type(None)

_STRUCT_MODULE_FNS: frozenset[object] = frozenset({
    struct.pack,
    struct.pack_into,
    struct.unpack,
    struct.unpack_from,
})

_STRUCT_METHOD_DESCRS: frozenset[object] = frozenset({
    struct.Struct.pack,
    struct.Struct.pack_into,
    struct.Struct.unpack,
    struct.Struct.unpack_from,
})

_STRUCT_OP_KINDS: frozenset[str] = frozenset({
    'pack',
    'pack_into',
    'unpack',
    'unpack_from',
})

_NARROW_INT_FKINDS: frozenset[str] = frozenset({
    'i8',
    'u8',
    'i16',
    'u16',
    'i32',
    'u32',
})

_WIDE_INT_FKINDS: frozenset[str] = frozenset({
    'i64',
    'u64',
})

_FLOAT_FKINDS: frozenset[str] = frozenset({
    'f32',
    'f64',
})


def _field_rep(fkind: str) -> Rep:
    if fkind in MEMBER_INT_KINDS:
        return Rep.INT
    if fkind in MEMBER_FLOAT_KINDS:
        return Rep.FLOAT
    return Rep.BOOL


def _resolve_struct_target(
        callee: Const,
        receiver: Value,
        arg_entries: list[Entry],
) -> tuple[str, object, int] | None:
    obj = callee.obj
    nargs = len(arg_entries)

    if isinstance(receiver, Null) and type(obj) is types.BuiltinFunctionType and obj in _STRUCT_MODULE_FNS:
        if nargs < 1 or not isinstance(arg_entries[0].value, Const):
            return None
        return ta.cast(str, getattr(obj, '__name__')), arg_entries[0].value.obj, 1

    if (
        isinstance(receiver, Null) and
        (type(obj) is types.BuiltinFunctionType or id(type(obj)) == _OBJ.cmethod_type_addr) and
        type(getattr(obj, '__self__', None)) is struct.Struct
    ):
        bname = getattr(obj, '__name__', '')
        if bname not in _STRUCT_OP_KINDS:
            return None
        return bname, ta.cast(struct.Struct, getattr(obj, '__self__')).format, 0

    if (
        isinstance(receiver, Const) and
        type(receiver.obj) is struct.Struct and
        type(obj) is types.MethodDescriptorType and
        obj in _STRUCT_METHOD_DESCRS
    ):
        return ta.cast(str, getattr(obj, '__name__')), receiver.obj.format, 0

    if (
        isinstance(receiver, Null) and
        type(obj) is types.MethodDescriptorType and
        obj in _STRUCT_METHOD_DESCRS and
        nargs >= 1 and
        isinstance(arg_entries[0].value, Const) and
        type(arg_entries[0].value.obj) is struct.Struct
    ):
        return ta.cast(str, getattr(obj, '__name__')), arg_entries[0].value.obj.format, 1

    return None


class StructCallRules:
    """Decomposed handler for constant-format `struct` / `struct.Struct` calls."""

    def __init__(
            self,
            graph: GraphEmitter,
            scopes: LiftScopeStack,
            policy: CompilePolicy,
            frames: FrameStateModel,
            coercer: ValueCoercer,
            effects: FrameEffects,
            observed_args_fn: ta.Callable[[int, int], tuple[Seen | None, ...]],
    ) -> None:
        super().__init__()

        self._graph = graph
        self._scopes = scopes
        self._policy = policy
        self._frames = frames
        self._coercer = coercer
        self._effects = effects
        self._observed_args = observed_args_fn

    def _can_int_arg(self, e: Entry, *, allow_wide_ref: bool = False) -> bool:
        v = e.value
        if type(v) in VIRTUAL_STATIC_VALUE_OPS:
            return False
        if v.rep in (Rep.INT, Rep.BOOL):
            return True
        if v.rep is not Rep.REF:
            return False
        if isinstance(v, Const):
            return type(v.obj) is int and (allow_wide_ref or is_s59_int(v.obj))
        kt = self._frames.known_type(v)
        return kt is None or kt is int

    def _can_field_arg(self, e: Entry, fkind: str) -> bool:
        v = e.value
        if type(v) in VIRTUAL_STATIC_VALUE_OPS:
            return False
        if fkind in _NARROW_INT_FKINDS:
            return self._can_int_arg(e, allow_wide_ref=False)
        if fkind in _WIDE_INT_FKINDS:
            return self._can_int_arg(e, allow_wide_ref=True)
        if fkind in _FLOAT_FKINDS:
            if v.rep in (Rep.FLOAT, Rep.INT):
                return True
            if v.rep is not Rep.REF:
                return False
            if isinstance(v, Const):
                if type(v.obj) is float:
                    return True
                if type(v.obj) is int:
                    try:
                        float(v.obj)
                    except OverflowError:
                        return False
                    return True
                return False
            kt = self._frames.known_type(v)
            return kt is None or kt is float or kt is int

        # bool ('?')
        if v.rep in (Rep.BOOL, Rep.INT):
            return True
        if v.rep is Rep.REF:
            return (isinstance(v, Const) and type(v.obj) is bool) or self._frames.known_type(v) is bool
        return False

    def _prep_int(self, e: Entry, state: FrameState) -> Value:
        v = e.value
        if v.rep is Rep.INT:
            return v
        if v.rep is Rep.BOOL:
            return self._graph.emit(BoolToInt(args=[v]))
        return self._coercer.int_of(e, state)

    def _prep_field(self, e: Entry, fkind: str, state: FrameState) -> Value:
        graph = self._graph
        v = e.value
        if fkind in _NARROW_INT_FKINDS:
            return self._prep_int(e, state)

        if fkind in _WIDE_INT_FKINDS:
            if v.rep is Rep.INT:
                return v
            if v.rep is Rep.BOOL:
                return graph.emit(BoolToInt(args=[v]))
            if isinstance(v, Const) and is_s59_int(v.obj):
                return graph.emit(ConstInt(value=v.obj))
            # Keep wide/unknown REF int as Rep.REF so full 64-bit values never deopt on 59-bit UnboxInt.
            return v

        if fkind in _FLOAT_FKINDS:
            if v.rep is Rep.FLOAT:
                return v
            if v.rep is Rep.INT:
                return graph.emit(IntToFloat(args=[v], exact=False))
            if isinstance(v, Const) and type(v.obj) is int:
                fobj = float(v.obj)
                graph.pin(fobj)
                return graph.emit(ConstFloat(obj=fobj))
            kt = self._frames.known_type(v)
            return self._coercer.number_val(e, kt if (kt is float or kt is int) else None, state)

        # bool ('?')
        if v.rep is Rep.BOOL:
            return v
        if v.rep is Rep.INT:
            return graph.emit(IntCompare(
                cond='ne',
                args=[v, graph.emit(ConstInt(value=0))],
            ))
        if isinstance(v, Const) and type(v.obj) is bool:
            return graph.emit(ConstBool(value=v.obj))
        return graph.emit(BoolOf(args=[v], state=state))

    def _emit_pack(
            self,
            instr: DecodedInstr,
            plan: StructPlan,
            vals: list[Entry],
            base_idx: int,
            window: list[Entry],
            state: FrameState,
    ) -> bool:
        st = self._frames.state
        if len(vals) != len(plan.fields):
            return False
        if not all(self._can_field_arg(e, f.kind) for e, f in zip(vals, plan.fields)):
            return False

        prepared = [self._prep_field(e, f.kind, state) for e, f in zip(vals, plan.fields)]
        res = self._graph.emit(StructPack(
            plan=plan,
            checked_mask=(1 << len(plan.fields)) - 1,
            args=prepared,
            state=state,
        ))
        del st.stack[base_idx:]
        st.stack.append(Entry(res, owned=True))
        rels = [e.value for e in window if e.owned and e.value.rep is Rep.REF]
        if rels:
            self._effects.release(instr, rels)
        return True

    def _emit_pack_into(
            self,
            instr: DecodedInstr,
            plan: StructPlan,
            vals: list[Entry],
            arg_start: int,
            base_idx: int,
            window: list[Entry],
            state: FrameState,
    ) -> bool:
        frames = self._frames
        st = frames.state
        if len(vals) != 2 + len(plan.fields):
            return False
        buf_e, off_e = vals[0], vals[1]
        fvals = vals[2:]
        if buf_e.value.rep is not Rep.REF or buf_e.local is not None or type(buf_e.value) in VIRTUAL_STATIC_VALUE_OPS:
            return False

        buf_kt = frames.known_type(buf_e.value)
        if buf_kt is not None and buf_kt is not bytearray:
            return False
        if buf_kt is None:
            if not self._policy.speculates:
                return False
            obs = self._observed_args(instr.offset, instr.oparg)
            if arg_start < len(obs) and obs[arg_start] is not None:
                seen_b = obs[arg_start]
                if seen_b is not None and (seen_b.types != 1 or seen_b.cls is not bytearray):
                    return False

        if not self._can_int_arg(off_e) or not all(self._can_field_arg(e, f.kind) for e, f in zip(fvals, plan.fields)):
            return False
        if buf_kt is not bytearray:
            ba_ver = _rt.type_version(bytearray)
            if not ba_ver:
                return False
            frames.guard_type(buf_e.value, bytearray, ba_ver, state)

        off_v = self._prep_int(off_e, state)
        non_neg = isinstance(off_v, ConstInt) and off_v.value >= 0
        prepared = [self._prep_field(e, f.kind, state) for e, f in zip(fvals, plan.fields)]
        self._graph.emit(StructPackInto(
            plan=plan,
            checked_mask=(1 << len(plan.fields)) - 1,
            non_neg=non_neg,
            args=[buf_e.value, off_v, *prepared],
            state=state,
        ))
        if (inline := self._scopes.inline) is not None:
            inline.done = True
        del st.stack[base_idx:]
        st.stack.append(Entry(self._graph.emit(Const(obj=None, type=_NONE_TYPE)), owned=False))
        rels = [e.value for e in window if e.owned and e.value.rep is Rep.REF]
        if rels:
            self._effects.release(instr, rels)
        return True

    def _emit_unpack(
            self,
            instr: DecodedInstr,
            plan: StructPlan,
            vals: list[Entry],
            arg_start: int,
            base_idx: int,
            window: list[Entry],
            state: FrameState,
            *,
            exact: bool,
    ) -> bool:
        graph = self._graph
        frames = self._frames
        st = frames.state
        u_off_e: Entry | None
        if exact:
            if len(vals) != 1:
                return False
            buf_e, u_off_e = vals[0], None
        else:
            if len(vals) not in (1, 2):
                return False
            buf_e = vals[0]
            u_off_e = vals[1] if len(vals) == 2 else None

        if buf_e.value.rep is not Rep.REF or buf_e.local is not None or type(buf_e.value) in VIRTUAL_STATIC_VALUE_OPS:
            return False
        if u_off_e is not None and not self._can_int_arg(u_off_e):
            return False

        buf_cls = frames.known_type(buf_e.value)
        if buf_cls is None:
            if not self._policy.speculates:
                return False
            obs = self._observed_args(instr.offset, instr.oparg)
            seen_buf = obs[arg_start] if arg_start < len(obs) else None
            if seen_buf is not None:
                if seen_buf.types != 1 or (seen_buf.cls is not bytes and seen_buf.cls is not bytearray):
                    return False
                buf_cls = seen_buf.cls
            elif arg_start == 1 and self._scopes.profile.read(Callees, instr.offset) is not None:
                # `Callees` only records `arg0_cls` (`fmt`/`Struct`), never `arg1` (`buf`).
                buf_cls = bytes
            else:
                return False

        if buf_cls is not bytes and buf_cls is not bytearray:
            return False
        if buf_cls is bytearray and len(plan.fields) != 1:
            return False

        if frames.known_type(buf_e.value) is not buf_cls:
            bver = _rt.type_version(buf_cls)
            if not bver:
                return False
            frames.guard_type(buf_e.value, buf_cls, bver, state)

        off_v = (
            graph.emit(ConstInt(value=0))
            if u_off_e is None else self._prep_int(u_off_e, state)
        )
        non_neg = u_off_e is None or (isinstance(off_v, ConstInt) and off_v.value >= 0)

        field_vals: list[Value] = []
        if buf_cls is bytes:
            eff_off = graph.emit(StructCheckOffset(
                size=plan.size,
                exact=exact,
                non_neg=non_neg,
                args=[buf_e.value, off_v],
                state=state,
            ))
            for f in plan.fields:
                field_vals.append(graph.emit(StructUnpackBytes(
                    offset=f.offset,
                    kind=f.kind,
                    big_endian=f.big_endian,
                    rep=_field_rep(f.kind),
                    args=[buf_e.value, eff_off],
                    state=state if f.kind in MEMBER_LOAD_LEAVES else None,
                )))
        else:
            f0 = plan.fields[0]
            field_vals.append(graph.emit(StructUnpackByteArray(
                total_size=plan.size,
                offset=f0.offset,
                kind=f0.kind,
                big_endian=f0.big_endian,
                exact=exact,
                non_neg=non_neg,
                rep=_field_rep(f0.kind),
                args=[buf_e.value, off_v],
                state=state,
            )))

        vt = graph.emit(VirtualTuple(args=field_vals))
        del st.stack[base_idx:]
        st.stack.append(Entry(vt, owned=False))
        rels = [e.value for e in window if e.owned and e.value.rep is Rep.REF]
        if rels:
            self._effects.release(instr, rels)
        return True

    def try_lower(self, instr: DecodedInstr, callee: Const, receiver: Value) -> bool:
        st = self._frames.state
        nargs = instr.oparg
        n_in = nargs + 2
        base_idx = len(st.stack) - n_in
        arg_entries = st.stack[base_idx + 2:] if nargs else []

        resolved = _resolve_struct_target(callee, receiver, arg_entries)
        if resolved is None:
            return False
        op_kind, fmt_obj, arg_start = resolved

        plan = parse_struct_format(fmt_obj)
        if plan is None:
            return False

        vals = arg_entries[arg_start:]
        state = self._frames.frame_state(instr)
        window = list(st.stack[base_idx:])

        if op_kind == 'pack':
            return self._emit_pack(instr, plan, vals, base_idx, window, state)
        if op_kind == 'pack_into':
            return self._emit_pack_into(instr, plan, vals, arg_start, base_idx, window, state)
        return self._emit_unpack(instr, plan, vals, arg_start, base_idx, window, state, exact=op_kind == 'unpack')
