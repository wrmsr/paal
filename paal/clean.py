"""
Clean-coordinator vs. ephemeral-scratch-thread isolation for free-threaded CPython 3.15t.

CPython 3.15t allocates GC-tracked objects from per-thread mimalloc heaps (`_Py_MIMALLOC_HEAP_GC` and
`_Py_MIMALLOC_HEAP_GC_PRE`) backed by 32 MiB segments (64 KiB pages on 64-bit), and stop-the-world `gc.collect()`
linearly scans every block slot of every live page in every non-empty segment. If a compile thread allocates tens of
thousands of ephemeral compiler IR objects and retains even a handful of GC-tracked metadata objects on the same thread
heap, those survivors pin peak scratch segments forever — inflating `gc.collect()` pauses 5-15x.

The structural boundary here inverts that:
- Clean `paal-jit` threads own runtime state, `CodeMap`, `codedicts`, `ProfileStore`, lazy compiler imports, and commit
  logic, and never run scratch HIR/MIR/QBE passes.
- Each `paal-jit` slot owns a lazy, ephemeral `ScratchRunner` thread (`paal-scratch`) that runs only the scratch compile
  pass (`is_scratch_thread() == True`) and exits completely when idle, returning 100% of its mimalloc segments to the
  OS.
- On return to the clean thread, `clone_clean_metadata()` performs a single fail-closed clone/adoption of retained
  metadata onto the clean thread's dense mimalloc heap, and drains any deferred one-shot cache warmups on the clean
  thread.

The underlying joinable runtime thread runners (`CleanRunner`, `ScratchRunner`) and scratch-TLS helpers live in
`paal.workers.threads` and are re-exported here for backwards compatibility.
"""
import struct
import types
import typing as ta

from . import _rt
from .workers.threads import _SCRATCH_TLS  # noqa: F401
from .workers.threads import CleanRunner  # noqa: F401
from .workers.threads import ScratchRunner  # noqa: F401
from .workers.threads import block_async_signals  # noqa: F401
from .workers.threads import defer_clean_warm  # noqa: F401
from .workers.threads import disable_scratch_runner_code  # noqa: F401
from .workers.threads import drain_deferred  # noqa: F401
from .workers.threads import enter_scratch_thread  # noqa: F401
from .workers.threads import exit_scratch_thread  # noqa: F401
from .workers.threads import get_scratch_burst_cache  # noqa: F401
from .workers.threads import get_scratch_cache  # noqa: F401
from .workers.threads import is_scratch_thread  # noqa: F401
from .workers.threads import restore_signal_mask  # noqa: F401
from .workers.threads import take_scratch_deferred  # noqa: F401


T = ta.TypeVar('T')
R = ta.TypeVar('R')


##


EMPTY_DICT: ta.Mapping[ta.Any, ta.Any] = types.MappingProxyType({})


def format_exc_clean(exc: BaseException) -> str:
    """Format an exception traceback without touching stdlib `linecache` or CPython 3.15's `_colorize`."""

    lines = ['Traceback (most recent call last):\n']
    tb = exc.__traceback__
    while tb is not None:
        co = tb.tb_frame.f_code
        lines.append(f'  File "{co.co_filename}", line {tb.tb_lineno}, in {co.co_name}\n')
        tb = tb.tb_next
    lines.append(f'{type(exc).__qualname__}: {exc}\n')
    return ''.join(lines)


##
# Fail-closed clean-heap metadata cloning / adoption


class CleanOpaque:
    """Marker mixin for clean-heap objects (e.g. `ProfileStore`) that pass through `clone_clean` by identity."""

    __slots__ = ()


class CleanAdoptable(ta.Protocol):
    """Protocol for C-resource shells (e.g. `DepSet`, `GlobalCacheCells`) that move ownership onto the clean thread."""

    def adopt_clean(self) -> ta.Any: ...


