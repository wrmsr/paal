"""
The baseline codegen pipeline as one debuggable call: a code object -> decode -> recipe lowering -> MIR -> native
machine-code bytes, WITHOUT installing or swapping anything in. Useful for stepping through the whole compiler in a
debugger - pass refuse_instrumented=False so the front-end's fail-closed instrumentation check does not trip under the
debugger's own trace function. BaselineCompiler.compile() builds on this, adding the executable CodeMemory + metadata.
"""
import builtins
import ctypes
import dataclasses as dc
import itertools
import types
import typing as ta
import weakref

from .. import _rt
from .. import diag
from ..codeinfo import CodeInfo
from ..compiler import CompiledCode
from ..cpy.pipeline import legalize
from ..feedback import CALLEE_OPS
from ..feedback import INSTRUMENTED_OPS
from ..feedback import FeedbackBuffer
from ..feedback import SiteSlots
from ..feedback import TypeFeedback
from ..mir import Function
from ..mir.backend import assemble
from ..mir.backend import comments_enabled
from ..opinfo import eval_size
from ..opinfo import slot_size_expr
from ..symbols import SymbolTable
from ..targets import Target
from ..targets import get_native_target
from ..utils.own import replace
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
from .floatlocals import FloatLocalsPlan
from .floatlocals import analyze_float_locals
from .floatlocals import small_int_range
from .frontend import DecodedCode
from .frontend import DecodedInstr
from .frontend import HandlerInfo
from .frontend import UnsupportedError
from .frontend import decode
from .inline import InlinePlan
from .inline import ResolvedCallee
from .inline import analyze_inline
from .inline import cold_bet_is_backed
from .inline import consuming_call_across
from .inline import ctor_plan
from .inline import first_impure
from .inline import function_call_plan
from .inline import impure_blocks
from .inline import inline_global_key
from .inline import method_plan
from .inline import plan_is_pure
from .inline import property_plan
from .inline import with_cold
from .loops import LoopCarryPlan
from .loops import analyze_loop_carry
from .lowering import bytecode_notes
from .lowering import lower


# Where the optimizing tier inlines refcount fast paths (docs/56). Inline, a close or a dup is three blocks and some
# eighty bytes where a call into C is one instruction sequence; over a whole serving program the inline forms are 28%
# of the optimizing compile time and 31% of the machine code. What they buy: up to 17% in loops and in the small
# methods loops call (the composition suite's object benchmarks) - and about 1% of a serving request, whose glue runs
# each site once or twice.
#
# Inline throughout a function of at most this many bytecode instructions; in a larger one inline only in its
# non-cold loop blocks ('loops'), using helpers elsewhere. None selects inline throughout every function. The default
# is 64 for space (docs/67): a fresh-process nine-workload mix retained 5.5% less current native code. Execution
# timings need not improve; docs/56 measured a roughly 1% HTTP cost for this policy. An explicit codegen policy wins.
INLINE_REFCOUNTS_SMALL: int | None = 64


##


SUPPORTED_ARCHES = ('arm64', 'amd64')


def _ident(text: str) -> str:
    # text as an identifier fragment: alphanumerics kept, any run of anything else one underscore
    return '_'.join(part for part in ''.join(c if c.isalnum() else ' ' for c in text).split())


def sym_name(code: types.CodeType, tier: str) -> str:
    """
    The emitted function's symbol, for grepping a dump (docs/47): the tier, the qualname, the file's stem and the first
    line - `paal_opt_Vec_scale__ray_L17`. Not unique, not parsed back; it names the asm label and nothing else.
    """

    # (the file's name without its directory and extension, by str methods: os.path's are Python code of the
    # standard library, which a compile thread does not call - paal.isolation)
    name = code.co_filename.replace('\\', '/').rpartition('/')[2]
    stem = name.rpartition('.')[0] or name
    return f'paal_{tier}_{_ident(code.co_qualname) or "code"}__{_ident(stem) or "src"}_L{code.co_firstlineno}'


@dc.dataclass(frozen=True)
class Codegen:
    decoded: DecodedCode

    mir: Function

    # native machine code for the target arch (one self-contained .text, no relocations)
    code: bytes

    # the refcount policy the code was expanded with: False (calls), True (inline), 'loops' (inline in loops, docs/56)
    inline_refcounts: bool | ta.Literal['loops'] = False

    # set iff feedback instrumentation was requested and there were sites
    feedback: FeedbackBuffer | None = None

    # {BINARY_OP offset -> fast-path symbol} emitted, iff specialize was used
    specialized: dict[int, str] | None = None

    # {LOAD_ATTR offset -> MethodCacheEntry}
    method_cache: dict[int, MethodCacheEntry] | None = None
    # {LOAD_ATTR offset -> its two-way cache's entries} (docs/43)
    poly_method_cache: dict[int, tuple[MethodCacheEntry, ...]] | None = None
    # types/funcs whose baked addresses must stay valid (pin via metadata)
    method_keepalive: list[object] | None = None

    # CALL offsets whose callee body was speculatively inlined (observability)
    inlined: tuple[int, ...] = ()
    # {CALL offset -> the spliced body's spec plan}
    inline_specialized: dict[int, dict[int, str]] | None = None
    # {CALL offset -> {attr offset -> instance byte offset}}
    inline_slotted: dict[int, dict[int, int]] | None = None
    # an inline site's callee had no recorded feedback yet: a recompile could improve
    inline_pending: bool = False
    # CALL sites' callees not compiled yet, by recorded address: the runtime recompiles when one lands (docs/50)
    unresolved_callees: tuple[int, ...] = ()
    # whether bodies with cold paths were admitted (docs/50): off after a deopt storm
    cold_paths: bool = True
    # {CALL offset -> how many calls inside its inlined body (any depth) are inlined too} (docs/44)
    inline_nested: dict[int, int] | None = None
    # {CALL offset -> 'tuple' | 'dataclass'}: records constructed directly (docs/45)
    record_ctors: dict[int, str] | None = None
    # {CALL offset -> 'isinstance' | 'len'}: calls to builtins specialized (docs/50)
    builtin_calls: dict[int, str] | None = None
    known_calls: tuple[int, ...] | None = None  # the CALLs that take the known entry (docs/54)
    dunder_calls: tuple[int, ...] | None = None  # the CALLs of an instance turned into its type's __call__ (docs/71)
    ctor_splices: tuple[int, ...] | None = None  # the class calls constructed in place (docs/54)
    c_calls: dict[int, str] | None = None  # {CALL offset -> 'builtin' | 'descr'}: C callables called directly (docs/54)
    exc_elisions: dict[int, str] | None = None  # {offset -> 'load' | 'delete'}: raises elided into handlers (docs/54)
    global_forms: dict[int, str] | None = None  # {LOAD_GLOBAL offset -> 'module' | 'builtin'}: one form (docs/54)
    global_watch: bool = False  # compiled for one globals/builtins pair: cells read by their watched word (docs/55)
    super_attrs: tuple[int, ...] | None = None  # the LOAD_SUPER_ATTRs resolved to a pinned method (docs/54)
    property_calls: tuple[int, ...] | None = None  # the property reads that call their getter directly (docs/55)
    method_form_values: tuple[int, ...] | None = None  # method-form LOAD_ATTRs read as instance values (docs/55)

    # localsplus indices carried unboxed across a loop back-edge (observability)
    loop_carried: tuple[int, ...] = ()
    float_locals: tuple[int, ...] = ()
    int_locals: tuple[int, ...] = ()

    # {LOAD_ATTR offset -> its instance-value attribute cache}
    attr_cache: dict[int, AttrCacheEntry] | None = None
    # {LOAD_ATTR offset -> a class attribute read through the instance} (docs/52)
    class_value_cache: dict[int, ClassValueEntry] | None = None
    # {LOAD_ATTR offset -> a class receiver's attribute} (docs/52)
    class_attr_cache: dict[int, ClassAttrEntry] | None = None
    # plain-form LOAD_ATTR offsets whose method cache is fused with the PUSH_NULL after them (docs/52)
    fused_nulls: tuple[int, ...] | None = None
    # plain-form LOAD_ATTR offsets where a property's getter is spliced (docs/52)
    properties: tuple[int, ...] | None = None
    # {CALL offset -> why its known callee's body is not spliced there} (docs/71; for the tools)
    inline_refused: dict[int, str] | None = None

    # {STORE_ATTR offset -> its planned store}
    store_cache: dict[int, StoreAttrEntry] | None = None

    # the LOAD_GLOBAL sites' self-filling cache cells (the generated code reads and refills them: pinned by metadata)
    global_cache: GlobalCacheCells | None = None


def build_compiled(code: types.CodeType, cg: Codegen, *, kind: str) -> CompiledCode:
    # Turn a Codegen result into an executable CompiledCode + metadata. Shared by both tiers (baseline and opto) so the
    # CodeMemory allocation and the metadata (feedback buffer / specialization plan / method cache, all pinned by
    # co_extra) are built one way. `kind` names the producing tier for observability.
    mem = _rt.CodeMemory(len(cg.code))
    mem.write(0, cg.code)
    mem.make_executable()

    metadata: dict = {
        'kind': kind,
        'qualname': code.co_qualname,
        'opcodes': tuple(instr.opinfo.name for instr in cg.decoded.instrs),
        'code_bytes': len(cg.code),  # the machine code's size (docs/54: the footprint a request walks through)
    }

    if cg.feedback is not None:
        # the feedback buffer rides in metadata so co_extra pins it for exactly the compiled code's lifetime - the
        # native code writes to its (baked-in) address, so buffer and code must live and die together.
        metadata['feedback'] = cg.feedback

    if cg.specialized:
        metadata['specialized'] = dict(cg.specialized)  # {offset -> fast-path descriptor}, for observability/tests

    if cg.poly_method_cache:
        metadata['poly_method_cache'] = dict(cg.poly_method_cache)  # {offset -> entries}, for observability/tests

    if cg.method_cache:
        metadata['method_cache'] = dict(cg.method_cache)  # {offset -> MethodCacheEntry}, for observability/tests

    if cg.method_keepalive:
        # everything the code bakes by address - a method cache's types and functions, an inlined callee's code (its
        # guard compares that address), a constructed record's class and planned stores (docs/45) - pinned for the
        # code's lifetime (co_extra holds the metadata), so no address can be freed and reused under a guard. Once
        # pinned only with a method cache: a function-call inline plan's callee code, or a dataclass's store array,
        # in a function without one was not.
        metadata['method_cache_keepalive'] = cg.method_keepalive

    if cg.inline_refcounts:
        # where refcount fast paths are inline: True (everywhere: a small function) or 'loops' (docs/56), observability
        metadata['inline_refcounts'] = cg.inline_refcounts

    if cg.inlined:
        metadata['inlined'] = cg.inlined  # CALL offsets whose callee was inlined, for observability/tests

    if cg.inline_specialized:
        # {CALL offset -> {callee offset -> fast-path descriptor}}: the inlined bodies' specialization, observability
        metadata['inline_specialized'] = {off: dict(m) for off, m in cg.inline_specialized.items()}

    if cg.inline_slotted:
        # {CALL offset -> {callee attr offset -> baked instance byte offset}}: slot-lowered body attrs, observability
        metadata['inline_slotted'] = {off: dict(m) for off, m in cg.inline_slotted.items()}

    if cg.record_ctors:
        metadata['record_ctors'] = dict(cg.record_ctors)  # {CALL offset -> kind}, observability

    if cg.builtin_calls:
        metadata['builtin_calls'] = dict(cg.builtin_calls)  # {CALL offset -> kind}, observability
    if cg.known_calls:
        metadata['known_calls'] = cg.known_calls  # the CALLs that take the known entry (docs/54), observability
    if cg.dunder_calls:
        metadata['dunder_calls'] = cg.dunder_calls  # the instance calls made as method calls (docs/71)
    if cg.ctor_splices:
        metadata['ctor_splices'] = cg.ctor_splices  # the class calls constructed in place (docs/54), observability
    if cg.c_calls:
        metadata['c_calls'] = dict(cg.c_calls)  # the C callables called directly (docs/54), observability
    if cg.exc_elisions:
        metadata['exc_elisions'] = dict(cg.exc_elisions)  # the raises elided into their handlers (docs/54)
    if cg.global_watch:
        metadata['global_watch'] = True  # global cells read by their watched word (docs/55), observability
    if cg.property_calls:
        metadata['property_calls'] = cg.property_calls  # property reads calling the getter directly (docs/55)
    if cg.method_form_values:
        metadata['method_form_values'] = cg.method_form_values  # callables held in attributes, called (docs/55)
    if cg.global_forms:
        metadata['global_forms'] = dict(cg.global_forms)  # each settled LOAD_GLOBAL's one form (docs/54)
    if cg.super_attrs:
        metadata['super_attrs'] = cg.super_attrs  # the super lookups resolved to a pinned method (docs/54)

    if cg.inline_nested:
        metadata['inline_nested'] = dict(cg.inline_nested)  # {CALL offset -> nested inlined calls}, observability

    if cg.inline_pending:
        # an inline site's callee had not recorded feedback yet - the runtime re-arms tier-up once so the caller can
        # recompile (specializing the body, possibly unlocking loop carry) after the callee has run hot (docs/33).
        metadata['inline_pending'] = True
    if cg.unresolved_callees:
        metadata['unresolved_callees'] = cg.unresolved_callees
    if kind == 'optimized':
        metadata['cold_paths'] = cg.cold_paths  # (docs/50: off after a deopt storm)

    if cg.loop_carried:
        metadata['loop_carried'] = cg.loop_carried  # carried localsplus indices, for observability/tests
    if cg.float_locals:
        metadata['float_locals'] = cg.float_locals  # deferred float locals' indices (docs/48)
    if cg.int_locals:
        metadata['int_locals'] = cg.int_locals  # deferred int locals' indices (docs/58)

    if cg.store_cache:
        metadata['store_cache'] = dict(cg.store_cache)  # {STORE_ATTR offset -> StoreAttrEntry}, for observability/tests

    if cg.global_cache is not None:
        # the native code reads and refills these cells by address: they live and die with it (docs/42)
        metadata['global_cache'] = cg.global_cache

    if cg.attr_cache:
        metadata['attr_cache'] = dict(cg.attr_cache)  # {LOAD_ATTR offset -> AttrCacheEntry}, for observability/tests

    if cg.class_value_cache:
        metadata['class_value_cache'] = dict(cg.class_value_cache)  # {LOAD_ATTR offset -> ClassValueEntry}

    if cg.class_attr_cache:
        metadata['class_attr_cache'] = dict(cg.class_attr_cache)  # {LOAD_ATTR offset -> ClassAttrEntry}

    if cg.fused_nulls:
        metadata['fused_nulls'] = cg.fused_nulls  # the plain-form method reads fused with their PUSH_NULL

    if cg.properties:
        metadata['properties'] = cg.properties  # the property reads whose getter is spliced

    if cg.inline_refused:
        metadata['inline_refused'] = dict(cg.inline_refused)  # where a known callee is still called, and why

    return CompiledCode(mem, metadata)


