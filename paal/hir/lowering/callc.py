"""
C-callable, builtin, LRU-cache, record-constructor, and map-constructor call lowering rules.

Extracted from `calls.py` so C-ABI calling conventions (`CallC`, `CallLruCache`, `CallBuiltin`, `CallRecord`,
`CallMapCtor`) stay cleanly separated from Python-frame call dispatch.
"""
import array

from ... import _rt
from ...cpy.layout import object_layout
from ...llpy import emit_inline
from ...llpy.lib.mappings import lru_cache_hit_inline as _ll_lru_cache_hit_inline
from ...llpy.types import MTYPES as _LL_MTYPES
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...sites.caches import RecordCtor
from ...utils import check
from ..ir.ops import BoxBool
from ..ir.ops import CallBuiltin
from ..ir.ops import CallC
from ..ir.ops import CallLruCache
from ..ir.ops import CallMapCtor
from ..ir.ops import CallRecord
from ..ir.ops import Const
from ..ir.ops import Null
from .builtinlower import FramedBuiltinCtx
from .builtinlower import FramelessBuiltinCtx
from .builtinlower import default_framed_builtin_matcher
from .builtinlower import default_frameless_builtin_matcher
from .callframeless import call_lending
from .callframeless import call_result
from .callframeless import call_window
from .callframeless import emit_stop_iter_landing
from .callframeless import ensure_partial_setup
from .callframeless import load_ob_type
from .rules import Emitter
from .rules import lowers


##


_OBJ = object_layout()
_LONG = _rt.get_long_layout()
_LL = _rt.get_ll_layout()
_TYPE = _rt.get_type_layout()

_GUARD_TYPE_ADDRS: frozendict[type, int] = frozendict({
    int: _LONG['int_type_addr'],
    float: _LL['float_type_addr'],
    bool: _OBJ.bool_type_addr,
    str: _OBJ.unicode_type_addr,
    bytes: _OBJ.bytes_type_addr,
    bytearray: _OBJ.bytearray_type_addr,
    array.array: id(array.array),
    list: _OBJ.list_type_addr,
    tuple: _OBJ.tuple_type_addr,
    type(None): _OBJ.none_type_addr,
})


_BAIL_PURE_C_HELPERS: frozenset[str] = frozenset({
    'll_bytes_decode_utf8_2',
})

_TSTATE_NONPURE_C_LL_HELPERS: frozenset[str] = frozenset({
    'll_str_join_ts',
    'll_bytes_join_ts',
    'll_gen_send',
})


##
# C calling conventions & CallC


def _c_stack_ok(e: Emitter, otherwise: str) -> None:
    b = e.b
    limit = b.load(b.add(e.tstate, _OBJ.tstate_c_stack_soft_limit_offset), ty=Ty.L)
    ok = e.cont()
    b.jnz(b.cmp('culel', e.scratch, limit, ty=Ty.W), otherwise, ok)
    b.block(ok)


def _c_convention(
        e: Emitter,
        flags: int,
        meth: MirValue,
        cself: MirValue,
        args: list[MirValue],
        otherwise: str,
        *,
        cls_addr: int = 0,
) -> MirValue:
    """The call of a C function whose PyMethodDef has exactly `flags`, one of the five conventions."""

    b = e.b
    if cls_addr and flags == (_OBJ.meth_method | _OBJ.meth_fastcall | _OBJ.meth_keywords):
        for k, a in enumerate(args):
            b.store(a, b.add(e.scratch, 8 * k), ty=Ty.L)
        return check.not_none(b.call(
            meth,
            [
                (Ty.L, cself),
                (Ty.L, MirConst(cls_addr)),
                (Ty.L, e.scratch),
                (Ty.L, MirConst(len(args))),
                (Ty.L, MirConst(0)),
            ],
            ty=Ty.L,
        ))

    if flags in (_OBJ.meth_fastcall, _OBJ.meth_fastcall | _OBJ.meth_keywords):
        for k, a in enumerate(args):
            b.store(a, b.add(e.scratch, 8 * k), ty=Ty.L)
        cargs: list[tuple[Ty, MirValue]] = [(Ty.L, cself), (Ty.L, e.scratch), (Ty.L, MirConst(len(args)))]
        if flags != _OBJ.meth_fastcall:
            cargs.append((Ty.L, MirConst(0)))  # no keyword names
        return check.not_none(b.call(meth, cargs, ty=Ty.L))

    _c_stack_ok(e, otherwise)
    if flags == _OBJ.meth_o:
        return check.not_none(b.call(meth, [(Ty.L, cself), (Ty.L, args[0])], ty=Ty.L))

    check.state(flags == _OBJ.meth_noargs)
    return check.not_none(b.call(meth, [(Ty.L, cself), (Ty.L, MirConst(0))], ty=Ty.L))


