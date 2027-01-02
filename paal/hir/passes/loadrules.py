"""Compiled per-`Op` read-forwarding and mutation/liveness rules for `ForwardLoads`."""
import ctypes as ct
import typing as ta

from ...utils import dataclasses as dc
from ..ir.graphs import Block
from ..ir.graphs import Graph
from ..ir.ops import MEMBER_BYTE_SIZES
from ..ir.ops import ArrayAppendInt
from ..ir.ops import ArrayPopInt
from ..ir.ops import BoxBool
from ..ir.ops import BoxFloat
from ..ir.ops import BoxInt
from ..ir.ops import BuildDict
from ..ir.ops import BuildEmptyDict
from ..ir.ops import BuildEmptySet
from ..ir.ops import BuildList
from ..ir.ops import BuildTuple
from ..ir.ops import ByteArrayExtend
from ..ir.ops import ByteArrayExtendZero
from ..ir.ops import CallC
from ..ir.ops import CallRecord
from ..ir.ops import Close
from ..ir.ops import Const
from ..ir.ops import ConstInt
from ..ir.ops import Contains
from ..ir.ops import ContainsDictInt
from ..ir.ops import DictGet
from ..ir.ops import DictItem
from ..ir.ops import DictPop
from ..ir.ops import Dup
from ..ir.ops import Generic
from ..ir.ops import GuardType
from ..ir.ops import Length
from ..ir.ops import ListAppend
from ..ir.ops import ListExtend
from ..ir.ops import LoadField
from ..ir.ops import LoadLocal
from ..ir.ops import LoadMember
from ..ir.ops import LoadTupleItem
from ..ir.ops import MaterializeLocal
from ..ir.ops import Op
from ..ir.ops import ReadGlobal
from ..ir.ops import Release
from ..ir.ops import SetAdd
from ..ir.ops import SetBinop
from ..ir.ops import SetDiscard
from ..ir.ops import SetFuncAttr
from ..ir.ops import SetIorSub
from ..ir.ops import StoreDictItem
from ..ir.ops import StoreField
from ..ir.ops import StoreListInt
from ..ir.ops import StoreLocal
from ..ir.ops import StoreMember
from ..ir.ops import SwapLocal
from ..ir.ops import TupleItem
from ..ir.ops import TypeOf
from ..ir.ops import UnboxFloat
from ..ir.ops import UnboxInt
from ..ir.ops import VirtualTupleIter
from ..ir.ops import VirtualZipIter
from ..ir.ops import is_raw_int_list_val
from ..ir.ops import viter_owned_ref_args
from ..ir.optraits import FRESH_OWNED_OPS
from ..ir.optraits import VIRTUAL_REF_ITER_OPS
from ..ir.reps import Rep
from ..ir.states import CalleeFrame
from ..ir.states import FrameState
from ..ir.states import StackEntry
from ..ir.values import Value
from ..lifting.tracking import type_in
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import define_matcher


##


IMMUTABLE_LEN_KINDS: frozenset[type] = frozenset({
    tuple,
    str,
    bytes,
    frozenset,
    frozendict,
    range,
})

# Value -> -1 (permanently alive / owned directly by SSA value) or local_index >= 0 (kept alive by localsplus[idx]).
AliveMap: ta.TypeAlias = dict[Value, int]
# (obj, offset, is_slot) -> (src_val, guaranteed_non_null, default_id)
FieldEntry: ta.TypeAlias = tuple[Value, bool, int]
FieldMap: ta.TypeAlias = dict[tuple[Value, int, bool], FieldEntry]
GlobalMap: ta.TypeAlias = dict[tuple[int, int, str], Value]
TupleItemMap: ta.TypeAlias = dict[tuple[Value, int], Value]
TypeOfMap: ta.TypeAlias = dict[Value, Value]
MutLenMap: ta.TypeAlias = dict[Value, Value]
ScalarFieldMap: ta.TypeAlias = dict[tuple[Value, int, bool], tuple[Rep, Value]]
DictKeySig: ta.TypeAlias = tuple[ta.Any, ...]
DictItemMap: ta.TypeAlias = dict[tuple[Value, DictKeySig], Value]
DictGetMap: ta.TypeAlias = dict[tuple[Value, DictKeySig, Value], Value]
DictContainsMap: ta.TypeAlias = dict[tuple[Value, DictKeySig], tuple[Value, bool]]
MemberMap: ta.TypeAlias = dict[tuple[Value, int, str], Value]