# NB_ operator codes (BINARY_OP's oparg) with an inline compact-int fast path -> the machine-op mnemonic used on the
# unboxed values. Arithmetic-only, and only ops that cannot overflow when both operands are compact (< 2**30 in
# magnitude, so add/sub < 2**31 and mul < 2**60, within a 63-bit Py_ssize_t). NB_ADD=0, NB_MULTIPLY=5, NB_SUBTRACT=10.
# The in-place forms (NB_INPLACE_ADD=13, NB_INPLACE_MULTIPLY=18, NB_INPLACE_SUBTRACT=23 - `t += x`) share them: the
# fast path has guarded both operands to be exactly int (or float), which define no __iadd__ & co., so in-place falls
# back to the plain operator - CPython's own specializer maps them to the same BINARY_OP_ADD_INT etc.
_INT_BINOP_OPS: dict[int, str] = {
    0: 'add',
    5: 'mul',
    10: 'sub',
    13: 'add',
    18: 'mul',
    23: 'sub',
}


# float shares the arithmetic op set; the fast path unboxes ob_fval (no compact concept) and reboxes PyFloat_FromDouble.
# Floats also divide - a zero divisor misses, for the interpreter to raise - and power, through float_pow's plain case
# (paal_float_pow, docs/48).
_FLOAT_BINOP_OPS: dict[int, str] = {**_INT_BINOP_OPS, 11: 'div', 24: 'div', 8: 'pow', 21: 'pow'}

# COMPARE_OP's rich-compare code (oparg >> 5) -> the signed 64-bit machine-compare mnemonic on the unboxed values.
# Py_LT=0, Py_LE=1, Py_EQ=2, Py_NE=3, Py_GT=4, Py_GE=5.
_INT_CMP_OPS: dict[int, str] = {0: 'csltl', 1: 'cslel', 2: 'ceql', 3: 'cnel', 4: 'csgtl', 5: 'csgel'}


# ... and the IEEE compare on the unboxed doubles (CPython's COMPARE_OP_FLOAT, docs/48): ordered for <, <=, >, >=, ==
# (false against a NaN), unordered-or-unequal for != (true against a NaN) - Python's float comparisons exactly.
_FLOAT_CMP_OPS: dict[int, str] = {0: 'cltd', 1: 'cled', 2: 'ceqd', 3: 'cned', 4: 'cgtd', 5: 'cged'}


# BINARY_OP's oparg for `[]` (3.14 compiles subscripts as a binary op) and the (container, index) types specialized
_NB_SUBSCR = 26
_SUBSCR_KINDS: dict[tuple[type, type], str] = {
    (list, int): 'sub:list_int',
    (tuple, int): 'sub:tuple_int',
}

_TO_BOOL_KINDS: dict[type, str] = {
    bool: 'tobool:bool',
    int: 'tobool:int',
    type(None): 'tobool:none',
    str: 'tobool:str',
    list: 'tobool:list',
}


def _plan_specialization(decoded: DecodedCode, fb: FeedbackBuffer) -> tuple[dict[int, str], dict[int, int]]:
    # From recorded feedback, pick the BINARY_OP / COMPARE_OP sites that stayed monomorphic-int (or -float, for
    # arithmetic) with a fast-path operator. The plan value is '<kind>:<op>' - 'int:add', 'float:mul', 'cmp:csltl' -
    # naming the fast-path family and the machine op; the lowering dispatches on the family prefix.
    #
    # Also returns const_rhs: {offset -> small-int value} for int sites whose right operand is a LOAD_SMALL_INT constant
    # immediately before the op (same block, so it directly feeds the right operand). Such an operand is a known compact
    # int - its type/compact guard and unbox fold away, leaving only the variable (left) operand to guard. This is a
    # first, deopt-free increment of the block analysis that feeds specialization (the `i + 1` / `i < 10` shape).
    readout = fb.readout()
    out: dict[int, str] = {}
    const_rhs: dict[int, int] = {}

    for block in decoded.blocks:
        for k, instr in enumerate(block.instrs):
            site = readout.get(instr.offset)
            name = instr.opinfo.name
            if site is not None and name == 'STORE_SUBSCR' and len(site.operands) == 3:
                # CPython's STORE_SUBSCR_LIST_INT (docs/45): the container and index types decide; the value is any
                if site.operands[1].type is list and site.operands[2].type is int:
                    out[instr.offset] = 'store:list_int'
                continue
            if site is None or not site.is_monomorphic:
                continue

            types_ = {o.type for o in site.operands}

            if name == 'BINARY_OP' and instr.oparg == _NB_SUBSCR and len(site.operands) == 2:
                # CPython's BINARY_OP_SUBSCR_LIST_INT / _TUPLE_INT (docs/45)
                entry = _SUBSCR_KINDS.get((site.operands[0].type, site.operands[1].type))  # type: ignore[arg-type]

            elif name == 'BINARY_OP' and types_ == {int}:
                op = _INT_BINOP_OPS.get(instr.oparg)
                entry = f'int:{op}' if op else None

            elif name == 'BINARY_OP' and types_ == {float}:
                op = _FLOAT_BINOP_OPS.get(instr.oparg)
                entry = f'float:{op}' if op else None

            elif name == 'BINARY_OP' and types_ == {int, float}:
                # mixed int-OP-float: the result is a float (int coerced to double). Record which operand (L/R) is the
                # int one to coerce; the machine op keeps operand order (matters for sub). add/sub/mul only.
                op = _FLOAT_BINOP_OPS.get(instr.oparg)
                entry = f'floatmix:{op}:{"L" if site.operands[0].type is int else "R"}' if op else None

            elif name == 'COMPARE_OP' and types_ == {int}:
                mnem = _INT_CMP_OPS.get(instr.oparg >> 5)
                entry = f'cmp:{mnem}' if mnem else None

            elif name == 'COMPARE_OP' and types_ == {str} and (instr.oparg >> 5) in (2, 3):
                # two strs compared for equality (docs/54): _PyUnicode_Equal, C only - `check.equal(a, b)`'s body
                entry = 'scmp:eq' if (instr.oparg >> 5) == 2 else 'scmp:ne'

            elif name == 'COMPARE_OP' and float in types_ and types_ <= {int, float}:
                # two floats, or a float and a compact int (exactly a double): 'fcmp:<mnem>[:L|:R]', the int's side
                mnem = _FLOAT_CMP_OPS.get(instr.oparg >> 5)
                side = '' if types_ == {float} else ':L' if site.operands[0].type is int else ':R'
                entry = f'fcmp:{mnem}{side}' if mnem else None

            elif name == 'TO_BOOL' and len(types_) == 1:
                # CPython's TO_BOOL_BOOL / _INT / _NONE / _STR / _LIST (docs/43)
                entry = _TO_BOOL_KINDS.get(next(iter(types_)))  # type: ignore[arg-type]

            else:
                entry = None

            if entry is None:
                continue

            out[instr.offset] = entry
            # fold an int right-operand that a directly-preceding LOAD_SMALL_INT produced (its oparg IS the value).
            if entry.startswith(('int:', 'cmp:')) and k > 0 and block.instrs[k - 1].opinfo.name == 'LOAD_SMALL_INT':
                const_rhs[instr.offset] = block.instrs[k - 1].oparg

    return out, const_rhs


def _stamp_purity(plan: InlinePlan) -> InlinePlan:
    # A plan's purity; a two-way plan's second class keeps its arm only if its body is pure too (docs/43) - and a pure
    # second arm alone cannot carry an impure first, so the first decides whether the CALL is inlined at all. Nested
    # plans (docs/44) are stamped first, bottom-up: a body's CALL is pure only as a pure nested plan, and a nested
    # callee still waiting on feedback leaves the whole plan pending.
    pending = plan.pending
    nested = plan.nested
    if nested:
        stamped = {off: _stamp_purity(sub) for off, sub in nested.items()}
        pending = pending or any(sub.pending for sub in stamped.values())
        nested = {off: sub for off, sub in stamped.items() if sub.pure} or None
        plan = replace(plan, nested=nested)
    if plan.nested_props:
        props = {off: _stamp_purity(sub) for off, sub in plan.nested_props.items()}
        pending = pending or any(sub.pending for sub in props.values())
        plan = replace(plan, nested_props={off: sub for off, sub in props.items() if sub.pure} or None)
    alt = plan.alt
    if alt is not None:
        alt = _stamp_purity(alt)
        pending = pending or alt.pending
        if not alt.pure:
            alt = None
    if plan.cold_allowed and not plan_is_pure(plan):
        # An arm the plan cannot run purely is made cold, not the reason the whole body is refused (docs/62): a call
        # nothing plans, a read with no cache, an op whose types were never recorded. `check.isinstance(v, cls)` has
        # one - for a spec that is not a class, a method call of its own - which a class never takes; before this,
        # no caller could splice it. The bet is any cold block's (docs/50): a call site that does go there deopts,
        # and a storm of those drops that site's plan.
        # ... when the body's own runs back it (cold_bet_is_backed): an arm they never took, or one of two they took.
        bad = impure_blocks(plan)
        pruned = with_cold(plan, bad) if bad and cold_bet_is_backed(plan, bad) else None
        if pruned is not None:
            plan = pruned
    return replace(plan, pure=plan_is_pure(plan), alt=alt, pending=pending)


# How deep calls inside inlined bodies are themselves inlined (docs/44): `work -> top -> mid -> leaf` is three levels.
_MAX_INLINE_DEPTH = 3

# The most instructions spliced for one top-level call, nested bodies included.
_MAX_INLINE_INSTRS = 96


