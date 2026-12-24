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
from ....llpy.lib.mappings import dict_probe0_contains_gen_inline as _ll_dict_probe0_contains_gen_inline
from ....llpy.lib.mappings import dict_probe0_contains_str_inline as _ll_dict_probe0_contains_str_inline
from ....llpy.lib.mappings import int_hash_inline as _ll_int_hash_inline
from ....llpy.lib.mappings import ptr_hash_inline as _ll_ptr_hash_inline
from ....llpy.lib.mappings import str_hash_inline as _ll_str_hash_inline
from ....llpy.types import MTYPES as LL_MTYPES
from ....mir.nodes import Const as MirConst
from ....mir.nodes import Temp as MirTemp
from ....mir.nodes import Ty
from ....mir.nodes import Value as MirValue
from ....utils import check
from ...ir.ops import BoxBool
from ...ir.ops import Const
from ...ir.ops import Null
from ...ir.states import FrameState
from ..arraylocks import ArrayLocks
from ..assets import RuntimeAssets
from ..callouts import CallOutCoordinator
from ..guardsink import GuardDeoptSink
from ..mirstate import MirEmitter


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
        mir: MirEmitter,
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
        mir.b,
        {} if syms is None else syms,
        args,
        spec=spec,
        arch=mir.arch,
        label_prefix=mir.cont(),
        exact=exact,
    )


def deque_len_call(mir: MirEmitter, obj: MirValue) -> MirValue:
    b = mir.b
    seq_methods = b.load(MirConst(id(collections.deque) + LL['type_as_sequence_offset']), ty=Ty.L)
    sq_len = b.load(b.add(seq_methods, LL['sq_length_offset']), ty=Ty.L)
    return check.not_none(b.call(sq_len, [(Ty.L, obj)], ty=Ty.L))


def i64(u: int) -> int:
    return u - (1 << 64) if u >= (1 << 63) else u


def is_compact_ascii(mir: MirEmitter, obj: MirValue) -> MirValue:
    b = mir.b
    state = b.load_u32(b.add(obj, OBJ.unicode_state_offset))
    return b.cmp(
        'ceql',
        b.and_(state, OBJ.unicode_compact_ascii_mask),
        OBJ.unicode_compact_ascii_value,
        ty=Ty.W,
    )


def steal_ref(mir: MirEmitter, arg: object, owned: bool) -> MirValue:
    """
    Owned stackrefs (or already deferred `Const`/`Null`/`BoxBool`) pass straight through; borrowed locals/refs are
    tagged borrowed so `PyStackRef_AsPyObjectSteal` takes a fresh ref without touching the caller's borrow.
    """

    v = mir.val(arg)  # type: ignore[arg-type]
    if owned or isinstance(arg, (Const, Null, BoxBool)):
        return v
    return mir.b.sr_borrow(v)


def key_suffix(v: object, key_type: type | None = None) -> str:
    tp: type | None = type(v.obj) if isinstance(v, Const) else (key_type or getattr(v, 'type', None))
    if tp is str:
        return '_str'
    if tp is int:
        return '_int'
    return ''


def const_key_hash(mir: MirEmitter, v: object) -> tuple[str, int] | None:
    if isinstance(v, Const):
        tp = type(v.obj)
        if tp is str:
            if not mir.relocating:
                return ('_str_kh', hash(v.obj))
            return None

        if tp is int:
            h = hash(v.obj)
            if not mir.relocating or abs(h) <= 0x10000:
                return ('_int_kh', h)
            return None

    return None


