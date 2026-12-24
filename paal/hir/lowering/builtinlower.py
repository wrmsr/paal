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
from .callframeless import emit_stop_iter_landing
from .rules import Emitter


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


def _type_of(e: Emitter, obj: MirValue) -> MirValue:
    return e.b.load(e.b.add(obj, _OBJ.ob_type_offset), ty=Ty.L)


##
# Frameless `CallBuiltin` lowering rules


class FramelessBuiltinCtx:
    __slots__ = ('e', 'state')

    def __init__(self, e: Emitter, state: FrameState) -> None:
        self.e = e
        self.state = state


def _fl_object_init(ctx: FramelessBuiltinCtx, op: CallBuiltin) -> MirValue:
    return ctx.e.const(None)


def _fl_list_clear(ctx: FramelessBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    rc_clr = check.not_none(b.call(
        e.helper('ll_list_clear_nofin'),
        [(Ty.L, e.obj(op.args[1])), (Ty.L, e.tstate), (Ty.L, e.tid)],
        ty=Ty.W,
    ))
    clr_ok = e.cont()
    b.jnz(b.cmp('ceqw', rc_clr, 0, ty=Ty.W), clr_ok, e.leave(ctx.state))
    b.block(clr_ok)
    return e.const(None)


def _fl_weakref_call(ctx: FramelessBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    return b.sr_steal(check.not_none(
        b.call(e.helper('ll_weakref_call'), [(Ty.L, e.obj(op.args[0]))], ty=Ty.L),
    ))


def _fl_all_any(ctx: FramelessBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    truth_fl = check.not_none(b.call(
        e.helper('ll_builtin_all' if op.kind == 'all' else 'll_builtin_any'),
        [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2]))],
        ty=Ty.W,
    ))
    ok_aa, err_aa = e.cont(), e.cont(cold=True)
    b.jnz(b.cmp('csltw', truth_fl, 0, ty=Ty.W), err_aa, ok_aa)
    b.block(err_aa, cold=True)
    e.emit_frameless_throw(op.instr, ctx.state)
    b.block(ok_aa)
    return e.bool_ref(truth_fl)


def _fl_bool1(ctx: FramelessBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    truth_b = check.not_none(b.call(e.helper('ll_to_bool_frameless'), [(Ty.L, e.obj(op.args[2]))], ty=Ty.W))
    ok_b = e.cont()
    b.jnz(b.cmp('csltw', truth_b, 0, ty=Ty.W), e.leave(ctx.state), ok_b)
    b.block(ok_b)
    return e.bool_ref(truth_b)


def _fl_seq1(ctx: FramelessBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    h_fl = _FL_CONTAINER_HELPERS[op.kind]
    built_fl = check.not_none(b.call(
        e.helper(h_fl),
        [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2]))],
        ty=Ty.L,
    ))
    no_bail, ok_c, err_c = e.cont(), e.cont(), e.cont(cold=True)
    b.jnz(b.cmp('ceql', built_fl, 1, ty=Ty.W), e.leave(ctx.state), no_bail)
    b.block(no_bail)
    b.jnz_nonnull(built_fl, ok_c, err_c)
    b.block(err_c, cold=True)
    e.emit_frameless_throw(op.instr, ctx.state)
    b.block(ok_c)
    return b.sr_steal(built_fl)


def _fl_len(ctx: FramelessBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    arg = e.obj(op.args[2])
    tp = _type_of(e, arg)
    counted = e.cont()
    miss_len = e.leave(ctx.state)
    for idx_s, (type_addr, offset) in enumerate(_SIZED):
        hit = e.cont()
        other = miss_len if idx_s == len(_SIZED) - 1 else e.cont()
        b.jnz(b.cmp('ceql', tp, type_addr, ty=Ty.W), hit, other)
        b.block(hit)
        b.store(b.load(b.add(arg, offset), ty=Ty.L, atomic='relaxed'), e.scratch, ty=Ty.L)
        b.jmp(counted)
        if other is not miss_len:
            b.block(other)

    b.block(counted)
    boxed = check.not_none(b.call(
        e.helper('PyLong_FromSsize_t'),
        [(Ty.L, b.load(e.scratch, ty=Ty.L))],
        ty=Ty.L,
    ))
    made_len, err_len = e.cont(), e.cont(cold=True)
    b.jnz_nonnull(boxed, made_len, err_len)
    b.block(err_len, cold=True)
    e.emit_frameless_throw(op.instr, ctx.state)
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
    aot_module=f'{__package__}._matchers_builtinlowerfl',
)


