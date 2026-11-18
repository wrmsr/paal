"""
Recipe -> MIR, in eager-localsplus mode (the dumb-but-correct default). The operand stack lives in frame->localsplus:
each instruction loads its inputs from fixed localsplus slots, runs its recipe, and stores its outputs back. The JIT
owns this plumbing (MIR loads/stores) and the control flow; it emits the _PyStackRef primitives, refcounts and
frame-state stores as runtime ops (paal/cpy: passes reason about them, then they expand inline - docs/38) and
indirect-calls runtime leaves through compile-time-constant addresses. The output still contains those ops:
cpy.pipeline.legalize makes it renderable.

Control flow: the front-end hands us a CFG of basic blocks. Because ALL frame state (locals and the operand stack) lives
in localsplus memory, a control-flow join needs no phis/block-arguments - values flow through memory and each block is
just a label. We emit one MIR block per (reachable) CFG block, ending it with the terminator its final instruction's
`control` dictates (ret / jmp / jnz-on-branch_flag). A synthetic `start` block materialises localsplus once and jumps to
the entry; every may_error leaf still splits a fresh continuation block inline.

GC safety (PEP 703): before each Python-running leaf call (may_error) and at every instruction boundary we set
frame->stackpointer to the live operand depth, so the collector always sees exactly the live stackrefs in localsplus.
(cpy.passes then drops the boundary stores nothing can observe - only a call or a return can look at the frame.) On
the error exit we leave the inputs live (the failing call's sync set the top), so frame teardown closes them.
"""
import dataclasses as dc
import itertools
import sys
import types
import typing as ta

from .. import _rt
from ..cpy.builder import FrameFunctionBuilder
from ..cpy.layout import object_layout
from ..feedback import BOUND_METHOD_BIT
from ..feedback import BUILTIN_BIT
from ..feedback import CLASS_RECEIVER_BIT
from ..feedback import INSTANCE_BITS
from ..feedback import POLYMORPHIC
from ..feedback import FeedbackBuffer
from ..mir import Function
from ..mir import Ty
from ..mir.nodes import Const
from ..mir.nodes import Temp
from ..mir.nodes import Value
from ..opinfo import Slot
from ..opinfo import eval_size
from ..opinfo import slot_name
from ..opinfo import slot_size_expr
from ..opinfo.intrinsics import AsObjectBorrow
from ..opinfo.intrinsics import AsObjectSteal
from ..opinfo.intrinsics import BoolFromInt
from ..opinfo.intrinsics import Borrow
from ..opinfo.intrinsics import BuildContainer
from ..opinfo.intrinsics import CallFunctionEx
from ..opinfo.intrinsics import CheckLocalBound
from ..opinfo.intrinsics import CleanupThrow
from ..opinfo.intrinsics import Close
from ..opinfo.intrinsics import CompareOp
from ..opinfo.intrinsics import DoCall
from ..opinfo.intrinsics import DoCallKw
from ..opinfo.intrinsics import Dup
from ..opinfo.intrinsics import EndAsyncFor
from ..opinfo.intrinsics import EndSend
from ..opinfo.intrinsics import Frame
from ..opinfo.intrinsics import Identity
from ..opinfo.intrinsics import Intrinsic
from ..opinfo.intrinsics import IsFalse
from ..opinfo.intrinsics import IsNone
from ..opinfo.intrinsics import IsNotNone
from ..opinfo.intrinsics import IsNull
from ..opinfo.intrinsics import IsTrue
from ..opinfo.intrinsics import LeafCall
from ..opinfo.intrinsics import LeafCallInt
from ..opinfo.intrinsics import LeafCallTable
from ..opinfo.intrinsics import LoadLocal
from ..opinfo.intrinsics import LoadSpecial
from ..opinfo.intrinsics import New
from ..opinfo.intrinsics import Null
from ..opinfo.intrinsics import Oparg
from ..opinfo.intrinsics import OpargExpr
from ..opinfo.intrinsics import OpargHi
from ..opinfo.intrinsics import OpargLo
from ..opinfo.intrinsics import Operand
from ..opinfo.intrinsics import PushExcInfo
from ..opinfo.intrinsics import Ref
from ..opinfo.intrinsics import SetFunctionAttribute
from ..opinfo.intrinsics import Steal
from ..opinfo.intrinsics import StoreLocal
from ..opinfo.intrinsics import SwapOp
from ..opinfo.intrinsics import Tstate
from ..opinfo.intrinsics import UnpackSequence
from ..opinfo.intrinsics import WithExceptStart
from ..opinfo.intrinsics import XClose
from ..utils import check
from ..utils.stdlib import dis
from .caches import AttrCacheEntry
from .caches import BuiltinCall
from .caches import CCall
from .caches import ClassAttrEntry
from .caches import ClassValueEntry
from .caches import ExcElision
from .caches import GlobalCacheCells
from .caches import KnownCall
from .caches import MethodCacheEntry
from .caches import PropertyCall
from .caches import RecordCtor
from .caches import StoreAttrEntry
from .caches import SuperAttrEntry
from .caches import module_attr_key
from .caches import record_ctor_key
from .floatlocals import INT_FEEDS
from .floatlocals import FloatLocalsPlan
from .floatlocals import int_const
from .floatlocals import touched
from .frontend import Block
from .frontend import DecodedCode
from .frontend import DecodedInstr
from .frontend import HandlerInfo
from .frontend import UnsupportedError
from .inline import InlinePlan
from .inline import inline_global_key
from .loops import LoopCarryPlan


Env: ta.TypeAlias = dict[str, Value]

# another engine's per-instruction hook (see _Lowering._site_hook): (the lowering, the instruction) -> what it lowered
# the instruction to, or None to leave it to the baseline
SiteHook: ta.TypeAlias = ta.Callable[['_Lowering', DecodedInstr], 'Env | None']


def bytecode_notes(code: types.CodeType) -> dict[int, str]:
    """
    {offset -> "24 LOAD_ATTR qty  (line 17)"} for each bytecode instruction of `code`: the comment the lowering writes
    ahead of its machine code when comments are on (docs/47).
    """

    out: dict[int, str] = {}
    for ins in dis.get_instructions(code):
        line = ins.positions.lineno if ins.positions is not None else None
        arg = ins.argrepr or (str(ins.arg) if ins.arg is not None else '')
        out[ins.offset] = f'{ins.offset} {ins.opname}' + (f' {arg}' if arg else '') + (
            f'  (line {line})' if line is not None else '')
    return out


@dc.dataclass(frozen=True)
class _Unboxed:
    """
    A register-mode VStack entry holding a raw machine number in a temp, not a boxed stackref: either a Py_ssize_t (a
    known compact int, |value| < 2**30; `is_float=False`) or an IEEE double (`is_float=True`). Produced by a specialized
    int/float op that forwards its result unboxed to a consuming op; reboxed (materialized) only when a boxed value is
    needed. The trace optimizer's core: intermediates never touch the heap. Int and float never mix in one chain (the
    feedback specializes a site as one or the other), so the flag is fixed per value.
    """

    val: Value
    is_float: bool = False


# A VStack slot is: None (boxed, in localsplus), a Value (a boxed stackref in a temp), or _Unboxed (raw int in a temp).
type _VEntry = Value | _Unboxed | None


@dc.dataclass(frozen=True)
class _InlineCtx:
    """
    Active while lowering an inlined callee's body into its scratch frame (docs/29). The callee runs eager with
    `self._lp` pointed at `scratch`; the caller's real call window stays intact and GC-visible, so a callee guard-miss /
    error just releases the live scratch refs and deopts-to-ceval at the CALL. `call_nlp`/`call_instr` are the caller's,
    for setting the caller frame's stackpointer + instr_ptr (its live depth is fixed at the call site through the body).
    """

    # the callee scratch-frame pointer (locals then operand stack)
    scratch: Value
    # callee locals span (operand stack begins here)
    callee_nlp: int
    # callee locals holding the owned arg dups (released on cleanup)
    argcount: int
    # the caller CALL: deopt sets instr_ptr here and re-runs the whole call in ceval
    call_instr: DecodedInstr
    # the caller's nlocalsplus (for the caller-frame stackpointer)
    call_nlp: int
    # a nested body (docs/44): `call_instr`/`call_nlp` are the OUTERMOST call's (the running frame is pinned there), and
    # this is the CALL in the enclosing body - a deopt here releases this body's scratch, then continues as the
    # enclosing body's deopt at that CALL (whose window is still in the enclosing scratch)
    outer_call: DecodedInstr | None = None


class _InlineGuardValues(ta.NamedTuple):
    """
    What an inline guard established on its hit path (docs/50): the function whose code the body is (the callable,
    or a bound method's __func__), and its __defaults__ tuple with its size when the call leaves parameters to them.
    """

    func_o: Value
    defaults: Value | None
    ndefaults: Value | None


class _PadKey(ta.NamedTuple):
    """What makes two exception landing pads interchangeable: one pad serves every site with the same key."""

    handler_target: int
    handler_level: int
    handler_lasti: bool
    fault_depth: int
    # the faulting instruction's offset - only distinguishes pads whose handler pushes `lasti`
    offset: int
    # record this frame in the traceback on the way in (an error raised here) - not for a re-raise
    traceback: bool
    # the `lasti` to push is what frame->instr_ptr says, not this site's offset (a RERAISE that restored it)
    restored: bool = False


@dc.dataclass(frozen=True)
class _PadSpec:
    """A landing pad to emit after all blocks: unwind from fault_depth to the handler, push the exception, jump."""

    label: str
    handler: HandlerInfo
    fault_depth: int
    offset: int
    traceback: bool
    restored: bool = False


# sys._is_immortal (3.14): is the object immortal now - and so for good
_is_immortal: ta.Callable[[ta.Any], bool] = getattr(sys, '_is_immortal', lambda obj: False)


##


# stackref-primitive intrinsic type -> the FrameFunctionBuilder method emitting it as a runtime op (paal/cpy/ops.py).
# Each takes the one stackref/object input; predicates yield a 0/1 word, the closers nothing, the rest a 64-bit value.
_SR_OPS: dict[type[Intrinsic], str] = {
    Borrow: 'sr_borrow',
    Dup: 'sr_dup',
    New: 'sr_new',
    Steal: 'sr_steal',
    AsObjectBorrow: 'sr_as_obj_borrow',
    AsObjectSteal: 'sr_as_obj_steal',
    IsNull: 'sr_is_null',
    IsFalse: 'sr_is_false',
    IsTrue: 'sr_is_true',
    IsNone: 'sr_is_none',
    IsNotNone: 'sr_is_not_none',
    Close: 'sr_close',
    XClose: 'sr_xclose',
}

# The frame exit on an exception: `error` records this frame in the traceback first (ceval's `error:` label), then falls
# into `error_raw`, which just returns NULL - the target of a re-raise, which ceval routes past `error:` (docs/41).
_ERROR_LABEL = 'error'

# Ops that deferred float locals pass through without being written back first (docs/48): their every path runs no
# Python that could look at the frame, or - UNPACK_SEQUENCE's generic path, FOR_ITER's, a back-edge's pending work -
# writes them back itself. (Closing a value can run a finalizer: as for carried locals, CAVEATS.md.) Plus the
# subscripts specialized from feedback, whose misses do the same (_fl_leaves).
_FL_PASS_OPS: frozenset[str] = frozenset({
    'COPY',
    'SWAP',
    'NOP',
    'NOT_TAKEN',
    'END_FOR',
    'POP_ITER',
    'POP_TOP',
    'EXTENDED_ARG',
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_LOAD_FAST',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'LOAD_SMALL_INT',
    'LOAD_CONST',
    'STORE_FAST',
    'STORE_FAST_STORE_FAST',
    'UNPACK_SEQUENCE',
    'POP_JUMP_IF_FALSE',
    'POP_JUMP_IF_TRUE',
    'POP_JUMP_IF_NONE',
    'POP_JUMP_IF_NOT_NONE',
    'JUMP_FORWARD',
    'JUMP_BACKWARD',
    'JUMP_BACKWARD_NO_INTERRUPT',
})
_ERROR_RAW_LABEL = 'error_raw'

# ops that call arbitrary Python and are followed by the post-call debugger check (docs/41)
_CALLS_PYTHON = frozenset({
    'CALL',
    'CALL_KW',
    'CALL_FUNCTION_EX',
    'WITH_EXCEPT_START',
})

# back-edges between full periodic checks (QSBR quiescent-state reports) in a long-running loop (docs/40)
_PERIODIC_EVERY = 64

# The object / stackref / frame layout the inlined runtime ops are written against (offsets from the _rt build).
_OBJ = object_layout()

# The interned bool singletons' PyObject* addresses, baked in as immediates (immortal, never relocated). id(x) is the
# object's address in CPython, so BoolFromInt materializes Py_True/Py_False with no allocation and no per-op C shim.
_PY_TRUE_ADDR = id(True)
_PY_FALSE_ADDR = id(False)

# PyLongObject layout for this build (offsets + tag constants), baked into the int-unbox fast path. int_type_addr is
# PyLong_Type's address, the type-guard immediate (id(int) would match, but keep the whole thing correct-by-build).
_LONG = _rt.get_long_layout()

# the interpreter's cached small ints: the constants an int local kept as a machine int can be fed (docs/58)
_SMALL_INTS = range(-_OBJ.small_int_neg_count, _OBJ.small_int_pos_count)
_PY_INT_ADDR = _LONG['int_type_addr']

# the sentinel the generated code returns to bail to the interpreter (the eval-frame hook recognizes it, then resumes
# the materialized frame in ceval and owns its lifecycle). Baked in as an immediate.
_DEOPT_SENTINEL = _rt.get_deopt_sentinel()
# a generator's yielded value is returned with a bit set (docs/61): the runtime, seeing it, leaves the frame
# suspended instead of tearing it down - and with a second, when the yield is a `yield from`'s
_YIELD_TAG, _YIELD_FROM_TAG = _rt.get_yield_tags()

# the DSL's name for a stack slot an instruction leaves alone (bytecodes.c)
_UNUSED_SLOT = 'unused'

# PyFloatObject layout for the float-arithmetic fast path (ob_fval offset + PyFloat_Type's guard address).
_FLOAT = _rt.get_float_layout()
_PY_FLOAT_ADDR = _FLOAT['float_type_addr']

# PyTypeObject layout for the method inline cache (tp_version_tag offset). ob_type_offset lets the hot guards read
# Py_TYPE(o) as one load at ob_type_offset - the exact op the paal_type shim wraps, minus the call.
_TYPE = _rt.get_type_layout()
_OB_TYPE_OFFSET = _TYPE['ob_type_offset']

# a direct C call's argument vector: this many words of per-function scratch (docs/54)
_C_CALL_MAX_ARGS = 8

# paal_plain_class_cache's index (docs/55): the top _PLAIN_CLASS_BITS bits of the type's address times a 64-bit odd
# constant (as a signed IL literal) - _rt's paal_plain_class_index
_PLAIN_CLASS_BITS = 10
_PLAIN_CLASS_HASH = 0x9E3779B97F4A7C15 - (1 << 64)


class _Lowering:
    def __init__(
            self,
            decoded: DecodedCode,
            *,
            nlocalsplus: int,
            helpers: dict[str, int],
            name: str,
            feedback: FeedbackBuffer | None = None,
            registers: bool = False,
            specialize: dict[int, str] | None = None,
            const_rhs: dict[int, int] | None = None,
            method_cache: dict[int, MethodCacheEntry] | None = None,
            deopt_at: frozenset[int] | None = None,
            loop_carry: LoopCarryPlan | None = None,
            float_locals: FloatLocalsPlan | None = None,
            inline_plans: dict[int, InlinePlan] | None = None,
            attr_cache: dict[int, AttrCacheEntry] | None = None,
            consts: tuple[object, ...] | None = None,
            global_cells: GlobalCacheCells | None = None,
            global_forms: ta.Mapping[int, str] | None = None,
            record_ctors: dict[int, RecordCtor] | None = None,
            builtin_calls: dict[int, BuiltinCall] | None = None,
            direct_calls: bool = False,
            class_values: dict[int, ClassValueEntry] | None = None,
            fused_nulls: frozenset[int] | None = None,
            known_calls: dict[int, KnownCall] | None = None,
            dunder_calls: dict[int, MethodCacheEntry] | None = None,
            count_generic_ops: bool = False,
            ctor_splices: dict[int, InlinePlan] | None = None,
            c_calls: dict[int, CCall] | None = None,
            exc_elisions: dict[int, ExcElision] | None = None,
            super_attrs: dict[int, SuperAttrEntry] | None = None,
            class_attrs: dict[int, ClassAttrEntry] | None = None,
            property_plans: dict[int, InlinePlan] | None = None,
            property_calls: dict[int, PropertyCall] | None = None,
            watch_dicts: tuple[int, int] | None = None,
            names: tuple[str, ...] | None = None,
            store_cache: dict[int, StoreAttrEntry] | None = None,
            poly_method_cache: dict[int, tuple[MethodCacheEntry, ...]] | None = None,
            notes: dict[int, str] | None = None,
            header: str | None = None,
            site_hook: SiteHook | None = None,
    ) -> None:
        super().__init__()

        # another engine's way in (paal.engines): asked first, at every instruction, to lower it; None from it means
        # "not mine" and the instruction is lowered as it would have been. The baseline's own compiles have no hook.
        self._site_hook = site_hook

        # comments (docs/47): {offset -> a bytecode instruction's note} - the code's own, swapped for a callee's while
        # its body is spliced - and the function's header line; None when comments are off
        self._notes = notes
        self._note_prefix = ''
        self._header = header

        self._decoded = decoded
        self._nlp = nlocalsplus
        self._h = helpers

        # optional type-specialization plan: {BINARY_OP offset -> the _PyLong_* fast-path symbol}. Each such site emits
        # a type guard (both operands exactly int) around a direct long-arithmetic call, falling through to the generic
        # BINARY_OP lowering (the inline deopt) when the guard fails. Built from recorded feedback; None => none.
        self._specialize = specialize or {}

        # optional type-feedback plan: when set, an instrumented instruction records its left operand's type into the
        # per-code feedback buffer (address baked in from `feedback.addr`) before running its recipe. None => dumb 1:1.
        self._feedback = feedback

        # {offset -> constant int}: a specialized int site whose right operand is a compile-time small-int constant; the
        # fast path bakes the value and drops that operand's type/compact guard + unbox (a directly-correct block win).
        self._const_rhs = const_rhs or {}

        # {LOAD_ATTR offset -> (type_addr, version, func_addr)}: the method inline cache. Guard receiver type identity +
        # tp_version_tag; on a hit push the cached (func, receiver-as-self), skipping the attribute lookup + the bound-
        # method allocation. Only for dict-less receiver types, where no instance attribute can shadow the class method.
        self._method_cache = method_cache or {}

        # {LOAD_ATTR offset -> (type version, value byte offset, valid byte offset)}: instance-value attribute caches -
        # CPython's LOAD_ATTR_INSTANCE_VALUE, guards and all (docs/39). A miss is the generic getattr.
        self._attr_cache = attr_cache or {}
        # {LOAD_ATTR offset -> ClassValueEntry}: a class attribute read through the instance (docs/52)
        self._class_values = class_values or {}
        # {LOAD_ATTR offset -> ClassAttrEntry}: a class receiver's attribute (docs/52)
        self._class_attrs = class_attrs or {}
        # {LOAD_ATTR offset -> the property getter's inline plan} (docs/52)
        self._property_plans = property_plans or {}
        self._property_calls = property_calls or {}  # {LOAD_ATTR offset -> a property's getter called} (docs/55)
        # (globals, builtins) by address (docs/55): the dicts this code was compiled for - checked against the frame's
        # on entry, so its LOAD_GLOBAL cells may be read by their watched word. None: the versioned cells only.
        self._watch_dicts = watch_dicts if global_cells is not None and global_cells.watchable else None
        # PUSH_NULL offsets a plain-form method read before them has fused (docs/52): the pair (func, self) or
        # (attr, NULL) is complete at that read, so the PUSH_NULL lowers to nothing
        self._fused_nulls = fused_nulls or frozenset()

        # the code object's co_consts, when known: LOAD_CONST pushes a pinned (tagged) constant - no call, no refcount
        self._consts = consts

        # the optimizing tier's CALL: paal_call_py, CPython's CALL_PY_EXACT_ARGS frame push for plain functions
        # (docs/42)
        self._direct_calls = direct_calls

        # the code object's co_names, when known (pinned by the code object, so their addresses can be baked)
        self._names = names

        # {STORE_ATTR offset -> StoreAttrEntry}: CPython's STORE_ATTR_INSTANCE_VALUE / _SLOT (docs/43)
        self._store_cache = store_cache or {}

        # {LOAD_ATTR offset -> two-way method cache entries} (docs/43)
        self._poly_method_cache = poly_method_cache or {}

        # LOAD_GLOBAL's self-filling cache cells (docs/42): CPython's LOAD_GLOBAL_MODULE / _BUILTIN guards, read from a
        # per-site cell the slow path fills. None => the plain paal_load_global call (the baseline tier).
        self._global_cells = global_cells
        # {LOAD_GLOBAL offset -> 'module' | 'builtin'}: the form the previous tier's cell settled on (docs/54): the
        # optimizing tier emits that form's hit path alone; the other form is a deopt (a storm recompiles)
        self._global_forms = global_forms or {}
        self._record_ctors = record_ctors or {}  # {CALL offset -> a NamedTuple constructed directly} (docs/45)
        self._builtin_calls = builtin_calls or {}  # {CALL offset -> a builtin called: isinstance, len} (docs/50)
        self._known_calls = known_calls or {}  # {CALL offset -> the function the plan pinned} (docs/54)
        # {CALL offset -> its type and that type's __call__}: an instance called (docs/71)
        self._dunder_calls = dunder_calls or {}
        self._count_generic_ops = count_generic_ops  # PAAL_DIAG=generic_ops: a count call in every generic lowering
        self._ctor_splices = ctor_splices or {}  # {CALL / CALL_KW offset -> the constructor splice} (docs/54)
        self._c_calls = c_calls or {}  # {CALL offset -> a C callable called directly} (docs/54)
        self._exc_elisions = exc_elisions or {}  # {LOAD_ATTR / DELETE_ATTR offset -> the raise elided} (docs/54)
        self._super_attrs = super_attrs or {}  # {LOAD_SUPER_ATTR offset -> the pinned method} (docs/54)
        # {a handler body's POP_EXCEPT offset -> the label an elided raise lands on}
        self._elide_targets = {e.target: f'elide{e.target}' for e in self._exc_elisions.values()}
        self._elide_scratch: Temp | None = None  # the handler's exception class, read through its cell (run())
        self._ccall_scratch: Temp | None = None  # the direct C calls' result word + argument vector (set in run())
        self._builtin_scratch: Temp | None = None  # one word the builtin paths meet in (set in run())
        self._all_global_cells = global_cells  # (inlined bodies' cells included; not swapped out while splicing)

        # bytecode offsets at which to bail out to the interpreter: the JIT runs the prefix, then materializes the frame
        # and hands it to ceval to resume from that offset (the fall-back-to-ceval escape hatch the optimizing tier will
        # emit at guard-fail points; also a test hook for the resume machinery).
        # ... and (docs/61) every CLEANUP_THROW: the handler of an exception thrown into a suspended `yield from`,
        # which only a throw() or close() - the interpreter's - reaches
        self._deopt_at = (deopt_at or frozenset()) | frozenset(
            i.offset for i in decoded.instrs if i.opinfo.name == 'CLEANUP_THROW')

        # each instruction's successor in bytecode order (where a post-call deopt resumes)
        by_offset = sorted(decoded.instrs, key=lambda i: i.offset)
        self._next_offset = {a.offset: b.resume_offset for a, b in itertools.pairwise(by_offset)}
        self._fl_next_instr = {a.offset: b for a, b in itertools.pairwise(by_offset)}

        # optional register-decoupling mode (a first step toward CFG virtualization): when on, a straight-line run of
        # simple ops keeps operand-stack values in MIR temps instead of round-tripping localsplus, materializing to
        # localsplus before every other op / safepoint / block boundary. Off => the dumb 1:1 eager-localsplus executor,
        # byte-identical to before (nothing below touches the vstack).
        self._registers = registers

        # loop-carried unboxing (docs/26): keep the plan's carried locals unboxed-in-register across the loop back-edge.
        # `_carried_scratch` maps each carried local index -> its stack-alloc'd scratch pointer (a raw Py_ssize_t home,
        # GC-invisible); filled in run(). `_cur_region` tracks whether the block being lowered is inside the loop region
        # (only there do carried loads/stores read/write scratch; outside, the local lives boxed in localsplus).
        self._loop = loop_carry

        self._carried_scratch: dict[int, Temp] = {}

        self._cur_region = False
        self._cur_is_header = False

        # deferred float locals (docs/48): each plan local's double lives in a home - a per-invocation array indexed by
        # local - and its bit in the pending word is set while the frame slot holds a stale box; both alloc'd in run().
        # `_fl_dirty`: the locals stored deferred in the block being lowered, so known pending - reads take the double.
        # `_fl_lp`: the frame's own localsplus (an inlined body points _lp at its scratch).
        self._fl = float_locals if registers else None
        self._fl_area: Temp = Temp('fl_area')
        self._fl_pending: Temp = Temp('fl_pending')
        self._fl_dirty: set[int] = set()
        self._fl_lp: Temp = Temp('lp')
        # the homes analysis (_fl_plan): per block, the locals whose home holds their value on entry (on every path in);
        # the STORE_FASTs that keep their local as a double; the LOAD_CONSTs of a float that feed one. `_fl_stored`:
        # the locals stored as a double in the block being lowered (known pending).
        self._fl_entry: dict[str, frozenset[int]] = {}
        # ... and those *known* on entry (docs/58): held, or held once and not written since but by a kept store - what
        # an op that runs Python may read back after it. `_fl_known`: the same for the block being lowered (a superset
        # of `_fl_dirty`). `_fl_need`: per instruction offset, the locals read raw after it before the next such op.
        self._fl_entry_known: dict[str, frozenset[int]] = {}
        self._fl_known: set[int] = set()
        self._fl_need: dict[int, frozenset[int]] = {}
        # ... and those every path after it writes back before storing them again (_fl_plan). `_fl_boxed_feeds`: the
        # STORE_FASTs of a raw value that are ordinary stores for that reason - the local stays known across them.
        self._fl_boxed: dict[int, frozenset[int]] = {}
        self._fl_boxed_feeds: set[int] = set()
        # the locals held at some point of the function (what the metadata reports as deferred)
        self._fl_ever: frozenset[int] = frozenset()
        self._fl_kept: set[int] = set()
        self._fl_const_feeds: set[int] = set()
        self._fl_stored: set[int] = set()
        # ... and `_fl_clean`: the held locals known *not* pending there - read back from the frame, or written back,
        # earlier in the block and not stored since. A flush point has nothing to test for them (docs/58).
        # `_fl_flushed`: everything was written back earlier in the block, on its one path - so only what the block
        # has stored since can be pending, and `_fl_stored` names it.
        self._fl_clean: set[int] = set()
        self._fl_flushed = False
        # (LOAD offset, half) of a held local's read whose value would be boxed onto the operand stack before anything
        # took it as a double: those push the frame's box, the local written back first if pending
        self._fl_frame_loads: set[tuple[int, int]] = set()

        # speculative method inlining: {CALL offset -> InlinePlan}. A recognized CALL guards the callable == the cached
        # func and, on a hit, splices the callee's body into the caller (docs/29); a miss is the normal call.
        self._inline_plans = inline_plans or {}
        # {id(plan) -> its callee scratch frame}, for every plan - second arms and nested plans too - alloc'd in run()
        self._plan_scratch: dict[int, Temp] = {}
        self._inline_ctx: _InlineCtx | None = None  # set while splicing a callee body
        self._inline_deopts: list[tuple[str, int]] = []  # (label, fault_depth) deopt blocks to emit after the body
        self._inline_forwarded: _Unboxed | None = None  # a nested call's unboxed result, for its enclosing body

        # per register-mode block: operand slots (boxed temp / unboxed temp / None)
        self._vstack: list[_VEntry] = []

        self._b = FrameFunctionBuilder(name)
        if notes is not None:
            self._b.fn.meta['comments'] = True

        self._k = 0

        self._frame = self._b.param('frame')
        self._tstate = self._b.param('tstate')

        self._lp: Temp = Temp('lp')  # set in run()

        # exception landing pads: an error inside a protected range routes here to unwind the operand stack to the
        # handler depth, push the exception, and jump to the handler. Keyed so identical (handler, fault-depth, offset)
        # sites share one pad; emitted after all blocks (a pad can't be woven into the block it fires from).
        self._pads: dict[_PadKey, str] = {}
        self._pad_specs: list[_PadSpec] = []

        # carried-region error pads: a generic may-error edge inside a carried region (the backedge's periodic check)
        # flushes the carried locals before the frame exit, so an interrupt's traceback observes current values.
        self._region_error_pads: dict[tuple[int, bool], str] = {}

    # helpers

    def _fnptr(self, addr: int) -> Temp:
        return self._b.copy(addr)

    def _pinned_const(self, obj: ta.Any) -> Const:
        # a code constant as a tagged stackref (sr_pinned), declared immortal when it is: this build interns and
        # immortalizes every constant but a nested code object, and what is immortal needs no reference taken where
        # it is returned or stored (docs/56)
        return self._b.sr_pinned(id(obj), immortal=_is_immortal(obj))

    def _slot_addr(self, index: int) -> Temp:
        return self._b.add(self._lp, index * 8)

    def _sync_sp(self, depth: int) -> None:
        # While inlining, the caller frame's live operands are its (untouched) call window - a fixed depth; the callee's
        # own operands live in the GC-invisible scratch, not this frame. So keep the caller stackpointer pinned at the
        # call site regardless of the callee's depth.
        if self._inline_ctx is not None:
            ctx = self._inline_ctx
            self._b.set_stacktop(ctx.call_nlp + ctx.call_instr.stack_depth)
            return

        self._b.set_stacktop(self._nlp + depth)

    def _set_instr_ptr(self, instr: DecodedInstr) -> None:
        # Point frame->instr_ptr at this instruction so a raising helper (or a callee introspecting the frame) sees the
        # right bytecode offset -> line. Emitted at every may-error point; combined with sync_sp it is the safepoint.
        # While inlining, the running frame is the caller's, so point at the CALL (the callee has no frame of its own).
        if self._inline_ctx is not None:
            instr = self._inline_ctx.call_instr
        self._b.set_instr_ptr(instr.offset)

    def _new_cont(self, *, cold: bool = False) -> str:
        # a continuation label; `cold` lays its block out after the hot ones (docs/54) - as is any continuation made
        # while a cold block is being emitted (a generic fallback's own branches)
        self._k += 1
        label = f'k{self._k}'
        if cold or self._b.cur_cold:
            self._b.mark_cold(label)
        return label

    @staticmethod
    def _oparg(expr: OpargExpr, instr: DecodedInstr) -> int:
        if isinstance(expr, Oparg):
            return instr.oparg
        if isinstance(expr, OpargHi):
            return instr.oparg >> 4
        if isinstance(expr, OpargLo):
            return instr.oparg & 15
        raise TypeError(expr)

    def _operand(self, op: Operand, env: Env, instr: DecodedInstr) -> tuple[Ty, Value]:
        if isinstance(op, Ref):
            return (Ty.L, env[op.name])
        if isinstance(op, Frame):
            return (Ty.L, self._frame)
        if isinstance(op, Tstate):
            return (Ty.L, self._tstate)
        if isinstance(op, OpargExpr):
            return (Ty.W, Const(self._oparg(op, instr)))
        raise TypeError(op)

    # the work

    def run(self) -> Function:
        self._b.block('start')
        if self._header is not None:
            self._b.comment(self._header)

        self._lp = self._b.localsplus()
        # the frame layout, for cpy.passes.forward_frame_slots: slots >= nlocalsplus are the operand stack
        self._b.fn.meta['localsplus'] = self._lp
        self._b.fn.meta['nlocalsplus'] = self._nlp

        # the instrumentation version at entry, for the debugger checks after calls and on back-edges (docs/41)
        self._entry_ivers: Value | None = None
        if self._property_calls or \
                any(i.opinfo.name in _CALLS_PYTHON or i.opinfo.name == 'JUMP_BACKWARD' for i in self._decoded.instrs):
            self._entry_ivers = self._b.and_(
                self._b.load(self._b.add(self._tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L),
                ~_OBJ.eval_events_mask)

        # the back-edge periodic check's countdown (docs/40): a per-invocation home QBE promotes to a register; 1 so the
        # first back-edge of every invocation does the full check. Not where an invocation is a generator's resume
        # (docs/69): a loop that yields once an iteration is entered once an iteration, and made the full check - a
        # call into the runtime - every time round. A resume comes through the runtime, which checks what the call
        # would have (monitoring, before it enters the code at all) and reports the quiescent state itself
        # (paal_rt_run_native); the countdown is then only for the loop that goes round without yielding.
        self._periodic_countdown: Temp | None = None
        if any(i.opinfo.name == 'JUMP_BACKWARD' for i in self._decoded.instrs):
            resumed = any(i.opinfo.control == 'yield' for i in self._decoded.instrs)
            self._periodic_countdown = self._b.alloc8(8)
            self._b.store(_PERIODIC_EVERY if resumed else 1, self._periodic_countdown, ty=Ty.L)

        if self._loop is not None:
            # one 8-byte scratch home per carried local (allocs must live in the start block, per QBE).
            for local in sorted(self._loop.carried):
                self._carried_scratch[local] = self._b.alloc8(8)

        if self._builtin_calls or any(
                sub.builtin_calls
                for plan in [*self._inline_plans.values(), *self._property_plans.values(), *self._ctor_splices.values()]
                for sub in plan.tree()):
            self._builtin_scratch = self._b.alloc8(8)
        self._send_scratch: Temp | None = None
        if any(i.opinfo.name == 'SEND' for i in self._decoded.instrs):
            self._send_scratch = self._b.alloc8(8)  # (where paal_send leaves the value)
        if self._c_calls:
            self._ccall_scratch = self._b.alloc8(8 * (3 + _C_CALL_MAX_ARGS))
        if self._exc_elisions:
            self._elide_scratch = self._b.alloc8(8)

        if self._fl is not None:
            self._fl_plan()
        if self._fl is not None:  # (_fl_plan drops a plan under which nothing is ever held)
            self._b.fn.meta['deferred_locals'] = self._fl_ever
            self._fl_lp = self._lp
            self._fl_area = self._b.alloc8(8 * (max(self._fl.locals) + 1))
            self._fl_pending = self._b.alloc8(8)
            self._b.store(0, self._fl_pending, ty=Ty.L)

        for plan in [*self._inline_plans.values(), *self._property_plans.values(), *self._ctor_splices.values()]:
            # one scratch frame per inlined body (callee locals + operand stack), GC-invisible, per-invocation - each
            # arm and each nested body its own (a nested body runs while its enclosing body's scratch is live).
            for sub in plan.tree():
                # (+ one word: where a branching body's returns meet - docs/50)
                self._plan_scratch[id(sub)] = self._b.alloc8(sub.callee_framesize * 8 + 8)
                self._b.fn.meta.setdefault('private_bases', []).append(self._plan_scratch[id(sub)])

        if self._watch_dicts is not None:
            # The watched globals' premise (docs/55): this frame runs with the very globals and builtins dicts the
            # cells are registered under. A code object can back functions of other modules; such a frame resumes
            # in the interpreter from its first instruction (nothing has run), and a code that keeps arriving so is
            # recompiled without the premise (the storm names this offset).
            first = self._decoded.instrs[0]
            same_globals, same_builtins = self._new_cont(), self._new_cont()
            other = self._new_cont(cold=True)
            g = self._b.load(self._b.add(self._frame, _OBJ.frame_globals_offset), ty=Ty.L)
            self._b.jnz(self._b.cmp('ceql', g, self._watch_dicts[0], ty=Ty.W), same_globals, other)
            self._b.block(same_globals)
            bi = self._b.load(self._b.add(self._frame, _OBJ.frame_builtins_offset), ty=Ty.L)
            self._b.jnz(self._b.cmp('ceql', bi, self._watch_dicts[1], ty=Ty.W), same_builtins, other)
            self._b.block(other)
            self._emit_deopt_to_ceval(first)
            self._b.block(same_builtins)
        self._enter()

        # the bytecode ranges that are loop bodies - from a backward jump's target to the jump - for Block.loop: where
        # the expansion's inline refcount fast paths pay for their size (docs/56)
        loop_ranges = [
            (i.target, i.offset) for i in self._decoded.instrs if i.target is not None and i.target <= i.offset]
        for block in self._decoded.blocks:
            self._b.in_loop = any(lo <= block.offset <= hi for lo, hi in loop_ranges)
            self._block(block)
        self._b.in_loop = False

        for spec in self._pad_specs:
            self._emit_pad(spec)

        for (fault_depth, traceback), label in self._region_error_pads.items():
            self._b.block(label, cold=True)
            if traceback:
                self._emit_traceback_here()
            self._flush_carried(fault_depth)
            self._b.jmp(_ERROR_RAW_LABEL)

        self._b.block(_ERROR_LABEL, cold=True)
        self._emit_traceback_here()
        self._b.jmp(_ERROR_RAW_LABEL)
        self._b.block(_ERROR_RAW_LABEL, cold=True)
        self._fl_flush_side()  # the frame exit: a traceback's frame sees every local (docs/48)
        self._b.ret(0)
        return self._b.fn

    def _enter(self) -> None:
        # From the prologue into the code. A function starts at its first block. A generator's frame (docs/61) is
        # entered once per resumption, wherever it was suspended: after RETURN_GENERATOR the first time, after the
        # YIELD_VALUE it last left by from then on - by this code or by the interpreter, which may have run any part
        # of it (a throw(), a deopt). The frame's instr_ptr says which: each such point is the instruction after a
        # block that ends in one of the two, and that block's successor starts there (its operand stack as the frame
        # holds it: the sent value on top). A frame at the very first instruction is the function's own call, which
        # the runtime gives to the interpreter - handled all the same: the entry block runs to RETURN_GENERATOR and
        # hands over. Anywhere else is not a place this code knows: the frame goes to the interpreter untouched.
        resumes = sorted(
            (block.instrs[-1].offset + _OBJ.codeunit_size, block.successors[0])
            for block in self._decoded.blocks if block.instrs[-1].opinfo.control == 'yield')
        if not resumes:
            self._b.jmp(self._decoded.entry_label)
            return
        ip = self._b.load(self._b.add(self._frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)
        at = self._b.sub(ip, self._b.bytecode)
        for offset, label in [*resumes, (self._decoded.instrs[0].resume_offset, self._decoded.entry_label)]:
            other = self._new_cont()
            self._b.jnz(self._b.cmp('ceql', at, offset, ty=Ty.W), label, other)
            self._b.block(other)
        self._b.ret(_DEOPT_SENTINEL)

    def _lower_yield(self, instr: DecodedInstr) -> None:
        # YIELD_VALUE (retval -- value), bytecodes.c: the frame is left as ceval leaves it - instr_ptr at the next
        # instruction (the RESUME, where the interpreter would go on), the stackpointer below the value (the sent
        # value is pushed there by whoever resumes) - and the value returned as an object of its own: a borrowed or
        # deferred reference becomes a new one, as PyStackRef_MakeHeapSafe makes it. The rest of the suspension -
        # the generator's state, the exception state it lent the thread, the frame's unlinking - is the runtime's,
        # told by the tag (paal_rt_run_native). YIELD_VALUE itself never raises. Its oparg 1 is a `yield from`
        # passing on what its receiver yielded: the same, with the generator left "suspended in a yield from" - the
        # receiver on top of its stack, where throw(), close() and gi_yieldfrom look for it.
        if instr.oparg not in (0, 1):
            raise UnsupportedError('unsupported_op', f'YIELD_VALUE {instr.oparg} at {instr.offset}')
        if self._inline_ctx is not None or self._fl_active() or self._cur_region:
            raise UnsupportedError('yield', f'YIELD_VALUE at {instr.offset} inside an inlined body or a carried loop')
        depth = instr.stack_depth
        value = self._b.sr_as_obj_steal(self._b.load(self._slot_addr(self._nlp + depth - 1), ty=Ty.L))
        self._sync_sp(depth - 1)
        self._b.set_instr_ptr(instr.offset + _OBJ.codeunit_size)
        self._b.ret(self._b.or_(value, _YIELD_TAG | (_YIELD_FROM_TAG if instr.oparg else 0)))

    def _lower_send(self, instr: DecodedInstr, successors: tuple[str, ...]) -> None:
        # SEND (receiver, v -- receiver, retval), the path ceval takes under an eval-frame hook (bytecodes.c _SEND):
        # paal_send gives the receiver the value - its tp_iternext for None on an iterator, else its `send` - and
        # says how that ended. Yielded: the value replaces `v` and falls through to the YIELD_VALUE. Finished: its
        # return value does, and SEND jumps to its target (the END_SEND). Raised: `v` is closed and the unwinding
        # sees the receiver alone.
        finished, yielded = successors
        depth = instr.stack_depth
        receiver = self._borrow_obj(self._b.load(self._slot_addr(self._nlp + depth - 2), ty=Ty.L))
        v = self._borrow_obj(self._b.load(self._slot_addr(self._nlp + depth - 1), ty=Ty.L))
        self._sync_sp(depth)  # (the receiver's code is arbitrary Python: both operands visible meanwhile)
        self._set_instr_ptr(instr)
        out = check.not_none(self._send_scratch)
        how = check.not_none(self._b.call(
            self._fnptr(self._h['paal_send']),
            [(Ty.L, self._tstate), (Ty.L, receiver), (Ty.L, v), (Ty.L, out)], ty=Ty.W))
        self._close_slot(self._nlp + depth - 1, 'paal_sr_close')
        ok = self._new_cont()
        self._b.jnz(self._b.cmp('csltw', how, 0, ty=Ty.W), self._error_dest(instr, depth - 1), ok)
        self._b.block(ok)
        self._b.store(self._b.sr_steal(self._b.load(out, ty=Ty.L)), self._slot_addr(self._nlp + depth - 1), ty=Ty.L)
        self._b.jnz(how, finished, yielded)

    def _lower_end_async_for(self, instr: DecodedInstr) -> Env:
        # END_ASYNC_FOR (awaitable, exc --): a StopAsyncIteration ends the loop - both operands closed; anything
        # else is raised again from here (paal_end_async_for sets it), unwinding with both still on the stack and
        # no traceback entry added, as ceval's `goto exception_unwind`.
        depth = instr.stack_depth
        exc = self._borrow_obj(self._b.load(self._slot_addr(self._nlp + depth - 1), ty=Ty.L))
        self._sync_sp(depth)
        self._set_instr_ptr(instr)
        ended = check.not_none(self._b.call(
            self._fnptr(self._h['paal_end_async_for']), [(Ty.L, self._tstate), (Ty.L, exc)], ty=Ty.W))
        done = self._new_cont()
        self._b.jnz(ended, done, self._error_dest(instr, depth, traceback=False))
        self._b.block(done)
        self._close_slot(self._nlp + depth - 1, 'paal_sr_close')
        self._close_slot(self._nlp + depth - 2, 'paal_sr_close')
        self._sync_sp(depth - 2)
        return {}

    def _lower_load_deref(self, instr: DecodedInstr) -> Env:
        # LOAD_DEREF (-- value), bytecodes.c: the cell's value as _PyCell_GetStackRef reads it under free threading -
        # loaded, then made a reference by _Py_TryIncrefCompareStackRef (sr_try_new_compare: nothing to count for an
        # immortal or a deferred object, a plain increment for one this thread owns). An empty cell, or a value
        # another thread owns or has just replaced, is paal_load_deref - the same read with its lock and its
        # UnboundLocalError. A closure's variables are read on every call of it: 1066 calls of that helper for one
        # query of sql_render (docs/62).
        depth = instr.stack_depth
        out = self._slot_addr(self._nlp + depth)
        cell = self._borrow_obj(self._b.load(self._slot_addr(instr.oparg), ty=Ty.L))
        ref_addr = self._b.add(cell, _OBJ.cell_ref_offset)
        value = self._b.load(ref_addr, ty=Ty.L)
        bound = self._new_cont()
        got = self._new_cont()
        slow = self._new_cont(cold=True)
        done = self._new_cont()
        self._b.jnz_nonnull(value, bound, slow)
        self._b.block(bound)
        ref = self._b.sr_try_new_compare(ref_addr, value)
        self._b.jnz_nonnull(ref, got, slow)
        self._b.block(got)
        self._b.store(ref, out, ty=Ty.L)
        self._b.jmp(done)
        self._b.block(slow)
        self._sync_sp(depth)
        self._set_instr_ptr(instr)
        obj = check.not_none(self._b.call(
            self._fnptr(self._h['paal_load_deref']),
            [(Ty.L, self._tstate), (Ty.L, self._frame), (Ty.W, Const(instr.oparg))], ty=Ty.L))
        ok = self._new_cont()
        self._b.jnz_nonnull(obj, ok, self._error_dest(instr, depth))
        self._b.block(ok)
        self._b.store(self._b.sr_steal(obj), out, ty=Ty.L)
        self._b.jmp(done)
        self._b.block(done)
        self._sync_sp(depth + 1)
        return {}

    def _lower_end_send(self, instr: DecodedInstr) -> Env:
        # END_SEND (receiver, value -- val): the value moves down over the finished receiver, which is closed
        depth = instr.stack_depth
        low = self._slot_addr(self._nlp + depth - 2)
        receiver = self._b.load(low, ty=Ty.L)
        self._b.store(self._b.load(self._slot_addr(self._nlp + depth - 1), ty=Ty.L), low, ty=Ty.L)
        self._sync_sp(depth - 1)
        self._b.sr_close(receiver)
        return {}

    def _block(self, block: Block) -> None:
        # (handler-only bytecode blocks stay in bytecode order: laying them out cold correlated with a box-count test
        # failing - unproven, docs/54)
        self._b.block(block.label)

        # loop-carried unboxing: is this block inside the loop region (where carried locals live in scratch, not boxed
        # in localsplus)? Set before lowering any instruction so the carried load/store/compare paths see it. The header
        # is where we route the loop-exit edge through a carried flush (rebox scratch -> localsplus on the way out).
        self._cur_region = self._loop is not None and block.label in self._loop.region
        self._cur_is_header = self._loop is not None and block.label == self._loop.header

        if self._registers:
            # the operand stack entering a block is fully materialized (predecessors flushed to localsplus at their
            # exits), so every entry starts as None (in localsplus at its position).
            self._vstack = [None] * block.instrs[0].stack_depth
        # the locals whose homes hold their values on every path in (docs/48)
        self._fl_dirty = set(self._fl_entry.get(block.label, ())) if self._fl_active() else set()
        self._fl_known = set(self._fl_entry_known.get(block.label, ())) if self._fl_active() else set()
        self._fl_stored = set()
        self._fl_clean = set()
        self._fl_flushed = False

        if self._deopt_at:
            for i, instr in enumerate(block.instrs):
                if instr.offset in self._deopt_at:
                    # run the block's prefix in the JIT, then bail to ceval to resume from this instruction onward.
                    for prefix in block.instrs[:i]:
                        self._note(prefix)
                        self._step(prefix)
                    if self._registers:
                        self._materialize()
                    self._emit_deopt_to_ceval(instr)  # (writes back the deferred float locals: the block ends here)
                    self._fl_dirty.clear()
                    return

        last = block.instrs[-1]
        if last.opinfo.control == 'yield':
            # a generator's frame leaves the native code (docs/61): everything of it is in the frame by then
            if self._loop is not None and block.label == self._loop.preheader:
                raise UnsupportedError('yield', f'a carried loop entered from the yield at {last.offset}')
            for instr in block.instrs[:-1]:
                self._note(instr)
                self._step(instr)
            if self._registers:
                self._materialize()
            self._note(last)
            if last.opinfo.name == 'YIELD_VALUE':
                self._lower_yield(last)
            else:
                self._emit_deopt_to_ceval(last)  # RETURN_GENERATOR: the interpreter makes the generator
            return
        if last.opinfo.control in ('for_iter', 'reraise', 'raise', 'send'):
            for instr in block.instrs[:-1]:
                self._note(instr)
                self._step(instr)
            if self._registers:
                self._materialize()  # the bespoke tail ops read the operand stack from localsplus
            if last.opinfo.control == 'for_iter':
                self._fl_block_end(block)  # (its generic __next__ writes back what is still deferred)
            elif self._fl_active():
                self._fl_flush_main(len(self._vstack))  # raising may construct the exception: arbitrary Python
            self._note(last)
            if last.opinfo.control == 'for_iter':
                self._lower_for_iter(last, block.successors)  # emits its own terminators
            elif last.opinfo.control == 'send':
                self._lower_send(last, block.successors)
            elif last.opinfo.control == 'reraise':
                self._lower_reraise(last)
            else:
                self._lower_raise(last)
            return

        env: Env = {}
        # a block's deferred float stores are settled before its last instruction when that one does not touch them
        # (docs/48): a back-edge's pending work, a branch's exit, see the frame up to date
        settle_early = self._fl_active() and not self._fl_touches(last)
        for instr in block.instrs:
            if settle_early and instr is last:
                self._fl_block_end(block)
            self._note(instr)
            if (landing := self._elide_targets.get(instr.offset)) is not None:
                self._enter_elided_handler(instr, landing)
            env = self._step(instr)
        if not settle_early:
            self._fl_block_end(block)
        if self._registers:
            self._materialize()  # flush before the terminator: the successor block reads the stack from localsplus
        if self._loop is not None and block.label == self._loop.preheader:
            self._emit_preheader_unbox()  # unbox each carried local once, on the single edge into the loop
        self._terminate(block.instrs[-1], env, block.successors)

    def _note(self, instr: DecodedInstr) -> None:
        # a bytecode instruction's comment, when comments are on (docs/47)
        if self._notes is not None:
            self._b.comment(self._note_prefix + self._notes.get(instr.offset, f'{instr.offset} {instr.opinfo.name}'))

    def _step(self, instr: DecodedInstr) -> Env:
        # One instruction in the block. In register mode a small whitelist of simple ops is handled directly on the
        # vstack (keeping values in temps); everything else materializes the vstack to localsplus and takes the proven
        # eager path unchanged. In eager mode this is just `_instr`.
        if not self._registers:
            return self._instr(instr)
        if instr.offset in self._fused_nulls:
            # the PUSH_NULL a plain-form method read has fused (docs/52): its slot is already written, and the
            # vstack must not push over it - it just grows to the new depth, all in localsplus
            self._materialize()
            self._sync_sp(instr.stack_depth + 1)
            self._vstack = [None] * (instr.stack_depth + 1)
            return {}
        if self._reg_specialized_binop(instr):  # trace: forward an int add/sub result unboxed
            return {}
        if self._reg_specialized_compare(instr):  # carried loops: int compare on the vstack (no counter rebox)
            return {}
        if self._reg_float_compare(instr):  # a float compare on the vstack: unboxed operands stay so
            return {}
        if self._reg_subscr(instr):  # a list or tuple subscript whose index is a raw int on the vstack
            return {}
        if self._reg_store_subscr(instr):  # ... and the list store
            return {}
        if self._reg_instr(instr):
            return {}
        self._materialize()
        held: set[int] = set()
        if self._fl_active() and instr.opinfo.name == 'RETURN_VALUE':
            self._fl_flush_on_return(len(self._vstack))
        elif self._fl_active() and not self._fl_passes(instr):
            # the op may run Python that looks at this frame (docs/48): every pending local written back first, and
            # those the code after relies on read back after it - it may rebind one through f_locals
            if self._fl_rereads(instr):
                held = self._fl_known & self._fl_need[instr.offset]  # (those read raw before the next such op)
            self._fl_flush_main(len(self._vstack))
            self._fl_flushed = True  # (here, on the block's one path: not where a flush is itself conditional)
        env = self._instr(instr)
        # the eager op left the operand stack in localsplus; the vstack is all-materialized at the new depth.
        oi = instr.opinfo
        depth_after = instr.stack_depth - oi.pops(instr.oparg) + oi.pushes(instr.oparg)
        self._vstack = [None] * depth_after
        if held:
            self._fl_dirty = held
            self._fl_clean = set(held)  # (read back from the frame: nothing of theirs is pending)
            nxt = self._fl_next_instr[instr.offset]
            reloaded = self._new_cont()
            bail = self._new_cont()
            self._fl_reload(bail)
            self._b.jmp(reloaded)
            self._b.block(bail)  # (no longer a float: the interpreter goes on from the next instruction)
            self._emit_deopt_to_ceval(nxt)
            self._b.block(reloaded)
        return env

    def _materialize(self) -> None:
        # Flush every register-resident operand to its canonical localsplus slot so the collector (and exception
        # unwinding, and any eager op) sees the live stackrefs in memory. Boxed temps store directly. Unboxed ints must
        # be *reboxed* (an allocating, GC-triggering leaf), which is the one delicate case: while reboxing slot i, a GC
        # could scan the operand stack, and the not-yet-reboxed unboxed slots hold garbage. So first make every slot
        # GC-valid - boxed temps stored, unboxed slots seeded with a NULL stackref - sync the stackpointer, then only
        # rebox each unboxed value over its NULL. A no-op when the vstack is already all-None.
        if not any(isinstance(e, _Unboxed) for e in self._vstack):
            for i, entry in enumerate(self._vstack):
                if entry is not None and not isinstance(entry, _Unboxed):  # 2nd test always true (guarded above)
                    self._b.store(entry, self._slot_addr(self._nlp + i), ty=Ty.L)
                    self._vstack[i] = None
            return

        for i, entry in enumerate(self._vstack):
            if isinstance(entry, _Unboxed):
                self._b.store(self._b.sr_null(), self._slot_addr(self._nlp + i), ty=Ty.L)  # GC-safe placeholder

            elif entry is not None:
                self._b.store(entry, self._slot_addr(self._nlp + i), ty=Ty.L)

        self._sync_sp(len(self._vstack))  # every operand slot now holds a valid stackref (boxed or NULL)

        for i, entry in enumerate(self._vstack):
            if isinstance(entry, _Unboxed):
                self._b.store(self._rebox(entry.val, entry.is_float), self._slot_addr(self._nlp + i), ty=Ty.L)

        for i in range(len(self._vstack)):
            self._vstack[i] = None

    def _reg_instr(self, instr: DecodedInstr) -> bool:
        # Handle a whitelisted op directly on the vstack, deferring its localsplus traffic. Returns False for anything
        # not whitelisted (the caller then materializes + eager-lowers). Every op here is may_error==False and touches
        # no oparg-deep window, so its semantics are a short, exact transcription of its recipe.
        name = instr.opinfo.name

        if name in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
            if self._fl_deferred(instr.oparg):
                # its home holds the value (docs/48): its double - or, where that would only be boxed onto the stack
                # again, the frame's box
                if (instr.offset, 0) not in self._fl_frame_loads:
                    self._vstack.append(self._fl_load(instr.oparg))
                    return True
                self._fl_settle(instr.oparg)
            if self._carried(instr.oparg):
                # a carried local lives unboxed in scratch: push its raw value directly (no localsplus load, no shim, no
                # guard - the scratch only ever holds a compact int / double we put there).
                self._vstack.append(self._load_carried(instr.oparg))
                return True

            # push a dup (owned) / borrow of the local, kept in a temp - the intermediate stack slot is never written.
            ref = self._b.load(self._slot_addr(instr.oparg), ty=Ty.L)
            self._vstack.append(self._b.sr_dup(ref) if name == 'LOAD_FAST' else self._b.sr_borrow(ref))
            return True

        if name in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
            slots = (instr.oparg >> 4, instr.oparg & 0xF)
            if any(self._carried(s) or self._fl_deferred(s) for s in slots) or self._fl_active():
                # a fused pair-load: push each half - carried from scratch (unboxed), held its double (or the frame's
                # box, as for a single load), the rest a dup/borrow as usual. (Outside a carried region with no float
                # locals -> return False, the proven eager path.)
                dup = name == 'LOAD_FAST_LOAD_FAST'
                for half, slot in enumerate(slots):
                    if self._carried(slot):
                        self._vstack.append(self._load_carried(slot))
                        continue
                    if self._fl_deferred(slot):
                        if (instr.offset, half) not in self._fl_frame_loads:
                            self._vstack.append(self._fl_load(slot))
                            continue
                        self._fl_settle(slot)
                    ref = self._b.load(self._slot_addr(slot), ty=Ty.L)
                    self._vstack.append(self._b.sr_dup(ref) if dup else self._b.sr_borrow(ref))
                return True
            return False

        if name == 'LOAD_SMALL_INT' and self._fl_active() and instr.offset in self._fl_const_feeds:
            # the value for an int local kept as a machine int (docs/58): `count = 0`
            self._vstack.append(_Unboxed(Const(instr.oparg)))
            return True

        if name == 'LOAD_SMALL_INT':
            # push the (immortal, cached) small int as a boxed temp, without materializing - so a following const fast
            # path (i + 1) does not force a rebox of an unboxed operand already on the vstack.
            self._vstack.append(self._b.sr_immortal(_OBJ.small_int_addr(instr.oparg)))
            return True

        if name == 'LOAD_CONST' and self._consts is not None and self._fl_active() and (
                instr.offset in self._fl_const_feeds):
            const = self._consts[instr.oparg]
            if type(const) is int:
                # a compact int constant for an int local kept as a machine int (docs/58)
                self._vstack.append(_Unboxed(Const(const)))
                return True
            # a float constant for a float local kept as a double (docs/48): its value, read from the constant (a 0.0
            # immediate would need a data section)
            fval = Const(id(const) + _FLOAT['fval_offset'])
            self._vstack.append(_Unboxed(self._b.load(fval, ty=Ty.D), is_float=True))
            return True

        if name == 'LOAD_CONST' and self._consts is not None:
            # co_consts[oparg], pinned by the code object: a constant tagged stackref (docs/39)
            self._vstack.append(self._pinned_const(self._consts[instr.oparg]))
            return True

        if name == 'LOAD_CONST':
            # push co_consts[oparg] as a fresh owned stackref (paal_frame_const borrows, paal_sr_new increfs) without
            # materializing - so a following float/mixed fast path (x * 2.0) does not rebox an unboxed operand.
            obj = check.not_none(self._b.call(
                self._fnptr(self._h['paal_frame_const']), [(Ty.L, self._frame), (Ty.W, Const(instr.oparg))], ty=Ty.L))
            self._vstack.append(self._b.sr_new(obj))
            return True

        if name == 'STORE_FAST' and self._carried(instr.oparg):
            # a carried local: the top is a forwarded unboxed int/double (guaranteed by the analysis); write its raw
            # value to scratch. No rebox, no localsplus write, no xclose - the per-iteration round-trip we came to kill.
            top = self._vstack.pop()
            if not isinstance(top, _Unboxed):  # analysis invariant; fail closed (abort this compile, keep baseline)
                raise UnsupportedError('loop_carry', f'carried STORE_FAST at {instr.offset} lacks an unboxed top')
            self._b.store(top.val, self._carried_scratch[instr.oparg], ty=Ty.D if top.is_float else Ty.L)
            return True

        if name == 'STORE_FAST' and self._fl_active() and instr.offset in self._fl_kept:
            # a float local kept as a double (docs/48), an int local as a compact machine int (docs/58): the value to
            # its home, its pending bit set; the frame slot keeps its stale box until something could look. The homes
            # analysis counted on it: anything else on top would leave the code after relying on a home never
            # written, or written as the other kind - fail closed.
            top = self._vstack.pop()
            as_int = self._fl_is_int(instr.oparg)
            if not (isinstance(top, _Unboxed) and top.is_float != as_int):
                raise UnsupportedError(
                    'float_locals', f'STORE_FAST at {instr.offset} has no {"int" if as_int else "double"} on top')
            self._b.store(top.val, self._fl_home(instr.oparg), ty=Ty.L if as_int else Ty.D)
            self._fl_mark(instr.oparg, pending=True)
            self._fl_dirty.add(instr.oparg)
            self._fl_known.add(instr.oparg)
            self._fl_stored.add(instr.oparg)
            self._fl_clean.discard(instr.oparg)
            return True
        # (any other store of a candidate is the ordinary store below, its bit cleared)

        if name == 'STORE_FAST':
            # move the top into the local, closing the old local value. The old-value XCLOSE can run __del__ (a
            # safepoint), so materialize the rest of the stack and sync the stackpointer first. An unboxed top is
            # reboxed (after the rest is GC-valid) - the local must hold a real int object.
            top = self._vstack.pop()
            self._materialize()  # the rest -> localsplus (reboxing any unboxed); sets stackpointer when unboxed present
            self._sync_sp(len(self._vstack))
            val = self._rebox(top.val, top.is_float) if isinstance(top, _Unboxed) else (
                top if top is not None else self._b.load(self._slot_addr(self._nlp + len(self._vstack)), ty=Ty.L))
            old = self._b.load(self._slot_addr(instr.oparg), ty=Ty.L)
            self._b.store(val, self._slot_addr(instr.oparg), ty=Ty.L)
            if self._fl_active() and instr.oparg in check.not_none(self._fl).locals:
                self._fl_mark(instr.oparg, pending=False)  # the frame holds the value now
                self._fl_dirty.discard(instr.oparg)
                self._fl_clean.discard(instr.oparg)
                if instr.offset in self._fl_boxed_feeds:
                    self._fl_known.add(instr.oparg)  # (a raw value of its kind, boxed here: _fl_boxed)
                else:
                    self._fl_known.discard(instr.oparg)  # (whatever it is: its kind is no longer known)
                self._fl_stored.discard(instr.oparg)
            self._b.sr_xclose(old)
            return True

        if name == 'POP_TOP':
            top = self._vstack.pop()
            if isinstance(top, _Unboxed):
                return True  # a raw int - nothing to close, no safepoint
            # close the top. CLOSE can run __del__ (a safepoint), so materialize the rest + sync first.
            val = top if top is not None else self._b.load(self._slot_addr(self._nlp + len(self._vstack)), ty=Ty.L)
            self._materialize()
            self._sync_sp(len(self._vstack))
            self._b.sr_close(val)
            return True

        return False

    def _rebox(self, val: Value, is_float: bool = False) -> Value:
        # rebox a raw machine number into an owned stackref: a Py_ssize_t via PyLong_FromSsize_t, or a double via
        # PyFloat_FromDouble (an allocating leaf; OOM -> frame exit). The caller must have made the rest of the operand
        # stack GC-valid + synced the stackpointer first.
        sym = 'PyFloat_FromDouble' if is_float else 'PyLong_FromSsize_t'
        boxed_o = check.not_none(self._b.call(
            self._fnptr(self._h[sym]), [(Ty.D if is_float else Ty.L, val)], ty=Ty.L))
        ok = self._new_cont()
        if self._inline_ctx is not None:
            # inside an inlined body an OOM must release the scratch refs and re-run the call in ceval - the frame
            # exit knows nothing of the scratch. The materialize discipline has every scratch operand slot valid
            # (boxed, or NULL-seeded) before any rebox runs, so the deopt's xcloses are safe.
            err = self._new_cont(cold=True)
            self._inline_deopts.append((err, len(self._vstack)))
        else:
            err = _ERROR_LABEL
        self._b.jnz_nonnull(boxed_o, ok, err)
        self._b.block(ok)
        return self._b.sr_steal(boxed_o)

    def _reg_specialized_binop(self, instr: DecodedInstr) -> bool:
        # The trace optimizer's core: a specialized int add/sub/mul whose operands and result stay UNBOXED in registers.
        # Reads its two top vstack operands (an _Unboxed one is used directly - known int, no guard; a boxed one is
        # guarded int+compact and unboxed, deopting on a miss), does one machine op, and - if the result stays compact
        # (|result| < 2**30, so no growth toward Py_ssize_t overflow) - pushes the result UNBOXED, deferring the rebox.
        # No rebox, no safepoint, no per-op shim traffic. Returns False (not handled) for anything else.
        spec = self._specialize.get(instr.offset)
        if len(self._vstack) < 2:
            return False
        if spec is not None and (spec.startswith(('float:', 'floatmix:'))):
            return self._reg_forward_float(instr, spec)
        if spec not in ('int:add', 'int:sub', 'int:mul'):
            return False
        const = self._const_rhs.get(instr.offset)  # a folded small-int right operand (LOAD_SMALL_INT oparg, 0..255)

        pre = list(self._vstack)  # the un-consumed operand stack, for the deopt materialize
        generic = self._new_cont(cold=True)
        after = self._new_cont()
        depth = len(self._vstack)
        vl, close_l = self._unbox_vstack_operand(self._vstack[depth - 2], depth - 2, generic)
        if const is not None:
            # right is a known compact int baked into the code: no type/compact guard, no unbox - just its value; its
            # boxed slot still needs closing (a folded immortal small-int close is a no-op, kept for uniformity).
            vr: Value = Const(const)
            close_r = self._operand_close_ref(self._vstack[depth - 1], depth - 1)
        else:
            vr, close_r = self._unbox_vstack_operand(self._vstack[depth - 1], depth - 1, generic)
        # both operands are < 2**30 (compact-guarded / forwarded), so add·sub give < 2**31 and mul gives < 2**60 - all
        # inside a 63-bit Py_ssize_t, no machine overflow before the compact bound below decides forward-vs-deopt.
        op = {'int:add': self._b.add, 'int:sub': self._b.sub, 'int:mul': self._b.mul}[spec]
        result = op(vl, vr, ty=Ty.L)

        # compact bound (|result| < 2**30), checked BEFORE consuming the operands so the deopt re-runs the op cleanly.
        lim = _LONG['compact_value_limit']
        hi = self._new_cont()
        fast = self._new_cont()
        self._b.jnz(self._b.cmp('csltl', result, lim, ty=Ty.W), hi, generic)
        self._b.block(hi)
        self._b.jnz(self._b.cmp('csgtl', result, -lim, ty=Ty.W), fast, generic)

        self._b.block(fast)
        for close in (close_l, close_r):  # consumed int operands -> close (an int close is never a safepoint)
            if close is not None:
                self._b.sr_close(close)
        self._vstack.pop()
        self._vstack.pop()
        self._vstack.append(_Unboxed(result))
        post = self._vstack
        self._b.jmp(after)

        self._b.block(generic)  # deopt: operands un-consumed; materialize the pre-op stack + bail to ceval
        self._vstack = pre
        self._materialize()
        if self._inline_ctx is not None:
            # inside an inlined body: the scratch operand slots [0..depth) are now valid, so the standard inline deopt
            # (release scratch + arg dups, re-run the whole CALL in ceval) is the bail-out, not a plain deopt-at-instr
            # (the callee has no frame of its own to resume).
            self._b.jmp(self._error_dest(instr, len(pre)))
        else:
            if self._cur_region:
                self._flush_carried(len(pre))  # rebox carried locals -> localsplus so ceval resumes fully boxed
            else:
                self._sync_sp(len(pre))  # ceval resumes from this depth (materialize's fast path does not sync the sp)
                self._fl_flush_side()
            self._set_instr_ptr(instr)
            self._b.ret(_DEOPT_SENTINEL)

        self._vstack = post
        self._b.block(after)
        return True

    def _reg_forward_float(self, instr: DecodedInstr, spec: str) -> bool:
        # Forward a specialized float add/sub/mul unboxed as an IEEE double, and its mixed `int OP float` form. Each
        # operand becomes a double: an _Unboxed float used directly; a boxed float guarded type==float and read from
        # ob_fval; the mixed op's integer operand guarded int+compact, unboxed, sltof-coerced (its `L`/`R` side from the
        # spec, preserving operand order for sub). One machine fadd/fsub/fmul, then push _Unboxed(is_float=True).
        # Unlike the int path there is NO range guard - a double never grows to a bignum (inf/nan are valid floats). A
        # boxed operand's close is not a safepoint (int/float have no __del__, not GC-tracked). A type-guard miss
        # materializes the pre-op stack, (in a region) flushes carried, deopts to ceval.
        parts = spec.split(':')
        op_name = parts[1]
        int_side = parts[2] if len(parts) > 2 else ''  # 'L' / 'R' for floatmix; '' for pure float
        pre = list(self._vstack)
        generic = self._new_cont(cold=True)
        after = self._new_cont()
        depth = len(self._vstack)
        vl, close_l = self._unbox_vstack_double(self._vstack[depth - 2], depth - 2, generic, int_side == 'L')
        vr, close_r = self._unbox_vstack_double(self._vstack[depth - 1], depth - 1, generic, int_side == 'R')
        result = self._float_binop(op_name, vl, vr, generic)

        for close in (close_l, close_r):
            if close is not None:
                self._b.sr_close(close)
        self._vstack.pop()
        self._vstack.pop()
        self._vstack.append(_Unboxed(result, is_float=True))
        post = self._vstack
        self._b.jmp(after)

        self._b.block(generic)
        self._vstack = pre
        self._materialize()
        if self._inline_ctx is not None:
            self._b.jmp(self._error_dest(instr, len(pre)))  # inlined body: the standard inline deopt (see the int arm)
        else:
            if self._cur_region:
                self._flush_carried(len(pre))
            else:
                self._sync_sp(len(pre))
                self._fl_flush_side()
            self._set_instr_ptr(instr)
            self._b.ret(_DEOPT_SENTINEL)

        self._vstack = post
        self._b.block(after)
        return True

    def _unbox_vstack_double(self, entry: _VEntry, pos: int, generic: str, is_int: bool) -> tuple[Value, Value | None]:
        # Return (raw double, boxed-ref-to-close-or-None) for an operand of a float op. `is_int` (a mixed op's integer
        # operand): unbox as a compact int and sltof-coerce it to a double. Else unbox as a float: an _Unboxed entry is
        # already a double (a float:* site is monomorphic-float, its forwarded operands are floats); a boxed entry is
        # borrowed, guarded exactly float (deopting on a miss), and its ob_fval loaded.
        if is_int:
            val, close = self._unbox_vstack_operand(entry, pos, generic)  # compact int (+ its int/compact guards)
            return self._b.sltof(val), close
        if isinstance(entry, _Unboxed):
            if not entry.is_float:  # (a raw int where the site's feedback says float: nothing to compile on)
                raise UnsupportedError('unboxed_kind', 'a raw int reached a float operand')
            return entry.val, None
        ref = entry if entry is not None else self._b.load(self._slot_addr(self._nlp + pos), ty=Ty.L)
        obj = self._borrow_obj(ref)
        ok = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', self._py_type(obj), _PY_FLOAT_ADDR, ty=Ty.W), ok, generic)
        self._b.block(ok)
        return self._b.load(self._b.add(obj, _FLOAT['fval_offset']), ty=Ty.D), ref

    def _reg_specialized_compare(self, instr: DecodedInstr) -> bool:
        # A vstack-aware int COMPARE_OP, for carried loops: reads its two top vstack operands (a carried counter is an
        # _Unboxed entry used directly - no rebox; the other guarded int+compact and unboxed), does one machine compare,
        # and pushes the boxed Py_True/False. This keeps a carried loop's `i < n` test from materializing (reboxing) the
        # counter every iteration. In the loop region - and anywhere an operand is already raw on the vstack (a held
        # int local, a forwarded result; docs/58), which the localsplus path would box only to unbox again; elsewhere
        # that proven path (_lower_specialized_compare) runs, whose miss is the generic compare, not a deopt. A guard
        # miss materializes + flushes carried (or writes back the deferred locals) + deopts to ceval.
        spec = self._specialize.get(instr.offset)
        if spec is None or not spec.startswith('cmp:') or len(self._vstack) < 2:
            return False
        if not self._cur_region and (self._inline_ctx is not None or not any(
                isinstance(e, _Unboxed) and not e.is_float for e in self._vstack[-2:])):
            return False
        mnem = spec.split(':', 1)[1]
        const = self._const_rhs.get(instr.offset)

        pre = list(self._vstack)
        generic = self._new_cont(cold=True)
        after = self._new_cont()
        depth = len(self._vstack)
        vl, close_l = self._unbox_vstack_operand(self._vstack[depth - 2], depth - 2, generic)
        if const is not None:
            vr: Value = Const(const)
            close_r = self._operand_close_ref(self._vstack[depth - 1], depth - 1)
        else:
            vr, close_r = self._unbox_vstack_operand(self._vstack[depth - 1], depth - 1, generic)
        flag = self._b.cmp(mnem, vl, vr, ty=Ty.W)

        for close in (close_l, close_r):  # consumed int operands -> close (an int close is never a safepoint)
            if close is not None:
                self._b.sr_close(close)
        self._vstack.pop()
        self._vstack.pop()
        self._vstack.append(self._materialize_bool(flag, invert_bit=0))  # boxed Py_True/False, immortal (no safepoint)
        post = self._vstack
        self._b.jmp(after)

        self._b.block(generic)  # deopt: operands un-consumed; materialize + flush carried + bail to ceval
        self._vstack = pre
        self._materialize()
        if self._cur_region:
            self._flush_carried(len(pre))
        else:
            self._sync_sp(len(pre))  # ceval resumes from this depth
            self._fl_flush_side()
        self._set_instr_ptr(instr)
        self._b.ret(_DEOPT_SENTINEL)

        self._vstack = post
        self._b.block(after)
        return True

    def _reg_float_compare(self, instr: DecodedInstr) -> bool:
        # CPython's COMPARE_OP_FLOAT (docs/48), on the vstack: each operand a double - an _Unboxed float as is, a boxed
        # float guarded and read, a mixed compare's compact int coerced - one IEEE compare, the immortal bool pushed. A
        # guard miss materializes the pre-op stack and deopts, as the float arithmetic does.
        spec = self._specialize.get(instr.offset)
        if spec is None or not spec.startswith('fcmp:') or len(self._vstack) < 2:
            return False
        parts = spec.split(':')
        mnem = parts[1]
        int_side = parts[2] if len(parts) > 2 else ''
        pre = list(self._vstack)
        generic = self._new_cont(cold=True)
        after = self._new_cont()
        depth = len(self._vstack)
        vl, close_l = self._unbox_vstack_double(self._vstack[depth - 2], depth - 2, generic, int_side == 'L')
        vr, close_r = self._unbox_vstack_double(self._vstack[depth - 1], depth - 1, generic, int_side == 'R')
        flag = self._b.cmp(mnem, vl, vr, ty=Ty.W)
        for close in (close_l, close_r):  # (an int or float close is never a safepoint)
            if close is not None:
                self._b.sr_close(close)
        self._vstack.pop()
        self._vstack.pop()
        self._vstack.append(self._materialize_bool(flag, invert_bit=0))
        post = self._vstack
        self._b.jmp(after)

        self._b.block(generic)
        self._vstack = pre
        self._materialize()
        if self._inline_ctx is not None:
            self._b.jmp(self._error_dest(instr, len(pre)))  # inlined body: the standard inline deopt
        else:
            if self._cur_region:
                self._flush_carried(len(pre))
            else:
                self._sync_sp(len(pre))
                self._fl_flush_side()
            self._set_instr_ptr(instr)
            self._b.ret(_DEOPT_SENTINEL)

        self._vstack = post
        self._b.block(after)
        return True

    def _operand_close_ref(self, entry: _VEntry, pos: int) -> Value | None:
        # The boxed stackref to close for a consumed operand we did NOT unbox (a folded const's right slot): its temp if
        # register-resident, else a load from its localsplus slot. None for an _Unboxed entry (a raw int, nothing to
        # close) - which a folded const's right operand never is (it is a directly-preceding LOAD_SMALL_INT).
        if isinstance(entry, _Unboxed):
            return None
        return entry if entry is not None else self._b.load(self._slot_addr(self._nlp + pos), ty=Ty.L)

    def _unbox_vstack_operand(self, entry: _VEntry, pos: int, generic: str) -> tuple[Value, Value | None]:
        # Return (raw Py_ssize_t value, boxed-ref-to-close-or-None) for a vstack operand. An _Unboxed entry is already a
        # raw int (nothing to close). A boxed entry is borrowed, guarded exactly int + compact (deopting to `generic` on
        # a miss), and unboxed; its boxed ref is returned so the caller closes it on the success path.
        if isinstance(entry, _Unboxed):
            if entry.is_float:  # (a raw double where the site's feedback says int: nothing to compile on)
                raise UnsupportedError('unboxed_kind', 'a raw double reached an int operand')
            return entry.val, None
        ref = entry if entry is not None else self._b.load(self._slot_addr(self._nlp + pos), ty=Ty.L)
        obj = self._borrow_obj(ref)
        tp = self._py_type(obj)
        ok1 = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', tp, _PY_INT_ADDR, ty=Ty.W), ok1, generic)
        self._b.block(ok1)
        tag = self._b.load(self._b.add(obj, _LONG['tag_offset']), ty=Ty.L)
        ok2 = self._new_cont()
        self._b.jnz(self._b.cmp('cultl', tag, _LONG['both_compact_limit'], ty=Ty.W), ok2, generic)
        self._b.block(ok2)
        return self._compact_value(obj, tag), ref

    # loop-carried unboxing (docs/26)

    def _carried(self, local: int) -> bool:
        # is `local` a carried local, and are we currently lowering a block inside the loop region? Only then does it
        # live unboxed in scratch; outside the region (preheader, exit, any non-loop code) it is boxed in localsplus.
        return self._cur_region and local in self._carried_scratch

    def _carried_is_float(self, local: int) -> bool:
        return self._loop is not None and local in self._loop.float_locals

    def _load_carried(self, local: int) -> _Unboxed:
        # read a carried local's raw home: a double (float) or a Py_ssize_t (int local), as a fresh _Unboxed entry.
        fl = self._carried_is_float(local)
        return _Unboxed(self._b.load(self._carried_scratch[local], ty=Ty.D if fl else Ty.L), is_float=fl)

    def _header_instr(self) -> DecodedInstr:
        header = check.not_none(self._loop).header
        return next(b.instrs[0] for b in self._decoded.blocks if b.label == header)

    def _emit_preheader_unbox(self) -> None:
        # On the single edge into the loop, unbox each carried local from its boxed localsplus value into scratch. Guard
        # int+compact (or float); a miss deopts to ceval at the header - localsplus still holds the correct boxed frame
        # (we only read it), so ceval resumes the loop cleanly. Pure reads (borrow + type + tag/fval), no safepoint.
        header_instr = self._header_instr()
        bail = self._new_cont()
        self._unbox_carried(bail)
        done = self._new_cont()
        self._b.jmp(done)
        self._b.block(bail)  # a guard miss: localsplus is the correct boxed frame, resume the loop in ceval
        self._emit_deopt_to_ceval(header_instr)
        self._b.block(done)

    def _unbox_carried(self, bail: str, *, check_null: bool = False) -> None:
        # each carried local from its boxed localsplus slot into scratch, guarded (int+compact, or float); a miss jumps
        # to `bail`. `check_null`: after arbitrary Python ran (a spilled call, docs/44), a slot is guarded non-NULL too.
        loop = check.not_none(self._loop)
        for local in sorted(loop.carried):
            ref = self._b.load(self._slot_addr(local), ty=Ty.L)
            if check_null:
                bound = self._new_cont()
                self._b.jnz(self._b.sr_is_null(ref), bail, bound)
                self._b.block(bound)
            obj = self._borrow_obj(ref)
            if self._carried_is_float(local):
                ok = self._new_cont()
                self._b.jnz(self._b.cmp('ceql', self._py_type(obj), _PY_FLOAT_ADDR, ty=Ty.W), ok, bail)
                self._b.block(ok)
                self._b.store(self._b.load(self._b.add(obj, _FLOAT['fval_offset']), ty=Ty.D),
                              self._carried_scratch[local], ty=Ty.D)
                continue
            ok1 = self._new_cont()
            self._b.jnz(self._b.cmp('ceql', self._py_type(obj), _PY_INT_ADDR, ty=Ty.W), ok1, bail)
            self._b.block(ok1)
            tag = self._b.load(self._b.add(obj, _LONG['tag_offset']), ty=Ty.L)
            ok2 = self._new_cont()
            self._b.jnz(self._b.cmp('cultl', tag, _LONG['both_compact_limit'], ty=Ty.W), ok2, bail)
            self._b.block(ok2)
            self._b.store(self._compact_value(obj, tag), self._carried_scratch[local], ty=Ty.L)

    def _flush_carried(self, depth: int) -> None:
        # Rebox each carried local from its raw scratch value back into its boxed localsplus slot (closing the old box),
        # so the frame is boxed + GC-valid on leaving the loop region (normal exit or a deopt). Rebox is an allocating
        # safepoint, so the caller must have materialized the operand stack; we sync the stackpointer to `depth` first.
        # A rebox OOM routes to the frame-exit teardown, where every localsplus slot still holds a valid box (the slot
        # being reboxed keeps its old box until the store; already-flushed slots hold the new one) - GC-safe.
        # Deferred float locals go with them (docs/48).
        if not self._carried_scratch and self._fl is None:
            return
        self._sync_sp(depth)
        for local in sorted(self._carried_scratch):
            fl = self._carried_is_float(local)
            boxed = self._rebox(self._b.load(self._carried_scratch[local], ty=Ty.D if fl else Ty.L), fl)
            old = self._b.load(self._slot_addr(local), ty=Ty.L)
            self._b.store(boxed, self._slot_addr(local), ty=Ty.L)
            self._b.sr_xclose(old)
        self._fl_flush_side()

    # deferred float locals (docs/48)

    def _fl_active(self) -> bool:
        # lowering the function's own code with a plan (an inlined body's locals are its callee's)
        return self._fl is not None and self._inline_ctx is None

    def _fl_deferred(self, local: int) -> bool:
        # stored deferred earlier in this block: its home holds the value, the frame slot a stale box
        return self._fl_active() and local in self._fl_dirty

    def _fl_touches(self, instr: DecodedInstr) -> bool:
        return self._fl is not None and any(s in self._fl.locals for s in touched(instr))

    def _fl_passes(self, instr: DecodedInstr) -> bool:
        name = instr.opinfo.name
        if name in _FL_PASS_OPS:
            return True
        spec = self._specialize.get(instr.offset) or ''
        if name == 'BINARY_OP':
            # (the specialized arithmetic never leaves the vstack: its miss deopts, _reg_specialized_binop)
            return spec.startswith(('sub:', 'int:', 'float:', 'floatmix:'))
        if name == 'COMPARE_OP':
            return spec.startswith(('cmp:', 'fcmp:'))
        if name == 'TO_BOOL':
            return spec.startswith('tobool:')
        return name == 'STORE_SUBSCR' and spec == 'store:list_int'

    def _fl_home(self, local: int) -> Temp:
        return self._b.add(self._fl_area, local * 8)

    def _fl_is_int(self, local: int) -> bool:
        # the local's home holds a compact machine int, not a double (docs/58)
        return self._fl is not None and local in self._fl.ints

    def _fl_load(self, local: int) -> _Unboxed:
        # a held local's value from its home, as its kind
        if self._fl_is_int(local):
            return _Unboxed(self._b.load(self._fl_home(local), ty=Ty.L))
        return _Unboxed(self._b.load(self._fl_home(local), ty=Ty.D), is_float=True)

    def _fl_mark(self, local: int, *, pending: bool) -> None:
        # set or clear the local's bit in the pending word
        word = self._b.load(self._fl_pending, ty=Ty.L)
        bit = ((1 << local) + 2 ** 63) % 2 ** 64 - 2 ** 63  # (as a signed 64-bit immediate: local 63 is the sign)
        word = self._b.or_(word, bit) if pending else self._b.and_(word, ~bit)
        self._b.store(word, self._fl_pending, ty=Ty.L)

    def _fl_spill(self, local: int) -> None:
        # a local known pending: box its double (or int) into the frame slot, close the stale box after the store, clear
        # its bit. An allocating leaf: the caller has made the operand stack GC-valid and synced the stackpointer.
        held = self._fl_load(local)
        boxed = self._rebox(held.val, held.is_float)
        slot = self._b.add(self._fl_lp, local * 8)
        old = self._b.load(slot, ty=Ty.L)
        self._b.store(boxed, slot, ty=Ty.L)
        self._fl_mark(local, pending=False)
        self._b.sr_xclose(old)

    def _fl_spill_pending(self) -> None:
        # every local whose bit is set, written back in one call (paal_spill_locals, keeping any pending exception) -
        # each as its kind, by the mask of the int ones
        spill = self._new_cont()
        done = self._new_cont()
        # (all 64 bits: a `jnz` on the word itself tests its low half, and would pass over locals 32-63 - docs/58)
        self._b.jnz(self._b.cmp('cnel', self._b.load(self._fl_pending, ty=Ty.L), 0, ty=Ty.W), spill, done)
        self._b.block(spill)
        ints = sum(1 << local for local in check.not_none(self._fl).ints)
        # (It is handed localsplus and writes the locals' slots, never an operand's; and what the op after this is about
        # to reload is the same on both ways into `done`. Both said to the slot forwarding, which would otherwise forget
        # every operand at each write-back - cpy.passes.forward_frame_slots.)
        helper = self._fnptr(self._h['paal_spill_locals'])
        self._b.fn.meta.setdefault('writes_locals_only', set()).add(helper)
        self._b.fn.meta.setdefault('forward_joins', set()).add(done)
        self._b.call(
            helper,
            [(Ty.L, self._tstate), (Ty.L, self._fl_lp), (Ty.L, self._fl_area), (Ty.L, self._fl_pending),
             (Ty.L, Const((ints + 2 ** 63) % 2 ** 64 - 2 ** 63))],
            ty=None,
        )
        self._b.jmp(done)
        self._b.block(done)

    def _fl_flush_main(self, depth: int) -> None:
        # before an op that may run Python looking at this frame: every pending local written back, the frame up to date
        # on every path from here (the operand stack is materialized; `depth` its height). The Python may rebind a local
        # through f_locals, so no home is relied on after it.
        self._sync_sp(depth)
        for local in sorted(self._fl_stored):
            self._fl_spill(local)
        # a local held from an earlier block - a loop's counter, stored at the end of the last iteration - is tested and
        # written back here (docs/58): the one call that writes back whatever is pending is for the rest, and at every
        # such op of a loop it was a tenth of fannkuch's instructions. One read back after the last such op of this
        # block and not stored since has nothing pending (`_fl_clean`): no test - nbody's six stores into its bodies'
        # lists each tested five locals just read back, 2% of its instructions.
        tested = sorted(self._fl_dirty - self._fl_stored - self._fl_clean)
        if self._fl_flushed:
            # the block's second such op: the first left nothing pending, and what was stored since is written
            # back above. No test, and no call - five unpacks in a row at the top of nbody's loop had one each.
            if tested:
                raise UnsupportedError('float_locals', 'a held local of unknown state after a flush in its block')
        elif tested:
            # (... and all of it behind one test of the word: with nothing pending - the common case in a loop of
            # float locals read back and not stored again - this is what the single call's own test was)
            some = self._new_cont()
            none = self._new_cont()
            self._b.jnz(self._b.cmp('cnel', self._b.load(self._fl_pending, ty=Ty.L), 0, ty=Ty.W), some, none)
            self._b.block(some)
            for local in tested:
                self._fl_spill_if_pending(local)
            self._fl_spill_pending()
            self._b.jmp(none)
            self._b.block(none)
            self._b.fn.meta.setdefault('forward_joins', set()).add(none)  # (as in _fl_spill_pending)
        else:
            self._fl_spill_pending()
        self._fl_dirty.clear()
        self._fl_stored.clear()
        self._fl_clean.clear()

    def _fl_spill_if_pending(self, local: int) -> None:
        # a local whose home holds its value, its frame slot maybe stale: written back if its bit is set
        bit = ((1 << local) + 2 ** 63) % 2 ** 64 - 2 ** 63
        spill = self._new_cont()
        done = self._new_cont()
        is_pending = self._b.and_(self._b.load(self._fl_pending, ty=Ty.L), bit)
        self._b.jnz(self._b.cmp('cnel', is_pending, 0, ty=Ty.W), spill, done)  # (all 64 bits: _fl_spill_pending)
        self._b.block(spill)
        self._fl_spill(local)
        self._b.jmp(done)
        self._b.block(done)
        self._b.fn.meta.setdefault('forward_joins', set()).add(done)  # (as in _fl_spill_pending)

    def _fl_reload(self, bail: str) -> None:
        # Python ran on a side path that rejoins the code - the back-edge's pending work, a generic __next__ - after
        # every pending local was written back. It may have rebound one through f_locals: each local the code after
        # relies on is read back into its home. Unbound, or no longer a float (a compact int, for an int local): `bail`.
        for local in sorted(self._fl_dirty):
            ref = self._b.load(self._b.add(self._fl_lp, local * 8), ty=Ty.L)
            bound = self._new_cont()
            self._b.jnz(self._b.sr_is_null(ref), bail, bound)
            self._b.block(bound)
            obj = self._borrow_obj(ref)
            if self._fl_is_int(local):
                is_int = self._new_cont()
                self._b.jnz(self._b.cmp('ceql', self._py_type(obj), _PY_INT_ADDR, ty=Ty.W), is_int, bail)
                self._b.block(is_int)
                tag = self._b.load(self._b.add(obj, _LONG['tag_offset']), ty=Ty.L)
                compact = self._new_cont()
                self._b.jnz(self._b.cmp('cultl', tag, _LONG['both_compact_limit'], ty=Ty.W), compact, bail)
                self._b.block(compact)
                self._b.store(self._compact_value(obj, tag), self._fl_home(local), ty=Ty.L)
                continue
            ok = self._new_cont()
            self._b.jnz(self._b.cmp('ceql', self._py_type(obj), _PY_FLOAT_ADDR, ty=Ty.W), ok, bail)
            self._b.block(ok)
            self._b.store(self._b.load(self._b.add(obj, _FLOAT['fval_offset']), ty=Ty.D), self._fl_home(local), ty=Ty.D)

    def _fl_settle(self, local: int) -> None:
        # a held local read as its frame box: written back first if pending (the operand stack made GC-valid for the
        # allocation). Its home still holds the value.
        if local in self._fl_clean:
            return
        self._materialize()
        self._sync_sp(len(self._vstack))
        if local in self._fl_stored:
            self._fl_spill(local)
            self._fl_stored.discard(local)
        else:
            self._fl_spill_if_pending(local)
        self._fl_clean.add(local)

    def _fl_stays_double(self, block: Block, k: int, pos: int, local: int, *, assume_kept: bool = False) -> bool:
        # the value of held `local` that block.instrs[k] pushes at operand-stack position `pos`: does it reach an op
        # that takes it raw - for a double, a float op or compare; for an int (docs/58), an int op or compare, or the
        # int side of a mixed one; for either, a store keeping a local of its kind - with nothing before that
        # materializes the stack (which would box it)? The answer must be exact about the kind an op takes at that
        # operand: a raw value handed to an op expecting the other kind is refused there (the compile aborts).
        # Otherwise a guess for speed only: the frame's box is always a correct answer. `assume_kept` (the need
        # analysis, which runs before the kept stores are known): any store of a candidate counts as one.
        as_int = self._fl_is_int(local)
        plan = check.not_none(self._fl)

        def keeps(store: DecodedInstr) -> bool:
            return store.oparg in plan.locals if assume_kept else store.offset in self._fl_kept
        for instr in block.instrs[k + 1:]:
            name = instr.opinfo.name
            spec = self._specialize.get(instr.offset) or ''
            below = instr.stack_depth - instr.opinfo.pops(instr.oparg)
            if below <= pos:  # this op consumes it, as its operand number `pos - below`
                parts = spec.split(':')
                int_operand = {'L': 0, 'R': 1}.get(parts[2]) if len(parts) > 2 else None  # (a mixed op's int side)
                if name == 'STORE_FAST':
                    return not as_int and keeps(instr) and not self._fl_is_int(instr.oparg)  # (a float's copy)
                if name == 'BINARY_OP' and spec.startswith('floatmix:'):
                    return (pos - below == int_operand) == as_int
                if name == 'BINARY_OP' and spec.startswith('sub:'):
                    return as_int and pos - below == 1  # (the index of a list or tuple subscript, _reg_subscr)
                if name == 'BINARY_OP':
                    return spec in INT_FEEDS if as_int else spec.startswith('float:')
                if name == 'STORE_SUBSCR':
                    return as_int and spec == 'store:list_int' and pos - below == 2  # (_reg_store_subscr)
                if name == 'COMPARE_OP' and spec.startswith('fcmp:'):
                    return (pos - below == int_operand) == as_int
                if name == 'COMPARE_OP':
                    return as_int and spec.startswith('cmp:')
                return False
            in_registers = (
                name in (
                    'LOAD_FAST',
                    'LOAD_FAST_BORROW',
                    'LOAD_FAST_LOAD_FAST',
                    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
                    'LOAD_SMALL_INT',
                    'LOAD_CONST',
                ) or
                (name == 'BINARY_OP' and spec.startswith(('int:', 'float:', 'floatmix:'))) or
                (name == 'COMPARE_OP' and spec.startswith('fcmp:')) or
                (name == 'STORE_FAST' and keeps(instr))
            )
            if not in_registers:
                return False
        return False

    def _first_of(self, label: str) -> DecodedInstr:
        # the first instruction of the block a label names: where the interpreter goes on, entering it
        return next(b for b in self._decoded.blocks if b.label == label).instrs[0]

    def _fl_reload_or_exit(self, reload: bool, label: str) -> None:
        # _fl_reload on a path into block `label`; a miss resumes that block's first instruction in the interpreter
        if not reload:
            return
        reloaded = self._new_cont()
        bail = self._new_cont()
        self._fl_reload(bail)
        self._b.jmp(reloaded)
        self._b.block(bail)
        self._emit_deopt_to_ceval(self._first_of(label))
        self._b.block(reloaded)

    def _fl_plan(self) -> None:
        # The homes analysis (docs/48): which locals' homes hold their values at each block's entry - on every path in
        # (a must analysis, iterated to its fixpoint from "all" down) - and so which STORE_FASTs keep a local as a
        # double: one right after a float op, a float constant, or a read of a local whose home holds its value. An op
        # that may run Python ends every home's validity (it may rebind a local through f_locals); the back-edge's
        # pending work and FOR_ITER's generic __next__ re-read them instead (_fl_reload). The lowering follows the same
        # rules block by block, so its state at each point is this one.
        #
        # After an op that runs Python a local is read back into its home only if something reads it raw before the
        # next such op (docs/58) - `_fl_need`, a backward may-analysis. Re-reading every held local after every such
        # op, as this first did, is a guard and a load each: five int locals re-read after each slice of an inner
        # loop that used one of them cost more than keeping them saved. A local not read back stays *known* - its
        # home was valid and nothing but a kept store has written it since - which is what lets a later op like it
        # read it back (the guard only ever fails for a local rebound through f_locals). So the state is two must
        # sets: `held` (the home holds the value) inside `known`.
        plan = check.not_none(self._fl)
        blocks = self._decoded.blocks
        preds: dict[str, list[str]] = {b.label: [] for b in blocks}
        for b in blocks:
            for s in b.successors:
                preds.setdefault(s, []).append(b.label)

        # (Not around a back-edge: what a loop's exit reads is not worth a re-read in every iteration - it reads the
        # frame once, when it gets there - and what the next iteration reads costs the same guard either way. And
        # not into a block that does not hold the local at its entry, `held_at`: a raw read there is of the frame's
        # box whatever this one does.)
        offset_of = {b.label: b.offset for b in blocks}

        def find_need(held_at: dict[str, frozenset[int]] | None) -> None:
            need_in: dict[str, frozenset[int]] = {b.label: frozenset() for b in blocks}
            changed = True
            while changed:
                changed = False
                for b in reversed(blocks):
                    need: set[int] = set()
                    for s in b.successors:
                        if offset_of.get(s, b.offset + 1) > b.offset:
                            reads = need_in.get(s, frozenset())
                            need |= reads if held_at is None else reads & held_at.get(s, frozenset())
                    for k in range(len(b.instrs) - 1, -1, -1):
                        instr = b.instrs[k]
                        self._fl_need[instr.offset] = frozenset(need)
                        name = instr.opinfo.name
                        if name == 'STORE_FAST':
                            need.discard(instr.oparg)
                        elif name in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
                            if instr.oparg in plan.locals and self._fl_stays_double(
                                    b, k, instr.stack_depth, instr.oparg, assume_kept=True):
                                need.add(instr.oparg)
                        elif name in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
                            for half, slot in enumerate((instr.oparg >> 4, instr.oparg & 0xF)):
                                if slot in plan.locals and self._fl_stays_double(
                                        b, k, instr.stack_depth + half, slot, assume_kept=True):
                                    need.add(slot)
                        elif self._fl_runs_python(instr):
                            need.clear()
                    if need != need_in[b.label]:
                        need_in[b.label] = frozenset(need)
                        changed = True

        # ... and `_fl_boxed` (backward, must): at each point, the locals that every path writes back - an op that
        # runs Python - before it stores them again or returns. A store whose value is boxed for certain and read
        # raw by nothing first is better boxed where it is made: kept, it would be a home written, a bit set, tested
        # and cleared, and the same box one op later (fannkuch's `checksum` and `perm_count`: 3% of its instructions).
        top = frozenset(plan.locals)
        none: frozenset[int] = frozenset()
        boxed_in: dict[str, frozenset[int]] = {b.label: top for b in blocks}
        changed = True
        while changed:
            changed = False
            for b in reversed(blocks):
                succ = [boxed_in[s] for s in b.successors if s in boxed_in]
                boxed: set[int] = set(frozenset.intersection(*succ)) if succ else set()
                for instr in reversed(b.instrs):
                    self._fl_boxed[instr.offset] = frozenset(boxed)
                    name = instr.opinfo.name
                    if name == 'STORE_FAST':
                        boxed.discard(instr.oparg)
                    elif name == 'RETURN_VALUE':
                        boxed.clear()  # (the frame's locals die with it, unless something holds the frame)
                    elif instr.opinfo.control in ('raise', 'reraise') or self._fl_runs_python(instr):
                        boxed = set(top)
                if boxed != boxed_in[b.label]:
                    boxed_in[b.label] = frozenset(boxed)
                    changed = True

        def find_held() -> dict[str, tuple[frozenset[int], frozenset[int]]]:
            entry: dict[str, tuple[frozenset[int], frozenset[int]]] = {b.label: (top, top) for b in blocks}
            entry[self._decoded.entry_label] = (none, none)
            out: dict[str, tuple[frozenset[int], frozenset[int]] | None] = {}
            changed = True
            while changed:
                changed = False
                for b in blocks:
                    if b.label != self._decoded.entry_label:
                        ins = [o for o in (out.get(p, (top, top)) for p in preds[b.label]) if o is not None]
                        new = (
                            frozenset.intersection(*(o[0] for o in ins)) if ins else none,
                            frozenset.intersection(*(o[1] for o in ins)) if ins else none,
                        )
                        if new != entry[b.label]:
                            entry[b.label] = new
                            changed = True
                    o = self._fl_transfer(b, entry[b.label], None)
                    if o != out.get(b.label, (top, top)) or b.label not in out:
                        out[b.label] = o
                        changed = True
            return entry

        # The two depend on each other - what is read raw decides which stores are kept and what is read back, so
        # what each block holds; and a read counts only where its block holds the local - so: around, each round
        # with fewer reads and fewer homes than the last, until a round changes nothing. (Fannkuch's `flips = 0`
        # before its `while k:` was kept for the compare after the loop, which never held it: a home written, and
        # boxed with a call at the loop's entry, where an ordinary store of the constant is one instruction.) Any
        # round's pair is a consistent one - the homes are found from the reads the lowering will use - so the
        # bound on rounds costs precision only.
        held_at: dict[str, frozenset[int]] | None = None
        for _ in range(4):
            find_need(held_at)
            entry = find_held()
            now = {label: state[0] for label, state in entry.items()}
            if now == held_at:
                break
            held_at = now
        self._fl_entry = {label: state[0] for label, state in entry.items()}
        self._fl_entry_known = {label: state[1] for label, state in entry.items()}
        for b in blocks:
            self._fl_transfer(b, entry[b.label], self._fl_kept)
        # each held read: its double, or the frame's box (_fl_stays_double) - with the kept stores now all known
        ever: set[int] = set()
        for b in blocks:
            state = entry[b.label]
            for k, instr in enumerate(b.instrs):
                if instr.offset in self._deopt_at:
                    break
                h = state[0]
                ever |= h
                name = instr.opinfo.name
                if name in ('LOAD_FAST', 'LOAD_FAST_BORROW') and instr.oparg in h:
                    if not self._fl_stays_double(b, k, instr.stack_depth, instr.oparg):
                        self._fl_frame_loads.add((instr.offset, 0))
                elif name in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
                    for half, slot in enumerate((instr.oparg >> 4, instr.oparg & 0xF)):
                        if slot in h and not self._fl_stays_double(b, k, instr.stack_depth + half, slot):
                            self._fl_frame_loads.add((instr.offset, half))
                after = self._fl_step_held(b, k, state)
                if after is None:
                    break
                state = after
                ever |= state[0]
        # the locals that are held anywhere. None at all - every store boxed where it is made, nothing read back: a
        # small recursive function whose `d -= 1` goes straight into two calls - and the plan is dropped (docs/58):
        # its homes, its pending word and the test of it before every op would be all cost.
        self._fl_ever = frozenset(ever)
        if not ever:
            self._fl = None
            self._fl_entry = {}
            self._fl_entry_known = {}
            self._fl_kept = set()
            self._fl_const_feeds = set()
            self._fl_boxed_feeds = set()
            self._fl_frame_loads = set()

    def _fl_transfer(
            self,
            block: Block,
            state: tuple[frozenset[int], frozenset[int]],
            kept: set[int] | None,
    ) -> tuple[frozenset[int], frozenset[int]] | None:
        # one block's effect on the (held, known) sets (None: it never reaches a successor - it deopts or leaves);
        # `kept`, when given, collects the STORE_FASTs that keep their local raw and the constants feeding them
        st: tuple[frozenset[int], frozenset[int]] | None = state
        for k in range(len(block.instrs)):
            st = self._fl_step_held(block, k, check.not_none(st), kept)
            if st is None:
                return None
        return st

    def _fl_step_held(
            self,
            block: Block,
            k: int,
            state: tuple[frozenset[int], frozenset[int]],
            kept: set[int] | None = None,
    ) -> tuple[frozenset[int], frozenset[int]] | None:
        # one instruction's effect on the (held, known) sets (None: the block goes no further)
        plan = check.not_none(self._fl)
        instr = block.instrs[k]
        if instr.offset in self._deopt_at:
            return None
        h = set(state[0])
        known = set(state[1])
        name = instr.opinfo.name
        if name == 'STORE_FAST' and instr.oparg in plan.locals:
            prev = block.instrs[k - 1] if k > 0 else None
            feed = prev if prev is not None and self._fl_feeds(prev, h, instr.oparg) else None
            read_raw = instr.oparg in self._fl_need[instr.offset] or instr.oparg not in self._fl_boxed[instr.offset]
            if feed is not None and read_raw:
                h.add(instr.oparg)
                known.add(instr.oparg)
                if kept is not None:
                    kept.add(instr.offset)
                    if feed.opinfo.name in ('LOAD_CONST', 'LOAD_SMALL_INT'):
                        self._fl_const_feeds.add(feed.offset)
            elif feed is not None:
                # a value of the local's kind that is boxed for certain before anything reads it raw (_fl_boxed):
                # an ordinary store - of a box of that kind (this code's own, or the constant, or the copied
                # local's), so the local stays known: `total = 0` before a loop is read back after the GET_ITER
                h.discard(instr.oparg)
                known.add(instr.oparg)
                if kept is not None:
                    self._fl_boxed_feeds.add(instr.offset)
            else:
                h.discard(instr.oparg)
                known.discard(instr.oparg)
        elif name == 'RETURN_VALUE' or instr.opinfo.control in ('raise', 'reraise'):
            return None
        elif self._fl_runs_python(instr):
            # every pending local is written back before it; after it, those read raw before the next op like it are
            # read back (where the op goes on to a next instruction to resume at, should one have changed)
            h = (known & self._fl_need[instr.offset]) if self._fl_rereads(instr) else set()
        return frozenset(h), frozenset(known)

    def _fl_runs_python(self, instr: DecodedInstr) -> bool:
        # an op the deferred locals do not pass through: the lowering writes every pending one back before it
        return instr.opinfo.name != 'FOR_ITER' and not self._fl_passes(instr)

    def _fl_rereads(self, instr: DecodedInstr) -> bool:
        # an op that may run Python, after which the held locals are read back (_step): one that goes on to the next
        # instruction, its result on the stack - a resume point if a local is no longer a float
        return instr.opinfo.control == 'next' and instr.offset in self._fl_next_instr

    def _fl_feeds(self, prev: DecodedInstr, held: ta.Container[int], local: int) -> bool:
        # does `prev` leave a value of `local`'s kind on top for the STORE_FAST after it: a double, or - for an int
        # local (docs/58) - a compact machine int
        name = prev.opinfo.name
        as_int = self._fl_is_int(local)
        if name == 'BINARY_OP':
            spec = self._specialize.get(prev.offset) or ''
            return spec in INT_FEEDS if as_int else spec.startswith(('float:', 'floatmix:'))
        if name == 'LOAD_SMALL_INT':
            return as_int
        if name == 'LOAD_CONST':
            if self._consts is None:
                return False
            const = self._consts[prev.oparg]
            return int_const(const, _SMALL_INTS) if as_int else type(const) is float
        if name in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
            # a copy of a held float (`zr = tr`); never of an int - the two names are one object (floatlocals.py)
            return not as_int and prev.oparg in held and not self._fl_is_int(prev.oparg)
        return False

    def _fl_flush_on_return(self, depth: int) -> None:
        # returning: the frame's locals die with it - unless something holds its frame object (sys._getframe(), a
        # traceback), which keeps their final values. Written back only then.
        frame_obj = self._b.load(self._b.add(self._frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
        seen = self._new_cont()
        done = self._new_cont()
        self._b.jnz_nonnull(frame_obj, seen, done)
        self._b.block(seen)
        self._fl_flush_main(depth)
        self._b.jmp(done)
        self._b.block(done)

    def _fl_flush_side(self) -> None:
        # on a path that hands the frame over - a deopt, the frame exit: every pending local written back. It leaves
        # `_fl_dirty` alone - the path it is on ends, and the code after it continues with the locals deferred. The
        # caller has the stackpointer synced.
        if self._fl is not None:
            self._fl_spill_pending()

    def _fl_block_end(self, block: Block) -> None:
        # the end of a block: a local the code may read later, at a successor that does not have it in its home on
        # entry, is written back - that successor reads the frame. Every other stays as it is: read from its home where
        # it is held, or dead - its bit set, so every later flush point writes it back, and nothing reads it first.
        if not self._fl_active() or not self._fl_dirty:
            return
        live = (self._fl_dirty - self._fl_clean) & check.not_none(self._fl).live_out.get(block.label, frozenset())
        need = sorted(
            local for local in live
            if any(local not in self._fl_entry.get(s, frozenset()) for s in block.successors)
        )
        if need:
            self._materialize()
            self._sync_sp(len(self._vstack))
            for local in need:
                if local in self._fl_stored:
                    self._fl_spill(local)
                else:
                    self._fl_spill_if_pending(local)
                self._fl_stored.discard(local)

    def _fl_leaves(self, instr: DecodedInstr, depth: int) -> bool:
        # a path inside an op the deferred locals pass through, about to run arbitrary Python (a subscript's miss, the
        # generic unpack). Locals deferred in this block: the frame goes to the interpreter at the op - True, the path
        # is done (after the generic op this path's locals would be in the frame, the other path's not). Otherwise
        # those deferred in earlier blocks are written back and the path goes on - False.
        if not self._fl_active():
            return False
        self._sync_sp(depth)
        self._fl_flush_side()
        if self._fl_dirty:
            self._emit_deopt_to_ceval(instr)
            return True
        return False

    def _slot_extent(self, slot: Slot, instr: DecodedInstr) -> int:
        # how many operand-stack slots this slot spans for this oparg: 1 (a plain value), 0 (an absent conditional), or
        # oparg-sized (a `unused[oparg-1]` window). Named single slots are loaded/stored by the generic walk below; a
        # multi-slot window is a pass-through we only step over - the offset it contributes is what puts the slots on
        # the far side of it (a container/value the recipe names) at their correct oparg-deep localsplus index.
        return eval_size(slot_size_expr(slot), instr.oparg)

    def _instr(self, instr: DecodedInstr) -> Env:
        oi = instr.opinfo
        if self._site_hook is not None and (hooked := self._site_hook(self, instr)) is not None:
            return hooked
        if instr.offset in self._fused_nulls:
            self._sync_sp(instr.stack_depth + 1)  # the fused read put self_or_null in this slot already (docs/52)
            return {}
        if instr.offset in self._method_cache:
            return self._lower_method_cache(instr, (self._method_cache[instr.offset],))
        if instr.offset in self._poly_method_cache and oi.name == 'LOAD_ATTR' and (instr.oparg & 1) and \
                self._inline_ctx is None:
            return self._lower_method_cache(instr, self._poly_method_cache[instr.offset])
        if instr.offset in self._attr_cache and oi.name == 'LOAD_ATTR':
            return self._lower_attr_cache(instr, self._attr_cache[instr.offset])
        if oi.name == 'DELETE_ATTR' and (el := self._exc_elisions.get(instr.offset)) is not None and \
                self._elision_applies():
            return self._lower_delete_attr_elided(instr, el)
        if oi.name == 'LOAD_SUPER_ATTR' and (sa := self._super_attrs.get(instr.offset)) is not None and \
                self._inline_ctx is None and not self._cur_region:
            return self._lower_super_attr(instr, sa)
        if instr.offset in self._class_values and oi.name == 'LOAD_ATTR':
            return self._lower_class_value(instr, self._class_values[instr.offset])
        if instr.offset in self._class_attrs and oi.name == 'LOAD_ATTR':
            return self._lower_class_attr(instr, self._class_attrs[instr.offset])
        if instr.offset in self._property_plans and oi.name == 'LOAD_ATTR' and self._inline_ctx is None:
            return self._lower_property_read(instr, self._property_plans[instr.offset])
        if oi.name == 'LOAD_ATTR' and (pc := self._property_calls.get(instr.offset)) is not None and \
                self._inline_ctx is None and not self._cur_region and self._direct_calls:
            return self._lower_property_call(instr, pc)
        if oi.name == 'LOAD_ATTR' and self._global_cells is not None and \
                module_attr_key(instr.offset) in self._global_cells.offsets:
            return self._lower_module_attr(instr, self._global_cells.addr(module_attr_key(instr.offset)))
        if oi.name == 'LOAD_GLOBAL' and self._global_cells is not None and instr.offset in self._global_cells.offsets:
            return self._lower_global_cache(instr, self._global_cells.addr(instr.offset))
        if oi.name == 'FORMAT_SIMPLE' and self._direct_calls:
            return self._lower_format_simple(instr)
        if oi.name == 'STORE_ATTR' and instr.offset in self._store_cache:
            return self._lower_store_cache(instr, self._store_cache[instr.offset])
        if oi.name == 'LOAD_ATTR' and (instr.oparg & 1) and self._direct_calls and self._names is not None:
            return self._lower_load_method(instr, self._names[instr.oparg >> 1])
        if oi.name == 'LOAD_CONST' and self._consts is not None:
            # co_consts[oparg], pinned by the code object: a constant tagged stackref - no call, no refcount (docs/39)
            self._b.store(self._pinned_const(self._consts[instr.oparg]),
                          self._slot_addr(self._nlp + instr.stack_depth), ty=Ty.L)
            self._sync_sp(instr.stack_depth + 1)
            return {}
        if instr.offset in self._specialize:
            return self._lower_specialized(instr, self._specialize[instr.offset])
        if instr.offset in self._inline_plans:
            return self._lower_inline_call(instr, self._inline_plans[instr.offset])
        if any(isinstance(i, DoCall) for i in oi.recipe):
            return self._lower_call(instr)
        if any(isinstance(i, DoCallKw) for i in oi.recipe):
            return self._lower_call(instr, kw=True)
        if any(isinstance(i, CallFunctionEx) for i in oi.recipe):
            return self._lower_call_function_ex(instr)
        build = next((i for i in oi.recipe if isinstance(i, BuildContainer)), None)
        if build is not None:
            return self._lower_build(instr, build)
        cmp_marker = next((i for i in oi.recipe if isinstance(i, CompareOp)), None)
        if cmp_marker is not None:
            return self._lower_compare(instr, cmp_marker)
        swap = next((i for i in oi.recipe if isinstance(i, SwapOp)), None)
        if swap is not None:
            return self._lower_swap(instr, swap)
        if any(isinstance(i, PushExcInfo) for i in oi.recipe):
            return self._lower_push_exc_info(instr)
        if any(isinstance(i, LoadSpecial) for i in oi.recipe):
            return self._lower_load_special(instr)
        if any(isinstance(i, WithExceptStart) for i in oi.recipe):
            return self._lower_with_except_start(instr)
        if any(isinstance(i, UnpackSequence) for i in oi.recipe):
            return self._lower_unpack(instr)
        if any(isinstance(i, SetFunctionAttribute) for i in oi.recipe):
            return self._lower_set_function_attribute(instr)
        if any(isinstance(i, EndSend) for i in oi.recipe):
            return self._lower_end_send(instr)
        if oi.name == 'LOAD_DEREF' and self._direct_calls and self._inline_ctx is None:
            return self._lower_load_deref(instr)
        if any(isinstance(i, EndAsyncFor) for i in oi.recipe):
            return self._lower_end_async_for(instr)
        if any(isinstance(i, CleanupThrow) for i in oi.recipe):  # (a deopt point: _block never gets here)
            raise UnsupportedError('unsupported_op', f'CLEANUP_THROW at {instr.offset} outside its deopt')

        return self._lower_generic(instr)

    def _lower_specialized(self, instr: DecodedInstr, spec: str) -> Env:
        # Dispatch a specialized site on its fast-path family: 'cmp:*' -> int comparison, 'tobool:*' -> TO_BOOL, else
        # -> numeric BINARY_OP.
        if spec.startswith('cmp:'):
            return self._lower_specialized_compare(instr, spec.split(':', 1)[1])
        if spec.startswith('scmp:'):
            return self._lower_specialized_str_compare(instr, spec.split(':', 1)[1])
        if spec.startswith('fcmp:'):
            # (register mode lowers it on the vstack; eager, the generic compare)
            return self._lower_compare(instr, next(i for i in instr.opinfo.recipe if isinstance(i, CompareOp)))
        if spec.startswith('tobool:'):
            return self._lower_specialized_to_bool(instr, spec.split(':', 1)[1])
        if spec.startswith('sub:'):
            return self._lower_subscr(instr, spec.split(':', 1)[1])
        if spec == 'store:list_int':
            return self._lower_store_subscr_list(instr)
        return self._lower_specialized_binop(instr, spec)

    def _subscr_index(self, idx_o: Value, miss: str) -> Value:
        # a subscript's index: an exact int, non-negative and compact (CPython's _PyLong_IsNonNegativeCompact), as a
        # machine value; anything else to `miss`
        self._guard_type(idx_o, _PY_INT_ADDR, miss)
        tag = self._b.load(self._b.add(idx_o, _LONG['tag_offset']), ty=Ty.L)
        ok = self._new_cont()
        # (lv_tag & ~IMMORTALITY_BIT_MASK) <= 1 << NON_SIZE_BITS: a small int carries the immortality bit (1 << 2) -
        # left in, every small index but 0 missed (docs/48)
        self._b.jnz(self._b.cmp('culel', self._b.and_(tag, ~4), 8, ty=Ty.W), ok, miss)
        self._b.block(ok)
        return self._compact_value(idx_o, tag)

    def _subscr_miss(self, instr: DecodedInstr, depth: int) -> bool:
        # a specialized subscript's miss: inside an inlined body the inline deopt, in a carried region flush and
        # deopt (the generic op runs arbitrary Python - __getitem__, __index__), else the generic op itself. True when
        # the path goes on after the op (the generic op ran); False when it left the function (the caller must not
        # terminate the block again - docs/48's miscompile).
        if self._inline_ctx is not None:
            self._b.jmp(self._error_dest(instr, depth))
            return False
        if self._cur_region:
            self._flush_carried(depth)
            self._emit_deopt_to_ceval(instr)
            return False
        if self._fl_leaves(instr, depth):
            return False
        self._lower_generic(instr)
        return True

    def _reg_subscr(self, instr: DecodedInstr) -> bool:
        # `xs[i]` with `i` a raw int on the vstack - a held int local, a carried counter, `i + 1` (docs/58): the
        # specialized subscript with that value as its index. The eager form reads its operands from the frame, so
        # the index was boxed (a call; an allocation above 256) for it to check the box's type and unbox it again.
        spec = self._specialize.get(instr.offset)
        if spec not in ('sub:list_int', 'sub:tuple_int') or len(self._vstack) < 2 or self._inline_ctx is not None:
            return False
        top = self._vstack[-1]
        if not isinstance(top, _Unboxed) or top.is_float:
            return False
        depth = len(self._vstack)
        self._vstack.pop()
        self._materialize()         # the container, and what is under it, to the frame
        self._sync_sp(depth - 1)    # (the index's slot holds nothing: out of the collector's sight)
        self._lower_subscr(instr, spec.split(':', 1)[1], raw_index=top.val)
        self._vstack = [None] * (depth - 1)
        return True

    def _lower_subscr(self, instr: DecodedInstr, kind: str, *, raw_index: Value | None = None) -> Env:
        # BINARY_OP [] specialized from feedback (docs/45): CPython's BINARY_OP_SUBSCR_LIST_INT / _TUPLE_INT. A list is
        # read as its free-threaded build does (_PyList_GetItemRef: owned by this thread or shared, size then the item
        # array's capacity, the item taken by try-incref-compare); a tuple's items live as long as the tuple. Any miss -
        # another type, a negative or big index, out of range, a racing resize - is _subscr_miss.
        # `raw_index` (_reg_subscr): the index as a machine int, its frame slot empty - a negative one fails the
        # unsigned bounds check like any other miss, and a miss boxes it into its slot first, for the generic op.
        depth = instr.stack_depth
        base = self._nlp + depth - 2
        cont = self._borrow_obj(self._b.load(self._slot_addr(base), ty=Ty.L))
        miss = self._new_cont(cold=True)
        after = self._new_cont()
        strong = self._inline_ctx is not None  # (an inlined body's values live in scratch, which the GC does not scan)
        self._guard_type(cont, _OBJ.list_type_addr if kind == 'list_int' else _OBJ.tuple_type_addr, miss)
        if raw_index is not None:
            index = raw_index
        else:
            idx_o = self._borrow_obj(self._b.load(self._slot_addr(base + 1), ty=Ty.L))
            index = self._subscr_index(idx_o, miss)
        size = self._b.load(self._b.add(cont, _OBJ.var_size_offset), ty=Ty.L)
        in_size = self._new_cont()
        self._b.jnz(self._b.cmp('cultl', index, size, ty=Ty.W), in_size, miss)
        self._b.block(in_size)
        if kind == 'list_int':
            owned = self._b.cmp(
                'ceql', self._b.load(self._b.add(cont, _OBJ.ob_tid_offset), ty=Ty.L), self._b.tid, ty=Ty.W)
            shared = self._b.and_(
                self._b.load(self._b.add(cont, _OBJ.ob_gc_bits_offset), ty=Ty.W, op='loadub'), _OBJ.gc_bits_shared,
                ty=Ty.W)
            readable = self._new_cont()
            self._b.jnz(self._b.or_(owned, shared, ty=Ty.W), readable, miss)
            self._b.block(readable)
            items = self._b.load(self._b.add(cont, _OBJ.list_items_offset), ty=Ty.L)
            has_items = self._new_cont()
            self._b.jnz_nonnull(items, has_items, miss)
            self._b.block(has_items)
            in_cap = self._new_cont()
            cap = self._b.load(self._b.sub(items, 8), ty=Ty.L)  # the item array's header: its capacity
            self._b.jnz(self._b.cmp('cultl', index, cap, ty=Ty.W), in_cap, miss)
            self._b.block(in_cap)
            item_addr = self._b.add(items, self._b.mul(index, 8))
            obj = self._b.load(item_addr, ty=Ty.L)
            has_obj = self._new_cont()
            self._b.jnz_nonnull(obj, has_obj, miss)
            self._b.block(has_obj)
            res = self._b.sr_try_new_compare(item_addr, obj, strong=strong)
            took = self._new_cont()
            self._b.jnz_nonnull(res, took, miss)
            self._b.block(took)
        else:
            item = self._b.load(self._b.add(self._b.add(cont, _OBJ.tuple_items_offset), self._b.mul(index, 8)), ty=Ty.L)
            if strong:
                self._b.incref(item)
                res = item
            else:
                res = self._b.sr_new(item)
        self._close_slot(base, 'paal_sr_close')      # DECREF_INPUTS: the container
        if raw_index is None:
            self._close_slot(base + 1, 'paal_sr_close')  # and the index
        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(depth - 1)
        self._b.jmp(after)

        self._b.block(miss)
        if raw_index is not None:
            # the index into its slot as an int object (NULL there and the stackpointer over it while it is boxed)
            self._vstack = [*([None] * (depth - 1)), _Unboxed(raw_index)]
            self._materialize()
        if self._subscr_miss(instr, depth):
            self._b.jmp(after)
        self._b.block(after)
        return {}

    def _reg_store_subscr(self, instr: DecodedInstr) -> bool:
        # `xs[i] = v` with `i` a raw int on the vstack (docs/58): as _reg_subscr, for the specialized list store
        if self._specialize.get(instr.offset) != 'store:list_int' or len(self._vstack) < 3 or (
                self._inline_ctx is not None):
            return False
        top = self._vstack[-1]
        if not isinstance(top, _Unboxed) or top.is_float:
            return False
        depth = len(self._vstack)
        self._vstack.pop()
        self._materialize()         # the value and the list, and what is under them, to the frame
        self._sync_sp(depth - 1)    # (the index's slot holds nothing: out of the collector's sight)
        self._lower_store_subscr_list(instr, raw_index=top.val)
        self._vstack = [None] * (depth - 3)
        return True

    def _lower_store_subscr_list(self, instr: DecodedInstr, *, raw_index: Value | None = None) -> Env:
        # STORE_SUBSCR (value, list, sub --) specialized from feedback (docs/45): CPython's STORE_SUBSCR_LIST_INT, the
        # store itself in paal_store_subscr_list_int (the list's lock, taken without blocking). A miss - another type,
        # a bad index, a contended lock - is the generic store. `raw_index` (_reg_store_subscr): the index as a
        # machine int, its frame slot empty; the helper refuses a negative one, and a miss boxes it into its slot.
        depth = instr.stack_depth
        base = self._nlp + depth - 3
        value_o = self._borrow_obj(self._b.load(self._slot_addr(base), ty=Ty.L))
        cont = self._borrow_obj(self._b.load(self._slot_addr(base + 1), ty=Ty.L))
        miss = self._new_cont(cold=True)
        after = self._new_cont()
        self._guard_type(cont, _OBJ.list_type_addr, miss)
        if raw_index is not None:
            index = raw_index
            self._sync_sp(depth - 1)  # (the value and the list: the index is not an object)
        else:
            idx_o = self._borrow_obj(self._b.load(self._slot_addr(base + 2), ty=Ty.L))
            index = self._subscr_index(idx_o, miss)
            self._sync_sp(depth)  # the replaced item's release may run a finalizer: inputs GC-visible
        self._set_instr_ptr(instr)
        stored = check.not_none(self._b.call(
            self._fnptr(self._h['paal_store_subscr_list_int']),
            [(Ty.L, cont), (Ty.L, index), (Ty.L, value_o)], ty=Ty.W))
        done = self._new_cont()
        self._b.jnz(stored, done, miss)
        self._b.block(done)
        self._close_slot(base, 'paal_sr_close')      # DECREF_INPUTS: the value (the list took its own reference)
        self._close_slot(base + 1, 'paal_sr_close')  # the list
        if raw_index is None:
            self._close_slot(base + 2, 'paal_sr_close')  # the index
        self._sync_sp(depth - 3)
        self._b.jmp(after)

        self._b.block(miss)
        if raw_index is not None:
            # the index into its slot as an int object (NULL there and the stackpointer over it while it is boxed)
            self._vstack = [*([None] * (depth - 1)), _Unboxed(raw_index)]
            self._materialize()
        if not self._fl_leaves(instr, depth):
            self._lower_generic(instr)
            self._b.jmp(after)
        self._b.block(after)
        return {}

    def _lower_specialized_to_bool(self, instr: DecodedInstr, kind: str) -> Env:
        # TO_BOOL (value -- res) as CPython's TO_BOOL_BOOL / _INT / _NONE / _STR / _LIST (docs/43): guard the exact type
        # and compute the truth inline - a bool is its own result; None is False; an int is false iff zero (its sign
        # bits); a str or list iff empty. The slot takes the immortal True/False before the input is closed (the close
        # discipline); only a list's close can run Python (its items' finalizers), and the frame is synced for it. A
        # type miss is the generic TO_BOOL.
        depth = instr.stack_depth
        slot = self._slot_addr(self._nlp + depth - 1)
        value = self._b.load(slot, ty=Ty.L)
        value_o = self._borrow_obj(value)
        generic = self._new_cont(cold=True)
        after = self._new_cont()
        type_addr = {
            'bool': _OBJ.bool_type_addr, 'none': _OBJ.none_type_addr, 'int': _PY_INT_ADDR,
            'str': _OBJ.unicode_type_addr, 'list': _OBJ.list_type_addr,
        }[kind]
        self._guard_type(value_o, type_addr, generic)
        if kind != 'bool':
            if kind == 'none':
                flag: Value = Const(0)
            elif kind == 'int':
                sign = self._b.and_(
                    self._b.load(self._b.add(value_o, _LONG['tag_offset']), ty=Ty.L), _OBJ.long_sign_mask)
                flag = self._b.cmp('cnel', sign, _OBJ.long_sign_zero, ty=Ty.W)
            else:
                size_offset = _OBJ.unicode_length_offset if kind == 'str' else _OBJ.var_size_offset
                flag = self._b.cmp('cnel', self._b.load(self._b.add(value_o, size_offset), ty=Ty.L), 0, ty=Ty.W)
            self._b.store(self._materialize_bool(flag, invert_bit=0), slot, ty=Ty.L)
            if kind == 'list':
                self._sync_sp(depth)
                self._set_instr_ptr(instr)
            if kind != 'none':
                self._b.sr_close(value)
        self._b.jmp(after)

        self._b.block(generic)
        if self._inline_ctx is not None:
            # inside an inlined body (docs/54): the generic TO_BOOL could run a __bool__ - the inline deopt instead
            self._b.jmp(self._error_dest(instr, instr.stack_depth))
            self._b.block(after)
            return {}
        if self._cur_region:
            self._flush_carried(depth)
            self._emit_deopt_to_ceval(instr)
        elif not self._fl_leaves(instr, depth):
            self._lower_generic(instr)
            self._b.jmp(after)

        self._b.block(after)
        self._sync_sp(depth)
        return {}

    def _lower_method_cache(self, instr: DecodedInstr, entries: tuple[MethodCacheEntry, ...]) -> Env:
        # A method inline cache for LOAD_ATTR's method form (owner -- attr, self_or_null). Guard the receiver is exactly
        # the cached type AND that type's tp_version_tag is unchanged (a reassigned method / MRO change bumps it), then
        # push the cached (func, owner-as-self) - the LOAD_METHOD shape a following CALL consumes as func(owner, ...),
        # skipping the attribute lookup AND the bound-method allocation. Correct only for dict-less receiver types (the
        # resolver's job), where no instance attribute can shadow the class method. No allocation / no Python here (a
        # borrowed type read + a new ref to the immortal-lifetime cached func), so no safepoint or error edge. A guard
        # miss deopts to the generic LOAD_ATTR (which does the full getattr + pushes the bound method + a NULL self).
        # An ordinary (managed-dict) class adds CPython's LOAD_ATTR_METHOD_WITH_VALUES guards (keys_version != 0,
        # docs/39): the instance's inline values still valid - no separate dict an attribute could live in - and the
        # type's shared keys still at the planned version, which the planner took with the method's name absent from
        # them. Any instance gaining that attribute adds the key, resetting the version: the guard then misses. A
        # two-way cache (docs/43) chains two such entries, each with its own guards, before the generic path.
        # The plain form, fused with the PUSH_NULL after it (docs/52: `check.not_none(x)` on an import-bound
        # instance), is the same cache: a hit is the same (func, self) pair, and a miss the method-form lookup -
        # (func, self) for a method found on the type, (attr, NULL) otherwise - so the pair is complete either way.
        fused = not (instr.oparg & 1)
        base = self._nlp + instr.stack_depth - 1  # owner (the receiver), the single input
        owner = self._b.load(self._slot_addr(base), ty=Ty.L)
        owner_o = self._borrow_obj(owner)
        tp = self._py_type(owner_o)

        generic = self._new_cont(cold=True)
        after = self._new_cont()
        for k, entry in enumerate(entries):
            type_addr, version, func_addr = entry.type_addr, entry.version, entry.func_addr
            miss = generic if k == len(entries) - 1 else self._new_cont()
            vcheck = self._new_cont()
            hit = self._new_cont()
            if entry.class_receiver:
                # the owner is the class itself (docs/54): identity, then the class's version
                self._b.jnz(self._b.cmp('ceql', owner_o, type_addr, ty=Ty.W), vcheck, miss)
            else:
                self._b.jnz(self._b.cmp('ceql', tp, type_addr, ty=Ty.W), vcheck, miss)  # receiver type identity
            self._b.block(vcheck)
            if entry.class_receiver and entry.keys_version:
                # a class whose metaclass is not `type` (docs/55): the metaclass still at the version it was planned
                # at - nothing of the name on it, attributes resolved as `type` resolves them
                meta_ok = self._new_cont()
                mv = self._b.load_u32(self._b.add(tp, _TYPE['version_offset']))
                self._b.jnz(self._b.cmp('ceqw', mv, entry.keys_version, ty=Ty.W), meta_ok, generic)
                self._b.block(meta_ok)
            vt = self._b.load_u32(self._b.copy(type_addr + _TYPE['version_offset']))  # the cached type's version
            if entry.class_receiver == 2:
                null_self = self._new_cont()
                self._b.jnz(self._b.cmp('ceql', vt, version, ty=Ty.W), null_self, generic)
                self._b.block(null_self)
                # a staticmethod or a plain function read off the class: (function, NULL); the class, consumed, closed
                # once the pair is in place (a close is a safepoint)
                self._b.store(self._b.sr_pinned(func_addr), self._slot_addr(base), ty=Ty.L)
                self._b.store(self._b.sr_null(), self._slot_addr(base + 1), ty=Ty.L)
                self._sync_sp(instr.stack_depth + 1)
                self._b.sr_close(owner)
                self._b.jmp(after)
                if miss is not generic:
                    self._b.block(miss)
                continue
            if entry.guards_shadowing:
                values_ok = self._new_cont()
                keys_ok = self._new_cont()
                self._b.jnz(self._b.cmp('ceql', vt, version, ty=Ty.W), values_ok, generic)
                self._b.block(values_ok)
                valid = self._b.load(self._b.add(owner_o, entry.valid_offset), ty=Ty.W, op='loadub')
                self._b.jnz(valid, keys_ok, generic)
                self._b.block(keys_ok)
                keys = self._b.load(self._b.copy(type_addr + _OBJ.heaptype_cached_keys_offset), ty=Ty.L)
                kv = self._b.load_u32(self._b.add(keys, _OBJ.dictkeys_version_offset))
                self._b.jnz(self._b.cmp('ceqw', kv, entry.keys_version, ty=Ty.W), hit, generic)
            else:
                self._b.jnz(self._b.cmp('ceql', vt, version, ty=Ty.W), hit, generic)

            self._b.block(hit)
            func_ref = self._b.sr_pinned(func_addr)  # the cached function, pinned by the metadata: no refcount
            self._b.store(func_ref, self._slot_addr(base), ty=Ty.L)      # callable at base
            self._b.store(owner, self._slot_addr(base + 1), ty=Ty.L)     # owner moves up to the self_or_null slot
            self._sync_sp(instr.stack_depth + 1)                          # 1 input -> 2 outputs (net +1)
            self._b.jmp(after)
            if miss is not generic:
                self._b.block(miss)

        self._b.block(generic)
        if self._inline_ctx is not None:
            # inside a body (docs/53): a miss is the inline deopt - the interpreter re-runs the whole call
            self._b.jmp(self._error_dest(instr, instr.stack_depth))
        elif self._cur_region:
            # in a carried region the generic getattr must not run - it is arbitrary Python (a descriptor) that could
            # observe the frame's stale carried slots. Rebox the carried locals and re-run this LOAD_ATTR in ceval.
            self._flush_carried(instr.stack_depth)
            self._emit_deopt_to_ceval(instr)
        elif fused:
            self._lower_load_method(instr, check.not_none(self._names)[instr.oparg >> 1])
            self._b.jmp(after)
        else:
            self._lower_generic(instr)  # the deopt: generic LOAD_ATTR (getattr + bound method + NULL self)
            self._b.jmp(after)

        self._b.block(after)
        return {}

    def _attr_entry_slot(self, owner_o: Value, entry: AttrCacheEntry, miss: str) -> Value:
        # the address an attribute-cache entry reads, past its kind's own guard (the type version already checked): an
        # inline value (the values still valid), a __slots__ member (nothing more), or a NamedTuple field (docs/45: the
        # index inside the tuple's size - a tuple subclass instance can be made shorter than its fields, which
        # _tuplegetter answers with IndexError)
        if entry.tuple_index >= 0:
            size = self._b.load(self._b.add(owner_o, _OBJ.var_size_offset), ty=Ty.L)
            in_size = self._new_cont()
            self._b.jnz(self._b.cmp('csgtl', size, entry.tuple_index, ty=Ty.W), in_size, miss)
            self._b.block(in_size)
            return self._b.add(owner_o, _OBJ.tuple_items_offset + 8 * entry.tuple_index)
        if not entry.is_slot:  # LOAD_ATTR_SLOT has no inline values to check (docs/42)
            valid = self._b.load(self._b.add(owner_o, entry.valid_offset), ty=Ty.W, op='loadub')
            ok_valid = self._new_cont()
            self._b.jnz(valid, ok_valid, miss)
            self._b.block(ok_valid)
        return self._b.add(owner_o, entry.value_offset)

    def _lower_attr_cache(self, instr: DecodedInstr, entry: AttrCacheEntry) -> Env:
        # An instance-value attribute cache for LOAD_ATTR's attribute form (owner -- attr): CPython's
        # LOAD_ATTR_INSTANCE_VALUE, with its exact guards (docs/39). Py_TYPE(owner)->tp_version_tag == the planned
        # version (unique per type state, so it also pins the type - and with it tp_basicsize, which places the inline
        # values);
        # the instance's inline values still valid (not given up for a dict); the value slot non-NULL (the attribute is
        # set). Then a new reference via _Py_TryIncrefCompareStackRef - deferred/immortal/owned inline, the shared
        # case in C - which fails if another thread replaced the value meanwhile. No Python runs on the hit path. Any
        # miss falls back to the generic getattr (the inline deopt); in a carried region it flushes and deopts, like the
        # method cache.
        # The method form (owner -- attr, NULL; docs/55): the same read - a callable held in an attribute is no
        # method - with the NULL self_or_null pushed beside it, as CPython's LOAD_ATTR_INSTANCE_VALUE does.
        base = self._nlp + instr.stack_depth - 1  # owner, the single input
        owner = self._b.load(self._slot_addr(base), ty=Ty.L)
        owner_o = self._borrow_obj(owner)
        with_null = instr.oparg & 1
        depth_after = instr.stack_depth + with_null

        generic = self._new_cont(cold=True)
        after = self._new_cont()

        vt = self._b.load_u32(self._b.add(self._py_type(owner_o), _TYPE['version_offset']))
        ok_version = self._new_cont()
        self._b.jnz(self._b.cmp('ceqw', vt, entry.version, ty=Ty.W), ok_version, generic)

        self._b.block(ok_version)
        if entry.descr_version:
            # the shadowed class default's own type still at its version (docs/52): a __set__ added to it would make
            # the default a data descriptor that wins over the instance value; the version is read off the object, so
            # a __class__ reassignment is caught too
            dt = self._b.load(self._b.copy(entry.descr_addr + _OB_TYPE_OFFSET), ty=Ty.L)
            dv = self._b.load_u32(self._b.add(dt, _TYPE['version_offset']))
            ok_descr = self._new_cont()
            self._b.jnz(self._b.cmp('ceqw', dv, entry.descr_version, ty=Ty.W), ok_descr, generic)
            self._b.block(ok_descr)
        slot = self._attr_entry_slot(owner_o, entry, generic)
        val = self._b.load(slot, ty=Ty.L)
        ok_set = self._new_cont()
        if entry.fallback:
            # the slot empty: this instance never set the attribute, and the class default - a plain value, pinned,
            # its place on the type guarded by the version above - is the read's answer (docs/52)
            empty = self._new_cont(cold=True)
            self._b.jnz_nonnull(val, ok_set, empty)
            self._b.block(empty)
            default = self._b.sr_new(self._b.copy(entry.descr_addr))
            self._b.store(default, self._slot_addr(base), ty=Ty.L)
            if with_null:
                self._b.store(self._b.sr_null(), self._slot_addr(base + 1), ty=Ty.L)
            self._sync_sp(depth_after)
            self._b.sr_close(owner)
            self._b.jmp(after)
        elif (el := self._exc_elisions.get(instr.offset)) is not None and self._elision_applies():
            # the slot empty and the read inside `try: ... except AttributeError: pass` (docs/54): the handler body
            # entered directly, no exception made
            absent = self._new_cont(cold=True)
            self._b.jnz_nonnull(val, ok_set, absent)
            self._b.block(absent)
            self._emit_exc_elision(instr, el, generic)
        else:
            self._b.jnz_nonnull(val, ok_set, generic)

        self._b.block(ok_set)
        attr = self._b.sr_try_new_compare(slot, val)
        hit = self._new_cont()
        self._b.jnz_nonnull(attr, hit, generic)

        self._b.block(hit)
        self._b.store(attr, self._slot_addr(base), ty=Ty.L)  # attr replaces owner (depth unchanged)
        if with_null:
            self._b.store(self._b.sr_null(), self._slot_addr(base + 1), ty=Ty.L)
        self._sync_sp(depth_after)
        self._b.sr_close(owner)                              # DECREF_INPUTS: the owner (frame already shows attr)
        self._b.jmp(after)

        self._b.block(generic)
        if self._cur_region:
            self._flush_carried(instr.stack_depth)
            self._emit_deopt_to_ceval(instr)
        elif with_null and self._direct_calls and self._names is not None:
            self._lower_load_method(instr, self._names[instr.oparg >> 1])
            self._b.jmp(after)
        else:
            self._lower_generic(instr)
            self._b.jmp(after)

        self._b.block(after)
        return {}

    def _elision_applies(self) -> bool:
        # an elided raise lands in this frame's own handler block: top-level code only, outside carried regions and
        # float-local loops (whose state the landing would not carry)
        return self._inline_ctx is None and not self._cur_region and not self._fl_active()

    def _enter_elided_handler(self, instr: DecodedInstr, landing: str) -> None:
        # the handler body's first instruction (its POP_EXCEPT), where an elided raise lands (docs/54): everything in
        # localsplus at the handler's depth, as the fall-through from the match arrives
        if self._registers:
            self._materialize()
            self._vstack = [None] * instr.stack_depth
        self._sync_sp(instr.stack_depth)
        self._b.jmp(landing)
        self._b.block(landing)

    def _emit_exc_elision(self, instr: DecodedInstr, el: ExcElision, generic: str) -> None:
        # The absent case of an attribute read or delete under `except AttributeError:` (docs/54). First the handler's
        # own `AttributeError` through its global cache cell, compared with the builtin: a miss (an empty cell, a
        # rebinding) raises for real through `generic`. Then exactly the landing pad's work without the exception:
        # unwind the operand stack to the handler's level, push the faulting offset if the handler wants it, push the
        # handled exception as it stands (PUSH_EXC_INFO's prev_exc, with exc_info untouched: nothing is being handled)
        # and enter the handler body at its POP_EXCEPT, which restores that same value.
        out = check.not_none(self._elide_scratch)
        got = self._new_cont(cold=True)
        self._global_cache_hit(check.not_none(self._global_cells).addr(el.global_offset), out, generic, got)
        self._b.block(got)
        cls_ref = self._b.load(out, ty=Ty.L)
        is_it = self._b.cmp('ceql', self._borrow_obj(cls_ref), el.exc_addr, ty=Ty.W)
        self._b.sr_close(cls_ref)
        elide = self._new_cont(cold=True)
        self._b.jnz(is_it, elide, generic)
        self._b.block(elide)
        self._close_slots_cold(self._slot_addr(self._nlp + el.level), instr.stack_depth - el.level)
        slot = el.level
        if el.lasti:
            self._b.store(
                Const(_OBJ.tag_int(instr.offset // _OBJ.codeunit_size)), self._slot_addr(self._nlp + slot), ty=Ty.L)
            slot += 1
        prev = check.not_none(self._b.call(
            self._fnptr(self._h['paal_exc_info_value']), [(Ty.L, self._tstate)], ty=Ty.L))
        self._b.store(self._b.sr_steal(prev), self._slot_addr(self._nlp + slot), ty=Ty.L)
        self._sync_sp(slot + 1)
        self._b.jmp(self._elide_targets[el.target])

    def _lower_delete_attr_elided(self, instr: DecodedInstr, el: ExcElision) -> Env:
        # DELETE_ATTR (owner --) under `except AttributeError:` (docs/54): the owner's type at the planned version and
        # its inline values valid, the slot NULL means the attribute is absent - the raise elided into the handler.
        # A set slot, or any guard miss, is the generic delete (which succeeds, or raises for real).
        base = self._nlp + instr.stack_depth - 1
        owner_o = self._borrow_obj(self._b.load(self._slot_addr(base), ty=Ty.L))
        generic = self._new_cont(cold=True)
        after = self._new_cont()
        vt = self._b.load_u32(self._b.add(self._py_type(owner_o), _TYPE['version_offset']))
        ok_version = self._new_cont()
        self._b.jnz(self._b.cmp('ceqw', vt, el.version, ty=Ty.W), ok_version, generic)
        self._b.block(ok_version)
        valid = self._b.load(self._b.add(owner_o, el.valid_offset), ty=Ty.W, op='loadub')
        ok_valid = self._new_cont()
        self._b.jnz(valid, ok_valid, generic)
        self._b.block(ok_valid)
        val = self._b.load(self._b.add(owner_o, el.value_offset), ty=Ty.L)
        absent = self._new_cont(cold=True)
        self._b.jnz_nonnull(val, generic, absent)
        self._b.block(absent)
        self._emit_exc_elision(instr, el, generic)
        self._b.block(generic)
        self._lower_generic(instr)
        self._b.jmp(after)
        self._b.block(after)
        return {}

    def _lower_class_value(self, instr: DecodedInstr, entry: ClassValueEntry) -> Env:
        # A class attribute read through an instance (owner -- attr): CPython's LOAD_ATTR_NONDESCRIPTOR_WITH_VALUES
        # (docs/52). The type's version pins the type and the attribute's value on it; the instance's inline values
        # still valid and the shared keys still at the planned version (taken with the name absent) mean no instance
        # shadows it. A hit pushes a new reference to the value - pinned by the compiled metadata, so the address is
        # baked - and closes the owner; no Python runs. Any miss is the generic getattr (in a carried region: flush and
        # deopt, as the other caches).
        base = self._nlp + instr.stack_depth - 1  # owner, the single input
        owner = self._b.load(self._slot_addr(base), ty=Ty.L)
        owner_o = self._borrow_obj(owner)

        generic = self._new_cont(cold=True)
        after = self._new_cont()

        tp = self._py_type(owner_o)
        vt = self._b.load_u32(self._b.add(tp, _TYPE['version_offset']))
        ok_version = self._new_cont()
        self._b.jnz(self._b.cmp('ceqw', vt, entry.version, ty=Ty.W), ok_version, generic)

        self._b.block(ok_version)
        valid = self._b.load(self._b.add(owner_o, entry.valid_offset), ty=Ty.W, op='loadub')
        ok_valid = self._new_cont()
        self._b.jnz(valid, ok_valid, generic)

        self._b.block(ok_valid)
        keys = self._b.load(self._b.add(tp, _OBJ.heaptype_cached_keys_offset), ty=Ty.L)
        kv = self._b.load_u32(self._b.add(keys, _OBJ.dictkeys_version_offset))
        hit = self._new_cont()
        self._b.jnz(self._b.cmp('ceqw', kv, entry.keys_version, ty=Ty.W), hit, generic)

        self._b.block(hit)
        attr = self._b.sr_new(self._b.copy(entry.value_addr))
        self._b.store(attr, self._slot_addr(base), ty=Ty.L)  # attr replaces owner (depth unchanged)
        self._b.sr_close(owner)                              # DECREF_INPUTS: the owner
        self._sync_sp(instr.stack_depth)
        self._b.jmp(after)

        self._b.block(generic)
        if self._cur_region:
            self._flush_carried(instr.stack_depth)
            self._emit_deopt_to_ceval(instr)
        else:
            self._lower_generic(instr)
            self._b.jmp(after)

        self._b.block(after)
        return {}

    def _lower_property_call(self, instr: DecodedInstr, pc: PropertyCall) -> Env:
        # A property's getter called at the read (owner -- attr): CPython's LOAD_ATTR_PROPERTY (docs/55), for a getter
        # the inliner did not take. The receiver type's version pins the property on it (a data descriptor: no
        # instance shadows it), and the property pins its getter. paal_call_getter pushes the getter's frame with the
        # owner moved in as its self and runs it through the pinned code state (or, the getter's code replaced, makes
        # the ordinary call): the owner's slot is consumed either way, and takes the result. A version miss is the
        # generic read.
        depth = instr.stack_depth
        slot = self._slot_addr(self._nlp + depth - 1)
        owner = self._b.load(slot, ty=Ty.L)
        generic = self._new_cont(cold=True)
        after = self._new_cont()
        hit = self._new_cont()
        vt = self._b.load_u32(self._b.add(self._py_type(self._borrow_obj(owner)), _TYPE['version_offset']))
        self._b.jnz(self._b.cmp('ceqw', vt, pc.version, ty=Ty.W), hit, generic)

        self._b.block(hit)
        self._sync_sp(depth)  # the owner GC-visible until the getter's frame has it
        self._set_instr_ptr(instr)
        res_o = check.not_none(self._b.call(
            self._fnptr(self._h['paal_call_getter']),
            [(Ty.L, self._tstate), (Ty.L, self._frame), (Ty.L, slot), (Ty.L, self._b.copy(pc.func_addr)),
             (Ty.L, self._b.copy(pc.state_addr))],
            ty=Ty.L,
        ))
        cont = self._new_cont()
        self._b.jnz_nonnull(res_o, cont, self._error_dest(instr, depth - 1))  # (the slot is consumed)
        self._b.block(cont)
        self._b.store(self._b.sr_steal(res_o), slot, ty=Ty.L)
        self._sync_sp(depth)
        self._post_call_monitoring_check(instr, depth)
        self._b.jmp(after)

        self._b.block(generic)
        self._lower_generic(instr)
        self._b.jmp(after)

        self._b.block(after)
        return {}

    def _lower_property_read(self, instr: DecodedInstr, plan: InlinePlan) -> Env:
        # A property's getter spliced at the read (owner -- attr): CPython's LOAD_ATTR_PROPERTY, inlined (docs/52). The
        # receiver type's version pins the property on it (a data descriptor: no instance shadows it) and so the
        # getter, whose globals the guard compares with the frame's when the body reads any. The owner becomes the
        # body's one local, an owned dup in the scratch frame; the body's deopt is the read's - the owner untouched in
        # its slot, the interpreter re-runs the LOAD_ATTR. The result replaces the owner, which is then closed.
        base = self._nlp + instr.stack_depth - 1
        owner = self._b.load(self._slot_addr(base), ty=Ty.L)
        owner_o = self._borrow_obj(owner)
        generic = self._new_cont(cold=True)
        after = self._new_cont()
        same_type = self._new_cont()
        hit = self._new_cont()
        vt = self._b.load_u32(self._b.add(self._py_type(owner_o), _TYPE['version_offset']))
        self._b.jnz(self._b.cmp('ceqw', vt, plan.property_version, ty=Ty.W), same_type, generic)
        self._b.block(same_type)
        self._emit_inline_guard(plan, self._b.copy(plan.func_addr), base, hit, generic)  # (the globals check)

        self._b.block(hit)
        scratch = self._plan_scratch[id(plan)]
        self._b.store(self._b.sr_borrow(owner), scratch, ty=Ty.L)  # self: the body's local 0, a borrow (docs/53)
        for i in range(1, plan.callee_nlocalsplus):  # the getter's own locals: unbound at entry
            self._b.store(self._b.sr_null(), self._b.add(scratch, i * 8), ty=Ty.L)
        body_result = self._lower_inline_body(instr, plan, scratch)
        if isinstance(body_result, _Unboxed):  # (only a nested body forwards a raw number; this is the outermost)
            raise TypeError('a property body forwarded an unboxed result')
        for i in sorted(plan.rebound_locals()):  # whatever the body bound - over self, or its own locals - is owned
            self._b.sr_xclose(self._b.load(self._b.add(scratch, i * 8), ty=Ty.L))
        self._b.store(body_result, self._slot_addr(base), ty=Ty.L)  # attr replaces owner (depth unchanged)
        self._b.sr_close(owner)                                    # DECREF_INPUTS: the owner (frame shows attr)
        self._sync_sp(instr.stack_depth)
        self._b.jmp(after)

        self._b.block(generic)
        if self._inline_ctx is not None:
            # inside a body (docs/54): the getter's guard missed - the inline deopt re-runs the outermost call
            self._b.jmp(self._error_dest(instr, instr.stack_depth))
        elif self._cur_region:
            self._flush_carried(instr.stack_depth)
            self._emit_deopt_to_ceval(instr)
        else:
            self._lower_generic(instr)
            self._b.jmp(after)

        self._b.block(after)
        return {}

    def _lower_super_attr(self, instr: DecodedInstr, entry: SuperAttrEntry) -> Env:
        # LOAD_SUPER_ATTR, method form (global_super, class, self -- attr, self_or_null), CPython's
        # LOAD_SUPER_ATTR_METHOD resolved to the plan's pinned method (docs/54): `super` the builtin itself, the
        # class the plan's, self's type at the planned version - its MRO's dicts unchanged, so the lookup's answer is
        # fixed - and the pair pushed is (attr, self): no super object, no bound method. The two slots below self are
        # closed as the op consumes them; self moves down a slot. Any miss is the generic lookup.
        base = self._nlp + instr.stack_depth - 3
        super_ref = self._b.load(self._slot_addr(base), ty=Ty.L)
        class_ref = self._b.load(self._slot_addr(base + 1), ty=Ty.L)
        self_ref = self._b.load(self._slot_addr(base + 2), ty=Ty.L)
        generic = self._new_cont(cold=True)
        after = self._new_cont()
        ok_super = self._new_cont()
        self._b.jnz(
            self._b.cmp('ceql', self._borrow_obj(super_ref), _OBJ.super_type_addr, ty=Ty.W), ok_super, generic)
        self._b.block(ok_super)
        ok_class = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', self._borrow_obj(class_ref), entry.class_addr, ty=Ty.W), ok_class, generic)
        self._b.block(ok_class)
        vt = self._b.load_u32(self._b.add(self._py_type(self._borrow_obj(self_ref)), _TYPE['version_offset']))
        hit = self._new_cont()
        self._b.jnz(self._b.cmp('ceqw', vt, entry.version, ty=Ty.W), hit, generic)
        self._b.block(hit)
        attr = self._b.sr_new(self._b.copy(entry.attr_addr))
        self._b.store(attr, self._slot_addr(base), ty=Ty.L)
        self._b.store(self_ref, self._slot_addr(base + 1), ty=Ty.L)
        self._b.store(self._b.sr_null(), self._slot_addr(base + 2), ty=Ty.L)
        self._b.sr_close(super_ref)
        self._b.sr_close(class_ref)
        self._sync_sp(instr.stack_depth - 1)
        self._b.jmp(after)
        self._b.block(generic)
        self._lower_generic(instr)
        self._b.jmp(after)
        self._b.block(after)
        return {}

    def _lower_class_attr(self, instr: DecodedInstr, entry: ClassAttrEntry) -> Env:
        # A class receiver's attribute (owner -- attr): CPython's LOAD_ATTR_CLASS (docs/52). The owner is a type (its
        # type's flags say so: read before anything type-specific is) at the planned version, which pins the class and
        # the attribute's place on it; a mutable metaclass at its version too (a data descriptor added to it would win);
        # and a value whose own type is mutable - an enum member, a nested enum class - at that type's version (a
        # __get__ added to it would change the read's answer). A hit pushes a new reference to the pinned value and
        # closes the owner; no Python runs. Any miss is the generic getattr (in a carried region: flush and deopt).
        base = self._nlp + instr.stack_depth - 1  # owner, the single input
        owner = self._b.load(self._slot_addr(base), ty=Ty.L)
        owner_o = self._borrow_obj(owner)

        generic = self._new_cont(cold=True)
        after = self._new_cont()

        tp = self._py_type(owner_o)
        flags = self._b.load(self._b.add(tp, _TYPE['flags_offset']), ty=Ty.L)
        is_type = self._new_cont()
        self._b.jnz(self._b.and_(flags, _TYPE['type_subclass_flag']), is_type, generic)

        self._b.block(is_type)
        vt = self._b.load_u32(self._b.add(owner_o, _TYPE['version_offset']))
        ok_version = self._new_cont()
        self._b.jnz(self._b.cmp('ceqw', vt, entry.version, ty=Ty.W), ok_version, generic)
        self._b.block(ok_version)
        if entry.meta_version:
            mv = self._b.load_u32(self._b.add(tp, _TYPE['version_offset']))
            ok_meta = self._new_cont()
            self._b.jnz(self._b.cmp('ceqw', mv, entry.meta_version, ty=Ty.W), ok_meta, generic)
            self._b.block(ok_meta)
        if entry.value_version:
            vtp = self._b.load(self._b.copy(entry.value_addr + _OB_TYPE_OFFSET), ty=Ty.L)
            vv = self._b.load_u32(self._b.add(vtp, _TYPE['version_offset']))
            ok_value = self._new_cont()
            self._b.jnz(self._b.cmp('ceqw', vv, entry.value_version, ty=Ty.W), ok_value, generic)
            self._b.block(ok_value)
        attr = self._b.sr_new(self._b.copy(entry.value_addr))
        self._b.store(attr, self._slot_addr(base), ty=Ty.L)  # attr replaces owner (depth unchanged)
        self._b.sr_close(owner)                              # DECREF_INPUTS: the owner
        self._sync_sp(instr.stack_depth)
        self._b.jmp(after)

        self._b.block(generic)
        if self._inline_ctx is not None:
            self._b.jmp(self._error_dest(instr, instr.stack_depth))  # inside a body (docs/53): the inline deopt
        elif self._cur_region:
            self._flush_carried(instr.stack_depth)
            self._emit_deopt_to_ceval(instr)
        else:
            self._lower_generic(instr)
            self._b.jmp(after)

        self._b.block(after)
        return {}

    def _lower_global_cache(self, instr: DecodedInstr, cell: int) -> Env:
        # LOAD_GLOBAL (-- res, null?) through its self-filling cache cell (docs/42): CPython's LOAD_GLOBAL_MODULE and
        # LOAD_GLOBAL_BUILTIN, guard for guard, plus one: the dict must be marked shared (its replaced keys are then
        # freed through QSBR, which is what makes holding them lock-free safe - a copy of a dict inherits its keys
        # version but not that bit). The cell (see PaalGlobalCell) is two self-validating words: `guard` the versions
        # to compare with the live globals (and builtins), `entry` the keys version its me_value offset was taken in.
        # Hit: one value load and _Py_TryIncrefCompareStackRef (a deferred function or class pushes tagged, no
        # refcount). Any miss - an empty cell, a version moved, the value deleted, a racing writer - takes the slow
        # path, which refills the cell and does the ordinary lookup (NameError included).
        depth = instr.stack_depth
        out = self._slot_addr(self._nlp + depth)
        slow = self._new_cont(cold=True)
        done = self._new_cont()
        form = self._global_forms.get(instr.offset)
        mismatch = self._new_cont(cold=True) if form is not None else None
        watch: tuple[int, int | None, int | None, int] | None = None
        if self._watch_dicts is not None and self._names is not None:
            # the watched word first (docs/55): its miss refills it from the frame's dicts - the entry check made
            # them the ones this code was compiled for
            watch = (id(self._names[instr.oparg >> 1]), None, None, depth)
        if watch is not None and not (self._cur_region and self._carried_scratch):
            # ... and that is the whole of the site: with nothing in the watched word - a name that left the watch -
            # the slow path's helper reads the versioned words itself before it refills and looks up (docs/55).
            # Inline, the versioned path was ten blocks a site that a watched site almost never ran.
            mismatch = None
            self._global_watched_hit(cell, out, done, watch, strong=False, miss=slow)
        else:
            self._global_cache_hit(cell, out, slow, done, form=form, mismatch=mismatch, watch=watch)

        if mismatch is not None:
            # the name moved between globals and builtins since the previous tier's cell filled (docs/54): resume this
            # instruction in ceval - a deopt, so a site that keeps doing it storms into a recompile with the new form
            self._b.block(mismatch)
            if self._cur_region and self._carried_scratch:
                self._flush_carried(depth)
            self._emit_deopt_to_ceval(instr)

        self._b.block(slow)
        if self._cur_region and self._carried_scratch and self._names is not None:
            # in a carried region the ordinary lookup must not run - it may raise, or (a key's __eq__) run Python -
            # while carried locals are live (docs/44): refill the cell, which does neither, then flush them and resume
            # this instruction in ceval. The next run hits the refilled cell.
            self._sync_sp(depth)
            self._b.call(
                self._fnptr(self._h['paal_global_cell_refill']),
                [(Ty.L, self._frame), (Ty.L, Const(id(self._names[instr.oparg >> 1]))), (Ty.L, Const(cell))],
                ty=None)
            self._flush_carried(depth)
            self._emit_deopt_to_ceval(instr)
            self._b.block(done)
            if instr.oparg & 1:
                self._b.store(self._b.sr_null(), self._slot_addr(self._nlp + depth + 1), ty=Ty.L)
            self._sync_sp(depth + 1 + (instr.oparg & 1))
            return {}
        self._sync_sp(depth)
        self._set_instr_ptr(instr)
        res = check.not_none(self._b.call(
            self._fnptr(self._h['paal_load_global_cached']),
            [(Ty.L, self._tstate), (Ty.L, self._frame), (Ty.W, Const(instr.oparg)), (Ty.L, Const(cell))],
            ty=Ty.L))
        loaded = self._new_cont()
        self._b.jnz_nonnull(res, loaded, self._error_dest(instr, depth))
        self._b.block(loaded)
        self._b.store(res, out, ty=Ty.L)
        self._b.jmp(done)

        self._b.block(done)
        if instr.oparg & 1:  # _PUSH_NULL_CONDITIONAL: the call form's NULL self_or_null above the value
            self._b.store(self._b.sr_null(), self._slot_addr(self._nlp + depth + 1), ty=Ty.L)
        self._sync_sp(depth + 1 + (instr.oparg & 1))
        return {}

    def _lower_module_attr(self, instr: DecodedInstr, cell: int) -> Env:
        # LOAD_ATTR (owner -- attr, null?) on a module through its self-filling cell (docs/45): CPython's
        # LOAD_ATTR_MODULE - the owner exactly a module, its dict's keys version the cell's, the entry still holding the
        # name - read as LOAD_GLOBAL reads globals. The attribute replaces the owner; the method form pushes a NULL
        # self above it (a module attribute is never a bound method). A miss refills the cell (no Python) and takes the
        # ordinary attribute load; in a carried region it flushes and deopts instead.
        depth = instr.stack_depth
        slot = self._slot_addr(self._nlp + depth - 1)
        owner_ref = self._b.load(slot, ty=Ty.L)
        owner = self._borrow_obj(owner_ref)
        miss = self._new_cont(cold=True)
        after = self._new_cont()
        is_module = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', self._py_type(owner), _OBJ.module_type_addr, ty=Ty.W), is_module, miss)
        self._b.block(is_module)
        guard = self._b.load(Const(cell), ty=Ty.L)
        filled = self._new_cont()
        self._b.jnz(self._b.cmp('cnel', guard, 0, ty=Ty.W), filled, miss)
        self._b.block(filled)
        module_form = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', self._b.and_(guard, 0xFFFF_FFFF), 0, ty=Ty.W), module_form, miss)
        self._b.block(module_form)
        mdict = self._b.load(self._b.add(owner, _OBJ.module_dict_offset), ty=Ty.L)
        self._guard_exact_shared_dict(mdict, miss)
        keys = self._b.load(self._b.add(mdict, _OBJ.dict_keys_offset), ty=Ty.L)
        ver = self._b.load_u32(self._b.add(keys, _OBJ.dictkeys_version_offset))
        same = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', ver, self._b.shr(guard, 32), ty=Ty.W), same, miss)
        self._b.block(same)
        entry = self._b.load(Const(cell + 8), ty=Ty.L)
        ok_entry = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', self._b.shr(entry, 32), ver, ty=Ty.W), ok_entry, miss)
        self._b.block(ok_entry)
        value_addr = self._b.add(keys, self._b.and_(entry, 0xFFFF_FFFF))
        val = self._b.load(value_addr, ty=Ty.L)
        has_val = self._new_cont()
        self._b.jnz_nonnull(val, has_val, miss)
        self._b.block(has_val)
        ref = self._b.sr_try_new_compare(value_addr, val)
        hit = self._new_cont()
        self._b.jnz_nonnull(ref, hit, miss)
        self._b.block(hit)
        self._close_slot(self._nlp + depth - 1, 'paal_sr_close')  # DECREF_INPUTS: the module
        self._b.store(ref, slot, ty=Ty.L)
        if instr.oparg & 1:
            self._b.store(self._b.sr_null(), self._slot_addr(self._nlp + depth), ty=Ty.L)
        self._sync_sp(depth + (instr.oparg & 1))
        self._b.jmp(after)

        self._b.block(miss)
        self._sync_sp(depth)
        self._b.call(
            self._fnptr(self._h['paal_module_attr_refill']),
            [(Ty.L, owner), (Ty.L, Const(id(check.not_none(self._names)[instr.oparg >> 1]))), (Ty.L, Const(cell))],
            ty=None)
        if self._cur_region:
            self._flush_carried(depth)
            self._emit_deopt_to_ceval(instr)
        else:
            if instr.oparg & 1 and self._direct_calls and self._names is not None:
                self._lower_load_method(instr, self._names[instr.oparg >> 1])
            else:
                self._lower_generic(instr)
            self._b.jmp(after)
        self._b.block(after)
        return {}

    def _inline_load_global(self, instr: DecodedInstr, plan: InlinePlan) -> None:
        # LOAD_GLOBAL inside an inlined body (docs/44): the cache cell's hit path - the guard made the callee's globals
        # and builtins the running frame's - with the value taken strong (scratch is not a frame the GC scans). A miss
        # refills the cell, which runs no Python, and is the inline deopt: the interpreter re-runs the outermost call.
        cells = check.not_none(self._all_global_cells)
        cell = cells.addr(inline_global_key(plan, instr))
        depth = instr.stack_depth
        out = self._slot_addr(self._nlp + depth)
        miss = self._new_cont(cold=True)
        done = self._new_cont()
        watch: tuple[int, int | None, int | None, int] | None = None
        if cells.watchable and (plan.globals_addr or self._watch_dicts is not None):
            # (docs/55) the body's own dicts - its function's, pinned by the plan - or the running frame's, which the
            # entry check made the ones this code was compiled for
            watch = (
                plan.name_addrs[instr.offset], plan.globals_addr or None, plan.builtins_addr or None, depth)
        self._global_cache_hit(
            cell, out, miss, done, strong=True,
            dicts=(plan.globals_addr, plan.builtins_addr) if plan.globals_addr else None, watch=watch)

        self._b.block(miss)
        self._sync_sp(depth)  # (the refill may block on a dict's lock: the frame must be GC-consistent)
        if plan.globals_addr:
            # the body's own dicts (docs/54): the function the plan pinned may come from another module
            self._b.call(
                self._fnptr(self._h['paal_global_cell_refill_in']),
                [(Ty.L, self._b.copy(plan.globals_addr)), (Ty.L, self._b.copy(plan.builtins_addr)),
                 (Ty.L, Const(plan.name_addrs[instr.offset])), (Ty.L, Const(cell))], ty=None)
        else:
            self._b.call(
                self._fnptr(self._h['paal_global_cell_refill']),
                [(Ty.L, self._frame), (Ty.L, Const(plan.name_addrs[instr.offset])), (Ty.L, Const(cell))], ty=None)
        self._b.jmp(self._error_dest(instr, depth))

        self._b.block(done)
        if instr.oparg & 1:  # the call form's NULL self_or_null above the value
            self._b.store(self._b.sr_null(), self._slot_addr(self._nlp + depth + 1), ty=Ty.L)

    def _global_cache_hit(
            self, cell: int, out: Value, slow: str, done: str, *, strong: bool = False,
            dicts: tuple[int, int] | None = None, form: str | None = None, mismatch: str | None = None,
            watch: tuple[int, int | None, int | None, int] | None = None) -> None:
        # the cache cell's hit path (see _lower_global_cache): the value to `out` and on to `done`, else to `slow`.
        # The dicts whose keys versions the cell recorded are the running frame's, or - `dicts`, an inlined body with
        # its own (docs/54) - the planned function's globals and builtins, pinned, by address.
        if watch is not None:
            self._global_watched_hit(cell, out, done, watch, strong=strong)
        guard = self._b.load(Const(cell), ty=Ty.L)
        filled = self._new_cont()
        self._b.jnz(self._b.cmp('cnel', guard, 0, ty=Ty.W), filled, slow)

        self._b.block(filled)
        if dicts is not None:
            globals_: Value = self._b.copy(dicts[0])
        else:
            globals_ = self._b.load(self._b.add(self._frame, _OBJ.frame_globals_offset), ty=Ty.L)
        self._guard_exact_shared_dict(globals_, slow)
        gkeys = self._b.load(self._b.add(globals_, _OBJ.dict_keys_offset), ty=Ty.L)
        gver = self._b.load_u32(self._b.add(gkeys, _OBJ.dictkeys_version_offset))
        ok_globals = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', gver, self._b.shr(guard, 32), ty=Ty.W), ok_globals, slow)

        self._b.block(ok_globals)
        bver = self._b.and_(guard, 0xFFFF_FFFF)
        entry = self._b.load(Const(cell + 8), ty=Ty.L)
        module_form = self._new_cont()
        builtin_form = self._new_cont()
        # `form` (docs/54): the one form this site's code carries - CPython's LOAD_GLOBAL_MODULE or _BUILTIN, chosen
        # as it chooses, from where the name was when the cell filled - the other form's cell state goes to `mismatch`
        is_module = self._b.cmp('ceql', bver, 0, ty=Ty.W)
        if form == 'module':
            self._b.jnz(is_module, module_form, check.not_none(mismatch))
        elif form == 'builtin':
            self._b.jnz(is_module, check.not_none(mismatch), builtin_form)
        else:
            self._b.jnz(is_module, module_form, builtin_form)

        if form != 'builtin':
            self._b.block(module_form)  # the name is in globals (and the version says still at that entry)
            self._global_entry_read(gkeys, gver, entry, out, slow, done, strong=strong)
        if form == 'module':
            return

        self._b.block(builtin_form)  # absent from globals at that version; in builtins at this one
        if dicts is not None:
            builtins_: Value = self._b.copy(dicts[1])
        else:
            builtins_ = self._b.load(self._b.add(self._frame, _OBJ.frame_builtins_offset), ty=Ty.L)
        self._guard_exact_shared_dict(builtins_, slow)
        bkeys = self._b.load(self._b.add(builtins_, _OBJ.dict_keys_offset), ty=Ty.L)
        ok_builtins = self._new_cont()
        self._b.jnz(
            self._b.cmp('ceql', self._b.load_u32(self._b.add(bkeys, _OBJ.dictkeys_version_offset)), bver, ty=Ty.W),
            ok_builtins, slow)
        self._b.block(ok_builtins)
        self._global_entry_read(bkeys, bver, entry, out, slow, done, strong=strong)

    def _global_watched_hit(
            self, cell: int, out: Value, done: str, watch: tuple[int, int | None, int | None, int], *,
            strong: bool, miss: str | None = None) -> None:
        # The cell's watched word (docs/55; "Watched globals" in _rt/helpers.cc): the name's value itself, vouched for
        # by a dict watcher - zeroed before the name's value changes - so a hit is one load and the value's kind,
        # which the word's two low bits carry from when the cell filled. Deferred refcounting (3: a function, a
        # class, a module): the object's deferred bit read now, as _Py_TryIncrefCompareStackRef reads it, then pushed
        # tagged with no refcount. Immortal (1): the word is the stackref. Any other object (0), borrowed: a
        # reference taken by try-incref-compare against the cell word itself. `strong` (an inlined body's scratch,
        # where the GC does not look): an owned reference in every case. Anything else - the word empty, the deferred
        # bit gone (interpreter shutdown clears it), the object replaced under the increment - falls through to the
        # versioned cell that follows, the empty word refilled first (a call that runs no Python; throttled) - or,
        # with `miss`, goes there instead (the site's slow path, which reads the versioned words in its helper).
        name_addr, globals_addr, builtins_addr, depth = watch
        ref_addr = cell + 3 * 8
        refill = self._new_cont(cold=True)
        versioned = miss if miss is not None else self._new_cont(cold=True)
        filled, deferred, other, still, immortal, owned, taken = (self._new_cont() for _ in range(7))
        v = self._b.load(Const(ref_addr), ty=Ty.L)
        self._b.jnz(self._b.cmp('cnel', v, 0, ty=Ty.W), filled, refill)

        self._b.block(filled)
        kind = self._b.and_(v, 3)
        # (the second target is the one laid out next: the deferred kind - functions, classes - falls through)
        self._b.jnz(self._b.cmp('cnel', kind, 3, ty=Ty.W), other, deferred)

        self._b.block(deferred)
        obj = self._b.sub(v, 3)
        bits = self._b.load(self._b.add(obj, _OBJ.ob_gc_bits_offset), ty=Ty.W, op='loadub')
        self._b.jnz(self._b.and_(bits, _OBJ.gc_bits_deferred, ty=Ty.W), still, versioned)
        self._b.block(still)
        if strong:
            self._b.incref(obj)
            self._b.store(obj, out, ty=Ty.L)
        else:
            self._b.store(self._b.or_(obj, _OBJ.stackref_tag_deferred), out, ty=Ty.L)
        self._b.jmp(done)

        self._b.block(other)
        self._b.jnz(self._b.cmp('ceql', kind, 1, ty=Ty.W), immortal, owned)

        self._b.block(immortal)
        # (the word is PyStackRef_FromPyObjectImmortal's; an immortal held strongly needs no count either)
        self._b.store(self._b.sub(v, 1) if strong else v, out, ty=Ty.L)
        self._b.jmp(done)

        self._b.block(owned)
        ref = self._b.sr_try_new_compare(self._b.copy(ref_addr), v, strong=True)
        self._b.jnz_nonnull(ref, taken, versioned)
        self._b.block(taken)
        self._b.store(ref, out, ty=Ty.L)
        self._b.jmp(done)

        self._b.block(refill)
        self._sync_sp(depth)  # (the refill may block on a dict's lock: the frame must be GC-consistent)
        if globals_addr is not None:
            self._b.call(
                self._fnptr(self._h['paal_global_watch_refill_in']),
                [(Ty.L, self._b.copy(globals_addr)), (Ty.L, self._b.copy(check.not_none(builtins_addr))),
                 (Ty.L, Const(name_addr)), (Ty.L, Const(cell))], ty=None)
        else:
            self._b.call(
                self._fnptr(self._h['paal_global_watch_refill']),
                [(Ty.L, self._frame), (Ty.L, Const(name_addr)), (Ty.L, Const(cell))], ty=None)
        self._b.jmp(versioned)

        if miss is None:
            self._b.block(versioned)

    def _lower_load_method(self, instr: DecodedInstr, name: str) -> Env:
        # The method form of LOAD_ATTR (owner -- attr, self_or_null) without a cache, in the optimizing tier: CPython's
        # own _Py_LoadAttr_StackRefSteal. A plain method found on the type pushes (function, owner) - no bound method
        # object - which the following CALL's direct path then calls (docs/42); any other attribute pushes (attr, NULL).
        # It steals the owner and writes self_or_null to the slot above it; its C stack refs keep both GC-visible
        # meanwhile. A NULL result is an error, the owner already released. The stackpointer drops below the owner's
        # slot first - one step stricter than CPython, which leaves it visible while the helper may release the owner
        # (the close discipline, docs/42): the helper's own C stack ref is what keeps it visible now.
        depth = instr.stack_depth
        base = self._nlp + depth - 1
        if self._count_generic_ops and self._inline_ctx is None:
            # the generic-op census (docs/54) counts the uncached method-form load too (docs/55)
            self._sync_sp(depth)
            self._b.call(
                self._fnptr(self._h['paal_count_generic_op']),
                [(Ty.L, self._frame), (Ty.L, Const(instr.offset))], ty=None)
        owner = self._b.load(self._slot_addr(base), ty=Ty.L)
        self._sync_sp(depth - 1)
        self._set_instr_ptr(instr)
        attr = check.not_none(self._b.call(
            self._fnptr(self._h['_Py_LoadAttr_StackRefSteal']),
            [(Ty.L, self._tstate), (Ty.L, owner), (Ty.L, Const(id(name))), (Ty.L, self._slot_addr(base + 1))],
            ty=Ty.L,
        ))
        ok = self._new_cont()
        self._b.jnz(self._b.cmp('cnel', attr, _OBJ.stackref_null, ty=Ty.W), ok, self._error_dest(instr, depth - 1))
        self._b.block(ok)
        self._b.store(attr, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(depth + 1)
        return {}

    def _lower_format_simple(self, instr: DecodedInstr) -> Env:
        # FORMAT_SIMPLE (value -- res), CPython's exact-str shortcut (docs/43): format(s) of an exact str is s itself,
        # so the value stays in its slot as the result - no call. Anything else is the generic PyObject_Format.
        depth = instr.stack_depth
        value = self._b.load(self._slot_addr(self._nlp + depth - 1), ty=Ty.L)
        generic = self._new_cont(cold=True)
        after = self._new_cont()
        is_str = self._new_cont()
        tp = self._py_type(self._borrow_obj(value))
        self._b.jnz(self._b.cmp('ceql', tp, _OBJ.unicode_type_addr, ty=Ty.W), is_str, generic)
        self._b.block(is_str)
        self._b.jmp(after)
        self._b.block(generic)
        self._lower_generic(instr)
        self._b.jmp(after)
        self._b.block(after)
        self._sync_sp(depth)
        return {}

    def _lower_store_cache(self, instr: DecodedInstr, entry: StoreAttrEntry) -> Env:
        # STORE_ATTR (value, owner --) planned as CPython's STORE_ATTR_INSTANCE_VALUE / STORE_ATTR_SLOT (docs/43). The
        # helper locks the owner, re-checks the type version (and for inline values: no materialized dict, values
        # valid), publishes the value with a release store, and releases the old value after unlocking. That release
        # can run a __del__, so the frame is synced first - and both window slots must stay valid across it: the
        # collector looks at them. So the value is lent to the helper, not given (docs/66): it takes a reference of its
        # own for the owner, and the frame's is closed afterwards. Given - as ceval gives it, having dropped its stack
        # below both inputs first - the value was the owner's alone while the old one's __del__ ran, and a __del__
        # that stored to the attribute again freed it under the frame slot still showing it. A miss consumes nothing:
        # the generic setattr.
        depth = instr.stack_depth
        base = self._nlp + depth - 2
        value = self._b.load(self._slot_addr(base), ty=Ty.L)
        owner_o = self._borrow_obj(self._b.load(self._slot_addr(base + 1), ty=Ty.L))
        self._sync_sp(depth)
        self._set_instr_ptr(instr)
        helper = 'paal_store_attr_values' if entry.kind == 'values' else 'paal_store_attr_slot'
        stored = check.not_none(self._b.call(
            self._fnptr(self._h[helper]),
            [
                (Ty.L, owner_o),
                (Ty.L, self._b.sr_borrow(value)),
                (Ty.W, Const(entry.version)),
                (Ty.L, Const(entry.offset)),
            ],
            ty=Ty.W,
        ))
        hit = self._new_cont()
        generic = self._new_cont(cold=True)
        after = self._new_cont()
        self._b.jnz(stored, hit, generic)

        self._b.block(hit)
        self._close_slot(base, 'paal_sr_close')      # DECREF_INPUTS: the value (the owner holds its own reference)
        self._close_slot(base + 1, 'paal_sr_close')  # ... and the owner
        self._sync_sp(depth - 2)
        self._b.jmp(after)

        self._b.block(generic)
        if self._cur_region:
            self._flush_carried(depth)
            self._emit_deopt_to_ceval(instr)
        else:
            self._lower_generic(instr)
            self._b.jmp(after)

        self._b.block(after)
        return {}

    def _guard_exact_shared_dict(self, dict_o: Value, miss: str) -> None:
        # PyDict_CheckExact(d) (CPython's guard) and d marked shared (paal's addition, see _lower_global_cache)
        exact = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', self._py_type(dict_o), _OBJ.dict_type_addr, ty=Ty.W), exact, miss)
        self._b.block(exact)
        bits = self._b.load(self._b.add(dict_o, _OBJ.ob_gc_bits_offset), ty=Ty.W, op='loadub')
        shared = self._new_cont()
        self._b.jnz(self._b.and_(bits, _OBJ.gc_bits_shared, ty=Ty.W), shared, miss)
        self._b.block(shared)

    def _global_entry_read(
            self, keys: Value, version: Value, entry: Value, out: Value, miss: str, done: str, *, strong: bool = False,
    ) -> None:
        # the cached entry, if taken in keys at this very version: its value, newly referenced (0 if a writer raced);
        # `strong` for a value held where the GC does not look (an inlined body's scratch, docs/44)
        ok_entry = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', self._b.shr(entry, 32), version, ty=Ty.W), ok_entry, miss)
        self._b.block(ok_entry)
        slot = self._b.add(keys, self._b.and_(entry, 0xFFFF_FFFF))
        val = self._b.load(slot, ty=Ty.L)
        ok_set = self._new_cont()
        self._b.jnz_nonnull(val, ok_set, miss)
        self._b.block(ok_set)
        ref = self._b.sr_try_new_compare(slot, val, strong=strong)
        hit = self._new_cont()
        self._b.jnz_nonnull(ref, hit, miss)
        self._b.block(hit)
        self._b.store(ref, out, ty=Ty.L)
        self._b.jmp(done)

    def _lower_generic(self, instr: DecodedInstr) -> Env:
        # The generic fixed-slot instruction body: load size-1 inputs from localsplus, run the recipe intrinsics, store
        # size-1 outputs back. The default lowering for any op without a bespoke path, and the deopt branch a
        # specialized site falls through to.
        oi = instr.opinfo
        n_in = oi.pops(instr.oparg)
        base = self._nlp + instr.stack_depth - n_in  # localsplus index of the first input/output slot

        if self._count_generic_ops and self._inline_ctx is None:
            # the generic-op census (docs/54): this site ran generic - the frame synced first (the count allocates)
            self._sync_sp(instr.stack_depth)
            self._b.call(
                self._fnptr(self._h['paal_count_generic_op']),
                [(Ty.L, self._frame), (Ty.L, Const(instr.offset))], ty=None)

        # A slot the DSL names `unused` is one the instruction neither reads nor writes: stepped over, like a window.
        # It must be: the walk binds slots by name, and DICT_MERGE has two of them - (callable, unused, unused, dict,
        # ... update) - so the second's value, the call's `*args`, was stored back over the first's, the NULL
        # between the callable and the arguments. CALL_FUNCTION_EX then closed that tuple twice: for a tuple the
        # stack owned - `f(*self.args, **kw)`, not the borrowed `f(*args, **kw)` of a wrapper - a reference too
        # few, each call (docs/62: found by CPython's test_operator under the soak).
        env: Env = {}
        off = 0
        input_slots: dict[str, int] = {}
        for slot in oi.inputs:
            sz = self._slot_extent(slot, instr)
            if sz == 1 and slot_name(slot) != _UNUSED_SLOT:
                # a present single input; size-0 conditionals bind nothing, size>1 windows pass through
                if slot_name(slot) in env:
                    raise UnsupportedError('opinfo', f'{oi.name}: two inputs named {slot_name(slot)!r}')
                env[slot_name(slot)] = self._b.load(self._slot_addr(base + off), ty=Ty.L)
                input_slots[slot_name(slot)] = base + off
            off += sz
        output_slots: dict[str, int] = {}
        off = 0
        for slot in oi.outputs:
            sz = self._slot_extent(slot, instr)
            if sz == 1 and slot_name(slot) != _UNUSED_SLOT:
                if slot_name(slot) in output_slots:
                    raise UnsupportedError('opinfo', f'{oi.name}: two outputs named {slot_name(slot)!r}')
                output_slots[slot_name(slot)] = base + off
            off += sz

        if self._feedback is not None and instr.offset in self._feedback.sites:
            self._emit_feedback(instr, base)

        for intr in oi.recipe:
            if isinstance(intr, (Close, XClose)) and (slot_ix := input_slots.get(intr.ref)) is not None:
                # the close discipline (docs/42; see _close_slot): before an input is closed, its slot takes the
                # output that will live there if already computed - as CPython stores the result first - else NULL
                repl = next((env[o] for o, ix in output_slots.items() if ix == slot_ix and o in env), None)
                self._b.store(repl if repl is not None else self._b.sr_null(), self._slot_addr(slot_ix), ty=Ty.L)
            self._intrinsic(intr, env, instr)

        if oi.terminator:
            # a control op (return/jump/branch): sync to the post-pop depth; _terminate emits the actual terminator.
            self._sync_sp(instr.stack_depth - n_in)
        else:
            off = 0
            for slot in oi.outputs:
                sz = self._slot_extent(slot, instr)
                if sz == 1 and slot_name(slot) != _UNUSED_SLOT:
                    # store present single outputs; skip absent conditionals, pass-through windows and `unused`
                    self._b.store(env[slot_name(slot)], self._slot_addr(base + off), ty=Ty.L)
                off += sz
            self._sync_sp(instr.stack_depth - n_in + oi.pushes(instr.oparg))
        return env

    def _compact_value(self, obj_o: Value, tag: Value) -> Value:
        # The signed machine value of a compact PyLong: (1 - (lv_tag & SIGN_MASK)) * ob_digit[0]. The digit is a 30-bit
        # uint32 loaded zero-extended (loaduw) - never over-read; ob_digit[0] is always allocated (garbage but * sign 0
        # for a zero, whose tag makes sign 0). No shift/mask on the product: a compact digit is < 2**30.
        digit = self._b.load_u32(self._b.add(obj_o, _LONG['digit_offset']))
        sign = self._b.sub(1, self._b.and_(tag, _LONG['sign_mask']))  # 1 - (tag & 3) -> {1, 0, -1}
        return self._b.mul(sign, digit)

    def _lower_specialized_binop(self, instr: DecodedInstr, spec: str) -> Env:
        # A feedback-driven numeric fast path for BINARY_OP (left, right -- res). `spec` is '<kind>:<op>' (int/float,
        # add/sub/mul). Both variants: guard the operand types, unbox both into machine registers, do a single machine
        # op, rebox. Any guard miss falls through to the *generic* BINARY_OP lowering - the inline deopt (same locals,
        # same function, no frame reconstruction). Both variants share the type guard, the reboxed-result handling
        # (steal, DECREF_INPUTS, store, sync), and the error edge; they differ only in the unbox + rebox.
        kind, op = spec.split(':')
        const_rhs = None if kind == 'float' else self._const_rhs.get(instr.offset)
        base = self._nlp + instr.stack_depth - 2  # left at base, right at base+1
        left_o = self._borrow_obj(self._b.load(self._slot_addr(base), ty=Ty.L))
        right_o = self._borrow_obj(self._b.load(self._slot_addr(base + 1), ty=Ty.L))
        type_addr = _PY_INT_ADDR if kind == 'int' else _PY_FLOAT_ADDR

        generic = self._new_cont(cold=True)
        after = self._new_cont()
        # guard each *variable* operand's type; each miss short-circuits to the shared deopt. A folded constant right
        # operand is a known compact int, so it is neither type-guarded nor unboxed.
        self._guard_type(left_o, type_addr, generic)
        if const_rhs is None:
            self._guard_type(right_o, type_addr, generic)

        if kind == 'int':
            res_o = self._int_fast(left_o, right_o, op, generic, const_rhs)  # own compact guard, deopts to `generic`
        else:
            res_o = self._float_fast(left_o, right_o, op, generic)

        self._sync_sp(instr.stack_depth)  # inputs GC-visible across the rebox leaf (MemoryError-only, but a leaf)
        self._set_instr_ptr(instr)
        rebox = 'PyLong_FromSsize_t' if kind == 'int' else 'PyFloat_FromDouble'
        arg_ty = Ty.L if kind == 'int' else Ty.D
        boxed = check.not_none(self._b.call(self._fnptr(self._h[rebox]), [(arg_ty, res_o)], ty=Ty.L))
        fast_ok = self._new_cont()
        # NULL -> handler/exit; inputs live
        self._b.jnz_nonnull(boxed, fast_ok, self._error_dest(instr, instr.stack_depth))
        self._b.block(fast_ok)
        res = self._b.sr_steal(boxed)
        self._close_slot(base, 'paal_sr_close')      # DECREF_INPUTS: left, right owned, no longer needed
        self._close_slot(base + 1, 'paal_sr_close')  # a folded immortal small-int close is a no-op, kept for uniformity
        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - 1)
        self._b.jmp(after)

        self._b.block(generic)
        self._lower_generic(instr)  # the deopt: generic BINARY_OP, storing res at base and syncing to depth-1
        self._b.jmp(after)

        self._b.block(after)
        return {}

    def _borrow_obj(self, ref: Value) -> Value:
        # PyStackRef_AsPyObjectBorrow(ref): recover the PyObject* by masking off the stackref tag bit(s) - a runtime op,
        # expanded to one AND (or nothing, when the ref is known untagged). It assumes the operand is not an embedded
        # tagged int, which holds for every borrowed operand a guard sees.
        return self._b.sr_as_obj_borrow(ref)

    def _py_type(self, obj_o: Value) -> Value:
        # Py_TYPE(obj_o): a plain load of ob_type. Identical to the paal_type shim, inlined as one load - no call.
        return self._b.load(self._b.add(obj_o, _OB_TYPE_OFFSET), ty=Ty.L)

    def _guard_type(self, obj_o: Value, type_addr: int, generic: str) -> None:
        # Guard Py_TYPE(obj_o) == type_addr; on a miss jump to the shared `generic` deopt, else continue in a new block.
        tp = self._py_type(obj_o)
        ok = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', tp, type_addr, ty=Ty.W), ok, generic)
        self._b.block(ok)

    def _int_fast(self, left_o: Value, right_o: Value, op: str, generic: str, const: int | None) -> Value:
        # Compact-int fast path: compact-guard the variable operand(s), unbox -> machine add/sub/mul on Py_ssize_t. A
        # compact pair cannot overflow these ops (values < 2**30), so no overflow deopt. A folded `const` right operand
        # is a known compact int (LOAD_SMALL_INT), so only the left tag is checked and the value is baked, not unboxed.
        tag_l = self._b.load(self._b.add(left_o, _LONG['tag_offset']), ty=Ty.L)
        if const is None:
            tag_r = self._b.load(self._b.add(right_o, _LONG['tag_offset']), ty=Ty.L)
            both_tags: Value = self._b.or_(tag_l, tag_r)
        else:
            both_tags = tag_l
        unbox = self._new_cont()
        self._b.jnz(self._b.cmp('cultl', both_tags, _LONG['both_compact_limit'], ty=Ty.W), unbox, generic)
        self._b.block(unbox)
        val_l = self._compact_value(left_o, tag_l)
        val_r: Value = Const(const) if const is not None else self._compact_value(right_o, tag_r)
        return {'add': self._b.add, 'sub': self._b.sub, 'mul': self._b.mul}[op](val_l, val_r, ty=Ty.L)

    def _float_fast(self, left_o: Value, right_o: Value, op: str, generic: str) -> Value:
        # Float fast path: no compact concept - load both ob_fval doubles and do the machine op.
        val_l = self._b.load(self._b.add(left_o, _FLOAT['fval_offset']), ty=Ty.D)
        val_r = self._b.load(self._b.add(right_o, _FLOAT['fval_offset']), ty=Ty.D)
        return self._float_binop(op, val_l, val_r, generic)

    def _float_binop(self, op: str, vl: Value, vr: Value, generic: str) -> Value:
        # one float op on two doubles, exactly as float's own slot computes it (docs/48). Division misses on a zero
        # divisor (+0.0 or -0.0, as float_div tests it) so the interpreter raises; power is float_pow's plain case
        # (paal_float_pow), NaN meaning another case or an overflow. A miss jumps to `generic` with nothing consumed.
        if op in ('add', 'sub', 'mul'):
            return {'add': self._b.add, 'sub': self._b.sub, 'mul': self._b.mul}[op](vl, vr, ty=Ty.D)
        ok = self._new_cont()
        if op == 'div':
            # nonzero: any bit but the sign set (a 0.0 constant would be a data-section relocation)
            magnitude = self._b.and_(self._b.bits(vr), 0x7FFF_FFFF_FFFF_FFFF)
            self._b.jnz(self._b.cmp('cnel', magnitude, 0, ty=Ty.W), ok, generic)
            self._b.block(ok)
            return self._b.div(vl, vr, ty=Ty.D)
        check.state(op == 'pow', op)
        res = check.not_none(self._b.call(
            self._fnptr(self._h['paal_float_pow']), [(Ty.D, vl), (Ty.D, vr)], ty=Ty.D))
        self._b.jnz(self._b.cmp('cod', res, res, ty=Ty.W), ok, generic)  # ordered: not NaN
        self._b.block(ok)
        return res

    def _lower_specialized_str_compare(self, instr: DecodedInstr, kind: str) -> Env:
        # COMPARE_OP == / != on two strs (docs/54): both guarded exactly str, then _PyUnicode_Equal - C, no Python,
        # no allocation (the bools are immortal) - so `check.equal(a, b)`'s body is pure. A miss is the generic
        # compare; inside a body the inline deopt; in a carried region flush and deopt.
        marker = next(i for i in instr.opinfo.recipe if isinstance(i, CompareOp))
        base = self._nlp + instr.stack_depth - 2
        left_o = self._borrow_obj(self._b.load(self._slot_addr(base), ty=Ty.L))
        right_o = self._borrow_obj(self._b.load(self._slot_addr(base + 1), ty=Ty.L))
        generic = self._new_cont(cold=True)
        after = self._new_cont()
        self._guard_type(left_o, _OBJ.unicode_type_addr, generic)
        self._guard_type(right_o, _OBJ.unicode_type_addr, generic)
        eq = check.not_none(self._b.call(
            self._fnptr(self._h['_PyUnicode_Equal']), [(Ty.L, left_o), (Ty.L, right_o)], ty=Ty.W))
        self._close_slot(base, 'paal_sr_close')      # DECREF_INPUTS: both strs, no longer needed
        self._close_slot(base + 1, 'paal_sr_close')
        res = self._materialize_bool(eq, invert_bit=1 if kind == 'ne' else 0)
        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - 1)
        self._b.jmp(after)

        self._b.block(generic)
        if self._inline_ctx is not None:
            self._b.jmp(self._error_dest(instr, instr.stack_depth))
        elif self._cur_region:
            self._flush_carried(instr.stack_depth)
            self._emit_deopt_to_ceval(instr)
        elif not self._fl_leaves(instr, instr.stack_depth):
            self._lower_compare(instr, marker)
            self._b.jmp(after)

        self._b.block(after)
        return {}

    def _lower_specialized_compare(self, instr: DecodedInstr, mnem: str) -> Env:
        # A feedback-driven compact-int fast path for COMPARE_OP (left, right -- bool). Guard both int + both compact,
        # unbox, and do a single signed machine compare (`mnem`, e.g. csltl for `<`); the 0/1 flag materializes Py_True/
        # Py_False. An int comparison's result is a bool whether or not oparg&16 (the coerce bit), so this matches the
        # generic op. Nothing here runs Python or allocates (Py_True/False are immortal), so no safepoint / error edge.
        # A guard miss deopts to the generic _lower_compare (same localsplus, same function).
        marker = next(i for i in instr.opinfo.recipe if isinstance(i, CompareOp))
        const_rhs = self._const_rhs.get(instr.offset)
        base = self._nlp + instr.stack_depth - 2  # left at base, right at base+1
        left_o = self._borrow_obj(self._b.load(self._slot_addr(base), ty=Ty.L))
        right_o = self._borrow_obj(self._b.load(self._slot_addr(base + 1), ty=Ty.L))

        generic = self._new_cont(cold=True)
        after = self._new_cont()
        # guard the variable operand(s) are int; a folded constant right operand is a known compact int.
        self._guard_type(left_o, _PY_INT_ADDR, generic)
        if const_rhs is None:
            self._guard_type(right_o, _PY_INT_ADDR, generic)

        tag_l = self._b.load(self._b.add(left_o, _LONG['tag_offset']), ty=Ty.L)
        if const_rhs is None:
            tag_r = self._b.load(self._b.add(right_o, _LONG['tag_offset']), ty=Ty.L)
            both_tags: Value = self._b.or_(tag_l, tag_r)
        else:
            both_tags = tag_l
        unbox = self._new_cont()
        self._b.jnz(self._b.cmp('cultl', both_tags, _LONG['both_compact_limit'], ty=Ty.W), unbox, generic)

        self._b.block(unbox)
        val_r: Value = Const(const_rhs) if const_rhs is not None else self._compact_value(right_o, tag_r)
        flag = self._b.cmp(mnem, self._compact_value(left_o, tag_l), val_r, ty=Ty.W)
        self._close_slot(base, 'paal_sr_close')      # DECREF_INPUTS: both ints owned, no longer needed
        self._close_slot(base + 1, 'paal_sr_close')
        res = self._materialize_bool(flag, invert_bit=0)
        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - 1)
        self._b.jmp(after)

        self._b.block(generic)
        if not self._fl_leaves(instr, instr.stack_depth):
            self._lower_compare(instr, marker)  # the deopt: generic COMPARE_OP, storing res at base, syncing to depth-1
            self._b.jmp(after)

        self._b.block(after)
        return {}

    def _emit_feedback(self, instr: DecodedInstr, base: int) -> None:
        # Record each size-1 input operand's type into this site's feedback words, in stack order (the same slots the
        # input walk above loads). Pure: borrow and Py_TYPE touch no refcount and run no Python, so no safepoint
        # (sync_sp / instr_ptr) is needed, and this writes only to the private feedback buffer, never to localsplus, so
        # it cannot affect the program's result. (The one call on it - a type noted as a word first takes it,
        # _note_feedback_type - is held to the same: see there.)
        site = check.not_none(self._feedback).sites[instr.offset]
        if site.bimorphic:  # one operand, up to two types (docs/43)
            self._emit_feedback_bimorphic(base, site.word_base)
            return
        off = 0
        k = 0
        for slot in instr.opinfo.inputs:
            sz = self._slot_extent(slot, instr)
            if sz == 1:
                self._emit_feedback_operand(base + off, site.word_base + k)
                k += 1
            off += sz

    def _note_feedback_type(self, tp: Value) -> None:
        # A type's address is about to be stored into a feedback word for the first time (docs/63): the runtime notes
        # the type - `tp`, whatever kind its low bits carry - so that a readout can resolve the address later without
        # dereferencing it, or looking for it among every live class. Taken once or twice per word in the code's
        # life. The helper is held to what this path is: it takes a lock without letting go of the thread state,
        # allocates no object and runs no Python - nothing a collection could start from - so the frame need not be
        # at a safepoint for it.
        self._b.call(self._fnptr(self._h['paal_feedback_note_type']), [(Ty.L, tp)], ty=None)

    def _emit_feedback_bimorphic(self, slot_index: int, word_index: int) -> None:
        # Up to two types for one operand (docs/43): the first word takes the first type seen, the second word the
        # second; a third distinct type marks the second word POLYMORPHIC. Same discipline as the one-word machine:
        # borrowed type pointers, no refcount, no Python, only the private buffer written.
        fb = check.not_none(self._feedback)
        w0 = self._b.copy(fb.word_addr(word_index))
        w1 = self._b.copy(fb.word_addr(word_index + 1))
        obj = self._borrow_obj(self._b.load(self._slot_addr(slot_index), ty=Ty.L))
        tp_ = self._py_type(obj)
        # a receiver that is itself a class records itself, tagged (docs/52), so the planner can plan its attribute
        # - branch-free: the type's word, plus the difference to the tagged class when the type-subclass flag is set
        flags = self._b.load(self._b.add(tp_, _TYPE['flags_offset']), ty=Ty.L)
        is_type = self._b.cmp('cnel', self._b.and_(flags, _TYPE['type_subclass_flag']), 0, ty=Ty.L)
        tp = self._b.add(tp_, self._b.mul(self._b.sub(self._b.or_(obj, CLASS_RECEIVER_BIT), tp_), is_type))
        done = self._new_cont()
        first_unset = self._new_cont()
        first_set = self._new_cont()
        second = self._new_cont()
        second_unset = self._new_cont()
        second_set = self._new_cont()
        third = self._new_cont()
        cur0 = self._b.load(w0, ty=Ty.L)
        self._b.jnz(self._b.cmp('ceql', cur0, 0, ty=Ty.W), first_unset, first_set)
        self._b.block(first_unset)
        self._note_feedback_type(tp)
        self._b.store(tp, w0, ty=Ty.L)
        self._b.jmp(done)
        self._b.block(first_set)
        self._b.jnz(self._b.cmp('ceql', cur0, tp, ty=Ty.W), done, second)
        self._b.block(second)
        cur1 = self._b.load(w1, ty=Ty.L)
        self._b.jnz(self._b.cmp('ceql', cur1, 0, ty=Ty.W), second_unset, second_set)
        self._b.block(second_unset)
        self._note_feedback_type(tp)
        self._b.store(tp, w1, ty=Ty.L)
        self._b.jmp(done)
        self._b.block(second_set)
        self._b.jnz(self._b.cmp('ceql', cur1, tp, ty=Ty.W), done, third)
        self._b.block(third)
        self._b.store(POLYMORPHIC, w1, ty=Ty.L)
        self._b.jmp(done)
        self._b.block(done)

    def _emit_feedback_callee(self, slot_index: int, word_index: int) -> None:
        # A CALL site's callee (docs/43): the callable's __code__ when it is a plain function, the class itself when it
        # is a class whose metaclass is exactly type (docs/45), else POLYMORPHIC - the same monomorphic-or-polymorphic
        # state machine as an operand type. A few loads and compares; no refcount.
        word = self._b.copy(check.not_none(self._feedback).word_addr(word_index))
        callable_o = self._borrow_obj(self._b.load(self._slot_addr(slot_index), ty=Ty.L))
        is_func = self._new_cont()
        not_func = self._new_cont()
        is_class = self._new_cont()
        not_class = self._new_cont()
        is_builtin = self._new_cont()
        not_builtin = self._new_cont()
        is_method = self._new_cont()
        not_method = self._new_cont()
        done = self._new_cont()
        tp = self._py_type(callable_o)
        self._b.jnz(self._b.cmp('ceql', tp, _OBJ.function_type_addr, ty=Ty.W), is_func, not_func)
        self._b.block(not_func)
        self._b.jnz(self._b.cmp('ceql', tp, _OBJ.type_type_addr, ty=Ty.W), is_class, not_class)
        self._b.block(not_class)
        # a builtin function (len, isinstance, ...; docs/50): the callable itself, marked (BUILTIN_BIT) - resolved only
        # against the builtins the reader knows, by address; never mistaken for a function not compiled yet
        self._b.jnz(self._b.cmp('ceql', tp, _OBJ.builtin_function_type_addr, ty=Ty.W), is_builtin, not_builtin)
        self._b.block(not_builtin)
        # a bound method of a plain function (docs/50): the function's code, marked (BOUND_METHOD_BIT)
        self._b.jnz(self._b.cmp('ceql', tp, _OBJ.method_type_addr, ty=Ty.W), is_method, not_method)
        self._b.block(not_method)
        # anything else - a weakref, a callable instance (docs/53): its type, marked (INSTANCE_BITS), the same machine
        self._record_callee(word, self._b.or_(tp, INSTANCE_BITS), done, a_type=True)
        self._b.block(is_method)
        im_func = self._b.load(self._b.add(callable_o, _OBJ.method_func_offset), ty=Ty.L)
        func_is_func = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', self._py_type(im_func), _OBJ.function_type_addr, ty=Ty.W), func_is_func,
                    not_method)
        self._b.block(func_is_func)
        self._record_callee(
            word, self._b.or_(self._b.load(self._b.add(im_func, _OBJ.function_code_offset), ty=Ty.L), BOUND_METHOD_BIT),
            done)
        self._b.block(is_func)
        self._record_callee(word, self._b.load(self._b.add(callable_o, _OBJ.function_code_offset), ty=Ty.L), done)
        self._b.block(is_class)
        self._record_callee(word, callable_o, done, a_type=True)
        self._b.block(is_builtin)
        # its PyMethodDef, not the object (docs/54): a bound builtin method (`d.get`) is made fresh at each read, so
        # its address made the site polymorphic by allocator luck; the method definition is the one static thing
        self._record_callee(
            word, self._b.or_(self._b.load(self._b.add(callable_o, _OBJ.cfunction_ml_offset), ty=Ty.L), BUILTIN_BIT),
            done)
        self._b.block(done)

    def _record_callee(self, word: Value, value: Value, done: str, *, a_type: bool = False) -> None:
        # the first value seen is recorded; a different one later makes the site POLYMORPHIC. `a_type`: the value is a
        # type's address (a class called, a callable instance's type), which a readout resolves as one
        record = self._new_cont()
        poly = self._new_cont()
        cur = self._b.load(word, ty=Ty.L)
        self._b.jnz(self._b.cmp('ceql', cur, 0, ty=Ty.W), record, poly)
        self._b.block(record)
        if a_type:
            self._note_feedback_type(value)
        self._b.store(value, word, ty=Ty.L)
        self._b.jmp(done)
        self._b.block(poly)  # seen before: keep it if the same, else polymorphic
        differs = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', cur, value, ty=Ty.W), done, differs)
        self._b.block(differs)
        self._b.store(POLYMORPHIC, word, ty=Ty.L)
        self._b.jmp(done)

    def _emit_feedback_operand(self, slot_index: int, word_index: int) -> None:
        # Observe localsplus[slot_index]'s type into feedback word `word_index`, advancing a monomorphic-or-polymorphic
        # state machine: 0 (unobserved) -> the type; same type -> unchanged; a different type -> POLYMORPHIC (1).
        word = self._b.copy(check.not_none(self._feedback).word_addr(word_index))  # baked-in immediate address
        ref = self._b.load(self._slot_addr(slot_index), ty=Ty.L)
        obj = self._borrow_obj(ref)
        tp = self._py_type(obj)

        cur = self._b.load(word, ty=Ty.L)
        write = self._new_cont()
        seen = self._new_cont()
        poly = self._new_cont()
        done = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', cur, 0, ty=Ty.W), write, seen)  # unobserved -> record the type
        self._b.block(write)
        self._note_feedback_type(tp)
        self._b.store(tp, word, ty=Ty.L)
        self._b.jmp(done)
        self._b.block(seen)
        self._b.jnz(self._b.cmp('ceql', cur, tp, ty=Ty.W), done, poly)  # same type -> keep; else -> polymorphic
        self._b.block(poly)
        self._b.store(POLYMORPHIC, word, ty=Ty.L)
        self._b.jmp(done)
        self._b.block(done)

    def _lower_builtin_call(self, instr: DecodedInstr, bc: BuiltinCall) -> Env:
        # CALL of a builtin recorded by feedback (docs/50): CPython's CALL_ISINSTANCE / CALL_LEN. The callable exactly
        # the planned builtin, no self; then the builtin's work inline for the common shapes and through its own C
        # function for the rest, the window [callable, NULL, args...] live until the result is made (the call's error
        # contract: an error leaves the inputs for frame teardown). Any guard miss is the ordinary call.
        # And the builtin classes and objects whose call is one C step (docs/55): type(x), bool(x), weakref.ref(x), a
        # weakref called, object.__init__ reached through super() - each by the identity the plan names.
        n_in = 2 + instr.oparg
        depth = instr.stack_depth
        base = self._nlp + depth - n_in
        callable_o = self._borrow_obj(self._b.load(self._slot_addr(base), ty=Ty.L))
        miss = self._new_cont(cold=True)
        after = self._new_cont()
        same = self._new_cont()
        if bc.kind == 'weakref_call':
            # (the callable an instance of exactly weakref.ref - a subclass could define __call__)
            self._b.jnz(self._b.cmp('ceql', self._py_type(callable_o), bc.func_addr, ty=Ty.W), same, miss)
        else:
            self._b.jnz(self._b.cmp('ceql', callable_o, bc.func_addr, ty=Ty.W), same, miss)
        self._b.block(same)
        no_self = self._new_cont()
        self_null = self._b.sr_is_null(self._b.load(self._slot_addr(base + 1), ty=Ty.L))
        if bc.kind == 'object_init':  # (the one shape with a self: the method pair a super() lookup pushed)
            self._b.jnz(self_null, miss, no_self)
        else:
            self._b.jnz(self_null, no_self, miss)
        self._b.block(no_self)
        self._sync_sp(depth)  # the C paths may run Python; the closes below may run a finalizer
        self._set_instr_ptr(instr)
        scratch = check.not_none(self._builtin_scratch)
        met = self._new_cont()
        res: Value
        if bc.kind == 'isinstance':
            self._builtin_isinstance(instr, bc, base, scratch, met)
            self._b.block(met)
            res = self._materialize_bool(self._b.load(scratch, ty=Ty.L), invert_bit=0)
        elif bc.kind == 'type1':
            # type(x): CPython's CALL_TYPE_1 - the argument's type, newly referenced
            arg = self._borrow_obj(self._b.load(self._slot_addr(base + 2), ty=Ty.L))
            res = self._b.sr_new(self._py_type(arg))
        elif bc.kind == 'object_init':
            # object.__init__(self) with no arguments: object_init accepts and does nothing - None
            res = self._b.sr_immortal(id(None))
        elif bc.kind == 'weakref_call':
            # r(): PyWeakref_GetRef - the referent or None, C, no Python (docs/53; here outside an inlined body)
            got = check.not_none(self._b.call(
                self._fnptr(self._h['paal_weakref_call']), [(Ty.L, callable_o)], ty=Ty.L))
            res = self._b.sr_steal(got)
        elif bc.kind == 'weakref_new':
            # weakref.ref(x): what the class's __new__ does with one argument - PyWeakref_NewRef(x, NULL), its
            # TypeError for an object that cannot be referenced included - without the argument tuple or the two
            # parses of it (tp_new's and tp_init's)
            arg = self._borrow_obj(self._b.load(self._slot_addr(base + 2), ty=Ty.L))
            made_ref = check.not_none(self._b.call(
                self._fnptr(self._h['PyWeakref_NewRef']), [(Ty.L, arg), (Ty.L, Const(0))], ty=Ty.L))
            got_ref = self._new_cont()
            self._b.jnz_nonnull(made_ref, got_ref, self._error_dest(instr, depth))
            self._b.block(got_ref)
            res = self._b.sr_steal(made_ref)
        elif bc.kind == 'bool1':
            # bool(x): PyObject_IsTrue, as bool's own constructor decides it (it may run a __bool__ or __len__)
            arg = self._borrow_obj(self._b.load(self._slot_addr(base + 2), ty=Ty.L))
            truth = check.not_none(self._b.call(self._fnptr(self._h['PyObject_IsTrue']), [(Ty.L, arg)], ty=Ty.W))
            decided = self._new_cont()
            self._b.jnz(self._b.cmp('csltw', truth, 0, ty=Ty.W), self._error_dest(instr, depth), decided)
            self._b.block(decided)
            res = self._materialize_bool(truth, invert_bit=0)
        else:
            self._builtin_len(instr, base, scratch, met)
            self._b.block(met)
            boxed = check.not_none(self._b.call(
                self._fnptr(self._h['PyLong_FromSsize_t']), [(Ty.L, self._b.load(scratch, ty=Ty.L))], ty=Ty.L))
            made = self._new_cont()
            self._b.jnz_nonnull(boxed, made, self._error_dest(instr, depth))
            self._b.block(made)
            res = self._b.sr_steal(boxed)
        self._close_slot(base, 'paal_sr_close')       # DECREF_INPUTS: the builtin
        self._close_slot(base + 1, 'paal_sr_xclose')  # the NULL self
        for k in range(instr.oparg):
            self._close_slot(base + 2 + k, 'paal_sr_close')
        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(depth - n_in + 1)
        self._post_call_monitoring_check(instr, depth - n_in + 1)
        self._b.jmp(after)

        self._b.block(miss)
        self._lower_call(instr, record=False)
        self._b.jmp(after)
        self._b.block(after)
        return {}

    def _builtin_isinstance(
            self,
            instr: DecodedInstr,
            bc: BuiltinCall,
            base: int,
            scratch: Temp,
            met: str,
            *,
            remembered_only: bool = False,
    ) -> None:
        # isinstance(inst, cls) as PyObject_IsInstance decides it, its usual answers inline: the exact type (true,
        # whatever cls is); for a plain class (its metaclass exactly type, so no __instancecheck__), true when
        # PyType_IsSubtype - an mro scan in C, no Python - finds it a base, and false when the instance's type is one
        # whose __class__ is object's own (remembered by type and version in paal_plain_class_cache: the fallback that
        # could still say yes cannot). Anything else is the full check, paal_isinstance, which also fills that table.
        # The 0/1 answer meets in `scratch`.
        inst = self._borrow_obj(self._b.load(self._slot_addr(base + 2), ty=Ty.L))
        cls = self._borrow_obj(self._b.load(self._slot_addr(base + 3), ty=Ty.L))
        tp = self._py_type(inst)
        yes = self._new_cont()
        no = self._new_cont()
        not_exact = self._new_cont()
        plain = self._new_cont()
        not_sub = self._new_cont()
        known = self._new_cont()
        full = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', tp, cls, ty=Ty.W), yes, not_exact)
        self._b.block(not_exact)
        self._b.jnz(self._b.cmp('ceql', self._py_type(cls), _OBJ.type_type_addr, ty=Ty.W), plain, full)
        self._b.block(plain)
        sub = check.not_none(self._b.call(self._fnptr(self._h['PyType_IsSubtype']), [(Ty.L, tp), (Ty.L, cls)], ty=Ty.W))
        self._b.jnz(sub, yes, not_sub)
        self._b.block(not_sub)
        # (the table's index: a multiplicative hash of the type's address, as paal_plain_class_index - docs/55)
        slot = self._b.shr(self._b.mul(tp, _PLAIN_CLASS_HASH), 64 - _PLAIN_CLASS_BITS)
        entry = self._b.add(self._h['paal_plain_class_cache'], self._b.mul(slot, 16))
        self._b.jnz(self._b.cmp('ceql', self._b.load(entry, ty=Ty.L), tp, ty=Ty.W), known, full)
        self._b.block(known)
        cached_version = self._b.load_u32(self._b.add(entry, 8))
        version = self._b.load_u32(self._b.add(tp, _TYPE['version_offset']))
        self._b.jnz(self._b.cmp('ceqw', cached_version, version, ty=Ty.W), no, full)
        self._b.block(yes)
        self._b.store(1, scratch, ty=Ty.L)
        self._b.jmp(met)
        self._b.block(no)
        self._b.store(0, scratch, ty=Ty.L)
        self._b.jmp(met)
        self._b.block(full)
        if remembered_only:
            # inside a body (docs/62): only what is known without running Python; -1 - not known - leaves through
            # the same exit as an error, which in a body is the inline deopt
            r = check.not_none(self._b.call(
                self._fnptr(self._h['paal_isinstance_remembered']), [(Ty.L, inst), (Ty.L, cls)], ty=Ty.W))
        elif bc.abc_meta_addr:
            # an ABC's __instancecheck__ without its Python frame (docs/54), else paal_isinstance
            r = check.not_none(self._b.call(
                self._fnptr(self._h['paal_isinstance_abc']),
                [(Ty.L, inst), (Ty.L, cls), (Ty.L, self._b.copy(bc.abc_meta_addr)),
                 (Ty.W, Const(bc.abc_meta_version)), (Ty.L, self._b.copy(bc.abc_check_addr))],
                ty=Ty.W))
        else:
            r = check.not_none(self._b.call(
                self._fnptr(self._h['paal_isinstance']), [(Ty.L, inst), (Ty.L, cls)], ty=Ty.W))
        ok = self._new_cont()
        self._b.jnz(self._b.cmp('csltw', r, 0, ty=Ty.W), self._error_dest(instr, instr.stack_depth), ok)
        self._b.block(ok)
        self._b.store(self._b.cmp('cnew', r, 0, ty=Ty.L), scratch, ty=Ty.L)
        self._b.jmp(met)

    def _builtin_len(self, instr: DecodedInstr, base: int, scratch: Temp, met: str) -> None:
        # len(x) for the exact builtin containers from their size fields - as their own sq_length / mp_length read
        # them - and PyObject_Size (which may run a __len__) for anything else. The Py_ssize_t meets in `scratch`.
        arg = self._borrow_obj(self._b.load(self._slot_addr(base + 2), ty=Ty.L))
        tp = self._py_type(arg)
        fields = [
            (_OBJ.list_type_addr, _OBJ.var_size_offset),
            (_OBJ.tuple_type_addr, _OBJ.var_size_offset),
            (_OBJ.unicode_type_addr, _OBJ.unicode_length_offset),
            (_OBJ.dict_type_addr, _OBJ.dict_used_offset),
            (_OBJ.bytes_type_addr, _OBJ.var_size_offset),
            (_OBJ.bytearray_type_addr, _OBJ.var_size_offset),
        ]
        for type_addr, offset in fields:
            hit = self._new_cont()
            nxt = self._new_cont()
            self._b.jnz(self._b.cmp('ceql', tp, type_addr, ty=Ty.W), hit, nxt)
            self._b.block(hit)
            self._b.store(self._b.load(self._b.add(arg, offset), ty=Ty.L), scratch, ty=Ty.L)
            self._b.jmp(met)
            self._b.block(nxt)
        n = check.not_none(self._b.call(self._fnptr(self._h['PyObject_Size']), [(Ty.L, arg)], ty=Ty.L))
        ok = self._new_cont()
        self._b.jnz(self._b.cmp('csltl', n, 0, ty=Ty.W), self._error_dest(instr, instr.stack_depth), ok)
        self._b.block(ok)
        self._b.store(n, scratch, ty=Ty.L)
        self._b.jmp(met)

    def _lower_record_ctor(self, instr: DecodedInstr, ctor: RecordCtor) -> Env:
        # CALL constructing a NamedTuple directly (docs/45): the callable exactly the planned class at the planned
        # version (so its __new__ is still the planned function), no self, then paal_new_tuple_record - which checks the
        # rest and builds the instance as tuple_subtype_new does. PAAL_NOT_HANDLED, or any guard missing, is the
        # ordinary call; NULL is an error with the window intact.
        n_in = 2 + instr.oparg
        base = self._nlp + instr.stack_depth - n_in
        cls = self._borrow_obj(self._b.load(self._slot_addr(base), ty=Ty.L))
        miss = self._new_cont(cold=True)
        after = self._new_cont()
        same = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', cls, ctor.type_addr, ty=Ty.W), same, miss)
        self._b.block(same)
        no_self = self._new_cont()
        self._b.jnz(self._b.sr_is_null(self._b.load(self._slot_addr(base + 1), ty=Ty.L)), no_self, miss)
        self._b.block(no_self)
        vt = self._b.load_u32(self._b.add(cls, _TYPE['version_offset']))
        current = self._new_cont()
        self._b.jnz(self._b.cmp('ceqw', vt, ctor.version, ty=Ty.W), current, miss)
        self._b.block(current)
        self._sync_sp(instr.stack_depth)  # (allocation may collect: the window GC-visible)
        self._set_instr_ptr(instr)
        if ctor.kind == 'dataclass':
            res = check.not_none(self._b.call(
                self._fnptr(self._h['paal_new_dataclass']),
                [(Ty.L, cls), (Ty.L, self._slot_addr(base + 2)), (Ty.L, Const(ctor.nfields)),
                 (Ty.L, Const(ctor.stores_addr)), (Ty.L, Const(ctor.new_fn_addr)), (Ty.L, Const(ctor.new_code_addr)),
                 (Ty.L, Const(ctor.cell_addr))],
                ty=Ty.L))
        else:
            cell = check.not_none(self._all_global_cells).addr(record_ctor_key(instr.offset))
            res = check.not_none(self._b.call(
                self._fnptr(self._h['paal_new_tuple_record']),
                [(Ty.L, cls), (Ty.L, self._slot_addr(base + 2)), (Ty.L, Const(ctor.nfields)),
                 (Ty.L, Const(ctor.new_fn_addr)), (Ty.L, Const(ctor.new_code_addr)), (Ty.L, Const(cell))],
                ty=Ty.L))
        handled = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', res, 1, ty=Ty.L), miss, handled)  # PAAL_NOT_HANDLED
        self._b.block(handled)
        made = self._new_cont()
        self._b.jnz_nonnull(res, made, self._error_dest(instr, instr.stack_depth))
        self._b.block(made)
        self._close_slot(base, 'paal_sr_close')       # DECREF_INPUTS: the class
        self._close_slot(base + 1, 'paal_sr_xclose')  # the NULL self
        for k in range(instr.oparg):
            self._close_slot(base + 2 + k, 'paal_sr_close')  # the field values (the instance took its own references)
        self._b.store(self._b.sr_steal(res), self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - n_in + 1)
        self._b.jmp(after)

        self._b.block(miss)
        self._lower_call(instr, record=False)
        self._b.jmp(after)
        self._b.block(after)
        return {}

    def _lower_ctor_splice(self, instr: DecodedInstr, plan: InlinePlan, *, kw: bool) -> Env:
        # `Cls(args)` constructed in place (docs/54): when the callable is the planned class at its version, allocate
        # the instance (the class's own tp_alloc; a fresh object, GC-tracked, nothing of __init__ run), bind it owned
        # as the body's self and the arguments as borrows by the plan's slots, splice __init__'s body - its stores
        # into self planned, a miss anywhere the inline deopt, which releases the half-built instance (no finalizer:
        # the runtime checked) and re-runs the call in the interpreter - then the instance is the result and the
        # window is consumed. Anything else is the general call.
        n_in = plan.n_in
        depth = instr.stack_depth
        base = self._nlp + depth - n_in
        scratch = self._plan_scratch[id(plan)]
        callable_o = self._borrow_obj(self._b.load(self._slot_addr(base), ty=Ty.L))
        same_class, same_version, generic, after = (self._new_cont() for _ in range(4))
        self._b.jnz(self._b.cmp('ceql', callable_o, plan.ctor_class_addr, ty=Ty.W), same_class, generic)
        self._b.block(same_class)
        vt = self._b.load_u32(self._b.copy(plan.ctor_class_addr + _TYPE['version_offset']))
        self._b.jnz(self._b.cmp('ceqw', vt, plan.ctor_class_version, ty=Ty.W), same_version, generic)
        self._b.block(same_version)
        self._guard_function_version(plan, self._b.copy(plan.func_addr), generic)  # (__init__ as it was made)
        self._sync_sp(depth)  # the allocation can collect
        self._set_instr_ptr(instr)
        obj = check.not_none(self._b.call(
            self._fnptr(self._h['paal_alloc_instance']), [(Ty.L, self._b.copy(plan.ctor_class_addr))], ty=Ty.L))
        bind = self._new_cont()
        self._b.jnz_nonnull(obj, bind, self._error_dest(instr, depth))  # (MemoryError: the window stays for teardown)
        self._b.block(bind)
        self._b.store(self._b.sr_steal(obj), scratch, ty=Ty.L)  # self: owned by the body's local 0
        for j, slot in enumerate(plan.ctor_arg_slots):
            src = self._b.load(self._slot_addr(base + 2 + slot), ty=Ty.L)
            self._b.store(self._b.sr_borrow(src), self._b.add(scratch, (1 + j) * 8), ty=Ty.L)
        for i in range(plan.argcount, plan.callee_nlocalsplus):  # the body's own locals: unbound at entry
            self._b.store(self._b.sr_null(), self._b.add(scratch, i * 8), ty=Ty.L)
        body_result = self._lower_inline_body(instr, plan, scratch)
        if isinstance(body_result, _Unboxed):
            raise TypeError('a constructor body forwarded an unboxed result')
        self._b.sr_xclose(body_result)  # __init__'s None
        for i in sorted(plan.rebound_locals()):  # (never 0: the plan refused a body rebinding self)
            self._b.sr_xclose(self._b.load(self._b.add(scratch, i * 8), ty=Ty.L))
        result = self._b.load(scratch, ty=Ty.L)  # the instance, owned: the result
        self._close_slot(base, 'paal_sr_close')       # DECREF_INPUTS: the class
        self._close_slot(base + 1, 'paal_sr_xclose')  # the NULL self_or_null
        for k in range(instr.oparg):
            self._close_slot(base + 2 + k, 'paal_sr_close')  # the arguments (the instance took its own references)
        if kw:
            self._close_slot(base + 2 + instr.oparg, 'paal_sr_close')  # the kwnames tuple
        self._b.store(result, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(depth - n_in + 1)
        self._b.jmp(after)

        self._b.block(generic)
        self._lower_call(instr, kw=kw, record=False)
        self._b.jmp(after)
        self._b.block(after)
        return {}

    def _inline_store_attr(self, instr: DecodedInstr, entry: StoreAttrEntry) -> None:
        # STORE_ATTR inside a constructor body (docs/54): a store into the fresh self through the planned cache
        # (CPython's STORE_ATTR_INSTANCE_VALUE / _SLOT), the value's reference duplicated for the instance to own (a
        # body's values may be borrows of the caller's window). A miss is the inline deopt, the duplicate released.
        depth = instr.stack_depth
        base = self._nlp + depth - 2
        value = self._b.sr_dup(self._b.load(self._slot_addr(base), ty=Ty.L))
        owner_o = self._borrow_obj(self._b.load(self._slot_addr(base + 1), ty=Ty.L))
        self._sync_sp(depth)
        helper = 'paal_store_attr_values' if entry.kind == 'values' else 'paal_store_attr_slot'
        stored = check.not_none(self._b.call(
            self._fnptr(self._h[helper]),
            [(Ty.L, owner_o), (Ty.L, value), (Ty.W, Const(entry.version)), (Ty.L, Const(entry.offset))],
            ty=Ty.W,
        ))
        hit = self._new_cont()
        miss = self._new_cont(cold=True)
        self._b.jnz(stored, hit, miss)
        self._b.block(miss)
        self._b.sr_close(value)
        self._b.jmp(self._error_dest(instr, depth))
        self._b.block(hit)
        self._close_slot(base, 'paal_sr_xclose')      # the body's own reference to the value (a borrow: nothing)
        self._close_slot(base + 1, 'paal_sr_xclose')  # the owner (self, borrowed from local 0)
        self._sync_sp(depth - 2)

    def _lower_known_call(self, instr: DecodedInstr, kc: KnownCall, base: int, n_in: int) -> Env:
        # A CALL whose callee the plan pinned (docs/54). When the callable is that function - its type, then its code
        # - and the self slot is NULL or a self as the plan expected (so the arguments are exactly the parameters),
        # paal_call_known pushes the frame and runs it through the pinned code state: no dispatch, no code-state
        # lookup. Anything else is the general call. Both paths consume the window and leave the result in the
        # callable's slot; the error contract is paal_call_py's.
        # With parameters left to their defaults - or a self slot that is not what the exact plan expected, which
        # is the same thing seen from the other side - the function and its code still guarded, the frame is pushed
        # by paal_call_known_defaults (docs/55), which reads the self slot and fills the rest from __defaults__.
        oparg = instr.oparg
        callable_o = self._borrow_obj(self._b.load(self._slot_addr(base), ty=Ty.L))
        is_func, is_code, known, after = (self._new_cont() for _ in range(4))
        generic = self._new_cont(cold=True)  # (one callee by the site's feedback: the general call is rare)
        exact = kc.expected_self >= 0
        defaults = self._new_cont(cold=exact)
        self._b.jnz(self._b.cmp('ceql', self._py_type(callable_o), _OBJ.function_type_addr, ty=Ty.W), is_func, generic)
        self._b.block(is_func)
        code = self._b.load(self._b.add(callable_o, _OBJ.function_code_offset), ty=Ty.L)
        self._b.jnz(self._b.cmp('ceql', code, kc.code_addr, ty=Ty.W), is_code if exact else defaults, generic)
        arms: list[tuple[str, str, int | None]] = []
        if exact:
            self._b.block(is_code)
            # (a NULL stackref is the null BITS - the deferred tag on a free-threaded build - not zero: docs/54)
            self_null = self._b.cmp(
                'ceql', self._b.load(self._slot_addr(base + 1), ty=Ty.L), self._b.sr_null(), ty=Ty.W)
            self._b.jnz(self._b.cmp('ceqw', self_null, 1 - kc.expected_self, ty=Ty.W), known, defaults)
            arms.append((known, 'paal_call_known', kc.state_addr))
        arms += [(defaults, 'paal_call_known_defaults', kc.state_addr), (generic, 'paal_call_py', None)]
        for label, helper, pinned in arms:
            self._b.block(label)
            extra = [(Ty.L, self._b.copy(pinned))] if pinned is not None else []  # (the code state, in this block)
            res_o = check.not_none(self._b.call(
                self._fnptr(self._h[helper]),
                [(Ty.L, self._tstate), (Ty.L, self._frame), (Ty.L, self._slot_addr(base)), (Ty.W, Const(oparg)),
                 *extra],
                ty=Ty.L,
            ))
            cont = self._new_cont()
            self._b.jnz_nonnull(res_o, cont, self._error_dest(instr, instr.stack_depth - n_in))
            self._b.block(cont)
            self._b.store(self._b.sr_steal(res_o), self._slot_addr(base), ty=Ty.L)
            self._b.jmp(after)
        self._b.block(after)
        res = self._b.load(self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - n_in + 1)
        self._post_call_monitoring_check(instr, instr.stack_depth - n_in + 1)
        return {'res': res}

    def _lower_call(self, instr: DecodedInstr, *, kw: bool = False, record: bool = True) -> Env:
        if record and not kw and (ctor := self._record_ctors.get(instr.offset)) is not None and \
                self._inline_ctx is None:
            return self._lower_record_ctor(instr, ctor)
        if record and not kw and (bc := self._builtin_calls.get(instr.offset)) is not None and \
                self._inline_ctx is None:
            return self._lower_builtin_call(instr, bc)
        # CALL's bespoke path (kw=True for CALL_KW). The window is [callable, self_or_null, args[oparg] (, kwnames)] at
        # localsplus[base..]. paal_call[_kw] reads it in place and vectorcalls (leaving the inputs live); on success we
        # steal the result and close callable + self_or_null + each arg (+ kwnames), then push the result over the
        # callable's slot. On error we leave the inputs live for frame teardown (the binary-op error contract).
        oparg = instr.oparg
        n_in = 2 + oparg + (1 if kw else 0)  # + the kwnames slot for CALL_KW
        base = self._nlp + instr.stack_depth - n_in

        if self._feedback is not None and instr.offset in self._feedback.sites:  # (CALL_KW too, docs/54)
            self._emit_feedback_callee(base, self._feedback.sites[instr.offset].word_base)

        self._sync_sp(instr.stack_depth)  # args must be GC-visible across the (arbitrary-Python) call
        self._set_instr_ptr(instr)

        if record and self._inline_ctx is None and (cp := self._ctor_splices.get(instr.offset)) is not None:
            return self._lower_ctor_splice(instr, cp, kw=kw)

        if self._direct_calls and not kw and record and self._inline_ctx is None and \
                (kc := self._known_calls.get(instr.offset)) is not None:
            return self._lower_known_call(instr, kc, base, n_in)

        if self._direct_calls:
            if not kw and record and self._inline_ctx is None and not self._cur_region and \
                    (cc := self._c_calls.get(instr.offset)) is not None:
                return self._lower_c_call(instr, cc, base, n_in)
            if not kw and record and self._inline_ctx is None and \
                    (dc := self._dunder_calls.get(instr.offset)) is not None:
                self._emit_dunder_call(base, dc)
            res = self._emit_call_py(instr, base, n_in, oparg, kw=kw)
            self._post_call_monitoring_check(instr, instr.stack_depth - n_in + 1)
            return {'res': res}

        res_o = check.not_none(self._b.call(
            self._fnptr(self._h['paal_call_kw' if kw else 'paal_call']),
            [(Ty.L, self._tstate), (Ty.L, self._slot_addr(base)), (Ty.W, Const(oparg))],
            ty=Ty.L,
        ))
        cont = self._new_cont()
        self._b.jnz_nonnull(res_o, cont, self._error_dest(instr, instr.stack_depth))
        self._b.block(cont)

        res = self._b.sr_steal(res_o)
        # DECREF_INPUTS: callable and each arg are non-null (Close); self_or_null may be null (XClose).
        self._close_slot(base, 'paal_sr_close')
        self._close_slot(base + 1, 'paal_sr_xclose')
        for k in range(oparg):
            self._close_slot(base + 2 + k, 'paal_sr_close')
        if kw:
            self._close_slot(base + 2 + oparg, 'paal_sr_close')  # the kwnames tuple

        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - n_in + 1)
        self._post_call_monitoring_check(instr, instr.stack_depth - n_in + 1)
        return {'res': res}

    def _emit_dunder_call(self, base: int, entry: MethodCacheEntry) -> None:
        # An instance called (docs/71): `obj(a)` is `type(obj).__call__(obj, a)` - the special method is looked up on
        # the type alone - and CPython gets there through tp_call: an argument tuple made, the name looked up, a
        # bound call, the function's vectorcall, and under a hook the frame's evaluation through it; three times a
        # plain call's instructions. When the callable is an instance of the planned type, at the version the plan
        # resolved __call__ at - a plain function in a class of its MRO - the window (obj, NULL, args) is rewritten
        # in place to the method call it is: (the function, obj, args), exactly what a method cache's hit leaves
        # (_lower_method_cache). The CALL below then takes it as it takes any method's. A miss leaves the window as
        # it was. No call, no allocation, nothing that can fail: the function is pinned by the metadata, and the
        # instance's reference moves one slot up.
        callable_ref = self._b.load(self._slot_addr(base), ty=Ty.L)
        callable_o = self._borrow_obj(callable_ref)
        vcheck = self._new_cont()
        no_self = self._new_cont()
        hit = self._new_cont()
        after = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', self._py_type(callable_o), entry.type_addr, ty=Ty.W), vcheck, after)
        self._b.block(vcheck)
        vt = self._b.load_u32(self._b.copy(entry.type_addr + _TYPE['version_offset']))
        self._b.jnz(self._b.cmp('ceql', vt, entry.version, ty=Ty.W), no_self, after)
        self._b.block(no_self)
        self._b.jnz(self._b.sr_is_null(self._b.load(self._slot_addr(base + 1), ty=Ty.L)), hit, after)
        self._b.block(hit)
        self._b.store(self._b.sr_pinned(entry.func_addr), self._slot_addr(base), ty=Ty.L)
        self._b.store(callable_ref, self._slot_addr(base + 1), ty=Ty.L)
        self._b.jmp(after)
        self._b.block(after)

    def _emit_call_py(self, instr: DecodedInstr, base: int, n_in: int, oparg: int, *, kw: bool) -> Value:
        # the optimizing tier's CALL (docs/42): paal_call_py moves a plain function's arguments straight into its new
        # frame (CPython's CALL_PY_EXACT_ARGS) or vectorcalls anything else, and consumes the window either way - on
        # an error too, so the fault depth is below it. CALL_KW likewise, binding keywords and defaults
        # (paal_call_kw_py, docs/43). Leaves the result in the callable's slot, the stackpointer above it.
        if self._count_generic_ops and self._inline_ctx is None:
            # the generic-op census (docs/54) counts the general call too (docs/55): a CALL no plan took
            self._sync_sp(instr.stack_depth)
            self._b.call(
                self._fnptr(self._h['paal_count_generic_op']),
                [(Ty.L, self._frame), (Ty.L, Const(instr.offset))], ty=None)
        res_o = check.not_none(self._b.call(
            self._fnptr(self._h['paal_call_kw_py' if kw else 'paal_call_py']),
            [(Ty.L, self._tstate), (Ty.L, self._frame), (Ty.L, self._slot_addr(base)), (Ty.W, Const(oparg))],
            ty=Ty.L,
        ))
        cont = self._new_cont()
        self._b.jnz_nonnull(res_o, cont, self._error_dest(instr, instr.stack_depth - n_in))
        self._b.block(cont)
        res = self._b.sr_steal(res_o)
        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - n_in + 1)
        return res

    def _lower_c_call(self, instr: DecodedInstr, plan: CCall, base: int, n_in: int) -> Env:
        # A C callable called directly (docs/54): CPython's CALL_BUILTIN_O / _FAST / _FAST_WITH_KEYWORDS and
        # CALL_METHOD_DESCRIPTOR_O / _NOARGS / _FAST / _FAST_WITH_KEYWORDS, guard for guard, with nothing pinned. The
        # callable's type is read (a method descriptor with the receiver below it of the descriptor's own type -
        # exactly - or a builtin_function_or_method with NULL below it; a 'method' plan takes either, a 'builtin' plan
        # the latter), its PyMethodDef's flags pick the C calling convention - METH_O, METH_NOARGS
        # (each behind CPython's C-stack check), METH_FASTCALL, METH_FASTCALL | METH_KEYWORDS - and its function
        # pointer is called with the arguments borrowed from the window, which stays live across the call. NULL is the
        # ordinary error edge with the window live (the baseline's call contract); a result replaces the window as a
        # call's does. Any shape the guards refuse - another callable, other flags, the wrong receiver type - is the
        # general call, inline.
        oparg = instr.oparg
        generic = self._new_cont(cold=True)
        after = self._new_cont()
        scratch = check.not_none(self._ccall_scratch)
        # the scratch: word 0 the result the shapes meet in, words 1.. the argument vector, then the PyMethodDef and
        # the C self the two callable kinds meet in
        ml_slot = self._b.add(scratch, 8 * (1 + _C_CALL_MAX_ARGS))
        cself_slot = self._b.add(scratch, 8 * (2 + _C_CALL_MAX_ARGS))
        callable_o = self._borrow_obj(self._b.load(self._slot_addr(base), ty=Ty.L))
        tp = self._py_type(callable_o)
        dispatch = self._new_cont()
        self_ref = self._b.load(self._slot_addr(base + 1), ty=Ty.L)
        if plan.kind == 'method':
            # a method descriptor with its receiver below it, of the descriptor's type exactly
            is_descr = self._new_cont()
            not_descr = self._new_cont()
            self._b.jnz(self._b.cmp('ceql', tp, _OBJ.method_descr_type_addr, ty=Ty.W), is_descr, not_descr)
            self._b.block(is_descr)
            has_self = self._new_cont()
            self._b.jnz(self._b.cmp('ceql', self_ref, self._b.sr_null(), ty=Ty.W), generic, has_self)
            self._b.block(has_self)
            recv_o = self._borrow_obj(self_ref)
            dtype = self._b.load(self._b.add(callable_o, _OBJ.method_descr_type_offset), ty=Ty.L)
            ok_self = self._new_cont()
            self._b.jnz(self._b.cmp('ceql', self._py_type(recv_o), dtype, ty=Ty.W), ok_self, generic)
            self._b.block(ok_self)
            self._b.store(
                self._b.load(self._b.add(callable_o, _OBJ.method_descr_method_offset), ty=Ty.L), ml_slot, ty=Ty.L)
            self._b.store(recv_o, cself_slot, ty=Ty.L)
            self._b.jmp(dispatch)
            self._b.block(not_descr)
        # a builtin_function_or_method with NULL below it: its own self (a module, or the object a bound builtin
        # method was taken from)
        is_cfunc = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', tp, _OBJ.builtin_function_type_addr, ty=Ty.W), is_cfunc, generic)
        self._b.block(is_cfunc)
        if plan.kind == 'method':  # (a 'builtin' plan's slot was pushed NULL: nothing to check)
            ok_null = self._new_cont()
            self._b.jnz(self._b.cmp('ceql', self_ref, self._b.sr_null(), ty=Ty.W), ok_null, generic)
            self._b.block(ok_null)
        self._b.store(self._b.load(self._b.add(callable_o, _OBJ.cfunction_ml_offset), ty=Ty.L), ml_slot, ty=Ty.L)
        self._b.store(self._b.load(self._b.add(callable_o, _OBJ.cfunction_self_offset), ty=Ty.L), cself_slot, ty=Ty.L)
        self._b.jmp(dispatch)

        self._b.block(dispatch)
        ml = self._b.load(ml_slot, ty=Ty.L)
        cself = self._b.load(cself_slot, ty=Ty.L)
        flags = self._b.load_u32(self._b.add(ml, _OBJ.methoddef_flags_offset))
        meth = self._b.load(self._b.add(ml, _OBJ.methoddef_meth_offset), ty=Ty.L)
        args_o = [self._borrow_obj(self._b.load(self._slot_addr(base + 2 + k), ty=Ty.L)) for k in range(oparg)]
        done = self._new_cont()

        def c_stack_ok(then: str) -> None:
            # _Py_ReachedRecursionLimit: the scratch is on this frame's C stack, which grows down - at or below the
            # soft limit, the general call (which raises the RecursionError CPython would)
            limit = self._b.load(self._b.add(self._tstate, _OBJ.tstate_c_stack_soft_limit_offset), ty=Ty.L)
            self._b.jnz(self._b.cmp('culel', scratch, limit, ty=Ty.W), generic, then)
            self._b.block(then)

        fast = self._new_cont()
        not_fast = self._new_cont()
        fastkw = self._new_cont()
        not_fastkw = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', flags, _OBJ.meth_fastcall, ty=Ty.W), fast, not_fast)
        self._b.block(not_fast)
        self._b.jnz(self._b.cmp('ceql', flags, _OBJ.meth_fastcall | _OBJ.meth_keywords, ty=Ty.W), fastkw, not_fastkw)
        self._b.block(not_fastkw)
        if oparg == 1:
            o_path = self._new_cont()
            self._b.jnz(self._b.cmp('ceql', flags, _OBJ.meth_o, ty=Ty.W), o_path, generic)
            self._b.block(o_path)
            c_stack_ok(self._new_cont())
            self._b.store(
                check.not_none(self._b.call(meth, [(Ty.L, cself), (Ty.L, args_o[0])], ty=Ty.L)), scratch, ty=Ty.L)
            self._b.jmp(done)
        elif oparg == 0:
            noargs = self._new_cont()
            self._b.jnz(self._b.cmp('ceql', flags, _OBJ.meth_noargs, ty=Ty.W), noargs, generic)
            self._b.block(noargs)
            c_stack_ok(self._new_cont())
            self._b.store(
                check.not_none(self._b.call(meth, [(Ty.L, cself), (Ty.L, Const(0))], ty=Ty.L)), scratch, ty=Ty.L)
            self._b.jmp(done)
        else:
            self._b.jmp(generic)
        for label, with_kw in ((fast, False), (fastkw, True)):
            self._b.block(label)
            argv = self._b.add(scratch, 8)
            for k, a in enumerate(args_o):
                self._b.store(a, self._b.add(scratch, 8 * (1 + k)), ty=Ty.L)
            cargs: list[tuple[Ty, Value]] = [(Ty.L, cself), (Ty.L, argv), (Ty.L, Const(oparg))]
            if with_kw:
                cargs.append((Ty.L, Const(0)))
            self._b.store(check.not_none(self._b.call(meth, cargs, ty=Ty.L)), scratch, ty=Ty.L)
            self._b.jmp(done)

        self._b.block(done)
        res_o = self._b.load(scratch, ty=Ty.L)
        ok = self._new_cont()
        self._b.jnz_nonnull(res_o, ok, self._error_dest(instr, instr.stack_depth))
        self._b.block(ok)
        res = self._b.sr_steal(res_o)
        # DECREF_INPUTS: callable and each arg (Close), self_or_null (XClose) - the window closed CPython's way
        self._close_slot(base, 'paal_sr_close')
        self._close_slot(base + 1, 'paal_sr_xclose')
        for k in range(oparg):
            self._close_slot(base + 2 + k, 'paal_sr_close')
        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - n_in + 1)
        self._b.jmp(after)

        self._b.block(generic)
        self._emit_call_py(instr, base, n_in, oparg, kw=False)
        self._b.jmp(after)

        self._b.block(after)
        self._post_call_monitoring_check(instr, instr.stack_depth - n_in + 1)
        return {'res': self._b.load(self._slot_addr(base), ty=Ty.L)}

    def _lower_inline_call(self, instr: DecodedInstr, plan: InlinePlan) -> Env:
        # Speculatively inline the callee body (docs/29). Guard the callable == the cached function; a miss is a normal
        # call. A hit copies the args into a scratch callee frame as owned dups, splices the callee's body there, then
        # closes the scratch locals + the real call window (DECREF_INPUTS) and pushes the result. Any callee guard-miss
        # error inside the body deopts-to-ceval at the CALL (the window is untouched throughout, so the frame is already
        # in its pre-CALL state) - so this is correct even when the callee raises. A two-way plan (docs/43) tries its
        # second class's arm, with its own guard and scratch frame, before the real call.
        n_in = plan.n_in
        base = self._nlp + instr.stack_depth - n_in
        callable_o = self._borrow_obj(self._b.load(self._slot_addr(base), ty=Ty.L))
        after = self._new_cont()
        arms = [(plan, self._plan_scratch[id(plan)])]
        if plan.alt is not None:
            arms.append((plan.alt, self._plan_scratch[id(plan.alt)]))
        hits = [self._new_cont() for _ in arms]
        miss = self._new_cont(cold=True)
        guarded: list[_InlineGuardValues] = []
        for k, (arm, _) in enumerate(arms):
            next_try = miss if k == len(arms) - 1 else self._new_cont()
            guarded.append(self._emit_inline_guard(arm, callable_o, base, hits[k], next_try))
            if next_try is not miss:
                self._b.block(next_try)

        self._b.block(miss)
        if self._inline_ctx is not None:
            # a call inside an inlined body (docs/44): it cannot make a real call - the deopt's re-run would
            # repeat its effects - so a miss is the enclosing body's inline deopt (its window is in its scratch)
            self._b.jmp(self._error_dest(instr, instr.stack_depth))
        elif self._cur_region:
            # in a carried region a real call (arbitrary Python, able to observe - or via PEP-667 f_locals, mutate -
            # the frame) must not run while carried state is live: rebox the carried locals and re-run in ceval.
            self._flush_carried(instr.stack_depth)
            self._emit_deopt_to_ceval(instr)
        else:
            self._lower_call(instr)  # the callable is not the inlined function -> the ordinary vectorcall
            self._b.jmp(after)

        result: Value | None = None
        for (arm, scratch), hit, gv in zip(arms, hits, guarded):
            self._b.block(hit)
            first_arg = base + (2 if arm.is_function_call else 1)  # a method plan's self is in the self_or_null slot
            first_local = 0
            # The body's arguments are BORROWS of the caller's window (docs/53): the window is untouched through the
            # body and outlives it, so each argument's reference is covered - no refcount on the way in, and a local
            # the body never rebinds needs no close on the way out (the known-tag pass folds the body's own dups and
            # closes of them away too). A local the body may rebind holds an owned value after that: closed at the end
            # (a borrow still there is a no-op close at run time, by its tag).
            if arm.bound:
                # the method's __self__ is the body's first local (docs/50): the method object in the window keeps it
                im_self = self._b.load(self._b.add(callable_o, _OBJ.method_self_offset), ty=Ty.L)
                self._b.store(self._b.sr_borrow(im_self), scratch, ty=Ty.L)
                first_local = 1
            passed = arm.argcount - arm.defaults_needed
            for i in range(first_local, passed):  # self + positional args into scratch locals, borrowed
                src = self._b.load(self._slot_addr(first_arg + i - first_local), ty=Ty.L)
                self._b.store(self._b.sr_borrow(src), self._b.add(scratch, i * 8), ty=Ty.L)
            if arm.defaults_needed:
                # the rest from the function's __defaults__ (the guard found it long enough), its last
                # `defaults_needed` items in order - CPython's CALL_PY_WITH_DEFAULTS (docs/50); the function in the
                # window keeps its defaults tuple, the tuple its items: borrowed too
                defaults, ndefaults = check.not_none(gv.defaults), check.not_none(gv.ndefaults)
                items = self._b.add(defaults, _OBJ.tuple_items_offset)
                first_default = self._b.mul(self._b.sub(ndefaults, arm.defaults_needed), 8)
                for j in range(arm.defaults_needed):
                    item = self._b.load(self._b.add(self._b.add(items, first_default), j * 8), ty=Ty.L)
                    self._b.store(self._b.sr_borrow(item), self._b.add(scratch, (passed + j) * 8), ty=Ty.L)
            for i in range(arm.argcount, arm.callee_nlocalsplus):  # the body's own locals (docs/53): unbound at entry
                self._b.store(self._b.sr_null(), self._b.add(scratch, i * 8), ty=Ty.L)
            # a nested call (one arm; its miss is a deopt) may forward a raw-number result unboxed (docs/44)
            forward = self._inline_ctx is not None and len(arms) == 1
            body_result = self._lower_inline_body(instr, arm, scratch, forward=forward)  # owned, transferred to us
            for i in sorted(arm.rebound_locals()):  # release what the body bound: over its arguments, or its own locals
                self._b.sr_xclose(self._b.load(self._b.add(scratch, i * 8), ty=Ty.L))
            self._close_slot(base, 'paal_sr_close')       # DECREF_INPUTS: callable (owned func ref)
            self._close_slot(base + 1, 'paal_sr_xclose')  # self_or_null (a borrow here -> no-op)
            for k in range(instr.oparg):
                self._close_slot(base + 2 + k, 'paal_sr_close')  # positional args (owned)
            if isinstance(body_result, _Unboxed):
                # the value lives on the enclosing body's vstack; its slot holds a GC-safe NULL until materialized
                self._inline_forwarded = body_result
                self._b.store(self._b.sr_null(), self._slot_addr(base), ty=Ty.L)
                self._sync_sp(instr.stack_depth - n_in + 1)
                self._b.jmp(after)
                continue
            result = body_result
            self._b.store(result, self._slot_addr(base), ty=Ty.L)
            self._sync_sp(instr.stack_depth - n_in + 1)
            self._b.jmp(after)

        self._b.block(after)
        return {'res': result} if len(arms) == 1 and result is not None else {}

    def _guard_function_version(self, plan: InlinePlan, func_o: Value, miss: str) -> Value:
        # The function is as it was made (docs/74): its version is the one MAKE_FUNCTION gave it from the planned code.
        # Assigning its __code__ (or its defaults, its closure) or replacing its vectorcall entry clears the version -
        # and then the body spliced here is not what a call of the function would run. Neither moves the version of
        # the type a method is found on, nor the function's identity.
        same_version = self._new_cont()
        ver = self._b.load_u32(self._b.add(func_o, _OBJ.function_version_offset))
        self._b.jnz(self._b.cmp('ceqw', ver, check.not_none(plan.func_version or None), ty=Ty.W), same_version, miss)
        self._b.block(same_version)
        return func_o

    def _emit_inline_guard(
            self, plan: InlinePlan, callable_o: Value, base: int, hit: str, miss: str) -> _InlineGuardValues:
        # the inlined callee's guard: the cached function itself (a method plan), or - a function-call plan (docs/43)
        # - a plain function running the planned code, called with no receiver. A body reading globals also needs the
        # callee's globals and builtins to be the running frame's (docs/44): its global reads use the frame's. (Checked
        # last: only a known function's fields are read.)
        ok = self._new_cont() if plan.reads_globals else hit
        func_o = callable_o  # the function whose code the body is: the callable, or a bound method's __func__
        defaults: Value | None = None
        ndefaults: Value | None = None
        if plan.is_function_call:
            if plan.bound:
                # a bound method of the planned function (docs/50): CALL_BOUND_METHOD_EXACT_ARGS's guards
                is_method = self._new_cont()
                self._b.jnz(
                    self._b.cmp('ceql', self._py_type(callable_o), _OBJ.method_type_addr, ty=Ty.W), is_method, miss)
                self._b.block(is_method)
                func_o = self._b.load(self._b.add(callable_o, _OBJ.method_func_offset), ty=Ty.L)
            is_func = self._new_cont()
            same_code = self._new_cont()
            self._b.jnz(
                self._b.cmp('ceql', self._py_type(func_o), _OBJ.function_type_addr, ty=Ty.W), is_func, miss)
            self._b.block(is_func)
            code = self._b.load(self._b.add(func_o, _OBJ.function_code_offset), ty=Ty.L)
            self._b.jnz(self._b.cmp('ceql', code, plan.code_addr, ty=Ty.W), same_code, miss)
            self._b.block(same_code)
            func_o = self._guard_function_version(plan, func_o, miss)
            null_self = self._b.sr_is_null(self._b.load(self._slot_addr(base + 1), ty=Ty.L))
            if plan.defaults_needed:
                # parameters the call leaves to the function's defaults (docs/50): __defaults__ must hold that many
                no_self = self._new_cont()
                have_defaults = self._new_cont()
                self._b.jnz(null_self, no_self, miss)
                self._b.block(no_self)
                defaults = self._b.load(self._b.add(func_o, _OBJ.function_defaults_offset), ty=Ty.L)
                self._b.jnz_nonnull(defaults, have_defaults, miss)
                self._b.block(have_defaults)
                ndefaults = self._b.load(self._b.add(defaults, _OBJ.var_size_offset), ty=Ty.L)
                self._b.jnz(self._b.cmp('csgel', ndefaults, plan.defaults_needed, ty=Ty.W), ok, miss)
            else:
                self._b.jnz(null_self, ok, miss)
        else:
            same_func = self._new_cont()
            self._b.jnz(self._b.cmp('ceql', callable_o, plan.func_addr, ty=Ty.W), same_func, miss)
            self._b.block(same_func)
            self._guard_function_version(plan, callable_o, miss)
            if not plan.defaults_needed:
                self._b.jmp(ok)
            else:
                # a method called with parameters left to its defaults (docs/52): __defaults__ is read at the call -
                # it can be rebound on the function with no change to the type's version - and must hold that many
                have_defaults = self._new_cont()
                defaults = self._b.load(self._b.add(callable_o, _OBJ.function_defaults_offset), ty=Ty.L)
                self._b.jnz_nonnull(defaults, have_defaults, miss)
                self._b.block(have_defaults)
                ndefaults = self._b.load(self._b.add(defaults, _OBJ.var_size_offset), ty=Ty.L)
                self._b.jnz(self._b.cmp('csgel', ndefaults, plan.defaults_needed, ty=Ty.W), ok, miss)
        if plan.reads_globals:
            self._b.block(ok)
            same_globals = self._new_cont()
            if plan.globals_addr:
                # the body's cells resolve in the planned function's own dicts (docs/54): the function running must
                # still have those - the comparison is with the plan, not with the frame, so a getter or method from
                # another module splices in any reader
                for field, planned, next_ in (
                        (_OBJ.function_globals_offset, plan.globals_addr, same_globals),
                        (_OBJ.function_builtins_offset, plan.builtins_addr, hit)):
                    mine = self._b.load(self._b.add(func_o, field), ty=Ty.L)
                    self._b.jnz(self._b.cmp('ceql', mine, planned, ty=Ty.W), next_, miss)
                    if next_ is not hit:
                        self._b.block(next_)
            else:
                for field, frame_field, next_ in (
                        (_OBJ.function_globals_offset, _OBJ.frame_globals_offset, same_globals),
                        (_OBJ.function_builtins_offset, _OBJ.frame_builtins_offset, hit)):
                    mine = self._b.load(self._b.add(func_o, field), ty=Ty.L)
                    frames = self._b.load(self._b.add(self._frame, frame_field), ty=Ty.L)
                    self._b.jnz(self._b.cmp('ceql', mine, frames, ty=Ty.W), next_, miss)
                    if next_ is not hit:
                        self._b.block(next_)
        return _InlineGuardValues(func_o, defaults, ndefaults)

    def _lower_inline_body(
            self, call_instr: DecodedInstr, plan: InlinePlan, scratch: Temp, *, forward: bool = False,
    ) -> Value | _Unboxed:
        # Splice the callee's single block into the scratch frame (self._lp -> scratch), in REGISTER mode with the
        # CALLEE's own specialization plan (plan.spec, keyed by its offsets, derived from its recorded feedback) - so
        # the spliced arithmetic forwards unboxed across ops (`self.x * 3 - 1` is one guard+unbox, machine ops, one
        # rebox at the return) instead of the generic op-table dispatch. Feedback / method-cache / inline state stays
        # cleared for the nested body. The existing machinery composes: _sync_sp/_set_instr_ptr pin the caller frame
        # at the CALL while inlining; a forwarding op's guard miss materializes the vstack to scratch then takes
        # _error_dest's inline deopt (which releases exactly the [0..depth) slots materialize just made valid); and
        # _rebox's OOM edge does the same. LOAD_ATTR (via the name-taking shim - the callee's names, not the frame's)
        # and RETURN_VALUE read the scratch operand stack, so the vstack materializes around them.
        saved = (self._lp, self._nlp, self._feedback, self._specialize, self._const_rhs,
                 self._method_cache, self._decoded, self._registers, self._vstack, self._inline_plans,
                 self._attr_cache, self._consts, self._global_cells, self._class_values, self._class_attrs,
                 self._property_plans, self._fused_nulls)
        self._lp = scratch
        self._nlp = plan.callee_nlocalsplus
        self._feedback = None
        self._specialize = plan.spec or {}
        self._const_rhs = plan.const_rhs or {}
        self._method_cache = plan.method_cache or {}  # the body's own (docs/53), keyed by its offsets
        self._fused_nulls = plan.fused_nulls
        self._attr_cache = {}
        self._class_values = {}
        self._class_attrs = {}
        self._property_plans = {}  # (keyed by the caller's offsets)
        self._consts = plan.callee_code.co_consts  # the body's LOAD_CONSTs bake the CALLEE's constants (docs/50)
        self._global_cells = None  # (keyed by the caller's offsets)
        saved_names = self._names
        self._names = None  # the callee's co_names are not the caller's
        self._decoded = plan.callee
        self._registers = True
        self._vstack = []  # the callee's operand stack is empty at entry
        self._inline_plans = {}  # the callee's offsets are its own; a collision must not re-trigger inlining
        outer_ctx = self._inline_ctx
        outer_deopts = self._inline_deopts
        if outer_ctx is None:
            self._inline_ctx = _InlineCtx(
                scratch=scratch, callee_nlp=plan.callee_nlocalsplus, argcount=plan.argcount,
                call_instr=call_instr, call_nlp=saved[1],  # saved[1] is the caller's nlocalsplus
            )
        else:  # a nested body (docs/44): the frame stays pinned at the outermost call
            self._inline_ctx = _InlineCtx(
                scratch=scratch, callee_nlp=plan.callee_nlocalsplus, argcount=plan.argcount,
                call_instr=outer_ctx.call_instr, call_nlp=outer_ctx.call_nlp, outer_call=call_instr,
            )
        self._inline_deopts = []
        saved_region = self._cur_region
        saved_header = self._cur_is_header
        self._cur_region = False  # the callee's local indices must not collide with the caller's carried set
        self._cur_is_header = False  # (the body's own branches are plain branches)
        result: Value | _Unboxed | None = None
        saved_notes = (self._notes, self._note_prefix)
        if self._notes is not None:
            self._notes = bytecode_notes(plan.callee_code)
            self._note_prefix += f'[inline {plan.callee_code.co_qualname}] '
        blocks = plan.callee.blocks
        branching = len(blocks) > 1
        # A branching body (docs/50): each block is spliced as its own MIR block (the body's operand stack in scratch
        # between them, as between the frame's own blocks); a cold block is the inline deopt at its entry; the returns
        # meet at `join`, their value through the scratch's extra word. A straight body is spliced as before, its
        # result taken where it returns - a nested one's raw number forwarded unboxed.
        labels = {b.label: self._new_cont() for b in blocks[1:]}
        join = self._new_cont()
        result_word = self._b.add(scratch, plan.callee_framesize * 8)
        for bi, block in enumerate(blocks):
            if bi:
                self._b.block(labels[block.label])
            self._vstack = [None] * block.instrs[0].stack_depth
            if block.label in plan.cold:
                self._b.jmp(self._error_dest(block.instrs[0], block.instrs[0].stack_depth))
                continue
            env: Env = {}
            returned = False
            for ci in block.instrs:
                self._note(ci)
                if ci.opinfo.name == 'RETURN_VALUE':
                    returned = True
                    if forward and not branching and isinstance(self._vstack[-1], _Unboxed):
                        # a nested body's raw-number result goes to the enclosing body as it is (docs/44): no box to
                        # make here and take apart there
                        result = self._vstack[-1]
                        break
                    boxed_fresh = isinstance(self._vstack[-1], _Unboxed)  # (a rebox is a new, untagged reference)
                    self._materialize()  # a register-resident/unboxed top -> its scratch slot (reboxed if unboxed)
                    top = self._slot_addr(self._nlp + ci.stack_depth - 1)  # the scratch operand top
                    if not boxed_fresh:
                        self._own_strong(top)
                    if branching:
                        self._b.store(self._b.load(top, ty=Ty.L), result_word, ty=Ty.L)
                        self._b.jmp(join)
                    else:
                        result = self._b.load(top, ty=Ty.L)
                    break
                if ci.opinfo.name == 'LOAD_GLOBAL':
                    self._materialize()  # the cached read writes its scratch slot directly
                    self._inline_load_global(ci, plan)
                    self._vstack = [None] * (ci.stack_depth + 1 + (ci.oparg & 1))
                elif ci.opinfo.name == 'CALL' and ci.offset in plan.weakref_calls:
                    # a weakref's call (docs/53): C, no Python; its window materialized for the deopt on a guard miss
                    self._materialize()
                    self._inline_weakref_call(ci)
                    self._vstack = [None] * (ci.stack_depth - 1)
                elif ci.opinfo.name == 'CALL' and plan.builtin_calls and ci.offset in plan.builtin_calls:
                    # `type(x)` or an `isinstance` that needs no Python (docs/62); the result replaces the window
                    self._materialize()
                    self._inline_builtin_call(ci, plan.builtin_calls[ci.offset])
                    self._vstack = [None] * (ci.stack_depth - ci.oparg - 1)
                elif ci.opinfo.name == 'CALL':
                    # a nested inline (docs/44; purity planning admits no other CALL): its window materialized, so a
                    # deopt anywhere below releases it from this body's scratch
                    self._materialize()
                    sub = check.not_none(plan.nested)[ci.offset]
                    self._lower_inline_call(ci, sub)
                    forwarded = self._take_inline_forwarded()
                    self._vstack = [None] * (ci.stack_depth - sub.n_in + 1)
                    if forwarded is not None:  # its raw-number result, unboxed (docs/44)
                        self._vstack[-1] = forwarded
                elif ci.opinfo.name == 'LOAD_ATTR' and plan.nested_props and ci.offset in plan.nested_props:
                    # a property of some body value, its getter spliced here (docs/54); the attr replaces the owner
                    self._materialize()
                    self._lower_property_read(ci, plan.nested_props[ci.offset])
                    self._vstack = [None] * ci.stack_depth
                elif ci.opinfo.name == 'STORE_ATTR' and plan.store_attrs and ci.offset in plan.store_attrs:
                    # a constructor body's store into its fresh self (docs/54)
                    self._materialize()
                    self._inline_store_attr(ci, plan.store_attrs[ci.offset])
                    self._vstack = [None] * (ci.stack_depth - 2)
                elif ci.opinfo.name == 'LOAD_ATTR' and plan.class_attrs and ci.offset in plan.class_attrs:
                    # a class receiver's attribute in the body (docs/53): the attr replaces the owner, a miss deopts
                    self._materialize()
                    self._lower_class_attr(ci, plan.class_attrs[ci.offset])
                    self._vstack = [None] * ci.stack_depth
                elif ci.opinfo.name == 'LOAD_ATTR' and plan.method_cache and ci.offset in plan.method_cache:
                    # the body's own method cache (docs/53): (func, self) on a hit, the inline deopt on a miss
                    self._materialize()
                    self._lower_method_cache(ci, (plan.method_cache[ci.offset],))
                    self._vstack = [None] * (ci.stack_depth + 1)
                elif ci.opinfo.name == 'LOAD_ATTR':
                    if plan.slot_attrs and ci.offset in plan.slot_attrs:
                        self._inline_slot_attr(ci, plan.slot_attrs[ci.offset])  # vstack-native baked-offset read
                    elif plan.value_attrs and ci.offset in plan.value_attrs:
                        self._inline_value_attr(ci, plan.value_attrs[ci.offset])  # vstack-native inline-values read
                    else:
                        self._materialize()  # the getattr path reads/writes the scratch operand stack directly
                        self._inline_load_attr(ci, plan)
                        self._vstack = [None] * ci.stack_depth  # (owner -- attr): depth unchanged, all materialized
                else:
                    env = self._step(ci)
            if not returned:
                # a hot block ending in a branch or a fall-through into the next: its operand stack to scratch, then
                # the terminator with the body's labels
                self._materialize()
                self._terminate(block.instrs[-1], env, tuple(labels[s] for s in block.successors))
        if branching:
            self._b.block(join)
            result = self._b.load(result_word, ty=Ty.L)
        # Close the body's success block, then emit the collected deopt blocks with the CALLER's state restored
        # (_cur_region back, lp/nlp the caller's, _inline_ctx cleared - see _emit_inline_deopt for why each matters).
        self._notes, self._note_prefix = saved_notes
        cont = self._new_cont()
        self._b.jmp(cont)  # close the body's success block before the deopt blocks
        ctx = check.not_none(self._inline_ctx)
        deopts = self._inline_deopts
        self._inline_deopts = outer_deopts
        self._inline_ctx = outer_ctx
        self._cur_region = saved_region
        self._cur_is_header = saved_header
        (self._lp, self._nlp, self._feedback, self._specialize, self._const_rhs,
         self._method_cache, self._decoded, self._registers, self._vstack, self._inline_plans,
         self._attr_cache, self._consts, self._global_cells, self._class_values, self._class_attrs,
         self._property_plans, self._fused_nulls) = saved
        self._names = saved_names
        for label, fault_depth in deopts:
            self._emit_inline_deopt(label, fault_depth, ctx)
        self._b.block(cont)  # continue on the success path
        if result is None:  # (a body always ends in RETURN_VALUE)
            raise UnsupportedError('inline_body', f'no RETURN_VALUE in {plan.callee_code.co_qualname}')
        return result

    def _take_inline_forwarded(self) -> _Unboxed | None:
        fwd, self._inline_forwarded = self._inline_forwarded, None
        return fwd

    def _own_strong(self, slot: Value) -> None:
        # The inlined body's return value (CPython's RETURN_VALUE makes it heap-safe): a tagged reference - a borrow of
        # an argument (`return o`), a deferred object - becomes a strong one. The caller then closes the arguments and
        # the call window, which may hold the only other references; and a nested body's result lives in scratch,
        # which the GC does not scan (docs/44).
        ref = self._b.load(slot, ty=Ty.L)
        tagged = self._new_cont()
        done = self._new_cont()
        self._b.jnz(self._b.and_(ref, _OBJ.stackref_tag_deferred), tagged, done)
        self._b.block(tagged)
        obj = self._b.and_(ref, ~_OBJ.stackref_tag_deferred)  # (-2: QBE takes a signed immediate)
        self._b.incref(obj)
        self._b.store(obj, slot, ty=Ty.L)
        self._b.jmp(done)
        self._b.block(done)

    def _inline_slot_attr(self, instr: DecodedInstr, byte_off: int) -> None:
        # A body `self.x` where x is a plain __slots__ member on the guarded receiver type (docs/33): one load at the
        # baked instance offset, vstack-native - no getattr, no materialize on the hit path. NULL means the slot is
        # unset -> the standard inline deopt (ceval re-runs the call; the real getattr raises the real AttributeError
        # with the right message). The value is taken OWNED (paal_sr_new): a body may still contain a generic getattr
        # able to rebind the slot mid-body, and a borrow would dangle. The baked offset is protected by the method
        # cache's type-identity + tp_version_tag guards, the only path into the inline body.
        pos = len(self._vstack) - 1  # the owner (== instr.stack_depth - 1)
        entry = self._vstack[pos]
        if isinstance(entry, _Unboxed):  # cannot happen (an owner is an object, never a raw number); fail closed
            raise UnsupportedError('inline_slot', f'unboxed owner for slot attr at offset {instr.offset}')
        owner_ref = entry if entry is not None else self._b.load(self._slot_addr(self._nlp + pos), ty=Ty.L)
        slot = self._b.add(self._borrow_obj(owner_ref), byte_off)
        self._inline_take_attr(instr, pos, owner_ref, slot)

    def _inline_value_attr(self, instr: DecodedInstr, entry: AttrCacheEntry) -> None:
        # A body `self.x` on an ordinary class whose instances keep x in their inline values (docs/39): CPython's
        # LOAD_ATTR_INSTANCE_VALUE guards - type version, inline values valid - then the slot read, all vstack-native.
        # Any miss is the inline deopt (ceval re-runs the call; the real getattr gives the real answer).
        pos = len(self._vstack) - 1  # the owner (== instr.stack_depth - 1)
        top = self._vstack[pos]
        if isinstance(top, _Unboxed):  # cannot happen (an owner is an object, never a raw number); fail closed
            raise UnsupportedError('inline_value_attr', f'unboxed owner for attr at offset {instr.offset}')
        owner_ref = top if top is not None else self._b.load(self._slot_addr(self._nlp + pos), ty=Ty.L)
        owner_o = self._borrow_obj(owner_ref)

        pre = list(self._vstack)
        miss = self._new_cont(cold=True)
        vt = self._b.load_u32(self._b.add(self._py_type(owner_o), _TYPE['version_offset']))
        ok_version = self._new_cont()
        self._b.jnz(self._b.cmp('ceqw', vt, entry.version, ty=Ty.W), ok_version, miss)
        self._b.block(ok_version)
        if entry.descr_version:
            # a shadowed class default of a mutable type (docs/52): its type still at its version, as the caller's own
            # cache checks it (a __set__ added there would make the default win over the instance value)
            dt = self._b.load(self._b.copy(entry.descr_addr + _OB_TYPE_OFFSET), ty=Ty.L)
            dv = self._b.load_u32(self._b.add(dt, _TYPE['version_offset']))
            ok_descr = self._new_cont()
            self._b.jnz(self._b.cmp('ceqw', dv, entry.descr_version, ty=Ty.W), ok_descr, miss)
            self._b.block(ok_descr)
        slot = self._attr_entry_slot(owner_o, entry, miss)
        after = self._new_cont()
        self._b.jmp(after)

        self._b.block(miss)
        live = self._vstack
        self._vstack = pre
        self._materialize()
        self._b.jmp(self._error_dest(instr, len(pre)))
        self._vstack = live

        self._b.block(after)
        self._inline_take_attr(instr, pos, owner_ref, slot, fallback_addr=entry.descr_addr if entry.fallback else 0)
        if instr.oparg & 1:  # the method form of an instance value (docs/53): the value, then CPython's NULL above it
            self._vstack.append(self._b.sr_null())

    def _inline_take_attr(
            self, instr: DecodedInstr, pos: int, owner_ref: Value, slot: Value, *, fallback_addr: int = 0) -> None:
        # Read the attribute value at `slot` and take a new reference with _Py_TryIncrefCompareStackRef: NULL (unset)
        # or a lost race with a writer on another thread -> the inline deopt. The value is taken OWNED: a body may still
        # contain a generic getattr able to rebind the attribute mid-body, and a borrow would dangle. Replaces the owner
        # on the vstack (closing it). With `fallback_addr` - a plain class default the plan pinned (docs/52) - an unset
        # slot reads that default instead of deopting (`_saw_final_input = False`, set on few instances: a getter over
        # it deopted on every other read); the two answers meet in the owner's scratch slot.
        val_o = self._b.load(slot, ty=Ty.L)
        pre = list(self._vstack)
        miss = self._new_cont(cold=True)
        loaded = self._new_cont()
        empty = self._new_cont(cold=True) if fallback_addr else miss
        home = self._slot_addr(self._nlp + pos) if fallback_addr else None  # (before the branch: both arms store to it)
        self._b.jnz_nonnull(val_o, loaded, empty)

        self._b.block(loaded)
        # strong: the value is held in the body's registers / scratch - not on any frame's visible stack - across the
        # body's closes and the caller's window close, so it must own its reference even when the object is deferred
        # (a tagged reference keeps a deferred object alive only from a frame the GC scans; docs/40)
        attr = self._b.sr_try_new_compare(slot, val_o, strong=True)
        ok = self._new_cont()
        self._b.jnz_nonnull(attr, ok, miss)

        self._b.block(miss)  # unset or moved: materialize the (copied) vstack to scratch, then the inline deopt
        live = self._vstack
        self._vstack = pre
        self._materialize()
        self._b.jmp(self._error_dest(instr, len(pre)))
        self._vstack = live

        self._b.block(ok)
        if fallback_addr:
            home = check.not_none(home)
            self._b.store(attr, home, ty=Ty.L)
            join = self._new_cont()
            self._b.jmp(join)
            self._b.block(empty)
            self._b.store(self._b.sr_new(self._b.copy(fallback_addr)), home, ty=Ty.L)
            self._b.jmp(join)
            self._b.block(join)
            self._b.sr_close(owner_ref)  # DECREF_INPUTS: the owner
            self._vstack[pos] = None     # the value is in its slot
            return
        self._b.sr_close(owner_ref)  # DECREF_INPUTS: the owner
        self._vstack[pos] = attr

    def _inline_load_attr(self, instr: DecodedInstr, plan: InlinePlan) -> None:
        # The attribute form of LOAD_ATTR (owner -- attr) inside an inlined body, via the name-taking getattr shim with
        # the name baked from the CALLEE's co_names (the running frame's co_names is the caller's). A miss deopts.
        owner_slot = self._nlp + instr.stack_depth - 1
        owner_o = self._borrow_obj(self._b.load(self._slot_addr(owner_slot), ty=Ty.L))
        self._sync_sp(instr.stack_depth)  # getattr may run Python (a descriptor) -> a safepoint (caller window is live)
        self._set_instr_ptr(instr)
        name = self._b.copy(plan.name_addrs[instr.offset])
        res_o = check.not_none(self._b.call(
            self._fnptr(self._h['paal_getattr_name']), [(Ty.L, owner_o), (Ty.L, name)], ty=Ty.L))
        ok = self._new_cont()
        self._b.jnz_nonnull(res_o, ok, self._error_dest(instr, instr.stack_depth))
        self._b.block(ok)
        attr = self._b.sr_steal(res_o)
        self._close_slot(owner_slot, 'paal_sr_close')  # DECREF_INPUTS: the owner
        self._b.store(attr, self._slot_addr(owner_slot), ty=Ty.L)

    def _lower_call_function_ex(self, instr: DecodedInstr) -> Env:
        # CALL_FUNCTION_EX: f(*callargs, **kwargs). The fixed four-slot window [func, null, callargs, kwargs] sits at
        # localsplus[base..]; kwargs is a NULL marker when the call has no `**`. paal_call_function_ex reads it in place
        # (coercing a non-tuple callargs, then PyObject_Call), leaving the inputs live. On success we steal the result
        # and close func + null(xclose) + callargs + kwargs(xclose), then push the result over func's slot. On error the
        # inputs stay live at full depth for frame teardown (the binary-op error contract).
        n_in = 4
        base = self._nlp + instr.stack_depth - n_in

        self._sync_sp(instr.stack_depth)  # all four inputs GC-visible across the (arbitrary-Python) call
        self._set_instr_ptr(instr)
        res_o = check.not_none(self._b.call(
            self._fnptr(self._h['paal_call_function_ex']),
            [(Ty.L, self._tstate), (Ty.L, self._frame), (Ty.L, self._slot_addr(base))],
            ty=Ty.L,
        ))
        cont = self._new_cont()
        self._b.jnz_nonnull(res_o, cont, self._error_dest(instr, instr.stack_depth))
        self._b.block(cont)

        res = self._b.sr_steal(res_o)
        self._close_slot(base, 'paal_sr_close')       # func
        self._close_slot(base + 1, 'paal_sr_xclose')  # null (self_or_null placeholder, always a NULL marker here)
        self._close_slot(base + 2, 'paal_sr_close')   # callargs
        self._close_slot(base + 3, 'paal_sr_xclose')  # kwargs (a NULL marker when the call has no **)

        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - n_in + 1)
        self._post_call_monitoring_check(instr, instr.stack_depth - n_in + 1)
        return {'result': res}

    def _post_call_monitoring_check(self, instr: DecodedInstr, depth_after: int) -> None:
        # A call is where a debugger arrives in a running frame: breakpoint(), pdb.set_trace(), sys.settrace() - or any
        # monitoring change - bump the instrumentation version (the eval breaker's upper bits), and CPython instruments
        # the code of every executing frame, this one included. Native code emits no events, so when the version moved
        # during the call, hand the frame to the interpreter at the next instruction: it runs the rest instrumented, and
        # the debugger sees its lines (docs/41). The frame is materialized here (the eager call path).
        #
        # And a call is where ceval looks at the eval breaker (docs/72): _CHECK_PERIODIC ends its CALL, CALL_KW and
        # CALL_FUNCTION_EX, so a signal that arrived during a C function - `signal.raise_signal`, `os.kill` of
        # oneself, a pidfd_send_signal - is a KeyboardInterrupt at that line, inside the `try` or `with` around it.
        # The generated code looked only on back-edges, and the signal surfaced wherever the next loop was
        # (CPython's test_signal). The breaker is the version when nothing is pending, so the one compare made here
        # for the version is made on the whole word instead - an instruction less on every call - and when it is
        # not the version that moved, the pending work is run as a back-edge runs it (paal_check_periodic, by way of
        # paal_check_pending), with the frame as the call left it: the result in its slot, the stackpointer above
        # it, every deferred local written back before the call and read back after the instruction (_step). What
        # it raises is raised at this CALL. The helper is not handed the frame, and the block after is named a join
        # for the slot forwarding: so the path that never takes this one keeps what it knew - the stackpointer's
        # store still held back, the result still in its register - and pays nothing for it.
        if self._entry_ivers is None or self._inline_ctx is not None or self._cur_region:
            return
        nxt = self._next_offset.get(instr.offset)
        if nxt is None:
            return
        breaker = self._b.load(self._b.add(self._tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L)
        slow = self._new_cont(cold=True)
        pending = self._new_cont(cold=True)
        checked = self._new_cont(cold=True)
        deopt = self._new_cont(cold=True)
        cont = self._new_cont()
        self._b.jnz(self._b.cmp('cnel', breaker, self._entry_ivers, ty=Ty.W), slow, cont)
        self._b.block(slow)
        ver = self._b.and_(breaker, ~_OBJ.eval_events_mask)
        self._b.jnz(self._b.cmp('cnel', ver, self._entry_ivers, ty=Ty.W), deopt, pending)
        self._b.block(pending)
        self._sync_sp(depth_after)
        self._set_instr_ptr(instr)
        # 0: the pending work raised; 2: monitoring now wants this frame's events; 1: go on
        res = check.not_none(self._b.call(
            self._fnptr(self._h['paal_check_pending']), [(Ty.L, self._tstate)], ty=Ty.L))
        self._b.jnz_nonnull(res, checked, self._error_dest(instr, depth_after))
        self._b.block(checked)
        self._b.jnz(self._b.cmp('ceql', res, 2, ty=Ty.W), deopt, cont)
        self._b.block(deopt)
        self._b.set_stacktop(self._nlp + depth_after)
        self._fl_flush_side()
        self._b.set_instr_ptr(nxt)
        self._b.ret(_DEOPT_SENTINEL)
        self._b.fn.meta.setdefault('forward_joins', set()).add(cont)
        self._b.block(cont)

    def _close_slot(self, index: int, shim: str) -> None:
        # shim: 'paal_sr_close' / 'paal_sr_xclose' - the op's name (both are runtime ops now, expanded inline).
        # CPython's close discipline (docs/42): the slot is overwritten with NULL before its value is closed. The slot
        # is usually still below the stackpointer, and the free-threaded GC's mark-alive pass dereferences every
        # visible stackref - so a closed (perhaps freed) value left there is a use-after-free if a later close runs a
        # __del__ that collects.
        ref = self._b.load(self._slot_addr(index), ty=Ty.L)
        self._b.store(self._b.sr_null(), self._slot_addr(index), ty=Ty.L)
        if shim == 'paal_sr_xclose':
            self._b.sr_xclose(ref)
        else:
            self._b.sr_close(ref)

    # exception routing: the error edge of a may_error site at operand depth `fault_depth`

    def _emit_inline_deopt(self, label: str, fault_depth: int, ctx: _InlineCtx) -> None:
        # A deopt block for a may-error op inside an inlined callee body: release the live scratch refs (the callee
        # operand stack up to this op's depth, and the owned arg dups) - the scratch is not a real frame, so nothing
        # will - then deopt-to-ceval at the CALL. The caller's call window is intact, so ceval re-runs the whole call in
        # a real callee frame: correct result AND correct traceback. (Sound because the callee is side-effect-free until
        # any deopt.) Emitted after the body with the CALLER's state restored: scratch is addressed via ctx.scratch
        # (lp-independent), and when the CALL sits in a carried region the carried locals are reboxed to localsplus
        # first - ceval must see them boxed. With _inline_ctx cleared by then, the flush's rebox OOM edge routes to
        # the frame exit instead of queueing another inline deopt (no regress).
        self._b.block(label, cold=True)
        # the op's live operand-stack inputs and the body's locals (scratch) - arguments (borrows: no-op closes) and its
        # own, NULL or bound: one call each (docs/53)
        self._close_slots_cold(self._b.add(ctx.scratch, ctx.callee_nlp * 8), fault_depth)
        self._close_slots_cold(ctx.scratch, ctx.callee_nlp)
        if ctx.outer_call is not None:
            # a nested body (docs/44): continue as the enclosing body's deopt at its CALL - emitted with the enclosing
            # body's state restored, so this queues on its deopt list
            self._b.jmp(self._error_dest(ctx.outer_call, ctx.outer_call.stack_depth))
            return
        if self._cur_region:
            self._flush_carried(ctx.call_instr.stack_depth)
        self._b.set_stacktop(ctx.call_nlp + ctx.call_instr.stack_depth)
        self._fl_flush_side()  # the caller's deferred float locals (docs/48)
        self._b.set_instr_ptr(ctx.call_instr.resume_offset)
        self._b.ret(_DEOPT_SENTINEL)

    def _inline_builtin_call(self, instr: DecodedInstr, bc: BuiltinCall) -> None:
        # CALL of `type` with one argument, or of `isinstance`, inside a body (docs/62): the callable exactly the
        # planned builtin and no self - else the inline deopt. type(x) is the argument's type, newly referenced.
        # isinstance is answered as a caller's is (_builtin_isinstance) wherever that runs no Python - the exact type,
        # a plain class by the mro or the negative table - and past that by what is remembered alone
        # (paal_isinstance_remembered: an ABC's answer, a tuple of such): not known is the inline deopt too. The
        # interpreter then runs the call the body stands for, the function itself runs compiled, and its own
        # isinstance - a real one - leaves the answer for the next time.
        n_in = 2 + instr.oparg
        depth = instr.stack_depth
        base = self._nlp + depth - n_in
        deopt = self._error_dest(instr, depth)
        callable_o = self._borrow_obj(self._b.load(self._slot_addr(base), ty=Ty.L))
        same = self._new_cont()
        no_self = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', callable_o, bc.func_addr, ty=Ty.W), same, deopt)
        self._b.block(same)
        self._b.jnz(self._b.sr_is_null(self._b.load(self._slot_addr(base + 1), ty=Ty.L)), no_self, deopt)
        self._b.block(no_self)
        res: Value
        if bc.kind == 'type1':
            arg = self._borrow_obj(self._b.load(self._slot_addr(base + 2), ty=Ty.L))
            res = self._b.sr_new(self._py_type(arg))
        elif bc.kind == 'isinstance':
            scratch = check.not_none(self._builtin_scratch)
            met = self._new_cont()
            self._builtin_isinstance(instr, bc, base, scratch, met, remembered_only=True)
            self._b.block(met)
            res = self._materialize_bool(self._b.load(scratch, ty=Ty.L), invert_bit=0)
        else:
            raise UnsupportedError('inline', f'a {bc.kind} call planned in a body')
        self._close_slot(base, 'paal_sr_close')       # the builtin
        self._close_slot(base + 1, 'paal_sr_xclose')  # the NULL self
        for k in range(instr.oparg):
            self._close_slot(base + 2 + k, 'paal_sr_close')
        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(depth - n_in + 1)

    def _inline_weakref_call(self, instr: DecodedInstr) -> None:
        # CALL of a weakref with no arguments inside a body (docs/53): the callable exactly weakref.ref (a subclass
        # could define __call__) - else the inline deopt - then PyWeakref_GetRef in C, which runs no Python: the
        # referent (owned) or None. The window [callable, NULL] is consumed; the result takes the callable's slot.
        depth = instr.stack_depth
        base = self._nlp + depth - 2
        callable_o = self._borrow_obj(self._b.load(self._slot_addr(base), ty=Ty.L))
        ok = self._new_cont()
        self._b.jnz(
            self._b.cmp('ceql', self._py_type(callable_o), _OBJ.weakref_type_addr, ty=Ty.W),
            ok, self._error_dest(instr, depth))
        self._b.block(ok)
        res = check.not_none(self._b.call(self._fnptr(self._h['paal_weakref_call']), [(Ty.L, callable_o)], ty=Ty.L))
        self._close_slot(base, 'paal_sr_close')       # the weakref
        self._close_slot(base + 1, 'paal_sr_xclose')  # the NULL
        self._b.store(self._b.sr_steal(res), self._slot_addr(base), ty=Ty.L)
        self._sync_sp(depth - 1)

    def _close_slots_cold(self, first: Value, n: int) -> None:
        # Close `n` slots from `first` on a path that almost never runs (docs/53): a landing pad's unwind, a deopt. One
        # call into the runtime (paal_close_slots: NULL each slot, then close it - the close discipline) instead of the
        # inline refcount form per slot, which is code the hot path never sees and pyqbe pays for all the same.
        if n > 0:
            self._b.call(self._fnptr(self._h['paal_close_slots']), [(Ty.L, first), (Ty.L, Const(n))], ty=None)

    def _emit_traceback_here(self) -> None:
        self._b.call(
            self._fnptr(self._h['paal_traceback_here']), [(Ty.L, self._tstate), (Ty.L, self._frame)], ty=None)

    def _error_dest(
            self,
            instr: DecodedInstr,
            fault_depth: int,
            *,
            traceback: bool = True,
            restored: bool = False,
    ) -> str:
        # No protecting handler -> the frame exit (return NULL; the runtime records the traceback and unwinds). Else a
        # landing pad that unwinds to the handler and jumps into it. The pad is keyed by (handler, fault_depth, offset)
        # so identical sites reuse one; it is emitted after all blocks (run()), since it can't sit inside its firing
        # block. offset matters only when `lasti` (the pushed faulting-offset differs).
        if self._inline_ctx is not None:  # a may-error op inside an inlined body: clean up scratch + deopt-to-ceval
            deopt = self._new_cont(cold=True)
            self._inline_deopts.append((deopt, fault_depth))  # emitted after the body (can't disturb the current block)
            return deopt
        if self._cur_region and self._carried_scratch:
            # a generic may-error edge inside a carried region (the analysis admits exactly one: the backedge's
            # periodic check; no handler covers region code). Flush the carried locals, then the frame exit - so an
            # interrupt's traceback sees current values, not the stale pre-loop boxes (a doc-28-class gap, docs/33).
            label = self._region_error_pads.get((fault_depth, traceback))
            if label is None:
                label = f'rpad{len(self._region_error_pads)}'
                self._region_error_pads[(fault_depth, traceback)] = label
            return label
        h = instr.handler
        if h is None:
            return _ERROR_LABEL if traceback else _ERROR_RAW_LABEL
        # `restored` (RERAISE with an oparg, which has just put frame->instr_ptr back to the `lasti` its own handler
        # was given): a handler that wants `lasti` gets that one again, read from the frame - no site's constant
        restored = restored and h.lasti
        offset = -1 if restored else instr.offset
        key = _PadKey(h.target, h.level, h.lasti, fault_depth, offset, traceback, restored)
        label = self._pads.get(key)
        if label is None:
            label = f'xpad{len(self._pads)}'
            self._pads[key] = label
            self._pad_specs.append(_PadSpec(label, h, fault_depth, offset, traceback, restored))
        return label

    def _emit_pad(self, spec: _PadSpec) -> None:
        label, handler, fault_depth, offset = spec.label, spec.handler, spec.fault_depth, spec.offset
        self._b.block(label, cold=True)
        if spec.traceback:
            # ceval's `error:`: this frame enters the traceback before the handler search (not for a re-raise)
            self._emit_traceback_here()
        # Take the raised exception first (owned), so the unwinding closes below can't lose it to a finalizer. Then
        # unwind the operand stack from the fault depth down to the handler level, closing each slot (XCLOSE: a slot may
        # hold a NULL marker). Push the faulting offset when the handler wants it (lasti), then the exception. The
        # handler block begins at depth level(+1 for lasti)+1 - the seed the front-end gave it.
        exc = check.not_none(self._b.call(
            self._fnptr(self._h['PyErr_GetRaisedException']), [(Ty.L, self._tstate)], ty=Ty.L,
        ))
        self._close_slots_cold(self._slot_addr(self._nlp + handler.level), fault_depth - handler.level)
        slot = handler.level
        if handler.lasti and spec.restored:
            # ceval's unwinder pushes _PyInterpreterFrame_LASTI(frame): where frame->instr_ptr is. For an error that
            # is the faulting instruction (below). For a RERAISE with an oparg it is the `lasti` that instruction has
            # just restored - the original fault, carried from each cleanup handler to the one around it - and not
            # the RERAISE's own place (docs/70): pushed as a constant, the outer handler's RERAISE then left the
            # frame's instr_ptr in the inner cleanup, and a frame left that way said so - `tb_frame.f_lineno` after
            # `with ...: 1/0` was the `with` line, and after an `except ... as e:` body's error None (CPython's own
            # test_exceptions.PEP626Tests, once the soak ran them compiled).
            ip = self._b.load(self._b.add(self._frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)
            index = self._b.div(self._b.sub(ip, self._b.bytecode), _OBJ.codeunit_size)
            self._b.store(
                self._b.add(self._b.mul(index, _OBJ.stackref_int_scale), _OBJ.stackref_int_tag),
                self._slot_addr(self._nlp + slot), ty=Ty.L)
            slot += 1
        elif handler.lasti:
            # lasti exactly as ceval's unwinder pushes it - PyStackRef_TagInt of the faulting instruction's code-unit
            # index, a constant here - so a frame that deopts inside the handler resumes in ceval with the stack ceval
            # expects (a PyLong here was read by ceval's RERAISE as a tagged int: a garbage instr_ptr; docs/41)
            self._b.store(
                Const(_OBJ.tag_int(offset // _OBJ.codeunit_size)), self._slot_addr(self._nlp + slot), ty=Ty.L)
            slot += 1
        exc_ref = self._b.sr_steal(exc)
        self._b.store(exc_ref, self._slot_addr(self._nlp + slot), ty=Ty.L)
        self._sync_sp(slot + 1)
        self._b.jmp(f'bb{handler.target}')

    def _lower_reraise(self, instr: DecodedInstr) -> None:
        # RERAISE(oparg): steal the exception on top, set it as raised, and re-enter unwinding at this instruction's
        # error dest (an enclosing handler if the RERAISE is itself protected, else the frame exit). oparg 1 or 2 first
        # restores frame->instr_ptr from values[0], the `lasti` the landing pad pushed - CPython's tagged int of the
        # faulting instruction's code-unit index - so the re-raised exception's traceback points at the original fault.
        if instr.oparg not in (0, 1, 2):
            raise UnsupportedError('reraise_oparg', f'RERAISE {instr.oparg} unsupported')
        n_in = instr.opinfo.pops(instr.oparg)
        base = self._nlp + instr.stack_depth - n_in
        if instr.oparg:
            # frame->instr_ptr = bytecode + PyStackRef_UntagInt(values[0]) (code units), inline
            lasti_ref = self._b.load(self._slot_addr(base), ty=Ty.L)
            index = self._b.sar(lasti_ref, _OBJ.stackref_int_shift)
            ip = self._b.add(self._b.bytecode, self._b.mul(index, _OBJ.codeunit_size))
            self._b.store(ip, self._b.add(self._frame, _OBJ.frame_instr_ptr_offset), ty=Ty.L)
        exc_ref = self._b.load(self._slot_addr(base + instr.oparg), ty=Ty.L)  # exc_st is the top input
        exc_o = self._b.sr_as_obj_steal(exc_ref)
        self._b.call(self._fnptr(self._h['PyErr_SetRaisedException']), [(Ty.L, exc_o)], ty=None)  # steals exc_o
        depth_after = instr.stack_depth - n_in + instr.opinfo.pushes(instr.oparg)
        self._sync_sp(depth_after)
        # a re-raise goes straight to exception_unwind in ceval: no new traceback entry (docs/41)
        self._b.jmp(self._error_dest(instr, depth_after, traceback=False, restored=bool(instr.oparg)))

    def _lower_raise(self, instr: DecodedInstr) -> None:
        # RAISE_VARARGS(oparg): steal the oparg operands (exc, then cause), call paal_raise (which always leaves an
        # exception set), then re-enter unwinding at this instruction's error dest. oparg 0 = bare re-raise (no args).
        oparg = instr.oparg
        if oparg > 2:
            raise UnsupportedError('raise_oparg', f'RAISE_VARARGS {oparg} unsupported')
        base = self._nlp + instr.stack_depth - oparg  # args[oparg] window at [base .. base+oparg)

        def steal(slot: int) -> Value:
            ref = self._b.load(self._slot_addr(slot), ty=Ty.L)
            return self._b.sr_as_obj_steal(ref)

        exc: Value = steal(base) if oparg >= 1 else Const(0)      # NULL for a bare raise
        cause: Value = steal(base + 1) if oparg == 2 else Const(0)
        depth_after = instr.stack_depth - oparg  # the operands are consumed (stolen into exc/cause)
        self._sync_sp(depth_after)
        self._set_instr_ptr(instr)
        self._b.call(
            self._fnptr(self._h['paal_raise']),
            [(Ty.L, self._tstate), (Ty.L, exc), (Ty.L, cause)],
            ty=Ty.W,  # returns an int we don't branch on: paal_raise always leaves an exception set
        )
        # ceval: `raise X` goes to error: (this frame enters the traceback); a bare `raise` re-raises the handled
        # exception straight to exception_unwind - its traceback already has this frame (docs/41)
        self._b.jmp(self._error_dest(instr, depth_after, traceback=oparg != 0))

    def _lower_build(self, instr: DecodedInstr, build: BuildContainer) -> Env:
        # BUILD_LIST/TUPLE/SET/MAP. The values[] window is at localsplus[base..base+n_in) (n_in = oparg, or 2*oparg
        # for MAP). paal_build_* borrows the values into the fresh container (leaving them live); on success we steal
        # the container, close each input (safe here: the container holds a ref to each, so closing never dealloc's),
        # and push the container over the window. On error the inputs stay live at full depth for frame teardown.
        oparg = instr.oparg
        n_in = instr.opinfo.pops(oparg)
        base = self._nlp + instr.stack_depth - n_in

        self._sync_sp(instr.stack_depth)  # values GC-visible during allocation
        self._set_instr_ptr(instr)
        res_o = check.not_none(self._b.call(
            self._fnptr(self._h[build.shim]),
            [(Ty.L, self._slot_addr(base)), (Ty.W, Const(oparg))],
            ty=Ty.L,
        ))
        cont = self._new_cont()
        self._b.jnz_nonnull(res_o, cont, self._error_dest(instr, instr.stack_depth))
        self._b.block(cont)

        res = self._b.sr_steal(res_o)
        for k in range(n_in):
            self._close_slot(base + k, 'paal_sr_close')
        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - n_in + 1)
        return {build.out: res}

    def _lower_compare(self, instr: DecodedInstr, marker: CompareOp) -> Env:
        # COMPARE_OP (left, right -- res). res_o = PyObject_RichCompare(left, right, oparg>>5); when oparg&16 is set,
        # coerce it to a bool (PyObject_IsTrue + Py_DECREF of res_o). oparg is a compile-time constant here, so only the
        # taken arm is emitted; all three C-API calls are direct (paal.symbols resolves them) - no paal_rich_compare.
        oparg = instr.oparg
        n_in = 2
        base = self._nlp + instr.stack_depth - n_in  # left at base, right at base+1

        left = self._b.load(self._slot_addr(base), ty=Ty.L)
        right = self._b.load(self._slot_addr(base + 1), ty=Ty.L)
        left_o = self._b.sr_as_obj_borrow(left)
        right_o = self._b.sr_as_obj_borrow(right)

        if self._feedback is not None and instr.offset in self._feedback.sites:
            self._emit_feedback(instr, base)  # record operand types for int comparison specialization

        self._sync_sp(instr.stack_depth)  # inputs GC-visible across the (arbitrary-Python) comparison
        self._set_instr_ptr(instr)
        res_o = check.not_none(self._b.call(
            self._fnptr(self._h['PyObject_RichCompare']),
            [(Ty.L, left_o), (Ty.L, right_o), (Ty.W, Const(oparg >> 5))],
            ty=Ty.L,
        ))
        cont = self._new_cont()
        # NULL -> handler/exit; inputs live
        self._b.jnz_nonnull(res_o, cont, self._error_dest(instr, instr.stack_depth))
        self._b.block(cont)

        # DECREF_INPUTS on the success path: left, right are owned and no longer needed (res_o is independent).
        self._close_slot(base, 'paal_sr_close')
        self._close_slot(base + 1, 'paal_sr_close')

        if oparg & 16:
            # cast to bool: b = PyObject_IsTrue(res_o); Py_DECREF(res_o); ERROR_IF(b < 0); res = b ? True : False. The
            # inputs are already closed, so sync to the post-pop depth: on an IsTrue error nothing of ours is live
            # (res_o is decref'd before the check), and res_o survives IsTrue by its own refcount (not a stack slot).
            self._sync_sp(instr.stack_depth - n_in)
            self._set_instr_ptr(instr)
            b = check.not_none(self._b.call(self._fnptr(self._h['PyObject_IsTrue']), [(Ty.L, res_o)], ty=Ty.W))
            self._b.call(self._fnptr(self._h['Py_DecRef']), [(Ty.L, res_o)], ty=None)
            neg = self._b.cmp('csltw', b, 0, ty=Ty.W)
            cont2 = self._new_cont()
            self._b.jnz(neg, self._error_dest(instr, instr.stack_depth - n_in), cont2)
            self._b.block(cont2)
            res = self._materialize_bool(b, invert_bit=0)
        else:
            res = self._b.sr_steal(res_o)

        self._b.store(res, self._slot_addr(base), ty=Ty.L)
        self._sync_sp(instr.stack_depth - n_in + 1)
        return {marker.out: res}

    def _lower_set_function_attribute(self, instr: DecodedInstr) -> Env:
        # SET_FUNCTION_ATTRIBUTE(oparg) (attr, func -- func): steal attr into func's slot, pass func through. func moves
        # down into the (consumed) attr slot. No may_error (the annotate qualname fix is best-effort in the shim).
        base = self._nlp + instr.stack_depth - 2  # attr at base, func at base+1
        attr_ref = self._b.load(self._slot_addr(base), ty=Ty.L)
        func_ref = self._b.load(self._slot_addr(base + 1), ty=Ty.L)
        attr_o = self._b.sr_as_obj_steal(attr_ref)
        func_o = self._b.sr_as_obj_borrow(func_ref)
        self._b.call(
            self._fnptr(self._h['paal_set_function_attribute']),
            [(Ty.L, func_o), (Ty.W, Const(instr.oparg)), (Ty.L, attr_o)],
            ty=None,
        )
        self._b.store(func_ref, self._slot_addr(base), ty=Ty.L)  # func_out = func_in, at the bottom slot
        self._sync_sp(instr.stack_depth - 1)  # popped attr+func, pushed func
        return {}

    def _lower_unpack(self, instr: DecodedInstr) -> Env:
        # UNPACK_SEQUENCE (seq -- v[oparg]). Steal seq, then paal_unpack_sequence writes the oparg elements into the
        # window at [base .. base+oparg) via a pointer one past it (sp[-1] = first element, on top). res == 0 is error.
        oparg = instr.oparg
        base = self._nlp + instr.stack_depth - 1  # seq's slot (the only input)
        seq_ref = self._b.load(self._slot_addr(base), ty=Ty.L)
        done = None
        if self._direct_calls and oparg <= 8:
            # CPython's UNPACK_SEQUENCE_TWO_TUPLE / _TUPLE (docs/43): an exact tuple of exactly oparg items - immutable,
            # so a new reference to each item, first item on top. The tuple's slot is overwritten before the tuple is
            # closed; closing an exact tuple runs no Python (each item still has our reference).
            done = self._new_cont()
            generic = self._new_cont(cold=True)
            tup = self._borrow_obj(seq_ref)
            is_tuple = self._new_cont()
            not_tuple = self._new_cont()
            sized = self._new_cont()
            seq_type = self._py_type(tup)
            self._b.jnz(self._b.cmp('ceql', seq_type, _OBJ.tuple_type_addr, ty=Ty.W), is_tuple, not_tuple)
            # CPython's UNPACK_SEQUENCE_LIST (docs/48): an exact list of exactly oparg items, read under its lock in
            # paal_unpack_list - the items written over the window (the list's own slot included: it is held in
            # seq_ref, and nothing allocates before it is closed)
            self._b.block(not_tuple)
            is_list = self._new_cont()
            listed = self._new_cont()
            self._b.jnz(self._b.cmp('ceql', seq_type, _OBJ.list_type_addr, ty=Ty.W), is_list, generic)
            self._b.block(is_list)
            unpacked = check.not_none(self._b.call(
                self._fnptr(self._h['paal_unpack_list']),
                [(Ty.L, tup), (Ty.L, Const(oparg)), (Ty.L, self._slot_addr(base))], ty=Ty.W))
            self._b.jnz(unpacked, listed, generic)
            self._b.block(listed)
            self._b.sr_close(seq_ref)
            self._sync_sp(instr.stack_depth - 1 + oparg)
            self._b.jmp(done)
            self._b.block(is_tuple)
            size = self._b.load(self._b.add(tup, _OBJ.var_size_offset), ty=Ty.L)
            self._b.jnz(self._b.cmp('ceql', size, oparg, ty=Ty.W), sized, generic)
            self._b.block(sized)
            items = [
                self._b.sr_new(self._b.load(self._b.add(tup, _OBJ.tuple_items_offset + 8 * i), ty=Ty.L))
                for i in range(oparg)
            ]
            for i, ref in enumerate(items):
                self._b.store(ref, self._slot_addr(base + oparg - 1 - i), ty=Ty.L)
            self._b.sr_close(seq_ref)
            self._sync_sp(instr.stack_depth - 1 + oparg)
            self._b.jmp(done)
            self._b.block(generic)
            if self._fl_leaves(instr, instr.stack_depth):  # the generic unpack runs __iter__ (docs/48)
                self._b.block(self._new_cont())  # (unreachable: the rest of the generic path below)
        seq_o = self._b.sr_as_obj_steal(seq_ref)
        self._sync_sp(instr.stack_depth - 1)  # seq consumed (stolen); the output window is not live yet
        self._set_instr_ptr(instr)
        res = check.not_none(self._b.call(
            self._fnptr(self._h['paal_unpack_sequence']),
            [(Ty.L, self._tstate), (Ty.L, seq_o), (Ty.W, Const(oparg)), (Ty.L, self._slot_addr(base + oparg))],
            ty=Ty.W,
        ))
        bad = self._b.cmp('ceqw', res, 0, ty=Ty.W)  # 1 iff res == 0 (error)
        cont = self._new_cont()
        self._b.jnz(bad, self._error_dest(instr, instr.stack_depth - 1), cont)
        self._b.block(cont)
        self._sync_sp(instr.stack_depth - 1 + oparg)  # the oparg unpacked values are now live
        if done is not None:
            self._b.jmp(done)
            self._b.block(done)
        return {}

    def _lower_swap(self, instr: DecodedInstr, marker: SwapOp) -> Env:
        # SWAP(oparg): exchange the top slot with the one oparg-deep below it. Both ends stay on the stack (all peek),
        # so this is a pure two-slot memory swap - no refcount change, no Python, no stack-depth change. The window in
        # between is untouched. This is oparg-deep addressing at its simplest: address base and base+oparg-1 directly.
        del marker
        oparg = instr.oparg
        n_in = instr.opinfo.pops(oparg)  # bottom + unused[oparg-2] + top = oparg
        base = self._nlp + instr.stack_depth - n_in
        lo = self._slot_addr(base)
        hi = self._slot_addr(base + oparg - 1)
        a = self._b.load(lo, ty=Ty.L)
        b = self._b.load(hi, ty=Ty.L)
        self._b.store(b, lo, ty=Ty.L)
        self._b.store(a, hi, ty=Ty.L)
        self._sync_sp(instr.stack_depth)  # no net push/pop
        return {}

    def _lower_load_special(self, instr: DecodedInstr) -> Env:
        # LOAD_SPECIAL (self -- method, self_or_null), ceval's _INSERT_NULL + _LOAD_SPECIAL: move self up a slot, put a
        # NULL below it, then let paal_load_special resolve the special method in place (docs/41).
        depth = instr.stack_depth
        base = self._nlp + depth - 1
        self_ref = self._b.load(self._slot_addr(base), ty=Ty.L)
        self._b.store(self_ref, self._slot_addr(base + 1), ty=Ty.L)
        self._b.store(self._b.sr_null(), self._slot_addr(base), ty=Ty.L)
        self._sync_sp(depth + 1)
        self._set_instr_ptr(instr)
        ok = check.not_none(self._b.call(
            self._fnptr(self._h['paal_load_special']),
            [(Ty.L, self._tstate), (Ty.L, self._slot_addr(base)), (Ty.W, Const(instr.oparg))],
            ty=Ty.W,
        ))
        cont = self._new_cont()
        self._b.jnz(self._b.cmp('csgtw', ok, 0, ty=Ty.W), cont, self._error_dest(instr, depth + 1))
        self._b.block(cont)
        return {}

    def _lower_with_except_start(self, instr: DecodedInstr) -> Env:
        # WITH_EXCEPT_START (exit_func, exit_self, lasti, prev, val -- ..., res): __exit__(type, val, tb) for the
        # exception being handled; the five inputs stay, the result is pushed (docs/41).
        depth = instr.stack_depth
        base = self._nlp + depth - 5
        self._sync_sp(depth)
        self._set_instr_ptr(instr)
        res_o = check.not_none(self._b.call(
            self._fnptr(self._h['paal_with_except_start']), [(Ty.L, self._slot_addr(base))], ty=Ty.L))
        cont = self._new_cont()
        self._b.jnz_nonnull(res_o, cont, self._error_dest(instr, depth))
        self._b.block(cont)
        self._b.store(self._b.sr_steal(res_o), self._slot_addr(self._nlp + depth), ty=Ty.L)
        self._sync_sp(depth + 1)
        self._post_call_monitoring_check(instr, depth + 1)  # __exit__ is Python: a debugger can arrive there too
        return {}

    def _lower_push_exc_info(self, instr: DecodedInstr) -> Env:
        # PUSH_EXC_INFO (exc -- prev_exc, new_exc). paal_push_exc_info installs `exc` as the current handled exception
        # and hands back the previous one (owned, or None). new_exc is the same incoming stackref moved up one slot;
        # prev_exc is pushed below it. No may_error (only refcount + the interpreter-internal swap).
        base = self._nlp + instr.stack_depth - 1  # exc at base
        exc_ref = self._b.load(self._slot_addr(base), ty=Ty.L)
        exc_o = self._b.sr_as_obj_borrow(exc_ref)
        prev_o = check.not_none(self._b.call(
            self._fnptr(self._h['paal_push_exc_info']), [(Ty.L, self._tstate), (Ty.L, exc_o)], ty=Ty.L,
        ))
        prev_ref = self._b.sr_steal(prev_o)
        self._b.store(exc_ref, self._slot_addr(base + 1), ty=Ty.L)   # new_exc = exc (moved up)
        self._b.store(prev_ref, self._slot_addr(base), ty=Ty.L)      # prev_exc below it
        self._sync_sp(instr.stack_depth + 1)
        return {}

    def _lower_for_iter(self, instr: DecodedInstr, successors: tuple[str, ...]) -> None:
        # FOR_ITER (iter -- iter, next). iter is a pass-through kept at `base`; `next` is pushed at base+1 on success.
        # paal_for_iter advances the iterator: a non-null result means another value (steal it, push, fall through to
        # the body); a null result is either clean exhaustion (jump to the loop-exit target, iter still live for it to
        # close) or a real error, told apart by whether an exception is set. The optimizing tier first tries CPython's
        # FOR_ITER_LIST / _TUPLE / _RANGE inline (docs/43), falling back to that call on any guard miss.
        exhausted_target, fallthrough = successors
        entry = instr.stack_depth
        base = self._nlp + entry - 1  # iter's operand-stack slot (inputs[0], kept)
        # a carried loop's header (docs/44): the exhausted edge leaves the region through a carried flush; the generic
        # path - __next__ is arbitrary Python - spills the carried locals around its call (flushed before, re-read
        # guarded after), and its own exits, flushed already, go straight out
        carried = self._loop is not None and self._cur_is_header and bool(self._carried_scratch)

        iter_ref = self._b.load(self._slot_addr(base), ty=Ty.L)
        has_next = self._new_cont()
        exhausted = self._new_cont()
        generic = self._new_cont(cold=True)
        if self._direct_calls:
            self._for_iter_inline(instr, iter_ref, base + 1, has_next, exhausted, generic)
        else:
            self._b.jmp(generic)

        # deferred float locals (docs/48): every pending one written back before __next__, those the code after relies
        # on re-read after - on both of its outcomes
        reload = self._fl_active() and bool(self._fl_dirty)
        self._b.block(generic)
        if carried:
            self._flush_carried(entry)
        elif self._fl_active():
            self._sync_sp(entry)
            self._fl_flush_side()
        self._sync_sp(entry)  # iter must stay GC-visible across the iterator's (arbitrary-Python) __next__
        self._set_instr_ptr(instr)
        next_o = check.not_none(self._b.call(
            self._fnptr(self._h['paal_for_iter']),
            [(Ty.L, self._tstate), (Ty.L, iter_ref)],
            ty=Ty.L,
        ))
        got = self._new_cont()
        no_next = self._new_cont()
        self._b.jnz_nonnull(next_o, got, no_next)

        self._b.block(got)
        self._b.store(self._b.sr_steal(next_o), self._slot_addr(base + 1), ty=Ty.L)
        if carried or reload:
            # re-read the carried locals: the call may have rebound one through the frame's f_locals. A miss resumes
            # the body's first instruction in ceval, the frame boxed and [iter, next] on its stack.
            reloaded = self._new_cont()
            bail = self._new_cont()
            if carried:
                self._unbox_carried(bail, check_null=True)
            if reload:
                self._fl_reload(bail)
            self._b.jmp(reloaded)
            self._b.block(bail)
            self._emit_deopt_to_ceval(self._first_of(fallthrough))
            self._b.block(reloaded)
        self._b.jmp(has_next)

        self._b.block(no_next)
        err = check.not_none(self._b.call(self._fnptr(self._h['paal_err_occurred']), [(Ty.L, self._tstate)], ty=Ty.L))
        # exception set -> handler/exit; else exhausted
        if carried:
            # (flushed already: no region pad, no second flush - which would overwrite a value the call rebound)
            self._cur_region = False
            error = self._error_dest(instr, entry)
            self._cur_region = True
            gone = self._new_cont()
            self._b.jnz_nonnull(err, error, gone)
            self._b.block(gone)
            self._sync_sp(entry)
            self._fl_reload_or_exit(reload, exhausted_target)
            self._b.jmp(exhausted_target)
        else:
            gone = self._new_cont() if reload else exhausted
            self._b.jnz_nonnull(err, self._error_dest(instr, entry), gone)
            if reload:
                self._b.block(gone)
                self._fl_reload_or_exit(reload, exhausted_target)
                self._b.jmp(exhausted)

        self._b.block(has_next)
        self._sync_sp(entry + 1)  # [iter, next]
        self._b.jmp(fallthrough)

        self._b.block(exhausted)
        if carried:
            self._flush_carried(entry)
        self._sync_sp(entry)  # [iter] stays for the loop-exit block (POP_ITER) to close
        self._b.jmp(exhausted_target)

    def _for_iter_inline(
            self,
            instr: DecodedInstr,
            iter_ref: Value,
            next_slot: int,
            has_next: str,
            exhausted: str,
            generic: str,
    ) -> None:
        # CPython's FOR_ITER_LIST / _TUPLE / _RANGE in the free-threaded build (docs/43), dispatched on the iterator's
        # exact type. Each needs the iterator uniquely referenced (owned by this thread, one local reference, no shared
        # ones), so no other thread can advance it meanwhile. No Python runs on any of these paths.
        it = self._borrow_obj(iter_ref)
        tp = self._py_type(it)
        slot = self._slot_addr(next_slot)

        def unique_or(miss: str) -> None:
            ok_tid = self._new_cont()
            ok_local = self._new_cont()
            ok_shared = self._new_cont()
            tid = self._b.load(self._b.add(it, _OBJ.ob_tid_offset), ty=Ty.L)
            self._b.jnz(self._b.cmp('ceql', tid, self._b.tid, ty=Ty.W), ok_tid, miss)
            self._b.block(ok_tid)
            local = self._b.load_u32(self._b.add(it, _OBJ.ob_ref_local_offset))
            self._b.jnz(self._b.cmp('ceql', local, 1, ty=Ty.W), ok_local, miss)
            self._b.block(ok_local)
            shared = self._b.load(self._b.add(it, _OBJ.ob_ref_shared_offset), ty=Ty.L)
            self._b.jnz(self._b.cmp('ceql', shared, 0, ty=Ty.W), ok_shared, miss)
            self._b.block(ok_shared)

        is_list = self._new_cont()
        not_list = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', tp, _OBJ.listiter_type_addr, ty=Ty.W), is_list, not_list)

        # -- a list iterator: _PyList_GetItemRefNoLock, transcribed (the list owned by this thread or shared, so a
        # concurrent resize frees the old item array through QSBR; capacity from the array's header)
        self._b.block(is_list)
        unique_or(generic)
        seq = self._b.load(self._b.add(it, _OBJ.seqiter_seq_offset), ty=Ty.L)
        has_seq = self._new_cont()
        self._b.jnz_nonnull(seq, has_seq, generic)
        self._b.block(has_seq)
        owned = self._b.cmp('ceql', self._b.load(self._b.add(seq, _OBJ.ob_tid_offset), ty=Ty.L), self._b.tid, ty=Ty.W)
        shared_bit = self._b.and_(
            self._b.load(self._b.add(seq, _OBJ.ob_gc_bits_offset), ty=Ty.W, op='loadub'), _OBJ.gc_bits_shared, ty=Ty.W)
        readable = self._new_cont()
        self._b.jnz(self._b.or_(owned, shared_bit, ty=Ty.W), readable, generic)
        self._b.block(readable)
        index_addr = self._b.add(it, _OBJ.seqiter_index_offset)
        idx = self._b.load(index_addr, ty=Ty.L)
        list_done = self._new_cont()
        in_size = self._new_cont()
        size = self._b.load(self._b.add(seq, _OBJ.var_size_offset), ty=Ty.L)
        self._b.jnz(self._b.cmp('cultl', idx, size, ty=Ty.W), in_size, list_done)
        self._b.block(in_size)
        items = self._b.load(self._b.add(seq, _OBJ.list_items_offset), ty=Ty.L)
        has_items = self._new_cont()
        self._b.jnz_nonnull(items, has_items, list_done)
        self._b.block(has_items)
        in_cap = self._new_cont()
        cap = self._b.load(self._b.sub(items, 8), ty=Ty.L)
        self._b.jnz(self._b.cmp('cultl', idx, cap, ty=Ty.W), in_cap, list_done)
        self._b.block(in_cap)
        item_addr = self._b.add(items, self._b.mul(idx, 8))
        obj = self._b.load(item_addr, ty=Ty.L)
        has_obj = self._new_cont()
        self._b.jnz_nonnull(obj, has_obj, generic)  # (a lost race: the slow path)
        self._b.block(has_obj)
        ref = self._b.sr_try_new_compare(item_addr, obj)
        took = self._new_cont()
        self._b.jnz_nonnull(ref, took, generic)
        self._b.block(took)
        self._b.store(self._b.add(idx, 1), index_addr, ty=Ty.L)
        self._b.store(ref, slot, ty=Ty.L)
        self._b.jmp(has_next)
        self._b.block(list_done)  # exhausted: it_index = -1, as the free-threaded FOR_ITER_LIST does
        self._b.store(-1, index_addr, ty=Ty.L)
        self._b.jmp(exhausted)

        # -- a tuple iterator: tuples are immutable, so the item is alive while the iterator holds the tuple
        self._b.block(not_list)
        is_tuple = self._new_cont()
        not_tuple = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', tp, _OBJ.tupleiter_type_addr, ty=Ty.W), is_tuple, not_tuple)
        self._b.block(is_tuple)
        unique_or(generic)
        tseq = self._b.load(self._b.add(it, _OBJ.tupleiter_seq_offset), ty=Ty.L)
        has_tseq = self._new_cont()
        self._b.jnz_nonnull(tseq, has_tseq, exhausted)
        self._b.block(has_tseq)
        tindex_addr = self._b.add(it, _OBJ.tupleiter_index_offset)
        tidx = self._b.load(tindex_addr, ty=Ty.L)
        tin = self._new_cont()
        tsize = self._b.load(self._b.add(tseq, _OBJ.var_size_offset), ty=Ty.L)
        self._b.jnz(self._b.cmp('cultl', tidx, tsize, ty=Ty.W), tin, exhausted)
        self._b.block(tin)
        titem = self._b.load(self._b.add(self._b.add(tseq, _OBJ.tuple_items_offset), self._b.mul(tidx, 8)), ty=Ty.L)
        self._b.store(self._b.add(tidx, 1), tindex_addr, ty=Ty.L)
        self._b.store(self._b.sr_new(titem), slot, ty=Ty.L)
        self._b.jmp(has_next)

        # -- a range iterator: three longs; a small value is the immortal small int, any other a new int
        self._b.block(not_tuple)
        is_range = self._new_cont()
        self._b.jnz(self._b.cmp('ceql', tp, _OBJ.rangeiter_type_addr, ty=Ty.W), is_range, generic)
        self._b.block(is_range)
        unique_or(generic)
        len_addr = self._b.add(it, _OBJ.rangeiter_len_offset)
        rlen = self._b.load(len_addr, ty=Ty.L)
        rmore = self._new_cont()
        self._b.jnz(self._b.cmp('csgtl', rlen, 0, ty=Ty.W), rmore, exhausted)
        self._b.block(rmore)
        start_addr = self._b.add(it, _OBJ.rangeiter_start_offset)
        value = self._b.load(start_addr, ty=Ty.L)
        step = self._b.load(self._b.add(it, _OBJ.rangeiter_step_offset), ty=Ty.L)
        self._b.store(self._b.add(value, step), start_addr, ty=Ty.L)
        self._b.store(self._b.sub(rlen, 1), len_addr, ty=Ty.L)
        small = self._new_cont()
        boxed = self._new_cont()
        lo, hi = -_OBJ.small_int_neg_count, _OBJ.small_int_pos_count  # the statically allocated small ints
        self._b.jnz(self._b.cmp('cultl', self._b.sub(value, lo), hi - lo, ty=Ty.W), small, boxed)
        self._b.block(small)
        small_ref = self._b.or_(
            self._b.add(_OBJ.small_int_addr(0), self._b.mul(value, _OBJ.small_int_stride)), _OBJ.stackref_tag_deferred)
        self._b.store(small_ref, slot, ty=Ty.L)
        self._b.jmp(has_next)
        self._b.block(boxed)
        self._sync_sp(instr.stack_depth)
        self._set_instr_ptr(instr)
        long_o = check.not_none(self._b.call(self._fnptr(self._h['PyLong_FromLong']), [(Ty.L, value)], ty=Ty.L))
        made = self._new_cont()
        self._b.jnz_nonnull(long_o, made, self._error_dest(instr, instr.stack_depth))
        self._b.block(made)
        self._b.store(self._b.sr_steal(long_o), slot, ty=Ty.L)
        self._b.jmp(has_next)

    def _terminate(self, instr: DecodedInstr, env: Env, successors: tuple[str, ...]) -> None:
        oi = instr.opinfo
        control = oi.control
        if control == 'return':
            self._b.ret(env[slot_name(oi.outputs[0])])
        elif control == 'jump':
            self._b.jmp(successors[0])
        elif control == 'branch':
            if self._loop is not None and self._cur_is_header:
                # the loop-exit edge leaves the region: route it through a block that reboxes the carried locals back
                # into localsplus (the other edge stays in the loop, carried locals still live in scratch).
                exit_lbl = self._loop.exit_label
                flush = self._new_cont()
                taken = flush if successors[0] == exit_lbl else successors[0]
                fall = flush if successors[1] == exit_lbl else successors[1]
                self._b.jnz(env[oi.branch_flag], taken, fall)
                self._b.block(flush)
                self._flush_carried(instr.stack_depth - oi.pops(instr.oparg))
                self._b.jmp(exit_lbl)
                return
            # jnz on the recipe's 0/1 flag: successors[0] is taken when nonzero, successors[1] is the fallthrough.
            self._b.jnz(env[oi.branch_flag], successors[0], successors[1])
        elif control == 'next':
            # the block ended only because the next instruction is a leader; flow into it.
            self._b.jmp(successors[0])
        else:
            raise TypeError(f'unknown control {control!r} on {oi.name}')

    def _emit_deopt_to_ceval(self, instr: DecodedInstr) -> None:
        # Materialize the frame at this instruction boundary (localsplus holds the locals + operand stack, stackpointer
        # at the live depth, instr_ptr at this instruction) and return the deopt sentinel. The eval-frame hook then
        # resumes the frame in ceval and owns its lifecycle - so, unlike an inline deopt, this hands off the WHOLE frame
        # to the interpreter. Because the baseline is eager-localsplus, this boundary is a valid ceval resume point.
        self._sync_sp(instr.stack_depth)
        self._fl_flush_side()  # deferred float locals into the frame (docs/48)
        if self._inline_ctx is not None:  # (resuming the frame re-runs the CALL whose callee is being inlined)
            self._b.set_instr_ptr(self._inline_ctx.call_instr.resume_offset)
        else:
            self._b.set_instr_ptr(instr.resume_offset)  # past nothing: an EXTENDED_ARG prefix is re-read (docs/43)
        self._b.ret(_DEOPT_SENTINEL)

    def _intrinsic(self, intr: Intrinsic, env: Env, instr: DecodedInstr) -> None:
        if isinstance(intr, LoadLocal):
            env[intr.out] = self._b.load(self._slot_addr(self._oparg(intr.index, instr)), ty=Ty.L)
            return

        if isinstance(intr, Null):
            env[intr.out] = self._b.sr_null()
            return

        if isinstance(intr, StoreLocal):
            self._b.store(env[intr.ref], self._slot_addr(self._oparg(intr.index, instr)), ty=Ty.L)
            return

        if isinstance(intr, CheckLocalBound):
            # if localsplus[index] is NULL, raise UnboundLocalError and take the error exit; else fall through.
            ref = self._b.load(self._slot_addr(self._oparg(intr.index, instr)), ty=Ty.L)
            isnull = self._b.sr_is_null(ref)
            raise_blk = self._new_cont()
            ok = self._new_cont()
            self._b.jnz(isnull, raise_blk, ok)
            self._b.block(raise_blk)
            self._sync_sp(instr.stack_depth)
            self._set_instr_ptr(instr)
            self._b.call(
                self._fnptr(self._h['paal_unbound_local']),
                [(Ty.L, self._tstate), (Ty.L, self._frame), (Ty.W, Const(self._oparg(intr.index, instr)))],
                ty=None,
            )
            self._b.jmp(self._error_dest(instr, instr.stack_depth))
            self._b.block(ok)
            return

        if type(intr) in _SR_OPS:
            inp: str = check.not_none(getattr(intr, 'ref', None) or getattr(intr, 'obj', None))
            res = getattr(self._b, _SR_OPS[type(intr)])(env[inp])
            if res is not None:
                env[getattr(intr, 'out')] = res  # noqa: B009
            return

        if isinstance(intr, LeafCall) and intr.sym == 'paal_check_periodic':
            self._lower_periodic_check(intr, env, instr)
            return

        if isinstance(intr, LeafCall):
            args = [self._operand(a, env, instr) for a in intr.args]
            if intr.may_error:
                self._sync_sp(instr.stack_depth)
                self._set_instr_ptr(instr)
            res = self._b.call(self._fnptr(self._h[intr.sym]), args, ty=Ty.L if intr.out else None)
            self._finish_leaf(intr.out, intr.may_error, res, env, instr)
            return

        if isinstance(intr, LeafCallTable):
            slot = self._h[intr.table] + self._oparg(intr.index, instr) * 8
            fn = self._b.load(self._fnptr(slot), ty=Ty.L)
            args = [self._operand(a, env, instr) for a in intr.args]
            if intr.may_error:
                self._sync_sp(instr.stack_depth)
                self._set_instr_ptr(instr)
            res = self._b.call(fn, args, ty=Ty.L if intr.out else None)
            self._finish_leaf(intr.out, intr.may_error, res, env, instr)
            return

        if isinstance(intr, LeafCallInt):
            # a C-int-returning leaf (PyObject_IsTrue / PySequence_Contains): the error sentinel is result < 0, and the
            # 0/1 value flows to a BoolFromInt. Closing the inputs is a separate later intrinsic (success path only).
            args = [self._operand(a, env, instr) for a in intr.args]
            if intr.may_error:
                self._sync_sp(instr.stack_depth)
                self._set_instr_ptr(instr)
            res = check.not_none(self._b.call(self._fnptr(self._h[intr.sym]), args, ty=Ty.W))
            env[intr.out] = res
            if intr.may_error:
                neg = self._b.cmp('csltw', res, 0, ty=Ty.W)  # 1 iff res < 0
                cont = self._new_cont()
                self._b.jnz(neg, self._error_dest(instr, instr.stack_depth), cont)
                self._b.block(cont)
            return

        if isinstance(intr, Identity):
            env[intr.out] = self._b.cmp('ceql', env[intr.left], env[intr.right], ty=Ty.W)  # pointer equality -> 0/1
            return

        if isinstance(intr, BoolFromInt):
            invert = (self._oparg(intr.invert, instr) & 1) if intr.invert is not None else 0
            env[intr.out] = self._materialize_bool(env[intr.flag], invert_bit=invert)
            return

        raise TypeError(intr)

    def _lower_periodic_check(self, intr: LeafCall, env: Env, instr: DecodedInstr) -> None:
        # JUMP_BACKWARD's _CHECK_PERIODIC, mostly inline (docs/40). ceval reports a QSBR quiescent state and checks the
        # eval breaker on every back-edge; the report is a release store, which QBE cannot express on arm64, so it stays
        # in paal_check_periodic. Reporting quiescence less often is always safe - it only delays reclaiming memory
        # freed by other threads - so the back-edge reads the eval breaker inline (a relaxed load: a plain load on both
        # arches) and calls paal_check_periodic only when work is pending or a per-invocation countdown expires: on the
        # first back-edge of each invocation, then every _PERIODIC_EVERY. Signals and stop-the-world requests are still
        # seen on the very next back-edge.
        #
        # The same read catches a debugger attached from another thread (threading.settrace_all_threads, a monitoring
        # tool): the instrumentation version - the eval breaker's upper bits - moved since entry. A loop with no calls
        # never reaches the post-call check, so the back-edge deopts the frame to the interpreter at this JUMP_BACKWARD,
        # after the periodic work, carried locals flushed first (docs/41).
        countdown = check.not_none(self._periodic_countdown)
        entry = check.not_none(self._entry_ivers)
        # (three tests, three branches: the breaker is the version when nothing is pending - one compare for "pending
        # or moved" - and the countdown's own. As one boolean, or-ed together, it was twice the instructions on every
        # trip round every loop.)
        breaker = self._b.load(self._b.add(self._tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L)
        left = self._b.sub(self._b.load(countdown, ty=Ty.L), 1)
        self._b.store(left, countdown, ty=Ty.L)
        slow = self._new_cont(cold=True)
        cont = self._new_cont()
        counted = self._new_cont()
        self._b.jnz(self._b.cmp('cnel', breaker, entry, ty=Ty.L), slow, counted)
        self._b.block(counted)
        self._b.jnz(left, cont, slow)

        self._b.block(slow)
        self._b.store(_PERIODIC_EVERY, countdown, ty=Ty.L)
        # In a carried region the pending work - a signal handler, handed this very frame - is arbitrary Python that
        # may read or rebind the frame's locals: spill the carried locals around it (docs/45), as FOR_ITER's generic
        # path does - flushed before, re-read guarded after, and no second flush on the way out (it would overwrite a
        # value the handler rebound).
        # Deferred float locals likewise (docs/48): every pending one written back, and those the code after relies on
        # re-read after.
        spilled = self._cur_region and bool(self._carried_scratch)
        reload = self._fl_active() and bool(self._fl_dirty)
        if spilled:
            self._flush_carried(instr.stack_depth)
        elif self._fl_active():
            self._sync_sp(instr.stack_depth)
            self._fl_flush_side()
        self._sync_sp(instr.stack_depth)
        self._set_instr_ptr(instr)
        # 0: an exception (pending work raised); 2: monitoring now wants this frame's events - global, or local events
        # on this code (sys.monitoring.set_local_events moves no global version; the countdown bounds the delay);
        # 1: go on
        res = check.not_none(self._b.call(
            self._fnptr(self._h[intr.sym]), [(Ty.L, self._tstate), (Ty.L, self._frame)], ty=Ty.L))
        checked = self._new_cont()
        if spilled:
            self._cur_region = False
            error = self._error_dest(instr, instr.stack_depth)
            self._cur_region = True
        else:
            error = self._error_dest(instr, instr.stack_depth)
        self._b.jnz_nonnull(res, checked, error)

        self._b.block(checked)
        deopt = self._new_cont(cold=True)
        go_on = self._new_cont() if spilled or reload else cont
        self._b.jnz(self._b.cmp('ceql', res, 2, ty=Ty.W), deopt, go_on)
        self._b.block(deopt)
        if self._cur_region and not spilled:
            self._flush_carried(instr.stack_depth)
        self._emit_deopt_to_ceval(instr)
        if spilled or reload:
            self._b.block(go_on)
            bail = self._new_cont()
            if spilled:
                self._unbox_carried(bail, check_null=True)
            if reload:
                self._fl_reload(bail)
            self._b.jmp(cont)
            self._b.block(bail)  # a rebound local no longer an int: the frame is boxed, resume this back-edge in ceval
            self._emit_deopt_to_ceval(instr)

        self._b.block(cont)
        if intr.out:
            env[intr.out] = Const(1)  # the leaf's success token (nothing reads it beyond the error check)

    def _materialize_bool(self, flag: Value, *, invert_bit: int) -> Temp:
        # (flag ^ invert_bit) ? Py_True : Py_False as an immortal stackref. The invert bit folds into the normalize: a
        # set bit turns "flag != 0" into "flag == 0". flag is then a clean 0/1, so the singleton address is picked
        # arithmetically (false + flag*(true-false)) and wrapped with no branch and no per-op shim.
        norm = self._b.cmp('ceqw' if invert_bit else 'cnew', flag, 0, ty=Ty.L)
        addr = self._b.add(_PY_FALSE_ADDR, self._b.mul(norm, _PY_TRUE_ADDR - _PY_FALSE_ADDR))
        return self._b.or_(addr, _OBJ.stackref_tag_deferred)  # PyStackRef_True / PyStackRef_False (immortal, tagged)

    def _finish_leaf(self, out: str | None, may_error: bool, res: Temp | None, env: Env, instr: DecodedInstr) -> None:
        if out is not None and res is not None:
            env[out] = res
        if may_error:
            cont = self._new_cont()
            self._b.jnz_nonnull(check.not_none(res), cont, self._error_dest(instr, instr.stack_depth))
            self._b.block(cont)


def lower(
        decoded: DecodedCode,
        *,
        nlocalsplus: int,
        helpers: dict[str, int],
        name: str = 'jit',
        feedback: FeedbackBuffer | None = None,
        registers: bool = False,
        specialize: dict[int, str] | None = None,
        const_rhs: dict[int, int] | None = None,
        method_cache: dict[int, MethodCacheEntry] | None = None,
        deopt_at: frozenset[int] | None = None,
        loop_carry: LoopCarryPlan | None = None,
        float_locals: FloatLocalsPlan | None = None,
        inline_plans: dict[int, InlinePlan] | None = None,
        attr_cache: dict[int, AttrCacheEntry] | None = None,
        consts: tuple[object, ...] | None = None,
        global_cells: GlobalCacheCells | None = None,
        global_forms: ta.Mapping[int, str] | None = None,
        direct_calls: bool = False,
        names: tuple[str, ...] | None = None,
        store_cache: dict[int, StoreAttrEntry] | None = None,
        poly_method_cache: dict[int, tuple[MethodCacheEntry, ...]] | None = None,
        record_ctors: dict[int, RecordCtor] | None = None,
        known_calls: dict[int, KnownCall] | None = None,
        dunder_calls: dict[int, MethodCacheEntry] | None = None,
        count_generic_ops: bool = False,
        ctor_splices: dict[int, InlinePlan] | None = None,
        c_calls: dict[int, CCall] | None = None,
        exc_elisions: dict[int, ExcElision] | None = None,
        super_attrs: dict[int, SuperAttrEntry] | None = None,
        builtin_calls: dict[int, BuiltinCall] | None = None,
        notes: dict[int, str] | None = None,
        header: str | None = None,
        site_hook: SiteHook | None = None,
        class_values: dict[int, ClassValueEntry] | None = None,
        fused_nulls: frozenset[int] | None = None,
        class_attrs: dict[int, ClassAttrEntry] | None = None,
        property_plans: dict[int, InlinePlan] | None = None,
        property_calls: dict[int, PropertyCall] | None = None,
        watch_dicts: tuple[int, int] | None = None,
) -> Function:
    return _Lowering(
        decoded,
        nlocalsplus=nlocalsplus,
        helpers=helpers,
        name=name,
        feedback=feedback,
        registers=registers,
        specialize=specialize,
        const_rhs=const_rhs,
        method_cache=method_cache,
        deopt_at=deopt_at,
        loop_carry=loop_carry,
        float_locals=float_locals,
        inline_plans=inline_plans,
        attr_cache=attr_cache,
        consts=consts,
        global_cells=global_cells,
        global_forms=global_forms,
        direct_calls=direct_calls,
        names=names,
        store_cache=store_cache,
        poly_method_cache=poly_method_cache,
        record_ctors=record_ctors,
        known_calls=known_calls,
        dunder_calls=dunder_calls,
        count_generic_ops=count_generic_ops,
        ctor_splices=ctor_splices,
        c_calls=c_calls,
        exc_elisions=exc_elisions,
        super_attrs=super_attrs,
        builtin_calls=builtin_calls,
        notes=notes,
        header=header,
        site_hook=site_hook,
        class_values=class_values,
        fused_nulls=fused_nulls,
        class_attrs=class_attrs,
        property_plans=property_plans,
        property_calls=property_calls,
        watch_dicts=watch_dicts,
    ).run()
