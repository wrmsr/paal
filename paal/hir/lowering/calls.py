"""
The rules of calls that are instructions of the graph: a builtin whose answer the code can find itself, and the
calls that are calls - made with the frame in order and the window in its slots, as the runtime's helpers and the
interpreter find them.
"""
import array
import ctypes as ct
import functools

from ... import _rt
from ...cpy.layout import object_layout
from ...llpy import emit_inline
from ...llpy.lib.mappings import lru_cache_hit_inline as _ll_lru_cache_hit_inline
from ...llpy.lib.typechecks import _CACHE_HASH_MUL as _PLAIN_CLASS_HASH_MUL
from ...llpy.lib.typechecks import INST_NO_ADDR as _INST_NO_ADDR
from ...llpy.lib.typechecks import INST_SHIFT as _INST_SHIFT
from ...llpy.lib.typechecks import INST_YES_ADDR as _INST_YES_ADDR
from ...llpy.lib.typechecks import PLAIN_CLASS_CACHE_ADDR as _PLAIN_CLASS_CACHE_ADDR
from ...llpy.lib.typechecks import PLAIN_CLASS_SHIFT as _PLAIN_CLASS_SHIFT
from ...llpy.types import MTYPES as _LL_MTYPES
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import BoxBool
from ..ir.ops import BoxInt
from ..ir.ops import Call
from ..ir.ops import CallBound
from ..ir.ops import CallBuiltin
from ..ir.ops import CallC
from ..ir.ops import CallEx
from ..ir.ops import CallGetter
from ..ir.ops import CallKnown
from ..ir.ops import CallLruCache
from ..ir.ops import CallMapCtor
from ..ir.ops import CallRecord
from ..ir.ops import CheckBreaker
from ..ir.ops import Const
from ..ir.ops import IsInstance
from ..ir.ops import IsInstanceKnown
from ..ir.ops import IsSubclass
from ..ir.ops import IsSubclassKnown
from ..ir.ops import LoadLocal
from ..ir.ops import MaterializeLocal
from ..ir.ops import Null
from ..ir.ops import ResolveMethod
from ..ir.ops import TypeOf
from ..ir.ops import VirtualBoundMethod
from ..ir.ops import VirtualEmptyDict
from ..ir.ops import VirtualRecord
from ..ir.ops import VirtualTuple
from ..ir.ops import WeakrefGet
from ..ir.ops import WeakrefNew
from ..ir.reps import Rep
from ..ir.states import FrameState
from ..ir.values import Value
from .entries import CALL_BOUND
from .entries import CALL_FOUND
from .entries import CALL_KNOWN
from .entries import CALL_VEC
from .entries import layout as entry_layout
from .frameless import FRAMELESS_DEOPT
from .frameless import FRAMELESS_MAX_ARGS
from .frameless import FRAMELESS_RESUME
from .frameless import UNBOXED_INT_DEOPT
from .frameless import UNBOXED_INT_OK_MIN
from .frameless import UNBOXED_RET_OBJ
from .frameless import is_s59_int
from .frameless import unpack_unboxed_sig
from .rules import Emitter
from .rules import lowers


##


_OBJ = object_layout()
_LONG = _rt.get_long_layout()
_LL = _rt.get_ll_layout()
_GUARD_TYPE_ADDRS: dict[type, int] = {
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
}
_TYPE = _rt.get_type_layout()
_partial_inited = False


def _ensure_partial_setup() -> None:
    global _partial_inited
    if not _partial_inited:
        _rt.partial_setup(functools.partial)
        _partial_inited = True


@lowers(TypeOf)
def _type_of(e: Emitter, op: TypeOf) -> MirValue | None:
    b = e.b
    return b.sr_new(b.load(b.add(e.obj(op.args[0]), _TYPE['ob_type_offset']), ty=Ty.L))


# A site's cached answers (ops.IsInstance.cached): 4 words - [no0, no1, yes0, yes1] - and what each holds while empty.
_NO_VERSION = 1 << 40


def _is_leaf_exact_type(c: type) -> bool:
    """True when `c` cannot have subclasses (non-basetype) or is a heap type with `tp_subclasses == NULL`."""

    flags = c.__flags__
    if not (flags & _TYPE['basetype_flag']):
        return True
    if not (flags & _TYPE['heaptype_flag']):
        return False
    return ct.c_void_p.from_address(id(c) + _TYPE['subclasses_offset']).value in (None, 0)