def strip_dup(v: Value) -> Value:
    while isinstance(v, Dup):
        v = v.args[0]
    return v


def is_always_alive(v: Value) -> bool:
    return isinstance(v, (Const, BoxBool))


def is_alive(v: Value, alive: AliveMap) -> bool:
    return is_always_alive(v) or v in alive


def kill_val(alive: AliveMap, v: Value) -> None:
    alive.pop(v, None)


def kill_local(alive: AliveMap, idx: int) -> None:
    dead = [v for v, slot in alive.items() if slot == idx]
    for v in dead:
        del alive[v]


def dict_key_sig(k: Value, key_type: type | None, *, strict: bool = False) -> DictKeySig | None:
    k = strip_dup(k)
    if isinstance(k, ConstInt):
        return ('const', int, k.value)
    if k.rep is Rep.INT:
        return ('val', k)
    if isinstance(k, Const):
        ktp = type(k.obj)
        if type_in(ktp, (str, int, bytes, bool)):
            return ('const', ktp, k.obj)
        if not strict or ktp is type(None) or ktp is type or ktp is sentinel:
            return ('const_id', id(k.obj))
        return None

    if (
            key_type is str or
            key_type is int or
            key_type is sentinel or
            type_in(k.type, (str, int, bytes, bool, sentinel))
    ):
        return ('val', k)
    return None


def clear_mutable_dict_maps(ditems: DictItemMap, dgets: DictGetMap, dcontains: DictContainsMap) -> None:
    for dk in [k for k, v in ditems.items() if not (isinstance(v, DictItem) and v.frozen)]:
        del ditems[dk]
    for dgk in [k for k, v in dgets.items() if not (isinstance(v, DictGet) and v.frozen)]:
        del dgets[dgk]
    dcontains.clear()


def _intersect_dict[K, V](maps: list[dict[K, V]]) -> dict[K, V]:
    first = maps[0]
    if len(maps) == 1:
        return dict(first)
    rest = maps[1:]
    return {k: v for k, v in first.items() if all(m.get(k) == v for m in rest)}


@dc.dataclass(slots=True)
class MutLoadState:
    alive: AliveMap = dc.field(default_factory=dict)
    fields: FieldMap = dc.field(default_factory=dict)
    globs: GlobalMap = dc.field(default_factory=dict)
    titems: TupleItemMap = dc.field(default_factory=dict)
    typeofs: TypeOfMap = dc.field(default_factory=dict)
    mlens: MutLenMap = dc.field(default_factory=dict)
    sfields: ScalarFieldMap = dc.field(default_factory=dict)
    ditems: DictItemMap = dc.field(default_factory=dict)
    dgets: DictGetMap = dc.field(default_factory=dict)
    dcontains: DictContainsMap = dc.field(default_factory=dict)
    members: MemberMap = dc.field(default_factory=dict)

    def clear(self) -> None:
        self.alive.clear()
        self.fields.clear()
        self.globs.clear()
        self.titems.clear()
        self.typeofs.clear()
        self.mlens.clear()
        self.sfields.clear()
        self.ditems.clear()
        self.dgets.clear()
        self.dcontains.clear()
        self.members.clear()

    def clear_mutable(self) -> None:
        self.fields.clear()
        self.sfields.clear()
        self.globs.clear()
        self.mlens.clear()
        self.members.clear()
        clear_mutable_dict_maps(self.ditems, self.dgets, self.dcontains)

    @classmethod
    def from_preds(cls, pstates: list[MutLoadState]) -> MutLoadState:
        return cls(
            alive=_intersect_dict([s.alive for s in pstates]),
            fields=_intersect_dict([s.fields for s in pstates]),
            globs=_intersect_dict([s.globs for s in pstates]),
            titems=_intersect_dict([s.titems for s in pstates]),
            typeofs=_intersect_dict([s.typeofs for s in pstates]),
            mlens=_intersect_dict([s.mlens for s in pstates]),
            sfields=_intersect_dict([s.sfields for s in pstates]),
            ditems=_intersect_dict([s.ditems for s in pstates]),
            dgets=_intersect_dict([s.dgets for s in pstates]),
            dcontains=_intersect_dict([s.dcontains for s in pstates]),
            members=_intersect_dict([s.members for s in pstates]),
        )