def _specialize_inline_plan(
        plan: InlinePlan,
        callee_feedback: ta.Callable[[types.CodeType], FeedbackBuffer | None],
        resolve_code: ta.Callable[[int], types.CodeType | None] | None = None,
        depth: int = 1,
        budget: list[int] | None = None,
        allow_cold: bool = True,
        unresolved: list[int] | None = None,
) -> InlinePlan:
    # Annotate an inline plan with a specialization plan for the spliced body, derived from the CALLEE's own recorded
    # feedback (the callee, called from a hot loop, is itself hot - its baseline compile recorded type feedback keyed by
    # its own bytecode offsets, exactly the space the spliced body's instructions lower in). No recorded feedback -> the
    # plan is returned unchanged and the body lowers generic (fail-closed, today's behavior).
    fb = callee_feedback(plan.callee_code)

    if fb is None:
        # the callee is not compiled yet - the body stays generic NOW but could specialize on a recompile once the
        # callee runs hot; `pending` drives the runtime's bounded re-tier.
        return replace(plan, pending=True)

    # `pending` also covers a buffer that EXISTS (allocated at the callee's baseline compile) whose sites are still
    # unobserved - the callee's instrumented code just hasn't run yet, the same could-improve-later situation. A site
    # that HAS been observed and came out polymorphic is permanent: not pending.
    readout = fb.readout()

    # A site of the entry block still unobserved - a CALL whose nested inline is still to plan, a LOAD_ATTR of the
    # body's own, a TO_BOOL whose type the specialization needs (docs/54: `check.state`'s): the body's first native
    # run may be in flight while this compile reads its buffer, its later sites not yet written. The entry block only:
    # a site unobserved in a branch means the body ran and that branch did not, which no re-tier changes - and each
    # re-tier is a compile that pins the plan's objects again (the retired one keeps its pins; docs/49).
    entry_block = next(b for b in plan.callee.blocks if b.label == plan.callee.entry_label)
    pending = any(
        (site := readout.get(instr.offset)) is not None and any(o.state == 'unobserved' for o in site.operands)
        for instr in entry_block.instrs
    )

    spec, const_rhs = _plan_specialization(plan.callee, fb)

    # The body's attribute reads not already planned off the method cache's guarded receiver - an argument's, or any
    # owner in a function-call plan - from the callee's own receiver-type feedback (docs/43): CPython's
    # LOAD_ATTR_INSTANCE_VALUE or LOAD_ATTR_SLOT, each read carrying its own type-version guard (a miss is the inline
    # deopt), which makes such a body pure.
    value_attrs = dict(plan.value_attrs or {})
    pins: list[object] = list(plan.pins)
    planned = set(plan.slot_attrs or {}) | set(value_attrs)
    for instr in plan.hot_instrs():
        if instr.opinfo.name != 'LOAD_ATTR' or (instr.oparg & 1) or instr.offset in planned:
            continue
        site = readout.get(instr.offset)
        if site is None or not site.is_monomorphic or site.operands[0].type is None:
            continue
        recv_type = site.operands[0].type
        name = plan.callee_code.co_names[instr.oparg >> 1]
        if (entry := _rt.plan_instance_attr(recv_type, name)) is not None:
            value_attrs[instr.offset], pinned = AttrCacheEntry.from_plan(entry)
            if pinned is not None:
                pins.append(pinned)  # (a shadowed class default, docs/52: pinned with the plan)
        elif (slot := _rt.plan_slot_attr(recv_type, name)) is not None:
            value_attrs[instr.offset] = AttrCacheEntry(slot[0], slot[1], 0)
        elif (field := _rt.plan_tuple_field(recv_type, name)) is not None:
            value_attrs[instr.offset] = AttrCacheEntry.tuple_field(*field)

    # The body's own calls (docs/44): each CALL whose recorded callee - from the callee's own CALL-site feedback - is
    # itself inlinable gets a nested plan, specialized the same way, down to _MAX_INLINE_DEPTH levels and within one
    # instruction budget for the whole tree.
    # The body's weakref calls (docs/53): `self.__ref()` - a CALL of no arguments whose callable stayed exactly
    # weakref.ref (recorded as an instance callable) is PyWeakref_GetRef in C, no Python: pure, its guard the type.
    weakref_calls: set[int] = set()
    for instr in plan.hot_instrs():
        if instr.opinfo.name == 'CALL' and instr.oparg == 0:
            site = readout.get(instr.offset)
            if site is not None and site.operands and site.operands[0].instance and \
                    site.operands[0].type is weakref.ref:
                weakref_calls.add(instr.offset)

    # The body's calls of `type(x)` and `isinstance` (docs/62), planned as a caller's are (docs/50) from the body's
    # own feedback: in a body the first is a field read and the second answers only where no Python runs.
    body_builtins: dict[int, BuiltinCall] = {}
    if any(i.opinfo.name == 'CALL' for i in plan.hot_instrs()):
        hot_offsets = {i.offset for i in plan.hot_instrs()}
        planned_builtins, builtin_pins = _plan_builtin_calls(plan.callee, fb)
        body_builtins = {
            off: bc for off, bc in planned_builtins.items()
            if off in hot_offsets and bc.kind in ('type1', 'isinstance')
        }
        if body_builtins:
            pins += builtin_pins

    # The body's plain-form method reads fused with their PUSH_NULL (docs/53): `check.not_none(x)` inside a getter.
    # Planned as the caller's are (the receiver's type, from the body's own feedback, with CPython's method-cache
    # guards), the PUSH_NULL lowered to nothing, and the CALL that consumes the pair planned as a METHOD call below.
    method_cache: dict[int, MethodCacheEntry] = {}
    fused: set[int] = set()
    method_calls: dict[int, tuple[MethodCacheEntry, types.FunctionType, type]] = {}
    layout = _rt.get_type_layout()
    for block in plan.callee.blocks:
        if block.label in plan.cold:
            continue
        for k, (la, pn) in enumerate(zip(block.instrs, block.instrs[1:])):
            if la.opinfo.name != 'LOAD_ATTR' or (la.oparg & 1) or pn.opinfo.name != 'PUSH_NULL' or \
                    la.offset in planned or la.offset in value_attrs:
                continue
            site = readout.get(la.offset)
            if site is None or not site.is_monomorphic or site.operands[0].type is None or \
                    site.operands[0].receiver is not None:
                continue
            call = consuming_call_across(plan.callee, block, k)
            if call is None:
                continue
            recv_type = site.operands[0].type
            name = plan.callee_code.co_names[la.oparg >> 1]
            resolved = _resolve_method(recv_type, name, layout['version_offset'], layout['managed_dict_flag'])
            if resolved is not None:
                func, version = resolved
                mentry = MethodCacheEntry(id(recv_type), version, id(func))
            elif (pm := _rt.plan_instance_method(recv_type, name)) is not None:
                func, version, keys_version, valid_off = pm
                mentry = MethodCacheEntry(id(recv_type), version, id(func), keys_version, valid_off)
            else:
                continue
            if type(func) is not types.FunctionType:
                continue
            method_cache[la.offset] = mentry
            fused.add(pn.offset)
            pins += [recv_type, func]
            method_calls[call.offset] = (mentry, func, recv_type)

    # The body's class-receiver reads (docs/53): `IoPipeline.State.READY` inside `is_ready` - each receiver one class,
    # itself, planned exactly as a caller's (docs/52) and pinned with its value.
    class_attrs: dict[int, ClassAttrEntry] = {}
    for instr in plan.hot_instrs():
        if instr.opinfo.name != 'LOAD_ATTR' or (instr.oparg & 1) or instr.offset in planned or \
                instr.offset in value_attrs or instr.offset in method_cache:
            continue
        site = readout.get(instr.offset)
        if site is None or not site.is_monomorphic or (recv := site.operands[0].receiver) is None:
            continue
        ca = _rt.plan_class_attr(recv, plan.callee_code.co_names[instr.oparg >> 1])
        if ca is None:
            continue
        class_attrs[instr.offset] = ClassAttrEntry(ca[0], ca[1], id(ca[2]), ca[3])
        pins += [recv, ca[2]]

    if budget is None:
        budget = [_MAX_INLINE_INSTRS - len(plan.callee.instrs)]

    # The body's own property reads (docs/54): a plain-form LOAD_ATTR nothing above planned, whose receiver stayed one
    # type with a plain property of that name - the getter spliced inside the body, as a caller's would be (docs/52),
    # itself specialized from its own feedback, within the same budget.
    nested_props: dict[int, InlinePlan] = {}
    if depth < _MAX_INLINE_DEPTH:
        for instr in plan.hot_instrs():
            if instr.opinfo.name != 'LOAD_ATTR' or (instr.oparg & 1) or instr.offset in planned or \
                    instr.offset in value_attrs or instr.offset in method_cache or instr.offset in class_attrs:
                continue
            site = readout.get(instr.offset)
            if site is None or not site.is_monomorphic or site.operands[0].type is None or \
                    site.operands[0].receiver is not None:
                continue
            recv_type = site.operands[0].type
            pp = property_plan(instr, recv_type, plan.callee_code.co_names[instr.oparg >> 1], allow_cold=allow_cold)
            if pp is None or len(pp[0].callee.instrs) > budget[0]:
                continue
            budget[0] -= len(pp[0].callee.instrs)
            nested_props[instr.offset] = _specialize_inline_plan(
                pp[0], callee_feedback, resolve_code, depth + 1, budget, allow_cold, unresolved)
            pins += [recv_type, pp[1]]

    nested: dict[int, InlinePlan] = {}
    if depth < _MAX_INLINE_DEPTH and any(i.opinfo.name == 'CALL' for i in plan.callee.instrs):
        callees = _plan_call_callees(fb, resolve_code)
        if unresolved is not None:
            # the body's own callees not compiled yet (docs/50): the caller recompiles when one of them lands too
            unresolved += _unresolved_callees(fb, resolve_code)
        for instr in plan.hot_instrs():
            if instr.opinfo.name != 'CALL' or instr.offset in weakref_calls or instr.offset in body_builtins:
                continue
            if (mc := method_calls.get(instr.offset)) is not None:
                mentry, func, recv_type = mc
                sub = method_plan(
                    instr, mentry, {id(func): func.__code__}, {id(recv_type): recv_type}, allow_cold=allow_cold,
                    funcs={id(func): func})
            elif (rc := callees.get(instr.offset)) is not None:
                sub = function_call_plan(instr, rc.code, bound=rc.bound, allow_cold=allow_cold)
            else:
                continue
            if sub is None or len(sub.callee.instrs) > budget[0]:
                continue
            budget[0] -= len(sub.callee.instrs)
            nested[instr.offset] = _specialize_inline_plan(
                sub, callee_feedback, resolve_code, depth + 1, budget, allow_cold, unresolved)

    return replace(
        plan,
        pins=tuple(pins),
        spec=spec or None,
        const_rhs={
            off: v
            for off, v in const_rhs.items()
            if off in spec
        } or None,
        pending=pending,
        value_attrs=value_attrs or None,
        nested=nested or None,
        weakref_calls=frozenset(weakref_calls),
        builtin_calls=body_builtins or None,
        cold_allowed=allow_cold,
        seen_blocks=frozenset(
            b.label for b in plan.callee.blocks
            if any(
                (site := readout.get(i.offset)) is not None and any(o.state != 'unobserved' for o in site.operands)
                for i in b.instrs)),
        method_cache=method_cache or None,
        fused_nulls=frozenset(fused),
        class_attrs=class_attrs or None,
        nested_props=nested_props or None,
    )


def _resolve_method(recv_type: type, name: str, version_offset: int, managed_flag: int) -> tuple[object, int] | None:
    # Resolve `recv_type.name` for the method inline cache - but ONLY for the case that is correct with a mere
    # type-identity + version guard (CPython's LOAD_ATTR_METHOD_NO_DICT): a *dict-less* type (no managed dict,
    # tp_dictoffset == 0) with the generic getattr, whose instances therefore cannot shadow a class method with an
    # instance attribute. Returns the resolved method + the type's current tp_version_tag, or None to leave the site
    # generic. The method is a plain Python function (which the inliner may splice) or a builtin type's method
    # descriptor (dict.get, list.append, str.join: the CALL then vectorcalls the descriptor with self as its first
    # argument - no bound method). Ordinary classes are planned by _rt.plan_instance_method instead.
    if (recv_type.__flags__ & managed_flag) or getattr(recv_type, '__dictoffset__', -1) != 0:
        return None

    if not _rt.has_generic_getattr(recv_type):
        return None  # a __getattr__ hook or __getattribute__ override: attribute lookup runs user code

    member = None
    for klass in recv_type.__mro__:
        if name in klass.__dict__:
            member = klass.__dict__[name]
            break

    if type(member) not in (types.FunctionType, types.MethodDescriptorType):
        return None  # a data descriptor, a classmethod/staticmethod, a slot wrapper: not a plain method call

    version = ctypes.c_uint32.from_address(id(recv_type) + version_offset).value
    if version == 0:  # unversioned type -> nothing stable to guard on
        return None

    return member, version


def _plan_method_cache(
        decoded: DecodedCode,
        fb: FeedbackBuffer,
        co_names: tuple[str, ...],
) -> tuple[dict[int, MethodCacheEntry], list[object], dict[int, tuple[MethodCacheEntry, ...]], dict[int, int]]:
    # From recorded feedback, build the method inline cache: {LOAD_ATTR (method form) offset -> MethodCacheEntry} for
    # monomorphic-receiver sites: dict-less types per _resolve_method, ordinary classes per _rt.plan_instance_method.
    # Also returns the type/func objects to keep alive (their addresses are baked into the code), pinned by the
    # compiled metadata. A plain-form LOAD_ATTR followed by PUSH_NULL - `check.not_none(x)` on an import-bound
    # instance, which the compiler never emits in the method form (docs/52) - is planned the same way and fused with
    # its PUSH_NULL: {LOAD_ATTR offset -> that PUSH_NULL's offset} is the fourth result, the PUSH_NULL then a no-op.
    layout = _rt.get_type_layout()
    readout = fb.readout()
    cache: dict[int, MethodCacheEntry] = {}
    poly: dict[int, tuple[MethodCacheEntry, ...]] = {}
    keepalive: list[object] = []
    fused: dict[int, int] = {}
    # (only when a CALL consumes the pair: CALL_FUNCTION_EX takes [callable, NULL, args] with no self slot, so the
    # pair would lose its receiver - `self._lock.__exit__(*args)`)
    push_null_after: dict[int, int] = {
        la.offset: pn.offset
        for b in decoded.blocks
        for k, (la, pn) in enumerate(zip(b.instrs, b.instrs[1:]))
        if la.opinfo.name == 'LOAD_ATTR' and not (la.oparg & 1) and pn.opinfo.name == 'PUSH_NULL' and
        consuming_call_across(decoded, b, k) is not None
    }

    def plan_class_receiver(cls: type, name: str) -> tuple[MethodCacheEntry, object] | None:
        # `Cls.f(x)` with Cls one class, itself (docs/54): a classmethod pushes (its function, Cls), a staticmethod or
        # a plain function on the class (its function, NULL) - no bound method made. Metaclass exactly `type` (a
        # metaclass descriptor of the name would win over the class); the class's version pins the attribute on it.
        # Another metaclass (docs/55: CPython's LOAD_ATTR_CLASS_WITH_METACLASS_CHECK) when it resolves attributes as
        # `type` does and has nothing of the name anywhere in its MRO - its version then guarded too (keys_version).
        # And more than functions (docs/55): whatever the class lookup hands back as it stands, pushed with NULL - a
        # nested class (`Messages.Error(...)`), a slot wrapper or C method read off the class
        # (`object.__setattr__(self, ...)`, `socket.close(self)`): all descriptors that return themselves for no
        # instance, or no descriptors at all.
        meta = type(cls)
        meta_version = 0
        if meta is not type:
            meta_mro = ta.cast('tuple[type, ...]', meta.__mro__)
            if any(name in vars(k) for k in meta_mro if k is not object) or any(
                    h in vars(k) for k in meta_mro if k is not type and k is not object
                    for h in ('__getattribute__', '__getattr__')):
                return None
            meta_version = _rt.type_version(meta)
            if meta_version == 0:
                return None
        value = next((k.__dict__[name] for k in cls.__mro__ if name in k.__dict__), None)
        func: object
        # Exactly a classmethod, exactly a staticmethod (docs/76): a subclass of either may have a `__get__` of its
        # own - `class classproperty(classmethod)` whose `__get__` calls the function - and read off the class it
        # is then whatever that returns, not the function and the class. (And `type(x) is`, not isinstance, which
        # asks the object for its `__class__`.)
        if type(value) is classmethod and type(value.__func__) is types.FunctionType:
            func, mode = value.__func__, 1
        elif type(value) is staticmethod and type(value.__func__) is types.FunctionType:
            func, mode = value.__func__, 2
        elif type(value) in (types.FunctionType, types.WrapperDescriptorType, types.MethodDescriptorType):
            func, mode = value, 2
        elif issubclass(type(value), type) and not hasattr(type(value), '__get__'):
            func, mode = value, 2
        else:
            return None
        version = _rt.type_version(cls)
        if version == 0:
            return None
        return MethodCacheEntry(id(cls), version, id(func), keys_version=meta_version, class_receiver=mode), func

    def plan_one(recv_type: type, name: str) -> tuple[MethodCacheEntry, object] | None:
        resolved = _resolve_method(
            recv_type,
            name,
            layout['version_offset'],
            layout['managed_dict_flag'],
        )
        if resolved is not None:
            func, version = resolved
            return MethodCacheEntry(id(recv_type), version, id(func)), func
        planned = _rt.plan_instance_method(recv_type, name)
        if planned is not None:
            func, version, keys_version, valid_off = planned
            return MethodCacheEntry(id(recv_type), version, id(func), keys_version, valid_off), func
        return None

    for instr in decoded.instrs:
        if instr.opinfo.name != 'LOAD_ATTR':
            continue
        method_form = bool(instr.oparg & 1)
        if not method_form and instr.offset not in push_null_after:
            continue

        site = readout.get(instr.offset)
        if site is None:
            continue
        operand = site.operands[0]
        name = co_names[instr.oparg >> 1]

        if operand.is_monomorphic and operand.receiver is not None:
            if (one := plan_class_receiver(operand.receiver, name)) is not None:
                cache[instr.offset] = one[0]
                keepalive += [operand.receiver, one[1]]
                if not method_form:
                    fused[instr.offset] = push_null_after[instr.offset]
            continue
        if operand.is_monomorphic and operand.type is not None:
            if (one := plan_one(operand.type, name)) is not None:
                cache[instr.offset] = one[0]
                keepalive += [operand.type, one[1]]
                if not method_form:
                    fused[instr.offset] = push_null_after[instr.offset]

        elif method_form and operand.state == 'bimorphic' and operand.type is not None and \
                operand.type2 is not None:
            # two receiver classes (docs/43): a two-way cache, each entry with its own guards
            first, second = plan_one(operand.type, name), plan_one(operand.type2, name)
            if first is not None and second is not None:
                poly[instr.offset] = (first[0], second[0])
                keepalive += [operand.type, first[1], operand.type2, second[1]]

    return cache, keepalive, poly, fused


