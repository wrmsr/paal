"""
The direct entry (docs/72 section 7, docs/80): the frame of a call made by generated code, not by the runtime.

A call that stays a call - the callee is not spliced into its caller - used to go through the runtime: eight
questions asked again at every call (is this the session, is the code ready, is anything watching it, ...), then a
frame filled field by field in C. The direct entry is generated code that a compiled caller calls with the call's
window and the callee's code's state:

    entry(tstate, caller's frame, window, arguments, thread id, the code's state)
        -> the result | NULL | NOT_TAKEN

It asks what still has to be asked - each a load and a compare: the code is READY and no recompile is being counted
for it; its state is the live session's; nothing watches this code's own events; there is room on the data stack,
the machine stack, in the Python depth. Any "no" and it returns NOT_TAKEN having touched nothing, and the caller
makes the call the old way. Otherwise it makes the frame in line, moves the arguments in, links the frame and runs
the function's compiled code on it, exactly as the runtime would have; then unlinks it and clears it: in line
where the frame is as a returning function leaves it and nothing made a frame object of it, through the runtime
otherwise.

There is one entry for the process, made at the first compile that wants it and never freed: what is the code's
own - the frame's size, the locals, how many of them are arguments, the bytecode, the monitoring table - it reads
off the state it is handed. (It was an entry a function first, the code's facts constants in it: 850 bytes a
function, a fifth more cache lines executed a request, and no faster - docs/80.) A code's state points at the
entry (`_rt.set_direct_entry`) where the code is one it can enter: `has_direct_entry`.

Whether monitoring is on for the interpreter as a whole is not asked here: the caller asks, at the call, whether the
eval breaker is still what it was when *it* was entered (lowering.calls) - a frame entered natively may enter its
callees natively for as long as the instrumentation version has not moved since.

The frame is real, linked and current while the body runs: what the body calls, a traceback, the collector, see what
they would have. A body that leaves hands its frame to the interpreter as ever (hir_direct_deopt), and the
interpreter's result is the call's.

Beside it, a stub for one of the runtime's functions - a loop's step over a generator: below.
"""
import threading
import types
import typing as ta

from ... import _rt
from ...cpy.layout import object_layout
from ...cpy.ops import SrNew
from ...cpy.ops import SrXClose
from ...cpy.pipeline import legalize
from ...mir.backend import assemble
from ...mir.builder import FunctionBuilder
from ...mir.nodes import ScalarConst
from ...mir.nodes import Ty
from ...targets import Target
from ...targets import get_native_target
from ...utils import check


##


class Layout(ta.NamedTuple):
    """This build's offsets and constants, as the runtime reads them off the headers (_rt.get_entry_layout)."""

    tstate_datastack_top_offset: int
    tstate_datastack_limit_offset: int
    tstate_py_recursion_remaining_offset: int
    tstate_c_stack_soft_limit_offset: int
    tstate_current_frame_offset: int
    tstate_tlbc_index_offset: int
    tstate_eval_breaker_offset: int
    tstate_datastack_chunk_offset: int
    stack_chunk_data_offset: int
    frame_executable_offset: int
    frame_previous_offset: int
    frame_funcobj_offset: int
    frame_globals_offset: int
    frame_builtins_offset: int
    frame_locals_offset: int
    frame_frame_obj_offset: int
    frame_instr_ptr_offset: int
    frame_stackpointer_offset: int
    frame_tlbc_index_offset: int
    frame_localsplus_offset: int
    function_globals_offset: int
    function_builtins_offset: int
    function_vectorcall_offset: int
    function_default_vectorcall_addr: int
    function_rt_vectorcall_addr: int
    tlbc_size_offset: int
    tlbc_entries_offset: int
    code_state_status_offset: int
    code_state_tier_up_at_offset: int
    code_state_direct_offset: int
    code_state_entry_offset: int
    code_state_fast_direct_offset: int
    code_state_fast_gen_offset: int
    code_state_fast_frameless_offset: int
    code_state_fast_unboxed_offset: int
    unboxed_target_entry_offset: int
    unboxed_target_sig_offset: int
    code_state_generation_offset: int
    code_state_exact_args_offset: int
    code_state_direct_args_offset: int
    code_state_code_offset: int
    code_state_framesize_offset: int
    code_state_nlocalsplus_offset: int
    code_extra_offset: int
    code_extra_index: int
    code_extra_index_addr: int
    code_extra_size_offset: int
    code_extra_entries_offset: int
    code_bytecode_offset: int
    code_tlbc_offset: int
    tstate_interp_offset: int
    tstate_exc_info_offset: int
    tstate_tid_offset: int
    interp_monitors_offset: int
    monitoring_local_size: int
    own_monitors_addr: int
    clean_ivers_addr: int
    gen_type_addr: int
    coro_type_addr: int
    gen_frame_state_offset: int
    gen_iframe_offset: int
    gen_exc_state_offset: int
    exc_previous_item_offset: int
    stackref_none: int
    yield_tag: int
    yield_from_tag: int
    frame_created: int
    frame_suspended: int
    frame_suspended_yield_from: int
    frame_suspended_yield_from_locked: int
    frame_executing: int
    frame_cleared: int
    tstate_generator_return_kind_offset: int
    generator_return: int
    generator_yield: int
    tstate_last_profiled_frame_offset: int
    tstate_last_profiled_frame_seq_offset: int
    code_optimized_flags: int
    code_state_ready: int
    code_state_failed: int
    live_generation_addr: int
    deopt_sentinel: int
    stackref_null: int
    stackref_tag_refcnt: int
    stackref_tag_bits: int
    generator_flags: int
    tcs_fast_table_addr: int
    tcs_fast_slots: int
    tcs_get_slow_addr: int
    tcs_grow_addr: int
    tcs_tstate_offset: int
    tcs_slots_offset: int
    tcs_depth_offset: int
    tcs_cap_offset: int
    tcs_fl_state_offset: int
    tcs_fl_depth_mask: int
    tcs_fl_epoch_shift: int


_LAYOUT: list[Layout] = []
_LAYOUT_LOCK = threading.Lock()


def layout() -> Layout:
    if _LAYOUT:
        return _LAYOUT[0]
    made = Layout(**_rt.get_entry_layout())
    if made.code_extra_index >= 1 << 63:
        return made  # (asked before any install: the runtime has no place in a code's extras yet)
    with _LAYOUT_LOCK:
        if not _LAYOUT:
            _LAYOUT.append(made)
        return _LAYOUT[0]


def has_direct_entry(code: types.CodeType) -> bool:
    """
    Whether `code` may be entered through the direct entry: not a generator's code (its call makes the generator,
    not a frame to run), a function's own (fast locals), its arguments simply its first locals (positional plus
    any keyword-only parameters, bound at compile time by `CALL_BOUND`), itself one of the objects the collector
    alone frees (the frame's reference to it is then no count).
    """

    lay = layout()
    facts = _rt.direct_entry_facts(code)
    flags = facts['flags']
    return not (
        flags & lay.generator_flags or
        flags & lay.code_optimized_flags != lay.code_optimized_flags or
        facts['direct_args'] < 0 or
        facts['direct_args'] != facts['argcount'] + facts['kwonlyargcount'] or
        not facts['deferred']
    )


