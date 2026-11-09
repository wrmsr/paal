"""
Speculative method-inlining analysis (docs/29).

Recognizes a method-cache'd LOAD_ATTR immediately followed by CALL whose cached callee is an *inlinable leaf* - a
single-block, side-effect-free, read-only-arg method that fits in the caller's frame - and produces an InlinePlan the
lowering uses to splice the callee's body into the caller's trace (guarded on the callable identity; a miss is the
normal call). Fail-closed: anything not positively recognized yields no plan (the call is left as a real call).

The callee must be side-effect-free until any possible deopt, because the inlined body is *speculative*: on any guard
miss or error it throws away the partial work and re-runs the whole call in the interpreter (deopt-to-ceval at the CALL
offset). Re-running is only sound if nothing observable happened yet - so the body is limited to reads (LOAD_*, an
attribute LOAD_ATTR) and pure arithmetic, ending in RETURN_VALUE. No stores, subscripts, calls, or control flow.
"""
import dataclasses as dc
import types

from .. import _rt
from .caches import AttrCacheEntry
from .caches import MethodCacheEntry
from .frontend import DecodedCode
from .frontend import DecodedInstr
from .frontend import UnsupportedError
from .frontend import decode


##


# CO_* flags that make a callee ineligible: */** args, generator/coroutine/async-generator bodies.
_CO_VARARGS = 0x04
_CO_VARKEYWORDS = 0x08
_CO_GENERATOR = 0x20
_CO_COROUTINE = 0x80
_CO_ASYNC_GENERATOR = 0x200
_CO_BAD_FLAGS = _CO_VARARGS | _CO_VARKEYWORDS | _CO_GENERATOR | _CO_COROUTINE | _CO_ASYNC_GENERATOR

# The only ops allowed in an inlinable body: reads + pure numeric ops + return. Every one is side-effect-free (so the
# speculative re-run is sound) and either cannot touch the frame's code object or does so only via a baked address
# (LOAD_ATTR's name). No STORE_* (read-only args, no attribute writes), no CALL, no jumps.
_INLINE_OPS: frozenset[str] = frozenset({
    'LOAD_FAST',
    'LOAD_FAST_BORROW',
    'LOAD_FAST_LOAD_FAST',
    'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'LOAD_SMALL_INT',  # oparg is the value; LOAD_CONST is excluded (it would read the *caller's* co_consts, not ours)
    'LOAD_ATTR',
    'BINARY_OP',
    'COMPARE_OP',
    'UNARY_NEGATIVE',
    'UNARY_INVERT',
    'UNARY_NOT',
    'TO_BOOL',
    'COPY',
    'SWAP',
    'POP_TOP',
    'RETURN_VALUE',
})


@dc.dataclass(frozen=True)
class InlinePlan:
    # guard: the callable at the CALL must be exactly this function object
    func_addr: int

    # the callee's decoded (single) block
    callee: DecodedCode
    # for co_names/co_consts + keepalive
    callee_code: types.CodeType
    # caller operand depth below the call window (unused now; kept for diagnostics)
    base_depth: int
    # CALL input window width (2 + oparg): callable, self_or_null, args...
    n_in: int
    # callee co_argcount (self + positional args) = the values bound to LOAD_FAST
    argcount: int
    # callee locals span (== co_argcount here: no cells/frees, no extra locals)
    callee_nlocalsplus: int
    # callee_nlocalsplus + co_stacksize: the scratch frame the callee runs in
    callee_framesize: int
    # {callee LOAD_ATTR offset -> id(co_names[oparg>>1])}, baked for the getattr shim
    name_addrs: dict[int, int]

    # {callee LOAD_ATTR offset -> instance byte offset}: attrs read off the guarded receiver that resolve to plain
    # __slots__ members on its (version-guarded) type - lowered as one baked-offset load instead of a getattr (docs/33).
    # Attrs not here keep the getattr shim.
    slot_attrs: dict[int, int] | None = None

    # {callee LOAD_ATTR offset -> (type version, value byte offset, valid byte offset)}: attrs read off the guarded
    # receiver of an ordinary (managed-dict) class that resolve to its inline values - CPython's
    # LOAD_ATTR_INSTANCE_VALUE inside the spliced body (docs/39). Attrs in neither map keep the getattr shim.
    value_attrs: dict[int, AttrCacheEntry] | None = None

    # a specialization plan for the spliced body, in the CALLEE's offset space, derived from the callee's own recorded
    # feedback (the callee, being called hot, has its own baseline-compiled feedback). None -> the body lowers generic.
    spec: dict[int, str] | None = None

    const_rhs: dict[int, int] | None = None

    # True when the body's hit path provably runs no ordinary Python (every attr slot-lowered, every arithmetic op
    # specialized, every other op mechanically pure) - the condition for carrying loop locals across this call
    # (docs/33). Computed after body specialization.
    pure: bool = False

    # True when the callee had no recorded feedback at compile time - the body could specialize (and the plan turn pure)
    # on a later recompile once the callee has run hot. Drives the runtime's bounded re-tier (docs/33).
    pending: bool = False


