"""
The baseline codegen pipeline as one debuggable call: a code object -> decode -> recipe lowering -> MIR -> native
machine-code bytes, WITHOUT installing or swapping anything in. Useful for stepping through the whole compiler in a
debugger - pass refuse_instrumented=False so the front-end's fail-closed instrumentation check does not trip under the
debugger's own trace function. BaselineCompiler.compile() builds on this, adding the executable CodeMemory + metadata.
"""
import dataclasses as dc
import types
import typing as ta
import weakref

from .. import _rt
from .. import diag
from ..bytecode.consumers import consuming_call_across
from ..bytecode.decoding import DecodedCode
from ..bytecode.decoding import UnsupportedError
from ..bytecode.decoding import decode
from ..bytecode.naming import bytecode_notes
from ..bytecode.naming import sym_name
from ..codeinfo import CodeInfo
from ..compiler import CompiledCode
from ..cpy.pipeline import legalize
from ..feedback import CALLEE_OPS
from ..feedback import INSTRUMENTED_OPS
from ..feedback import FeedbackBuffer
from ..feedback import SiteSlots
from ..mir import Function
from ..mir.backend import assemble
from ..mir.backend import comments_enabled
from ..opinfo import eval_size
from ..opinfo import slot_size_expr
from ..sites.attributes import plan_attr_cache
from ..sites.attributes import plan_method_cache
from ..sites.attributes import plan_method_form_values
from ..sites.attributes import plan_module_attrs
from ..sites.attributes import plan_property_calls
from ..sites.attributes import plan_store_cache
from ..sites.attributes import plan_super_attrs
from ..sites.attributes import resolve_method
from ..sites.caches import AttrCacheEntry
from ..sites.caches import BuiltinCall
from ..sites.caches import CCall
from ..sites.caches import ClassAttrEntry
from ..sites.caches import ClassValueEntry
from ..sites.caches import ExcElision
from ..sites.caches import GlobalCacheCells
from ..sites.caches import KnownCall
from ..sites.caches import MethodCacheEntry
from ..sites.caches import PropertyCall
from ..sites.caches import RecordCtor
from ..sites.caches import StoreAttrEntry
from ..sites.caches import SuperAttrEntry
from ..sites.caches import module_attr_key
from ..sites.caches import record_ctor_key
from ..sites.calls import plan_builtin_calls
from ..sites.calls import plan_c_calls
from ..sites.calls import plan_call_callees
from ..sites.calls import plan_dunder_calls
from ..sites.calls import plan_known_calls
from ..sites.calls import plan_object_inits
from ..sites.calls import unresolved_callee_sites
from ..sites.handlers import plan_exc_elisions
from ..sites.operators import plan_specialization
from ..sites.records import plan_record_ctors
from ..symbols import SymbolTable
from ..targets import Target
from ..targets import get_native_target
from ..utils.dataclasses import replace
from .floatlocals import FloatLocalsPlan
from .floatlocals import analyze_float_locals
from .floatlocals import small_int_range
from .inline import InlinePlan
from .inline import analyze_inline
from .inline import cold_bet_is_backed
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

    spec, const_rhs = plan_specialization(plan.callee, fb)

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
        planned_builtins, builtin_pins = plan_builtin_calls(plan.callee, fb)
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
            resolved = resolve_method(recv_type, name, layout['version_offset'], layout['managed_dict_flag'])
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
        callees = plan_call_callees(fb, resolve_code)
        if unresolved is not None:
            # the body's own callees not compiled yet (docs/50): the caller recompiles when one of them lands too
            unresolved += unresolved_callee_sites(fb, resolve_code)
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
        spec, const_rhs = plan_specialization(decoded, specialize)
        if despecialize:
            # the sites a deopt storm named (docs/53): generic again, whatever the feedback says
            spec = {off: v for off, v in spec.items() if off not in despecialize}
            const_rhs = {off: v for off, v in const_rhs.items() if off not in despecialize}
        (
            method_cache,
            keepalive,
            poly_method_cache,
            fused_nulls,
        ) = plan_method_cache(decoded, specialize, code.co_names)
        (
            attr_cache,
            attr_keep,
            class_values,
            class_attrs,
        ) = plan_attr_cache(decoded, specialize, code.co_names)
        store_cache, store_keep = plan_store_cache(decoded, specialize, code.co_names)
        keepalive = keepalive + attr_keep + store_keep
        # ... and the instance values read in the method form: a callable held in an attribute, called (docs/55)
        method_form_values, mfv_keep = plan_method_form_values(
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

        call_callees = plan_call_callees(specialize, resolve_code)
        # A CALL site settled on one callee the runtime cannot vouch for yet - not compiled, so unresolvable - is the
        # could-improve-later situation (docs/50): with tier-ups served first, a caller's optimizing compile usually
        # comes before its callees' first ones. The runtime recompiles this code when such a callee compiles.
        unresolved_callees = unresolved_callee_sites(specialize, resolve_code)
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
        property_calls, pcall_keep = plan_property_calls(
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
        global_keys += [module_attr_key(off) for off in plan_module_attrs(decoded, specialize)]
        # each CALL that constructed one NamedTuple class: built directly (docs/45), its namespace checked by a cell
        record_ctors, ctor_keep = plan_record_ctors(decoded, specialize)
        keepalive = (keepalive or []) + ctor_keep
        # each CALL of a known builtin: isinstance and len as CPython specializes them (docs/50)
        builtin_calls, builtin_keep = plan_builtin_calls(decoded, specialize)
        keepalive += builtin_keep
        # each remaining CALL of one known plain function taking exactly its arguments: a frame push into the code
        # the plan pins, no dispatch and no code-state lookup (docs/54)
        known_calls, known_keep = plan_known_calls(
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
        dunder_calls, dunder_keep = plan_dunder_calls(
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
        c_calls = plan_c_calls(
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
        exc_elisions = plan_exc_elisions(
            decoded,
            specialize,
            code.co_names,
            {**(attr_cache or {}), **method_form_values},
        )
        # super().method / super().__init__ resolved to the pinned method (docs/54)
        super_attrs, super_keep = plan_super_attrs(decoded, specialize, code)
        keepalive += super_keep
        # ... and the `super().__init__()` that reaches object.__init__: no call at all (docs/55)
        builtin_calls.update(plan_object_inits(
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
            known_calls, every_known_keep = plan_known_calls(decoded, call_callees, set())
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