def inline_dict_hash(
        mir: MirEmitter,
        key_v: object,
        key_obj: MirValue,
        key_type: type | None,
) -> tuple[MirValue, bool, bool] | None:
    """Return `(hash_mir, is_str, is_int)` for inline probe-0 dict/set lookup, or `None` if unsupported."""

    ktp: type | None
    if isinstance(key_v, Const):
        tp = type(key_v.obj)
        if tp is str:
            if not mir.relocating:
                return MirConst(hash(key_v.obj)), True, False
            ktp = str

        elif tp is int:
            h_int = hash(key_v.obj)
            if not mir.relocating or abs(h_int) <= 0x10000:
                return MirConst(h_int), False, True
            ktp = int

        elif tp in (type, sentinel):
            if not mir.relocating:
                return MirConst(hash(key_v.obj)), False, False
            ktp = tp

        else:
            return None
    else:
        ktp = key_type or getattr(key_v, 'type', None)

    if ktp is str:
        h = check.not_none(emit_ll(mir, _ll_str_hash_inline, [(key_obj, LL_MTYPES['ptr'])]))
        return h, True, False

    if ktp is int:
        h = check.not_none(emit_ll(mir, _ll_int_hash_inline, [(key_obj, LL_MTYPES['ptr'])]))
        return h, False, True

    if ktp in (type, sentinel):
        h = check.not_none(emit_ll(mir, _ll_ptr_hash_inline, [(key_obj, LL_MTYPES['ptr'])]))
        return h, False, False

    return None


def emit_dict_probe0_contains(
        mir: MirEmitter,
        dict_cls: type,
        dict_obj: MirValue,
        key_obj: MirValue,
        h: MirValue,
        is_str: bool,
        is_int: bool,
) -> MirValue:
    """`dict_cls`: what `dict_obj` is exactly - `dict` or `frozendict`, by the instruction's guard."""

    if is_str:
        return check.not_none(emit_ll(
            mir,
            _ll_dict_probe0_contains_str_inline,
            [
                (dict_obj, LL_MTYPES['ptr']),
                (key_obj, LL_MTYPES['ptr']),
                (h, LL_MTYPES['i64']),
                (mir.tid, LL_MTYPES['u64']),
            ],
            exact=exact(dict_obj=dict_cls),
        ))

    return check.not_none(emit_ll(
        mir,
        _ll_dict_probe0_contains_gen_inline,
        [
            (dict_obj, LL_MTYPES['ptr']),
            (key_obj, LL_MTYPES['ptr']),
            (h, LL_MTYPES['i64']),
            (MirConst(1 if is_int else 0), LL_MTYPES['i32']),
            (mir.tid, LL_MTYPES['u64']),
        ],
        exact=exact(dict_obj=dict_cls),
    ))


def call_keyed_helper(
        mir: MirEmitter,
        assets: RuntimeAssets,
        prefix: str,
        cont_obj: MirValue,
        key_v: object,
        key_obj: MirValue,
        key_type: type | None,
        *,
        extra_args: list[tuple[Ty, MirValue]] | None = None,
        ty: Ty = Ty.L,
        kh: tuple[str, int] | None = None,
) -> MirTemp:
    """Call `prefix + suffix` with `(cont_obj, key_obj, [MirConst(h)], *extra_args, mir.tid)`."""

    tail = extra_args or []
    if kh is not None:
        suf, h = kh
        args = [(Ty.L, cont_obj), (Ty.L, key_obj), (Ty.L, MirConst(h)), *tail, (Ty.L, mir.tid)]
    else:
        suf = key_suffix(key_v, key_type)
        args = [(Ty.L, cont_obj), (Ty.L, key_obj), *tail, (Ty.L, mir.tid)]
    return check.not_none(mir.b.call(assets.helper(f'{prefix}{suf}'), args, ty=ty))


def emit_array_slow_guard(
        mir: MirEmitter,
        locks: ArrayLocks,
        guards: GuardDeoptSink,
        callouts: CallOutCoordinator,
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
        tp = mir.b.load(mir.b.add(arr, OBJ.ob_type_offset), ty=Ty.L)
        guards.must(mir.b.cmp('ceql', tp, id(array.array), ty=Ty.W), state)
    if locks.array_cache_count > 0:
        locks.emit_clear_array_cache(0, locks.array_cache_count)
    if locks.array_lock_count <= 0:
        return
    b = mir.b
    go_leave, go_call = mir.cont(cold=True), mir.cont(cold=True)
    b.jnz_nonnull(locks.emit_has_any_array_lock(), go_leave, go_call)
    b.block(go_leave, cold=True)
    callouts.emit_leave_or_resume(state)
    b.block(go_call, cold=True)