@dc.dataclass(slots=True)
class MutForwardCtx:
    graph: Graph = dc.field() | dc.field_options(repr_fn='short')
    order: list[Block] = dc.field() | dc.field_options(repr_fn='short')
    block: Block = dc.field() | dc.field_options(repr_fn='short')
    idx: int
    state: MutLoadState = dc.field() | dc.field_options(repr_fn='short')
    val_local: dict[Value, int] = dc.field() | dc.field_options(repr_fn='short')
    repl: dict[Value, Value] = dc.field() | dc.field_options(repr_fn='short')
    kept: list[Op] = dc.field() | dc.field_options(repr_fn='short')
    skip_ops: set[Op] = dc.field() | dc.field_options(repr_fn='short')
    changed: bool = False

    def emit_dup_forward(self, op: Op, src: Value, *, typ: type | None = None) -> None:
        dup = ta.cast(Op, self.graph.add(Dup(args=[src], type=typ or op.type or src.type)))
        self.kept.append(dup)
        self.repl[op] = dup
        self.state.alive[dup] = -1
        self.changed = True


##


def _replace_callee_unboxed(cf: CalleeFrame, target: Value, unboxed: Value) -> CalleeFrame:
    return CalleeFrame(
        cf.func,
        cf.instr,
        tuple(unboxed if v is target else v for v in cf.locals),
        tuple(
            StackEntry(unboxed, False, None, False) if e.value is target else e
            for e in cf.stack
        ),
        cf.resumed,
        cf.done,
        cf.window,
        cf.quiet,
        _replace_callee_unboxed(cf.parent, target, unboxed) if cf.parent is not None else None,
        cf.next_offset,
        cf.push_null,
        cf.ctor_inst,
        cf.discard_result,
    )


def _replace_state_unboxed(state: FrameState, target: Value, unboxed: Value) -> FrameState:
    return FrameState(
        state.instr,
        tuple(StackEntry(unboxed, False, None, False) if e.value is target else e for e in state.stack),
        state.pending,
        state.live,
        tuple(v for v in state.drops if v is not target),
        _replace_callee_unboxed(state.callee, target, unboxed) if state.callee is not None else None,
    )


def _state_has_ctor_inst(state: FrameState, v: Value) -> bool:
    cf = state.callee
    while cf is not None:
        if cf.ctor_inst is v:
            return True
        cf = cf.parent
    return False


def _find_scalar_unbox_kill(
        b: Block,
        idx: int,
        lf: LoadField,
        want_rep: Rep,
        order: list[Block],
) -> tuple[Op, Op, list[Op]] | None:
    """
    If `lf` (`LoadField`) is consumed solely by a matching `UnboxInt`/`UnboxFloat` + `Close`/`Release(quiet)` in the
    same block `b` (with no escaping uses elsewhere in the graph), return `(unbox_op, kill_op, state_ops)` so all
    three ops can be replaced by an already-live unboxed scalar value.
    """

    unbox_cls = UnboxInt if want_rep is Rep.INT else UnboxFloat if want_rep is Rep.FLOAT else None
    if unbox_cls is None:
        return None

    u_op: Op | None = None
    cl_op: Op | None = None
    i_cl = -1
    state_ops: list[Op] = []
    for j in range(idx + 1, len(b.ops)):
        op = b.ops[j]
        if any(a is lf for a in op.args):
            if u_op is None and isinstance(op, unbox_cls) and not getattr(op, 'maybe_null', False):
                u_op = op
            elif (
                    u_op is not None and
                    cl_op is None and
                    (
                        isinstance(op, Close) or
                        (
                            isinstance(op, Release) and
                            not op.observed and
                            len(op.args) == 1 and
                            (op.state is None or not any(sv is lf for sv in op.state.values()))
                        )
                    )
            ):
                cl_op = op
                i_cl = j
                break
            else:
                return None

        if op.state is not None and any(sv is lf for sv in op.state.values()):
            if (
                    isinstance(op, Generic) or
                    (isinstance(op, Release) and op.observed) or
                    _state_has_ctor_inst(op.state, lf) or
                    any(pv is lf for _, pv in op.state.pending) or
                    any(lv is lf for _, lv in op.state.live) or
                    any(e.value is lf and e.local is not None for e in op.state.stack)
            ):
                return None
            state_ops.append(op)

    if u_op is None or cl_op is None:
        return None

    span_ops = set(b.ops[idx:i_cl + 1])
    for ob in order:
        if any(v is lf for phi in ob.phis for v in phi.incoming):
            return None

        for op in ob.ops:
            if op in span_ops:
                continue
            if any(a is lf for a in op.args):
                return None
            if op.state is not None and any(sv is lf for sv in op.state.values()):
                return None

        if ob.term is not None and any(v is lf for v in ob.term.operands()):
            return None

    return u_op, cl_op, state_ops