def _plan_property_reads(
        decoded: DecodedCode,
        fb: FeedbackBuffer,
        co_names: tuple[str, ...],
        *,
        planned: ta.Container[int],
        allow_cold: bool,
) -> tuple[dict[int, InlinePlan], list[object]]:
    # {LOAD_ATTR offset -> the getter's inline plan} for each plain-form read of a property off one receiver type
    # (docs/52), with the type and the property to pin; sites the attribute caches took are skipped
    readout = fb.readout()
    plans: dict[int, InlinePlan] = {}
    keepalive: list[object] = []
    for instr in decoded.instrs:
        if instr.opinfo.name != 'LOAD_ATTR' or (instr.oparg & 1) or instr.offset in planned:
            continue
        site = readout.get(instr.offset)
        if site is None or not site.is_monomorphic or site.operands[0].type is None or \
                site.operands[0].receiver is not None:
            continue
        recv_type = site.operands[0].type
        planned_prop = property_plan(instr, recv_type, co_names[instr.oparg >> 1], allow_cold=allow_cold)
        if planned_prop is not None:
            plans[instr.offset] = planned_prop[0]
            keepalive += [recv_type, planned_prop[1]]
    return plans, keepalive


def _plan_property_calls(
        decoded: DecodedCode,
        fb: FeedbackBuffer,
        co_names: tuple[str, ...],
        *,
        planned: ta.Container[int],
) -> tuple[dict[int, PropertyCall], list[object]]:
    # {LOAD_ATTR offset -> PropertyCall} for each plain-form read of a property off one receiver type whose getter
    # was not spliced (docs/55) - too big, impure, not yet compiled: the getter is called directly, CPython's
    # LOAD_ATTR_PROPERTY, where the generic read went through the descriptor, a vectorcall and the eval hook. The
    # getter a plain function of exactly one parameter.
    readout = fb.readout()
    plans: dict[int, PropertyCall] = {}
    keepalive: list[object] = []
    for instr in decoded.instrs:
        if instr.opinfo.name != 'LOAD_ATTR' or (instr.oparg & 1) or instr.offset in planned:
            continue
        site = readout.get(instr.offset)
        if site is None or not site.is_monomorphic or site.operands[0].type is None or \
                site.operands[0].receiver is not None:
            continue
        recv_type = site.operands[0].type
        name = co_names[instr.oparg >> 1]
        mro = getattr(recv_type, '__mro__', None)
        if not mro:
            continue
        prop = next((vars(k)[name] for k in mro if name in vars(k)), None)
        if type(prop) is not property or type(prop.fget) is not types.FunctionType:
            continue
        if any(h in vars(k) for k in mro if k is not object for h in ('__getattribute__', '__getattr__')):
            continue  # the type resolves attributes its own way: the generic path keeps that
        fget = prop.fget
        code = fget.__code__
        # CO_OPTIMIZED alone of (CO_OPTIMIZED, CO_VARARGS, CO_VARKEYWORDS); no generator / coroutine flags
        if (code.co_flags & 0x0D) != 0x01 or (code.co_flags & 0x2A0) or code.co_argcount != 1 or \
                code.co_kwonlyargcount:
            continue
        version = _rt.type_version(recv_type)
        state_addr = _rt.code_state_addr(code)
        if not version or not state_addr:
            continue
        plans[instr.offset] = PropertyCall(version, id(fget), state_addr)
        keepalive += [recv_type, prop, fget, code]
    return plans, keepalive


def _plan_attr_cache(
        decoded: DecodedCode,
        fb: FeedbackBuffer,
        co_names: tuple[str, ...],
) -> tuple[dict[int, AttrCacheEntry], list[object], dict[int, ClassValueEntry], dict[int, ClassAttrEntry]]:
    # From recorded feedback, plan an attribute inline cache at each attribute-form LOAD_ATTR (oparg & 1 == 0) whose
    # receiver stayed one type, when CPython would read it as LOAD_ATTR_INSTANCE_VALUE: the name absent from the type
    # (no descriptor), stored in the instance's inline values. _rt does the analysis against the real type (the shared
    # keys index is not reachable from Python). The guards it implies - type version, inline values valid, slot set -
    # are emitted by the lowering, each miss falling back to the generic getattr (docs/39).
    readout = fb.readout()
    cache: dict[int, AttrCacheEntry] = {}
    class_values: dict[int, ClassValueEntry] = {}
    class_attrs: dict[int, ClassAttrEntry] = {}
    keepalive: list[object] = []

    for instr in decoded.instrs:
        if instr.opinfo.name != 'LOAD_ATTR' or (instr.oparg & 1):
            continue

        site = readout.get(instr.offset)
        if site is None or not site.is_monomorphic or site.operands[0].type is None:
            continue

        recv_type = site.operands[0].type
        name = co_names[instr.oparg >> 1]
        if (recv := site.operands[0].receiver) is not None:
            # the receiver was one class, itself (docs/52): its attribute, guarded by the class's version
            if (ca := _rt.plan_class_attr(recv, name)) is not None:
                class_attrs[instr.offset] = ClassAttrEntry(ca[0], ca[1], id(ca[2]), ca[3])
                keepalive += [recv, ca[2]]
            continue
        plan = _rt.plan_instance_attr(recv_type, name)
        if plan is not None:
            cache[instr.offset], pinned = AttrCacheEntry.from_plan(plan)
            if pinned is not None:
                keepalive.append(pinned)  # the shadowed default, whose type the guard reads (docs/52)
        elif (slot := _rt.plan_slot_attr(recv_type, name)) is not None:
            cache[instr.offset] = AttrCacheEntry(slot[0], slot[1], 0)  # LOAD_ATTR_SLOT (docs/42)
        elif (field := _rt.plan_tuple_field(recv_type, name)) is not None:
            cache[instr.offset] = AttrCacheEntry.tuple_field(*field)  # a NamedTuple field (docs/45)
        elif (cv := _rt.plan_class_value(recv_type, name)) is not None:
            # a class constant through the instance (docs/52): the value pinned with the type
            class_values[instr.offset] = ClassValueEntry(cv[0], cv[1], cv[2], id(cv[3]))
            keepalive.append(cv[3])
        else:
            continue
        keepalive.append(recv_type)

    return cache, keepalive, class_values, class_attrs


def _plan_method_form_values(
        decoded: DecodedCode,
        fb: FeedbackBuffer,
        co_names: tuple[str, ...],
        planned: ta.Container[int],
) -> tuple[dict[int, AttrCacheEntry], list[object]]:
    # Method-form LOAD_ATTR sites whose attribute is an instance value, not a method (docs/55): a callable kept in an
    # attribute and called - `self._clock()`, `self.__ref()`. CPython reads it as LOAD_ATTR_INSTANCE_VALUE whatever
    # the form (the method form pushes a NULL beside the value); the method cache plans only what it finds on the
    # type, so these went to the generic lookup. Planned exactly as the attribute form's instance values are - and
    # kept apart from that cache, whose sites the loop and inline analyses take to push one value.
    readout = fb.readout()
    cache: dict[int, AttrCacheEntry] = {}
    keepalive: list[object] = []
    for instr in decoded.instrs:
        if instr.opinfo.name != 'LOAD_ATTR' or not (instr.oparg & 1) or instr.offset in planned:
            continue
        site = readout.get(instr.offset)
        if site is None or not site.is_monomorphic or site.operands[0].type is None or \
                site.operands[0].receiver is not None:
            continue
        recv_type = site.operands[0].type
        plan = _rt.plan_instance_attr(recv_type, co_names[instr.oparg >> 1])
        if plan is None:
            continue
        cache[instr.offset], pinned = AttrCacheEntry.from_plan(plan)
        if pinned is not None:
            keepalive.append(pinned)
        keepalive.append(recv_type)
    return cache, keepalive


def _namedtuple_new(cls: type) -> types.FunctionType | None:
    # cls's generated NamedTuple __new__, recognized by structure, not name (docs/45): a strict tuple subclass of
    # metaclass type, with no __init__ of its own, defining `__new__ = lambda _cls, a, b: _tuple_new(_cls, (a, b))` -
    # positional parameters only, its namespace's _tuple_new being tuple.__new__, its body exactly that one call.
    if type(cls) is not type or not issubclass(cls, tuple) or cls is tuple or cls.__init__ is not object.__init__:
        return None
    fn = getattr(cls.__dict__.get('__new__'), '__func__', None)
    if type(fn) is not types.FunctionType or fn.__globals__.get('_tuple_new') is not tuple.__new__:
        return None
    code = fn.__code__
    if code.co_flags & 0x0C or code.co_kwonlyargcount or code.co_posonlyargcount or fn.__kwdefaults__:
        return None  # (no *args / **kwargs, keyword-only or positional-only parameters)
    if code.co_names != ('_tuple_new',) or code.co_cellvars or code.co_freevars or code.co_nlocals != code.co_argcount:
        return None
    params = code.co_varnames[:code.co_argcount]
    want = ['RESUME', 'LOAD_GLOBAL', *(['LOAD_FAST'] * len(params)), 'BUILD_TUPLE', 'CALL', 'RETURN_VALUE']
    seen: list[str] = []
    loaded: list[str] = []
    for ins in dis.get_instructions(code):
        if ins.opname in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
            seen.append('LOAD_FAST')
            loaded.append(ins.argval)
        elif ins.opname in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
            seen += ['LOAD_FAST', 'LOAD_FAST']
            loaded += list(ins.argval)
        elif ins.opname == 'BUILD_TUPLE' and ins.arg != len(params) - 1:
            return None
        elif ins.opname == 'CALL' and ins.arg != 2:
            return None
        else:
            seen.append(ins.opname)
    if seen != want or loaded != list(params):
        return None
    return fn


class _FieldStore(ta.NamedTuple):
    # one store of a recognized __init__: the field, and its value - an argument (its index) or a code constant
    field: str
    arg: int
    const: object = None


