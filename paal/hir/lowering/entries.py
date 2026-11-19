"""
A compiled function's direct entry (docs/72 section 7, docs/80): the frame made by the callee.

A call that stays a call - the callee is known, and not spliced into its caller - used to go through the runtime:
eight questions asked again at every call (is this the session, is the code ready, is anything watching it, ...),
then a frame filled field by field by code that knows nothing of the function it is for. A direct entry is a few
dozen instructions of the callee's own, made when its code is attached, that a compiled caller calls with the
call's window:

    entry(tstate, caller's frame, window, arguments, thread id) -> the result | NULL | NOT_TAKEN

It asks what still has to be asked - each a load and a compare, most against constants: the code is READY and no
recompile is being counted for it; its state is the live session's; nothing watches this code's own events;
there is room on the data stack, the machine stack, in the Python depth. Any "no" and it returns NOT_TAKEN having
touched nothing, and the caller makes the call the old way. Otherwise it makes the frame in line - the size, the
code, where the bytecode is are constants here - moves the arguments in, links the frame and runs the function's
compiled code on it, exactly as the runtime would have; then unlinks it and clears it: in line where the frame is
as a returning function leaves it and nothing made a frame object of it, through the runtime otherwise.

The entry is the code's, not one compile's: the compiled code it runs is whatever the code's state says is attached
(read once, as the runtime reads it). So it holds no address of the code it was made beside, and is placed in the
same allocation, after it - no memory of its own, which where code memory is whole pages would be a page a function.

Whether monitoring is on for the interpreter as a whole is not asked here: the caller asks, at the call, whether the
eval breaker is still what it was when *it* was entered (lowering.calls) - a frame entered natively may enter its
known callees natively for as long as the instrumentation version has not moved since.

The frame is real, linked and current while the body runs: what the body calls, a traceback, the collector, see what
they would have. A body that leaves hands its frame to the interpreter as ever (paal_hir_direct_deopt), and the
interpreter's result is the call's.
"""
import types
import typing as ta

from ... import _rt
from ...cpy.ops import SrXClose
from ...cpy.pipeline import legalize
from ...mir.backend import assemble
from ...mir.builder import FunctionBuilder
from ...mir.nodes import Ty
from ...targets import Target
from ...utils import check


##


# what a direct entry answers when it has not made the call: nothing was touched (never an object's address)
NOT_TAKEN = 1

# a function with more locals than this gets no direct entry: its frame is filled by a store a slot
_MAX_LOCALS = 48

# ... and one with more than this has its locals closed by a loop over them, where fewer are closed one by one
_MAX_LOCALS_UNROLLED = 8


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
    function_paal_vectorcall_addr: int
    tlbc_size_offset: int
    tlbc_entries_offset: int
    code_state_status_offset: int
    code_state_tier_up_at_offset: int
    code_state_direct_offset: int
    code_state_entry_offset: int
    code_state_generation_offset: int
    code_optimized_flags: int
    code_state_ready: int
    live_generation_addr: int
    deopt_sentinel: int
    stackref_null: int
    stackref_tag_deferred: int
    stackref_tag_bits: int
    generator_flags: int


_LAYOUT: list[Layout] = []


def layout() -> Layout:
    if not _LAYOUT:
        _LAYOUT.append(Layout(**_rt.get_entry_layout()))
    return _LAYOUT[0]


