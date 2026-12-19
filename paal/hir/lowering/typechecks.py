"""
Type-predicate and weakref lowering rules (`TypeOf`, `IsInstance*`, `IsSubclass*`, `WeakrefGet`, `WeakrefNew`).

Extracted from `calls.py` so runtime type-check caching strategies (ABC packed counter cache, leaf plain-class
global cache, single-class pair cache, and 4-word LRU site cache) live in one focused module.
"""
import ctypes as ct

from ... import _rt
from ...llpy.lib.typechecks import _CACHE_HASH_MUL as _PLAIN_CLASS_HASH_MUL
from ...llpy.lib.typechecks import INST_NO_ADDR as _INST_NO_ADDR
from ...llpy.lib.typechecks import INST_SHIFT as _INST_SHIFT
from ...llpy.lib.typechecks import INST_YES_ADDR as _INST_YES_ADDR
from ...llpy.lib.typechecks import PLAIN_CLASS_CACHE_ADDR as _PLAIN_CLASS_CACHE_ADDR
from ...llpy.lib.typechecks import PLAIN_CLASS_SHIFT as _PLAIN_CLASS_SHIFT
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import IsInstance
from ..ir.ops import IsInstanceKnown
from ..ir.ops import IsSubclass
from ..ir.ops import IsSubclassKnown
from ..ir.ops import TypeOf
from ..ir.ops import WeakrefGet
from ..ir.ops import WeakrefNew
from ..ir.values import Value
from .rules import Emitter
from .rules import lowers


##


_TYPE = _rt.get_type_layout()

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


##
# Remembered isinstance fast-path strategies


def _remembered_abc(
        e: Emitter,
        obj: MirValue,
        tp: MirValue,
        cls_val: Value,
        counter_addr: int,
        yes: str,
        asked: str,
        done: str,
) -> MirValue:
    """Single-word atomic packed `(abc_counter << 32) | tp_version_tag` against 3 site words `[yes0, no0, no1]`."""

    b = e.b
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


def _remembered_leaf_plain(
        e: Emitter,
        obj: MirValue,
        tp: MirValue,
        cls_val: Value,
        exact_types: tuple[type, ...],
        yes: str,
        done: str,
) -> MirValue:
    """
    Subclass-free target classes: verify no heap target gained subclasses, then probe the process-wide direct-mapped
    plain-`__class__` cache (`PLAIN_CLASS_CACHE_ADDR`).
    """

    b = e.b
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
        no,
        asked_cold,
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
        e.helper('ll_isinstance_remembered'),
        [(Ty.L, obj), (Ty.L, cls)],
        ty=Ty.W,
    ))


def _remembered_pair_cache(
        e: Emitter,
        obj: MirValue,
        tp: MirValue,
        cls_val: Value,
        target_cls: type,
        yes: str,
        done: str,
) -> MirValue:
    """
    Single non-leaf plain class: probe the lock-free 1024-entry `(tp_ver << 32) | cls_ver` direct-mapped cache
    (`INST_YES_ADDR` / `INST_NO_ADDR`) with zero site words and zero thrashing across 100+ subclasses.
    """

    b = e.b
    no = e.cont()
    asked_cold = e.cont(cold=True)
    tv = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
    cv = b.load_u32(b.add(b.copy(id(target_cls)), _TYPE['version_offset']), atomic='relaxed')
    tv_ok, cv_ok, chk_no = e.cont(), e.cont(), e.cont()
    b.jnz(b.cmp('cnel', tv, 0, ty=Ty.W), tv_ok, asked_cold)
    b.block(tv_ok)
    b.jnz(b.cmp('cnel', cv, 0, ty=Ty.W), cv_ok, asked_cold)
    b.block(cv_ok)

    key = b.or_(b.shl(tv, 32), cv)
    off = b.shl(b.shr(b.mul(key, b.copy(_PLAIN_CLASS_HASH_MUL)), _INST_SHIFT), 3)
    b.jnz(
        b.cmp('ceql', b.load(b.add(b.copy(_INST_YES_ADDR), off), ty=Ty.L, atomic='relaxed'), key, ty=Ty.W),
        yes,
        chk_no,
    )
    b.block(chk_no)
    b.jnz(
        b.cmp('ceql', b.load(b.add(b.copy(_INST_NO_ADDR), off), ty=Ty.L, atomic='relaxed'), key, ty=Ty.W),
        no,
        asked_cold,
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
        e.helper('ll_isinstance_pair_cache'),
        [(Ty.L, obj), (Ty.L, cls)],
        ty=Ty.W,
    ))