def _dataclass_init(cls: type) -> tuple[types.FunctionType, list[_FieldStore], ta.Any] | None:
    # cls's __init__ when it only stores fields (docs/45), recognized by structure - the dataclass-generated shape, or a
    # hand-written one alike: `__dataclass_builtins_object__.__setattr__(self, 'f', a)` from a closure cell holding
    # object (frozen), or `self.f = a` / `self.f = CONST` - and nothing else. No __post_init__ (raising, its traceback
    # would lose __init__'s frame), object's own __new__, not abstract. Returns (the function, its stores in order, the
    # frozen form's cell).
    if type(cls) is not type or getattr(cls, '__new__') is not object.__new__:
        return None
    if getattr(cls, '__abstractmethods__', None) or hasattr(cls, '__post_init__'):
        return None
    fn = cls.__dict__.get('__init__')
    if type(fn) is not types.FunctionType:
        return None
    code = fn.__code__
    if code.co_flags & 0x0C or code.co_kwonlyargcount or code.co_posonlyargcount or fn.__kwdefaults__:
        return None
    params = list(code.co_varnames[:code.co_argcount])
    if len(params) < 1 or code.co_nlocals != code.co_argcount:
        return None
    ins = [i for i in dis.get_instructions(code) if i.opname not in ('COPY_FREE_VARS', 'RESUME', 'NOP')]
    if len(ins) < 2 or ins[-1].opname != 'RETURN_VALUE' or ins[-2].opname != 'LOAD_CONST':
        return None
    if ins[-2].argval is not None:
        return None
    body = ins[:-2]
    loads = ('LOAD_FAST', 'LOAD_FAST_BORROW')
    pairs = ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW')
    self_name, args = params[0], params[1:]
    stores: list[_FieldStore] = []
    frozen = None
    k = 0
    while k < len(body):
        b = body[k:k + 7]
        if b[0].opname == 'LOAD_DEREF' and b[0].argval == '__dataclass_builtins_object__':
            if (frozen is False or len(b) < 7 or b[1].opname != 'LOAD_ATTR' or b[1].argval != '__setattr__' or
                    b[2].opname not in loads or b[2].argval != self_name or b[3].opname != 'LOAD_CONST' or
                    not isinstance(b[3].argval, str) or b[4].opname not in loads or b[4].argval not in args or
                    b[5].opname != 'CALL' or b[5].arg != 3 or b[6].opname != 'POP_TOP'):
                return None
            frozen = True
            stores.append(_FieldStore(b[3].argval, args.index(b[4].argval)))
            k += 7
        elif frozen is True:
            return None
        elif b[0].opname in pairs and len(b) >= 2 and b[1].opname == 'STORE_ATTR':
            if b[0].argval[1] != self_name or b[0].argval[0] not in args:
                return None
            frozen = False
            stores.append(_FieldStore(b[1].argval, args.index(b[0].argval[0])))
            k += 2
        elif (b[0].opname in ('LOAD_CONST', 'LOAD_SMALL_INT') and len(b) >= 3 and b[1].opname in loads and
                b[1].argval == self_name and b[2].opname == 'STORE_ATTR'):
            frozen = False
            # (LOAD_CONST's value is the code's own constant; LOAD_SMALL_INT's a small int - an immortal singleton)
            stores.append(_FieldStore(b[2].argval, -1, b[0].argval))
            k += 3
        else:
            return None
    if not stores or len({st.field for st in stores}) != len(stores):
        return None
    cell = None
    if frozen:
        cells = dict(zip(code.co_freevars, fn.__closure__ or ()))
        cell = cells.get('__dataclass_builtins_object__')
        if cell is None or cell.cell_contents is not object:
            return None
    elif code.co_freevars:
        return None
    return fn, stores, cell


def _plan_record_ctors(decoded: DecodedCode, fb: FeedbackBuffer) -> tuple[dict[int, RecordCtor], list[object]]:
    # CALL sites whose recorded callee was always one NamedTuple class, called with exactly its fields positionally
    # (docs/45): constructed directly - escape analysis's first step (docs/46)
    readout = fb.readout()
    out: dict[int, RecordCtor] = {}
    keep: list[object] = []
    for instr in decoded.instrs:
        if instr.opinfo.name != 'CALL':
            continue
        site = readout.get(instr.offset)
        if site is None or site.op not in CALLEE_OPS or not site.operands:
            continue
        cls = site.operands[0].type
        if cls is None or site.operands[0].instance:
            continue  # (an instance of the class called - its __call__, docs/71 - is not the class called)
        if (fn := _namedtuple_new(cls)) is not None:
            if fn.__code__.co_argcount != instr.oparg + 1 or (version := _rt.type_version(cls)) == 0:
                continue
            out[instr.offset] = RecordCtor(id(cls), version, instr.oparg, id(fn), id(fn.__code__))
            keep += [cls, fn, fn.__code__]
        elif (dc_init := _dataclass_init(cls)) is not None and dc_init[0].__code__.co_argcount == instr.oparg + 1:
            # a dataclass, or an __init__ of its shape (docs/45): each field's store planned into a fresh instance, all
            # at one type version - two words each (see paal_new_dataclass)
            init, field_stores, cell = dc_init
            planned = [_rt.plan_field_store(cls, st.field, cell is not None) for st in field_stores]
            if any(p is None for p in planned) or len({p[1] for p in planned if p is not None}) != 1:
                continue
            words: list[int] = []
            for st, p in zip(field_stores, ta.cast('list[tuple[str, int, int]]', planned)):
                kind_bits = (p[0] == 'slot') | (2 if st.arg < 0 else 0)
                words += [(p[2] << 2) | kind_bits, st.arg if st.arg >= 0 else id(st.const)]
            stores = (ctypes.c_int64 * len(words))(*words)
            out[instr.offset] = RecordCtor(
                id(cls), ta.cast('tuple', planned[0])[1], len(field_stores), id(init), id(init.__code__),
                kind='dataclass', stores_addr=ctypes.addressof(stores), cell_addr=id(cell) if cell is not None else 0)
            keep += [cls, init, init.__code__, stores, cell, *(st.const for st in field_stores if st.arg < 0)]
    return out, keep


def _plan_builtin_calls(decoded: DecodedCode, fb: FeedbackBuffer) -> tuple[dict[int, BuiltinCall], list[object]]:
    # CALL sites whose recorded callee was always one known builtin, called with its arity (docs/50): CPython's
    # CALL_ISINSTANCE and CALL_LEN
    readout = fb.readout()
    out: dict[int, BuiltinCall] = {}
    keep: list[object] = []
    for instr in decoded.instrs:
        if instr.opinfo.name != 'CALL':
            continue
        site = readout.get(instr.offset)
        if site is None or site.op not in CALLEE_OPS or not site.operands:
            continue
        callee = site.operands[0]
        fn = callee.builtin
        if fn is builtins.isinstance and instr.oparg == 2:
            kind = 'isinstance'
        elif fn is builtins.len and instr.oparg == 1:
            kind = 'len'
        elif (class_kind := _class_call_kind(callee, instr.oparg)) is not None:
            # a builtin class called, or a weakref (docs/55): guarded by the class's identity - builtin classes
            # that live as long as the interpreter
            out[instr.offset] = BuiltinCall(class_kind, id(callee.type))
            continue
        else:
            continue
        entry = BuiltinCall(kind, id(fn))
        if kind == 'isinstance' and (abc_ := _abc_shortcut()) is not None:
            meta, version, check_fn = abc_
            entry = BuiltinCall(kind, id(fn), id(meta), version, id(check_fn))
            keep += [meta, check_fn]
        out[instr.offset] = entry
        keep.append(fn)
    return out, keep


def _class_call_kind(callee: TypeFeedback, nargs: int) -> str | None:
    # the calls of builtin classes that are one C step (docs/55), by the recorded callable: the class itself called
    # with one argument - type(x) (CPython's CALL_TYPE_1), bool(x), weakref.ref(x) - or an instance of exactly
    # weakref.ref called with none
    if not callee.is_monomorphic or callee.type is None:
        return None
    if callee.instance:
        return 'weakref_call' if callee.type is weakref.ref and nargs == 0 else None
    if nargs != 1:
        return None
    if callee.type is type:
        return 'type1'
    if callee.type is bool:
        return 'bool1'
    if callee.type is weakref.ref:
        return 'weakref_new'
    return None


def _plan_object_inits(
        decoded: DecodedCode, super_attrs: ta.Mapping[int, SuperAttrEntry], skip: ta.Container[int],
) -> dict[int, BuiltinCall]:
    # `super().__init__()` where the lookup's plan resolved to object.__init__ itself (docs/55): the CALL of no
    # arguments that consumes the pair does nothing - object_init accepts a bare self and returns - so it is planned
    # away, guarded by the callable being that very slot wrapper (the super plan's miss path may push anything).
    object_init = vars(object)['__init__']
    out: dict[int, BuiltinCall] = {}
    for block in decoded.blocks:
        for prev, instr in itertools.pairwise(block.instrs):
            entry = super_attrs.get(prev.offset)
            if entry is None or entry.attr_addr != id(object_init) or instr.offset in skip:
                continue
            if instr.opinfo.name == 'CALL' and instr.oparg == 0:
                out[instr.offset] = BuiltinCall('object_init', id(object_init))
    return out


def _abc_shortcut() -> tuple[type, int, object] | None:
    # (docs/54) abc.ABCMeta, the version at which its __instancecheck__ is the standard library's one-line method
    # around _abc._abc_instancecheck, and that C function - or None when the pure-Python abc is in use
    import abc  # noqa: PLC0415
    try:
        import _abc  # type: ignore[import-not-found]  # noqa: PLC0415
    except ImportError:
        return None
    meth = abc.ABCMeta.__dict__.get('__instancecheck__')
    check_fn = getattr(_abc, '_abc_instancecheck', None)
    if type(meth) is not types.FunctionType or meth.__module__ != 'abc' or check_fn is None:
        return None
    version = _rt.type_version(abc.ABCMeta)
    if version == 0:
        return None
    # ... and its answers remembered (docs/60), when `__subclasscheck__` - what the C function falls back to - is
    # the library's too: the first pin stays the runtime's (a later, different one keeps the plain shortcut)
    sub = abc.ABCMeta.__dict__.get('__subclasscheck__')
    if type(sub) is types.FunctionType and sub.__module__ == 'abc':
        data_type = type(abc.ABC._abc_impl)  # type: ignore[attr-defined]  # noqa: SLF001
        token = abc.get_cache_token()
        if isinstance(token, int):
            _rt.abc_setup(abc.ABCMeta, version, check_fn, _abc, data_type, token)
    return abc.ABCMeta, version, check_fn


def _plan_module_attrs(decoded: DecodedCode, fb: FeedbackBuffer) -> list[int]:
    # LOAD_ATTR sites (either form) whose recorded receiver stayed exactly the module type (docs/45): each reads the
    # module's dict through a self-filling cell, as LOAD_GLOBAL reads globals - CPython's LOAD_ATTR_MODULE
    readout = fb.readout()
    return [
        instr.offset
        for instr in decoded.instrs
        if instr.opinfo.name == 'LOAD_ATTR'
        and (site := readout.get(instr.offset)) is not None
        and site.is_monomorphic
        and site.operands[0].type is types.ModuleType
    ]


def _plan_store_cache(
        decoded: DecodedCode,
        fb: FeedbackBuffer,
        co_names: tuple[str, ...],
) -> tuple[dict[int, StoreAttrEntry], list[object]]:
    # STORE_ATTR sites whose owner (the second operand) stayed one type that _rt can plan a store for (docs/43)
    readout = fb.readout()
    cache: dict[int, StoreAttrEntry] = {}
    keepalive: list[object] = []
    for instr in decoded.instrs:
        if instr.opinfo.name != 'STORE_ATTR':
            continue
        site = readout.get(instr.offset)
        if site is None or len(site.operands) != 2 or not site.operands[1].is_monomorphic:
            continue
        owner_type = site.operands[1].type
        if owner_type is None:
            continue
        plan = _rt.plan_store_attr(owner_type, co_names[instr.oparg])
        if plan is None:
            continue
        cache[instr.offset] = StoreAttrEntry(*plan)
        keepalive.append(owner_type)
    return cache, keepalive


def _unresolved_callees(
        fb: FeedbackBuffer,
        resolve_code: ta.Callable[[int], types.CodeType | None] | None,
) -> tuple[int, ...]:
    # the recorded addresses of CALL sites whose feedback settled on one callee that is neither a compiled code, a
    # live class nor a known builtin: a function not compiled yet (or, rarely, a callee since freed). The runtime
    # recompiles this code when a code object at such an address compiles (docs/50); it never dereferences them.
    return tuple(sorted({
        o.addr
        for site in fb.readout(resolve_code=resolve_code).values()
        if site.op in CALLEE_OPS and site.is_monomorphic
        for o in site.operands
        if o.code is None and o.type is None and o.builtin is None and o.addr
    }))


def _plan_call_callees(
        fb: FeedbackBuffer,
        resolve_code: ta.Callable[[int], types.CodeType | None] | None,
) -> dict[int, ResolvedCallee]:
    # {CALL offset -> the callee's code, and whether it was called as a bound method} where the CALL-site feedback
    # stayed one code object that the runtime can vouch is alive (docs/43, 50)
    if resolve_code is None:
        return {}
    return {
        off: ResolvedCallee(site.operands[0].code, site.operands[0].bound)
        for off, site in fb.readout(resolve_code=resolve_code).items()
        if site.op in CALLEE_OPS and site.operands and site.operands[0].code is not None
    }


def _elidable_handler(decoded: DecodedCode, handler: HandlerInfo, co_names: tuple[str, ...]) -> tuple[int, int] | None:
    # The handler shape a raise can be elided into (docs/54): PUSH_EXC_INFO; LOAD_GLOBAL AttributeError;
    # CHECK_EXC_MATCH; POP_JUMP_IF_FALSE (to the reraise); [NOT_TAKEN]; POP_TOP; POP_EXCEPT ... - nothing between the
    # match and the POP_EXCEPT that could see the exception. Returns (the LOAD_GLOBAL offset, the POP_EXCEPT offset).
    by_offset = {i.offset: i for b in decoded.blocks for i in b.instrs}
    offsets = sorted(by_offset)
    nxt = dict(itertools.pairwise(offsets))
    entry = next((b for b in decoded.blocks if b.offset == handler.target), None)
    if entry is None or len(entry.instrs) != 4:
        return None
    push, load, match, branch = entry.instrs
    if (push.opinfo.name, load.opinfo.name, match.opinfo.name, branch.opinfo.name) != (
            'PUSH_EXC_INFO', 'LOAD_GLOBAL', 'CHECK_EXC_MATCH', 'POP_JUMP_IF_FALSE'):
        return None
    if (load.oparg & 1) or co_names[load.oparg >> 1] != 'AttributeError':
        return None
    off = nxt.get(branch.offset)
    while off is not None and by_offset[off].opinfo.name == 'NOT_TAKEN':
        off = nxt.get(off)
    if off is None or by_offset[off].opinfo.name != 'POP_TOP':
        return None
    off = nxt.get(off)
    if off is None or by_offset[off].opinfo.name != 'POP_EXCEPT':
        return None
    if by_offset[off].stack_depth != handler.level + int(handler.lasti) + 1:
        return None
    return load.offset, off