_OPAQUE_TYPES: tuple[type, ...] = (
    CleanOpaque,
    types.CodeType,
    types.FunctionType,
    types.ModuleType,
    type,
    types.BuiltinFunctionType,
    types.MethodDescriptorType,
    types.WrapperDescriptorType,
    types.GetSetDescriptorType,
    types.MemberDescriptorType,
    types.ClassMethodDescriptorType,
)


# Exact CPython `Py_TPFLAGS_HAVE_GC` bit (`_PyType_IS_GC(tp)` in `pycore_object_alloc.h`): decides whether instances
# are allocated in `_Py_MIMALLOC_HEAP_GC{,_PRE}` (even when `gc.is_tracked(obj)` is False for atomic tuples/frozensets).
_TPFLAGS_HAVE_GC = 1 << 14
_TPFLAGS_TYPE_SUBCLASS = 1 << 31  # `Py_TPFLAGS_TYPE_SUBCLASS`
_RAW_WORDS_TYPE = _rt.RawWords
_TYPE_DICT: ta.Callable[[type], ta.Mapping[str, ta.Any]] = type.__dict__['__dict__'].__get__
_TYPE_MRO: ta.Callable[[type], tuple[type, ...]] = type.__dict__['__mro__'].__get__
_TYPE_FLAGS: ta.Callable[[type], int] = type.__dict__['__flags__'].__get__


def adopt_clean_if_adoptable(obj: T) -> T:
    """
    If `obj` is an instance (not a class) whose concrete type defines `adopt_clean`, return `adopt_clean(obj)`.

    Uses C-level `type` descriptors directly so inspecting arbitrary user objects stored in `pins` / `keepalive`
    never invokes user `__class__`, `__getattr__`, `__getattribute__`, or metaclass hooks.
    """

    tp = type(obj)
    if tp is type or (_TYPE_FLAGS(tp) & _TPFLAGS_TYPE_SUBCLASS):
        return obj
    for base in _TYPE_MRO(tp):
        adopt = _TYPE_DICT(base).get('adopt_clean')
        if adopt is not None:
            return ta.cast('T', adopt(obj))
    return obj


def clone_clean(obj: T) -> T:
    """
    Fail-closed clone of a retained metadata value onto the current (clean) thread's mimalloc heap.

    - `_rt.RawWords` transfers ownership of its C `calloc` buffer onto a fresh clean-heap object without moving the
      fixed C address baked into native code.
    - Non-small `int`s (`< -5` or `> 256`) are reconstructed on the clean heap so retained bytecode offsets / addresses
      do not pin scratch mimalloc `OBJ` segments.
    - Other non-GC types (`not (tp.__flags__ & Py_TPFLAGS_HAVE_GC)`: small `int`, `str`, `bytes`, `bytearray`, `float`,
      `bool`, `None`, `_rt.CodeMemory`, `_rt.ProfileStore`) pass through by identity.
    - Known opaque runtime objects (`CodeType`, `FunctionType`, `ModuleType`, `type`, descriptors, `CleanOpaque`) pass
      through by identity.
    - `CleanAdoptable` objects transfer C ownership via `adopt_clean()`.
    - Plain containers (`dict`, `list`, `tuple`, `NamedTuple`, `frozenset`, `set`) are reconstructed on the clean heap
      (including atomic tuples/frozensets whose `gc.is_tracked()` is False but still reside in `_Py_MIMALLOC_HEAP_GC`).
    - Any other GC-heap object raises `TypeError` rather than silently pinning a scratch mimalloc segment.
    """

    tp = type(obj)
    if tp is _RAW_WORDS_TYPE:
        return ta.cast('T', obj.adopt_clean())  # type: ignore[attr-defined]
    if tp is int:
        val = ta.cast(int, obj)
        if val > 256 or val < -5:
            return ta.cast('T', (val + 1) - 1)
        return obj
    if not (tp.__flags__ & _TPFLAGS_HAVE_GC):
        return obj
    if obj is EMPTY_DICT:
        return obj
    if isinstance(obj, _OPAQUE_TYPES):
        return obj

    adopt = getattr(obj, 'adopt_clean', None)
    if adopt is not None:
        return ta.cast('T', adopt())

    if tp is dict:
        if not obj:
            return ta.cast('T', EMPTY_DICT)
        return ta.cast('T', {clone_clean(k): clone_clean(v) for k, v in obj.items()})  # type: ignore[attr-defined]
    if tp is list:
        if not obj:
            return ta.cast('T', ())
        return ta.cast('T', [clone_clean(x) for x in obj])  # type: ignore[attr-defined]
    if tp is tuple:
        if not obj:
            return ta.cast('T', ())
        return ta.cast('T', tuple(clone_clean(x) for x in obj))  # type: ignore[attr-defined]
    if tp is frozenset:
        if not obj:
            return ta.cast('T', frozenset())
        return ta.cast('T', frozenset(clone_clean(x) for x in obj))  # type: ignore[attr-defined]
    if tp is set:
        return ta.cast('T', {clone_clean(x) for x in obj})  # type: ignore[attr-defined]
    if isinstance(obj, tuple) and hasattr(tp, '_fields'):
        return tp(*(clone_clean(x) for x in obj))

    raise TypeError(f'unhandled GC-heap metadata type in clone_clean: {tp.__module__}.{tp.__qualname__}')