def _remembered(
        e: Emitter,
        obj: MirValue,
        cls_val: Value,
        cached: bool,
        abc_cached: bool,
        exact_types: tuple[type, ...],
        done: str,
) -> MirValue:
    """
    isinstance's answer where it is to be had without running anything, in two steps:
    - For `abc_cached`: single-word atomic packed `(abc_counter << 32) | tp_version_tag` against 3 site words
      `[yes0, no0, no1]`, falling back to `paal_isinstance_abc_site`.
    - For `cached` with exact plain types (`<= 6` types): direct `ob_type == id(C_i)` pointer checks for YES (zero
      `tp_version_tag` load or cache thrashing across e.g. `SCALAR_TYPES`), plus 2-NO + 1-subclass-YES site words via
      `paal_isinstance_site4`.
    - For general `cached`: 4-word 2-NO + 2-YES LRU site cache via `paal_isinstance_site4`.
    - Otherwise: `ob_type == cls` then `paal_isinstance_remembered`.
    """

    b = e.b
    tp = b.load(b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)
    yes, asked = e.cont(), e.cont()

    if abc_cached and (counter_addr := _rt.abc_counter_addr()):
        words = e.site_words(3, 0)
        at = b.copy(words)
        tok = b.load(b.copy(counter_addr), ty=Ty.L, op='ldarl')
        tok_ok = e.cont()
        b.jnz(b.cmp('cultl', tok, 1 << 31, ty=Ty.W), tok_ok, asked)
        b.block(tok_ok)
        version = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
        key = b.or_(b.mul(tok, 1 << 32), version)
        chk_no0, chk_no1, no = e.cont(), e.cont(), e.cont()
        b.jnz(b.cmp('ceql', b.load(at, ty=Ty.L, atomic='relaxed'), key, ty=Ty.W), yes, chk_no0)
        b.block(chk_no0)
        b.jnz(b.cmp('ceql', b.load(b.add(at, 8), ty=Ty.L, atomic='relaxed'), key, ty=Ty.W), no, chk_no1)
        b.block(chk_no1)
        b.jnz(b.cmp('ceql', b.load(b.add(at, 16), ty=Ty.L, atomic='relaxed'), key, ty=Ty.W), no, asked)
        b.block(no)
        b.store(0, e.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(yes)
        b.store(1, e.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(asked)
        cls = e.obj(cls_val)
        return check.not_none(b.call(
            e.helper('ll_isinstance_abc_site'),
            [(Ty.L, obj), (Ty.L, cls), (Ty.L, at), (Ty.L, b.copy(counter_addr))],
            ty=Ty.W,
        ))

    if cached:
        if exact_types:
            for c in exact_types:
                nxt = e.cont()
                b.jnz(b.cmp('ceql', tp, id(c), ty=Ty.W), yes, nxt)
                b.block(nxt)

            if all(_is_leaf_exact_type(c) for c in exact_types):
                # Every target class is currently subclass-free (non-basetype or heap type with
                # `tp_subclasses == NULL`):
                # check that no heap target gained subclasses, then hit the process-wide direct-mapped plain-`__class__`
                # cache (`PLAIN_CLASS_CACHE_ADDR`). Eliminates 2-NO site-word thrashing across multi-class `if/elif
                # isinstance(...)` chains with zero site words and zero C calls in steady state.
                no = e.cont()
                asked_cold = e.cont(cold=True)
                for c in exact_types:
                    if c.__flags__ & _TYPE['basetype_flag']:
                        sub_ok = e.cont()
                        sub_p = b.load(b.add(b.copy(id(c)), _TYPE['subclasses_offset']), ty=Ty.L)
                        b.jnz(b.cmp('ceql', sub_p, 0, ty=Ty.W), sub_ok, asked_cold)
                        b.block(sub_ok)

                version = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
                ver_ok, ent_ok = e.cont(), e.cont()
                b.jnz(b.cmp('cnel', version, 0, ty=Ty.W), ver_ok, asked_cold)
                b.block(ver_ok)
                idx = b.shr(b.mul(tp, b.copy(_PLAIN_CLASS_HASH_MUL)), _PLAIN_CLASS_SHIFT)
                ent = b.add(b.copy(_PLAIN_CLASS_CACHE_ADDR), b.shl(idx, 4))
                b.jnz(b.cmp('ceql', b.load(ent, ty=Ty.L, atomic='relaxed'), tp, ty=Ty.W), ent_ok, asked_cold)
                b.block(ent_ok)
                b.jnz(
                    b.cmp('ceql', b.load_u32(b.add(ent, 8), atomic='relaxed'), version, ty=Ty.W),
                    no, asked_cold,
                )

                b.block(no)
                b.store(0, e.meet_w, ty=Ty.W)
                b.jmp(done)
                b.block(yes)
                b.store(1, e.meet_w, ty=Ty.W)
                b.jmp(done)
                b.block(asked_cold, cold=True)
                cls = e.obj(cls_val)
                return check.not_none(b.call(
                    e.helper('paal_isinstance_remembered'), [(Ty.L, obj), (Ty.L, cls)], ty=Ty.W))

            if len(exact_types) == 1 and type(exact_types[0]) is type:
                # Single non-leaf plain class (e.g. `isinstance(op, Op)` or `isinstance(inst, Inst)`):
                # probe the lock-free 1024-entry `(tp_ver << 32) | cls_ver` direct-mapped cache
                # (`INST_YES_ADDR` / `INST_NO_ADDR`). Zero site words, zero thrashing across 100+ subclasses.
                c0 = exact_types[0]
                no = e.cont()
                asked_cold = e.cont(cold=True)
                tv = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
                cv = b.load_u32(b.add(b.copy(id(c0)), _TYPE['version_offset']), atomic='relaxed')
                tv_ok, cv_ok, chk_no = e.cont(), e.cont(), e.cont()
                b.jnz(b.cmp('cnel', tv, 0, ty=Ty.W), tv_ok, asked_cold)
                b.block(tv_ok)
                b.jnz(b.cmp('cnel', cv, 0, ty=Ty.W), cv_ok, asked_cold)
                b.block(cv_ok)
                key = b.or_(b.shl(tv, 32), cv)
                off = b.shl(b.shr(b.mul(key, b.copy(_PLAIN_CLASS_HASH_MUL)), _INST_SHIFT), 3)
                b.jnz(
                    b.cmp('ceql', b.load(b.add(b.copy(_INST_YES_ADDR), off), ty=Ty.L, atomic='relaxed'), key, ty=Ty.W),
                    yes, chk_no,
                )
                b.block(chk_no)
                b.jnz(
                    b.cmp('ceql', b.load(b.add(b.copy(_INST_NO_ADDR), off), ty=Ty.L, atomic='relaxed'), key, ty=Ty.W),
                    no, asked_cold,
                )

                b.block(no)
                b.store(0, e.meet_w, ty=Ty.W)
                b.jmp(done)
                b.block(yes)
                b.store(1, e.meet_w, ty=Ty.W)
                b.jmp(done)
                b.block(asked_cold, cold=True)
                cls = e.obj(cls_val)
                return check.not_none(b.call(
                    e.helper('paal_isinstance_pair_cache'), [(Ty.L, obj), (Ty.L, cls)], ty=Ty.W))

            words = e.site_words(4, _NO_VERSION)
            version = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
            at = b.copy(words)
            chk_no1, chk_yes_sub, no = e.cont(), e.cont(), e.cont()
            b.jnz(b.cmp('ceql', b.load(at, ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), no, chk_no1)
            b.block(chk_no1)
            b.jnz(b.cmp('ceql', b.load(b.add(at, 8), ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), no, chk_yes_sub)
            b.block(chk_yes_sub)
            b.jnz(b.cmp('ceql', b.load(b.add(at, 16), ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), yes, asked)

        else:
            words = e.site_words(4, _NO_VERSION)
            version = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
            at = b.copy(words)
            chk_yes1, chk_no0, chk_no1, no = e.cont(), e.cont(), e.cont(), e.cont()
            b.jnz(b.cmp('ceql', b.load(b.add(at, 16), ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), yes, chk_yes1)
            b.block(chk_yes1)
            b.jnz(b.cmp('ceql', b.load(b.add(at, 24), ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), yes, chk_no0)
            b.block(chk_no0)
            b.jnz(b.cmp('ceql', b.load(at, ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), no, chk_no1)
            b.block(chk_no1)
            b.jnz(b.cmp('ceql', b.load(b.add(at, 8), ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), no, asked)

        b.block(no)
        b.store(0, e.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(yes)
        b.store(1, e.meet_w, ty=Ty.W)
        b.jmp(done)
        b.block(asked)
        cls = e.obj(cls_val)
        return check.not_none(b.call(
            e.helper('paal_isinstance_site4'), [(Ty.L, obj), (Ty.L, cls), (Ty.L, at)], ty=Ty.W))

    cls = e.obj(cls_val)
    b.jnz(b.cmp('ceql', tp, cls, ty=Ty.W), yes, asked)
    b.block(yes)
    b.store(1, e.meet_w, ty=Ty.W)
    b.jmp(done)
    b.block(asked)
    return check.not_none(b.call(e.helper('paal_isinstance_remembered'), [(Ty.L, obj), (Ty.L, cls)], ty=Ty.W))


@lowers(IsInstance)
def _is_instance(e: Emitter, op: IsInstance) -> MirValue | None:
    # PyObject_IsInstance's own first question, in line: the object's type is the class itself. Then what the
    # runtime knows without running anything (paal_isinstance_remembered): a base of the type's; a tuple of classes
    # holding either; a plain class the type is no kind of, where the type's `__class__` is object's own (the one
    # way it could still be yes); an ABC's remembered answer. What is left is the full check (paal_isinstance: the
    # interpreter's, with an ABC asked through the C function under its `__instancecheck__`), which may run Python
    # and may raise: called with the frame in order, on a path of its own.
    b = e.b
    state = check.not_none(op.state)
    obj = e.obj(op.args[0])
    known, full, done = e.cont(), e.cont(cold=True), e.cont()
    remembered = _remembered(e, obj, op.args[1], op.cached, op.abc_cached, op.exact_types, done)
    b.jnz(b.cmp('csltw', remembered, 0, ty=Ty.W), full, known)
    b.block(known)
    b.store(remembered, e.meet_w, ty=Ty.W)
    b.jmp(done)
    b.block(full, cold=True)

    if e.frameless is not None:
        b.jmp(e.leave(state))

    else:
        made = e.call_out_aside(op.instr, state)
        check.state(not made)  # (the lifter made every stack entry an object before this instruction)
        cls = e.obj(op.args[1])
        answer = check.not_none(b.call(e.helper('paal_isinstance'), [(Ty.L, obj), (Ty.L, cls)], ty=Ty.W))
        answered = e.cont(cold=True)
        b.jnz(b.cmp('csltw', answer, 0, ty=Ty.W), e.raised(op.instr, state), answered)
        b.block(answered, cold=True)
        b.store(b.cmp('cnew', answer, 0, ty=Ty.W), e.meet_w, ty=Ty.W)
        b.jmp(done)

    b.block(done)
    e.consumed(state, 4)
    return b.cmp('cnew', b.load(e.meet_w, ty=Ty.W), 0, ty=Ty.W)


@lowers(IsInstanceKnown)
def _is_instance_known(e: Emitter, op: IsInstanceKnown) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    obj = e.obj(op.args[0])
    done = e.cont()
    remembered = _remembered(e, obj, op.args[1], op.cached, op.abc_cached, op.exact_types, done)
    e.must(b.cmp('csgew', remembered, 0, ty=Ty.W), state)  # (not known: the interpreter's to find out)
    b.store(remembered, e.meet_w, ty=Ty.W)
    b.jmp(done)
    b.block(done)
    return b.cmp('cnew', b.load(e.meet_w, ty=Ty.W), 0, ty=Ty.W)


@lowers(IsSubclass)
def _is_subclass(e: Emitter, op: IsSubclass) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    derived, cls = e.obj(op.args[0]), e.obj(op.args[1])
    remembered = check.not_none(b.call(
        e.helper('paal_issubclass_remembered'), [(Ty.L, derived), (Ty.L, cls)], ty=Ty.W))
    if e.frameless is not None:
        known = e.cont()
        b.jnz(b.cmp('csltw', remembered, 0, ty=Ty.W), e.leave(state), known)
        b.block(known)
        return b.cmp('cnew', remembered, 0, ty=Ty.W)

    known, full, done = e.cont(), e.cont(cold=True), e.cont()
    b.jnz(b.cmp('csltw', remembered, 0, ty=Ty.W), full, known)
    b.block(known)
    b.store(remembered, e.meet_w, ty=Ty.W)
    b.jmp(done)
    b.block(full, cold=True)
    made = e.call_out_aside(op.instr, state)
    check.state(not made)
    answer = check.not_none(b.call(e.helper('paal_issubclass'), [(Ty.L, derived), (Ty.L, cls)], ty=Ty.W))
    answered = e.cont(cold=True)
    b.jnz(b.cmp('csltw', answer, 0, ty=Ty.W), e.raised(op.instr, state), answered)
    b.block(answered, cold=True)
    b.store(b.cmp('cnew', answer, 0, ty=Ty.W), e.meet_w, ty=Ty.W)
    b.jmp(done)
    b.block(done)
    e.consumed(state, 4)
    return b.cmp('cnew', b.load(e.meet_w, ty=Ty.W), 0, ty=Ty.W)


@lowers(IsSubclassKnown)
def _is_subclass_known(e: Emitter, op: IsSubclassKnown) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    derived, cls = e.obj(op.args[0]), e.obj(op.args[1])
    remembered = check.not_none(b.call(
        e.helper('paal_issubclass_remembered'), [(Ty.L, derived), (Ty.L, cls)], ty=Ty.W))
    e.must(b.cmp('csgew', remembered, 0, ty=Ty.W), state)
    return b.cmp('cnew', remembered, 0, ty=Ty.W)


@lowers(WeakrefGet)
def _weakref_get(e: Emitter, op: WeakrefGet) -> MirValue | None:
    b = e.b
    return b.sr_steal(check.not_none(b.call(e.helper('paal_weakref_call'), [(Ty.L, e.obj(op.args[0]))], ty=Ty.L)))


@lowers(WeakrefNew)
def _weakref_new(e: Emitter, op: WeakrefNew) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    ref = check.not_none(b.call(
        e.helper('PyWeakref_NewRef'), [(Ty.L, e.obj(op.args[0])), (Ty.L, MirConst(0))], ty=Ty.L))
    ok, err = e.cont(), e.cont(cold=True)
    b.jnz_nonnull(ref, ok, err)
    b.block(err, cold=True)

    if e.frameless is not None:
        e.emit_frameless_throw(op.instr, state)

    elif state.callee is not None:
        e.emit_pure_callee_raised(op.instr, state)

    else:
        exc = check.not_none(b.call(e.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
        e.call_out_aside(op.instr, state)
        b.call(e.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
        b.jmp(e.raised(op.instr, state))

    b.block(ok)
    return b.sr_steal(ref)


# the calls that are calls


def _window(e: Emitter, op: Call, *, taking: bool = False) -> tuple[FrameState, int, Temp]:
    """Bring the active frame in order for `op` and return its state, window size, and window slot address."""

    state = check.not_none(op.state)
    n_in = op.window
    e.call_out(op.instr, state, take=n_in if taking else 0)
    return state, n_in, e.stack_slot(state.active_depth() - n_in)


def _type(e: Emitter, obj: MirValue) -> MirValue:
    return e.b.load(e.b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)


def _taking(e: Emitter, op: Call, helper: str, window: Temp, *more: tuple[Ty, MirValue]) -> MirValue:
    """
    One of the runtime's calls that take the window over (paal_call_py's contract): the arguments moved into the
    callee's frame or given up, the frame's stack pointer below them, on an error too.
    """

    return check.not_none(e.b.call(
        e.helper(helper),
        [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, window), (Ty.W, MirConst(op.instr.oparg)), *more],
        ty=Ty.L,
    ))


def _lending(e: Emitter, op: Call, window: Temp) -> MirValue:
    """The callable's vectorcall, the window lent to it (paal_call): the caller's still, whatever comes back."""

    return check.not_none(e.b.call(
        e.helper('paal_call'), [(Ty.L, e.tstate), (Ty.L, window), (Ty.W, MirConst(op.instr.oparg))], ty=Ty.L))


def _result(e: Emitter, op: Call, state: FrameState, n_in: int, ref: MirValue, *, lent: bool) -> MirValue:
    # `lent`: the window is still in the frame's slots - the stack pointer is moved below it here, so that nothing
    # looks at what the caller is about to give up
    e.consumed(state, n_in, popped=lent and not op.observed)
    if op.observed:
        e.left(state.active_depth() - n_in, op, ref)
    return ref


@lowers(CallGetter)
def _call_getter(e: Emitter, op: CallGetter) -> MirValue | None:
    # (paal_call_getter's contract is a taking call's: the owner's slot consumed, the frame's stack pointer left at
    # it, on an error too)
    b = e.b
    state = check.not_none(op.state)
    e.call_out(op.instr, state, take=1)
    res = check.not_none(b.call(
        e.helper('paal_call_getter'),
        [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, e.stack_slot(state.active_depth() - 1)),
         (Ty.L, b.copy(op.func_addr)), (Ty.L, b.copy(op.state_addr))],
        ty=Ty.L))
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=1))
    b.block(ok)
    ref = b.sr_steal(res)
    e.consumed(state, 1)
    if op.observed:
        e.left(state.active_depth() - 1, op, ref)
    return ref


@lowers(Call)
def _call(e: Emitter, op: Call) -> MirValue | None:
    b = e.b
    state, n_in, window = _window(e, op, taking=True)
    if op.vectorcall:
        res = _taking(e, op, 'paal_call_vectorcall', window, (Ty.L, b.copy(op.vectorcall)))

    elif not op.kw and e.has_helper(CALL_FOUND):
        # (what is called is not known here: where it turns out to be a function whose code can be entered directly,
        # the entry does - lowering.entries - and is the runtime's call for anything else. The site is as it was:
        # one call, one argument more)
        res = _taking(e, op, CALL_FOUND, window, (Ty.L, e.tid))

    else:
        res = _taking(e, op, 'paal_call_kw_py' if op.kw else 'paal_call_py', window)

    ok = e.cont()
    b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=n_in))
    b.block(ok)
    _check_pending_frame_obj(e, op, state, n_in, res, taken=True, cold=False)
    return _result(e, op, state, n_in, b.sr_steal(res), lent=False)


def _close_active_inputs(e: Emitter, state: FrameState, n_in: int) -> None:
    b = e.b
    stk = state.callee.stack if state.callee is not None else state.stack
    base = len(stk) - n_in
    for entry in stk[base:]:
        v = entry.value

        if isinstance(v, VirtualBoundMethod):
            b.sr_xclose(e.val(v.args[0]))
            if v.obj_owned:
                b.sr_xclose(e.val(v.args[1]))

        elif isinstance(v, VirtualRecord) and entry.owned and not entry.dup and v.owned_mask:
            for k, a in enumerate(v.args[1:]):
                if v.owned_mask & (1 << k):
                    b.sr_xclose(e.val(a))

        elif entry.owned and not entry.dup and v.rep is Rep.REF and not isinstance(v, (
                Const,
                Null,
                BoxBool,
                VirtualTuple,
                VirtualEmptyDict,
                VirtualRecord,
        )):
            b.sr_xclose(e.val(v))


def _try_raw_int_arg(e: Emitter, a: Value) -> MirValue | None:
    """Extract a raw s59 `int64_t` MIR value for `a` without emitting any instructions, or `None`."""

    if a.rep is Rep.INT:
        return e.val(a)
    if isinstance(a, Const) and is_s59_int(a.obj):
        return MirConst(a.obj)
    if isinstance(a, BoxInt):
        return e.val(a.args[0])
    if isinstance(a, MaterializeLocal) and len(a.args) == 1 and a.args[0].rep is Rep.INT:
        return e.val(a.args[0])
    if isinstance(a, LoadLocal) and e.frameless is not None and e.frameless.is_unboxed_load(a):
        return e.frameless.arg_params[a.index]
    return None


def _pick_unboxed_obj_sig(
        e: Emitter,
        state_addr: int,
        is_self: bool,
        call_args: list,
) -> int:
    """
    When calling a `Rep.REF`-returning callee whose `fast_unboxed_target` has `ret_kind == UNBOXED_RET_OBJ` and
    `arg_int_mask != 0`, return its `sig` if every masked arg already has a raw s59 `int64_t` available, else `0`.
    """

    cand_sig = (
        e.frameless.unboxed_sig
        if (is_self and e.frameless is not None)
        else e.state_unboxed_sig(state_addr)
    )
    if cand_sig <= 0:
        return 0
    arg_int_mask, ret_kind, nparams = unpack_unboxed_sig(cand_sig)
    if ret_kind != UNBOXED_RET_OBJ or arg_int_mask == 0 or nparams != len(call_args):
        return 0
    for i, a in enumerate(call_args):
        if ((arg_int_mask >> i) & 1) and _try_raw_int_arg(e, a) is None:
            return 0
    return cand_sig


def _check_pending_frame_obj(
        e: Emitter,
        op: Call,
        state: FrameState,
        n_in: int,
        res_obj: MirValue,
        *,
        taken: bool,
        cold: bool,
) -> None:
    """
    When `state.pending` was kept live across a frameless-eligible call (`keep_locals=True`), a cold framed/resumed
    Python execution may have materialized `frame->frame_obj` and mutated `f_locals`. Hand off immediately to the
    interpreter at `next_off` without re-flushing stale `state.pending` over the mutated frame locals.
    """

    if e.frameless is None and state.callee is None and state.pending:
        b = e.b
        fo_ok, fo_leave = e.cont(cold=cold), e.cont(cold=True)
        frame_obj = b.load(b.add(e.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
        b.jnz_nonnull(frame_obj, fo_leave, fo_ok)
        b.block(fo_leave, cold=True)
        e.emit_leave_after_call(op.instr, state, n_in, res_obj, taken=taken)
        b.block(fo_ok, cold=cold)


def _emit_frameless_prefix(
        e: Emitter,
        op: Call,
        state: FrameState,
        n_in: int,
        func_val: MirValue,
        call_args: list,
        *,
        state_addr: int,
        code_addr: int | None,
        is_function: bool,
        steals_inputs: bool,
        done: str,
        await_coro: bool = False,
        unboxed_sig: int = 0,
        unboxed_ret_int: bool = False,
) -> str:
    """
    Emit the fast register-passing frameless (or typed unboxed-int frameless) call path before `e.call_out`.
    On normal return (`res > FRAMELESS_RESUME`, or `res >s UNBOXED_INT_OK_MIN` when `unboxed_ret_int`), stores `res`
    into `e.meet` and jumps to `done` with zero caller stack flush, zero `paal_hir_push_callee`, and zero
    `_PyInterpreterFrame`.
    Returns the cold `fallback` label for callers to emit the normal framed call path (or frameless deopt).
    """

    b = e.b
    lay = entry_layout()
    fallback = e.cont(cold=True)

    arg_int_mask = 0
    if unboxed_sig:
        arg_int_mask, _, _ = unpack_unboxed_sig(unboxed_sig)
        ub_tgt = b.load(b.add(b.copy(state_addr), lay.code_state_fast_unboxed_offset), ty=Ty.L, op='ldarl')
        has_ub = e.cont()
        b.jnz_nonnull(ub_tgt, has_ub, fallback)
        b.block(has_ub)
        sig_val = b.load(b.add(ub_tgt, lay.unboxed_target_sig_offset), ty=Ty.L)
        sig_ok = e.cont()
        b.jnz(b.cmp('ceql', sig_val, unboxed_sig, ty=Ty.W), sig_ok, fallback)
        b.block(sig_ok)
        fast_fn = b.load(b.add(ub_tgt, lay.unboxed_target_entry_offset), ty=Ty.L)
    else:
        fast_fn = b.load(b.add(b.copy(state_addr), lay.code_state_fast_frameless_offset), ty=Ty.L, op='ldarl')
        has_fast = e.cont()
        b.jnz_nonnull(fast_fn, has_fast, fallback)
        b.block(has_fast)

    brk = b.load(b.add(e.tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
    brk_ok = e.cont()
    b.jnz(b.cmp('ceql', brk, e.entry_breaker, ty=Ty.W), brk_ok, fallback)
    b.block(brk_ok)

    if code_addr is not None:
        if not is_function:
            is_fn = e.cont()
            b.jnz(b.cmp('ceql', _type(e, func_val), _OBJ.function_type_addr, ty=Ty.W), is_fn, fallback)
            b.block(is_fn)

        code = b.load(b.add(func_val, _OBJ.function_code_offset), ty=Ty.L)
        code_ok = e.cont()
        b.jnz(b.cmp('ceql', code, code_addr, ty=Ty.W), code_ok, fallback)
        b.block(code_ok)

    vc = b.load(b.add(func_val, lay.function_vectorcall_offset), ty=Ty.L, atomic='relaxed')
    vc_ok, vc_paal = e.cont(), e.cont(cold=True)
    b.jnz(b.cmp('ceql', vc, lay.function_default_vectorcall_addr, ty=Ty.W), vc_ok, vc_paal)
    b.block(vc_paal, cold=True)
    b.jnz(b.cmp('ceql', vc, lay.function_paal_vectorcall_addr, ty=Ty.W), vc_ok, fallback)
    b.block(vc_ok)

    spliced_depth = len(state.callee.chain()) if state.callee is not None else 0
    depth_at: MirValue | None = None
    cur_rem: MirValue | None = None
    if spliced_depth > 0:
        depth_at = b.add(e.tstate, lay.tstate_py_recursion_remaining_offset)
        cur_rem = b.load(depth_at, ty=Ty.W)
        rem_ok = e.cont()
        b.jnz(b.cmp('csgtw', cur_rem, spliced_depth, ty=Ty.W), rem_ok, fallback)
        b.block(rem_ok)

    cargs: list[tuple[Ty, MirValue]] = [(Ty.L, e.tstate), (Ty.L, func_val), (Ty.L, e.tid)]
    boxed_temps: list[MirValue] = []
    for arg_i, a in enumerate(call_args):
        if (arg_int_mask >> arg_i) & 1:
            cargs.append((Ty.L, check.not_none(_try_raw_int_arg(e, a))))

        elif isinstance(a, (VirtualTuple, VirtualEmptyDict, VirtualBoundMethod, VirtualRecord)):
            sr_tmp = e.materialize_virtual(a)
            boxed_temps.append(sr_tmp)
            cargs.append((Ty.L, b.sr_as_obj_borrow(sr_tmp)))

        elif a.rep is Rep.INT:
            raw_v = e.val(a)
            if isinstance(raw_v, MirConst) and -_OBJ.small_int_neg_count <= raw_v.value < _OBJ.small_int_pos_count:
                cargs.append((Ty.L, MirConst(_OBJ.small_int_addr(raw_v.value))))
            else:
                sr_tmp = b.sr_steal(e.box(raw_v, Rep.INT))
                boxed_temps.append(sr_tmp)
                cargs.append((Ty.L, b.sr_as_obj_borrow(sr_tmp)))

        elif a.rep is Rep.FLOAT:
            sr_tmp = b.sr_steal(e.box(e.val(a), Rep.FLOAT))
            boxed_temps.append(sr_tmp)
            cargs.append((Ty.L, b.sr_as_obj_borrow(sr_tmp)))

        elif a.rep is Rep.BOOL:
            cargs.append((Ty.L, b.sr_as_obj_borrow(e.bool_ref(e.val(a)))))

        else:
            cargs.append((Ty.L, e.obj(a)))

    if spliced_depth > 0:
        b.store(b.sub(check.not_none(cur_rem), spliced_depth, ty=Ty.W), check.not_none(depth_at), ty=Ty.W)

    res = check.not_none(b.call(fast_fn, cargs, ty=Ty.L))
    if spliced_depth > 0:
        depth_at2 = b.add(e.tstate, lay.tstate_py_recursion_remaining_offset)
        b.store(b.add(b.load(depth_at2, ty=Ty.W), spliced_depth, ty=Ty.W), depth_at2, ty=Ty.W)

    for t in boxed_temps:
        b.sr_close(t)

    fl_ok, fl_slow = e.cont(), e.cont(cold=True)
    if unboxed_ret_int:
        b.jnz(b.cmp('csgtl', res, MirConst(UNBOXED_INT_OK_MIN), ty=Ty.W), fl_ok, fl_slow)
    else:
        b.jnz(b.cmp('cugtl', res, FRAMELESS_RESUME, ty=Ty.W), fl_ok, fallback if await_coro else fl_slow)

    b.block(fl_ok)
    if steals_inputs:
        _close_active_inputs(e, state, n_in)
    b.store(res, e.meet, ty=Ty.L)
    b.jmp(done)

    if not await_coro:
        b.block(fl_slow, cold=True)
        fl_resume = e.cont(cold=True)
        deopt_val: MirValue = MirConst(UNBOXED_INT_DEOPT) if unboxed_ret_int else MirConst(FRAMELESS_DEOPT)
        b.jnz(b.cmp('ceql', res, deopt_val, ty=Ty.W), fallback, fl_resume)
        b.block(fl_resume, cold=True)

        if e.frameless is not None:
            fl_next = (
                state.callee.next_offset if state.callee is not None
                else e.frameless.next_offset_of(op.instr.offset)
            )
            e.frameless.emit_resume_exit(
                state,
                offset=op.instr.offset,
                next_offset=fl_next,
                pop_stack=n_in,
                is_leaf=False,
                close_popped=state.callee is None,
            )

        else:
            made = e.call_out_side(op.instr, state, pop=n_in)
            res2 = check.not_none(b.call(
                e.helper('paal_hir_frameless_finish'),
                [(Ty.L, e.tstate), (Ty.L, e.frame)],
                ty=Ty.L,
            ))
            res2_ok, res2_err = e.cont(cold=True), e.cont(cold=True)
            b.jnz_nonnull(res2, res2_ok, res2_err)
            b.block(res2_err, cold=True)
            if state.callee is None:
                _close_active_inputs(e, state, n_in)
            b.jmp(e.raised(op.instr, state, taken=n_in))
            b.block(res2_ok, cold=True)
            _check_pending_frame_obj(e, op, state, n_in, res2, taken=False, cold=True)
            if unboxed_ret_int:
                if state.callee is None:
                    # Inline-unbox compact s59 `int` so a cold deopt/resume inside an unboxed-int callee does not
                    # eject a large framed caller (e.g. `_Rega.rega` calling `_Rega._rref`) back to the interpreter.
                    ub_chk, ub_compact, ub_wide, ub_two, ub_ok, ub_fail = (
                        e.cont(cold=True),
                        e.cont(cold=True),
                        e.cont(cold=True),
                        e.cont(cold=True),
                        e.cont(cold=True),
                        e.cont(cold=True),
                    )
                    tp2 = b.load(b.add(res2, _OBJ.ob_type_offset), ty=Ty.L)
                    b.jnz(b.cmp('ceql', tp2, _LONG['int_type_addr'], ty=Ty.W), ub_chk, ub_fail)
                    b.block(ub_chk, cold=True)
                    tag2 = b.load(b.add(res2, _LONG['tag_offset']), ty=Ty.L)
                    b.jnz(b.cmp('cultl', tag2, _LONG['both_compact_limit'], ty=Ty.W), ub_compact, ub_wide)
                    b.block(ub_compact, cold=True)
                    d0 = b.load_u32(b.add(res2, _LONG['digit_offset']))
                    s1 = b.sub(1, b.and_(tag2, _LONG['sign_mask']))
                    v1 = b.mul(s1, d0)
                    b.jmp(ub_ok)
                    b.block(ub_wide, cold=True)
                    three_digit_limit = (_LONG['both_compact_limit'] >> 1) * 3
                    b.jnz(b.cmp('cultl', tag2, three_digit_limit, ty=Ty.W), ub_two, ub_fail)
                    b.block(ub_two, cold=True)
                    d0_2 = b.load_u32(b.add(res2, _LONG['digit_offset']))
                    d1_2 = b.load_u32(b.add(res2, _LONG['digit_offset'] + 4))
                    mag2 = b.or_(b.shl(d1_2, 30, ty=Ty.L), d0_2)
                    s2 = b.sub(1, b.and_(tag2, _LONG['sign_mask']))
                    v2 = b.mul(s2, mag2)
                    b.jnz(
                        b.cmp('ceql', b.sar(b.shl(v2, 4, ty=Ty.L), 4, ty=Ty.L), v2, ty=Ty.W),
                        ub_ok,
                        ub_fail,
                    )
                    b.block(ub_ok, cold=True)
                    raw_res = b.tmp()
                    b.emit(MirPhi(raw_res, Ty.L, ((ub_compact, v1), (ub_two, v2))))
                    b.sr_close(b.sr_steal(res2))
                    if steals_inputs:
                        _close_active_inputs(e, state, n_in)
                    e.end_call_out_side(op, None, made)
                    b.store(raw_res, e.meet, ty=Ty.L)
                    b.jmp(done)
                    b.block(ub_fail, cold=True)
                    e.emit_leave_after_call(op.instr, state, n_in, res2)
                else:
                    e.emit_leave_after_call(op.instr, state, n_in, res2)
            else:
                if steals_inputs:
                    _close_active_inputs(e, state, n_in)
                e.end_call_out_side(op, b.sr_steal(res2), made)
                b.store(res2, e.meet, ty=Ty.L)
                b.jmp(done)

    return fallback


@lowers(CallKnown)
def _call_known(e: Emitter, op: CallKnown) -> MirValue | None:
    # As the built-in tier's known call (docs/54, docs/55), less what the graph knows: the callable a function, its
    # code the plan's, the self slot as the plan expects - then the frame pushed through the pinned code state
    # (paal_call_known); the code right but arguments short of the parameters, or the self slot the other way - the
    # runtime binds (paal_call_known_defaults); anything else is the general call. All three take the window.
    b = e.b
    callee = e.obj(op.args[0])
    state = check.not_none(op.state)
    n_in = op.window
    total_args = op.instr.oparg + (1 if op.has_self else 0)

    if op.await_coro:
        call_args = [op.args[1], *op.args[2:]] if op.has_self else list(op.args[2:])
        done = e.cont()
        fallback = _emit_frameless_prefix(
            e,
            op,
            state,
            n_in,
            callee,
            call_args,
            state_addr=op.state_addr,
            code_addr=None if e.is_watched(op) else op.code_addr,
            is_function=op.is_function,
            steals_inputs=True,
            done=done,
            await_coro=True,
        )
        b.block(fallback, cold=True)
        if e.frameless is not None:
            e.frameless.emit_resume_exit(state, offset=op.instr.offset, is_leaf=True)
        else:
            b.jmp(e.leave(state))

        b.block(done)
        return b.sr_steal(b.load(e.meet, ty=Ty.L))

    if op.unboxed_sig and op.rep is Rep.INT:
        call_args = [op.args[1], *op.args[2:]] if op.has_self else list(op.args[2:])
        if e.frameless is None and e.has_held_from(len(state.stack) - n_in):
            depth = len(state.stack) - n_in
            e.set_sp(depth)
            e.forget_from(depth)
        done = e.cont()
        fallback = _emit_frameless_prefix(
            e,
            op,
            state,
            n_in,
            callee,
            call_args,
            state_addr=op.state_addr,
            code_addr=None if e.is_watched(op) else op.code_addr,
            is_function=op.is_function,
            steals_inputs=True,
            done=done,
            unboxed_sig=op.unboxed_sig,
            unboxed_ret_int=True,
        )
        b.block(fallback, cold=True)
        if e.frameless is not None:
            e.frameless.emit_resume_exit(state, offset=op.instr.offset, is_leaf=True)
        else:
            b.jmp(e.leave(state))
        b.block(done)
        return b.load(e.meet, ty=Ty.L)

    can_try_fl = (
        e.direct_entries and
        op.exact and
        not op.is_generator and
        op.self_known and
        not op.observed and
        0 <= total_args <= FRAMELESS_MAX_ARGS and
        (e.frameless is not None or state.callee is not None or not e.has_held_from(len(state.stack) - n_in)) and
        (e.frameless is not None or op.code_addr == id(e.code) or _rt.state_frameless_status(op.state_addr) != -1)
    )
    if can_try_fl:
        call_args = [op.args[1], *op.args[2:]] if op.has_self else list(op.args[2:])
        ub_sig = _pick_unboxed_obj_sig(e, op.state_addr, op.code_addr == id(e.code), call_args)
        done = e.cont()
        fallback = _emit_frameless_prefix(
            e,
            op,
            state,
            n_in,
            callee,
            call_args,
            state_addr=op.state_addr,
            code_addr=None if e.is_watched(op) else op.code_addr,
            is_function=op.is_function,
            steals_inputs=state.callee is None,
            done=done,
            unboxed_sig=ub_sig,
        )
        b.block(fallback, cold=True)

        if e.frameless is not None:
            e.frameless.emit_resume_exit(state, offset=op.instr.offset, is_leaf=True)

        else:
            made = e.call_out_side(op.instr, state, take=n_in)
            window = e.stack_slot(state.active_depth() - n_in)

            if e.is_watched(op):
                helper = CALL_KNOWN if e.has_helper(CALL_KNOWN) else 'paal_call_known'
                more_w: list[tuple[Ty, MirValue]] = [(Ty.L, b.copy(op.state_addr))]
                if helper == CALL_KNOWN:
                    more_w.append((Ty.L, e.tid))
                res = _taking(e, op, helper, window, *more_w)
                ok = e.cont(cold=True)
                b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=n_in))
                b.block(ok, cold=True)
                _check_pending_frame_obj(e, op, state, n_in, res, taken=True, cold=True)
                e.end_call_out_side(op, b.sr_steal(res), made)
                b.store(res, e.meet, ty=Ty.L)
                b.jmp(done)

            else:
                general = e.cont(cold=True)
                fb_done = e.cont(cold=True)
                if not op.is_function:
                    is_fn = e.cont(cold=True)
                    b.jnz(b.cmp('ceql', _type(e, callee), _OBJ.function_type_addr, ty=Ty.W), is_fn, general)
                    b.block(is_fn, cold=True)

                code = b.load(b.add(callee, _OBJ.function_code_offset), ty=Ty.L)
                known = e.cont(cold=True)
                b.jnz(b.cmp('ceql', code, op.code_addr, ty=Ty.W), known, general)
                for lbl, hname, pinned in (
                        (known, CALL_KNOWN if e.has_helper(CALL_KNOWN) else 'paal_call_known', True),
                        (general, 'paal_call_py', False),
                ):
                    b.block(lbl, cold=True)
                    more_f: list[tuple[Ty, MirValue]] = [(Ty.L, b.copy(op.state_addr))] if pinned else []
                    if hname == CALL_KNOWN:
                        more_f.append((Ty.L, e.tid))
                    res = _taking(e, op, hname, window, *more_f)
                    ok = e.cont(cold=True)
                    b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=n_in))
                    b.block(ok, cold=True)
                    b.store(res, e.meet, ty=Ty.L)
                    b.jmp(fb_done)

                b.block(fb_done, cold=True)
                res_fb = b.load(e.meet, ty=Ty.L)
                _check_pending_frame_obj(e, op, state, n_in, res_fb, taken=True, cold=True)
                e.end_call_out_side(op, b.sr_steal(res_fb), made)
                b.jmp(done)

        b.block(done)
        return _result(e, op, state, n_in, b.sr_steal(b.load(e.meet, ty=Ty.L)), lent=False)

    state, n_in, window = _window(e, op, taking=True)
    if e.is_watched(op) and (not op.exact or op.self_known):
        # PyFunction_AddWatcher guarantees `func.__code__ == op.code_addr` (checked via DepSet): single direct call,
        # zero code-pointer check, zero cold `general` arm, zero `e.meet` store/reload.
        if op.exact:
            if not op.is_generator and e.has_helper(CALL_KNOWN):
                res = _taking(e, op, CALL_KNOWN, window, (Ty.L, b.copy(op.state_addr)), (Ty.L, e.tid))
            else:
                res = _taking(e, op, 'paal_call_known', window, (Ty.L, b.copy(op.state_addr)))
        else:
            res = _taking(e, op, 'paal_call_known_defaults', window, (Ty.L, b.copy(op.state_addr)))

        ok = e.cont()
        b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=n_in))
        b.block(ok)
        _check_pending_frame_obj(e, op, state, n_in, res, taken=True, cold=False)
        return _result(e, op, state, n_in, b.sr_steal(res), lent=False)

    general = e.cont(cold=True)
    done = e.cont()
    if e.is_watched(op):
        # Exact call with dynamic `self` slot: code identity is watched, so only choose between known vs binds.
        known = e.cont()
        binds = e.cont(cold=True)
        no_self = b.cmp('ceql', e.val(op.args[1]), b.sr_null(), ty=Ty.W)
        b.jnz(b.cmp('ceqw', no_self, 0 if op.has_self else 1, ty=Ty.W), known, binds)
        arms: list[tuple[str, bool, str, bool]] = [
            (known, False, 'paal_call_known', True),
            (binds, True, 'paal_call_known_defaults', True),
        ]

    else:
        if not op.is_function:
            is_function = e.cont()
            b.jnz(b.cmp('ceql', _type(e, callee), _OBJ.function_type_addr, ty=Ty.W), is_function, general)
            b.block(is_function)

        code = b.load(b.add(callee, _OBJ.function_code_offset), ty=Ty.L)
        right_code = b.cmp('ceql', code, op.code_addr, ty=Ty.W)
        # (label, cold, helper, with the code state)
        arms = []

        if op.exact:
            known = e.cont()
            if op.self_known:
                b.jnz(right_code, known, general)

            else:
                is_code = e.cont()
                binds = e.cont(cold=True)
                b.jnz(right_code, is_code, general)
                b.block(is_code)
                # (a NULL stack reference is the null bits, not zero: docs/54)
                no_self = b.cmp('ceql', e.val(op.args[1]), b.sr_null(), ty=Ty.W)
                b.jnz(b.cmp('ceqw', no_self, 0 if op.has_self else 1, ty=Ty.W), known, binds)
                arms.append((binds, True, 'paal_call_known_defaults', True))

            arms.insert(0, (known, False, 'paal_call_known', True))

        else:
            binds = e.cont()
            b.jnz(right_code, binds, general)
            arms.append((binds, False, 'paal_call_known_defaults', True))

        arms.append((general, True, 'paal_call_py', False))

    for label, cold, helper, pinned in arms:
        b.block(label, cold=cold)
        more: list[tuple[Ty, MirValue]] = [(Ty.L, b.copy(op.state_addr))] if pinned else []
        if helper == 'paal_call_known' and not op.is_generator and e.has_helper(CALL_KNOWN):
            # (the direct entry in paal_call_known's place - lowering.entries: its arguments and the thread's id,
            # its contract, and itself for whatever the entry does not take)
            helper = CALL_KNOWN
            more.append((Ty.L, e.tid))

        res = _taking(e, op, helper, window, *more)
        ok = e.cont(cold=cold)
        b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=n_in))
        b.block(ok, cold=cold)
        b.store(res, e.meet, ty=Ty.L)
        b.jmp(done)

    b.block(done)
    res_done = b.load(e.meet, ty=Ty.L)
    _check_pending_frame_obj(e, op, state, n_in, res_done, taken=True, cold=False)
    return _result(e, op, state, n_in, b.sr_steal(res_done), lent=False)


def _close_popped_inputs(e: Emitter, state: FrameState, base: int) -> None:
    b = e.b
    for entry in state.stack[base:]:
        v = entry.value
        if isinstance(v, VirtualBoundMethod):
            b.sr_xclose(e.val(v.args[0]))
            if v.obj_owned:
                b.sr_xclose(e.val(v.args[1]))

        elif isinstance(v, VirtualRecord) and entry.owned and not entry.dup and v.owned_mask:
            for k, a in enumerate(v.args[1:]):
                if v.owned_mask & (1 << k):
                    b.sr_xclose(e.val(a))

        elif entry.owned and not entry.dup and v.rep is Rep.REF and not isinstance(
                v, (Const, Null, BoxBool, VirtualTuple, VirtualEmptyDict, VirtualRecord)):
            b.sr_xclose(e.val(v))


@lowers(CallMapCtor)
def _call_map_ctor(e: Emitter, op: CallMapCtor) -> MirValue | None:
    _ensure_partial_setup()
    b = e.b
    state = check.not_none(op.state)
    n_in = op.window
    e.call_out(op.instr, state, pop=n_in)
    for k, (arg, owned) in enumerate(zip(op.args, op.owned, strict=True)):
        v = e.val(arg)
        sr = v if (owned or isinstance(arg, (Const, Null, BoxBool))) else b.sr_borrow(v)
        b.store(sr, b.add(e.scratch, 8 * k), ty=Ty.L)

    res = check.not_none(b.call(
        e.helper('paal_rt_call_map_ctor'),
        [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, e.scratch)],
        ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=n_in))
    b.block(ok)
    e.consumed(state, n_in, popped=False)
    ref = b.sr_steal(res)
    if op.observed:
        e.left(state.active_depth() - n_in, op, ref)
    return ref


@lowers(ResolveMethod)
def _resolve_method(e: Emitter, op: ResolveMethod) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    res = check.not_none(b.call(
        e.helper('ll_resolve_method'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, e.obj(op.args[1])), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), state)
    return b.sr_steal(res)


@lowers(CallBound)
def _call_bound(e: Emitter, op: CallBound) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    n_in = op.window
    base = state.active_depth() - n_in
    nparams = len(op.args) - 1

    if op.unboxed_sig and op.rep is Rep.INT:
        call_args = list(op.args[1:])
        if e.frameless is None and e.has_held_from(len(state.stack) - n_in):
            depth = len(state.stack) - n_in
            e.set_sp(depth)
            e.forget_from(depth)
        done = e.cont()
        fallback = _emit_frameless_prefix(
            e,
            op,
            state,
            n_in,
            e.obj(op.args[0]),
            call_args,
            state_addr=op.state_addr,
            code_addr=None,
            is_function=True,
            steals_inputs=False,
            done=done,
            unboxed_sig=op.unboxed_sig,
            unboxed_ret_int=True,
        )
        b.block(fallback, cold=True)
        if e.frameless is not None:
            e.frameless.emit_resume_exit(state, offset=op.instr.offset, is_leaf=True)
        else:
            b.jmp(e.leave(state))
        b.block(done)
        return b.load(e.meet, ty=Ty.L)

    can_try_fl = (
        e.direct_entries and
        not op.ctor and
        not op.observed and
        0 <= nparams <= FRAMELESS_MAX_ARGS and
        (e.frameless is not None or state.callee is not None or not e.has_held_from(len(state.stack) - n_in)) and
        (
            e.frameless is not None or
            op.state_addr == _rt.code_state_addr(e.code) or
            _rt.state_frameless_status(op.state_addr) != -1
        )
    )
    if can_try_fl:
        call_args = list(op.args[1:])
        ub_sig = _pick_unboxed_obj_sig(e, op.state_addr, op.state_addr == _rt.code_state_addr(e.code), call_args)
        done = e.cont()
        fallback = _emit_frameless_prefix(
            e,
            op,
            state,
            n_in,
            e.obj(op.args[0]),
            call_args,
            state_addr=op.state_addr,
            code_addr=None,
            is_function=True,
            steals_inputs=False,
            done=done,
            unboxed_sig=ub_sig,
        )
        b.block(fallback, cold=True)

        if e.frameless is not None:
            e.frameless.emit_resume_exit(state, offset=op.instr.offset, is_leaf=True)

        else:
            made = e.call_out_side(op.instr, state, pop=n_in)
            for k, a in enumerate(op.args):
                b.store(e.val(a), b.add(e.scratch, 8 * k), ty=Ty.L)

            if e.has_helper(CALL_BOUND):
                res = check.not_none(b.call(
                    e.helper(CALL_BOUND),
                    [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, e.scratch),
                     (Ty.W, MirConst(nparams)), (Ty.L, b.copy(op.state_addr)), (Ty.L, e.tid)],
                    ty=Ty.L,
                ))

            else:
                res = check.not_none(b.call(
                    e.helper('paal_call_bound'),
                    [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, e.scratch),
                     (Ty.W, MirConst(nparams)), (Ty.L, b.copy(op.state_addr))],
                    ty=Ty.L,
                ))

            ok = e.cont(cold=True)
            err = e.cont(cold=True)
            b.jnz_nonnull(res, ok, err)
            b.block(err, cold=True)
            if state.callee is None:
                _close_popped_inputs(e, state, base)
            b.jmp(e.raised(op.instr, state, taken=n_in))
            b.block(ok, cold=True)
            _check_pending_frame_obj(e, op, state, n_in, res, taken=False, cold=True)
            e.end_call_out_side(op, b.sr_steal(res), made)
            b.store(res, e.meet, ty=Ty.L)
            b.jmp(done)

        b.block(done)
        return _result(e, op, state, n_in, b.sr_steal(b.load(e.meet, ty=Ty.L)), lent=False)

    e.call_out(op.instr, state, pop=n_in)
    # Borrowed stackrefs on C stack: CALL_BOUND / paal_call_bound owns them in one shared loop (no call-site bloat).
    for k, a in enumerate(op.args):
        b.store(e.val(a), b.add(e.scratch, 8 * k), ty=Ty.L)

    if e.has_helper(CALL_BOUND):
        res = check.not_none(b.call(
            e.helper(CALL_BOUND),
            [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, e.scratch),
             (Ty.W, MirConst(nparams)), (Ty.L, b.copy(op.state_addr)), (Ty.L, e.tid)],
            ty=Ty.L,
        ))

    else:
        res = check.not_none(b.call(
            e.helper('paal_call_bound'),
            [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, e.scratch),
             (Ty.W, MirConst(nparams)), (Ty.L, b.copy(op.state_addr))],
            ty=Ty.L,
        ))

    ok = e.cont()
    err = e.cont(cold=True)
    b.jnz_nonnull(res, ok, err)
    b.block(err, cold=True)
    if op.ctor:
        b.sr_close(e.val(op.args[1]))
    if state.callee is None:
        _close_popped_inputs(e, state, base)
    b.jmp(e.raised(op.instr, state, taken=n_in))
    b.block(ok)

    if op.ctor:
        is_none = e.cont()
        bad_ret = e.cont(cold=True)
        b.jnz(b.cmp('ceql', res, id(None), ty=Ty.W), is_none, bad_ret)
        b.block(bad_ret, cold=True)
        b.call(e.helper('paal_init_non_none_error'), [(Ty.L, res)], ty=None)
        b.jmp(err)
        b.block(is_none)
        out = e.val(op.args[1])
    else:
        _check_pending_frame_obj(e, op, state, n_in, res, taken=False, cold=False)
        out = b.sr_steal(res)

    return _result(e, op, state, n_in, out, lent=False)