def _plan_exc_elisions(
        decoded: DecodedCode,
        fb: FeedbackBuffer,
        co_names: tuple[str, ...],
        attr_cache: ta.Mapping[int, AttrCacheEntry],
) -> dict[int, ExcElision]:
    # Each LOAD_ATTR with an instance-value cache (no class default) and each DELETE_ATTR whose owner stayed one type
    # with the name in its inline values, protected by a handler of the elidable shape (docs/54): the absent case -
    # the slot NULL - enters the handler body directly instead of raising AttributeError into it.
    readout = fb.readout()
    plans: dict[int, ExcElision] = {}
    shapes: dict[int, tuple[int, int] | None] = {}
    for instr in decoded.instrs:
        name = instr.opinfo.name
        h = instr.handler
        if h is None or name not in ('LOAD_ATTR', 'DELETE_ATTR'):
            continue  # (either form of the read: an absent callable under `except AttributeError`, docs/55)
        if h.target not in shapes:
            shapes[h.target] = _elidable_handler(decoded, h, co_names)
        shape = shapes[h.target]
        if shape is None:
            continue
        if name == 'LOAD_ATTR':
            entry = attr_cache.get(instr.offset)
            if entry is None or entry.fallback or entry.is_slot or entry.tuple_index >= 0:
                continue
            version, value_offset, valid_offset = entry.version, entry.value_offset, entry.valid_offset
        else:
            site = readout.get(instr.offset)
            if site is None or not site.is_monomorphic or site.operands[0].type is None:
                continue
            owner_type = site.operands[0].type
            attr = co_names[instr.oparg]
            read = _rt.plan_instance_attr(owner_type, attr)
            store = _rt.plan_store_attr(owner_type, attr)
            if read is None or len(read) != 3 or store is None or store[0] != 'values' or \
                    (store[1], store[2]) != (read[0], read[1]):
                continue  # (generic setattr, the name in no class of the MRO, in the inline values: both agree)
            version, value_offset, valid_offset = read
        plans[instr.offset] = ExcElision(
            'load' if name == 'LOAD_ATTR' else 'delete', version, value_offset, valid_offset, shape[0],
            id(AttributeError), shape[1], h.level, h.lasti)
    return plans


_METHOD_DESCRIPTOR_FLAG = 1 << 17  # Py_TPFLAGS_METHOD_DESCRIPTOR


def _plan_super_attrs(
        decoded: DecodedCode, fb: FeedbackBuffer, code: types.CodeType,
) -> tuple[dict[int, SuperAttrEntry], list[object]]:
    # Each method-form LOAD_SUPER_ATTR whose self stayed one type T (docs/54): the class is the one of T's MRO that
    # owns this very code (the method being compiled - `super()` names no other), and `super(cls, self).name` is then
    # the first `name` after cls in T's MRO, fixed while T's version holds (a base's dict changing invalidates it). A
    # method descriptor there (a function, a slot wrapper such as object.__init__, a C method) is what CPython's
    # LOAD_SUPER_ATTR_METHOD pushes with self: planned; anything else - a property, a classmethod, absent - is not.
    readout = fb.readout()
    plans: dict[int, SuperAttrEntry] = {}
    keepalive: list[object] = []
    for instr in decoded.instrs:
        if instr.opinfo.name != 'LOAD_SUPER_ATTR' or not (instr.oparg & 1):
            continue
        site = readout.get(instr.offset)
        if site is None or len(site.operands) != 3:
            continue
        self_fb = site.operands[2]
        if not self_fb.is_monomorphic or self_fb.type is None or self_fb.receiver is not None:
            continue
        self_type = self_fb.type
        mro = getattr(self_type, '__mro__', None)
        if not mro:
            continue
        owner = next((k for k in mro if any(getattr(v, '__code__', None) is code for v in vars(k).values())), None)
        if owner is None:
            continue
        name = code.co_names[instr.oparg >> 2]
        attr = next((vars(k)[name] for k in mro[mro.index(owner) + 1:] if name in vars(k)), None)
        if attr is None or not (type(attr).__flags__ & _METHOD_DESCRIPTOR_FLAG):
            continue
        version = _rt.type_version(self_type)
        if not version:
            continue
        plans[instr.offset] = SuperAttrEntry(id(owner), version, id(attr))
        keepalive += [owner, self_type, attr]
    return plans, keepalive


def _window_self_kind(before: ta.Sequence[DecodedInstr], self_depth: int) -> str:
    # what a CALL's self_or_null slot holds, from the instruction in the same block that last wrote it: PUSH_NULL or
    # LOAD_GLOBAL's pushed NULL -> 'null'; anything else (a method-form LOAD_ATTR: a method's self, or NULL when the
    # attribute was not a method) -> 'dynamic', checked at the call
    for p in reversed(before):
        lo = p.stack_depth - p.opinfo.pops(p.oparg)
        if lo <= self_depth < lo + p.opinfo.pushes(p.oparg):
            if p.opinfo.name == 'PUSH_NULL':
                return 'null'
            if p.opinfo.name == 'LOAD_GLOBAL' and (p.oparg & 1) and self_depth == p.stack_depth + 1:
                return 'null'
            return 'dynamic'
    return 'dynamic'


def _plan_c_calls(decoded: DecodedCode, fb: FeedbackBuffer, skip: ta.Container[int]) -> dict[int, CCall]:
    # Each remaining CALL whose callable was a C callable (docs/54): a builtin_function_or_method - a builtin (abs,
    # sorted, ...) or a bound builtin method (`g = d.get; g(k)`) - with NULL below it, or a method-form LOAD_ATTR's
    # window (`l.append(x)`, `d.get(k)`, `s.lower()`) - a method descriptor with its receiver below it, or the bound
    # builtin method the baseline's generic read made (its feedback: a builtin_function_or_method). The lowering reads
    # the callable's type, its PyMethodDef flags and the receiver's type at the call, as CPython's CALL_BUILTIN_* /
    # CALL_METHOD_DESCRIPTOR_* do, and calls the C function directly: no pins, no helper.
    readout = fb.readout()
    plans: dict[int, CCall] = {}
    for block in decoded.blocks:
        for k, instr in enumerate(block.instrs):
            if instr.opinfo.name != 'CALL' or instr.offset in skip or instr.oparg > _C_CALL_MAX_ARGS:
                continue
            site = readout.get(instr.offset)
            if site is None or not site.is_monomorphic:
                continue
            callee = site.operands[0]
            self_kind = _window_self_kind(block.instrs[:k], instr.stack_depth - (2 + instr.oparg) + 1)
            if callee.c_function and self_kind == 'null':
                plans[instr.offset] = CCall('builtin', instr.oparg)
            elif self_kind == 'dynamic' and (
                    callee.c_function or (callee.instance and callee.type is types.MethodDescriptorType)):
                plans[instr.offset] = CCall('method', instr.oparg)
    return plans


# a direct C call's argument vector lives in a per-function scratch (docs/54): this many words
_C_CALL_MAX_ARGS = 8


def _plan_ctor_splices(
        decoded: DecodedCode,
        fb: FeedbackBuffer,
        consts: tuple[object, ...],
        skip: ta.Container[int],
        callee_feedback: ta.Callable[[types.CodeType], FeedbackBuffer | None] | None,
        resolve_code: ta.Callable[[int], types.CodeType | None] | None,
        allow_cold: bool,
) -> tuple[dict[int, InlinePlan], list[object], bool]:
    # {CALL / CALL_KW offset -> the constructor splice} for each site whose recorded callee was one plain class with an
    # __init__ that only stores into the fresh instance (docs/54); plus what to keep alive, and whether a plan is
    # pending on feedback still to come
    out: dict[int, InlinePlan] = {}
    keep: list[object] = []
    pending = False
    if callee_feedback is None or resolve_code is None:
        return out, keep, pending  # (the optimizing tier always has both)
    readout = fb.readout()
    for block in decoded.blocks:
        for k, instr in enumerate(block.instrs):
            if instr.opinfo.name not in ('CALL', 'CALL_KW') or instr.offset in skip:
                continue
            site = readout.get(instr.offset)
            if site is None or site.op not in CALLEE_OPS or not site.operands:
                continue
            cls = site.operands[0].type
            if not isinstance(cls, type) or site.operands[0].code is not None or site.operands[0].builtin is not None:
                continue
            if site.operands[0].instance:
                continue  # (an instance of the class called, not the class: nothing is constructed - docs/71)
            kwnames: tuple[str, ...] | None = None
            if instr.opinfo.name == 'CALL_KW':
                prev = block.instrs[k - 1] if k > 0 else None
                if prev is None or prev.opinfo.name != 'LOAD_CONST':
                    continue
                names = consts[prev.oparg]
                if not isinstance(names, tuple) or not all(isinstance(n, str) for n in names):
                    continue
                kwnames = names
            plan = ctor_plan(instr, cls, kwnames, allow_cold=allow_cold)
            if plan is None:
                continue
            plan = _stamp_purity(
                _specialize_inline_plan(plan, callee_feedback, resolve_code, 0, None, allow_cold, None))
            pending = pending or plan.pending
            if not plan.pure:
                continue
            out[instr.offset] = plan
            keep += [*plan.pins, plan.callee_code]
    return out, keep, pending


def _plan_dunder_calls(
        decoded: DecodedCode,
        fb: FeedbackBuffer,
        skip: ta.Container[int],
) -> tuple[dict[int, MethodCacheEntry], list[object]]:
    # {CALL offset -> (the type, its version, its __call__)} for each CALL whose callable stayed an instance of one
    # type - not a function, a class or a builtin - whose `__call__`, found as the interpreter finds a special
    # method (on the type, through its MRO, never on the instance), is a plain function (docs/71). The type's
    # version pins that: assigning `__call__` anywhere in the MRO moves it. Also the type and the function, to pin.
    out: dict[int, MethodCacheEntry] = {}
    keep: list[object] = []
    readout = fb.readout()
    for instr in decoded.instrs:
        if instr.opinfo.name != 'CALL' or instr.offset in skip:
            continue
        site = readout.get(instr.offset)
        if site is None or not site.operands:
            continue
        callee = site.operands[0]
        if not callee.is_monomorphic or not callee.instance or callee.type is None:
            continue
        tp = callee.type
        func = next((k.__dict__['__call__'] for k in tp.__mro__ if '__call__' in k.__dict__), None)
        if type(func) is not types.FunctionType:
            continue  # (a slot wrapper, a staticmethod, another callable: the generic call keeps those)
        version = _rt.type_version(tp)
        if not version:
            continue
        out[instr.offset] = MethodCacheEntry(id(tp), version, id(func))
        keep += [tp, func]
    return out, keep


def _plan_known_calls(
        decoded: DecodedCode,
        callees: dict[int, ResolvedCallee],
        skip: ta.Container[int],
) -> tuple[dict[int, KnownCall], list[object]]:
    # {CALL offset -> KnownCall} for each CALL (not inlined, not a record constructor or a builtin) whose recorded
    # callee is one function's code, taking exactly the arguments passed - no varargs or keywords to bind - or
    # leaving trailing parameters to their defaults (docs/55: expected_self -1, the self slot and the defaults read
    # at the call) - so the call is a frame push into the code the plan pins (docs/54). A callee the baseline saw as
    # a bound-method
    # object counts: the optimized site's method cache hands the function and its self to the same window, and the
    # guard tells the two shapes apart at run time. The code's runtime state is created now if the callee was never
    # entered, and its address baked.
    out: dict[int, KnownCall] = {}
    keep: list[object] = []
    for instr in decoded.instrs:
        if instr.opinfo.name != 'CALL' or instr.offset in skip:
            continue
        rc = callees.get(instr.offset)
        if rc is None:
            continue
        code = rc.code
        if (code.co_flags & 0x0D) != 0x01 or code.co_kwonlyargcount:  # CO_OPTIMIZED, no CO_VARARGS/CO_VARKEYWORDS
            continue
        expected_self = code.co_argcount - instr.oparg
        if expected_self < 0:
            continue  # (more arguments than parameters: the general call's TypeError)
        if expected_self > 1:
            expected_self = -1  # trailing parameters left to their defaults, whichever way the self slot is (docs/55)
        addr = _rt.code_state_addr(code)
        if not addr:
            continue
        out[instr.offset] = KnownCall(id(code), addr, expected_self)
        keep.append(code)
    return out, keep