_OPAQUE_SEQ_KEYS: frozenset[str] = frozenset(('pins',))
_PACK_U64 = struct.Struct('<Q').pack_into


def clone_clean_metadata(
        md: ta.Mapping[str, ta.Any],
        *,
        opaque_seq_keys: frozenset[str] = _OPAQUE_SEQ_KEYS,
) -> dict[str, ta.Any]:
    """
    Clone a compile-result metadata mapping onto the current (clean) thread's heap.

    Always returns a fresh mutable `dict`. Keys in `opaque_seq_keys` (such as `pins`) clone only their outer list
    container, preserving user-owned element identities verbatim. Any `deferred_tuples` entries
    `((cell_bytearray, items), ...)` are materialized as clean-heap tuples, written into their 8-byte cells, and
    pinned in `out['pins']`.
    """

    out: dict[str, ta.Any] = {}
    deferred_tuples: ta.Sequence[tuple[ta.Any, tuple[ta.Any, ...]]] = ()
    pins_was_list = False
    for k, v in md.items():
        if k == 'deferred_tuples':
            deferred_tuples = v
        elif k in opaque_seq_keys:
            if not v:
                out[k] = ()
            elif type(v) is tuple:
                # Force a fresh tuple allocation on the clean thread (`tuple(existing_tuple)` is a no-op in CPython)
                # and adopt any scratch-owned `CleanAdoptable` keepalives (e.g. `GlobalCacheCells`) stored in `pins`.
                out[k] = tuple(adopt_clean_if_adoptable(x) for x in v)
            else:
                if k == 'pins':
                    pins_was_list = True
                out[k] = [adopt_clean_if_adoptable(x) for x in v]
        else:
            out[k] = clone_clean(v)

    if deferred_tuples:
        pins_list = list(out.get('pins') or ())
        for cell, items in deferred_tuples:
            # Force a fresh tuple allocation on the clean thread (`tuple(existing_tuple)` is a no-op in CPython).
            clean_t = tuple(x for x in items)
            if type(cell) is _RAW_WORDS_TYPE:
                clean_cell = cell.adopt_clean()
                clean_cell.write_u64(0, id(clean_t))
                pins_list.append(clean_cell)
            else:
                _PACK_U64(cell, 0, id(clean_t))
                pins_list.append(cell)
            pins_list.append(clean_t)
        out['pins'] = pins_list if pins_was_list else tuple(pins_list)

    return out