def direct_entry(
        code: types.CodeType,
        helpers: ta.Mapping[str, int],
        target: Target,
        *,
        name: str,
) -> bytes | None:
    """
    The machine code of `code`'s direct entry - or None where it gets none: a generator's code (its call makes the
    generator, not a frame to run), code that is not a function's own (no fast locals), one whose arguments are not
    simply its first locals, one with a great many locals.
    """

    lay = layout()
    facts = _rt.direct_entry_facts(code)
    nlocals, argcount, flags = facts['nlocalsplus'], facts['argcount'], facts['flags']
    if (
            flags & lay.generator_flags or
            flags & lay.code_optimized_flags != lay.code_optimized_flags or
            facts['exact_args'] != argcount or
            not facts['deferred'] or
            nlocals > _MAX_LOCALS
    ):
        return None
    state = facts['code_state_addr']

    b = FunctionBuilder(name, ret=Ty.L, params=[
        (Ty.L, 'tstate'), (Ty.L, 'caller'), (Ty.L, 'window'), (Ty.L, 'args'), (Ty.L, 'tid')])
    tstate, caller, window, args, tid = (b.param(p) for p in ('tstate', 'caller', 'window', 'args', 'tid'))
    count = [0]

    def must(flag: ta.Any) -> None:
        """Go on where `flag` is set; answer NOT_TAKEN where it is not (nothing has been touched yet)."""

        count[0] += 1
        on = f'ok{count[0]}'
        b.jnz(flag, on, 'not_taken')
        b.block(on)

    b.block('start')
    here = b.alloc8(8)        # a word of this code's own machine frame: where the machine stack has got to
    bytecode_home = b.alloc8(8)
    cursor = b.alloc8(8)      # (the loop that closes many locals: the slot it has got to)

    # the code is still READY - and what is attached to it, read once: the compiled code this runs
    must(b.cmp('ceqw', b.load(state + lay.code_state_status_offset, ty=Ty.W), lay.code_state_ready, ty=Ty.W))
    body = b.load(state + lay.code_state_entry_offset)
    must(b.cmp('cnel', body, 0, ty=Ty.W))
    # no recompile is being counted for it (a counted call is the runtime's)
    must(b.cmp('ceql', b.load(state + lay.code_state_tier_up_at_offset), 0, ty=Ty.W))
    # the code's state is this session's (one a session before left is adopted by the runtime, at a call of its own)
    must(b.cmp(
        'ceql', b.load(state + lay.code_state_generation_offset), b.load(lay.live_generation_addr), ty=Ty.W))
    # nothing watches this code's own events
    must(b.cmp('ceql', b.load(facts['monitoring_addr']), 0, ty=Ty.W))

    # This thread's copy of the bytecode. The main thread's is the code's own; another thread's is in the code's
    # table, if it has been made (the runtime's call makes it). The table is read as the interpreter reads it but
    # for the acquire: what is read through the pointer is at least as new as the pointer, on both machines.
    index = b.load(b.add(tstate, lay.tstate_tlbc_index_offset), ty=Ty.L, op='loadsw')
    b.jnz(index, 'other_thread', 'main_thread')
    b.block('main_thread')
    b.store(facts['bytecode_addr'], bytecode_home)
    b.jmp('have_bytecode')
    b.block('other_thread')
    table = b.load(facts['tlbc_addr'])
    must(b.cmp('csltl', index, b.load(b.add(table, lay.tlbc_size_offset)), ty=Ty.W))
    copy = b.load(b.add(b.add(table, lay.tlbc_entries_offset), b.mul(index, 8)))
    must(b.cmp('cnel', copy, 0, ty=Ty.W))
    b.store(copy, bytecode_home)
    b.jmp('have_bytecode')
    b.block('have_bytecode')
    bytecode = b.load(bytecode_home)

    # room: on the data stack (_PyThreadState_HasStackSpace: no stack at all is top and limit both NULL), on the
    # machine stack (_Py_MakeRecCheck), in the Python depth (_Py_EnterRecursivePy - whose error is the runtime's)
    frame = b.load(b.add(tstate, lay.tstate_datastack_top_offset))
    top = b.add(frame, facts['framesize'] * 8)
    must(b.cmp('cultl', top, b.load(b.add(tstate, lay.tstate_datastack_limit_offset)), ty=Ty.W))
    # (a frame at the base of its chunk gives the chunk back when it goes - _PyThreadState_PopFrame: the runtime's)
    chunk = b.load(b.add(tstate, lay.tstate_datastack_chunk_offset))
    must(b.cmp('cnel', frame, b.add(chunk, lay.stack_chunk_data_offset), ty=Ty.W))
    must(b.cmp('cugel', here, b.load(b.add(tstate, lay.tstate_c_stack_soft_limit_offset)), ty=Ty.W))
    depth_at = b.add(tstate, lay.tstate_py_recursion_remaining_offset)
    depth = b.load(depth_at, ty=Ty.W)
    must(b.cmp('csgtw', depth, 0, ty=Ty.W))

    # From here it is the call. The frame (_PyFrame_PushUnchecked, _PyFrame_Initialize): the function's reference
    # moves in from the window; the code's needs no count (it is one of those the collector alone frees).
    b.store(b.sub(depth, 1, ty=Ty.W), depth_at, ty=Ty.W)
    b.store(top, b.add(tstate, lay.tstate_datastack_top_offset))
    function_ref = b.load(window)
    function = b.and_(function_ref, ~lay.stackref_tag_bits)
    b.store(id(code) | lay.stackref_tag_deferred, b.add(frame, lay.frame_executable_offset))
    b.store(caller, b.add(frame, lay.frame_previous_offset))
    b.store(function_ref, b.add(frame, lay.frame_funcobj_offset))
    b.store(b.load(b.add(function, lay.function_globals_offset)), b.add(frame, lay.frame_globals_offset))
    b.store(b.load(b.add(function, lay.function_builtins_offset)), b.add(frame, lay.frame_builtins_offset))
    b.store(0, b.add(frame, lay.frame_locals_offset))
    b.store(0, b.add(frame, lay.frame_frame_obj_offset))
    b.store(bytecode, b.add(frame, lay.frame_instr_ptr_offset))
    locals_at = b.add(frame, lay.frame_localsplus_offset)
    b.store(b.add(locals_at, nlocals * 8), b.add(frame, lay.frame_stackpointer_offset))
    # (the thread's bytecode index; then return_offset, owner - the thread's is 0 - and visited, in one word)
    b.store(index, b.add(frame, lay.frame_tlbc_index_offset), ty=Ty.W)
    b.store(0, b.add(frame, lay.frame_tlbc_index_offset + 4), ty=Ty.W)
    # the arguments, each reference moved; the other locals empty
    for at in range(argcount):
        b.store(b.load(b.add(args, at * 8)), b.add(locals_at, at * 8))
    for at in range(argcount, nlocals):
        b.store(lay.stackref_null, b.add(locals_at, at * 8))
    # the window is the callee's now: it leaves the caller's stack before anything can look
    b.store(window, b.add(caller, lay.frame_stackpointer_offset))
    b.store(frame, b.add(tstate, lay.tstate_current_frame_offset))

    result = check.not_none(b.call(
        body, [(Ty.L, tstate), (Ty.L, frame), (Ty.L, b.copy(state)), (Ty.L, tid), (Ty.L, bytecode)], ty=Ty.L))

    # the frame has finished running this code: its count of the Python depth first (as the runtime gives it back)
    b.store(b.add(b.load(depth_at, ty=Ty.W), 1, ty=Ty.W), depth_at, ty=Ty.W)
    b.jnz(b.cmp('ceql', result, lay.deopt_sentinel, ty=Ty.W), 'left', 'returned')

    b.block('returned')
    # A result, or NULL with the exception set and this frame in its traceback already. The frame comes off the
    # thread, and then is cleared - nothing a finalizer runs can reach it, or make a frame object of it, any more
    # (the runtime's paal_rt_clear_and_pop_frame, in its order). In line: where the frame is the thread's alone and
    # as deep as a returning function leaves it. Anything else is the runtime's.
    b.store(caller, b.add(tstate, lay.tstate_current_frame_offset))
    b.jnz(b.load(b.add(frame, lay.frame_frame_obj_offset)), 'runtime_clears', 'no_frame_object')
    b.block('no_frame_object')
    sp = b.load(b.add(frame, lay.frame_stackpointer_offset))
    b.jnz(b.cmp('ceql', sp, b.add(locals_at, nlocals * 8), ty=Ty.W), 'clears', 'runtime_clears')
    b.block('clears')
    # the locals from the last to the first, then the function; the frame's memory given back last
    if nlocals <= _MAX_LOCALS_UNROLLED:
        for at in reversed(range(nlocals)):
            b.emit(SrXClose(None, (b.load(b.add(locals_at, at * 8)), tid)))
    else:
        b.store(b.add(locals_at, nlocals * 8), cursor)
        b.jmp('clears_next')
        b.block('clears_next')
        slot = b.sub(b.load(cursor), 8)
        b.store(slot, cursor)
        b.emit(SrXClose(None, (b.load(slot), tid)))
        b.jnz(b.cmp('cugtl', slot, locals_at, ty=Ty.W), 'clears_next', 'cleared')
        b.block('cleared')
    b.emit(SrXClose(None, (b.load(b.add(frame, lay.frame_funcobj_offset)), tid)))
    b.store(frame, b.add(tstate, lay.tstate_datastack_top_offset))
    b.ret(result)

    b.block('runtime_clears', cold=True)
    b.call(b.copy(helpers['paal_hir_direct_leave']), [(Ty.L, tstate), (Ty.L, frame)], ty=None)
    b.ret(result)

    b.block('left', cold=True)
    # the code handed the frame to the interpreter, which finishes it and owns it from here
    b.ret(check.not_none(b.call(
        b.copy(helpers['paal_hir_direct_deopt']), [(Ty.L, tstate), (Ty.L, frame), (Ty.L, b.copy(state))], ty=Ty.L)))

    b.block('not_taken', cold=True)
    b.ret(NOT_TAKEN)

    # (reference counts in line where the block is not cold, calls behind them: as the code this is an entry of)
    return assemble(legalize(b.fn, helpers, inline_refcounts='hot'), target.arch)