# Body ops that are mechanically pure (no ordinary Python on their hit path). LOAD_ATTR is pure only when
# slot-lowered, BINARY_OP/COMPARE_OP only when specialized (their misses deopt, never raise in-JIT) - both checked
# per-instruction in `plan_is_pure`. UNARY_* / TO_BOOL lower as generic leaves (dunders - arbitrary Python), so a
# body containing them is not pure.
_PURE_OPS: frozenset[str] = frozenset({
    'LOAD_FAST', 'LOAD_FAST_BORROW',
    'LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW',
    'LOAD_SMALL_INT',
    'COPY', 'SWAP', 'POP_TOP',
    'RETURN_VALUE',
})


def plan_is_pure(plan: InlinePlan) -> bool:
    for instr in plan.callee.blocks[0].instrs:
        name = instr.opinfo.name
        if name == 'LOAD_ATTR':
            # a slot or inline-value read runs no Python on its hit path (a miss is an inline deopt)
            if not ((plan.slot_attrs and instr.offset in plan.slot_attrs) or
                    (plan.value_attrs and instr.offset in plan.value_attrs)):
                return False
        elif name in ('BINARY_OP', 'COMPARE_OP'):
            if not (plan.spec and instr.offset in plan.spec):
                return False
        elif name not in _PURE_OPS:
            return False
    return True


def _inlinable_callee(code: types.CodeType) -> DecodedCode | None:
    # A single-block, side-effect-free, read-only-arg, no-cell/free leaf ending in RETURN_VALUE. Returns its decoded
    # form, or None (refuse). Decoding may itself refuse (an unsupported op) -> None.
    if code.co_flags & _CO_BAD_FLAGS or code.co_kwonlyargcount:
        return None
    if code.co_cellvars or code.co_freevars:
        return None
    if code.co_nlocals != code.co_argcount:  # a local var beyond the args -> would need a real callee local slot
        return None
    try:
        decoded = decode(code, refuse_instrumented=False)
    except UnsupportedError:
        return None
    if len(decoded.blocks) != 1:
        return None
    block = decoded.blocks[0]
    if block.instrs[-1].opinfo.name != 'RETURN_VALUE':
        return None
    for instr in block.instrs:
        if instr.opinfo.name not in _INLINE_OPS:
            return None
        if instr.opinfo.name == 'LOAD_ATTR' and (instr.oparg & 1):  # method form pushes a 2nd value - out of scope here
            return None
    return decoded


def _self_attr_offsets(callee: DecodedCode) -> list[DecodedInstr]:
    # The body's LOAD_ATTRs whose owner is provably LOAD_FAST 0's value (self): a stack simulation over the one block.
    out: list[DecodedInstr] = []
    is_self: list[bool] = []  # parallel operand stack: is this entry LOAD_FAST 0's value?

    for instr in callee.blocks[0].instrs:
        name = instr.opinfo.name

        if name in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
            is_self.append(instr.oparg == 0)

        elif name in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
            is_self.append((instr.oparg >> 4) == 0)
            is_self.append((instr.oparg & 0xF) == 0)

        elif name == 'COPY':
            is_self.append(is_self[-instr.oparg])

        elif name == 'SWAP':
            is_self[-1], is_self[-instr.oparg] = is_self[-instr.oparg], is_self[-1]

        elif name == 'LOAD_ATTR':
            owner_is_self = is_self.pop()
            is_self.append(False)
            if owner_is_self:
                out.append(instr)

        else:  # everything else in _INLINE_OPS produces non-self values; walk its stack effect generically
            oi = instr.opinfo
            del is_self[len(is_self) - oi.pops(instr.oparg):]
            is_self.extend([False] * oi.pushes(instr.oparg))

    return out


def _resolve_value_attrs(
        callee: DecodedCode,
        callee_code: types.CodeType,
        recv_type: type,
) -> dict[int, AttrCacheEntry]:
    # {LOAD_ATTR offset -> (version, value offset, valid offset)} for each body attr read off self that an ordinary
    # class keeps in its instances' inline values (docs/39): _rt plans it exactly as for a caller's own attribute cache.
    out: dict[int, AttrCacheEntry] = {}
    for instr in _self_attr_offsets(callee):
        if instr.oparg & 1:
            continue
        planned = _rt.plan_instance_attr(recv_type, callee_code.co_names[instr.oparg >> 1])
        if planned is not None:
            out[instr.offset] = AttrCacheEntry(*planned)
    return out