@lowers(CallEx)
def _call_ex(e: Emitter, op: CallEx) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    n_in = op.window
    base = state.active_depth() - n_in
    if op.virtual:
        e.call_out(op.instr, state, pop=n_in)
        for k, a in enumerate(op.args):
            b.store(e.val(a), b.add(e.scratch, 8 * k), ty=Ty.L)

        if e.has_helper(CALL_VEC):
            res = check.not_none(b.call(
                e.helper(CALL_VEC),
                [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, e.scratch),
                 (Ty.W, MirConst(len(op.args) - 1)), (Ty.L, e.tid)],
                ty=Ty.L,
            ))
        else:
            res = check.not_none(b.call(
                e.helper('paal_rt_call_vec'),
                [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, e.scratch), (Ty.W, MirConst(len(op.args) - 1))],
                ty=Ty.L,
            ))

        ok = e.cont()
        err = e.cont(cold=True)
        b.jnz_nonnull(res, ok, err)
        b.block(err, cold=True)
        if state.callee is None:
            _close_popped_inputs(e, state, base)
        b.jmp(e.raised(op.instr, state, taken=n_in))
        b.block(ok)
        return _result(e, op, state, n_in, b.sr_steal(res), lent=False)

    if op.bound:
        e.call_out(op.instr, state, pop=n_in)
        for k, a in enumerate(op.args):
            b.store(e.val(a), b.add(e.scratch, 8 * k), ty=Ty.L)
        res = check.not_none(b.call(
            e.helper('paal_rt_call_ex'),
            [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, e.scratch)],
            ty=Ty.L,
        ))
        ok = e.cont()
        err = e.cont(cold=True)
        b.jnz_nonnull(res, ok, err)
        b.block(err, cold=True)
        if state.callee is None:
            _close_popped_inputs(e, state, base)
        b.jmp(e.raised(op.instr, state, taken=n_in))
        b.block(ok)
        return _result(e, op, state, n_in, b.sr_steal(res), lent=False)

    e.call_out(op.instr, state, take=0)
    window = e.stack_slot(base)
    res = check.not_none(b.call(
        e.helper('paal_rt_call_ex'),
        [(Ty.L, e.tstate), (Ty.L, e.frame), (Ty.L, window)],
        ty=Ty.L,
    ))
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.raised(op.instr, state, taken=0))
    b.block(ok)
    return _result(e, op, state, n_in, b.sr_steal(res), lent=True)


