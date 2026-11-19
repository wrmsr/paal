"""
Call sites planned from recorded callees: one known function, a builtin, a C callable, an instance called
through its `__call__`.

Planned from what the first tier recorded (paal.feedback), for any engine: each plan says what a guarded fast path
at one instruction may assume, and nothing about how an engine lowers it.
"""
import builtins
import itertools
import types
import typing as ta
import weakref

from .. import _rt
from ..bytecode.decoding import DecodedCode
from ..bytecode.decoding import DecodedInstr
from ..cpy.conventions import C_CALL_MAX_ARGS
from ..feedback import CALLEE_OPS
from ..feedback import FeedbackBuffer
from ..feedback import TypeFeedback
from .caches import BuiltinCall
from .caches import CCall
from .caches import KnownCall
from .caches import MethodCacheEntry
from .caches import SuperAttrEntry


##


class ResolvedCallee(ta.NamedTuple):
    """A CALL site's recorded callee: a function's code, called plainly or as a bound method (docs/50)."""

    code: types.CodeType
    bound: bool


def unresolved_callee_sites(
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


def plan_call_callees(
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


def plan_known_calls(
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


def plan_builtin_calls(decoded: DecodedCode, fb: FeedbackBuffer) -> tuple[dict[int, BuiltinCall], list[object]]:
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


def plan_object_inits(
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


# (a direct C call's argument vector lives in a per-function scratch - docs/54 - of C_CALL_MAX_ARGS words)


def plan_c_calls(decoded: DecodedCode, fb: FeedbackBuffer, skip: ta.Container[int]) -> dict[int, CCall]:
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
            if instr.opinfo.name != 'CALL' or instr.offset in skip or instr.oparg > C_CALL_MAX_ARGS:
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


def plan_dunder_calls(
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
