"""Compiled keyed lowering rules for `CallBuiltin` (frameless and framed paths)."""

from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import CallBuiltin
from ..ir.states import FrameState
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import define_matcher
from .assets import RuntimeAssets
from .callframeless import CallDispatchHelper
from .callouts import CallOutCoordinator
from .guardsink import GuardDeoptSink
from .mirstate import MirEmitter


##


_OBJ = object_layout()

# `len(x)` of exactly one of these: its length is a field of it, as the type's own sq_length / mp_length reads it.
_SIZED: tuple[tuple[int, int], ...] = (
    (_OBJ.list_type_addr, _OBJ.var_size_offset),
    (_OBJ.tuple_type_addr, _OBJ.var_size_offset),
    (_OBJ.unicode_type_addr, _OBJ.unicode_length_offset),
    (_OBJ.dict_type_addr, _OBJ.dict_used_offset),
    (_OBJ.bytes_type_addr, _OBJ.var_size_offset),
    (_OBJ.bytearray_type_addr, _OBJ.var_size_offset),
)

_CONTAINER_HELPERS: frozendict[str, str] = frozendict({
    'list1': 'll_builtin_list',
    'tuple1': 'll_builtin_tuple',
    'set1': 'll_builtin_set',
})

_FL_CONTAINER_HELPERS: frozendict[str, str] = frozendict({
    'list1': 'll_builtin_list_frameless',
    'tuple1': 'll_builtin_tuple_frameless',
    'set1': 'll_builtin_set_frameless',
})

# `(key_arg_idx, rev_arg_idx)` into `op.args` (`-1` means omitted -> `MirConst(0)`).
_LIST_SORT_ARGS: frozendict[str, tuple[int, int]] = frozendict({
    'list_sort': (-1, -1),
    'list_sort_key': (2, -1),
    'list_sort_rev': (-1, 2),
    'list_sort_kr': (2, 3),
    'list_sort_rk': (3, 2),
})

_SORTED_ARGS: frozendict[str, tuple[int, int]] = frozendict({
    'sorted1': (-1, -1),
    'sorted_key': (3, -1),
    'sorted_rev': (-1, 3),
    'sorted_kr': (3, 4),
    'sorted_rk': (4, 3),
})


def _type_of(mir: MirEmitter, obj: MirValue) -> MirValue:
    return mir.b.load(mir.b.add(obj, _OBJ.ob_type_offset), ty=Ty.L)


##
# Frameless `CallBuiltin` lowering rules


class FramelessBuiltinCtx:
    __slots__ = ('mir', 'assets', 'guards', 'callouts', 'state')

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            guards: GuardDeoptSink,
            callouts: CallOutCoordinator,
            state: FrameState,
    ) -> None:
        self.mir = mir
        self.assets = assets
        self.guards = guards
        self.callouts = callouts
        self.state = state


def _fl_object_init(ctx: FramelessBuiltinCtx, op: CallBuiltin) -> MirValue:
    return ctx.assets.const(None)


