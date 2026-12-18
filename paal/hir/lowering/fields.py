"""Instance field load (`LoadField`) and watched global read (`ReadGlobal`) lowering."""
import typing as ta

from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.layout import object_layout
from ...mir.nodes import Const as MirConst
from ...mir.nodes import Phi as MirPhi
from ...mir.nodes import Temp
from ...mir.nodes import Ty
from ...mir.nodes import Value as MirValue
from ...utils import check
from ..ir.ops import LoadField
from ..ir.ops import ReadGlobal
from ..ir.states import FrameState


if ta.TYPE_CHECKING:
    from .mirlowering import Lowerer


##


_OBJ = object_layout()
_WATCHED_WORD = 3 * 8  # where in a global cell the watched word is (PaalGlobalCell.ref)


def _emit_managed_dict_fallback(
        lo: Lowerer,
        op: LoadField,
        obj: MirValue,
        state: FrameState,
        home: Temp,
        done: str,
        absent_lbl: str,
        empty_lbl: str,
) -> MirValue | None:
    b = lo.b
    inline_ok = lo.cont()
    slow_dict = lo.cont(cold=True)
    valid = b.load(b.add(obj, op.valid_offset), ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(valid, inline_ok, slow_dict)
    b.block(slow_dict, cold=True)
    fb_arg: MirValue = b.copy(id(op.default)) if op.has_default else MirConst(0)
    dres = check.not_none(b.call(
        lo.helper('ll_load_managed_dict'),
        [(Ty.L, obj), (Ty.L, b.copy(id(op.attr))), (Ty.L, fb_arg), (Ty.L, b.tid)],
        ty=Ty.L,
    ))
    miss_lbl = lo.leave(state)
    dres_ok = lo.cont(cold=True)
    b.jnz_nonnull(dres, dres_ok, miss_lbl)
    b.block(dres_ok, cold=True)
    if op.has_default:
        b.store(b.sr_steal(dres), home, ty=Ty.L)
        b.jmp(done)
    else:
        dict_hit = lo.cont(cold=True)
        absent_tgt = (
            absent_lbl if op.landing is not None else
            (empty_lbl if (op.cold_attr and lo.frameless is None) else miss_lbl)
        )
        b.jnz(b.cmp('ceql', dres, 1, ty=Ty.W), absent_tgt, dict_hit)
        b.block(dict_hit, cold=True)
        b.store(b.sr_steal(dres), home, ty=Ty.L)
        b.jmp(done)

    b.block(inline_ok)
    if op.keys_version and op.cls is not None:
        keys = b.load(b.copy(id(op.cls) + _OBJ.heaptype_cached_keys_offset), ty=Ty.L)
        keys_version = b.load_u32(b.add(keys, _OBJ.dictkeys_version_offset), atomic='relaxed')
        lo.must(b.cmp('ceqw', keys_version, op.keys_version, ty=Ty.W), state)
        b.store(b.sr_new(b.copy(id(op.default))), home, ty=Ty.L)
        b.jmp(done)
        b.block(done)
        return b.load(home, ty=Ty.L)

    return None


def _emit_load_field_cold_attr(
        lo: Lowerer,
        op: LoadField,
        obj: MirValue,
        slot: MirValue,
        value: MirValue,
        state: FrameState,
        home: Temp,
        done: str,
        empty_lbl: str,
) -> MirValue:
    # Non-data descriptor caching into this inline slot (e.g. @cached_property, @dispatch.method):
    # fast path hits populated slot; cold empty-slot miss runs PyObject_GetAttr without deopting.
    b = lo.b
    cold_instr = check.not_none(op.cold_instr)
    there = lo.cont()
    b.jnz(b.cmp('cnel', value, 0, ty=Ty.W), there, empty_lbl)
    b.block(empty_lbl, cold=True)
    made = lo._order_frame(state)  # noqa: SLF001
    b.set_instr_ptr(cold_instr.offset)
    got = check.not_none(b.call(
        lo.helper('PyObject_GetAttr'),
        [(Ty.L, obj), (Ty.L, b.copy(id(op.cold_attr)))],
        ty=Ty.L,
    ))
    got_ok = lo.cont(cold=True)
    b.jnz_nonnull(got, got_ok, lo.raised(cold_instr, state))
    b.block(got_ok, cold=True)
    left, chk_brk, back = lo.cont(cold=True), lo.cont(cold=True), lo.cont(cold=True)
    frame_obj = b.load(b.add(b.frame, _OBJ.frame_frame_obj_offset), ty=Ty.L)
    b.jnz_nonnull(frame_obj, left, chk_brk)
    b.block(chk_brk, cold=True)
    breaker = b.load(b.add(lo.tstate, _OBJ.tstate_eval_breaker_offset), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('cnel', breaker, lo.entry_breaker, ty=Ty.W), left, back)
    b.block(left, cold=True)
    lo.emit_unlock_all_array_locks()
    lo.materialize_viter_slots(state)
    lo._close_owned_vrs(state)  # noqa: SLF001
    for v in state.drops:
        b.sr_xclose(lo.val(v))
    top_depth = len(state.stack) - 1
    top_slot = lo.slot(lo.nlp + top_depth)
    b.sr_xclose(b.load(top_slot, ty=Ty.L))
    b.store(b.sr_steal(got), top_slot, ty=Ty.L)
    if op.cold_method_form:
        b.store(b.sr_null(), lo.slot(lo.nlp + top_depth + 1), ty=Ty.L)
        lo._set_sp(top_depth + 2)  # noqa: SLF001
    else:
        lo._set_sp(top_depth + 1)  # noqa: SLF001

    b.set_instr_ptr(op.cold_next_offset)
    b.ret(DEOPT_SENTINEL)
    b.block(back, cold=True)
    lo.emit_deps_cold_check(left)
    for form in made:
        b.sr_close(form)
    b.store(b.sr_steal(got), home, ty=Ty.L)
    b.jmp(done)
    b.block(there)
    found = b.sr_try_new_compare(slot, value, strong=True, owner=obj)
    lo.must(b.cmp('cnel', found, 0, ty=Ty.W), state)
    b.store(found, home, ty=Ty.L)
    b.jmp(done)
    b.block(done)
    return b.load(home, ty=Ty.L)


def emit_load_field(lo: Lowerer, op: LoadField) -> MirValue:
    """
    CPython's LOAD_ATTR_INSTANCE_VALUE / LOAD_ATTR_SLOT past the type's guard: the values inline still,
    the value there, and a reference to it taken unless another thread replaced it meanwhile. When inline
    values overflowed to a materialized managed dict (`valid == 0`), probe it cold via pure C without deopt.
    """

    b = lo.b
    state = check.not_none(op.state)
    obj = lo.obj(op.args[0])
    use_managed_fb = op.managed_dict and op.valid_offset > 0 and bool(op.attr)
    absent_lbl = lo.cont(cold=True) if op.landing is not None else ''
    empty_lbl = lo.cont(cold=True) if op.cold_attr else ''
    done = ''
    home: Temp | None = None

    if use_managed_fb:
        home = check.not_none(lo._default_home)  # noqa: SLF001
        done = lo.cont()
        early = _emit_managed_dict_fallback(lo, op, obj, state, home, done, absent_lbl, empty_lbl)
        if early is not None:
            return early
    elif op.valid_offset:
        lo.must(b.load(b.add(obj, op.valid_offset), ty=Ty.W, op='loadub', atomic='relaxed'), state)

    slot = b.add(obj, op.offset)
    value = b.load(slot, ty=Ty.L, op='ldarl')
    if op.landing is not None:
        # the slot empty, under a handler whose body is all an absent attribute comes to: gone on with there
        there = lo.cont()
        b.jnz(b.cmp('cnel', value, 0, ty=Ty.W), there, absent_lbl)
        b.block(absent_lbl, cold=True)
        lo.land(op.landing, state)
        b.block(there)

    if op.has_default:
        # the slot empty: this instance never set the attribute, and the class's plain value of the name -
        # its place on the type held by the type's guard - is the read's answer (docs/52)
        home = check.not_none(lo._default_home)  # noqa: SLF001
        if not use_managed_fb:
            done = lo.cont()
        there, empty = lo.cont(), lo.cont(cold=True)
        b.jnz(b.cmp('cnel', value, 0, ty=Ty.W), there, empty)
        b.block(empty, cold=True)
        b.store(b.sr_new(b.copy(id(op.default))), home, ty=Ty.L)
        b.jmp(done)
        b.block(there)
        found = b.sr_try_new_compare(slot, value, strong=True, owner=obj)
        lo.must(b.cmp('cnel', found, 0, ty=Ty.W), state)
        b.store(found, home, ty=Ty.L)
        b.jmp(done)
        b.block(done)
        return b.load(home, ty=Ty.L)

    if op.cold_attr and lo.frameless is None:
        home = check.not_none(lo._default_home)  # noqa: SLF001
        if not use_managed_fb:
            done = lo.cont()
        return _emit_load_field_cold_attr(lo, op, obj, slot, value, state, home, done, empty_lbl)

    if op.landing is None:
        lo.must(b.cmp('cnel', value, 0, ty=Ty.W), state)
    # (a counted reference always: the value is held where no collector looks)
    found = b.sr_try_new_compare(slot, value, strong=True, owner=obj)
    lo.must(b.cmp('cnel', found, 0, ty=Ty.W), state)
    if use_managed_fb:
        b.store(found, check.not_none(home), ty=Ty.L)
        b.jmp(done)
        b.block(done)
        return b.load(check.not_none(home), ty=Ty.L)
    return found


##
# Watched global cell read


def _emit_inline_refill(
        lo: Lowerer,
        op: ReadGlobal,
        state: FrameState,
        cell: int,
        empty: str,
        read: str,
        miss: str,
) -> None:
    b = lo.b
    b.block(empty, cold=True)
    made = lo._order_frame(state)  # noqa: SLF001
    b.call(
        lo.helper('paal_global_watch_refill_in'),
        [
            (Ty.L, b.copy(id(op.globals))),
            (Ty.L, b.copy(id(op.builtins))),
            (Ty.L, MirConst(id(op.global_name))),
            (Ty.L, MirConst(cell)),
        ],
        ty=None,
    )
    for form in made:
        b.sr_close(form)  # (the stack's machine numbers stay machine numbers)
    b.jnz(b.cmp('cnel', b.load(b.copy(cell + _WATCHED_WORD), ty=Ty.L, op='ldarl'), 0, ty=Ty.W), read, miss)


def _read_global_compact(
        lo: Lowerer,
        op: ReadGlobal,
        state: FrameState,
        cell: int,
        miss: str,
) -> MirValue:
    # Fast-path immortal globals (small ints, None, True, False, interned strings) inline in 2 instructions
    # with zero stack home; delegate deferred/counted reads to compact `ll_read_global_cell`.
    b = lo.b
    inline_refill = state.callee is None and lo.frameless is None and lo._is_compact  # noqa: SLF001
    read = lo.cont() if inline_refill else ''
    fast_imm, slow_cell, chk_nz, taken, done = (
        lo.cont(), lo.cont(cold=True), lo.cont(cold=True), lo.cont(cold=True), lo.cont(),
    )
    if inline_refill:
        b.jmp(read)
        b.block(read)
    word_addr = b.copy(cell + _WATCHED_WORD)
    word = b.load(word_addr, ty=Ty.L, op='ldarl')
    b.jnz(b.cmp('ceql', b.and_(word, 3), 1, ty=Ty.W), fast_imm, slow_cell)
    b.block(fast_imm)
    imm_ref = b.sub(word, 1)
    b.jmp(done)
    b.block(slow_cell, cold=True)
    if inline_refill:
        empty = lo.cont(cold=True)
        b.jnz(b.cmp('cnel', word, 0, ty=Ty.W), chk_nz, empty)
        _emit_inline_refill(lo, op, state, cell, empty, read, miss)
    else:
        b.jnz(b.cmp('cnel', word, 0, ty=Ty.W), chk_nz, miss)
    b.block(chk_nz, cold=True)
    slow_ref = check.not_none(b.call(
        lo.helper('ll_read_global_cell'),
        [(Ty.L, word_addr), (Ty.L, word), (Ty.L, b.tid)],
        ty=Ty.L,
    ))
    b.jnz_nonnull(slow_ref, taken, miss)
    b.block(taken, cold=True)
    b.jmp(done)
    b.block(done)
    out = b.tmp()
    b.emit(MirPhi(out, Ty.L, ((fast_imm, imm_ref), (taken, slow_ref))))
    return out


def emit_read_global(lo: Lowerer, op: ReadGlobal) -> MirValue:
    """
    The cell's watched word (docs/55): the name's value, with its kind in the two low bits from when the cell
    filled. A reference that is this code's own is taken whichever kind - the value is held where no collector
    looks. Deferred (3: a function, a class, a module): counted, once its deferred bit is seen to stand (the
    interpreter's shutdown clears it). Immortal (1): nothing to count. Any other object (0): try-incref-compare
    against the word itself, which fails if the name was rebound under the increment. Anything else - the word
    empty, most of all - is the interpreter's read, with the word refilled on the way out.
    """

    b = lo.b
    cell = lo._body_cell[op]  # noqa: SLF001
    state = check.not_none(op.state)
    miss = lo.leave_with_refill(state, id(op.globals), id(op.builtins), id(op.global_name), cell)

    if lo.can_resolve_helper('ll_read_global_cell'):
        return _read_global_compact(lo, op, state, cell, miss)

    home = check.not_none(lo._default_home)  # noqa: SLF001
    read, filled, deferred, other, still, immortal, counted, taken, done = (lo.cont() for _ in range(9))
    empty = lo.cont(cold=True) if (state.callee is None and lo.frameless is None) else miss
    b.jmp(read)
    b.block(read)
    word = b.load(b.copy(cell + _WATCHED_WORD), ty=Ty.L, op='ldarl')
    b.jnz(b.cmp('cnel', word, 0, ty=Ty.W), filled, empty)
    if state.callee is None and lo.frameless is None:
        # The word empty: the name was rebound since it filled (a global the program keeps assigning empties it each
        # time). Filled again here - a call that runs no Python, but may wait for a dict's lock: the frame's stack
        # in its slots first - and read again; a name the watcher will not take stays empty, and that is a leave.
        _emit_inline_refill(lo, op, state, cell, empty, read, miss)

    b.block(filled)
    kind = b.and_(word, 3)
    b.jnz(b.cmp('cnel', kind, 3, ty=Ty.W), other, deferred)
    b.block(deferred)
    obj = b.sub(word, 3)
    bits = b.load(b.add(obj, _OBJ.ob_gc_bits_offset), ty=Ty.W, op='loadub')
    b.jnz(b.and_(bits, _OBJ.gc_bits_deferred, ty=Ty.W), still, miss)
    b.block(still)
    b.incref(obj)
    b.store(obj, home, ty=Ty.L)
    b.jmp(done)
    b.block(other)
    b.jnz(b.cmp('ceql', kind, 1, ty=Ty.W), immortal, counted)
    b.block(immortal)
    b.store(b.sub(word, 1), home, ty=Ty.L)
    b.jmp(done)
    b.block(counted)
    ref = b.sr_try_new_compare(b.copy(cell + _WATCHED_WORD), word, strong=True)
    b.jnz_nonnull(ref, taken, miss)
    b.block(taken)
    b.store(ref, home, ty=Ty.L)
    b.jmp(done)
    b.block(done)
    return b.load(home, ty=Ty.L)