def _c_stack_ok(e: Emitter, otherwise: str) -> None:
    # _Py_ReachedRecursionLimit, as CPython's CALL_BUILTIN_O and its like ask before a C function that takes its
    # arguments in registers: the scratch is on this frame's C stack, which grows down - at or below the soft limit
    # the call goes the way that raises the RecursionError
    b = e.b
    limit = b.load(b.add(e.tstate, _OBJ.tstate_c_stack_soft_limit_offset), ty=Ty.L)
    ok = e.cont()
    b.jnz(b.cmp('culel', e.scratch, limit, ty=Ty.W), otherwise, ok)
    b.block(ok)


def _c_convention(
        e: Emitter,
        flags: int,
        meth: MirValue,
        cself: MirValue,
        args: list[MirValue],
        otherwise: str,
        *,
        cls_addr: int = 0,
) -> MirValue:
    """The call of a C function whose PyMethodDef has exactly `flags`, one of the five conventions."""

    b = e.b
    if cls_addr and flags == (_OBJ.meth_method | _OBJ.meth_fastcall | _OBJ.meth_keywords):
        for k, a in enumerate(args):
            b.store(a, b.add(e.scratch, 8 * k), ty=Ty.L)
        return check.not_none(b.call(
            meth,
            [(Ty.L, cself), (Ty.L, MirConst(cls_addr)), (Ty.L, e.scratch),
             (Ty.L, MirConst(len(args))), (Ty.L, MirConst(0))],
            ty=Ty.L,
        ))

    if flags in (_OBJ.meth_fastcall, _OBJ.meth_fastcall | _OBJ.meth_keywords):
        for k, a in enumerate(args):
            b.store(a, b.add(e.scratch, 8 * k), ty=Ty.L)
        cargs: list[tuple[Ty, MirValue]] = [(Ty.L, cself), (Ty.L, e.scratch), (Ty.L, MirConst(len(args)))]
        if flags != _OBJ.meth_fastcall:
            cargs.append((Ty.L, MirConst(0)))  # no keyword names
        return check.not_none(b.call(meth, cargs, ty=Ty.L))

    _c_stack_ok(e, otherwise)
    if flags == _OBJ.meth_o:
        return check.not_none(b.call(meth, [(Ty.L, cself), (Ty.L, args[0])], ty=Ty.L))
    check.state(flags == _OBJ.meth_noargs)
    return check.not_none(b.call(meth, [(Ty.L, cself), (Ty.L, MirConst(0))], ty=Ty.L))