def _plan_feedback(decoded: DecodedCode) -> FeedbackBuffer | None:
    # Assign each instrumented site a contiguous run of operand words - one per size-1 input slot, in stack order (the
    # same slots the lowering's input walk loads). The site's word_base is where that run starts in the buffer.
    sites: dict[int, SiteSlots] = {}
    nwords = 0

    for instr in decoded.instrs:
        if instr.opinfo.name in CALLEE_OPS:
            # one word: the callee's code object (docs/43)
            sites[instr.offset] = SiteSlots(op=instr.opinfo.name, word_base=nwords, noperands=1)
            nwords += 1
            continue

        if instr.opinfo.name not in INSTRUMENTED_OPS:
            continue

        noperands = sum(
            1
            for slot in instr.opinfo.inputs
            if eval_size(slot_size_expr(slot), instr.oparg) == 1
        )
        if noperands == 0:
            continue

        if instr.opinfo.name == 'LOAD_ATTR':
            # the receiver's type, up to two of them (docs/43): a second word for a two-class site
            sites[instr.offset] = SiteSlots(op='LOAD_ATTR', word_base=nwords, noperands=1, bimorphic=True)
            nwords += 2
            continue
        sites[instr.offset] = SiteSlots(op=instr.opinfo.name, word_base=nwords, noperands=noperands)
        nwords += noperands

    # A code with no instrumented site still gets a (zero-word) buffer: its presence is what arms tier-up, and the
    # optimizing tier improves code it has no type feedback for - cached global loads (docs/42), refcount fast paths.
    return FeedbackBuffer(sites, nwords)


class PlansTaken(Exception):  # noqa: N818
    """codegen(plans_out=...) has handed its plans over, and lowered nothing."""


@dc.dataclass(frozen=True, kw_only=True)
class SitePlans:
    """
    The optimizing tier's plans for single instructions - each a cache or a known call lowered on the frame, with the
    stack effect its instruction has - for an engine that lowers the code itself and leaves instructions as they are
    (paal.hir, docs/74). What the plans bake by address is in `keepalive`: held for as long as the code.
    """

    method_cache: ta.Mapping[int, MethodCacheEntry]
    poly_method_cache: ta.Mapping[int, tuple[MethodCacheEntry, ...]]
    # the offsets of LOAD_ATTRs planned together with the PUSH_NULL after them, and of those PUSH_NULLs: one
    # instruction then does the other's work, which an engine that lifts them one by one cannot use
    fused: frozenset[int]
    # ... the pairs: the LOAD_ATTR's offset -> its PUSH_NULL's. An engine that lifts the two as one instruction -
    # the read pushing the callable and its self-or-NULL both, the PUSH_NULL nothing - can use the read's plan
    fused_nulls: ta.Mapping[int, int]
    attr_cache: ta.Mapping[int, AttrCacheEntry]
    class_values: ta.Mapping[int, ClassValueEntry]
    class_attrs: ta.Mapping[int, ClassAttrEntry]
    store_cache: ta.Mapping[int, ta.Any]
    # the operators with a fast path for the types their site has seen (docs/20 on): a compare of two strs, a
    # truth test of a bool or a None, a subscript of a list or a tuple by an int, arithmetic the other engine did
    # not take itself - offset -> the kind, as the lowering's `specialize`
    specialized: ta.Mapping[int, str]
    known_calls: ta.Any
    # The plans that replace a whole call, a constructor or a property read (the lowering's keywords, by name): a
    # body spliced in with its own scratch frame, a record built in place, a C function or a builtin called
    # directly. Each is still one instruction's lowering; the lowering's prologue allocates what they run in.
    calls: ta.Mapping[str, ta.Any]
    # the cells every planned global read goes through - the code's own LOAD_GLOBALs, a spliced body's, a record
    # constructor's namespace check - and the form each of the code's own was found in
    global_cells: GlobalCacheCells | None
    global_forms: ta.Mapping[int, str]
    # the one pair of globals and builtins dicts the code is compiled for, by address, where there is one (docs/55):
    # the cells are then read by their watched word - one load - behind a check, at entry, that the frame runs with
    # that pair. The engine that uses the plans makes the check.
    watch_dicts: tuple[int, int] | None
    keepalive: list[object]