def emit_code_local_monitors_check(
        b: ta.Any,
        cont: ta.Callable[..., str],
        tstate: ta.Any,
        code_id: int,
        helper_fn: ta.Any,
        on_active_lbl: str,
        *,
        eval_breaker: ta.Any = None,
        ok_cold: bool = False,
) -> None:
    """
    Emit a lock-free check that `code_id` has no active `sys.monitoring.set_local_events` tools, jumping to
    `on_active_lbl` if any local monitor is active (or on contended cold fallback).
    """

    obj = object_layout()
    # Relaxed null check on the hot path avoids an arm64 `ldar` acquire barrier + `add` when `_co_monitoring` is
    # NULL (99.9%+ of calls); the cold non-NULL path re-acquires `_co_monitoring` before reading `local_tools`.
    mon = b.load(b.copy(code_id + obj.code_monitoring_offset), ty=Ty.L, atomic='relaxed')
    mon_ok = cont(cold=ok_cold)
    has_mon = cont(cold=True)
    chk_ver = cont(cold=True)
    ver_ok = cont(cold=True)
    has_mon_slow = cont(cold=True)
    b.jnz(b.cmp('ceql', mon, 0, ty=Ty.W), mon_ok, has_mon)

    b.block(has_mon, cold=True)
    mon_acq = b.load(b.copy(code_id + obj.code_monitoring_offset), ty=Ty.L, op='ldarl')
    civ = b.load(b.copy(code_id + obj.code_instrumentation_version_offset), ty=Ty.L, op='ldarl')
    b.jnz(b.cmp('ceql', civ, 0, ty=Ty.W), has_mon_slow, chk_ver)

    b.block(chk_ver, cold=True)
    eb = (
        eval_breaker
        if eval_breaker is not None else
        b.load(b.add(tstate, obj.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
    )
    tv = b.and_(eb, ScalarConst(~obj.eval_events_mask))
    b.jnz(b.cmp('ceql', civ, tv, ty=Ty.W), ver_ok, has_mon_slow)

    b.block(ver_ok, cold=True)
    active = b.or_(
        b.load(b.add(mon_acq, obj.monitoring_local_tools_offset), ty=Ty.L),
        b.load(b.add(mon_acq, obj.monitoring_local_tools_offset + 8), ty=Ty.L),
    )
    b.jnz(b.cmp('ceql', active, 0, ty=Ty.W), mon_ok, on_active_lbl)

    b.block(has_mon_slow, cold=True)
    mon_active = check.not_none(b.call(
        helper_fn, [(Ty.L, tstate), (Ty.L, b.copy(code_id))], ty=Ty.W))
    b.jnz(b.cmp('ceqw', mon_active, 0, ty=Ty.W), mon_ok, on_active_lbl)

    b.block(mon_ok, cold=ok_cold)


def _emit_tcs_get(
        b: FunctionBuilder,
        lay: Layout,
        tstate: ta.Any,
        tcs_home: ta.Any,
        tag: str,
        idx: ta.Any = None,
) -> ta.Any:
    """Resolve this thread's `ThreadCodeState *` (Design A) via the lock-free fast table or C slow path."""

    if idx is None:
        idx = b.load(b.add(tstate, lay.tstate_tlbc_index_offset), ty=Ty.L, op='loadsw')
    b.jnz(b.cmp('cultl', idx, lay.tcs_fast_slots, ty=Ty.W), f'{tag}_tcs_fast', f'{tag}_tcs_slow')
    b.block(f'{tag}_tcs_fast')
    tcs_cand = b.load(b.add(b.copy(lay.tcs_fast_table_addr), b.mul(idx, 8)), op='ldarl')
    b.jnz(b.cmp('cnel', tcs_cand, 0, ty=Ty.W), f'{tag}_tcs_chk', f'{tag}_tcs_slow')
    b.block(f'{tag}_tcs_chk')
    b.jnz(
        b.cmp('ceql', b.load(b.add(tcs_cand, lay.tcs_tstate_offset), atomic='relaxed'), tstate, ty=Ty.W),
        f'{tag}_tcs_hit',
        f'{tag}_tcs_slow',
    )
    b.block(f'{tag}_tcs_hit')
    b.store(tcs_cand, tcs_home)
    b.jmp(f'{tag}_tcs_done')
    b.block(f'{tag}_tcs_slow', cold=True)
    tcs_s = check.not_none(b.call(b.copy(lay.tcs_get_slow_addr), [(Ty.L, tstate)], ty=Ty.L))
    b.store(tcs_s, tcs_home)
    b.jmp(f'{tag}_tcs_done')
    b.block(f'{tag}_tcs_done')
    return b.load(tcs_home)


def _emit_tcs_push_code(
        b: FunctionBuilder,
        lay: Layout,
        tcs: ta.Any,
        body: ta.Any,
        slots_home: ta.Any,
        tag: str,
) -> ta.Any:
    """Push `body` onto `tcs->slots` and release-publish `tcs->depth = prev_d + 1`. Returns `prev_d`."""

    depth_at = b.add(tcs, lay.tcs_depth_offset)
    prev_d = b.load(depth_at, atomic='relaxed')
    slots = b.load(b.add(tcs, lay.tcs_slots_offset), atomic='relaxed')
    cap = b.load(b.add(tcs, lay.tcs_cap_offset), atomic='relaxed')
    b.store(slots, slots_home)
    b.jnz(b.cmp('cultl', prev_d, cap, ty=Ty.W), f'{tag}_tcs_pstore', f'{tag}_tcs_pgrow')
    b.block(f'{tag}_tcs_pgrow', cold=True)
    grown = check.not_none(b.call(b.copy(lay.tcs_grow_addr), [(Ty.L, tcs)], ty=Ty.L))
    b.store(grown, slots_home)
    b.jmp(f'{tag}_tcs_pstore')
    b.block(f'{tag}_tcs_pstore')
    slots2 = b.load(slots_home)
    b.store(body, b.add(slots2, b.mul(prev_d, 8)), atomic='relaxed')
    b.store(b.add(prev_d, 1), depth_at, op='stlrl')
    return prev_d


def _emit_tcs_pop_code(b: FunctionBuilder, lay: Layout, tcs: ta.Any, prev_d: ta.Any) -> None:
    b.store(prev_d, b.add(tcs, lay.tcs_depth_offset), op='stlrl')


def _emit_tcs_fl_enter(b: FunctionBuilder, lay: Layout, tcs: ta.Any) -> ta.Any:
    fl_state_at = b.add(tcs, lay.tcs_fl_state_offset)
    prev_s = b.load(fl_state_at, atomic='relaxed')
    b.store(b.add(prev_s, 1), fl_state_at, op='stlrl')
    return prev_s


def _emit_tcs_fl_exit(b: FunctionBuilder, lay: Layout, tcs: ta.Any, prev_s: ta.Any) -> None:
    is_zero = b.cmp('ceql', b.and_(prev_s, ScalarConst(lay.tcs_fl_depth_mask)), 0, ty=Ty.L)
    next_s = b.add(prev_s, b.shl(is_zero, lay.tcs_fl_epoch_shift))
    b.store(next_s, b.add(tcs, lay.tcs_fl_state_offset), op='stlrl')


class _DirectEntryBuilder:
    """Short-lived MIR builder for one direct-entry stub (`known`, `found`, `bound`, or `vec`)."""

    def __init__(self, helpers: ta.Mapping[str, int], mode: str) -> None:
        self.helpers = helpers
        self.lay = layout()
        self.obj = object_layout()
        self.mode = mode
        self.found = mode == 'found'
        self.bound = mode == 'bound'
        self.vec = mode == 'vec'
        stub_name = {'known': CALL_KNOWN, 'found': CALL_FOUND, 'bound': CALL_BOUND, 'vec': CALL_VEC}[mode]
        names = (
            ['tstate', 'caller', 'window', 'oparg', 'tid']
            if (self.found or self.vec) else
            ['tstate', 'caller', 'window', 'oparg', 'state', 'tid']
        )
        self.b = FunctionBuilder(stub_name, ret=Ty.L, params=[(Ty.L, n) for n in names])
        self.params = {n: self.b.param(n) for n in names}
        self.tstate = self.params['tstate']
        self.caller = self.params['caller']
        self.window = self.params['window']
        self.tid = self.params['tid']
        self._count = 0

        self.b.block('start')
        self.here = self.b.alloc8(8)  # a word of this code's own machine frame: where the machine stack has got to
        self.bytecode_home = self.b.alloc8(8)
        self.cursor = self.b.alloc8(8)  # (the loops over the arguments and the locals: where each has got to)
        self.tcs_home = self.b.alloc8(8)
        self.tcs_slots_home = self.b.alloc8(8)
        self.fl_prev_d_home: ta.Any = None
        self.func_home: ta.Any = None
        self.self_home: ta.Any = None
        self.defaults_home: ta.Any = None
        self.first_def_home: ta.Any = None
        self.given_bytes_home: ta.Any = None
        self.fl_res_home: ta.Any = None
        self.fl_first_home: ta.Any = None
        self.fl_rest_home: ta.Any = None
        self.src_args_home: ta.Any = None
        self.dst_base_home: ta.Any = None
        self.loop_bytes_home: ta.Any = None

        if self.found or self.vec:
            self.func_home = self.b.alloc8(8)
            self.self_home = self.b.alloc8(8)
            self.defaults_home = self.b.alloc8(8)
            self.first_def_home = self.b.alloc8(8)
            self.given_bytes_home = self.b.alloc8(8)
            self.fl_res_home = self.b.alloc8(8)
            self.fl_prev_d_home = self.b.alloc8(8)
            self.fl_first_home = self.b.alloc8(8)
            self.fl_rest_home = self.b.alloc8(8)

        if self.bound:
            self.fl_res_home = self.b.alloc8(8)
            self.fl_prev_d_home = self.b.alloc8(8)

        if self.found:
            self.src_args_home = self.b.alloc8(8)
            self.dst_base_home = self.b.alloc8(8)
            self.loop_bytes_home = self.b.alloc8(8)

    def _must(self, flag: ta.Any) -> None:
        """Go on where `flag` is set; where it is not the call is the runtime's (nothing has been touched yet)."""

        self._count += 1
        on = f'ok{self._count}'
        self.b.jnz(flag, on, 'not_taken')
        self.b.block(on)

    def _emit_fl_arity_tree(self, given: ta.Any) -> None:
        b = self.b
        b.block('fl_dispatch')
        b.jnz(b.cmp('culel', given, 3, ty=Ty.W), 'fl_le3', 'fl_gt3')
        b.block('fl_le3')
        b.jnz(b.cmp('culel', given, 2, ty=Ty.W), 'fl_le2', 'fl_call_3')
        b.block('fl_le2')
        b.jnz(b.cmp('ceql', given, 1, ty=Ty.W), 'fl_call_1', 'fl_call_2')
        b.block('fl_gt3')
        b.jnz(b.cmp('culel', given, 5, ty=Ty.W), 'fl_45', 'fl_67')
        b.block('fl_45')
        b.jnz(b.cmp('ceql', given, 4, ty=Ty.W), 'fl_call_4', 'fl_call_5')
        b.block('fl_67')
        b.jnz(b.cmp('ceql', given, 6, ty=Ty.W), 'fl_call_6', 'fl_call_7')

    def _emit_resolve_callable(self) -> tuple[ta.Any, ta.Any, ta.Any]:
        b, lay, obj = self.b, self.lay, self.obj
        function_ref = b.load(self.window)
        function = b.and_(function_ref, ~lay.stackref_tag_refcnt)
        if not (self.found or self.vec):
            return function_ref, function, self.params['state']

        # Do not mutate `window` before committing so frameless calls avoid PyMethod expansion refcount churn
        # and `not_taken` always passes the exact original window/buffer to the C runtime.
        b.store(function, self.func_home)
        b.store(0, self.self_home)
        tp = b.load(b.add(function, obj.ob_type_offset))
        b.jnz(b.cmp('ceql', tp, obj.function_type_addr, ty=Ty.W), 'is_func', 'maybe_method')
        b.block('maybe_method')
        self._must(b.cmp('ceql', tp, obj.method_type_addr, ty=Ty.W))
        if self.found:
            self._must(b.cmp('ceql', b.load(b.add(self.window, 8)), lay.stackref_null, ty=Ty.W))
        im_func = b.load(b.add(function, obj.method_func_offset))
        self._must(b.cmp('ceql', b.load(b.add(im_func, obj.ob_type_offset)), obj.function_type_addr, ty=Ty.W))
        b.store(im_func, self.func_home)
        b.store(b.load(b.add(function, obj.method_self_offset)), self.self_home)
        b.jmp('is_func')
        b.block('is_func')
        function = b.load(self.func_home)
        extra = b.load(b.add(b.load(b.add(function, obj.function_code_offset)), lay.code_extra_offset), op='ldarl')
        self._must(b.cmp('cnel', extra, 0, ty=Ty.W))
        self._must(b.cmp('cugtl', b.load(b.add(extra, lay.code_extra_size_offset)), lay.code_extra_index, ty=Ty.W))
        state = b.load(b.add(extra, lay.code_extra_entries_offset + lay.code_extra_index * 8))
        self._must(b.cmp('cnel', state, 0, ty=Ty.W))
        return function_ref, function, state

    def _emit_check_fast_direct_and_vc(self, function: ta.Any, state: ta.Any) -> ta.Any:
        b, lay = self.b, self.lay
        # Combined READY && direct != 0 && entry != 0 && tier_up_at == 0 && live session check in a single load.
        # For `bound`/`found`/`vec` (which try the frameless fast path first), probe relaxed here so the frameless
        # fast path pays only one `ldar` (on `fast_frameless_entry`); `build_mir` re-acquires `fast_direct_entry`
        # on the framed fallback path.
        if self.bound or self.found or self.vec:
            body = b.load(b.add(state, lay.code_state_fast_direct_offset), atomic='relaxed')
        else:
            body = b.load(b.add(state, lay.code_state_fast_direct_offset), op='ldarl')
        self._must(b.cmp('cnel', body, 0, ty=Ty.W))

        # the function is called by pushing its frame: its vectorcall is the one every function is made with, or the
        # one this runtime gives it in a session with no hook (PyFunction_SetVectorcall is honoured)
        vectorcall = b.load(b.add(function, lay.function_vectorcall_offset), atomic='relaxed')
        b.jnz(b.cmp('ceql', vectorcall, lay.function_default_vectorcall_addr, ty=Ty.W), 'plain', 'given')
        b.block('given')
        self._must(b.cmp('ceql', vectorcall, lay.function_rt_vectorcall_addr, ty=Ty.W))
        b.jmp('plain')
        b.block('plain')
        return body

    def _emit_bound_args(self, function: ta.Any, state: ta.Any) -> ta.Any:
        b, lay = self.b, self.lay
        given = b.and_(self.params['oparg'], ScalarConst(0xFFFFFFFF))
        want = b.load(b.add(state, lay.code_state_direct_args_offset), ty=Ty.L, op='loadsw')
        self._must(b.cmp('ceql', want, given, ty=Ty.W))
        fl = b.load(b.add(state, lay.code_state_fast_frameless_offset), op='ldarl')
        b.jnz(b.cmp('cnel', fl, 0, ty=Ty.W), 'fl_check_arity', 'args_checked')
        b.block('fl_check_arity')
        b.jnz(b.cmp('culel', given, 7, ty=Ty.W), 'fl_check_breaker', 'args_checked')
        b.block('fl_check_breaker')
        self._must(b.cmp(
            'ceql',
            b.load(b.add(self.tstate, lay.tstate_eval_breaker_offset), atomic='relaxed'),
            b.load(lay.clean_ivers_addr, atomic='relaxed'),
            ty=Ty.W))
        fl_tcs = _emit_tcs_get(b, lay, self.tstate, self.tcs_home, 'fl')
        b.store(_emit_tcs_fl_enter(b, lay, fl_tcs), self.fl_prev_d_home)
        b.jnz(b.cmp('ceql', given, 0, ty=Ty.W), 'fl_call_0', 'fl_dispatch')
        self._emit_fl_arity_tree(given)
        for arity in range(8):
            b.block(f'fl_call_{arity}')
            fl_cargs: list[tuple[Ty, ta.Any]] = [(Ty.L, self.tstate), (Ty.L, function), (Ty.L, self.tid)]
            for idx_a in range(arity):
                fl_cargs.append((Ty.L, b.and_(b.load(b.add(self.window, 8 * (idx_a + 1))), ~lay.stackref_tag_refcnt)))
            fl_rb = check.not_none(b.call(fl, fl_cargs, ty=Ty.L))
            b.store(fl_rb, self.fl_res_home)
            b.jmp('fl_after')
        b.block('fl_after')
        _emit_tcs_fl_exit(b, lay, b.load(self.tcs_home), b.load(self.fl_prev_d_home))
        fl_res = b.load(self.fl_res_home)
        b.jnz(b.cmp('cugtl', fl_res, 4, ty=Ty.W), 'fl_ok', 'fl_slow')
        b.block('fl_ok')
        b.ret(fl_res)
        b.block('fl_slow', cold=True)
        b.jnz(b.cmp('ceql', fl_res, 2, ty=Ty.W), 'args_checked', 'fl_resume')
        b.block('fl_resume', cold=True)
        b.ret(check.not_none(b.call(
            b.copy(self.helpers['hir_frameless_finish']), [(Ty.L, self.tstate), (Ty.L, self.caller)], ty=Ty.L)))
        b.block('args_checked')
        return b.add(self.window, 8)

    def _emit_fl_finish_found_vec(self) -> None:
        b, lay = self.b, self.lay
        b.block('fl_after')
        _emit_tcs_fl_exit(b, lay, b.load(self.tcs_home), b.load(self.fl_prev_d_home))
        fl_res = b.load(self.fl_res_home)
        b.jnz(b.cmp('cugtl', fl_res, 4, ty=Ty.W), 'fl_ok', 'fl_slow')
        b.block('fl_ok')
        if self.vec:
            b.ret(fl_res)
        else:
            b.store(self.window, b.add(self.caller, lay.frame_stackpointer_offset))
            b.jmp('fl_close_window')
        b.block('fl_slow', cold=True)
        b.jnz(b.cmp('ceql', fl_res, 2, ty=Ty.W), 'args_checked', 'fl_resume')
        b.block('fl_resume', cold=True)
        if self.found:
            b.store(self.window, b.add(self.caller, lay.frame_stackpointer_offset))
        fl_r2 = check.not_none(b.call(
            b.copy(self.helpers['hir_frameless_finish']), [(Ty.L, self.tstate), (Ty.L, self.caller)], ty=Ty.L))
        if self.vec:
            b.ret(fl_r2)
        else:
            b.store(fl_r2, self.fl_res_home)
            b.jmp('fl_close_window')
            b.block('fl_close_window')
            w_end = b.add(self.window, b.mul(b.add(b.and_(self.params['oparg'], ScalarConst(0xFFFFFFFF)), 2), 8))
            b.store(w_end, self.cursor)
            b.jmp('fl_close_next')
            b.block('fl_close_next')
            w_slot = b.load(self.cursor)
            b.jnz(b.cmp('cugtl', w_slot, self.window, ty=Ty.W), 'fl_close_one', 'fl_close_done')
            b.block('fl_close_one')
            w_below = b.sub(w_slot, 8)
            b.store(w_below, self.cursor)
            b.emit(SrXClose(None, (b.load(w_below), self.tid)))
            b.jmp('fl_close_next')
            b.block('fl_close_done')
            b.ret(b.load(self.fl_res_home))

    def _emit_found_vec_frameless(
            self,
            function: ta.Any,
            state: ta.Any,
            given: ta.Any,
            has_self: ta.Any,
    ) -> None:
        b, lay = self.b, self.lay
        # Frameless register-passing fast path for exact-arg dynamic CALL / CALL_VEC calls (`body != 0` already
        # guarantees `has_direct_entry(code)`, excluding generators/coroutines/varargs/varkw).
        b.block('exact_args_ok')
        fl = b.load(b.add(state, lay.code_state_fast_frameless_offset), op='ldarl')
        b.jnz(b.cmp('cnel', fl, 0, ty=Ty.W), 'fl_check_arity', 'args_checked')
        b.block('fl_check_arity')
        b.jnz(b.cmp('culel', given, 7, ty=Ty.W), 'fl_check_breaker', 'args_checked')
        b.block('fl_check_breaker')
        self._must(b.cmp(
            'ceql',
            b.load(b.add(self.tstate, lay.tstate_eval_breaker_offset), atomic='relaxed'),
            b.load(lay.clean_ivers_addr, atomic='relaxed'),
            ty=Ty.W))
        fl_tcs = _emit_tcs_get(b, lay, self.tstate, self.tcs_home, 'fl')
        b.store(_emit_tcs_fl_enter(b, lay, fl_tcs), self.fl_prev_d_home)
        b.jnz(b.cmp('ceql', given, 0, ty=Ty.W), 'fl_call_0', 'fl_prep_args')
        b.block('fl_prep_args')
        fl_mself = b.load(self.self_home)
        b.jnz(b.cmp('cnel', fl_mself, 0, ty=Ty.W), 'fl_arg_method', 'fl_arg_plain')
        b.block('fl_arg_method')
        b.store(fl_mself, self.fl_first_home)
        b.store(b.add(self.window, 8) if self.found else self.window, self.fl_rest_home)
        b.jmp('fl_dispatch')
        b.block('fl_arg_plain')
        fl_pargs = b.add(self.window, 8) if self.vec else b.sub(b.add(self.window, 16), b.mul(has_self, 8))
        b.store(b.and_(b.load(fl_pargs), ~lay.stackref_tag_refcnt), self.fl_first_home)
        b.store(fl_pargs, self.fl_rest_home)
        b.jmp('fl_dispatch')
        self._emit_fl_arity_tree(given)
        for arity in range(8):
            b.block(f'fl_call_{arity}')
            fl_cargs: list[tuple[Ty, ta.Any]] = [(Ty.L, self.tstate), (Ty.L, function), (Ty.L, self.tid)]
            if arity >= 1:
                fl_cargs.append((Ty.L, b.load(self.fl_first_home)))
            if arity >= 2:
                fl_rb = b.load(self.fl_rest_home)
                for idx_a in range(1, arity):
                    fl_cargs.append((Ty.L, b.and_(b.load(b.add(fl_rb, 8 * idx_a)), ~lay.stackref_tag_refcnt)))
            fl_r = check.not_none(b.call(fl, fl_cargs, ty=Ty.L))
            b.store(fl_r, self.fl_res_home)
            b.jmp('fl_after')
        self._emit_fl_finish_found_vec()

    def _emit_args_check(self, function: ta.Any, state: ta.Any) -> ta.Any:
        b, lay, obj = self.b, self.lay, self.obj
        if self.bound:
            return self._emit_bound_args(function, state)

        if self.found or self.vec:
            has_self = (
                b.cmp('cnel', b.load(self.self_home), 0, ty=Ty.L)
                if self.vec else
                b.or_(
                    b.cmp('cnel', b.load(self.self_home), 0, ty=Ty.L),
                    b.cmp('cnel', b.load(b.add(self.window, 8)), lay.stackref_null, ty=Ty.L),
                )
            )
            given = b.add(b.and_(self.params['oparg'], ScalarConst(0xFFFFFFFF)), has_self)
            exact = b.load(b.add(state, lay.code_state_exact_args_offset), ty=Ty.L, op='loadsw')
            self._must(b.cmp('csgel', exact, 0, ty=Ty.W))
            self._must(b.cmp('cslel', given, exact, ty=Ty.W))
            b.store(b.mul(given, 8), self.given_bytes_home)
            b.store(0, self.defaults_home)
            b.jnz(b.cmp('ceql', given, exact, ty=Ty.W), 'exact_args_ok', 'need_defaults')
            b.block('need_defaults', cold=True)
            missing = b.sub(exact, given)
            defaults = b.load(b.add(function, obj.function_defaults_offset))
            self._must(b.cmp('cnel', defaults, 0, ty=Ty.W))
            ndefaults = b.load(b.add(defaults, obj.var_size_offset))
            self._must(b.cmp('cslel', missing, ndefaults, ty=Ty.W))
            b.store(defaults, self.defaults_home)
            b.store(b.sub(ndefaults, missing), self.first_def_home)
            b.jmp('args_checked')

            self._emit_found_vec_frameless(function, state, given, has_self)
            b.block('args_checked')
            return b.add(self.window, 8) if self.vec else b.sub(b.add(self.window, 16), b.mul(has_self, 8))

        # the arguments are exactly the parameters - the self slot counted, filled or not as it is found
        has_self = b.cmp('cnel', b.load(b.add(self.window, 8)), lay.stackref_null, ty=Ty.L)
        # a C int: upper half is anything
        given = b.add(b.and_(self.params['oparg'], ScalarConst(0xFFFFFFFF)), has_self)
        want = b.load(b.add(state, lay.code_state_exact_args_offset), ty=Ty.L, op='loadsw')
        self._must(b.cmp('ceql', want, given, ty=Ty.W))
        return b.sub(b.add(self.window, 16), b.mul(has_self, 8))

    def _emit_monitors_and_bytecode(self, state: ta.Any) -> tuple[ta.Any, ta.Any, ta.Any]:
        b, lay, obj = self.b, self.lay, self.obj
        code = b.load(b.add(state, lay.code_state_code_offset))

        # Global monitoring clean and no pending eval-breaker events in one compare against `paal_rt_clean_ivers`.
        # Checking this first proves `eb` already has all `_PY_EVAL_EVENTS_MASK` bits clear (`eb == thread_ver`).
        eb = b.load(b.add(self.tstate, lay.tstate_eval_breaker_offset), atomic='relaxed')
        self._must(b.cmp('ceql', eb, b.load(lay.clean_ivers_addr, atomic='relaxed'), ty=Ty.W))

        # Nothing watches this code's own events (`sys.monitoring.set_local_events`). Probe `_co_monitoring` relaxed
        # on the hot path (`NULL` -> skip without barrier) and acquire-reload on the cold non-NULL path.
        monitoring = b.load(b.add(code, obj.code_monitoring_offset), atomic='relaxed')
        b.jnz(b.cmp('ceql', monitoring, 0, ty=Ty.W), 'no_table', 'has_table')
        b.block('has_table', cold=True)
        mon_acq = b.load(b.add(code, obj.code_monitoring_offset), op='ldarl')
        civ = b.load(b.add(code, obj.code_instrumentation_version_offset), op='ldarl')
        b.jnz(b.cmp('ceql', civ, 0, ty=Ty.W), 'has_table_slow', 'has_table_ver')
        b.block('has_table_ver', cold=True)
        b.jnz(b.cmp('ceql', civ, eb, ty=Ty.W), 'has_table_fast', 'has_table_slow')
        b.block('has_table_fast', cold=True)
        tools = b.add(mon_acq, obj.monitoring_local_tools_offset)
        active = b.or_(b.load(tools), b.load(b.add(tools, 8)))
        self._must(b.cmp('ceql', active, 0, ty=Ty.W))
        b.jmp('no_table')
        b.block('has_table_slow', cold=True)
        mon_active = check.not_none(b.call(
            b.copy(self.helpers['ll_code_local_monitors_active']), [(Ty.L, self.tstate), (Ty.L, code)], ty=Ty.W))
        self._must(b.cmp('ceqw', mon_active, 0, ty=Ty.W))
        b.jmp('no_table')
        b.block('no_table')

        # This thread's copy of the bytecode. Index 0 uses the code's inline `co_code_adaptive`; worker threads read
        # their entry from `co_tlbc` with an acquire load matching `_PyCode_GetTLBCArray`.
        index = b.load(b.add(self.tstate, lay.tstate_tlbc_index_offset), ty=Ty.L, op='loadsw')
        b.jnz(index, 'other_thread', 'main_thread')
        b.block('main_thread')
        b.store(b.add(code, lay.code_bytecode_offset), self.bytecode_home)
        b.jmp('have_bytecode')
        b.block('other_thread')
        table = b.load(b.add(code, lay.code_tlbc_offset), op='ldarl')
        self._must(b.cmp('csltl', index, b.load(b.add(table, lay.tlbc_size_offset)), ty=Ty.W))
        copy = b.load(b.add(b.add(table, lay.tlbc_entries_offset), b.mul(index, 8)))
        self._must(b.cmp('cnel', copy, 0, ty=Ty.W))
        b.store(copy, self.bytecode_home)
        b.jmp('have_bytecode')
        b.block('have_bytecode')
        return code, index, b.load(self.bytecode_home)

    def _emit_check_stack_room(self, frame_bytes: ta.Any) -> tuple[ta.Any, ta.Any, ta.Any, ta.Any]:
        b, lay = self.b, self.lay
        # room: on the data stack (_PyThreadState_HasStackSpace: no stack at all is top and limit both NULL), on the
        # machine stack (_Py_MakeRecCheck), in the Python depth (_Py_EnterRecursivePy - whose error is the runtime's)
        frame = b.load(b.add(self.tstate, lay.tstate_datastack_top_offset))
        top = b.add(frame, frame_bytes)
        self._must(b.cmp('cultl', top, b.load(b.add(self.tstate, lay.tstate_datastack_limit_offset)), ty=Ty.W))
        # (a frame at the base of its chunk gives the chunk back when it goes - _PyThreadState_PopFrame: the runtime's)
        chunk = b.load(b.add(self.tstate, lay.tstate_datastack_chunk_offset))
        self._must(b.cmp('cnel', frame, b.add(chunk, lay.stack_chunk_data_offset), ty=Ty.W))
        self._must(b.cmp('cugel', self.here, b.load(b.add(self.tstate, lay.tstate_c_stack_soft_limit_offset)), ty=Ty.W))
        depth_at = b.add(self.tstate, lay.tstate_py_recursion_remaining_offset)
        depth = b.load(depth_at, ty=Ty.W)
        self._must(b.cmp('csgtw', depth, 0, ty=Ty.W))
        return frame, top, depth_at, depth

    def _emit_alloc_and_init_frame(
            self,
            function_ref: ta.Any,
            function: ta.Any,
            state: ta.Any,
            code: ta.Any,
            index: ta.Any,
            bytecode: ta.Any,
    ) -> tuple[ta.Any, ta.Any, ta.Any, ta.Any, ta.Any, ta.Any]:
        b, lay = self.b, self.lay
        # the frame's size, its locals and how many of them are the arguments, in bytes (fixed for the code's life)
        frame_bytes = b.mul(b.load(b.add(state, lay.code_state_framesize_offset), ty=Ty.L, op='loadsw'), 8)
        locals_bytes = b.mul(b.load(b.add(state, lay.code_state_nlocalsplus_offset), ty=Ty.L, op='loadsw'), 8)
        args_off = lay.code_state_direct_args_offset if self.bound else lay.code_state_exact_args_offset
        args_bytes = b.mul(b.load(b.add(state, args_off), ty=Ty.L, op='loadsw'), 8)

        frame, top, depth_at, depth = self._emit_check_stack_room(frame_bytes)

        # From here it is the call. The frame (_PyFrame_PushUnchecked, _PyFrame_Initialize): the function's reference
        # moves in from the window; the code's needs no count (it is one of those the collector alone frees).
        b.store(b.sub(depth, 1, ty=Ty.W), depth_at, ty=Ty.W)
        b.store(top, b.add(self.tstate, lay.tstate_datastack_top_offset))
        b.store(b.or_(code, lay.stackref_tag_refcnt), b.add(frame, lay.frame_executable_offset))
        b.store(self.caller, b.add(frame, lay.frame_previous_offset))
        if self.bound or self.vec:
            # `bound_buf` / `vec` holds borrowed stackrefs so call sites emit one store per arg (no per-arg SrNew).
            bound_fn_sr = b.tmp()
            b.emit(SrNew(bound_fn_sr, (function, self.tid)))
            b.store(bound_fn_sr, b.add(frame, lay.frame_funcobj_offset))
        elif self.found:
            f_mself = b.load(self.self_home)
            b.jnz(b.cmp('cnel', f_mself, 0, ty=Ty.W), 'fn_from_method', 'fn_from_window')
            b.block('fn_from_method')
            m_fn_sr = b.tmp()
            b.emit(SrNew(m_fn_sr, (function, self.tid)))
            b.store(m_fn_sr, b.add(frame, lay.frame_funcobj_offset))
            b.jmp('fn_stored')
            b.block('fn_from_window')
            b.store(function_ref, b.add(frame, lay.frame_funcobj_offset))
            b.jmp('fn_stored')
            b.block('fn_stored')
        else:
            b.store(function_ref, b.add(frame, lay.frame_funcobj_offset))

        b.store(b.load(b.add(function, lay.function_globals_offset)), b.add(frame, lay.frame_globals_offset))
        b.store(b.load(b.add(function, lay.function_builtins_offset)), b.add(frame, lay.frame_builtins_offset))
        b.store(0, b.add(frame, lay.frame_locals_offset))
        b.store(0, b.add(frame, lay.frame_frame_obj_offset))
        b.store(bytecode, b.add(frame, lay.frame_instr_ptr_offset))
        locals_at = b.add(frame, lay.frame_localsplus_offset)
        locals_end = b.add(locals_at, locals_bytes)
        b.store(locals_end, b.add(frame, lay.frame_stackpointer_offset))
        # (the thread's bytecode index; then return_offset, owner - the thread's is 0 - and visited, in one word)
        b.store(index, b.add(frame, lay.frame_tlbc_index_offset), ty=Ty.W)
        b.store(0, b.add(frame, lay.frame_tlbc_index_offset + 4), ty=Ty.W)
        return frame, locals_at, locals_end, locals_bytes, args_bytes, depth_at

    def _emit_fill_defaults_and_nulls(
            self,
            function_ref: ta.Any,
            frame: ta.Any,
            locals_at: ta.Any,
            locals_bytes: ta.Any,
            args_bytes: ta.Any,
            move_bytes: ta.Any,
    ) -> None:
        b, lay, obj = self.b, self.lay, self.obj
        if self.found or self.vec:
            b.store(move_bytes, self.cursor)
            defs_ptr = b.load(self.defaults_home)
            b.jnz(b.cmp('cnel', defs_ptr, 0, ty=Ty.W), 'fill_defaults', 'others')
            b.block('fill_defaults', cold=True)
            def_items = b.add(defs_ptr, obj.tuple_items_offset)
            def_start = b.mul(b.load(self.first_def_home), 8)
            b.jmp('default_loop')
            b.block('default_loop', cold=True)
            at = b.load(self.cursor)
            b.jnz(b.cmp('csltl', at, args_bytes, ty=Ty.W), 'default_one', 'others')
            b.block('default_one', cold=True)
            def_obj = b.load(b.add(def_items, b.add(def_start, b.sub(at, move_bytes))))
            def_sr = b.tmp()
            b.emit(SrNew(def_sr, (def_obj, self.tid)))
            b.store(def_sr, b.add(locals_at, at))
            b.store(b.add(at, 8), self.cursor)
            b.jmp('default_loop')
        else:
            b.jmp('others')

        b.block('others')
        at = b.load(self.cursor)
        b.jnz(b.cmp('csltl', at, locals_bytes, ty=Ty.W), 'other', 'filled')
        b.block('other')
        b.store(lay.stackref_null, b.add(locals_at, at))
        b.store(b.add(at, 8), self.cursor)
        b.jmp('others')
        b.block('filled')
        # the window is the callee's now: it leaves the caller's stack before anything can look
        if not (self.bound or self.vec):
            b.store(self.window, b.add(self.caller, lay.frame_stackpointer_offset))
        if self.found:
            b.jnz(b.cmp('cnel', b.load(self.self_home), 0, ty=Ty.W), 'close_method_ref', 'method_ref_done')
            b.block('close_method_ref')
            b.emit(SrXClose(None, (function_ref, self.tid)))
            b.jmp('method_ref_done')
            b.block('method_ref_done')
        b.store(frame, b.add(self.tstate, lay.tstate_current_frame_offset))

    def _emit_copy_args_and_locals(
            self,
            function_ref: ta.Any,
            frame: ta.Any,
            args: ta.Any,
            locals_at: ta.Any,
            locals_bytes: ta.Any,
            args_bytes: ta.Any,
    ) -> None:
        b, lay = self.b, self.lay
        # the arguments, each reference moved (or owned via SrNew in bound/vec mode); then defaults; then rest
        if self.vec:
            self_obj = b.load(self.self_home)
            b.jnz(b.cmp('cnel', self_obj, 0, ty=Ty.W), 'put_self', 'no_self')
            b.block('put_self')
            vec_self_sr = b.tmp()
            b.emit(SrNew(vec_self_sr, (self_obj, self.tid)))
            b.store(vec_self_sr, locals_at)
            b.jmp('no_self')
            b.block('no_self')
            dst_base = b.add(locals_at, b.mul(b.cmp('cnel', self_obj, 0, ty=Ty.L), 8))
            src_args = args
            loop_bytes = b.mul(b.and_(self.params['oparg'], ScalarConst(0xFFFFFFFF)), 8)
            move_bytes = b.load(self.given_bytes_home)
        elif self.found:
            self_obj = b.load(self.self_home)
            b.jnz(b.cmp('cnel', self_obj, 0, ty=Ty.W), 'put_self', 'no_self')
            b.block('put_self')
            found_self_sr = b.tmp()
            b.emit(SrNew(found_self_sr, (self_obj, self.tid)))
            b.store(found_self_sr, locals_at)
            b.store(b.add(self.window, 16), self.src_args_home)
            b.store(b.add(locals_at, 8), self.dst_base_home)
            b.store(b.mul(b.and_(self.params['oparg'], ScalarConst(0xFFFFFFFF)), 8), self.loop_bytes_home)
            b.jmp('args_prep_done')
            b.block('no_self')
            b.store(args, self.src_args_home)
            b.store(locals_at, self.dst_base_home)
            b.store(b.load(self.given_bytes_home), self.loop_bytes_home)
            b.jmp('args_prep_done')
            b.block('args_prep_done')
            src_args = b.load(self.src_args_home)
            dst_base = b.load(self.dst_base_home)
            loop_bytes = b.load(self.loop_bytes_home)
            move_bytes = b.load(self.given_bytes_home)
        else:
            src_args = args
            dst_base = locals_at
            move_bytes = args_bytes
            loop_bytes = move_bytes

        b.store(0, self.cursor)
        b.jmp('arguments')
        b.block('arguments')
        at = b.load(self.cursor)
        b.jnz(b.cmp('csltl', at, loop_bytes, ty=Ty.W), 'argument', 'after_arguments')
        b.block('argument')
        if self.bound or self.vec:
            arg_obj = b.and_(b.load(b.add(src_args, at)), ~lay.stackref_tag_refcnt)
            arg_sr = b.tmp()
            b.emit(SrNew(arg_sr, (arg_obj, self.tid)))
            b.store(arg_sr, b.add(dst_base, at))
        else:
            b.store(b.load(b.add(src_args, at)), b.add(dst_base, at))

        b.store(b.add(at, 8), self.cursor)
        b.jmp('arguments')
        b.block('after_arguments')
        self._emit_fill_defaults_and_nulls(function_ref, frame, locals_at, locals_bytes, args_bytes, move_bytes)

    def _emit_call_and_epilogue(
            self,
            body: ta.Any,
            frame: ta.Any,
            state: ta.Any,
            index: ta.Any,
            bytecode: ta.Any,
            locals_at: ta.Any,
            locals_end: ta.Any,
            depth_at: ta.Any,
    ) -> None:
        b, lay = self.b, self.lay
        tcs = _emit_tcs_get(b, lay, self.tstate, self.tcs_home, 'call', idx=index)
        prev_d = _emit_tcs_push_code(b, lay, tcs, body, self.tcs_slots_home, 'call')
        result = check.not_none(b.call(
            body,
            [(Ty.L, self.tstate), (Ty.L, frame), (Ty.L, state), (Ty.L, self.tid), (Ty.L, bytecode)],
            ty=Ty.L,
        ))
        _emit_tcs_pop_code(b, lay, tcs, prev_d)

        # the frame has finished running this code: its count of the Python depth first (as the runtime gives it back)
        b.store(b.add(b.load(depth_at, ty=Ty.W), 1, ty=Ty.W), depth_at, ty=Ty.W)
        b.jnz(b.cmp('ceql', result, lay.deopt_sentinel, ty=Ty.W), 'left', 'returned')

        b.block('returned')
        # A result, or NULL with the exception set and this frame in its traceback already. The frame comes off the
        # thread, and then is cleared - nothing a finalizer runs can reach it, or make a frame object of it, any more
        # (the runtime's paal_rt_clear_and_pop_frame, in its order). In line: where the frame is the thread's alone and
        # as deep as a returning function leaves it. Anything else is the runtime's.
        lpf_at = b.add(self.tstate, lay.tstate_last_profiled_frame_offset)
        b.jnz(b.cmp('ceql', b.load(lpf_at), frame, ty=Ty.W), 'upd_lpf', 'lpf_done')
        b.block('upd_lpf', cold=True)
        b.store(self.caller, lpf_at)
        seq_at = b.add(self.tstate, lay.tstate_last_profiled_frame_seq_offset)
        b.store(b.add(b.load(seq_at), 1), seq_at)
        b.jmp('lpf_done')
        b.block('lpf_done')
        b.store(self.caller, b.add(self.tstate, lay.tstate_current_frame_offset))
        # (compared, not branched on: a branch on a pointer tests its lower half)
        frame_object = b.load(b.add(frame, lay.frame_frame_obj_offset))
        b.jnz(b.cmp('ceql', frame_object, 0, ty=Ty.W), 'no_frame_object', 'runtime_clears')
        b.block('no_frame_object')
        sp = b.load(b.add(frame, lay.frame_stackpointer_offset))
        b.jnz(b.cmp('ceql', sp, locals_end, ty=Ty.W), 'clears', 'runtime_clears')
        b.block('clears')
        # the locals from the last to the first, then the function; the frame's memory given back last
        b.store(locals_end, self.cursor)
        b.jmp('clears_next')
        b.block('clears_next')
        slot = b.load(self.cursor)
        b.jnz(b.cmp('cugtl', slot, locals_at, ty=Ty.W), 'clears_one', 'cleared')
        b.block('clears_one')
        below = b.sub(slot, 8)
        b.store(below, self.cursor)
        b.emit(SrXClose(None, (b.load(below), self.tid)))
        b.jmp('clears_next')
        b.block('cleared')
        b.emit(SrXClose(None, (b.load(b.add(frame, lay.frame_funcobj_offset)), self.tid)))
        b.store(frame, b.add(self.tstate, lay.tstate_datastack_top_offset))
        b.ret(result)

        b.block('runtime_clears', cold=True)
        b.call(b.copy(self.helpers['hir_direct_leave']), [(Ty.L, self.tstate), (Ty.L, frame)], ty=None)
        b.ret(result)

        b.block('left', cold=True)
        # the code handed the frame to the interpreter, which finishes it and owns it from here
        b.ret(check.not_none(b.call(
            b.copy(self.helpers['hir_direct_deopt']),
            [(Ty.L, self.tstate), (Ty.L, frame), (Ty.L, state)],
            ty=Ty.L,
        )))

    def _emit_not_taken(self, state: ta.Any) -> None:
        b = self.b
        b.block('not_taken', cold=True)
        # the runtime's function, with what this was called with
        if self.found:
            b.ret(check.not_none(b.call(
                b.copy(self.helpers['rt_call_py']),
                [(Ty.L, self.tstate), (Ty.L, self.caller), (Ty.L, self.window), (Ty.L, self.params['oparg'])],
                ty=Ty.L,
            )))
        elif self.vec:
            b.ret(check.not_none(b.call(
                b.copy(self.helpers['rt_call_vec']),
                [(Ty.L, self.tstate), (Ty.L, self.caller), (Ty.L, self.window), (Ty.L, self.params['oparg'])],
                ty=Ty.L,
            )))
        elif self.bound:
            b.ret(check.not_none(b.call(
                b.copy(self.helpers['ll_call_bound']),
                [
                    (Ty.L, self.tstate),
                    (Ty.L, self.caller),
                    (Ty.L, self.window),
                    (Ty.L, self.params['oparg']),
                    (Ty.L, state),
                ],
                ty=Ty.L,
            )))
        else:
            b.ret(check.not_none(b.call(
                b.copy(self.helpers['ll_call_known']),
                [
                    (Ty.L, self.tstate),
                    (Ty.L, self.caller),
                    (Ty.L, self.window),
                    (Ty.L, self.params['oparg']),
                    (Ty.L, state),
                ],
                ty=Ty.L,
            )))

    def build_mir(self) -> ta.Any:
        function_ref, function, state = self._emit_resolve_callable()
        body = self._emit_check_fast_direct_and_vc(function, state)
        args = self._emit_args_check(function, state)
        if self.bound or self.found or self.vec:
            body = self.b.load(self.b.add(state, self.lay.code_state_fast_direct_offset), op='ldarl')
            self._must(self.b.cmp('cnel', body, 0, ty=Ty.W))
        code, index, bytecode = self._emit_monitors_and_bytecode(state)
        frame, locals_at, locals_end, locals_bytes, args_bytes, depth_at = self._emit_alloc_and_init_frame(
            function_ref,
            function,
            state,
            code,
            index,
            bytecode,
        )
        self._emit_copy_args_and_locals(function_ref, frame, args, locals_at, locals_bytes, args_bytes)
        self._emit_call_and_epilogue(body, frame, state, index, bytecode, locals_at, locals_end, depth_at)
        self._emit_not_taken(state)
        # (reference counts in line where the block is not cold, calls behind them: as the code this is an entry of)
        return legalize(self.b.fn, self.helpers, inline_refcounts='hot')

    def build(self, target: Target) -> bytes:
        return assemble(self.build_mir(), target.arch, cpu_caps=target.cpu_caps)


def _direct_entry(helpers: ta.Mapping[str, int], target: Target, *, mode: str) -> bytes:
    """
    The direct entry's machine code, in one of the three places it stands in - one of each for the process, for
    every code that can be entered this way (`has_direct_entry`):

        `known` - ll_call_known(tstate, caller, window, oparg, state), and tid
            at a site that has found the callable to be a function running that code with exact positional args;
        `found` - rt_call_py(tstate, caller, window, oparg), and tid
            at a dynamic CALL site: unwraps PyMethod_Type, finds code state, supports exact args + trailing defaults;
        `bound` - ll_call_bound(tstate, caller, bound_buf, nparams, state), and tid
            at a compile-time bound site (CALL_KW, defaults, kwonly, heap ctors): `bound_buf` holds `[func, args...]`
            on the C stack and `caller->stackpointer` is already popped below the original window.
    """

    return _DirectEntryBuilder(helpers, mode).build(target)


##
# The stub: one of the runtime's functions, as generated code that finds the generator's compiled code itself.
#
# A loop over a generator steps it through the runtime's generic step (ll_for_iter -> paal_rt_gen_resume), which
# asks everything again in C behind two prologues. The stub stands where that function stood - the same arguments,
# the same contract - and for a generator whose code is compiled does the work in line; anything else, and every
# "no" before anything is touched, is the runtime's function, called with what the stub was called with.
#
# It is made once for the process (it holds nothing of a session or of a code object: the code's state is found
# through the code, as paal_rt_find_code_state finds it) and is never freed.
#
# No caller's frame is at hand here to ask the trust rule of (lowering.calls), so what watches is asked as the
# runtime asks it: no tool but paal's own has events set for the interpreter as a whole, and none for the
# generator's code.
#
# A stub that turns out not to be for what it was called with costs a few dozen instructions more than the
# runtime's function alone would have. So a loop's step is the stub only where the profile has seen the loop made
# over a generator (the lifter's ForIter.generator).


# the names the entries and the stubs go by among a compile's helpers, where it has them
CALL_KNOWN = 'hir_call_known'
CALL_FOUND = 'hir_call_found'
CALL_BOUND = 'hir_call_bound'
CALL_VEC = 'hir_call_vec'
FOR_ITER_STUB = 'hir_for_iter_stub'
SEND_STUB = 'hir_send_stub'


class Stubs(ta.NamedTuple):
    mem: ta.Any    # the code memory they are in
    known: int     # the direct entry in ll_call_known's place (_direct_entry)
    found: int     # ... in rt_call_py's place: function/bound-method, defaults, code's state found
    bound: int     # ... in ll_call_bound's place: compile-time bound [func, args...] on C stack
    vec: int       # ... in rt_call_vec's place: dynamic borrowed [callable, args...] on C stack
    for_iter: int  # ll_for_iter's place: a generator resumed
    send: int      # ll_send's place: a generator resumed by SEND / yield from


_STUBS: list[Stubs] = []
_STUBS_LOCK = threading.Lock()


def build_stub_mirs(helpers: ta.Mapping[str, int], target: Target) -> tuple[tuple[str, ta.Any], ...]:
    """Build legalized MIR for all 6 process-wide entry & generator stubs without assembling."""

    _ = target
    return (
        ('known', _DirectEntryBuilder(helpers, 'known').build_mir()),
        ('found', _DirectEntryBuilder(helpers, 'found').build_mir()),
        ('bound', _DirectEntryBuilder(helpers, 'bound').build_mir()),
        ('vec', _DirectEntryBuilder(helpers, 'vec').build_mir()),
        ('for_iter', _for_iter_stub_mir(helpers)),
        ('send', _send_stub_mir(helpers)),
    )


def build_stubs_uninstalled(helpers: ta.Mapping[str, int], target: Target) -> Stubs:
    """Build the 6 direct-entry / generator stubs without installing them into `_STUBS`."""

    parts = [
        _direct_entry(helpers, target, mode='known'),
        _direct_entry(helpers, target, mode='found'),
        _direct_entry(helpers, target, mode='bound'),
        _direct_entry(helpers, target, mode='vec'),
        _for_iter_stub(helpers, target),
        _send_stub(helpers, target),
    ]
    starts = []
    size = 0
    for part in parts:
        size = -(-size // 64) * 64  # (each on a cache line of its own)
        starts.append(size)
        size += len(part)

    mem = _rt.CodeMemory(size, pool='stubs')
    for start, part in zip(starts, parts):
        mem.write(start, part)
    mem.make_executable()
    return Stubs(mem, *(mem.addr + start for start in starts))


def stubs(helpers: ta.Mapping[str, int], target: Target) -> Stubs:
    """The process's entries and stubs, made at the first call. `helpers`: the runtime's own functions, by name."""

    native = target.arch == get_native_target().arch
    with _STUBS_LOCK:
        if native and _STUBS:
            return _STUBS[0]
        lay = layout()
        built = build_stubs_uninstalled(helpers, target)

        # Do not cache stubs built before `paal.install()` reserves a co_extra index, or for a non-native arch:
        # otherwise future sessions would inherit stubs with `code_extra_index == -1` or foreign machine code.
        if native and lay.code_extra_index < (1 << 63):
            _STUBS.append(built)
        return built


class _Stub:
    """A stub being built: its checks, each going on or to `general` - the runtime's function."""

    def __init__(self, name: str, params: ta.Sequence[str], *, ret: Ty = Ty.L) -> None:
        self.ret = ret
        self.b = FunctionBuilder(name, ret=ret, params=[(Ty.L, p) for p in params])
        self.params = [self.b.param(p) for p in params]
        self._count = 0
        self.b.block('start')

    def must(self, flag: ta.Any) -> None:
        self._count += 1
        on = f'ok{self._count}'
        self.b.jnz(flag, on, 'general')
        self.b.block(on)

    def state_of(self, code: ta.Any) -> ta.Any:
        """The runtime's state of `code` (paal_rt_find_code_state, its loads plain: lowering.entries on why)."""

        b, lay = self.b, layout()
        extra = b.load(b.add(code, lay.code_extra_offset), op='ldarl')
        self.must(b.cmp('cnel', extra, 0, ty=Ty.W))
        self.must(b.cmp('cugtl', b.load(b.add(extra, lay.code_extra_size_offset)), lay.code_extra_index, ty=Ty.W))
        state = b.load(b.add(extra, lay.code_extra_entries_offset + lay.code_extra_index * 8))
        self.must(b.cmp('cnel', state, 0, ty=Ty.W))
        return state

    def finish_mir(self, helpers: ta.Mapping[str, int], general: str) -> ta.Any:
        b = self.b
        b.block('general', cold=True)
        b.ret(check.not_none(b.call(b.copy(helpers[general]), [(Ty.L, p) for p in self.params], ty=self.ret)))
        return legalize(b.fn, helpers, inline_refcounts='hot')

    def finish(self, helpers: ta.Mapping[str, int], target: Target, general: str) -> bytes:
        return assemble(self.finish_mir(helpers, general), target.arch)


class _ResumeChecks(ta.NamedTuple):
    frame: ta.Any
    state: ta.Any
    body: ta.Any
    depth_at: ta.Any
    depth: ta.Any
    index: ta.Any
    bytecode: ta.Any


def _gen_resume_checks(
        stub: _Stub,
        helpers: ta.Mapping[str, int],
        tstate: ta.Any,
        gen: ta.Any,
        here: ta.Any,
        bytecode_home: ta.Any,
) -> _ResumeChecks:
    """
    Shared native-resume precondition checks for a generator `gen` whose `gi_frame_state` has already been verified.
    Returns `(frame, state, body, depth_at, depth, bytecode)`.
    """

    b, lay, obj = stub.b, layout(), object_layout()
    frame = b.add(gen, lay.gen_iframe_offset)
    code = b.and_(b.load(b.add(frame, lay.frame_executable_offset)), ~lay.stackref_tag_refcnt)
    state = stub.state_of(code)
    # Combined READY && entry != 0 && tier_up_at == 0 && live session check in a single load:
    body = b.load(b.add(state, lay.code_state_fast_gen_offset), op='ldarl')
    stub.must(b.cmp('cnel', body, 0, ty=Ty.W))
    # Global monitoring clean AND zero pending eval-breaker events in a single compare against `paal_rt_clean_ivers`.
    eb = b.load(b.add(tstate, lay.tstate_eval_breaker_offset), atomic='relaxed')
    stub.must(b.cmp('ceql', eb, b.load(lay.clean_ivers_addr, atomic='relaxed'), ty=Ty.W))
    monitoring = b.load(b.add(code, obj.code_monitoring_offset), atomic='relaxed')
    b.jnz(b.cmp('ceql', monitoring, 0, ty=Ty.W), 'no_table', 'has_table')
    b.block('has_table', cold=True)
    mon_acq = b.load(b.add(code, obj.code_monitoring_offset), op='ldarl')
    civ = b.load(b.add(code, obj.code_instrumentation_version_offset), op='ldarl')
    b.jnz(b.cmp('ceql', civ, 0, ty=Ty.W), 'has_table_slow', 'has_table_ver')
    b.block('has_table_ver', cold=True)
    b.jnz(b.cmp('ceql', civ, eb, ty=Ty.W), 'has_table_fast', 'has_table_slow')
    b.block('has_table_fast', cold=True)
    tools = b.add(mon_acq, obj.monitoring_local_tools_offset)
    active = b.or_(b.load(tools), b.load(b.add(tools, 8)))
    stub.must(b.cmp('ceql', active, 0, ty=Ty.W))
    b.jmp('no_table')
    b.block('has_table_slow', cold=True)
    mon_active = check.not_none(b.call(
        b.copy(helpers['ll_code_local_monitors_active']), [(Ty.L, tstate), (Ty.L, code)], ty=Ty.W))
    stub.must(b.cmp('ceqw', mon_active, 0, ty=Ty.W))
    b.jmp('no_table')
    b.block('no_table')
    # room on the machine stack and in the Python depth; the frame on this thread's copy of the bytecode
    stub.must(b.cmp('cugel', here, b.load(b.add(tstate, lay.tstate_c_stack_soft_limit_offset)), ty=Ty.W))
    depth_at = b.add(tstate, lay.tstate_py_recursion_remaining_offset)
    depth = b.load(depth_at, ty=Ty.W)
    stub.must(b.cmp('csgtw', depth, 0, ty=Ty.W))
    index = b.load(b.add(tstate, lay.tstate_tlbc_index_offset), ty=Ty.L, op='loadsw')
    stub.must(b.cmp(
        'ceql', b.load(b.add(frame, lay.frame_tlbc_index_offset), ty=Ty.L, op='loadsw'), index, ty=Ty.W))
    b.jnz(index, 'other_thread', 'main_thread')
    b.block('main_thread')
    b.store(b.add(code, lay.code_bytecode_offset), bytecode_home)
    b.jmp('have_bytecode')
    b.block('other_thread')
    # (the frame is on this thread's copy: the copy is there)
    table = b.load(b.add(code, lay.code_tlbc_offset), op='ldarl')
    b.store(b.load(b.add(b.add(table, lay.tlbc_entries_offset), b.mul(index, 8))), bytecode_home)
    b.jmp('have_bytecode')
    b.block('have_bytecode')
    bytecode = b.load(bytecode_home)
    return _ResumeChecks(
        frame,
        state,
        body,
        depth_at,
        depth,
        index,
        bytecode,
    )


def _claim_gen_executing(stub: _Stub, state_at: ta.Any, fstate: ta.Any) -> None:
    """Atomically transition `gi_frame_state` from `fstate` (0/1/2) to `FRAME_EXECUTING`, or bail to `'general'`."""

    b, lay = stub.b, layout()
    b.jnz(b.cmp('ceqw', fstate, lay.frame_suspended, ty=Ty.W), 'cas_susp', 'cas_not_susp')
    b.block('cas_susp')
    stub.must(b.casb(state_at, lay.frame_suspended, lay.frame_executing))
    b.jmp('cas_done')
    b.block('cas_not_susp', cold=True)
    b.jnz(b.cmp('ceqw', fstate, lay.frame_created, ty=Ty.W), 'cas_created', 'cas_yf')
    b.block('cas_created', cold=True)
    stub.must(b.casb(state_at, lay.frame_created, lay.frame_executing))
    b.jmp('cas_done')
    b.block('cas_yf', cold=True)
    stub.must(b.casb(state_at, lay.frame_suspended_yield_from, lay.frame_executing))
    b.jmp('cas_done')
    b.block('cas_done')


def _gen_resume_call_and_yield(
        b: FunctionBuilder,
        tstate: ta.Any,
        gen: ta.Any,
        frame: ta.Any,
        state: ta.Any,
        body: ta.Any,
        tid: ta.Any,
        depth_at: ta.Any,
        depth: ta.Any,
        state_at: ta.Any,
        index: ta.Any,
        bytecode: ta.Any,
        tcs_home: ta.Any,
        tcs_slots_home: ta.Any,
) -> tuple[ta.Any, ta.Any]:
    """
    Link `gen` (already atomically claimed as `FRAME_EXECUTING`) into `tstate`, run native `body`, handle the
    `YIELD_VALUE` suspension fast path in block `'yielded'` with the untagged yielded `PyObject *`, or branch to
    `'ended'` on return/raise/deopt. Returns `(result, yielded_value)` positioned at the end of `'yielded'`.
    """

    lay = layout()
    exc_state = b.add(gen, lay.gen_exc_state_offset)
    previous_item = b.add(exc_state, lay.exc_previous_item_offset)
    exc_info = b.add(tstate, lay.tstate_exc_info_offset)
    b.store(b.load(exc_info), previous_item)
    b.store(exc_state, exc_info)
    # paal_rt_run_native, for a resume
    b.store(b.sub(depth, 1, ty=Ty.W), depth_at, ty=Ty.W)
    current = b.add(tstate, lay.tstate_current_frame_offset)
    previous = b.add(frame, lay.frame_previous_offset)
    b.store(b.load(current), previous)
    b.store(frame, current)
    tcs = _emit_tcs_get(b, lay, tstate, tcs_home, 'gen', idx=index)
    prev_d = _emit_tcs_push_code(b, lay, tcs, body, tcs_slots_home, 'gen')
    result = check.not_none(b.call(
        body, [(Ty.L, tstate), (Ty.L, frame), (Ty.L, state), (Ty.L, tid), (Ty.L, bytecode)], ty=Ty.L))
    _emit_tcs_pop_code(b, lay, tcs, prev_d)
    b.store(b.add(b.load(depth_at, ty=Ty.W), 1, ty=Ty.W), depth_at, ty=Ty.W)
    b.jnz(b.cmp('ceql', result, lay.deopt_sentinel, ty=Ty.W), 'ended', 'came_back')
    b.block('came_back')
    b.jnz(b.and_(result, lay.yield_tag), 'yielded', 'ended')

    b.block('yielded')

    # the rest of ceval's YIELD_VALUE, in its 3.15 order (paal_rt_finish_yield_of): update last_profiled_frame,
    # unlink frame & exc_state, record GENERATOR_YIELD, and release-publish gi_frame_state LAST.
    prev_val = b.load(previous)
    lpf_at = b.add(tstate, lay.tstate_last_profiled_frame_offset)
    b.jnz(b.cmp('ceql', b.load(lpf_at), frame, ty=Ty.W), 'upd_lpf', 'lpf_done')
    b.block('upd_lpf', cold=True)
    b.store(prev_val, lpf_at)
    seq_at = b.add(tstate, lay.tstate_last_profiled_frame_seq_offset)
    b.store(b.add(b.load(seq_at), 1), seq_at)
    b.jmp('lpf_done')
    b.block('lpf_done')
    b.store(prev_val, current)
    b.store(b.load(previous_item), exc_info)
    b.store(0, previous_item)
    b.store(0, previous)
    b.store(lay.generator_yield, b.add(tstate, lay.tstate_generator_return_kind_offset), ty=Ty.W)
    b.jnz(b.and_(result, lay.yield_from_tag), 'yield_yf_state', 'yield_plain_state')
    b.block('yield_yf_state', cold=True)
    b.store(lay.frame_suspended_yield_from, state_at, ty=Ty.W, op='stlrb')
    b.jmp('yield_state_done')
    b.block('yield_plain_state')
    b.store(lay.frame_suspended, state_at, ty=Ty.W, op='stlrb')
    b.jmp('yield_state_done')
    b.block('yield_state_done')
    return result, b.and_(result, ~(lay.yield_tag | lay.yield_from_tag))


def _for_iter_stub_mir(helpers: ta.Mapping[str, int]) -> ta.Any:
    """
    ll_for_iter(tstate, frame, iter, idx_ptr), for a generator whose code is compiled: resumed here (ceval's
    FOR_ITER_GEN; the runtime's paal_rt_gen_resume, its conditions and its order) - the next value, or NULL: with
    the generator's exception set, or with none where it has ended.
    """

    lay, obj = layout(), object_layout()
    stub = _Stub(FOR_ITER_STUB, ['tstate', 'frame', 'iter', 'idx_ptr'])
    b = stub.b
    tstate, _caller_frame, iterator, idx_ptr = stub.params
    here = b.alloc8(8)
    bytecode_home = b.alloc8(8)
    yf_out = b.alloc8(8)
    tcs_home = b.alloc8(8)
    tcs_slots_home = b.alloc8(8)
    stub.must(b.cmp('ceql', b.load(idx_ptr), lay.stackref_null, ty=Ty.W))
    gen = b.and_(iterator, ~lay.stackref_tag_refcnt)
    stub.must(b.cmp('ceql', b.load(b.add(gen, obj.ob_type_offset)), lay.gen_type_addr, ty=Ty.W))
    # 3.15 PyFrameState: 0=CREATED, 1=SUSPENDED, 2=SUSPENDED_YIELD_FROM (< 3=LOCKED, 4=EXECUTING, 5=CLEARED)
    state_at = b.add(gen, lay.gen_frame_state_offset)
    fstate = b.load(state_at, ty=Ty.W, op='loadub')
    stub.must(b.cmp('cultw', fstate, lay.frame_suspended_yield_from_locked, ty=Ty.W))
    try:
        yf_step_addr: int | None = helpers['ll_yf_step']
    except (KeyError, AttributeError):
        yf_step_addr = None

    if yf_step_addr:
        b.jnz(b.cmp('ceqw', fstate, lay.frame_suspended_yield_from, ty=Ty.W), 'yf_fast', 'not_yf')
        b.block('yf_fast')
        yf_rc = check.not_none(b.call(
            b.copy(yf_step_addr), [(Ty.L, tstate), (Ty.L, gen), (Ty.L, yf_out)], ty=Ty.W))
        b.jnz(b.cmp('ceqw', yf_rc, 0, ty=Ty.W), 'yf_yielded', 'yf_not_yielded')
        b.block('yf_yielded')
        b.ret(b.load(yf_out))
        b.block('yf_not_yielded', cold=True)
        b.jnz(b.cmp('ceqw', yf_rc, 2, ty=Ty.W), 'not_yf', 'yf_ended')
        b.block('yf_ended', cold=True)
        b.jnz(b.cmp('ceqw', yf_rc, 1, ty=Ty.W), 'yf_returned', 'yf_raised')
        b.block('yf_returned', cold=True)
        yf_tid = b.load(b.add(tstate, lay.tstate_tid_offset))
        b.emit(SrXClose(None, (b.load(yf_out), yf_tid)))
        b.ret(0)
        b.block('yf_raised', cold=True)
        b.ret(0)
        b.block('not_yf')

    frame, state, body, depth_at, depth, index, bytecode = _gen_resume_checks(
        stub, helpers, tstate, gen, here, bytecode_home)
    _claim_gen_executing(stub, state_at, fstate)

    # gen_send_ex2: None pushed onto the generator's stack
    sp_at = b.add(frame, lay.frame_stackpointer_offset)
    sp = b.load(sp_at)
    b.store(lay.stackref_none, sp)
    b.store(b.add(sp, 8), sp_at)
    tid = b.load(b.add(tstate, lay.tstate_tid_offset))
    result, yielded = _gen_resume_call_and_yield(
        b,
        tstate,
        gen,
        frame,
        state,
        body,
        tid,
        depth_at,
        depth,
        state_at,
        index,
        bytecode,
        tcs_home,
        tcs_slots_home,
    )
    b.ret(yielded)

    b.block('ended', cold=True)
    b.ret(check.not_none(b.call(
        b.copy(helpers['hir_gen_ended']), [(Ty.L, tstate), (Ty.L, gen), (Ty.L, state), (Ty.L, result)],
        ty=Ty.L)))
    return stub.finish_mir(helpers, 'll_for_iter')


def _for_iter_stub(helpers: ta.Mapping[str, int], target: Target) -> bytes:
    return assemble(_for_iter_stub_mir(helpers), target.arch, cpu_caps=target.cpu_caps)


def _send_stub_mir(helpers: ta.Mapping[str, int]) -> ta.Any:
    """
    ll_send(tstate, frame, receiver_sr, idx_ptr, v, out) -> int, for a generator or coroutine whose code is
    compiled (`yield from` / `await` / SEND): resumed in line with a zero-refcount fast path when `v` is `None`;
    returns 0 on yield (`*out` set), or calls `hir_send_ended` on return/raise/deopt, or falls through to
    `ll_send` on any precondition miss.
    """

    lay, obj = layout(), object_layout()
    stub = _Stub(SEND_STUB, ['tstate', 'frame', 'receiver', 'idx_ptr', 'v', 'out'], ret=Ty.W)
    b = stub.b
    tstate, _caller_frame, receiver_sr, idx_ptr, v, out = stub.params
    here = b.alloc8(8)
    bytecode_home = b.alloc8(8)
    tcs_home = b.alloc8(8)
    tcs_slots_home = b.alloc8(8)
    stub.must(b.cmp('ceql', b.load(idx_ptr), lay.stackref_null, ty=Ty.W))
    gen = b.and_(receiver_sr, ~lay.stackref_tag_refcnt)
    tp = b.load(b.add(gen, obj.ob_type_offset))
    b.jnz(b.cmp('ceql', tp, lay.coro_type_addr, ty=Ty.W), 'is_gen_or_coro', 'maybe_gen')
    b.block('maybe_gen')
    stub.must(b.cmp('ceql', tp, lay.gen_type_addr, ty=Ty.W))
    b.jmp('is_gen_or_coro')
    b.block('is_gen_or_coro')
    state_at = b.add(gen, lay.gen_frame_state_offset)
    fstate = b.load(state_at, ty=Ty.W, op='loadub')
    stub.must(b.cmp('cultw', fstate, lay.frame_suspended_yield_from_locked, ty=Ty.W))
    none_addr = lay.stackref_none & ~lay.stackref_tag_refcnt
    is_not_none = b.cmp('cnel', v, none_addr, ty=Ty.W)
    is_created = b.cmp('ceqw', fstate, lay.frame_created, ty=Ty.W)
    stub.must(b.cmp('ceqw', b.and_(is_created, is_not_none, ty=Ty.W), 0, ty=Ty.W))
    try:
        yf_step_addr: int | None = helpers['ll_yf_step']
    except (KeyError, AttributeError):
        yf_step_addr = None

    if yf_step_addr:
        is_yf_none = b.and_(
            b.cmp('ceqw', fstate, lay.frame_suspended_yield_from, ty=Ty.W),
            b.cmp('ceqw', is_not_none, 0, ty=Ty.W),
            ty=Ty.W,
        )
        b.jnz(is_yf_none, 'yf_fast', 'not_yf')
        b.block('yf_fast')
        yf_rc = check.not_none(b.call(
            b.copy(yf_step_addr), [(Ty.L, tstate), (Ty.L, gen), (Ty.L, out)], ty=Ty.W))
        b.jnz(b.cmp('ceqw', yf_rc, 2, ty=Ty.W), 'not_yf', 'yf_done')
        b.block('yf_done')
        b.ret(yf_rc)
        b.block('not_yf')

    (
        frame,
        state,
        body,
        depth_at,
        depth,
        index,
        bytecode,
    ) = _gen_resume_checks(stub, helpers, tstate, gen, here, bytecode_home)
    _claim_gen_executing(stub, state_at, fstate)

    # gen_send_ex2: push `v` onto the generator's stack (None is immortal -> zero refcount work)
    tid = b.load(b.add(tstate, lay.tstate_tid_offset))
    sp_at = b.add(frame, lay.frame_stackpointer_offset)
    sp = b.load(sp_at)
    b.jnz(is_not_none, 'push_val', 'push_none')
    b.block('push_none')
    b.store(lay.stackref_none, sp)
    b.jmp('pushed')
    b.block('push_val', cold=True)
    sent_sr = b.tmp()
    b.emit(SrNew(sent_sr, (v, tid)))
    b.store(sent_sr, sp)
    b.jmp('pushed')
    b.block('pushed')
    b.store(b.add(sp, 8), sp_at)

    result, yielded = _gen_resume_call_and_yield(
        b,
        tstate,
        gen,
        frame,
        state,
        body,
        tid,
        depth_at,
        depth,
        state_at,
        index,
        bytecode,
        tcs_home,
        tcs_slots_home,
    )
    b.store(yielded, out)
    b.ret(0)

    b.block('ended', cold=True)
    b.ret(check.not_none(b.call(
        b.copy(helpers['hir_send_ended']),
        [(Ty.L, tstate), (Ty.L, gen), (Ty.L, state), (Ty.L, result), (Ty.L, out)],
        ty=Ty.W)))
    return stub.finish_mir(helpers, 'll_send')


def _send_stub(helpers: ta.Mapping[str, int], target: Target) -> bytes:
    return assemble(_send_stub_mir(helpers), target.arch, cpu_caps=target.cpu_caps)