@lowers(CallLruCache)
def _call_lru_cache(e: Emitter, op: CallLruCache) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    wrapper_val = b.copy(id(op.wrapper))
    key_obj = e.obj(op.args[2])
    exact = {'key': op.key_cls} if op.key_cls in (str, int) else None
    fast = check.not_none(emit_inline(
        _ll_lru_cache_hit_inline,
        b,
        {},
        [
            (wrapper_val, _LL_MTYPES['ptr']),
            (key_obj, _LL_MTYPES['ptr']),
            (e.tid, _LL_MTYPES['u64']),
        ],
        arch=e.arch,
        label_prefix=e.cont(),
        exact=exact,
    ))
    fast_blk = check.not_none(b.cur_block).label
    contended = e.cont(cold=True)
    done = e.cont()
    b.jnz(b.cmp('ceql', fast, 1, ty=Ty.W), contended, done)
    b.block(contended, cold=True)
    slow = check.not_none(b.call(
        e.helper('ll_lru_cache_hit_locked'),
        [(Ty.L, wrapper_val), (Ty.L, key_obj), (Ty.L, e.tid)],
        ty=Ty.L,
    ))
    slow_blk = check.not_none(b.cur_block).label
    b.jmp(done)
    b.block(done)
    res = b.tmp()
    b.emit(MirPhi(res, Ty.L, ((fast_blk, fast), (slow_blk, slow))))
    e.must(b.cmp('cnel', res, 0, ty=Ty.W), state)
    return b.sr_steal(res)