##
# Framed `CallBuiltin` lowering rules


class FramedBuiltinCtx:
    __slots__ = ('e', 'callee', 'error')

    def __init__(self, e: Emitter, callee: MirValue, error: str) -> None:
        self.e = e
        self.callee = callee
        self.error = error


def _fr_len(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    arg = e.obj(op.args[2])
    tp = _type_of(e, arg)
    counted = e.cont()
    for type_addr, offset in _SIZED:
        hit, other = e.cont(), e.cont()
        b.jnz(b.cmp('ceql', tp, type_addr, ty=Ty.W), hit, other)
        b.block(hit)
        b.store(b.load(b.add(arg, offset), ty=Ty.L, atomic='relaxed'), e.scratch, ty=Ty.L)
        b.jmp(counted)
        b.block(other)

    # Anything else: its own length, which may run a `__len__`.
    size = check.not_none(b.call(e.helper('PyObject_Size'), [(Ty.L, arg)], ty=Ty.L))
    sized = e.cont()
    b.jnz(b.cmp('csltl', size, 0, ty=Ty.W), ctx.error, sized)
    b.block(sized)
    b.store(size, e.scratch, ty=Ty.L)
    b.jmp(counted)
    b.block(counted)
    boxed = check.not_none(b.call(
        e.helper('PyLong_FromSsize_t'),
        [(Ty.L, b.load(e.scratch, ty=Ty.L))],
        ty=Ty.L,
    ))
    made = e.cont()
    b.jnz_nonnull(boxed, made, ctx.error)
    b.block(made)
    return b.sr_steal(boxed)


def _fr_bool1(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    truth = check.not_none(b.call(e.helper('PyObject_IsTrue'), [(Ty.L, e.obj(op.args[2]))], ty=Ty.W))
    decided = e.cont()
    b.jnz(b.cmp('csltw', truth, 0, ty=Ty.W), ctx.error, decided)
    b.block(decided)
    return e.bool_ref(truth)


def _fr_weakref_new(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    made_ref = check.not_none(b.call(
        e.helper('PyWeakref_NewRef'),
        [(Ty.L, e.obj(op.args[2])), (Ty.L, MirConst(0))],
        ty=Ty.L,
    ))
    got = e.cont()
    b.jnz_nonnull(made_ref, got, ctx.error)
    b.block(got)
    return b.sr_steal(made_ref)


def _fr_weakref_call(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    return b.sr_steal(check.not_none(b.call(e.helper('ll_weakref_call'), [(Ty.L, ctx.callee)], ty=Ty.L)))


def _fr_all_any(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    truth_aa = check.not_none(b.call(
        e.helper('ll_builtin_all' if op.kind == 'all' else 'll_builtin_any'),
        [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2]))],
        ty=Ty.W,
    ))
    decided_aa = e.cont()
    b.jnz(b.cmp('csltw', truth_aa, 0, ty=Ty.W), ctx.error, decided_aa)
    b.block(decided_aa)
    return e.bool_ref(truth_aa)


def _fr_sum(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    start_v: MirValue = e.obj(op.args[3]) if op.kind == 'sum2' else MirConst(0)
    summed = check.not_none(b.call(
        e.helper('ll_builtin_sum'),
        [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2])), (Ty.L, start_v)],
        ty=Ty.L,
    ))
    got_s = e.cont()
    b.jnz_nonnull(summed, got_s, ctx.error)
    b.block(got_s)
    return b.sr_steal(summed)