def codegen(
        code: types.CodeType,
        *,
        target: Target | None = None,
        refuse_instrumented: bool = True,
        feedback: bool = False,
        registers: bool = False,
        specialize: FeedbackBuffer | None = None,
        callee_feedback: ta.Callable[[types.CodeType], FeedbackBuffer | None] | None = None,
        resolve_code: ta.Callable[[int], types.CodeType | None] | None = None,
        deopt_at: frozenset[int] | None = None,
        inline_refcounts: bool | ta.Literal['loops'] | None = None,
        allow_cold: bool = True,
        despecialize: frozenset[int] | None = None,
        global_forms_hint: ta.Mapping[int, str] | None = None,
        global_dicts_hint: tuple[int, int] | None = None,
        plans_out: list[SitePlans] | None = None,
) -> Codegen:
    # `plans_out`: for an engine that lowers the code itself (paal.hir) and wants this one's plans for the
    # instructions it leaves as they are - they are appended, and nothing is lowered (PlansTaken is raised).
    tgt = target if target is not None else get_native_target()
    comments = comments_enabled()  # (diagnostics only: annotations, never different code - docs/47)
    # (the optimizing tier only: the baseline lowers everything generic by design)
    count_generic_ops = diag.get().generic_ops and specialize is not None
    if tgt.arch not in SUPPORTED_ARCHES:
        raise UnsupportedError('unsupported_target', f'no baseline backend for arch {tgt.arch!r}')

    ci = CodeInfo.from_raw(_rt.get_code_info(code))
    decoded = decode(code, refuse_instrumented=refuse_instrumented)

    # Optional type-feedback instrumentation (off by default -> dumb 1:1). Allocate one feedback word per observed
    # operand of each instrumented site up front, so the buffer address is a compile-time constant the generated code
    # writes into. No sites => an empty buffer (it still arms tier-up) and no instrumentation.
    fb = _plan_feedback(decoded) if feedback else None

    # Optional type specialization from *recorded* feedback (a tier-up recompile): int/float fast paths at the
    # monomorphic BINARY_OP / COMPARE_OP sites, each with an inline deopt to the generic lowering. Mutually exclusive
    # with fresh instrumentation. const_rhs folds a constant right operand into the fast path.
    spec: dict[int, str] | None = None
    const_rhs: dict[int, int] | None = None
    method_cache: dict[int, MethodCacheEntry] | None = None
    poly_method_cache: dict[int, tuple[MethodCacheEntry, ...]] | None = None
    keepalive: list[object] | None = None
    loop_carry: LoopCarryPlan | None = None
    float_locals: FloatLocalsPlan | None = None
    inline_plans: dict[int, InlinePlan] | None = None
    inline_refused: dict[int, str] = {}
    attr_cache: dict[int, AttrCacheEntry] | None = None
    class_values: dict[int, ClassValueEntry] | None = None
    class_attrs: dict[int, ClassAttrEntry] | None = None
    property_plans: dict[int, InlinePlan] = {}
    method_form_values: dict[int, AttrCacheEntry] = {}
    property_calls: dict[int, PropertyCall] = {}
    watch_dicts: tuple[int, int] | None = None
    store_cache: dict[int, StoreAttrEntry] | None = None
    global_cells: GlobalCacheCells | None = None
    fused_nulls: dict[int, int] = {}
    inline_pending = False
    record_ctors: dict[int, RecordCtor] = {}
    builtin_calls: dict[int, BuiltinCall] = {}
    unresolved_callees: tuple[int, ...] = ()
    known_calls: dict[int, KnownCall] = {}
    dunder_calls: dict[int, MethodCacheEntry] = {}
    ctor_splices: dict[int, InlinePlan] = {}
    c_calls: dict[int, CCall] = {}
    exc_elisions: dict[int, ExcElision] = {}
    global_forms: dict[int, str] = {}
    super_attrs: dict[int, SuperAttrEntry] = {}

    if specialize is not None:
        spec, const_rhs = _plan_specialization(decoded, specialize)
        if despecialize:
            # the sites a deopt storm named (docs/53): generic again, whatever the feedback says
            spec = {off: v for off, v in spec.items() if off not in despecialize}
            const_rhs = {off: v for off, v in const_rhs.items() if off not in despecialize}
        (
            method_cache,
            keepalive,
            poly_method_cache,
            fused_nulls,
        ) = _plan_method_cache(decoded, specialize, code.co_names)
        (
            attr_cache,
            attr_keep,
            class_values,
            class_attrs,
        ) = _plan_attr_cache(decoded, specialize, code.co_names)
        store_cache, store_keep = _plan_store_cache(decoded, specialize, code.co_names)
        keepalive = keepalive + attr_keep + store_keep
        # ... and the instance values read in the method form: a callable held in an attribute, called (docs/55)
        method_form_values, mfv_keep = _plan_method_form_values(
            decoded,
            specialize,
            code.co_names,
            (
                set(method_cache or ()) |
                set(poly_method_cache or ()) |
                set(despecialize or ())
            ),
        )
        keepalive = keepalive + mfv_keep

        # speculative method inlining: splice a hot inlinable leaf method's body into the caller at a method-cache'd
        # CALL. func_of_addr maps each cached callable's address to its code object (the funcs are in `keepalive`).
        func_of_addr = {id(f): f.__code__ for f in keepalive if type(f) is types.FunctionType}
        funcs = {id(f): f for f in keepalive if type(f) is types.FunctionType}  # (their dicts, docs/54)
        type_of_addr = {id(t): t for t in keepalive if isinstance(t, type)}

        call_callees = _plan_call_callees(specialize, resolve_code)
        # A CALL site settled on one callee the runtime cannot vouch for yet - not compiled, so unresolvable - is the
        # could-improve-later situation (docs/50): with tier-ups served first, a caller's optimizing compile usually
        # comes before its callees' first ones. The runtime recompiles this code when such a callee compiles.
        unresolved_callees = _unresolved_callees(specialize, resolve_code)
        deep_unresolved: list[int] = []  # (the inlined bodies' own, gathered while they are specialized below)
        inline_pending = bool(unresolved_callees)
        inline_plans, inline_keep = analyze_inline(
            decoded,
            method_cache,
            func_of_addr,
            type_of_addr,
            call_callees=call_callees,
            funcs=funcs,
            poly_method_cache=poly_method_cache,
            allow_cold=allow_cold,
            refused=inline_refused,
        )
        keepalive = (keepalive or []) + inline_keep

        # specialize each spliced body from its callee's own recorded feedback (callee offset space), when available;
        # then stamp each plan's purity (no ordinary Python on the hit path - the carry-over-call condition, docs/33).
        if inline_plans and callee_feedback is not None:
            inline_plans = {
                off: _specialize_inline_plan(
                    p,
                    callee_feedback,
                    resolve_code,
                    allow_cold=allow_cold,
                    unresolved=deep_unresolved,
                )
                if p.alt is None else replace(
                    _specialize_inline_plan(
                        p,
                        callee_feedback,
                        resolve_code,
                        allow_cold=allow_cold,
                        unresolved=deep_unresolved,
                    ),
                    alt=_specialize_inline_plan(
                        p.alt,
                        callee_feedback,
                        resolve_code,
                        allow_cold=allow_cold,
                        unresolved=deep_unresolved,
                    ),
                )
                for off, p in inline_plans.items()
            }
        if inline_plans:
            inline_plans = {off: _stamp_purity(p) for off, p in inline_plans.items()}

            # Only a pure body is spliced (docs/40). Every deopt inside an inlined body - a guard miss, an error - hands
            # the frame to ceval to re-run the whole CALL, which is only sound if nothing the body did before the deopt
            # is observable: a generic getattr (a property), a generic operator (a dunder) could run user code, and the
            # re-run would run it again. A body that is impure only because its callee has not recorded feedback yet
            # still asks for the re-tier (`pending`), after which it may specialize into a pure one.
            inline_pending = inline_pending or any(p.pending for p in inline_plans.values())
            for off, p in inline_plans.items():
                if not p.pure:
                    inline_refused[off] = (
                        'waiting for its callee to record' if p.pending else f'not pure: {first_impure(p)}')
                elif despecialize and off in despecialize:
                    inline_refused[off] = 'dropped after a deopt storm'
            inline_plans = {off: p for off, p in inline_plans.items() if p.pure}
            if despecialize:
                inline_plans = {off: p for off, p in inline_plans.items() if off not in despecialize}  # (docs/53)
            if deep_unresolved:
                unresolved_callees = tuple(sorted(set(unresolved_callees) | set(deep_unresolved)))
                inline_pending = True
            # nested callees' code objects are baked too (their names, the guard's code identity), and whatever the
            # bodies' planned reads pin (docs/52)
            keepalive += [sub.callee_code for p in inline_plans.values() for sub in p.tree()]
            keepalive += [o for p in inline_plans.values() for sub in p.tree() for o in sub.pins]

        # each plain-form LOAD_ATTR of a property on its one receiver type (docs/52): the getter's body spliced at the
        # read, specialized from the getter's own feedback and admitted only pure, exactly as a call's body is
        property_plans, prop_keep = _plan_property_reads(
            decoded,
            specialize,
            code.co_names,
            planned=(
                set(attr_cache or ()) |
                set(class_values or ()) |
                set(class_attrs or ())
            ),
            allow_cold=allow_cold,
        )
        if property_plans and callee_feedback is not None:
            property_plans = {
                off: _specialize_inline_plan(
                    p,
                    callee_feedback,
                    resolve_code,
                    allow_cold=allow_cold,
                    unresolved=deep_unresolved,
                )
                for off, p in property_plans.items()
            }
        if property_plans:
            property_plans = {off: _stamp_purity(p) for off, p in property_plans.items()}
            inline_pending = inline_pending or any(p.pending for p in property_plans.values())
            property_plans = {off: p for off, p in property_plans.items() if p.pure}
            if despecialize:
                property_plans = {off: p for off, p in property_plans.items() if off not in despecialize}  # (docs/53)
            keepalive += prop_keep + [sub.callee_code for p in property_plans.values() for sub in p.tree()]
            keepalive += [o for p in property_plans.values() for sub in p.tree() for o in sub.pins]
            if deep_unresolved:
                unresolved_callees = tuple(sorted(set(unresolved_callees) | set(deep_unresolved)))
                inline_pending = True
        # ... and the property reads whose getter is not spliced: the getter called directly (docs/55)
        property_calls, pcall_keep = _plan_property_calls(
            decoded,
            specialize,
            code.co_names,
            # (a site despecialized after a storm stays eligible: the storm was a splice's deopt - a getter sent
            # down its cold tail - and a call has no deopt of its own)
            planned=(
                set(attr_cache or ()) |
                set(class_values or ()) |
                set(class_attrs or ()) |
                set(property_plans)
            ),
        )
        keepalive = (keepalive or []) + pcall_keep

        # every LOAD_GLOBAL gets a self-filling cache cell (docs/42): no feedback needed, the cells fill at run time -
        # the code's own, keyed by offset, and each inlined body's (docs/44), keyed by (callee code, offset)
        global_keys: list[int | tuple[int, int]] = [i.offset for i in decoded.instrs if i.opinfo.name == 'LOAD_GLOBAL']
        # each LOAD_ATTR whose receiver was always exactly a module: CPython's LOAD_ATTR_MODULE, through a cell too
        global_keys += [module_attr_key(off) for off in _plan_module_attrs(decoded, specialize)]
        # each CALL that constructed one NamedTuple class: built directly (docs/45), its namespace checked by a cell
        record_ctors, ctor_keep = _plan_record_ctors(decoded, specialize)
        keepalive = (keepalive or []) + ctor_keep
        # each CALL of a known builtin: isinstance and len as CPython specializes them (docs/50)
        builtin_calls, builtin_keep = _plan_builtin_calls(decoded, specialize)
        keepalive += builtin_keep
        # each remaining CALL of one known plain function taking exactly its arguments: a frame push into the code
        # the plan pins, no dispatch and no code-state lookup (docs/54)
        known_calls, known_keep = _plan_known_calls(
            decoded,
            call_callees,
            (
                set(inline_plans or {}) |
                set(record_ctors) |
                set(builtin_calls)
            ),
        )
        keepalive += known_keep
        # each CALL of an instance of one type whose __call__ is a plain function: made as that method call (docs/71)
        dunder_calls, dunder_keep = _plan_dunder_calls(
            decoded, specialize, set(inline_plans or {}) | set(record_ctors) | set(builtin_calls) | set(known_calls))
        keepalive += dunder_keep
        # each remaining class call whose __init__ only stores into the fresh instance: allocated at the call and
        # __init__'s body spliced (docs/54)
        ctor_splices, ctor_keep, ctor_pending = _plan_ctor_splices(
            decoded,
            specialize,
            code.co_consts,
            (
                set(inline_plans or {}) |
                set(record_ctors) |
                set(builtin_calls)
            ),
            callee_feedback,
            resolve_code,
            allow_cold,
        )
        keepalive += ctor_keep
        inline_pending = inline_pending or ctor_pending
        # each remaining CALL of a C callable, made directly (docs/54)
        c_calls = _plan_c_calls(
            decoded,
            specialize,
            (
                set(inline_plans or {}) |
                set(record_ctors) |
                set(builtin_calls) |
                set(known_calls) |
                set(ctor_splices)
            ),
        )
        # absent-attribute raises into `except AttributeError: pass`-shaped handlers, elided (docs/54)
        exc_elisions = _plan_exc_elisions(
            decoded,
            specialize,
            code.co_names,
            {**(attr_cache or {}), **method_form_values},
        )
        # super().method / super().__init__ resolved to the pinned method (docs/54)
        super_attrs, super_keep = _plan_super_attrs(decoded, specialize, code)
        keepalive += super_keep
        # ... and the `super().__init__()` that reaches object.__init__: no call at all (docs/55)
        builtin_calls.update(_plan_object_inits(
            decoded,
            super_attrs,
            (
                set(inline_plans or {}) |
                set(record_ctors) |
                set(builtin_calls) |
                set(known_calls) |
                set(ctor_splices) |
                set(c_calls)
            ),
        ))
        global_keys += [
            inline_global_key(sub, i)
            for p in ctor_splices.values()
            for sub in p.tree()
            for i in sub.callee.instrs
            if i.opinfo.name == 'LOAD_GLOBAL'
        ]
        global_keys += [
            record_ctor_key(off)
            for off, c in record_ctors.items()
            if c.kind == 'tuple'
        ]
        global_keys += [
            inline_global_key(sub, i)
            for p in [*(inline_plans or {}).values(), *property_plans.values()]  # (a getter's body too, docs/53)
            for sub in p.tree()
            for i in sub.callee.instrs
            if i.opinfo.name == 'LOAD_GLOBAL'
        ]
        if global_keys:
            # (the runtime's own memory when it can watch globals, docs/55: its watcher writes the cells)
            watchable = _rt.global_watch_available()
            global_cells = GlobalCacheCells(
                global_keys,
                alloc=_rt.global_cells_alloc if watchable else None,
                release=_rt.global_cells_release if watchable else None,
            )
        # the dicts this code runs with, when the runtime found exactly one pair (docs/55): compiled for them - an
        # entry check - its global cells are read by their watched word. Not once the entry check itself has stormed
        # (a code object that does run under other dicts): its offset is then despecialized.
        if (
                global_dicts_hint is not None and
                global_cells is not None and
                global_cells.watchable and
                decoded.instrs and
                decoded.instrs[0].offset not in (despecialize or ())
        ):
            watch_dicts = global_dicts_hint
        # each LOAD_GLOBAL whose name the runtime found in the function's globals or its builtins (docs/54): the form
        # - CPython's LOAD_GLOBAL_MODULE / _BUILTIN split - whose hit path alone this tier's code carries
        if global_forms_hint and global_cells is not None:
            global_forms.update({off: f for off, f in global_forms_hint.items() if off in global_cells.offsets})

        # register mode + a specialization plan is the opto tier: try to keep a hot loop's always-int locals unboxed
        # across the back-edge (fail-closed - None for any loop shape the analysis does not positively recognize).
        # Runs AFTER inline planning: a region may contain a method-cache'd LOAD_ATTR + a *pure* inlined CALL.
        if registers:
            loop_carry = analyze_loop_carry(
                decoded,
                spec,
                arg_count=code.co_argcount,
                method_cache=method_cache,
                inline_plans=inline_plans,
                poly_method_cache=poly_method_cache,
                attr_cache=attr_cache,
                class_values=class_values,
                class_attrs=class_attrs,
                property_plans=property_plans,
                global_cells=global_cells.offsets if global_cells is not None else None,
            )
            # the float locals kept as deferred doubles (docs/48), the int locals as compact machine ints (docs/58) -
            # those the loop does not carry
            float_locals = analyze_float_locals(
                decoded,
                spec,
                co_flags=code.co_flags,
                nlocals=code.co_nlocals,
                cell_slots={i for i, n in enumerate(code.co_varnames) if n in code.co_cellvars},
                consts=code.co_consts,
                exclude=loop_carry.carried if loop_carry is not None else (),
                small_ints=small_int_range(),
            )

    if plans_out is not None:
        # (every call of one known function, here: the calls this tier would splice are calls to that engine unless
        # it splices them itself)
        if specialize is not None:
            known_calls, every_known_keep = _plan_known_calls(decoded, call_callees, set())
            keepalive = [*(keepalive or ()), *every_known_keep]
        plans_out.append(SitePlans(
            method_cache=dict(method_cache or {}),
            poly_method_cache=dict(poly_method_cache or {}),
            fused=frozenset(fused_nulls) | frozenset(fused_nulls.values()),
            fused_nulls=dict(fused_nulls),
            attr_cache={**(attr_cache or {}), **method_form_values},
            class_values=dict(class_values or {}),
            class_attrs=dict(class_attrs or {}),
            store_cache=dict(store_cache or {}),
            specialized=dict(spec or {}),
            known_calls=known_calls,
            calls=dict(
                inline_plans=inline_plans,
                property_plans=property_plans,
                property_calls=property_calls,
                record_ctors=record_ctors,
                builtin_calls=builtin_calls,
                dunder_calls=dunder_calls,
                ctor_splices=ctor_splices,
                c_calls=c_calls,
                super_attrs=super_attrs,
            ),
            global_cells=global_cells,
            global_forms=dict(global_forms or {}),
            watch_dicts=watch_dicts,
            keepalive=list(keepalive or ()),
        ))
        raise PlansTaken

    # SymbolTable resolves the _rt shims from the helper table and plain CPython exports (PyObject_Format, the
    # _PyEval_BinaryOps table, ...) directly via ctypes.pythonapi - the generated code calls CPython guts by address.
    helpers = SymbolTable(_rt.get_helper_addrs())
    ir = lower(
        decoded,
        nlocalsplus=ci.nlocalsplus,
        helpers=helpers,
        name=sym_name(code, 'opt' if specialize is not None else 'base'),
        notes=bytecode_notes(code) if comments else None,
        header=(
            f'paal {"opt" if specialize is not None else "base"} {code.co_qualname}  '
            f'{code.co_filename}:{code.co_firstlineno}  ({tgt.arch})'
        ) if comments else None,
        feedback=fb,
        registers=registers,
        specialize=spec,
        const_rhs=const_rhs,
        method_cache=method_cache,
        deopt_at=deopt_at,
        loop_carry=loop_carry,
        float_locals=float_locals,
        inline_plans=inline_plans,
        attr_cache={**(attr_cache or {}), **method_form_values} or attr_cache,  # (both forms' instance values)
        class_values=class_values,
        class_attrs=class_attrs,
        property_plans=property_plans,
        property_calls=property_calls,
        watch_dicts=watch_dicts,
        fused_nulls=frozenset(fused_nulls.values()),
        consts=code.co_consts,
        global_cells=global_cells,
        global_forms=global_forms or None,
        record_ctors=record_ctors,
        builtin_calls=builtin_calls,
        store_cache=store_cache,
        poly_method_cache=poly_method_cache,
        direct_calls=specialize is not None,
        names=code.co_names,
        known_calls=known_calls,
        dunder_calls=dunder_calls,
        count_generic_ops=count_generic_ops,
        ctor_splices=ctor_splices,
        c_calls=c_calls,
        exc_elisions=exc_elisions,
        super_attrs=super_attrs,
    )

    # the runtime-op passes (tag knowledge, dead frame-state stores), then expand every op inline -> renderable MIR.
    # Inline refcount fast paths are the optimizing tier's (a specialization plan); the baseline compiles them as calls.
    # None = the tier default: when specializing, inline - throughout, or by INLINE_REFCOUNTS_SMALL's policy (docs/56).
    policy: bool | ta.Literal['loops']
    if inline_refcounts is not None:
        policy = inline_refcounts
    elif specialize is None:
        policy = False
    else:
        small = INLINE_REFCOUNTS_SMALL
        policy = True if small is None or len(decoded.instrs) <= small else 'loops'
    deferred: frozenset[int] = ir.meta.get('deferred_locals', frozenset())
    mir = legalize(ir, helpers, inline_refcounts=policy)
    if comments:
        mir.meta['symbols'] = {addr: name for name, addr in helpers.items()}  # every address the code calls, named

    return Codegen(
        decoded=decoded,
        mir=mir,
        code=assemble(mir, tgt.arch),
        inline_refcounts=policy,
        feedback=fb,
        specialized=spec,
        method_cache=method_cache,
        poly_method_cache=poly_method_cache or None,
        method_keepalive=keepalive,
        inlined=tuple(sorted(inline_plans)) if inline_plans else (),
        inline_specialized=(  # noqa
            {
                off: dict(p.spec)
                for off, p in inline_plans.items()
                if p.spec
            } or None if inline_plans else None
        ),
        inline_slotted=(  # noqa
            {
                off: dict(p.slot_attrs)
                for off, p in inline_plans.items()
                if p.slot_attrs
            } or None if inline_plans else None
        ),
        inline_pending=inline_pending,
        unresolved_callees=unresolved_callees,
        cold_paths=allow_cold,
        inline_nested=(  # noqa
            {
                off: sum(1 for _ in p.tree()) - 1 - (p.alt is not None)
                for off, p in inline_plans.items()
                if p.nested or (p.alt is not None and p.alt.nested)
            } or None if inline_plans else None
        ),
        record_ctors={off: c.kind for off, c in record_ctors.items()} or None,
        builtin_calls={off: bc.kind for off, bc in builtin_calls.items()} or None,
        known_calls=tuple(sorted(known_calls)) or None,
        dunder_calls=tuple(sorted(dunder_calls)) or None,
        ctor_splices=tuple(sorted(ctor_splices)) or None,
        c_calls={off: p.kind for off, p in sorted(c_calls.items())} or None,
        exc_elisions={off: e.kind for off, e in sorted(exc_elisions.items())} or None,
        super_attrs=tuple(sorted(super_attrs)) or None,
        loop_carried=tuple(sorted(loop_carry.carried)) if loop_carry is not None else (),
        # (those the lowering holds somewhere: a candidate every store of which is boxed where it is made is not one)
        float_locals=tuple(sorted(float_locals.floats & deferred)) if float_locals is not None else (),
        int_locals=tuple(sorted(float_locals.ints & deferred)) if float_locals is not None else (),
        attr_cache=attr_cache or None,
        class_value_cache=class_values or None,
        class_attr_cache=class_attrs or None,
        fused_nulls=tuple(sorted(fused_nulls)) or None,
        properties=tuple(sorted(property_plans)) or None,
        inline_refused=inline_refused or None,
        property_calls=tuple(sorted(property_calls)) or None,
        method_form_values=tuple(sorted(method_form_values)) or None,
        store_cache=store_cache or None,
        global_cache=global_cells,
        global_forms=dict(global_forms) or None,
        global_watch=watch_dicts is not None,
    )
