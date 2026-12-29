"""
Lightweight process-wide direct-entry metadata, stub cache handles, and `OOM_MESSAGE`.

Kept free of `mir`, `qbe`, `asm`, `cpy.pipeline`, and `hir.ir` imports so Vault artifact loading (`paal.hir.vault`)
can validate direct-entry eligibility, resolve `Layout` offsets, and install cached entry stubs without importing the
compiler backend.
"""
import ctypes as ct
import threading
import types
import typing as ta

from ... import _rt


##


# What Py_FatalError is told when an allocation fails where the code cannot go back (docs/74): a buffer that lives as
# long as the process, since compiled code holds its address.
OOM_MESSAGE = ct.create_string_buffer(b'JIT: out of memory in compiled code')

# The names the direct entries and generator stubs go by among a compile's helpers, where it has them.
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