@lowers(CallC)
def _call_c(e: Emitter, op: CallC) -> MirValue | None:
    # CPython's CALL_BUILTIN_O / _FAST / _FAST_WITH_KEYWORDS and CALL_METHOD_DESCRIPTOR_O / _NOARGS / _FAST /
    # _FAST_WITH_KEYWORDS (docs/54). With a `target` the function, its convention and its self are the graph's and
    # there is one call. Without, they are read at the call, guard for guard: the callable's type - a method
    # descriptor with a receiver below it of exactly the descriptor's type, or a builtin function with nothing
    # below it - then its PyMethodDef's flags, which pick the convention. What the guards refuse is the callable's
    # vectorcall. The arguments are lent either way, and the result or NULL meets in one place.
    b = e.b
    if op.pure:
        pure_target = check.not_none(op.target)
        state = check.not_none(op.state)
        args = [e.obj(a) for a in op.args[2:]]
        cself: MirValue
        if op.bound_descr is not None:
            callee = e.obj(op.args[0])
            want_tp = _OBJ.cmethod_type_addr if pure_target.cls_addr else _OBJ.builtin_function_type_addr
            tp_ok = e.cont()
            b.jnz(b.cmp('ceql', _type(e, callee), MirConst(want_tp), ty=Ty.W), tp_ok, e.leave(state))
            b.block(tp_ok)
            ml_ok = e.cont()
            got_ml = b.load(b.add(callee, _OBJ.cfunction_ml_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', got_ml, MirConst(op.bound_ml), ty=Ty.W), ml_ok, e.leave(state))
            b.block(ml_ok)
            if not isinstance(op.args[1], Null):
                null_ok = e.cont()
                b.jnz(b.cmp('ceql', e.val(op.args[1]), b.sr_null(), ty=Ty.W), null_ok, e.leave(state))
                b.block(null_ok)
            cself = b.load(b.add(callee, _OBJ.cfunction_self_offset), ty=Ty.L)
        else:
            cself = e.obj(op.args[1]) if pure_target.self_addr is None else MirConst(pure_target.self_addr)
        for g_idx, g_types in op.arg_guards:
            g_tp = _type(e, args[g_idx])
            g_ok = e.cont()
            g_miss = e.leave(state)
            for ti, g_cls in enumerate(g_types):
                last = ti == len(g_types) - 1
                g_next = g_miss if last else e.cont()
                b.jnz(b.cmp('ceql', g_tp, MirConst(_GUARD_TYPE_ADDRS[g_cls]), ty=Ty.W), g_ok, g_next)
                if not last:
                    b.block(g_next)
            b.block(g_ok)
        res: MirValue
        if op.ll_helper is not None:
            res = check.not_none(b.call(
                e.helper(op.ll_helper),
                [(Ty.L, cself), *[(Ty.L, a) for a in args]],
                ty=Ty.L,
            ))
        else:
            res = _c_convention(
                e,
                pure_target.flags,
                e.fn(pure_target.meth),
                cself,
                args,
                e.leave(state),
                cls_addr=pure_target.cls_addr,
            )

        ok = e.cont()
        err = e.cont(cold=True)
        b.jnz_nonnull(res, ok, err)
        b.block(err, cold=True)
        if e.frameless is not None:
            e.emit_frameless_throw(op.instr, state)

        elif state.callee is not None:
            e.emit_pure_callee_raised(op.instr, state)

        else:
            exc = check.not_none(b.call(e.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
            e.call_out_aside(op.instr, state)
            b.call(e.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
            b.jmp(e.raised(op.instr, state))

        b.block(ok)
        return b.sr_steal(res)

    state, n_in, window = _window(e, op)
    nargs = op.instr.oparg
    args = [e.obj(a) for a in op.args[2:]]
    vectorcall = e.cont(cold=True)
    done = e.cont()
    target = op.target

    if target is not None:
        cself = e.obj(op.args[1]) if target.self_addr is None else MirConst(target.self_addr)
        if op.ll_helper is not None:
            res = check.not_none(b.call(
                e.helper(op.ll_helper),
                [(Ty.L, cself), *[(Ty.L, a) for a in args]],
                ty=Ty.L,
            ))
            ok = e.cont()
            b.jnz_nonnull(res, ok, e.raised(op.instr, state))
            b.block(ok)
            return _result(e, op, state, n_in, b.sr_steal(res), lent=True)

        if target.flags not in (_OBJ.meth_o, _OBJ.meth_noargs):
            # METH_FASTCALL / METH_METHOD direct C call never falls back to `vectorcall`: skip dead arm and `e.meet`.
            res = _c_convention(e, target.flags, e.fn(target.meth), cself, args, vectorcall, cls_addr=target.cls_addr)
            ok = e.cont()
            b.jnz_nonnull(res, ok, e.raised(op.instr, state))
            b.block(ok)
            return _result(e, op, state, n_in, b.sr_steal(res), lent=True)

        res = _c_convention(e, target.flags, e.fn(target.meth), cself, args, vectorcall, cls_addr=target.cls_addr)
        b.store(res, e.meet, ty=Ty.L)
        b.jmp(done)

    else:
        callee = e.obj(op.args[0])
        tp = _type(e, callee)
        below = e.val(op.args[1])
        ml_home, self_home = b.add(e.scratch, 64), b.add(e.scratch, 72)
        dispatch = e.cont()

        if op.method:
            is_descr, not_descr, has_self, right_type = e.cont(), e.cont(), e.cont(), e.cont()
            b.jnz(b.cmp('ceql', tp, _OBJ.method_descr_type_addr, ty=Ty.W), is_descr, not_descr)
            b.block(is_descr)
            b.jnz(b.cmp('ceql', below, b.sr_null(), ty=Ty.W), vectorcall, has_self)
            b.block(has_self)
            receiver = e.obj(op.args[1])
            wanted = b.load(b.add(callee, _OBJ.method_descr_type_offset), ty=Ty.L)
            b.jnz(b.cmp('ceql', _type(e, receiver), wanted, ty=Ty.W), right_type, vectorcall)
            b.block(right_type)
            b.store(b.load(b.add(callee, _OBJ.method_descr_method_offset), ty=Ty.L), ml_home, ty=Ty.L)
            b.store(receiver, self_home, ty=Ty.L)
            b.jmp(dispatch)
            b.block(not_descr)

        # a builtin function, or a bound builtin method, with nothing below it: its own self
        is_builtin = e.cont()
        b.jnz(b.cmp('ceql', tp, _OBJ.builtin_function_type_addr, ty=Ty.W), is_builtin, vectorcall)
        b.block(is_builtin)
        nothing_below = e.cont()
        b.jnz(b.cmp('ceql', below, b.sr_null(), ty=Ty.W), nothing_below, vectorcall)
        b.block(nothing_below)
        b.store(b.load(b.add(callee, _OBJ.cfunction_ml_offset), ty=Ty.L), ml_home, ty=Ty.L)
        b.store(b.load(b.add(callee, _OBJ.cfunction_self_offset), ty=Ty.L), self_home, ty=Ty.L)
        b.jmp(dispatch)

        b.block(dispatch)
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
            this = e.cont()
            other = e.cont() if at + 1 < len(conventions) else vectorcall
            b.jnz(b.cmp('ceql', flags, convention, ty=Ty.W), this, other)
            b.block(this)
            res = _c_convention(e, convention, meth, cself, args, vectorcall)
            b.store(res, e.meet, ty=Ty.L)
            b.jmp(done)
            if other is not vectorcall:
                b.block(other)

    b.block(vectorcall, cold=True)
    b.store(_lending(e, op, window), e.meet, ty=Ty.L)
    b.jmp(done)

    b.block(done)
    res = b.load(e.meet, ty=Ty.L)
    ok = e.cont()
    b.jnz_nonnull(res, ok, e.raised(op.instr, state))
    b.block(ok)
    return _result(e, op, state, n_in, b.sr_steal(res), lent=True)


# len(x) of exactly one of these: its length is a field of it, as the type's own sq_length / mp_length reads it
_SIZED = (
    (_OBJ.list_type_addr, _OBJ.var_size_offset),
    (_OBJ.tuple_type_addr, _OBJ.var_size_offset),
    (_OBJ.unicode_type_addr, _OBJ.unicode_length_offset),
    (_OBJ.dict_type_addr, _OBJ.dict_used_offset),
    (_OBJ.bytes_type_addr, _OBJ.var_size_offset),
    (_OBJ.bytearray_type_addr, _OBJ.var_size_offset),
)


@lowers(CallBuiltin)
def _call_builtin(e: Emitter, op: CallBuiltin) -> MirValue | None:
    # CPython's CALL_LEN, and the builtin classes and objects whose call is one step in C (docs/50, docs/55): the
    # callable the very builtin the plan names and nothing below it (object.__init__: its self below it), then the
    # step. The window is lent throughout; an error leaves it the frame's. The results - stack references - meet in
    # one place, the vectorcall's too, which is what a miss is.
    b = e.b
    if e.frameless is not None:
        state = check.not_none(op.state)
        if op.kind == 'object_init':
            return e.const(None)

        if op.kind == 'list_clear':
            rc_clr = check.not_none(b.call(
                e.helper('ll_list_clear_nofin'),
                [(Ty.L, e.obj(op.args[1])), (Ty.L, e.tid)],
                ty=Ty.W,
            ))
            clr_ok = e.cont()
            b.jnz(b.cmp('ceqw', rc_clr, 0, ty=Ty.W), clr_ok, e.leave(state))
            b.block(clr_ok)
            return e.const(None)

        if op.kind == 'weakref_call':
            return b.sr_steal(check.not_none(
                b.call(e.helper('paal_weakref_call'), [(Ty.L, e.obj(op.args[0]))], ty=Ty.L)))

        if op.kind in ('all', 'any'):
            truth_fl = check.not_none(b.call(
                e.helper('paal_builtin_all' if op.kind == 'all' else 'paal_builtin_any'),
                [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2]))],
                ty=Ty.W,
            ))
            ok_aa, err_aa = e.cont(), e.cont(cold=True)
            b.jnz(b.cmp('csltw', truth_fl, 0, ty=Ty.W), err_aa, ok_aa)
            b.block(err_aa, cold=True)
            e.emit_frameless_throw(op.instr, state)
            b.block(ok_aa)
            return e.bool_ref(truth_fl)

        if op.kind == 'bool1':
            truth_b = check.not_none(b.call(e.helper('PyObject_IsTrue'), [(Ty.L, e.obj(op.args[2]))], ty=Ty.W))
            ok_b, err_b = e.cont(), e.cont(cold=True)
            b.jnz(b.cmp('csltw', truth_b, 0, ty=Ty.W), err_b, ok_b)
            b.block(err_b, cold=True)
            e.emit_frameless_throw(op.instr, state)
            b.block(ok_b)
            return e.bool_ref(truth_b)

        if op.kind in ('list1', 'tuple1'):
            h_fl = 'paal_builtin_list' if op.kind == 'list1' else 'paal_builtin_tuple'
            built_fl = check.not_none(b.call(
                e.helper(h_fl), [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2]))], ty=Ty.L))
            ok_c, err_c = e.cont(), e.cont(cold=True)
            b.jnz_nonnull(built_fl, ok_c, err_c)
            b.block(err_c, cold=True)
            e.emit_frameless_throw(op.instr, state)
            b.block(ok_c)
            return b.sr_steal(built_fl)

        check.state(op.kind == 'len')
        arg = e.obj(op.args[2])
        tp = _type(e, arg)
        counted = e.cont()
        miss_len = e.leave(state)
        for idx_s, (type_addr, offset) in enumerate(_SIZED):
            hit = e.cont()
            other = miss_len if idx_s == len(_SIZED) - 1 else e.cont()
            b.jnz(b.cmp('ceql', tp, type_addr, ty=Ty.W), hit, other)
            b.block(hit)
            b.store(b.load(b.add(arg, offset), ty=Ty.L, atomic='relaxed'), e.scratch, ty=Ty.L)
            b.jmp(counted)
            if other is not miss_len:
                b.block(other)

        b.block(counted)
        boxed = check.not_none(b.call(
            e.helper('PyLong_FromSsize_t'), [(Ty.L, b.load(e.scratch, ty=Ty.L))], ty=Ty.L))
        made_len, err_len = e.cont(), e.cont(cold=True)
        b.jnz_nonnull(boxed, made_len, err_len)
        b.block(err_len, cold=True)
        e.emit_frameless_throw(op.instr, state)
        b.block(made_len)
        return b.sr_steal(boxed)

    state, n_in, window = _window(e, op)
    callee = e.obj(op.args[0])
    miss = e.cont(cold=True)
    done = e.cont()
    error = e.raised(op.instr, state)

    if not op.sure:
        same, as_planned = e.cont(), e.cont()
        # (a weakref called: an instance of exactly weakref.ref - a subclass could define __call__)
        is_it = _type(e, callee) if op.kind == 'weakref_call' else callee
        b.jnz(b.cmp('ceql', is_it, op.func_addr, ty=Ty.W), same, miss)
        b.block(same)
        nothing_below = b.cmp('ceql', e.val(op.args[1]), b.sr_null(), ty=Ty.W)
        if op.kind == 'object_init':
            b.jnz(nothing_below, miss, as_planned)
        else:
            b.jnz(nothing_below, as_planned, miss)

        b.block(as_planned)

    ref: MirValue
    if op.kind == 'len':
        arg = e.obj(op.args[2])
        tp = _type(e, arg)
        counted = e.cont()
        for type_addr, offset in _SIZED:
            hit, other = e.cont(), e.cont()
            b.jnz(b.cmp('ceql', tp, type_addr, ty=Ty.W), hit, other)
            b.block(hit)
            b.store(b.load(b.add(arg, offset), ty=Ty.L, atomic='relaxed'), e.scratch, ty=Ty.L)
            b.jmp(counted)
            b.block(other)

        # anything else: its own length, which may run a __len__
        size = check.not_none(b.call(e.helper('PyObject_Size'), [(Ty.L, arg)], ty=Ty.L))
        sized = e.cont()
        b.jnz(b.cmp('csltl', size, 0, ty=Ty.W), error, sized)
        b.block(sized)
        b.store(size, e.scratch, ty=Ty.L)
        b.jmp(counted)
        b.block(counted)
        boxed = check.not_none(b.call(
            e.helper('PyLong_FromSsize_t'), [(Ty.L, b.load(e.scratch, ty=Ty.L))], ty=Ty.L))
        made = e.cont()
        b.jnz_nonnull(boxed, made, error)
        b.block(made)
        ref = b.sr_steal(boxed)

    elif op.kind == 'bool1':
        # bool(x): PyObject_IsTrue, as bool's own constructor decides it (it may run a __bool__ or a __len__)
        truth = check.not_none(b.call(e.helper('PyObject_IsTrue'), [(Ty.L, e.obj(op.args[2]))], ty=Ty.W))
        decided = e.cont()
        b.jnz(b.cmp('csltw', truth, 0, ty=Ty.W), error, decided)
        b.block(decided)
        ref = e.bool_ref(truth)

    elif op.kind == 'weakref_new':
        # weakref.ref(x): what the class's __new__ does with one argument, its TypeError for an object that cannot
        # be referenced included
        made_ref = check.not_none(b.call(
            e.helper('PyWeakref_NewRef'), [(Ty.L, e.obj(op.args[2])), (Ty.L, MirConst(0))], ty=Ty.L))
        got = e.cont()
        b.jnz_nonnull(made_ref, got, error)
        b.block(got)
        ref = b.sr_steal(made_ref)

    elif op.kind == 'weakref_call':
        # r(): the referent or None (PyWeakref_GetRef: C, nothing runs)
        ref = b.sr_steal(check.not_none(b.call(e.helper('paal_weakref_call'), [(Ty.L, callee)], ty=Ty.L)))

    elif op.kind in ('all', 'any'):
        truth_aa = check.not_none(b.call(
            e.helper('paal_builtin_all' if op.kind == 'all' else 'paal_builtin_any'),
            [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2]))],
            ty=Ty.W,
        ))
        decided_aa = e.cont()
        b.jnz(b.cmp('csltw', truth_aa, 0, ty=Ty.W), error, decided_aa)
        b.block(decided_aa)
        ref = e.bool_ref(truth_aa)

    elif op.kind in ('sum1', 'sum2'):
        start_v: MirValue = e.obj(op.args[3]) if op.kind == 'sum2' else MirConst(0)
        summed = check.not_none(b.call(
            e.helper('paal_builtin_sum'),
            [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2])), (Ty.L, start_v)],
            ty=Ty.L,
        ))
        got_s = e.cont()
        b.jnz_nonnull(summed, got_s, error)
        b.block(got_s)
        ref = b.sr_steal(summed)

    elif op.kind in ('list1', 'tuple1', 'set1'):
        h_name = {'list1': 'paal_builtin_list', 'tuple1': 'paal_builtin_tuple', 'set1': 'paal_builtin_set'}[op.kind]
        built = check.not_none(b.call(
            e.helper(h_name),
            [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2]))],
            ty=Ty.L,
        ))
        got_c = e.cont()
        b.jnz_nonnull(built, got_c, error)
        b.block(got_c)
        ref = b.sr_steal(built)

    elif op.kind in ('min1', 'max1', 'min_key', 'max_key'):
        h_mm = 'paal_builtin_max' if op.kind.startswith('max') else 'paal_builtin_min'
        key_v: MirValue = e.obj(op.args[3]) if op.kind.endswith('_key') else MirConst(0)
        best = check.not_none(b.call(
            e.helper(h_mm),
            [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2])), (Ty.L, key_v)],
            ty=Ty.L,
        ))
        got_mm = e.cont()
        b.jnz_nonnull(best, got_mm, error)
        b.block(got_mm)
        ref = b.sr_steal(best)

    elif op.kind in ('list_sort', 'list_sort_key', 'list_sort_rev', 'list_sort_kr', 'list_sort_rk'):
        ls_key: MirValue = MirConst(0)
        ls_rev: MirValue = MirConst(0)
        if op.kind == 'list_sort_key':
            ls_key = e.obj(op.args[2])

        elif op.kind == 'list_sort_rev':
            ls_rev = e.obj(op.args[2])

        elif op.kind == 'list_sort_kr':
            ls_key = e.obj(op.args[2])
            ls_rev = e.obj(op.args[3])

        elif op.kind == 'list_sort_rk':
            ls_rev = e.obj(op.args[2])
            ls_key = e.obj(op.args[3])

        rc_sort = check.not_none(b.call(
            e.helper('paal_builtin_list_sort'),
            [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[1])), (Ty.L, ls_key), (Ty.L, ls_rev)],
            ty=Ty.W,
        ))
        sorted_ok = e.cont()
        b.jnz(b.cmp('csltw', rc_sort, 0, ty=Ty.W), error, sorted_ok)
        b.block(sorted_ok)
        ref = e.const(None)

    elif op.kind == 'list_clear':
        rc_clr_f = check.not_none(b.call(
            e.helper('ll_list_clear'),
            [(Ty.L, e.obj(op.args[1])), (Ty.L, e.tid)],
            ty=Ty.W,
        ))
        clr_ok_f = e.cont()
        b.jnz(b.cmp('csltw', rc_clr_f, 0, ty=Ty.W), error, clr_ok_f)
        b.block(clr_ok_f)
        ref = e.const(None)

    elif op.kind in ('sorted1', 'sorted_key', 'sorted_rev', 'sorted_kr', 'sorted_rk'):
        sd_key: MirValue = MirConst(0)
        sd_rev: MirValue = MirConst(0)
        if op.kind == 'sorted_key':
            sd_key = e.obj(op.args[3])

        elif op.kind == 'sorted_rev':
            sd_rev = e.obj(op.args[3])

        elif op.kind == 'sorted_kr':
            sd_key = e.obj(op.args[3])
            sd_rev = e.obj(op.args[4])

        elif op.kind == 'sorted_rk':
            sd_rev = e.obj(op.args[3])
            sd_key = e.obj(op.args[4])

        sd_res = check.not_none(b.call(
            e.helper('paal_builtin_sorted'),
            [(Ty.L, e.tstate), (Ty.L, e.obj(op.args[2])), (Ty.L, sd_key), (Ty.L, sd_rev)],
            ty=Ty.L,
        ))
        got_sd = e.cont()
        b.jnz_nonnull(sd_res, got_sd, error)
        b.block(got_sd)
        ref = b.sr_steal(sd_res)

    else:
        # object.__init__(self) with no arguments: it accepts and does nothing
        check.state(op.kind == 'object_init')
        ref = e.const(None)

    b.store(ref, e.meet, ty=Ty.L)
    b.jmp(done)

    if not op.sure:
        b.block(miss, cold=True)
        res = _lending(e, op, window)
        called = e.cont(cold=True)
        b.jnz_nonnull(res, called, error)
        b.block(called, cold=True)
        b.store(b.sr_steal(res), e.meet, ty=Ty.L)
        b.jmp(done)

    b.block(done)
    return _result(e, op, state, n_in, b.load(e.meet, ty=Ty.L), lent=True)


