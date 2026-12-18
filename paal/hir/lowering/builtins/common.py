"""Shared layouts, type-specialization helpers, dict-hashing utilities, and array guards for builtin lowering."""
import array
import collections
import sys
import typing as ta

from .... import _rt
from ....cpy.layout import array_layout
from ....cpy.layout import bytearray_layout
from ....cpy.layout import object_layout
from ....llpy import emit_inline
from ....llpy.lib.mappings import int_hash_inline as _ll_int_hash_inline
from ....llpy.lib.mappings import ptr_hash_inline as _ll_ptr_hash_inline
from ....llpy.lib.mappings import str_hash_inline as _ll_str_hash_inline
from ....llpy.types import MTYPES as LL_MTYPES
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import BoxBool
from ...ir.ops import Const
from ...ir.ops import Null
from ...ir.states import FrameState
from ..rules import Emitter


##


OBJ = object_layout()
ARR = array_layout()
BA = bytearray_layout()
LONG = _rt.get_long_layout()
FLOAT = _rt.get_float_layout()
LL = _rt.get_ll_layout()
COMPACT_INT_LIMIT: int = LONG['compact_value_limit']

SCALAR_PURE_KEYS: frozenset[type] = frozenset({
    str,
    int,
    bytes,
    type,
    bool,
    type(None),
})


def exact(**types: type | None) -> dict[str, type] | None:
    """
    `emit_inline`'s `exact`: the helper's parameters whose objects are exactly of a type the graph has established -
    by the instruction's own contract (`DictItem`: a dict, or a frozendict where `frozen`) or by what a pass wrote on
    it (`Ord.kind`). The helper is then compiled knowing it: its own look at `ob_type`, and whatever only another
    type would need, is not emitted (docs/104).
    """

    return {name: cls for name, cls in types.items() if cls is not None} or None


def emit_ll(
        e: Emitter,
        fn: ta.Callable[..., ta.Any],
        args: ta.Sequence[tuple[MirValue, ta.Any]],
        *,
        syms: ta.Mapping[str, int] | None = None,
        spec: ta.Mapping[str, int | bool | float] | None = None,
        exact: ta.Mapping[str, type] | None = None,
) -> MirValue | None:
    """Emit an inline `llpy` helper via `builtins.emit_inline` so tests can observe `exact`."""

    emit = getattr(sys.modules[__package__ or __name__], 'emit_inline', emit_inline)
    return emit(
        fn,
        e.b,
        {} if syms is None else syms,
        args,
        spec=spec,
        arch=e.arch,
        label_prefix=e.cont(),
        exact=exact,
    )


def deque_len_call(e: Emitter, obj: MirValue) -> MirValue:
    b = e.b
    seq_methods = b.load(MirConst(id(collections.deque) + LL['type_as_sequence_offset']), ty=Ty.L)
    sq_len = b.load(b.add(seq_methods, LL['sq_length_offset']), ty=Ty.L)
    return check.not_none(b.call(sq_len, [(Ty.L, obj)], ty=Ty.L))


def i64(u: int) -> int:
    return u - (1 << 64) if u >= (1 << 63) else u


def is_compact_ascii(e: Emitter, obj: MirValue) -> MirValue:
    b = e.b
    state = b.load_u32(b.add(obj, OBJ.unicode_state_offset))
    return b.cmp(
        'ceql',
        b.and_(state, OBJ.unicode_compact_ascii_mask),
        OBJ.unicode_compact_ascii_value,
        ty=Ty.W,
    )


def steal_ref(e: Emitter, arg: object, owned: bool) -> MirValue:
    """
    Owned stackrefs (or already deferred `Const`/`Null`/`BoxBool`) pass straight through; borrowed locals/refs are
    tagged borrowed so `PyStackRef_AsPyObjectSteal` takes a fresh ref without touching the caller's borrow.
    """

    v = e.val(arg)  # type: ignore[arg-type]
    if owned or isinstance(arg, (Const, Null, BoxBool)):
        return v
    return e.b.sr_borrow(v)


def key_suffix(v: object, key_type: type | None = None) -> str:
    tp: type | None = type(v.obj) if isinstance(v, Const) else (key_type or getattr(v, 'type', None))
    if tp is str:
        return '_str'
    if tp is int:
        return '_int'
    return ''


def const_key_hash(e: Emitter, v: object) -> tuple[str, int] | None:
    if isinstance(v, Const):
        tp = type(v.obj)
        if tp is str:
            if not e.relocating:
                return ('_str_kh', hash(v.obj))
            return None

        if tp is int:
            h = hash(v.obj)
            if not e.relocating or abs(h) <= 0x10000:
                return ('_int_kh', h)
            return None

    return None


def inline_dict_hash(
        e: Emitter,
        key_v: object,
        key_obj: MirValue,
        key_type: type | None,
) -> tuple[MirValue, bool, bool] | None:
    """Return `(hash_mir, is_str, is_int)` for inline probe-0 dict/set lookup, or `None` if unsupported."""

    ktp: type | None
    if isinstance(key_v, Const):
        tp = type(key_v.obj)
        if tp is str:
            if not e.relocating:
                return MirConst(hash(key_v.obj)), True, False
            ktp = str

        elif tp is int:
            h_int = hash(key_v.obj)
            if not e.relocating or abs(h_int) <= 0x10000:
                return MirConst(h_int), False, True
            ktp = int

        elif tp in (type, sentinel):
            if not e.relocating:
                return MirConst(hash(key_v.obj)), False, False
            ktp = tp

        else:
            return None
    else:
        ktp = key_type or getattr(key_v, 'type', None)

    if ktp is str:
        h = check.not_none(emit_ll(e, _ll_str_hash_inline, [(key_obj, LL_MTYPES['ptr'])]))
        return h, True, False

    if ktp is int:
        h = check.not_none(emit_ll(e, _ll_int_hash_inline, [(key_obj, LL_MTYPES['ptr'])]))
        return h, False, True

    if ktp in (type, sentinel):
        h = check.not_none(emit_ll(e, _ll_ptr_hash_inline, [(key_obj, LL_MTYPES['ptr'])]))
        return h, False, False

    return None


def emit_array_slow_guard(
        e: Emitter,
        state: FrameState,
        arr: MirValue | None = None,
        *,
        check_type: bool = False,
) -> None:
    """
    Validate `ob_type == array.array` when `check_type` is set (leaving cleanly on mismatch), and if any
    loop-scoped array lock is currently held, leave/resume cleanly instead of calling blocking C helpers.
    """

    if check_type and arr is not None:
        tp = e.b.load(e.b.add(arr, OBJ.ob_type_offset), ty=Ty.L)
        e.must(e.b.cmp('ceql', tp, id(array.array), ty=Ty.W), state)
    if e.array_cache_count > 0:
        e.emit_clear_array_cache(0, e.array_cache_count)
    if e.array_lock_count <= 0:
        return
    b = e.b
    go_leave, go_call = e.cont(cold=True), e.cont(cold=True)
    b.jnz_nonnull(e.emit_has_any_array_lock(), go_leave, go_call)
    b.block(go_leave, cold=True)
    e.emit_leave_or_resume(state)
    b.block(go_call, cold=True)
