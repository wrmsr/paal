"""
C-callable, builtin, LRU-cache, record-constructor, and map-constructor call lowering rules.

Extracted from `calls.py` so C-ABI calling conventions (`CallC`, `CallLruCache`, `CallBuiltin`, `CallRecord`,
`CallMapCtor`) stay cleanly separated from Python-frame call dispatch.
"""
import array
import typing as ta

from ... import _rt
from ...cpy.layout import object_layout
from ...llpy.lib.dicts import lru_cache_hit_inline as _ll_lru_cache_hit_inline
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
from .assets import RuntimeAssets
from .builtinlower import FramedBuiltinCtx
from .builtinlower import FramelessBuiltinCtx
from .builtinlower import default_framed_builtin_matcher
from .builtinlower import default_frameless_builtin_matcher
from .callframeless import CallDispatchHelper
from .callframeless import ensure_partial_setup
from .callouts import CallOutCoordinator
from .excpads import ExceptionPads
from .framesync import FrameSync
from .guardsink import GuardDeoptSink
from .mirstate import MirEmitter
from .rules import lowers


if ta.TYPE_CHECKING:
    from .context import LowerRuleCtx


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


class CallCLowering:
    """Capability-injected lowering for `CallC`, `CallLruCache`, `CallMapCtor`, `CallBuiltin`, and `CallRecord`."""

    def __init__(
            self,
            mir: MirEmitter,
            assets: RuntimeAssets,
            frames: FrameSync,
            guards: GuardDeoptSink,
            exc: ExceptionPads,
            callouts: CallOutCoordinator,
            dispatch: CallDispatchHelper,
    ) -> None:
        super().__init__()

        self._mir = mir
        self._assets = assets
        self._frames = frames
        self._guards = guards
        self._exc = exc
        self._callouts = callouts
        self._dispatch = dispatch

    #
    # C calling conventions & CallC

    def _c_stack_ok(self, otherwise: str) -> None:
        mir = self._mir
        b = mir.b
        limit = b.load(b.add(mir.tstate, _OBJ.tstate_c_stack_soft_limit_offset), ty=Ty.L)
        ok = mir.cont()
        b.jnz(b.cmp('culel', mir.scratch, limit, ty=Ty.W), otherwise, ok)
        b.block(ok)

    def _c_convention(
            self,
            flags: int,
            meth: MirValue,
            cself: MirValue,
            args: list[MirValue],
            otherwise: str,
            *,
            cls_addr: int = 0,
    ) -> MirValue:
        """The call of a C function whose PyMethodDef has exactly `flags`, one of the five conventions."""

        mir = self._mir
        b = mir.b
        if cls_addr and flags == (_OBJ.meth_method | _OBJ.meth_fastcall | _OBJ.meth_keywords):
            for k, a in enumerate(args):
                b.store(a, b.add(mir.scratch, 8 * k), ty=Ty.L)
            return check.not_none(b.call(
                meth,
                [
                    (Ty.L, cself),
                    (Ty.L, MirConst(cls_addr)),
                    (Ty.L, mir.scratch),
                    (Ty.L, MirConst(len(args))),
                    (Ty.L, MirConst(0)),
                ],
                ty=Ty.L,
            ))

        if flags in (_OBJ.meth_fastcall, _OBJ.meth_fastcall | _OBJ.meth_keywords):
            for k, a in enumerate(args):
                b.store(a, b.add(mir.scratch, 8 * k), ty=Ty.L)
            cargs: list[tuple[Ty, MirValue]] = [(Ty.L, cself), (Ty.L, mir.scratch), (Ty.L, MirConst(len(args)))]
            if flags != _OBJ.meth_fastcall:
                cargs.append((Ty.L, MirConst(0)))  # no keyword names
            return check.not_none(b.call(meth, cargs, ty=Ty.L))

        self._c_stack_ok(otherwise)
        if flags == _OBJ.meth_o:
            return check.not_none(b.call(meth, [(Ty.L, cself), (Ty.L, args[0])], ty=Ty.L))

        check.state(flags == _OBJ.meth_noargs)
        return check.not_none(b.call(meth, [(Ty.L, cself), (Ty.L, MirConst(0))], ty=Ty.L))

    def _call_c_pure(self, op: CallC) -> MirValue:
        mir = self._mir
        assets = self._assets
        guards = self._guards
        callouts = self._callouts
        dispatch = self._dispatch
        b = mir.b
        pure_target = check.not_none(op.target)
        state = check.not_none(op.state)
        args = [mir.obj(a) for a in op.args[2:]]
        cself: MirValue

        if op.bound_descr is not None:
            callee = mir.obj(op.args[0])
            want_tp = _OBJ.cmethod_type_addr if pure_target.cls_addr else _OBJ.builtin_function_type_addr
            tp_ok = mir.cont()
            b.jnz(b.cmp('ceql', dispatch.load_ob_type(callee), MirConst(want_tp), ty=Ty.W), tp_ok, guards.leave(state))
            b.block(tp_ok)
            ml_ok = mir.cont()
            got_ml = b.load(b.add(callee, _OBJ.cfunction_ml_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', got_ml, MirConst(op.bound_ml), ty=Ty.W), ml_ok, guards.leave(state))
            b.block(ml_ok)
            if not isinstance(op.args[1], Null):
                null_ok = mir.cont()
                b.jnz(b.cmp('ceql', mir.val(op.args[1]), b.sr_null(), ty=Ty.W), null_ok, guards.leave(state))
                b.block(null_ok)
            cself = b.load(b.add(callee, _OBJ.cfunction_self_offset), ty=Ty.L)
        else:
            cself = mir.obj(op.args[1]) if pure_target.self_addr is None else MirConst(pure_target.self_addr)

        for g_idx, g_types in op.arg_guards:
            g_tp = dispatch.load_ob_type(args[g_idx])
            g_ok = mir.cont()
            g_miss = guards.leave(state)
            for ti, g_cls in enumerate(g_types):
                last = ti == len(g_types) - 1
                g_next = g_miss if last else mir.cont()
                b.jnz(b.cmp('ceql', g_tp, MirConst(_GUARD_TYPE_ADDRS[g_cls]), ty=Ty.W), g_ok, g_next)
                if not last:
                    b.block(g_next)
            b.block(g_ok)

        res: MirValue
        if op.ll_helper is not None:
            res = check.not_none(b.call(
                assets.helper(op.ll_helper),
                [(Ty.L, cself), *[(Ty.L, a) for a in args]],
                ty=Ty.L,
            ))
            if op.ll_helper in _BAIL_PURE_C_HELPERS:
                no_bail = mir.cont()
                b.jnz(b.cmp('ceql', res, 1, ty=Ty.W), guards.leave(state), no_bail)
                b.block(no_bail)
        else:
            res = self._c_convention(
                pure_target.flags,
                assets.fn(pure_target.meth),
                cself,
                args,
                guards.leave(state),
                cls_addr=pure_target.cls_addr,
            )

        ok = mir.cont()
        err = mir.cont(cold=True)
        b.jnz_nonnull(res, ok, err)
        b.block(err, cold=True)
        if callouts.frameless is not None:
            callouts.emit_frameless_throw(op.instr, state)

        elif state.callee is not None:
            callouts.emit_pure_callee_raised(op.instr, state)

        else:
            exc = check.not_none(b.call(assets.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
            callouts.call_out_aside(op.instr, state)
            b.call(assets.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
            b.jmp(self._exc.raised(op.instr, state))

        b.block(ok)
        return b.sr_steal(res)

    def _call_c_dynamic(
            self,
            op: CallC,
            args: list[MirValue],
            vectorcall: str,
            done: str,
    ) -> None:
        mir = self._mir
        dispatch = self._dispatch
        b = mir.b
        nargs = op.instr.oparg
        callee = mir.obj(op.args[0])
        tp = dispatch.load_ob_type(callee)
        below = mir.val(op.args[1])
        ml_home, self_home = b.add(mir.scratch, 64), b.add(mir.scratch, 72)
        dispatch_lbl = mir.cont()

        if op.method:
            is_descr, not_descr, has_self, right_type = mir.cont(), mir.cont(), mir.cont(), mir.cont()
            b.jnz(b.cmp('ceql', tp, _OBJ.method_descr_type_addr, ty=Ty.W), is_descr, not_descr)
            b.block(is_descr)
            b.jnz(b.cmp('ceql', below, b.sr_null(), ty=Ty.W), vectorcall, has_self)
            b.block(has_self)
            receiver = mir.obj(op.args[1])
            wanted = b.load(b.add(callee, _OBJ.method_descr_type_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', dispatch.load_ob_type(receiver), wanted, ty=Ty.W), right_type, vectorcall)
            b.block(right_type)
            b.store(b.load(b.add(callee, _OBJ.method_descr_method_offset), ty=Ty.L), ml_home, ty=Ty.L)
            b.store(receiver, self_home, ty=Ty.L)
            b.jmp(dispatch_lbl)
            b.block(not_descr)

        # A builtin function, or a bound builtin method, with nothing below it: its own self.
        is_builtin = mir.cont()
        b.jnz(b.cmp('ceql', tp, _OBJ.builtin_function_type_addr, ty=Ty.W), is_builtin, vectorcall)
        b.block(is_builtin)
        nothing_below = mir.cont()
        b.jnz(b.cmp('ceql', below, b.sr_null(), ty=Ty.W), nothing_below, vectorcall)
        b.block(nothing_below)
        b.store(b.load(b.add(callee, _OBJ.cfunction_ml_offset), ty=Ty.L), ml_home, ty=Ty.L)
        b.store(b.load(b.add(callee, _OBJ.cfunction_self_offset), ty=Ty.L), self_home, ty=Ty.L)
        b.jmp(dispatch_lbl)

        b.block(dispatch_lbl)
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
            this = mir.cont()
            other = mir.cont() if at + 1 < len(conventions) else vectorcall
            b.jnz(b.cmp('ceql', flags, convention, ty=Ty.W), this, other)
            b.block(this)
            res = self._c_convention(convention, meth, cself, args, vectorcall)
            b.store(res, mir.meet, ty=Ty.L)
            b.jmp(done)
            if other is not vectorcall:
                b.block(other)

    def call_c(self, op: CallC) -> MirValue | None:
        if op.pure:
            return self._call_c_pure(op)

        mir = self._mir
        assets = self._assets
        dispatch = self._dispatch
        b = mir.b
        state, n_in, window = dispatch.call_window(op)
        args = [mir.obj(a) for a in op.args[2:]]
        vectorcall = mir.cont(cold=True)
        done = mir.cont()
        target = op.target

        if target is not None:
            cself = mir.obj(op.args[1]) if target.self_addr is None else MirConst(target.self_addr)
            res: MirValue
            if op.ll_helper == 'll_gen_send' and op.landing is not None:
                rc_s = check.not_none(b.call(
                    assets.helper('ll_gen_send_val'),
                    [(Ty.L, mir.tstate), (Ty.L, cself), (Ty.L, args[0]), (Ty.L, mir.scratch)],
                    ty=Ty.W,
                ))
                ref_s = dispatch.emit_stop_iter_landing(op, state, mir.scratch, rc_s, self._exc.raised(op.instr, state))
                return dispatch.call_result(op, state, n_in, ref_s, lent=True)

            if op.ll_helper is not None:
                hargs: list[tuple[Ty, MirValue]] = [(Ty.L, cself), *[(Ty.L, a) for a in args]]
                if op.ll_helper in _TSTATE_NONPURE_C_LL_HELPERS:
                    hargs.insert(0, (Ty.L, mir.tstate))
                res = check.not_none(b.call(
                    assets.helper(op.ll_helper),
                    hargs,
                    ty=Ty.L,
                ))
                ok = mir.cont()
                b.jnz_nonnull(res, ok, self._exc.raised(op.instr, state))
                b.block(ok)
                return dispatch.call_result(op, state, n_in, b.sr_steal(res), lent=True)

            if target.flags not in (_OBJ.meth_o, _OBJ.meth_noargs):
                res = self._c_convention(
                    target.flags,
                    assets.fn(target.meth),
                    cself,
                    args,
                    vectorcall,
                    cls_addr=target.cls_addr,
                )
                ok = mir.cont()
                b.jnz_nonnull(res, ok, self._exc.raised(op.instr, state))
                b.block(ok)
                return dispatch.call_result(op, state, n_in, b.sr_steal(res), lent=True)

            res = self._c_convention(
                target.flags,
                assets.fn(target.meth),
                cself,
                args,
                vectorcall,
                cls_addr=target.cls_addr,
            )
            b.store(res, mir.meet, ty=Ty.L)
            b.jmp(done)
        else:
            self._call_c_dynamic(op, args, vectorcall, done)

        b.block(vectorcall, cold=True)
        b.store(dispatch.call_lending(op, window), mir.meet, ty=Ty.L)
        b.jmp(done)

        b.block(done)
        res = b.load(mir.meet, ty=Ty.L)
        ok = mir.cont()
        b.jnz_nonnull(res, ok, self._exc.raised(op.instr, state))
        b.block(ok)
        return dispatch.call_result(op, state, n_in, b.sr_steal(res), lent=True)

    #
    # LRU cache, builtins, map ctor, and record constructors

    def call_lru_cache(self, op: CallLruCache, *, no_blocking_locks: bool = False) -> MirValue | None:
        mir = self._mir
        b = mir.b
        state = check.not_none(op.state)
        wrapper_val = b.copy(id(op.wrapper))
        key_obj = mir.obj(op.args[2])
        exact = {'key': op.key_cls} if (op.key_cls is str or op.key_cls is int) else None
        fast = check.not_none(mir.emit_ll(
            _ll_lru_cache_hit_inline,
            [
                (wrapper_val, _LL_MTYPES['ptr']),
                (key_obj, _LL_MTYPES['ptr']),
                (mir.tid, _LL_MTYPES['u64']),
            ],
            exact=exact,
        ))
        if no_blocking_locks:
            # Never invoke blocking `ll_lru_cache_hit_locked` (`PyCriticalSection_Begin`) while an `ArrayBuf` /
            # `ObjectLock` raw mutex slot exists on this frame: deopt cleanly on contention so locks release first.
            self._guards.must(b.cmp('cnel', fast, 1, ty=Ty.W), state)
            self._guards.must(b.cmp('cnel', fast, 0, ty=Ty.W), state)
            return b.sr_steal(fast)
        fast_blk = check.not_none(b.cur_block).label
        contended = mir.cont(cold=True)
        done = mir.cont()
        b.jnz(b.cmp('ceql', fast, 1, ty=Ty.W), contended, done)
        b.block(contended, cold=True)
        slow = check.not_none(b.call(
            self._assets.helper('ll_lru_cache_hit_locked'),
            [(Ty.L, wrapper_val), (Ty.L, key_obj), (Ty.L, mir.tid)],
            ty=Ty.L,
        ))
        slow_blk = check.not_none(b.cur_block).label
        b.jmp(done)
        b.block(done)
        res = b.tmp()
        b.emit(MirPhi(res, Ty.L, ((fast_blk, fast), (slow_blk, slow))))
        self._guards.must(b.cmp('cnel', res, 0, ty=Ty.W), state)
        return b.sr_steal(res)

    def call_map_ctor(self, op: CallMapCtor) -> MirValue | None:
        ensure_partial_setup()
        mir = self._mir
        b = mir.b
        state = check.not_none(op.state)
        n_in = op.window
        self._callouts.call_out(op.instr, state, pop=n_in)
        for k, (arg, owned) in enumerate(zip(op.args, op.owned, strict=True)):
            v = mir.val(arg)
            sr = v if (owned or isinstance(arg, (Const, Null, BoxBool))) else b.sr_borrow(v)
            b.store(sr, b.add(mir.scratch, 8 * k), ty=Ty.L)

        res = check.not_none(b.call(
            self._assets.helper('rt_call_map_ctor'),
            [(Ty.L, mir.tstate), (Ty.L, mir.frame), (Ty.L, mir.scratch)],
            ty=Ty.L,
        ))
        ok = mir.cont()
        b.jnz_nonnull(res, ok, self._exc.raised(op.instr, state, taken=n_in))
        b.block(ok)
        self._frames.consumed(state, n_in, popped=False)
        ref = b.sr_steal(res)
        if op.observed:
            self._frames.left(state.active_depth() - n_in, op, ref)
        return ref

    def call_builtin(self, op: CallBuiltin) -> MirValue | None:
        mir = self._mir
        assets = self._assets
        dispatch = self._dispatch
        b = mir.b
        if self._callouts.frameless is not None:
            fl_m = default_frameless_builtin_matcher()
            fl_fn = fl_m.table.get(op.kind) or fl_m.fallback
            return check.not_none(fl_fn)(
                FramelessBuiltinCtx(mir, assets, self._guards, self._callouts, check.not_none(op.state)),
                op,
            )

        state, n_in, window = dispatch.call_window(op)
        callee = mir.obj(op.args[0])
        miss = mir.cont(cold=True)
        done = mir.cont()
        error = self._exc.raised(op.instr, state)

        if not op.sure:
            same, as_planned = mir.cont(), mir.cont()
            is_it = dispatch.load_ob_type(callee) if op.kind == 'weakref_call' else callee
            b.jnz(b.cmp('ceql', is_it, op.func_addr, ty=Ty.W), same, miss)
            b.block(same)
            nothing_below = b.cmp('ceql', mir.val(op.args[1]), b.sr_null(), ty=Ty.W)
            if op.kind == 'object_init':
                b.jnz(nothing_below, miss, as_planned)
            else:
                b.jnz(nothing_below, as_planned, miss)
            b.block(as_planned)

        fr_m = default_framed_builtin_matcher()
        fr_fn = fr_m.table.get(op.kind) or fr_m.fallback
        ref = check.not_none(check.not_none(fr_fn)(FramedBuiltinCtx(mir, assets, dispatch, callee, error), op))
        b.store(ref, mir.meet, ty=Ty.L)
        b.jmp(done)

        if not op.sure:
            b.block(miss, cold=True)
            res = dispatch.call_lending(op, window)
            called = mir.cont(cold=True)
            b.jnz_nonnull(res, called, error)
            b.block(called, cold=True)
            b.store(b.sr_steal(res), mir.meet, ty=Ty.L)
            b.jmp(done)

        b.block(done)
        return dispatch.call_result(op, state, n_in, b.load(mir.meet, ty=Ty.L), lent=True)

    def _emit_record_meta_guard(self, callee: MirValue, ctor: RecordCtor, miss: str) -> None:
        if not ctor.meta_addr:
            return

        mir = self._mir
        b = mir.b
        its, as_it_was = mir.cont(), mir.cont()
        b.jnz(b.cmp('ceql', self._dispatch.load_ob_type(callee), ctor.meta_addr, ty=Ty.W), its, miss)
        b.block(its)
        meta_version = b.load_u32(b.copy(ctor.meta_addr + _TYPE['version_offset']), atomic='relaxed')
        b.jnz(b.cmp('ceqw', meta_version, ctor.meta_version, ty=Ty.W), as_it_was, miss)
        b.block(as_it_was)

    def _emit_record_ctor_call(
            self,
            op: CallRecord,
            callee: MirValue,
            fields_ptr: MirValue,
    ) -> MirValue:
        mir = self._mir
        assets = self._assets
        b = mir.b
        ctor = op.ctor
        if ctor.kind == 'dataclass':
            return check.not_none(b.call(
                assets.helper('ll_new_dataclass'),
                [
                    (Ty.L, mir.tstate),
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
            assets.helper('ll_new_tuple_record'),
            [
                (Ty.L, mir.tstate),
                (Ty.L, callee),
                (Ty.L, fields_ptr),
                (Ty.L, MirConst(ctor.nfields)),
                (Ty.L, MirConst(ctor.new_fn_addr)),
                (Ty.L, MirConst(ctor.new_code_addr)),
                (Ty.L, MirConst(op.cell)),
            ],
            ty=Ty.L,
        ))

    def _call_record_pure(self, op: CallRecord) -> MirValue:
        mir = self._mir
        assets = self._assets
        callouts = self._callouts
        b = mir.b
        ctor = op.ctor
        state = check.not_none(op.state)
        callee = mir.obj(op.args[0])
        made = mir.cont()
        err = mir.cont(cold=True)

        if op.unchecked:
            for k, arg in enumerate(op.args[2:]):
                b.store(mir.val(arg), b.add(mir.scratch, 8 * k), ty=Ty.L)

            res: MirValue = check.not_none(b.call(
                assets.helper('ll_alloc_dataclass_unchecked'),
                [
                    (Ty.L, mir.tstate),
                    (Ty.L, callee),
                    (Ty.L, mir.scratch),
                    (Ty.L, MirConst(ctor.nfields)),
                    (Ty.L, MirConst(ctor.stores_addr)),
                ],
                ty=Ty.L,
            ))
            b.jnz_nonnull(res, made, err)
        else:
            miss = self._guards.leave(state)
            current, handled = mir.cont(), mir.cont()

            version = b.load_u32(b.add(callee, _TYPE['version_offset']), atomic='relaxed')
            b.jnz(b.cmp('ceqw', version, ctor.version, ty=Ty.W), current, miss)
            b.block(current)
            self._emit_record_meta_guard(callee, ctor, miss)

            for k, arg in enumerate(op.args[2:]):
                b.store(mir.val(arg), b.add(mir.scratch, 8 * k), ty=Ty.L)

            res = self._emit_record_ctor_call(op, callee, mir.scratch)
            b.jnz(b.cmp('ceql', res, 1, ty=Ty.W), miss, handled)
            b.block(handled)
            b.jnz_nonnull(res, made, err)

        b.block(err, cold=True)

        if callouts.frameless is not None:
            callouts.emit_frameless_throw(op.instr, state)

        elif state.callee is not None:
            callouts.emit_pure_callee_raised(op.instr, state)

        else:
            exc = check.not_none(b.call(assets.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
            callouts.call_out_aside(op.instr, state)
            b.call(assets.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
            b.jmp(self._exc.raised(op.instr, state))

        b.block(made)
        return b.sr_steal(res)

    def call_record(self, op: CallRecord) -> MirValue | None:
        if op.pure:
            return self._call_record_pure(op)

        mir = self._mir
        dispatch = self._dispatch
        b = mir.b
        ctor = op.ctor
        state, n_in, window = dispatch.call_window(op)
        callee = mir.obj(op.args[0])
        miss = mir.cont(cold=True)
        done = mir.cont()
        error = self._exc.raised(op.instr, state)
        same, alone, current, handled, made = (mir.cont() for _ in range(5))

        b.jnz(b.cmp('ceql', callee, ctor.type_addr, ty=Ty.W), same, miss)
        b.block(same)
        b.jnz(b.cmp('ceql', mir.val(op.args[1]), b.sr_null(), ty=Ty.W), alone, miss)
        b.block(alone)
        version = b.load_u32(b.add(callee, _TYPE['version_offset']), atomic='relaxed')
        b.jnz(b.cmp('ceqw', version, ctor.version, ty=Ty.W), current, miss)
        b.block(current)
        self._emit_record_meta_guard(callee, ctor, miss)

        res = self._emit_record_ctor_call(op, callee, b.add(window, 16))
        b.jnz(b.cmp('ceql', res, 1, ty=Ty.W), miss, handled)  # (1: not handled - nothing was done)
        b.block(handled)
        b.jnz_nonnull(res, made, error)
        b.block(made)
        b.store(b.sr_steal(res), mir.meet, ty=Ty.L)
        b.jmp(done)

        b.block(miss, cold=True)
        called = mir.cont(cold=True)
        other = dispatch.call_lending(op, window)
        b.jnz_nonnull(other, called, error)
        b.block(called, cold=True)
        b.store(b.sr_steal(other), mir.meet, ty=Ty.L)
        b.jmp(done)

        b.block(done)
        return dispatch.call_result(op, state, n_in, b.load(mir.meet, ty=Ty.L), lent=True)


##
# Rule registrations


@lowers(CallC)
def _call_c(lo: LowerRuleCtx, op: CallC) -> MirValue | None:
    return lo.callc.call_c(op)


@lowers(CallLruCache)
def _call_lru_cache(lo: LowerRuleCtx, op: CallLruCache) -> MirValue | None:
    return lo.callc.call_lru_cache(op, no_blocking_locks=lo.locks.has_raw_locks)


@lowers(CallMapCtor)
def _call_map_ctor(lo: LowerRuleCtx, op: CallMapCtor) -> MirValue | None:
    return lo.callc.call_map_ctor(op)


@lowers(CallBuiltin)
def _call_builtin(lo: LowerRuleCtx, op: CallBuiltin) -> MirValue | None:
    return lo.callc.call_builtin(op)


@lowers(CallRecord)
def _call_record(lo: LowerRuleCtx, op: CallRecord) -> MirValue | None:
    return lo.callc.call_record(op)