def _fl_list_clear(ctx: FramelessBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    b = mir.b
    rc_clr = check.not_none(b.call(
        ctx.assets.helper('ll_list_clear_nofin'),
        [(Ty.L, mir.obj(op.args[1])), (Ty.L, mir.tstate), (Ty.L, mir.tid)],
        ty=Ty.W,
    ))
    clr_ok = mir.cont()
    b.jnz(b.cmp('ceqw', rc_clr, 0, ty=Ty.W), clr_ok, ctx.guards.leave(ctx.state))
    b.block(clr_ok)
    return ctx.assets.const(None)


def _fl_weakref_call(ctx: FramelessBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    b = mir.b
    return b.sr_steal(check.not_none(
        b.call(ctx.assets.helper('ll_weakref_call'), [(Ty.L, mir.obj(op.args[0]))], ty=Ty.L),
    ))


def _fl_all_any(ctx: FramelessBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    b = mir.b
    truth_fl = check.not_none(b.call(
        ctx.assets.helper('ll_builtin_all' if op.kind == 'all' else 'll_builtin_any'),
        [(Ty.L, mir.tstate), (Ty.L, mir.obj(op.args[2]))],
        ty=Ty.W,
    ))
    ok_aa, err_aa = mir.cont(), mir.cont(cold=True)
    b.jnz(b.cmp('csltw', truth_fl, 0, ty=Ty.W), err_aa, ok_aa)
    b.block(err_aa, cold=True)
    ctx.callouts.emit_frameless_throw(op.instr, ctx.state)
    b.block(ok_aa)
    return mir.bool_ref(truth_fl)


def _fl_bool1(ctx: FramelessBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    b = mir.b
    truth_b = check.not_none(b.call(ctx.assets.helper('ll_to_bool_frameless'), [(Ty.L, mir.obj(op.args[2]))], ty=Ty.W))
    ok_b = mir.cont()
    b.jnz(b.cmp('csltw', truth_b, 0, ty=Ty.W), ctx.guards.leave(ctx.state), ok_b)
    b.block(ok_b)
    return mir.bool_ref(truth_b)


def _fl_seq1(ctx: FramelessBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    b = mir.b
    h_fl = _FL_CONTAINER_HELPERS[op.kind]
    built_fl = check.not_none(b.call(
        ctx.assets.helper(h_fl),
        [(Ty.L, mir.tstate), (Ty.L, mir.obj(op.args[2]))],
        ty=Ty.L,
    ))
    no_bail, ok_c, err_c = mir.cont(), mir.cont(), mir.cont(cold=True)
    b.jnz(b.cmp('ceql', built_fl, 1, ty=Ty.W), ctx.guards.leave(ctx.state), no_bail)
    b.block(no_bail)
    b.jnz_nonnull(built_fl, ok_c, err_c)
    b.block(err_c, cold=True)
    ctx.callouts.emit_frameless_throw(op.instr, ctx.state)
    b.block(ok_c)
    return b.sr_steal(built_fl)


def _fl_len(ctx: FramelessBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    b = mir.b
    arg = mir.obj(op.args[2])
    tp = _type_of(mir, arg)
    counted = mir.cont()
    miss_len = ctx.guards.leave(ctx.state)
    for idx_s, (type_addr, offset) in enumerate(_SIZED):
        hit = mir.cont()
        other = miss_len if idx_s == len(_SIZED) - 1 else mir.cont()
        b.jnz(b.cmp('ceql', tp, type_addr, ty=Ty.W), hit, other)
        b.block(hit)
        b.store(b.load(b.add(arg, offset), ty=Ty.L, atomic='relaxed'), mir.scratch, ty=Ty.L)
        b.jmp(counted)
        if other is not miss_len:
            b.block(other)

    b.block(counted)
    boxed = check.not_none(b.call(
        ctx.assets.helper('PyLong_FromSsize_t'),
        [(Ty.L, b.load(mir.scratch, ty=Ty.L))],
        ty=Ty.L,
    ))
    made_len, err_len = mir.cont(), mir.cont(cold=True)
    b.jnz_nonnull(boxed, made_len, err_len)
    b.block(err_len, cold=True)
    ctx.callouts.emit_frameless_throw(op.instr, ctx.state)
    b.block(made_len)
    return b.sr_steal(boxed)


def _fl_default(ctx: FramelessBuiltinCtx, op: CallBuiltin) -> MirValue:
    raise ValueError(f'unsupported frameless CallBuiltin kind: {op.kind!r}')


def _frameless_builtin_rules() -> RuleSet[FramelessBuiltinCtx, MirValue]:
    rb: RuleBuilder[FramelessBuiltinCtx, MirValue] = RuleBuilder(
        name='lower_call_builtin_frameless',
        dispatch_by='kind',
        infallible=True,
    )
    rb.dispatch_key('object_init', _fl_object_init)
    rb.dispatch_key('list_clear', _fl_list_clear)
    rb.dispatch_key('weakref_call', _fl_weakref_call)
    rb.dispatch_keys(('all', 'any'), _fl_all_any)
    rb.dispatch_key('bool1', _fl_bool1)
    rb.dispatch_keys(('list1', 'tuple1', 'set1'), _fl_seq1)
    rb.dispatch_key('len', _fl_len)
    rb.on_default()(_fl_default)
    return rb.build()


default_frameless_builtin_matcher = define_matcher(
    _frameless_builtin_rules,
    module=__name__,
    pregen_module=f'{__package__}._matchers_builtinlowerfl',
)


##
# Framed `CallBuiltin` lowering rules


class FramedBuiltinCtx:
    __slots__ = ('mir', 'assets', 'dispatch', 'callee', 'error')

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            dispatch: CallDispatchHelper,
            callee: MirValue,
            error: str,
    ) -> None:
        self.mir = mir
        self.assets = assets
        self.dispatch = dispatch
        self.callee = callee
        self.error = error


def _fr_len(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    assets = ctx.assets
    b = mir.b
    arg = mir.obj(op.args[2])
    tp = _type_of(mir, arg)
    counted = mir.cont()
    for type_addr, offset in _SIZED:
        hit, other = mir.cont(), mir.cont()
        b.jnz(b.cmp('ceql', tp, type_addr, ty=Ty.W), hit, other)
        b.block(hit)
        b.store(b.load(b.add(arg, offset), ty=Ty.L, atomic='relaxed'), mir.scratch, ty=Ty.L)
        b.jmp(counted)
        b.block(other)

    # Anything else: its own length, which may run a `__len__`.
    size = check.not_none(b.call(assets.helper('PyObject_Size'), [(Ty.L, arg)], ty=Ty.L))
    sized = mir.cont()
    b.jnz(b.cmp('csltl', size, 0, ty=Ty.W), ctx.error, sized)
    b.block(sized)
    b.store(size, mir.scratch, ty=Ty.L)
    b.jmp(counted)
    b.block(counted)
    boxed = check.not_none(b.call(
        assets.helper('PyLong_FromSsize_t'),
        [(Ty.L, b.load(mir.scratch, ty=Ty.L))],
        ty=Ty.L,
    ))
    made = mir.cont()
    b.jnz_nonnull(boxed, made, ctx.error)
    b.block(made)
    return b.sr_steal(boxed)


def _fr_bool1(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    b = mir.b
    truth = check.not_none(b.call(ctx.assets.helper('PyObject_IsTrue'), [(Ty.L, mir.obj(op.args[2]))], ty=Ty.W))
    decided = mir.cont()
    b.jnz(b.cmp('csltw', truth, 0, ty=Ty.W), ctx.error, decided)
    b.block(decided)
    return mir.bool_ref(truth)


def _fr_weakref_new(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    b = mir.b
    made_ref = check.not_none(b.call(
        ctx.assets.helper('PyWeakref_NewRef'),
        [(Ty.L, mir.obj(op.args[2])), (Ty.L, MirConst(0))],
        ty=Ty.L,
    ))
    got = mir.cont()
    b.jnz_nonnull(made_ref, got, ctx.error)
    b.block(got)
    return b.sr_steal(made_ref)


def _fr_weakref_call(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    b = ctx.mir.b
    return b.sr_steal(check.not_none(b.call(ctx.assets.helper('ll_weakref_call'), [(Ty.L, ctx.callee)], ty=Ty.L)))


def _fr_all_any(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    b = mir.b
    truth_aa = check.not_none(b.call(
        ctx.assets.helper('ll_builtin_all' if op.kind == 'all' else 'll_builtin_any'),
        [(Ty.L, mir.tstate), (Ty.L, mir.obj(op.args[2]))],
        ty=Ty.W,
    ))
    decided_aa = mir.cont()
    b.jnz(b.cmp('csltw', truth_aa, 0, ty=Ty.W), ctx.error, decided_aa)
    b.block(decided_aa)
    return mir.bool_ref(truth_aa)


def _fr_sum(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    b = mir.b
    start_v: MirValue = mir.obj(op.args[3]) if op.kind == 'sum2' else MirConst(0)
    summed = check.not_none(b.call(
        ctx.assets.helper('ll_builtin_sum'),
        [(Ty.L, mir.tstate), (Ty.L, mir.obj(op.args[2])), (Ty.L, start_v)],
        ty=Ty.L,
    ))
    got_s = mir.cont()
    b.jnz_nonnull(summed, got_s, ctx.error)
    b.block(got_s)
    return b.sr_steal(summed)


def _fr_container1(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    b = mir.b
    built = check.not_none(b.call(
        ctx.assets.helper(_CONTAINER_HELPERS[op.kind]),
        [(Ty.L, mir.tstate), (Ty.L, mir.obj(op.args[2]))],
        ty=Ty.L,
    ))
    got_c = mir.cont()
    b.jnz_nonnull(built, got_c, ctx.error)
    b.block(got_c)
    return b.sr_steal(built)


def _fr_minmax(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    b = mir.b
    h_mm = 'll_builtin_max' if op.kind.startswith('max') else 'll_builtin_min'
    key_v: MirValue = mir.obj(op.args[3]) if op.kind.endswith('_key') else MirConst(0)
    best = check.not_none(b.call(
        ctx.assets.helper(h_mm),
        [(Ty.L, mir.tstate), (Ty.L, mir.obj(op.args[2])), (Ty.L, key_v)],
        ty=Ty.L,
    ))
    got_mm = mir.cont()
    b.jnz_nonnull(best, got_mm, ctx.error)
    b.block(got_mm)
    return b.sr_steal(best)


def _fr_list_sort(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    b = mir.b
    key_i, rev_i = _LIST_SORT_ARGS[op.kind]
    ls_key: MirValue = mir.obj(op.args[key_i]) if key_i >= 0 else MirConst(0)
    ls_rev: MirValue = mir.obj(op.args[rev_i]) if rev_i >= 0 else MirConst(0)
    rc_sort = check.not_none(b.call(
        ctx.assets.helper('ll_builtin_list_sort'),
        [(Ty.L, mir.tstate), (Ty.L, mir.obj(op.args[1])), (Ty.L, ls_key), (Ty.L, ls_rev)],
        ty=Ty.W,
    ))
    sorted_ok = mir.cont()
    b.jnz(b.cmp('csltw', rc_sort, 0, ty=Ty.W), ctx.error, sorted_ok)
    b.block(sorted_ok)
    return ctx.assets.const(None)


def _fr_list_clear(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    b = mir.b
    rc_clr_f = check.not_none(b.call(
        ctx.assets.helper('ll_list_clear'),
        [(Ty.L, mir.obj(op.args[1])), (Ty.L, mir.tstate), (Ty.L, mir.tid)],
        ty=Ty.W,
    ))
    clr_ok_f = mir.cont()
    b.jnz(b.cmp('csltw', rc_clr_f, 0, ty=Ty.W), ctx.error, clr_ok_f)
    b.block(clr_ok_f)
    return ctx.assets.const(None)


def _fr_sorted(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    b = mir.b
    key_i, rev_i = _SORTED_ARGS[op.kind]
    sd_key: MirValue = mir.obj(op.args[key_i]) if key_i >= 0 else MirConst(0)
    sd_rev: MirValue = mir.obj(op.args[rev_i]) if rev_i >= 0 else MirConst(0)
    sd_res = check.not_none(b.call(
        ctx.assets.helper('ll_builtin_sorted'),
        [(Ty.L, mir.tstate), (Ty.L, mir.obj(op.args[2])), (Ty.L, sd_key), (Ty.L, sd_rev)],
        ty=Ty.L,
    ))
    got_sd = mir.cont()
    b.jnz_nonnull(sd_res, got_sd, ctx.error)
    b.block(got_sd)
    return b.sr_steal(sd_res)


def _fr_next(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    mir = ctx.mir
    assets = ctx.assets
    b = mir.b
    if op.kind == 'next1' and op.landing is not None:
        rc = check.not_none(b.call(
            assets.helper('ll_builtin_next1_val'),
            [(Ty.L, mir.tstate), (Ty.L, mir.obj(op.args[2])), (Ty.L, mir.scratch)],
            ty=Ty.W,
        ))
        return ctx.dispatch.emit_stop_iter_landing(op, check.not_none(op.state), mir.scratch, rc, ctx.error)

    if op.kind == 'next1':
        nxt = check.not_none(b.call(
            assets.helper('ll_builtin_next1'),
            [(Ty.L, mir.tstate), (Ty.L, mir.obj(op.args[2]))],
            ty=Ty.L,
        ))
    else:
        nxt = check.not_none(b.call(
            assets.helper('ll_builtin_next2'),
            [(Ty.L, mir.tstate), (Ty.L, mir.obj(op.args[2])), (Ty.L, mir.obj(op.args[3]))],
            ty=Ty.L,
        ))
    got_n = mir.cont()
    b.jnz_nonnull(nxt, got_n, ctx.error)
    b.block(got_n)
    return b.sr_steal(nxt)


def _fr_object_init(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    return ctx.assets.const(None)


def _fr_default(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    raise ValueError(f'unknown CallBuiltin kind: {op.kind!r}')


def _framed_builtin_rules() -> RuleSet[FramedBuiltinCtx, MirValue]:
    rb: RuleBuilder[FramedBuiltinCtx, MirValue] = RuleBuilder(
        name='lower_call_builtin_framed',
        dispatch_by='kind',
        infallible=True,
    )
    rb.dispatch_key('len', _fr_len)
    rb.dispatch_key('bool1', _fr_bool1)
    rb.dispatch_key('weakref_new', _fr_weakref_new)
    rb.dispatch_key('weakref_call', _fr_weakref_call)
    rb.dispatch_keys(('all', 'any'), _fr_all_any)
    rb.dispatch_keys(('sum1', 'sum2'), _fr_sum)
    rb.dispatch_keys(('list1', 'tuple1', 'set1'), _fr_container1)
    rb.dispatch_keys(('min1', 'max1', 'min_key', 'max_key'), _fr_minmax)
    rb.dispatch_keys(tuple(_LIST_SORT_ARGS), _fr_list_sort)
    rb.dispatch_key('list_clear', _fr_list_clear)
    rb.dispatch_keys(tuple(_SORTED_ARGS), _fr_sorted)
    rb.dispatch_keys(('next1', 'next2'), _fr_next)
    rb.dispatch_key('object_init', _fr_object_init)
    rb.on_default()(_fr_default)
    return rb.build()


default_framed_builtin_matcher = define_matcher(
    _framed_builtin_rules,
    module=__name__,
    pregen_module=f'{__package__}._matchers_builtinlower',
)
