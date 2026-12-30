"""
Base-class subtype attribute planning and open-addressed `tp_version_tag` table building for `GuardVersionSet`.

When a polymorphic or megamorphic `LOAD_ATTR` / `STORE_ATTR` / `dict` subtype site sees instances of subclasses
sharing a common base class (`Op`, `Value`, `MirInst`, AST nodes, `dict`, etc.) with identical C-layout `__slots__`,
primitive `PyMemberDef`, unshadowable method, or plain `dict` lookup semantics, `GuardVersionSet` verifies
`tp_version_tag` in O(1) via a small open-addressed `uint32_t` table backed by `SiteWords` (single-probe fast path,
cold linear-probe collision fallback, zero C++ helpers, 100% free-threaded safe, 100% Vault-relocatable).
"""
import ctypes as ct
import types
import typing as ta

from ... import _rt
from ...utils import check
from .plans import plan_field
from .plans import plan_member
from .plans import plan_member_store
from .plans import plan_method
from .plans import plan_store


##


_TABLE_SIZES: tuple[int, ...] = (
    64,
    128,
    256,
    512,
    1024,
    2048,
    4096,
)


class SubtypeLoadPlan(ta.NamedTuple):
    base: type
    kind: str  # 'member' | 'slot' | 'method'
    offset: int
    member_kind: str
    method_func: ta.Any
    versions: tuple[int, ...]
    mask: int


class SubtypeStorePlan(ta.NamedTuple):
    base: type
    kind: str  # 'store_member' | 'store_slot'
    offset: int
    member_kind: str
    versions: tuple[int, ...]
    mask: int


class SubtypeDictPlan(ta.NamedTuple):
    kind: str  # 'dict_contains' | 'dict_getitem'
    versions: tuple[int, ...]
    mask: int


def is_plain_dict_subclass(cls: type, dunder: str) -> bool:
    """
    Whether `cls` is a strict `dict` subclass inheriting `dict.<dunder>` unmodified (and without `__missing__` in its
    MRO for `'__getitem__'`), so direct `PyDictObject` lookup/containment/store is semantically identical.
    """

    if cls is dict or not issubclass(cls, dict):
        return False
    if dunder == '__getitem__':
        # dict.__getitem__ looks up __missing__ across the entire MRO, including mixins after dict.
        for base in cls.__mro__:
            if '__missing__' in base.__dict__:
                return False
    for base in cls.__mro__:
        if dunder in base.__dict__:
            return base is dict
    return False


def is_plain_dict_type(cls: type, dunder: str) -> bool:
    return cls is dict or is_plain_dict_subclass(cls, dunder)


def common_bases(samples: ta.Sequence[type]) -> list[type]:
    """Candidate common base classes of all `samples`, most specific first, excluding `object`."""

    if len(samples) < 2:
        return []
    out: list[type] = []
    for base in samples[0].__mro__:
        if base is object:
            break
        if all(issubclass(c, base) for c in samples[1:]):
            out.append(base)

    return out


def _iter_subclasses(base: type) -> list[type]:
    """Iterative BFS collecting `base` and all live subclasses."""

    out: list[type] = [base]
    seen: set[type] = {base}
    i = 0
    while i < len(out):
        cur = out[i]
        i += 1
        try:
            subs: list[type] = cur.__subclasses__()
        except TypeError:
            continue
        for sub in subs:
            if sub not in seen:
                seen.add(sub)
                out.append(sub)

    return out


def collect_subtype_versions(
        base: type,
        attr: str,
        kind: str,
        offset: int,
        member_kind: str = '',
        method_func: ta.Any = None,
) -> tuple[int, ...]:
    """
    Walk `base` and all live subclasses and collect non-zero `tp_version_tag`s for every subclass whose
    descriptor/layout for `attr` matches `(kind, offset, member_kind, method_func)` identically.
    """

    vers: list[int] = []
    seen_v: set[int] = set()
    for sub in _iter_subclasses(base):
        ver = 0
        if kind == 'member':
            mp = plan_member(sub, attr)
            if mp is not None and mp.offset == offset and mp.kind == member_kind:
                ver = mp.version

        elif kind == 'slot':
            fp = plan_field(sub, attr)
            if fp is not None and fp.offset == offset and fp.valid_offset == 0 and fp.tuple_index < 0 and \
                    not fp.has_default:
                ver = fp.version

        elif kind == 'store_member':
            smp = plan_member_store(sub, attr, False)
            if smp is not None and smp.offset == offset and smp.kind == member_kind:
                ver = smp.version

        elif kind == 'store_slot':
            sp = plan_store(sub, attr)
            if sp is not None and sp.slot and sp.offset == offset:
                ver = sp.version

        elif kind == 'method':
            pm = plan_method(sub, attr)
            if (
                    pm is not None and pm.keys_version == 0 and pm.valid_offset == 0 and
                    pm.bound_cls is None and pm.member is method_func
            ):
                ver = pm.version

        elif kind == 'dict_contains':
            if is_plain_dict_type(sub, '__contains__'):
                ver = _rt.type_version(sub)

        elif kind == 'dict_getitem':
            if is_plain_dict_type(sub, '__getitem__'):
                ver = _rt.type_version(sub)

        if ver and ver not in seen_v:
            seen_v.add(ver)
            vers.append(ver)

    return tuple(vers)