##


# Read-forwarding rules: return True when the op was fully handled (forwarded or recorded & appended to kept),
# or False to fall through to general liveness/clobber handling.

_rb_read: RuleBuilder[MutForwardCtx, bool] = RuleBuilder(
    name='forward_loads_reads',
    infallible=True,
)


@_rb_read.on()
def _rd_load_field(ctx: MutForwardCtx, op: LoadField) -> bool:
    if op.landing is not None or op.cold_attr or op.keys_version:
        return False
    st = ctx.state
    fkey = (strip_dup(op.args[0]), op.offset, op.valid_offset == 0)
    if not op.has_default and (sfent := st.sfields.get(fkey)) is not None:
        s_rep, s_val = sfent
        while s_val in ctx.repl:
            s_val = ctx.repl[s_val]
        if (found := _find_scalar_unbox_kill(ctx.block, ctx.idx, op, s_rep, ctx.order)) is not None:
            u_op, cl_op, sops = found
            for sop in sops:
                if sop.state is not None:
                    sop.state = _replace_state_unboxed(sop.state, op, s_val)
            ctx.repl[u_op] = s_val
            ctx.skip_ops.add(u_op)
            ctx.skip_ops.add(cl_op)
            ctx.changed = True
            return True

    fent = st.fields.get(fkey)
    if fent is not None:
        src, non_null, def_id = fent
        if is_alive(src, st.alive) and (non_null or (op.has_default and id(op.default) == def_id)):
            ctx.emit_dup_forward(op, src)
            return True

    st.alive[op] = -1
    st.fields[fkey] = (op, not op.has_default, id(op.default) if op.has_default else 0)
    ctx.kept.append(op)
    return True


@_rb_read.on()
def _rd_load_member(ctx: MutForwardCtx, op: LoadMember) -> bool:
    st = ctx.state
    mkey = (strip_dup(op.args[0]), op.offset, op.kind)
    msrc = st.members.get(mkey)
    if msrc is not None:
        while msrc in ctx.repl:
            msrc = ctx.repl[msrc]
        ctx.repl[op] = msrc
        ctx.changed = True
        return True

    st.members[mkey] = op
    ctx.kept.append(op)
    return True


@_rb_read.on()
def _rd_read_global(ctx: MutForwardCtx, op: ReadGlobal) -> bool:
    st = ctx.state
    gkey = (id(op.globals), id(op.builtins), op.global_name)
    gsrc = st.globs.get(gkey)
    if gsrc is not None and is_alive(gsrc, st.alive):
        ctx.emit_dup_forward(op, gsrc)
        return True

    st.alive[op] = -1
    st.globs[gkey] = op
    ctx.kept.append(op)
    return True


@_rb_read.on()
def _rd_tuple_item(ctx: MutForwardCtx, op: LoadTupleItem | TupleItem) -> bool:
    st = ctx.state
    tkey = (strip_dup(op.args[0]), op.index)
    tsrc = st.titems.get(tkey)
    if tsrc is not None and is_alive(tsrc, st.alive):
        ctx.emit_dup_forward(op, tsrc)
        return True

    st.alive[op] = -1
    st.titems[tkey] = op
    ctx.kept.append(op)
    return True


@_rb_read.on()
def _rd_type_of(ctx: MutForwardCtx, op: TypeOf) -> bool:
    st = ctx.state
    obj = strip_dup(op.args[0])
    tsrc = st.typeofs.get(obj)
    if tsrc is not None and is_alive(tsrc, st.alive):
        ctx.emit_dup_forward(op, tsrc, typ=type)
        return True

    st.alive[op] = -1
    st.typeofs[obj] = op
    ctx.kept.append(op)
    return True


