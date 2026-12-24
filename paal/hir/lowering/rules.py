"""
How one kind of graph instruction becomes machine IR: a rule, registered for the instruction's class by the module
that owns the family (attributes, calls, ...). The lowering looks an instruction's rule up by its class; what a rule
may use of the lowering is `Emitter`.
"""
import abc
import enum
import types
import typing as ta

from ...bytecode.decoding import DecodedInstr
from ...cpy.builder import FrameFunctionBuilder
from ...mir.nodes import Temp
from ...mir.nodes import Value as MirValue
from ...utils.abstract import Abstract
from ..ir.ops import GuardVersionSet
from ..ir.ops import Landing
from ..ir.ops import Op
from ..ir.states import FrameState
from ..ir.values import Value


OpT = ta.TypeVar('OpT', bound=Op)


##


class Emitter(Abstract):
    """What a rule emits through: the function being built, and the lowering's view of the graph's values."""

    @property
    @abc.abstractmethod
    def b(self) -> FrameFunctionBuilder:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def code(self) -> types.CodeType:
        raise NotImplementedError

    @abc.abstractmethod
    def val(self, v: Value) -> MirValue:
        """A graph value's machine value: a stack reference (tagged), a machine number or a flag."""

        raise NotImplementedError

    @abc.abstractmethod
    def obj(self, v: Value) -> MirValue:
        """The object a reference value refers to (its tag masked off)."""

        raise NotImplementedError

    @abc.abstractmethod
    def cont(self, *, cold: bool = False) -> str:
        """A new block's label."""

        raise NotImplementedError

    @abc.abstractmethod
    def leave(self, state: FrameState) -> str:
        """The label of the block that hands the frame to the interpreter at `state`."""

        raise NotImplementedError

    @abc.abstractmethod
    def must(self, flag: MirValue, state: FrameState) -> None:
        """Go on where `flag` is set; leave to the interpreter through `state` where it is not."""

        raise NotImplementedError

    @abc.abstractmethod
    def helper(self, name: str) -> Temp:
        """The address of a runtime helper or an interpreter function, to call."""

        raise NotImplementedError

    @abc.abstractmethod
    def fn(self, addr: int) -> Temp:
        """A C function known by its address, to call."""

        raise NotImplementedError

    @abc.abstractmethod
    def address(self, name: str) -> int:
        """Where a table of the runtime's or the interpreter's is, by its name."""

        raise NotImplementedError

    @abc.abstractmethod
    def set_sp(self, depth: int) -> None:
        """The frame's stack pointer, at the operand stack's `depth`."""

        raise NotImplementedError

    @abc.abstractmethod
    def const(self, obj: object) -> MirValue:
        """A stack reference to an object the code keeps alive, or one that lives as long as the interpreter."""

        raise NotImplementedError

    @abc.abstractmethod
    def bool_ref(self, flag: MirValue) -> MirValue:
        """A stack reference to True where `flag` is set, to False where it is not."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def tstate(self) -> MirValue:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def frame(self) -> MirValue:
        raise NotImplementedError

    @property
    @abc.abstractmethod
    def entry_breaker(self) -> MirValue:
        """The thread's eval breaker as it was when the code was entered, its pending-work bits apart."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def trips(self) -> Temp:
        """A word of the function's own: how many more trips round a loop before the full periodic check."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def tid(self) -> MirValue:
        """This thread's id, as the code was entered with it."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def thread_code_state(self) -> MirValue:
        """This thread's `ThreadCodeState *` for Design A frameless tracking (framed functions only)."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def arch(self) -> str:
        """Target architecture name ('amd64' or 'arm64') for architecture-specific inline MIR."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def inline_fast(self) -> bool:
        """Whether heavy container fast paths should be inlined at this block (in a loop or small function)."""

        raise NotImplementedError

    @abc.abstractmethod
    def has_helper(self, name: str) -> bool:
        """Whether this compile was given a helper of that name (generated code of this engine's: lowering.entries)."""

        raise NotImplementedError

    @abc.abstractmethod
    def can_resolve_helper(self, name: str) -> bool:
        """Whether `name` is available directly or via `SymbolTable` / `__missing__`."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def direct_entries(self) -> bool:
        """Calls of known functions try the callee's direct entry first (lowering.entries, docs/80)."""

        raise NotImplementedError

    @property
    def relocating(self) -> bool:
        """True when lowering for cross-process vault relocation (never bake `PYTHONHASHSEED`-dependent hashes)."""

        return False

    @abc.abstractmethod
    def site_words(self, count: int = 1, initial: int = 0) -> int:
        """
        The address of `count` words of memory that are this compile's own, kept as long as its code, each holding
        `initial`: a site's cache, read by the code in line and filled by the runtime (lowering.sitewords).
        """

        raise NotImplementedError

    @abc.abstractmethod
    def subtype_table(self, op: GuardVersionSet) -> int:
        """
        The address of a populated direct-mapped `uint32_t` `tp_version_tag` table (`(op.mask + 1) * 4` bytes)
        for `op`, owned by this compile's `SiteWords` and deduplicated across identical `GuardVersionSet` specs.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def stack_slot(self, depth: int) -> Temp:
        """The address of the frame's slot for the operand stack's entry at `depth`."""

        raise NotImplementedError

    @abc.abstractmethod
    def local_slot(self, index: int) -> Temp:
        """The address of the frame's slot for the local (or cell) `index`."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def names(self) -> tuple[str, ...]:
        """The names of the code being lowered (co_names)."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def send_home(self) -> Temp:
        """A word of the function's own where the runtime leaves what a SEND came back with (lowering.ends)."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def scratch(self) -> Temp:
        """Words of the function's own, as many as the instruction's class asks (SCRATCH), for it to work in."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def array_lock_count(self) -> int:
        """Number of per-function loop-scoped `array.array` `ob_mutex` lock slots allocated for this compile."""

        raise NotImplementedError

    @abc.abstractmethod
    def array_lock_slot(self, slot: int) -> MirValue:
        """Stack slot address holding the locked `array.array` pointer (or 0 when unlocked) for `slot`."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def array_cache_count(self) -> int:
        """Number of reloadable stack-resident `ArrayCache` slots allocated for this compile."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def array_cache_buf(self) -> Temp:
        """Base pointer of the stack-resident `ArrayCache` buffer (`8 + count * 24` bytes)."""

        raise NotImplementedError

    @abc.abstractmethod
    def array_cache_slot(self, slot: int) -> MirValue:
        """Address of reloadable `ArrayCache` entry `slot` (`{buf, eff_len, locked_arr}`)."""

        raise NotImplementedError

    @abc.abstractmethod
    def emit_clear_array_cache(self, lo: int, count: int) -> None:
        """Release any MT-locked `ArrayCache` slots in `[lo .. lo + count - 1]` (zero calls when ST)."""

        raise NotImplementedError

    @abc.abstractmethod
    def emit_unlock_array_slot(self, slot: int) -> None:
        """Release `ob_mutex` and clear `array_lock_slot(slot)` if currently non-zero."""

        raise NotImplementedError

    @abc.abstractmethod
    def emit_unlock_all_array_locks(self, *, hot: bool = False) -> None:
        """Release every currently non-zero loop-scoped `array.array` `ob_mutex` slot."""

        raise NotImplementedError

    @abc.abstractmethod
    def emit_has_any_array_lock(self) -> MirValue:
        """Return a `Ty.L` value that is non-zero iff any loop-scoped `array.array` lock slot is currently held."""

        raise NotImplementedError

    @abc.abstractmethod
    def emit_leave_or_resume(self, state: FrameState) -> None:
        """Jump to the normal leave block or emit a frameless resume exit for `state` (releasing all array locks)."""

        raise NotImplementedError

    # for an instruction that calls something which may run Python, or raise

    @abc.abstractmethod
    def call_out(self, instr: DecodedInstr, state: FrameState, *, take: int = 0, pop: int = 0) -> None:
        """
        Before a call that may run Python: the frame put in order as `state` has it - the operand stack in its
        slots, the stack pointer, and `instr` as the instruction being run. (Pending locals are given their objects
        by the lifter, before any instruction that needs this.)
        """

        raise NotImplementedError

    @abc.abstractmethod
    def call_out_aside(self, instr: DecodedInstr, state: FrameState) -> list[MirValue]:
        """
        `call_out` on a side path of the instruction's - one the main path does not take: the frame is put in
        order by stores of this path's own, and what the main path knows of the frame's slots is unchanged. The
        result is the objects made for the occasion of the stack's machine numbers, in the frame now: the path's
        to give up before it rejoins the main one, where they are numbers still. (Where the path raises instead
        they are the frame's, and go with it.)
        """

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def meet(self) -> Temp:
        """One 64-bit word of the function's own, for an instruction (MEETS) whose ways meet with a `Ty.L` value."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def meet_w(self) -> Temp:
        """One 32-bit word of the function's own, for an instruction (MEETS_W) whose ways meet with a `Ty.W` value."""

        raise NotImplementedError

    @abc.abstractmethod
    def consumed(self, state: FrameState, inputs: int, *, popped: bool = False) -> None:
        """
        After such an instruction: the top `inputs` entries of `state` are no longer the frame's. `popped`: and the
        frame's stack pointer is to say so now - where what was called has not already moved it.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def left(self, depth: int, value: Value, ref: MirValue) -> None:
        """
        The instruction leaves its result `value` - the owned reference `ref` - in the frame as well, as the
        operand stack's entry at `depth`, the stack pointer above it: for code that reads the frame again after it.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def raised(
            self,
            instr: DecodedInstr,
            state: FrameState,
            *,
            taken: int = 0,
            traceback: bool = True,
            restored: bool = False,
            vrs_closed: bool = False,
            drops_closed: bool = False,
    ) -> str:
        """
        The label to go to when `instr` has raised - the exception set, the frame as `call_out` left it: this
        frame enters the traceback, then its handler for the instruction (the stack unwound to the handler's level,
        the exception pushed), or its caller. `taken`: the top entries of `state` that what raised has taken out
        of the frame already, the stack pointer below them. `traceback` False: an exception raised again as it
        came, the frame not entering its traceback a second time (a RERAISE, END_ASYNC_FOR: as the interpreter's).
        `restored`: the instruction has just put the frame's instruction pointer back to where the exception was
        first raised (RERAISE with an oparg), and a handler that is given the faulting instruction is given that.
        """

        raise NotImplementedError

    @abc.abstractmethod
    def land(
            self,
            landing: Landing,
            state: FrameState,
            *,
            after_call_out: bool = False,
            exc_val: MirValue | None = None,
    ) -> None:
        """Go on past a handler's match, with no exception made (ops.Landing). Ends the block being emitted."""

        raise NotImplementedError

    @abc.abstractmethod
    def callee_periodic(
            self,
            instr: DecodedInstr,
            state: FrameState,
            cont: str,
            *,
            deopt_on_pending: bool = False,
    ) -> None:
        """Slow path of an in-body BackEdge: lazily materialize callee chain, run periodic check, pop or resume."""

        raise NotImplementedError

    @property
    def frameless(self) -> ta.Any:
        """The active `FramelessHelper` when lowering a frameless register-passing entry, else None."""

        return None

    def emit_frameless_throw(self, instr: DecodedInstr, state: FrameState) -> None:
        """Cold exception exit in frameless mode (exception already set in tstate)."""

        raise NotImplementedError

    def finish_active_callee(self, op: Op, out: MirValue | None) -> None:
        """Complete and clear any active spliced-callee frame pushed on a cold path before merging to `done`."""

        raise NotImplementedError

    def call_out_side(
            self,
            instr: DecodedInstr,
            state: FrameState,
            *,
            take: int = 0,
            pop: int = 0,
    ) -> list[MirValue]:
        """Prepare the frame on a cold side path (without mutating `held`) and return freshly materialized refs."""

        raise NotImplementedError

    def end_call_out_side(self, op: Op, out: MirValue | None, made: ta.Sequence[MirValue]) -> None:
        """Tear down a cold side-path call-out (close `made`, restore caller sp, or finish active callee)."""

        raise NotImplementedError

    def has_held_from(self, depth: int) -> bool:
        """Whether any frame operand-stack slot at or above `depth` is currently held in the physical frame."""

        return False

    def forget_from(self, depth: int) -> None:
        """Drop frame-slot residency tracking for operand-stack slots at or above `depth`."""

        raise NotImplementedError

    def emit_leave_after_op(
            self,
            instr: DecodedInstr,
            state: FrameState,
            n_in: int,
            res_forms: ta.Sequence[MirValue],
            *,
            taken: bool = False,
            generic_done: bool = False,
            drops_closed: bool = False,
    ) -> None:
        """
        Cold interpreter hand-off right after a side-effecting op (`Call`, `Leaf`, `Generic`) completed with
        `state.pending` kept live and `frame->frame_obj != NULL`: pushes `res_forms` (unless `generic_done` where
        the generic lowering already populated the frame stack), advances `instr_ptr`, and returns `DEOPT_SENTINEL`.
        """

        raise NotImplementedError

    def emit_leave_after_call(
            self,
            instr: DecodedInstr,
            state: FrameState,
            n_in: int,
            res_obj: MirValue,
            *,
            taken: bool = False,
    ) -> None:
        """
        Cold interpreter hand-off right after `hir_frameless_finish` returned `res_obj` on a
        `call_out_side(..., pop=n_in)` frame: pushes `res_obj`, advances `instr_ptr`, and returns `DEOPT_SENTINEL`.
        """

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def held(self) -> dict[int, ta.Any]:
        """Currently frame-resident stack entries keyed by frame slot index."""

        raise NotImplementedError

    @abc.abstractmethod
    def box(self, raw: MirValue, rep: ta.Any) -> MirValue:
        """Box a machine int or float into a newly owned PyObject*."""

        raise NotImplementedError

    @abc.abstractmethod
    def box_int_sr(self, raw: MirValue) -> MirValue:
        """Box a machine int into an owned PyStackRef (fast-pathing small ints and the int freelist)."""

        raise NotImplementedError

    @abc.abstractmethod
    def materialize_virtual(self, v: ta.Any) -> MirValue:
        """Materialize a virtual tuple/dict/bound-method into an owned stackref."""

        raise NotImplementedError

    @abc.abstractmethod
    def oom(self) -> str:
        """Cold block calling Py_FatalError on unrecoverable allocation failure (as BoxInt/GetIter use)."""

        raise NotImplementedError

    @abc.abstractmethod
    def emit_pure_callee_raised(self, instr: DecodedInstr, state: FrameState) -> None:
        """Cold error path of a pure C/record call inside a spliced body: push callee frame chain and unwind."""

        raise NotImplementedError

    @property
    @abc.abstractmethod
    def has_deps(self) -> bool:
        """Whether this compile uses watcher-driven dependencies."""

        raise NotImplementedError

    @abc.abstractmethod
    def is_watched(self, op: Op) -> bool:
        """Whether `op` is backed by this compile's watcher-driven dependency block."""

        raise NotImplementedError

    @abc.abstractmethod
    def emit_deps_cold_check(self, hand_over: str) -> None:
        """Inside a cold path where Python may have run: jump to `hand_over` if any watched dep was invalidated."""

        raise NotImplementedError

    @abc.abstractmethod
    def materialize_viter_slots(
            self,
            state: FrameState,
            *,
            limit: int | None = None,
            sliced_only: bool = False,
    ) -> None:
        """Before returning `DEOPT_SENTINEL`: replace any `VirtualSeqIter` frame slots with real iterators."""

        raise NotImplementedError

    @abc.abstractmethod
    def state_unboxed_sig(self, state_addr: int) -> int:
        """Cached `_rt.state_unboxed_sig(state_addr)` snapshot for this compile's Inputs."""

        raise NotImplementedError


class LowerAction(enum.Enum):
    SKIP_OUT = 'skip_out'


SKIP_OUT: ta.Literal[LowerAction.SKIP_OUT] = LowerAction.SKIP_OUT

LowerResult: ta.TypeAlias = MirValue | ta.Literal[LowerAction.SKIP_OUT]

Rule: ta.TypeAlias = ta.Callable[[Emitter, ta.Any], MirValue | None]

RULES: dict[type[Op], Rule] = {}
_RULES_VERSION: int = 0


def rules_version() -> int:
    return _RULES_VERSION


def lowers(cls: type[OpT]) -> ta.Callable[[ta.Callable[[Emitter, OpT], MirValue | None]], Rule]:
    """Register the rule for instructions of exactly `cls`. Its result is the instruction's value, if it has one."""

    def register(rule: ta.Callable[[Emitter, OpT], MirValue | None]) -> Rule:
        global _RULES_VERSION
        if cls in RULES:
            raise KeyError(cls)
        RULES[cls] = rule
        _RULES_VERSION += 1
        return rule

    return register