@lowers(CallRecord)
def _call_record(e: Emitter, op: CallRecord) -> MirValue | None:
    # A record made in place: a NamedTuple (docs/86), a dataclass (docs/87). The callable is the planned class - by
    # identity, with nothing below it - at the planned version, so its `__new__` (its `__init__`) is the planned
    # function; the runtime checks that function is still what it was made as (a NamedTuple's namespace's
    # `_tuple_new`, through the site's cell - which the first execution fills) and builds the instance from the
    # window's fields. Anything that does not hold is the callable's vectorcall. The window is lent throughout; an
    # error leaves it the frame's.
    b = e.b
    ctor = op.ctor

    if op.pure:
        state = check.not_none(op.state)
        callee = e.obj(op.args[0])
        miss = e.leave(state)
        current, handled, made = e.cont(), e.cont(), e.cont()
        err = e.cont(cold=True)
        version = b.load_u32(b.add(callee, _TYPE['version_offset']), atomic='relaxed')
        b.jnz(b.cmp('ceqw', version, ctor.version, ty=Ty.W), current, miss)
        b.block(current)

        if ctor.meta_addr:
            its, as_it_was = e.cont(), e.cont()
            b.jnz(b.cmp('ceql', _type(e, callee), ctor.meta_addr, ty=Ty.W), its, miss)
            b.block(its)
            meta_version = b.load_u32(b.copy(ctor.meta_addr + _TYPE['version_offset']), atomic='relaxed')
            b.jnz(b.cmp('ceqw', meta_version, ctor.meta_version, ty=Ty.W), as_it_was, miss)
            b.block(as_it_was)

        for k, arg in enumerate(op.args[2:]):
            b.store(e.val(arg), b.add(e.scratch, 8 * k), ty=Ty.L)

        if ctor.kind == 'dataclass':
            res = check.not_none(b.call(
                e.helper('paal_new_dataclass'),
                [(Ty.L, e.tstate), (Ty.L, callee), (Ty.L, e.scratch), (Ty.L, MirConst(ctor.nfields)),
                 (Ty.L, MirConst(ctor.stores_addr)), (Ty.L, MirConst(ctor.new_fn_addr)),
                 (Ty.L, MirConst(ctor.new_code_addr)), (Ty.L, MirConst(ctor.cell_addr))],
                ty=Ty.L))

        else:
            res = check.not_none(b.call(
                e.helper('paal_new_tuple_record'),
                [(Ty.L, e.tstate), (Ty.L, callee), (Ty.L, e.scratch), (Ty.L, MirConst(ctor.nfields)),
                 (Ty.L, MirConst(ctor.new_fn_addr)), (Ty.L, MirConst(ctor.new_code_addr)), (Ty.L, MirConst(op.cell))],
                ty=Ty.L))

        b.jnz(b.cmp('ceql', res, 1, ty=Ty.W), miss, handled)
        b.block(handled)
        b.jnz_nonnull(res, made, err)
        b.block(err, cold=True)

        if e.frameless is not None:
            e.emit_frameless_throw(op.instr, state)

        elif state.callee is not None:
            e.emit_pure_callee_raised(op.instr, state)

        else:
            exc = check.not_none(b.call(e.helper('PyErr_GetRaisedException'), [], ty=Ty.L))
            e.call_out_aside(op.instr, state)
            b.call(e.helper('PyErr_SetRaisedException'), [(Ty.L, exc)], ty=None)
            b.jmp(e.raised(op.instr, state))

        b.block(made)
        return b.sr_steal(res)

    state, n_in, window = _window(e, op)  # (the allocation may collect: the window is the frame's meanwhile)
    callee = e.obj(op.args[0])
    miss = e.cont(cold=True)
    done = e.cont()
    error = e.raised(op.instr, state)
    same, alone, current, handled, made = (e.cont() for _ in range(5))
    b.jnz(b.cmp('ceql', callee, ctor.type_addr, ty=Ty.W), same, miss)
    b.block(same)
    b.jnz(b.cmp('ceql', e.val(op.args[1]), b.sr_null(), ty=Ty.W), alone, miss)
    b.block(alone)
    version = b.load_u32(b.add(callee, _TYPE['version_offset']), atomic='relaxed')
    b.jnz(b.cmp('ceqw', version, ctor.version, ty=Ty.W), current, miss)
    b.block(current)
    if ctor.meta_addr:
        # (a class of another metaclass than `type`: that metaclass, still, and as it was - with no `__call__` of
        # its own, so that calling the class is `type`'s call of it)
        its, as_it_was = e.cont(), e.cont()
        b.jnz(b.cmp('ceql', _type(e, callee), ctor.meta_addr, ty=Ty.W), its, miss)
        b.block(its)
        meta_version = b.load_u32(b.copy(ctor.meta_addr + _TYPE['version_offset']), atomic='relaxed')
        b.jnz(b.cmp('ceqw', meta_version, ctor.meta_version, ty=Ty.W), as_it_was, miss)
        b.block(as_it_was)

    if ctor.kind == 'dataclass':
        # (object's allocation, then each of the generated `__init__`'s stores, as planned: paal_new_dataclass -
        # which asks that the function still runs the code it was read as, and that the frozen form's cell still
        # holds `object`)
        res = check.not_none(b.call(
            e.helper('paal_new_dataclass'),
            [(Ty.L, e.tstate), (Ty.L, callee), (Ty.L, b.add(window, 16)), (Ty.L, MirConst(ctor.nfields)),
             (Ty.L, MirConst(ctor.stores_addr)), (Ty.L, MirConst(ctor.new_fn_addr)),
             (Ty.L, MirConst(ctor.new_code_addr)), (Ty.L, MirConst(ctor.cell_addr))],
            ty=Ty.L))

    else:
        res = check.not_none(b.call(
            e.helper('paal_new_tuple_record'),
            [(Ty.L, e.tstate), (Ty.L, callee), (Ty.L, b.add(window, 16)), (Ty.L, MirConst(ctor.nfields)),
             (Ty.L, MirConst(ctor.new_fn_addr)), (Ty.L, MirConst(ctor.new_code_addr)), (Ty.L, MirConst(op.cell))],
            ty=Ty.L))

    b.jnz(b.cmp('ceql', res, 1, ty=Ty.W), miss, handled)  # (1: not handled - nothing was done)
    b.block(handled)
    b.jnz_nonnull(res, made, error)
    b.block(made)
    b.store(b.sr_steal(res), e.meet, ty=Ty.L)
    b.jmp(done)

    b.block(miss, cold=True)
    called = e.cont(cold=True)
    other = _lending(e, op, window)
    b.jnz_nonnull(other, called, error)
    b.block(called, cold=True)
    b.store(b.sr_steal(other), e.meet, ty=Ty.L)
    b.jmp(done)

    b.block(done)
    return _result(e, op, state, n_in, b.load(e.meet, ty=Ty.L), lent=True)