@_rb_read.on()
def _rd_length(ctx: MutForwardCtx, op: Length) -> bool:
    if type_in(op.kind, IMMUTABLE_LEN_KINDS):
        return False
    st = ctx.state
    obj = strip_dup(op.args[0])
    lsrc = st.mlens.get(obj)
    if lsrc is not None:
        ctx.repl[op] = lsrc
        ctx.changed = True
        return True

    st.mlens[obj] = op
    ctx.kept.append(op)
    return True


@_rb_read.on()
def _rd_dict_item(ctx: MutForwardCtx, op: DictItem) -> bool:
    ksig = dict_key_sig(op.args[1], op.key_type)
    if ksig is None:
        return False
    st = ctx.state
    dkey = (strip_dup(op.args[0]), ksig)
    dsrc = st.ditems.get(dkey)
    if dsrc is not None and is_alive(dsrc, st.alive):
        ctx.emit_dup_forward(op, dsrc)
        return True

    st.alive[op] = -1
    st.ditems[dkey] = op
    ctx.kept.append(op)
    return True


@_rb_read.on()
def _rd_dict_get(ctx: MutForwardCtx, op: DictGet) -> bool:
    ksig = dict_key_sig(op.args[1], op.key_type)
    if ksig is None:
        return False
    st = ctx.state
    d_v = strip_dup(op.args[0])
    dsrc = st.ditems.get((d_v, ksig))
    if dsrc is not None and is_alive(dsrc, st.alive):
        ctx.emit_dup_forward(op, dsrc)
        return True

    dgkey = (d_v, ksig, strip_dup(op.args[2]))
    dgsrc = st.dgets.get(dgkey)
    if dgsrc is not None and is_alive(dgsrc, st.alive):
        ctx.emit_dup_forward(op, dgsrc)
        return True

    st.alive[op] = -1
    st.dgets[dgkey] = op
    ctx.kept.append(op)
    return True


@_rb_read.on()
def _rd_dict_contains(ctx: MutForwardCtx, op: Contains | ContainsDictInt) -> bool:
    if isinstance(op, Contains):
        if op.kind is not dict:
            return False
        kt = op.key_type
    else:
        if op.frozen:
            return False
        kt = int

    ksig = dict_key_sig(op.args[0], kt)
    if ksig is None:
        return False
    st = ctx.state
    dkey = (strip_dup(op.args[1]), ksig)
    prev_c = st.dcontains.get(dkey)
    if prev_c is not None and prev_c[1] == op.negate:
        ctx.repl[op] = prev_c[0]
        ctx.changed = True
        return True

    st.dcontains[dkey] = (op, op.negate)
    ctx.kept.append(op)
    return True


_DEFAULT_MUT_READ_RULES: RuleSet[MutForwardCtx, bool] = _rb_read.build()


def default_mut_read_rules() -> RuleSet[MutForwardCtx, bool]:
    return _DEFAULT_MUT_READ_RULES


default_mut_read_matcher = define_matcher(
    default_mut_read_rules,
    module=__name__,
    pregen_module=f'{__package__}._matchers_loadreads',
)


##


# Non-clobbering mutation & liveness effect rules.

_rb_eff: RuleBuilder[MutForwardCtx, None] = RuleBuilder(
    name='forward_loads_effects',
    infallible=True,
)


@_rb_eff.on()
def _ef_store_member(ctx: MutForwardCtx, op: StoreMember) -> None:
    members = ctx.state.members
    st_lo = op.offset
    st_hi = st_lo + MEMBER_BYTE_SIZES[op.kind]
    dead_mkeys = [
        mk for mk in members
        if mk[1] < st_hi and st_lo < mk[1] + MEMBER_BYTE_SIZES[mk[2]]
    ]
    for mk in dead_mkeys:
        del members[mk]
    if op.kind != 'f32':
        members[(strip_dup(op.args[0]), st_lo, op.kind)] = op.args[1]


@_rb_eff.on()
def _ef_store_field(ctx: MutForwardCtx, op: StoreField) -> None:
    st = ctx.state
    # Invalidate any cached field at the same byte offset (may alias), then forward stored value.
    off = op.offset
    for k in [k for k in st.fields if k[1] == off]:
        del st.fields[k]
    for k in [k for k in st.sfields if k[1] == off]:
        del st.sfields[k]

    val = op.args[1]
    if op.owned:
        kill_val(st.alive, val)
    elif not is_alive(val, st.alive):
        if isinstance(val, LoadLocal):
            st.alive[val] = val.index
        elif type(val) in FRESH_OWNED_OPS:
            li_v = ctx.val_local.get(val, -1)
            if li_v >= -1:
                st.alive[val] = li_v

    fkey_st = (strip_dup(op.args[0]), off, op.slot)
    if is_alive(val, st.alive):
        st.fields[fkey_st] = (val, True, 0)
    if isinstance(val, BoxInt):
        st.sfields[fkey_st] = (Rep.INT, val.args[0])
    elif isinstance(val, BoxFloat):
        st.sfields[fkey_st] = (Rep.FLOAT, val.args[0])

    if op.rep is Rep.REF:
        st.alive[op] = -1