def _fr_container1(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    built = check.not_none(b.call(
        e.helper(_CONTAINER_HELPERS[op.kind]),
        [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2]))],
        ty=Ty.L,
    ))
    got_c = e.cont()
    b.jnz_nonnull(built, got_c, ctx.error)
    b.block(got_c)
    return b.sr_steal(built)


def _fr_minmax(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    h_mm = 'll_builtin_max' if op.kind.startswith('max') else 'll_builtin_min'
    key_v: MirValue = e.obj(op.args[3]) if op.kind.endswith('_key') else MirConst(0)
    best = check.not_none(b.call(
        e.helper(h_mm),
        [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2])), (Ty.L, key_v)],
        ty=Ty.L,
    ))
    got_mm = e.cont()
    b.jnz_nonnull(best, got_mm, ctx.error)
    b.block(got_mm)
    return b.sr_steal(best)


def _fr_list_sort(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    key_i, rev_i = _LIST_SORT_ARGS[op.kind]
    ls_key: MirValue = e.obj(op.args[key_i]) if key_i >= 0 else MirConst(0)
    ls_rev: MirValue = e.obj(op.args[rev_i]) if rev_i >= 0 else MirConst(0)
    rc_sort = check.not_none(b.call(
        e.helper('ll_builtin_list_sort'),
        [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[1])), (Ty.L, ls_key), (Ty.L, ls_rev)],
        ty=Ty.W,
    ))
    sorted_ok = e.cont()
    b.jnz(b.cmp('csltw', rc_sort, 0, ty=Ty.W), ctx.error, sorted_ok)
    b.block(sorted_ok)
    return e.const(None)


def _fr_list_clear(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    rc_clr_f = check.not_none(b.call(
        e.helper('ll_list_clear'),
        [(Ty.L, e.obj(op.args[1])), (Ty.L, e.tstate), (Ty.L, e.tid)],
        ty=Ty.W,
    ))
    clr_ok_f = e.cont()
    b.jnz(b.cmp('csltw', rc_clr_f, 0, ty=Ty.W), ctx.error, clr_ok_f)
    b.block(clr_ok_f)
    return e.const(None)


def _fr_sorted(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    key_i, rev_i = _SORTED_ARGS[op.kind]
    sd_key: MirValue = e.obj(op.args[key_i]) if key_i >= 0 else MirConst(0)
    sd_rev: MirValue = e.obj(op.args[rev_i]) if rev_i >= 0 else MirConst(0)
    sd_res = check.not_none(b.call(
        e.helper('ll_builtin_sorted'),
        [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2])), (Ty.L, sd_key), (Ty.L, sd_rev)],
        ty=Ty.L,
    ))
    got_sd = e.cont()
    b.jnz_nonnull(sd_res, got_sd, ctx.error)
    b.block(got_sd)
    return b.sr_steal(sd_res)


def _fr_next(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    e = ctx.e
    b = e.b
    if op.kind == 'next1' and op.landing is not None:
        rc = check.not_none(b.call(
            e.helper('ll_builtin_next1_val'),
            [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2])), (Ty.L, e.scratch)],
            ty=Ty.W,
        ))
        return emit_stop_iter_landing(e, op, check.not_none(op.state), e.scratch, rc, ctx.error)
    if op.kind == 'next1':
        nxt = check.not_none(b.call(
            e.helper('ll_builtin_next1'),
            [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2]))],
            ty=Ty.L,
        ))
    else:
        nxt = check.not_none(b.call(
            e.helper('ll_builtin_next2'),
            [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2])), (Ty.L, e.obj(op.args[3]))],
            ty=Ty.L,
        ))
    got_n = e.cont()
    b.jnz_nonnull(nxt, got_n, ctx.error)
    b.block(got_n)
    return b.sr_steal(nxt)


def _fr_object_init(ctx: FramedBuiltinCtx, op: CallBuiltin) -> MirValue:
    return ctx.e.const(None)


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
    aot_module=f'{__package__}._matchers_builtinlower',
)