def _call_c_pure(e: Emitter, op: CallC) -> MirValue:
    b = e.b
    pure_target = check.not_none(op.target)
    state = check.not_none(op.state)
    args = [e.obj(a) for a in op.args[2:]]
    cself: MirValue

    if op.bound_descr is not None:
        callee = e.obj(op.args[0])
        want_tp = _OBJ.cmethod_type_addr if pure_target.cls_addr else _OBJ.builtin_function_type_addr
        tp_ok = e.cont()
        b.jnz(b.cmp('ceql', load_ob_type(e, callee), MirConst(want_tp), ty=Ty.W), tp_ok, e.leave(state))
        b.block(tp_ok)
        ml_ok = e.cont()
        got_ml = b.load(b.add(callee, _OBJ.cfunction_ml_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', got_ml, MirConst(op.bound_ml), ty=Ty.W), ml_ok, e.leave(state))
        b.block(ml_ok)
        if not isinstance(op.args[1], Null):
            null_ok = e.cont()
            b.jnz(b.cmp('ceql', e.val(op.args[1]), b.sr_null(), ty=Ty.W), null_ok, e.leave(state))
            b.block(null_ok)
        cself = b.load(b.add(callee, _OBJ.cfunction_self_offset), ty=Ty.L)
    else:
        cself = e.obj(op.args[1]) if pure_target.self_addr is None else MirConst(pure_target.self_addr)

    for g_idx, g_types in op.arg_guards:
        g_tp = load_ob_type(e, args[g_idx])
        g_ok = e.cont()
        g_miss = e.leave(state)
        for ti, g_cls in enumerate(g_types):
            last = ti == len(g_types) - 1
            g_next = g_miss if last else e.cont()
            b.jnz(b.cmp('ceql', g_tp, MirConst(_GUARD_TYPE_ADDRS[g_cls]), ty=Ty.W), g_ok, g_next)
            if not last:
                b.block(g_next)
        b.block(g_ok)

    res: MirValue
    if op.ll_helper is not None:
        res = check.not_none(b.call(
            e.helper(op.ll_helper),
            [(Ty.L, cself), *[(Ty.L, a) for a in args]],
            ty=Ty.L,
        ))
        if op.ll_helper in _BAIL_PURE_C_HELPERS:
            no_bail = e.cont()
            b.jnz(b.cmp('ceql', res, 1, ty=Ty.W), e.leave(state), no_bail)
            b.block(no_bail)
    else:
        res = _c_convention(
            e,
            pure_target.flags,
            e.fn(pure_target.meth),
            cself,
            args,
            e.leave(state),
            cls_addr=pure_target.cls_addr,
        )

    ok = e.cont()
    err = e.cont(cold=True)
    b.jnz_nonnull(res, ok, err)
    b.block(err, cold=True)
    if e.frameless is not None:
        e.emit_frameless_throw(op.instr, state)

    elif state.callee is not None:
        e.emit_pure_callee_raised(op.instr, state)

    else:
        exc = check.not_none(b.call(e.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
        e.call_out_aside(op.instr, state)
        b.call(e.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
        b.jmp(e.raised(op.instr, state))

    b.block(ok)
    return b.sr_steal(res)


def _call_c_dynamic(
        e: Emitter,
        op: CallC,
        args: list[MirValue],
        vectorcall: str,
        done: str,
) -> None:
    b = e.b
    nargs = op.instr.oparg
    callee = e.obj(op.args[0])
    tp = load_ob_type(e, callee)
    below = e.val(op.args[1])
    ml_home, self_home = b.add(e.scratch, 64), b.add(e.scratch, 72)
    dispatch = e.cont()

    if op.method:
        is_descr, not_descr, has_self, right_type = e.cont(), e.cont(), e.cont(), e.cont()
        b.jnz(b.cmp('ceql', tp, _OBJ.method_descr_type_addr, ty=Ty.W), is_descr, not_descr)
        b.block(is_descr)
        b.jnz(b.cmp('ceql', below, b.sr_null(), ty=Ty.W), vectorcall, has_self)
        b.block(has_self)
        receiver = e.obj(op.args[1])
        wanted = b.load(b.add(callee, _OBJ.method_descr_type_offset), ty=Ty.L)
        b.jnz(b.cmp('ceql', load_ob_type(e, receiver), wanted, ty=Ty.W), right_type, vectorcall)
        b.block(right_type)
        b.store(b.load(b.add(callee, _OBJ.method_descr_method_offset), ty=Ty.L), ml_home, ty=Ty.L)
        b.store(receiver, self_home, ty=Ty.L)
        b.jmp(dispatch)
        b.block(not_descr)

    # A builtin function, or a bound builtin method, with nothing below it: its own self.
    is_builtin = e.cont()
    b.jnz(b.cmp('ceql', tp, _OBJ.builtin_function_type_addr, ty=Ty.W), is_builtin, vectorcall)
    b.block(is_builtin)
    nothing_below = e.cont()
    b.jnz(b.cmp('ceql', below, b.sr_null(), ty=Ty.W), nothing_below, vectorcall)
    b.block(nothing_below)
    b.store(b.load(b.add(callee, _OBJ.cfunction_ml_offset), ty=Ty.L), ml_home, ty=Ty.L)
    b.store(b.load(b.add(callee, _OBJ.cfunction_self_offset), ty=Ty.L), self_home, ty=Ty.L)
    b.jmp(dispatch)

    b.block(dispatch)
    ml = b.load(ml_home, ty=Ty.L)
    cself = b.load(self_home, ty=Ty.L)
    flags = b.load_u32(b.add(ml, _OBJ.methoddef_flags_offset))
    meth = b.load(b.add(ml, _OBJ.methoddef_meth_offset), ty=Ty.L)
    conventions = [_OBJ.meth_fastcall, _OBJ.meth_fastcall | _OBJ.meth_keywords]
    if nargs == 1:
        conventions.append(_OBJ.meth_o)
    elif nargs == 0:
        conventions.append(_OBJ.meth_noargs)

    for at, convention in enumerate(conventions):
        this = e.cont()
        other = e.cont() if at + 1 < len(conventions) else vectorcall
        b.jnz(b.cmp('ceql', flags, convention, ty=Ty.W), this, other)
        b.block(this)
        res = _c_convention(e, convention, meth, cself, args, vectorcall)
        b.store(res, e.meet, ty=Ty.L)
        b.jmp(done)
        if other is not vectorcall:
            b.block(other)


@lowers(CallC)
def _call_c(e: Emitter, op: CallC) -> MirValue | None:
    b = e.b
    if op.pure:
        return _call_c_pure(e, op)

    state, n_in, window = call_window(e, op)
    args = [e.obj(a) for a in op.args[2:]]
    vectorcall = e.cont(cold=True)
    done = e.cont()
    target = op.target

    if target is not None:
        cself = e.obj(op.args[1]) if target.self_addr is None else MirConst(target.self_addr)
        res: MirValue
        if op.ll_helper == 'll_gen_send' and op.landing is not None:
            rc_s = check.not_none(b.call(
                e.helper('ll_gen_send_val'),
                [(Ty.L, e.tstate), (Ty.L, cself), (Ty.L, args[0]), (Ty.L, e.scratch)],
                ty=Ty.W,
            ))
            ref_s = emit_stop_iter_landing(e, op, state, e.scratch, rc_s, e.raised(op.instr, state))
            return call_result(e, op, state, n_in, ref_s, lent=True)

        if op.ll_helper is not None:
            hargs: list[tuple[Ty, MirValue]] = [(Ty.L, cself), *[(Ty.L, a) for a in args]]
            if op.ll_helper in _TSTATE_NONPURE_C_LL_HELPERS:
                hargs.insert(0, (Ty.L, e.tstate))
            res = check.not_none(b.call(
                e.helper(op.ll_helper),
                hargs,
                ty=Ty.L,
            ))
            ok = e.cont()
            b.jnz_nonnull(res, ok, e.raised(op.instr, state))
            b.block(ok)
            return call_result(e, op, state, n_in, b.sr_steal(res), lent=True)

        if target.flags not in (_OBJ.meth_o, _OBJ.meth_noargs):
            res = _c_convention(e, target.flags, e.fn(target.meth), cself, args, vectorcall, cls_addr=target.cls_addr)
            ok = e.cont()
            b.jnz_nonnull(res, ok, e.raised(op.instr, state))
            b.block(ok)
            return call_result(e, op, state, n_in, b.sr_steal(res), lent=True)

        res = _c_convention(e, target.flags, e.fn(target.meth), cself, args, vectorcall, cls_addr=target.cls_addr)
        b.store(res, e.meet, ty=Ty.L)
        b.jmp(done)
    else:
        _call_c_dynamic(e, op, args, vectorcall, done)

    b.block(vectorcall, cold=True)
    b.store(call_lending(e, op, window), e.meet, ty=Ty.L)
    b.jmp(done)

    b.block(done)
    res = b.load(e.meet, ty=Ty.L)
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.raised(op.instr, state))
    b.block(ok)
    return call_result(e, op, state, n_in, b.sr_steal(res), lent=True)


##
# LRU cache, builtins, map ctor, and record constructors


@lowers(CallLruCache)
def _call_lru_cache(e: Emitter, op: CallLruCache) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    wrapper_val = b.copy(id(op.wrapper))
    key_obj = e.obj(op.args[2])
    exact = {'key': op.key_cls} if op.key_cls in (str, int) else None
    fast = check.not_none(emit_inline(
        _ll_lru_cache_hit_inline,
        b,
        {},
        [
            (wrapper_val, _LL_MTYPES['ptr']),
            (key_obj, _LL_MTYPES['ptr']),
            (e.tid, _LL_MTYPES['u64']),
        ],
        arch=e.arch,
        label_prefix=e.cont(),
        exact=exact,
    ))
    fast_blk = check.not_none(b.cur_block).label
    contended = e.cont(cold=True)
    done = e.cont()
    b.jnz(b.cmp('ceql', fast, 1, ty=Ty.W), contended, done)
    b.block(contended, cold=True)
    slow = check.not_none(b.call(
        e.helper('ll_lru_cache_hit_locked'),
        [(Ty.L, wrapper_val), (Ty.L, key_obj), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    slow_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(done)
    res = b.tmp()
    b.emit(MirPhi(res, Ty.L, ((fast_blk, fast), (slow_blk, slow))))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), state)
    return b.sr_steal(res)


@lowers(CallMapCtor)
def _call_map_ctor(e: Emitter, op: CallMapCtor) -> MirValue | None:
    ensure_partial_setup()
    b = e.b
    state = check.not_none(op.state)
    n_in = op.window
    e.call_out(op.instr, state, pop=n_in)
    for k, (arg, owned) in enumerate(zip(op.args, op.owned, strict=True)):
        v = e.val(arg)
        sr = v if (owned or isinstance(arg, (Const, Null, BoxBool))) else b.sr_borrow(v)
        b.store(sr, b.add(e.scratch, 8 * k), ty=Ty.L)

    res = check.not_none(b.call(
        e.helper('rt_call_map_ctor'),
        [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, e.scratch)],
        ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=n_in))
    b.block(ok)
    e.consumed(state, n_in, popped=False)
    ref = b.sr_steal(res)
    if op.observed:
        e.left(state.active_depth() - n_in, op, ref)
    return ref


@lowers(CallBuiltin)
def _call_builtin(e: Emitter, op: CallBuiltin) -> MirValue | None:
    b = e.b
    if e.frameless is not None:
        fl_m = default_frameless_builtin_matcher()
        fl_fn = fl_m.table.get(op.kind) or fl_m.fallback
        return check.not_none(fl_fn)(FramelessBuiltinCtx(e, check.not_none(op.state)), op)

    state, n_in, window = call_window(e, op)
    callee = e.obj(op.args[0])
    miss = e.cont(cold=True)
    done = e.cont()
    error = e.raised(op.instr, state)

    if not op.sure:
        same, as_planned = e.cont(), e.cont()
        is_it = load_ob_type(e, callee) if op.kind == 'weakref_call' else callee
        b.jnz(b.cmp('ceql', is_it, op.func_addr, ty=Ty.W), same, miss)
        b.block(same)
        nothing_below = b.cmp('ceql', e.val(op.args[1]), b.sr_null(), ty=Ty.W)
        if op.kind == 'object_init':
            b.jnz(nothing_below, miss, as_planned)
        else:
            b.jnz(nothing_below, as_planned, miss)
        b.block(as_planned)

    fr_m = default_framed_builtin_matcher()
    fr_fn = fr_m.table.get(op.kind) or fr_m.fallback
    ref = check.not_none(check.not_none(fr_fn)(FramedBuiltinCtx(e, callee, error), op))
    b.store(ref, e.meet, ty=Ty.L)
    b.jmp(done)

    if not op.sure:
        b.block(miss, cold=True)
        res = call_lending(e, op, window)
        called = e.cont(cold=True)
        b.jnz_nonnull(res, called, error)
        b.block(called, cold=True)
        b.store(b.sr_steal(res), e.meet, ty=Ty.L)
        b.jmp(done)

    b.block(done)
    return call_result(e, op, state, n_in, b.load(e.meet, ty=Ty.L), lent=True)


def _emit_record_meta_guard(e: Emitter, callee: MirValue, ctor: RecordCtor, miss: str) -> None:
    if not ctor.meta_addr:
        return

    b = e.b
    its, as_it_was = e.cont(), e.cont()
    b.jnz(b.cmp('ceql', load_ob_type(e, callee), ctor.meta_addr, ty=Ty.W), its, miss)
    b.block(its)
    meta_version = b.load_u32(b.copy(ctor.meta_addr + _TYPE['version_offset']), atomic='relaxed')
    b.jnz(b.cmp('ceqw', meta_version, ctor.meta_version, ty=Ty.W), as_it_was, miss)
    b.block(as_it_was)


def _emit_record_ctor_call(
        e: Emitter,
        op: CallRecord,
        callee: MirValue,
        fields_ptr: MirValue,
) -> MirValue:
    b = e.b
    ctor = op.ctor
    if ctor.kind == 'dataclass':
        return check.not_none(b.call(
            e.helper('ll_new_dataclass'),
            [
                (Ty.L, e.tstate),
                (Ty.L, callee),
                (Ty.L, fields_ptr),
                (Ty.L, MirConst(ctor.nfields)),
                (Ty.L, MirConst(ctor.stores_addr)),
                (Ty.L, MirConst(ctor.new_fn_addr)),
                (Ty.L, MirConst(ctor.new_code_addr)),
                (Ty.L, MirConst(ctor.cell_addr)),
            ],
            ty=Ty.L,
        ))

    return check.not_none(b.call(
        e.helper('ll_new_tuple_record'),
        [
            (Ty.L, e.tstate),
            (Ty.L, callee),
            (Ty.L, fields_ptr),
            (Ty.L, MirConst(ctor.nfields)),
            (Ty.L, MirConst(ctor.new_fn_addr)),
            (Ty.L, MirConst(ctor.new_code_addr)),
            (Ty.L, MirConst(op.cell)),
        ],
        ty=Ty.L,
    ))


def _call_record_pure(e: Emitter, op: CallRecord) -> MirValue:
    b = e.b
    ctor = op.ctor
    state = check.not_none(op.state)
    callee = e.obj(op.args[0])
    made = e.cont()
    err = e.cont(cold=True)

    if op.unchecked:
        for k, arg in enumerate(op.args[2:]):
            b.store(e.val(arg), b.add(e.scratch, 8 * k), ty=Ty.L)

        res: MirValue = check.not_none(b.call(
            e.helper('ll_alloc_dataclass_unchecked'),
            [
                (Ty.L, e.tstate),
                (Ty.L, callee),
                (Ty.L, e.scratch),
                (Ty.L, MirConst(ctor.nfields)),
                (Ty.L, MirConst(ctor.stores_addr)),
            ],
            ty=Ty.L,
        ))
        b.jnz_nonnull(res, made, err)
    else:
        miss = e.leave(state)
        current, handled = e.cont(), e.cont()

        version = b.load_u32(b.add(callee, _TYPE['version_offset']), atomic='relaxed')
        b.jnz(b.cmp('ceqw', version, ctor.version, ty=Ty.W), current, miss)
        b.block(current)
        _emit_record_meta_guard(e, callee, ctor, miss)

        for k, arg in enumerate(op.args[2:]):
            b.store(e.val(arg), b.add(e.scratch, 8 * k), ty=Ty.L)

        res = _emit_record_ctor_call(e, op, callee, e.scratch)
        b.jnz(b.cmp('ceql', res, 1, ty=Ty.W), miss, handled)
        b.block(handled)
        b.jnz_nonnull(res, made, err)

    b.block(err, cold=True)

    if e.frameless is not None:
        e.emit_frameless_throw(op.instr, state)

    elif state.callee is not None:
        e.emit_pure_callee_raised(op.instr, state)

    else:
        exc = check.not_none(b.call(e.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
        e.call_out_aside(op.instr, state)
        b.call(e.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
        b.jmp(e.raised(op.instr, state))

    b.block(made)
    return b.sr_steal(res)


@lowers(CallRecord)
def _call_record(e: Emitter, op: CallRecord) -> MirValue | None:
    if op.pure:
        return _call_record_pure(e, op)

    b = e.b
    ctor = op.ctor
    state, n_in, window = call_window(e, op)
    callee = e.obj(op.args[0])
    miss = e.cont(cold=True)
    done = e.cont()
    error = e.raised(op.instr, state)
    same, alone, current, handled, made = (e.cont() for _ in range(5))

    b.jnz(b.cmp('ceql', callee, ctor.type_addr, ty=Ty.W), same, miss)
    b.block(same)
    b.jnz(b.cmp('ceql', e.val(op.args[1]), b.sr_null(), ty=Ty.W), alone, miss)
    b.block(alone)
    version = b.load_u32(b.add(callee, _TYPE['version_offset']), atomic='relaxed')
    b.jnz(b.cmp('ceqw', version, ctor.version, ty=Ty.W), current, miss)
    b.block(current)
    _emit_record_meta_guard(e, callee, ctor, miss)

    res = _emit_record_ctor_call(e, op, callee, b.add(window, 16))
    b.jnz(b.cmp('ceql', res, 1, ty=Ty.W), miss, handled)  # (1: not handled - nothing was done)
    b.block(handled)
    b.jnz_nonnull(res, made, error)
    b.block(made)
    b.store(b.sr_steal(res), e.meet, ty=Ty.L)
    b.jmp(done)

    b.block(miss, cold=True)
    called = e.cont(cold=True)
    other = call_lending(e, op, window)
    b.jnz_nonnull(other, called, error)
    b.block(called, cold=True)
    b.store(b.sr_steal(other), e.meet, ty=Ty.L)
    b.jmp(done)

    b.block(done)
    return call_result(e, op, state, n_in, b.load(e.meet, ty=Ty.L), lent=True)