@_rb_eff.on()
def _ef_unbox(ctx: MutForwardCtx, op: UnboxInt | UnboxFloat) -> None:
    if getattr(op, 'maybe_null', False):
        return
    src_u = strip_dup(op.args[0])
    if isinstance(src_u, LoadField) and src_u.landing is None and not src_u.has_default:
        ufkey = (strip_dup(src_u.args[0]), src_u.offset, src_u.valid_offset == 0)
        cur_f = ctx.state.fields.get(ufkey)
        if cur_f is not None and cur_f[0] is src_u and op.rep is not None:
            ctx.state.sfields[ufkey] = (op.rep, op)


@_rb_eff.on()
def _ef_close(ctx: MutForwardCtx, op: Close) -> None:
    kill_val(ctx.state.alive, op.args[0])


@_rb_eff.on()
def _ef_release(ctx: MutForwardCtx, op: Release) -> None:
    alive = ctx.state.alive
    for a in op.args:
        kill_val(alive, a)


def _ef_virtual_ref_iter(ctx: MutForwardCtx, op: Op) -> None:
    if not is_raw_int_list_val(op.args[0]):
        kill_val(ctx.state.alive, op.args[0])


_rb_eff.dispatch(tuple(sorted(VIRTUAL_REF_ITER_OPS, key=lambda c: c.__name__)), _ef_virtual_ref_iter)


@_rb_eff.on()
def _ef_virtual_tuple_iter(ctx: MutForwardCtx, op: VirtualTupleIter | VirtualZipIter) -> None:
    alive = ctx.state.alive
    for a in viter_owned_ref_args(op):
        kill_val(alive, a)


@_rb_eff.on()
def _ef_store_local(ctx: MutForwardCtx, op: StoreLocal) -> None:
    alive = ctx.state.alive
    kill_local(alive, op.index)
    val = op.args[0]
    if not is_always_alive(val):
        alive[val] = op.index


@_rb_eff.on()
def _ef_swap_local(ctx: MutForwardCtx, op: SwapLocal) -> None:
    alive = ctx.state.alive
    kill_local(alive, op.index)
    val = op.args[0]
    if not is_always_alive(val):
        alive[val] = op.index
    alive[op] = -1


@_rb_eff.on()
def _ef_load_local(ctx: MutForwardCtx, op: LoadLocal) -> None:
    ctx.state.alive[op] = op.index


@_rb_eff.on()
def _ef_materialize_local(ctx: MutForwardCtx, op: MaterializeLocal) -> None:
    alive = ctx.state.alive
    kill_local(alive, op.index)
    alive[op] = op.index


@_rb_eff.on()
def _ef_build_composite(ctx: MutForwardCtx, op: BuildTuple | BuildList | BuildDict) -> None:
    st = ctx.state
    for a, is_own in zip(op.args, op.owned):
        if is_own:
            kill_val(st.alive, a)

    st.alive[op] = -1
    if isinstance(op, BuildTuple):
        for idx, a in enumerate(op.args):
            if is_alive(a, st.alive):
                st.titems[(op, idx)] = a
    elif isinstance(op, BuildList):
        ci = ta.cast(Op, ctx.graph.add(ConstInt(value=len(op.args))))
        ctx.kept.append(ci)
        st.mlens[op] = ci