@lowers(CheckBreaker)
def _check_breaker(e: Emitter, op: CheckBreaker) -> MirValue | None:
    # What ends the interpreter's CALL (_CHECK_PERIODIC), and where a debugger arrives in a running frame (docs/41,
    # docs/72): one compare of the whole breaker word with the version this code was entered at. Where they differ
    # and it is the version that moved, the frame's code is instrumented now and the interpreter goes on, at the
    # next instruction. Otherwise something is pending - a signal's handler, the collector, a stop-the-world: it
    # runs here, with the frame in order as it stands after the call, and what it raises is raised at the CALL.
    b = e.b
    state = check.not_none(op.state)
    breaker = b.load(b.add(e.tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
    cont = e.cont()
    leave = e.leave(state)
    if e.frameless is not None or (state.callee is None and state.pending):
        b.jnz(b.cmp('cnel', breaker, e.entry_breaker, ty=Ty.W), leave, cont)
        b.block(cont)
        return None

    moved, pending, checked = e.cont(cold=True), e.cont(cold=True), e.cont(cold=True)
    b.jnz(b.cmp('cnel', breaker, e.entry_breaker, ty=Ty.W), moved, cont)
    b.block(moved, cold=True)
    version = b.and_(breaker, ~_OBJ.eval_events_mask)
    b.jnz(b.cmp('cnel', version, e.entry_breaker, ty=Ty.W), leave, pending)
    b.block(pending, cold=True)
    made = e.call_out_aside(op.instr, state)
    # 0: the pending work raised; 2: monitoring now wants this frame's events; 1: go on
    went = check.not_none(b.call(e.helper('paal_check_pending'), [(Ty.L, e.tstate)], ty=Ty.L))
    b.jnz_nonnull(went, checked, e.raised(op.instr, state))
    b.block(checked, cold=True)
    for form in made:
        b.sr_close(form)
    b.jnz(b.cmp('ceql', went, 2, ty=Ty.W), leave, cont)
    b.block(cont)
    return None