def pick_version_mask(versions: tuple[int, ...], *, min_mask: int = 0) -> int | None:
    """
    Pick a power-of-2 table size `sz` in `_TABLE_SIZES` (`sz - 1 >= min_mask`, load factor <= 50% with `sz >= n * 2`)
    for `GuardVersionSet`. Prefers the smallest `sz` with zero `v & (sz - 1)` collisions; if unavoidable mod-`sz`
    collisions exist across all sizes, picks the smallest `sz` minimizing collisions (resolved via cold linear
    probing). Returns `sz - 1` or None.
    """

    n = len(versions)
    if n < 2:
        return None
    if any(v <= 0 or v > 0xFFFFFFFF for v in versions) or len(set(versions)) != n:
        return None
    min_sz = max(64, min_mask + 1, n * 2)
    best_mask: int | None = None
    best_collisions = n + 1
    for sz in _TABLE_SIZES:
        if sz < min_sz:
            continue
        mask = sz - 1
        collisions = n - len({v & mask for v in versions})
        if collisions == 0:
            return mask
        if collisions < best_collisions:
            best_collisions = collisions
            best_mask = mask

    return best_mask


def relocatable_version_mask(versions: tuple[int, ...], mask: int) -> int:
    # Reserve extra low bits so fresh `tp_version_tag`s in a reloading process stay predominantly single-probe
    # hits on the fast path, and have plenty of capacity if more subclasses are imported. The largest table is
    # still 16 KiB. Even small sets can mix tags assigned far apart during import; reserve at least nine index bits.
    need = min(max(512, 16 * len(versions)), _TABLE_SIZES[-1])
    if need <= mask + 1:
        return mask
    return (1 << (need - 1).bit_length()) - 1


def versions_fit_mask(versions: tuple[int, ...], mask: int) -> bool:
    """
    Whether `versions` (at least 1 distinct positive 32-bit entry) fit in an open-addressed table of `mask + 1`
    slots (`mask >= 3`, power-of-2 minus 1) with at least one empty `0` slot in `1..mask` (guaranteeing probe
    termination and sentinel-1 isolation at slot 0).
    """

    if not versions or mask < 3 or ((mask + 1) & mask) != 0:
        return False
    if len(versions) > mask - 1:
        return False
    if any(v <= 0 or v > 0xFFFFFFFF for v in versions):
        return False
    return len(set(versions)) == len(versions)


def populate_version_table(addr: int, versions: tuple[int, ...], mask: int) -> None:
    """
    Write `uint32_t` version tags into a zero-initialized `(mask + 1) * 4`-byte open-addressed table at `addr`
    using linear probing (`idx = (idx + 1) & mask`).

    Slot 0 is seeded with sentinel `1` (empty marker for slot 0) unless overwritten by an inserted version tag:
    - `ver == 0` never matches slot 0 on the fast path (slot 0 is never `0`) and is rejected on the cold probe path;
    - `ver == 1` starts at slot 1 (`1 & mask == 1`) and is guaranteed to encounter either `1` or an empty `0` slot
      in `1..mask` before wrapping to slot 0 because `len(versions) <= mask - 1`.
    """

    check.arg(versions_fit_mask(versions, mask), 'versions do not fit version table mask')
    ct.c_uint32.from_address(addr).value = 1
    for v in versions:
        idx = v & mask
        while True:
            slot = ct.c_uint32.from_address(addr + idx * 4)
            cur = slot.value
            if cur == 0 or (idx == 0 and cur == 1):
                slot.value = v
                break
            idx = (idx + 1) & mask