def _resolve_slot_attrs(callee: DecodedCode, callee_code: types.CodeType, recv_type: type) -> dict[int, int]:
    # {LOAD_ATTR offset -> instance byte offset} for each body attr that is (a) read off the guarded receiver - a stack
    # simulation over the single block proves the owner is LOAD_FAST 0's value - and (b) a plain writable __slots__
    # member on recv_type's MRO, so the runtime read is one load at a baked offset (docs/33). Soundness: the inline hit
    # path implies the method cache's type-identity + tp_version_tag guards passed, the type is dict-less with the
    # generic __getattribute__ (the cache resolver's conditions), and assigning over the class attr bumps the version -
    # so the MRO resolution here matches every runtime getattr the baked offset replaces. Fail-closed: an unresolvable
    # attr (property, class attr, non-self owner, exotic member) is just not slotted.
    out: dict[int, int] = {}
    is_self: list[bool] = []  # parallel operand stack: is this entry LOAD_FAST 0's value?

    for instr in callee.blocks[0].instrs:
        name = instr.opinfo.name

        if name in ('LOAD_FAST', 'LOAD_FAST_BORROW'):
            is_self.append(instr.oparg == 0)

        elif name in ('LOAD_FAST_LOAD_FAST', 'LOAD_FAST_BORROW_LOAD_FAST_BORROW'):
            is_self.append((instr.oparg >> 4) == 0)
            is_self.append((instr.oparg & 0xF) == 0)

        elif name == 'COPY':
            is_self.append(is_self[-instr.oparg])

        elif name == 'SWAP':
            is_self[-1], is_self[-instr.oparg] = is_self[-instr.oparg], is_self[-1]

        elif name == 'LOAD_ATTR':
            owner_is_self = is_self.pop()
            is_self.append(False)
            if not owner_is_self:
                continue

            member = None
            for klass in recv_type.__mro__:
                if (attr_name := callee_code.co_names[instr.oparg >> 1]) in klass.__dict__:
                    member = klass.__dict__[attr_name]
                    break

            if not isinstance(member, types.MemberDescriptorType):
                continue

            try:
                out[instr.offset] = _rt.get_member_offset(member)
            except (TypeError, ValueError):  # an exotic member (readonly, non-object) - keep the getattr shim
                continue

        else:  # everything else in _INLINE_OPS produces non-self values; walk its stack effect generically
            oi = instr.opinfo
            del is_self[len(is_self) - oi.pops(instr.oparg):]
            is_self.extend([False] * oi.pushes(instr.oparg))

    return out


def analyze_inline(
        decoded: DecodedCode,
        method_cache: dict[int, MethodCacheEntry] | None,
        func_of_addr: dict[int, types.CodeType],
        type_of_addr: dict[int, type] | None = None,
) -> tuple[dict[int, InlinePlan], list[object]]:
    """
    {CALL offset -> InlinePlan} for each method-cache'd LOAD_ATTR directly followed by an inlinable CALL, plus the
    objects to keep alive (the callee code objects, whose names/consts get baked). Fail-closed throughout.
    """

    if not method_cache:
        return {}, []

    plans: dict[int, InlinePlan] = {}
    keepalive: list[object] = []

    for block in decoded.blocks:
        instrs = block.instrs

        for k, la in enumerate(instrs):
            if la.opinfo.name != 'LOAD_ATTR' or la.offset not in method_cache:
                continue

            if k + 1 >= len(instrs) or instrs[k + 1].opinfo.name != 'CALL':
                continue  # the cache only helps an inline when the method load directly feeds a CALL

            call = instrs[k + 1]
            entry = method_cache[la.offset]
            type_addr, func_addr = entry.type_addr, entry.func_addr

            callee_code = func_of_addr.get(func_addr)
            if callee_code is None:
                continue

            # the call must pass exactly the callee's positional args: self + CALL oparg == co_argcount, no kwnames.
            if callee_code.co_argcount != 1 + call.oparg:
                continue

            callee = _inlinable_callee(callee_code)
            if callee is None:
                continue

            n_in = 2 + call.oparg  # callable, self_or_null, args

            # the callee's attribute names, baked from ITS co_names (the running frame's co_names is the caller's).
            name_addrs = {
                ci.offset: id(callee_code.co_names[ci.oparg >> 1])
                for ci in callee.blocks[0].instrs
                if ci.opinfo.name == 'LOAD_ATTR'
            }

            recv_type = (type_of_addr or {}).get(type_addr)

            slot_attrs = _resolve_slot_attrs(callee, callee_code, recv_type) if recv_type is not None else {}
            value_attrs = _resolve_value_attrs(callee, callee_code, recv_type) if recv_type is not None else {}

            plans[call.offset] = InlinePlan(
                func_addr=func_addr,
                callee=callee,
                callee_code=callee_code,
                base_depth=call.stack_depth - n_in,
                n_in=n_in,
                argcount=callee_code.co_argcount,
                callee_nlocalsplus=callee_code.co_nlocals,  # no cells/frees (checked), so nlocalsplus == nlocals
                callee_framesize=callee_code.co_nlocals + callee_code.co_stacksize,
                name_addrs=name_addrs,
                slot_attrs=slot_attrs or None,
                value_attrs=value_attrs or None,
            )

            keepalive.append(callee_code)

    return plans, keepalive


def _instr_at(decoded: DecodedCode, offset: int) -> DecodedInstr | None:  # small helper for tests/diagnostics
    return next((
        i
        for b in decoded.blocks
        for i in b.instrs
        if i.offset == offset
    ), None)