def _remembered_site4(
        e: Emitter,
        obj: MirValue,
        tp: MirValue,
        cls_val: Value,
        *,
        had_exact_types: bool,
        yes: str,
        asked: str,
        done: str,
) -> MirValue:
    """4-word 2-NO + 2-YES (or 2-NO + 1-subclass-YES) LRU site cache backed by `ll_isinstance_site4`."""

    b = e.b
    words = e.site_words(4, _NO_VERSION)
    version = b.load_u32(b.add(tp, _TYPE['version_offset']), atomic='relaxed')
    at = b.copy(words)

    if had_exact_types:
        chk_no1, chk_yes_sub, no = e.cont(), e.cont(), e.cont()
        b.jnz(b.cmp('ceql', b.load(at, ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), no, chk_no1)
        b.block(chk_no1)
        b.jnz(b.cmp('ceql', b.load(b.add(at, 8), ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), no, chk_yes_sub)
        b.block(chk_yes_sub)
        b.jnz(b.cmp('ceql', b.load(b.add(at, 16), ty=Ty.L, atomic='relaxed'), version, ty=Ty.W), yes, asked)
    else:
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
        e.helper('ll_isinstance_site4'),
        [(Ty.L, obj), (Ty.L, cls), (Ty.L, at)],
        ty=Ty.W,
    ))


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
    `isinstance`'s answer where it is to be had without running Python: dispatches between ABC site cache,
    exact-type direct checks + leaf/pair global caches, 4-word LRU site cache, or uncached `ob_type == cls`.
    """

    b = e.b
    tp = b.load(b.add(obj, _TYPE['ob_type_offset']), ty=Ty.L)
    yes, asked = e.cont(), e.cont()

    if abc_cached and (counter_addr := _rt.abc_counter_addr()):
        return _remembered_abc(e, obj, tp, cls_val, counter_addr, yes, asked, done)

    if cached:
        if exact_types:
            for c in exact_types:
                nxt = e.cont()
                b.jnz(b.cmp('ceql', tp, id(c), ty=Ty.W), yes, nxt)
                b.block(nxt)

            if all(_is_leaf_exact_type(c) for c in exact_types):
                return _remembered_leaf_plain(e, obj, tp, cls_val, exact_types, yes, done)

            if len(exact_types) == 1 and type(exact_types[0]) is type:
                return _remembered_pair_cache(e, obj, tp, cls_val, exact_types[0], yes, done)

        return _remembered_site4(
            e,
            obj,
            tp,
            cls_val,
            had_exact_types=bool(exact_types),
            yes=yes,
            asked=asked,
            done=done,
        )

    cls = e.obj(cls_val)
    b.jnz(b.cmp('ceql', tp, cls, ty=Ty.W), yes, asked)
    b.block(yes)
    b.store(1, e.meet_w, ty=Ty.W)
    b.jmp(done)
    b.block(asked)
    return check.not_none(b.call(
        e.helper('ll_isinstance_remembered'),
        [(Ty.L, obj), (Ty.L, cls)],
        ty=Ty.W,
    ))


##
# Lowering rules


@lowers(TypeOf)
def _type_of(e: Emitter, op: TypeOf) -> MirValue | None:
    b = e.b
    return b.sr_new(b.load(b.add(e.obj(op.args[0]), _TYPE['ob_type_offset']), ty=Ty.L))


@lowers(IsInstance)
def _is_instance(e: Emitter, op: IsInstance) -> MirValue | None:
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
        answer = check.not_none(b.call(e.helper('ll_isinstance'), [(Ty.L, obj), (Ty.L, cls)], ty=Ty.W))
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
        e.helper('ll_issubclass_remembered'),
        [(Ty.L, derived), (Ty.L, cls)],
        ty=Ty.W,
    ))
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
    answer = check.not_none(b.call(e.helper('ll_issubclass'), [(Ty.L, derived), (Ty.L, cls)], ty=Ty.W))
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
        e.helper('ll_issubclass_remembered'),
        [(Ty.L, derived), (Ty.L, cls)],
        ty=Ty.W,
    ))
    e.must(b.cmp('csgew', remembered, 0, ty=Ty.W), state)
    return b.cmp('cnew', remembered, 0, ty=Ty.W)


@lowers(WeakrefGet)
def _weakref_get(e: Emitter, op: WeakrefGet) -> MirValue | None:
    b = e.b
    return b.sr_steal(check.not_none(b.call(
        e.helper('ll_weakref_call'),
        [(Ty.L, e.obj(op.args[0]))],
        ty=Ty.L,
    )))


@lowers(WeakrefNew)
def _weakref_new(e: Emitter, op: WeakrefNew) -> MirValue | None:
    b = e.b
    state = check.not_none(op.state)
    ref = check.not_none(b.call(
        e.helper('PyWeakref_NewRef'),
        [(Ty.L, e.obj(op.args[0])), (Ty.L, MirConst(0))],
        ty=Ty.L,
    ))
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