def plan_subtype_load(
        samples: tuple[type, ...],
        attr: str,
        *,
        allow_method: bool,
) -> SubtypeLoadPlan | None:
    """
    Attempt to plan a single `GuardVersionSet` + `LoadMember`/`LoadField`/method load covering all observed
    `samples` (and every other compatible live subclass of their deepest common base).
    """

    sample_vers = tuple(_rt.type_version(c) for c in samples)
    if not all(sample_vers):
        return None
    sample_set = set(sample_vers)
    s0 = samples[0]

    # Seed candidate layout/method from `samples[0]` so empty abstract bases (e.g. `mir.nodes.Inst` whose
    # subclasses all place `.dst` at offset 32) work identically to bases that declare the slot themselves.
    mp = plan_member(s0, attr)
    fp = None if mp is not None else plan_field(s0, attr)
    if fp is not None and not (fp.valid_offset == 0 and fp.tuple_index < 0 and not fp.has_default):
        fp = None
    pm = None
    if allow_method and mp is None and fp is None:
        pm0 = plan_method(s0, attr)
        if (
                pm0 is not None and pm0.keys_version == 0 and pm0.valid_offset == 0 and
                pm0.bound_cls is None and type(pm0.member) is types.FunctionType
        ):
            pm = pm0

    if mp is None and fp is None and pm is None:
        return None

    for base in common_bases(samples):
        if mp is not None:
            vers = collect_subtype_versions(base, attr, 'member', mp.offset, mp.kind)
            if sample_set.issubset(vers) and (mask := pick_version_mask(vers)) is not None:
                return SubtypeLoadPlan(base, 'member', mp.offset, mp.kind, None, vers, mask)

        elif fp is not None:
            vers = collect_subtype_versions(base, attr, 'slot', fp.offset)
            if sample_set.issubset(vers) and (mask := pick_version_mask(vers)) is not None:
                return SubtypeLoadPlan(base, 'slot', fp.offset, '', None, vers, mask)

        elif pm is not None:
            vers = collect_subtype_versions(base, attr, 'method', 0, '', pm.member)
            if sample_set.issubset(vers) and (mask := pick_version_mask(vers)) is not None:
                return SubtypeLoadPlan(base, 'method', 0, '', pm.member, vers, mask)

    return None


def plan_subtype_store(samples: tuple[type, ...], attr: str) -> SubtypeStorePlan | None:
    """
    Attempt to plan a single `GuardVersionSet` + `StoreMember`/`StoreField(slot=True)` store covering all observed
    `samples` (and every other compatible live subclass of their deepest common base).
    """

    sample_vers = tuple(_rt.type_version(c) for c in samples)
    if not all(sample_vers):
        return None
    sample_set = set(sample_vers)
    s0 = samples[0]

    smp = plan_member_store(s0, attr, False)
    sp = None if smp is not None else plan_store(s0, attr)
    if sp is not None and not sp.slot:
        sp = None
    if smp is None and sp is None:
        return None

    for base in common_bases(samples):
        if smp is not None:
            vers = collect_subtype_versions(base, attr, 'store_member', smp.offset, smp.kind)
            if sample_set.issubset(vers) and (mask := pick_version_mask(vers)) is not None:
                return SubtypeStorePlan(base, 'store_member', smp.offset, smp.kind, vers, mask)

        elif sp is not None:
            vers = collect_subtype_versions(base, attr, 'store_slot', sp.offset)
            if sample_set.issubset(vers) and (mask := pick_version_mask(vers)) is not None:
                return SubtypeStorePlan(base, 'store_slot', sp.offset, '', vers, mask)

    return None


def plan_subtype_dict(samples: tuple[type, ...], kind: str) -> SubtypeDictPlan | None:
    """
    Attempt to plan a single `GuardVersionSet` covering polymorphic `dict` and plain `dict` subclasses for
    `CONTAINS_OP` (`'dict_contains'`) or `BINARY_OP 26` (`'dict_getitem'`).
    """

    if len(samples) < 2:
        return None
    dunder = '__contains__' if kind == 'dict_contains' else '__getitem__'
    if not all(is_plain_dict_type(c, dunder) for c in samples):
        return None
    sample_vers = tuple(_rt.type_version(c) for c in samples)
    if not all(sample_vers):
        return None
    vers = collect_subtype_versions(dict, '', kind, 0)
    if set(sample_vers).issubset(vers) and (mask := pick_version_mask(vers)) is not None:
        return SubtypeDictPlan(kind, vers, mask)
    return None