@_rb_eff.on()
def _ef_call_record(ctx: MutForwardCtx, op: CallRecord) -> None:
    if not op.pure:
        return
    st = ctx.state
    st.alive[op] = -1
    ctor = op.ctor
    if ctor.kind == 'tuple':
        for idx in range(ctor.nfields):
            if 2 + idx < len(op.args):
                a = op.args[2 + idx]
                if is_alive(a, st.alive):
                    st.titems[(op, idx)] = a
    elif ctor.kind == 'dataclass' and ctor.stores_addr:
        base_addr = ctor.stores_addr
        for idx in range(ctor.nfields):
            e = ct.c_int64.from_address(base_addr + idx * 16).value
            if not (e & 2):
                arg_idx = ct.c_int64.from_address(base_addr + idx * 16 + 8).value
                if 2 + arg_idx < len(op.args):
                    a = op.args[2 + arg_idx]
                    if is_alive(a, st.alive):
                        st.fields[(op, e >> 2, bool(e & 1))] = (a, True, 0)


@_rb_eff.on()
def _ef_build_empty(ctx: MutForwardCtx, op: BuildEmptyDict | BuildEmptySet) -> None:
    ctx.state.alive[op] = -1
    ci = ta.cast(Op, ctx.graph.add(ConstInt(value=0)))
    ctx.kept.append(ci)
    ctx.state.mlens[op] = ci


@_rb_eff.on()
def _ef_list_append(ctx: MutForwardCtx, op: ListAppend) -> None:
    if op.owned:
        kill_val(ctx.state.alive, op.args[1])
    ctx.state.mlens.clear()


@_rb_eff.on()
def _ef_set_func_attr(ctx: MutForwardCtx, op: SetFuncAttr) -> None:
    if op.owned:
        kill_val(ctx.state.alive, op.args[1])


@_rb_eff.on()
def _ef_clear_mlens(
        ctx: MutForwardCtx,
        op: ListExtend | ByteArrayExtend | ByteArrayExtendZero | SetAdd | SetDiscard | ArrayAppendInt | ArrayPopInt,
) -> None:
    ctx.state.mlens.clear()


@_rb_eff.on()
def _ef_set_binop(ctx: MutForwardCtx, op: SetBinop) -> None:
    if op.op.startswith('i'):
        ctx.state.mlens.clear()
    ctx.state.alive[op] = -1


@_rb_eff.on()
def _ef_set_ior_sub(ctx: MutForwardCtx, op: SetIorSub) -> None:
    ctx.state.mlens.clear()
    ctx.state.alive[op] = -1


@_rb_eff.on()
def _ef_store_list_int(ctx: MutForwardCtx, op: StoreListInt) -> None:
    if op.owned:
        kill_val(ctx.state.alive, op.args[2])
    ctx.state.alive[op] = -1


@_rb_eff.on()
def _ef_store_dict_item(ctx: MutForwardCtx, op: StoreDictItem) -> None:
    st = ctx.state
    if op.owned:
        kill_val(st.alive, op.args[2])
    st.mlens.clear()
    st.globs.clear()
    clear_mutable_dict_maps(st.ditems, st.dgets, st.dcontains)
    ksig_s = dict_key_sig(op.args[1], op.key_type)
    if ksig_s is not None and is_alive(op.args[2], st.alive):
        st.ditems[(strip_dup(op.args[0]), ksig_s)] = op.args[2]
    st.alive[op] = -1


@_rb_eff.on()
def _ef_dict_pop(ctx: MutForwardCtx, op: DictPop) -> None:
    st = ctx.state
    st.mlens.clear()
    st.globs.clear()
    clear_mutable_dict_maps(st.ditems, st.dgets, st.dcontains)
    st.alive[op] = -1


@_rb_eff.on()
def _ef_call_c(ctx: MutForwardCtx, op: CallC) -> None:
    # Pure C calls (e.g. list.pop, StringIO.write) may mutate container lengths/dicts/members.
    st = ctx.state
    st.mlens.clear()
    st.globs.clear()
    clear_mutable_dict_maps(st.ditems, st.dgets, st.dcontains)
    st.members.clear()
    if op.rep is Rep.REF:
        st.alive[op] = -1


@_rb_eff.on()
def _ef_guard_type(ctx: MutForwardCtx, op: GuardType) -> None:
    # GuardType pins exact class; leave TypeOf lookup to const-folding/lifter.
    pass


_DEFAULT_MUT_EFFECT_RULES: RuleSet[MutForwardCtx, None] = _rb_eff.build()


def default_mut_effect_rules() -> RuleSet[MutForwardCtx, None]:
    return _DEFAULT_MUT_EFFECT_RULES


default_mut_effect_matcher = define_matcher(
    default_mut_effect_rules,
    module=__name__,
    pregen_module=f'{__package__}._matchers_loadeffects',
)
