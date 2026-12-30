"""Version table mask sizing, open-addressed linear probing, and Vault loader validation."""
import ctypes as ct
import unittest.mock

import pytest

from ...ir.ops import GuardVersionSet
from ...lifting.subtypes import pick_version_mask
from ...lifting.subtypes import populate_version_table
from ...lifting.subtypes import versions_fit_mask
from ..analyzerules import _an_guard_version_set


def _probe_table(buf: ct.Array[ct.c_uint32], mask: int, ver: int) -> bool:
    """Exact mirror of `AttributeLowering.guard_version_set` (fast path + cold linear probe)."""

    idx = ver & mask
    got = buf[idx]
    if got == ver:
        return True
    if ver == 0 or got == 0:
        return False
    while True:
        idx = (idx + 1) & mask
        got = buf[idx]
        if got == ver:
            return True
        if got == 0:
            return False


@pytest.mark.parametrize(('count', 'gap'), [(3, 3328), (22, 256), (206, 2048)])
def test_relocatable_version_mask_reserves_room_for_reassigned_tags(count: int, gap: int) -> None:
    versions = tuple(range(1, count + 1))
    mask = pick_version_mask(versions)
    assert mask is not None
    fresh = (*versions[:-1], gap + 1)
    # Under the compact mask, `fresh` collides on the primary slot.
    assert len({v & mask for v in fresh}) < len(fresh)

    guard = GuardVersionSet(base=object, attr='field', kind='slot', versions=versions, mask=mask)
    _an_guard_version_set(unittest.mock.Mock(), guard)
    assert versions_fit_mask(versions, guard.mask)
    assert versions_fit_mask(fresh, guard.mask)
    # Under the relocatable mask, `fresh` remains collision-free on the fast path.
    assert len({v & guard.mask for v in fresh}) == len(fresh)
    # Colliding tags still fit cleanly via cold linear probing, while invalid/overfull sets fail closed.
    assert versions_fit_mask((1, guard.mask + 2), guard.mask)
    assert not versions_fit_mask((0, 1), guard.mask)
    assert not versions_fit_mask((), guard.mask)
    assert not versions_fit_mask((5, 5), guard.mask)
    assert not versions_fit_mask((-1, 2), guard.mask)
    assert not versions_fit_mask((1 << 32, 2), guard.mask)
    assert not versions_fit_mask(tuple(range(1, guard.mask + 1)), guard.mask)


def test_relocatable_version_mask_keeps_required_bits_and_bounds_table_size() -> None:
    for versions in ((1, 2049), tuple(range(1, 1001)), (8, 8 + 4096, 8 + 8192)):
        mask = pick_version_mask(versions)
        assert mask is not None
        guard = GuardVersionSet(base=object, attr='field', kind='slot', versions=versions, mask=mask)
        _an_guard_version_set(unittest.mock.Mock(), guard)
        assert mask <= guard.mask <= 4095
        assert versions_fit_mask(versions, guard.mask)


def test_populate_version_table_linear_probing_and_sentinels() -> None:
    # Invalid / undersized masks fail closed.
    for bad_mask in (0, 1, 2, 10, 62):
        assert not versions_fit_mask((1, 2), bad_mask)

    mask = 63
    cases = [
        # Heavy collision chain on slot 8 (including mod-4096 collisions).
        (8, 8 + 64, 8 + 128, 8 + 4096, 8 + 8192, 123),
        # Wrap-around from slot `mask` (63) into slot 0 (overwriting sentinel 1), plus direct slot-0 tags.
        (63, 63 + 64, 63 + 128, 64, 128, 1),
        # `ver == 1` displaced by a colliding tag `65` while slot 0 stays empty (sentinel 1).
        (65, 1, 65 + 64, 2),
        # Near-full table (`mask - 1 == 62` entries) WITHOUT `1`, with slot 0 holding sentinel 1:
        # `ver == 1` must terminate at the guaranteed `0` slot in `1..mask` without matching sentinel 1!
        (65, *range(2, 63)),
        # Near-full table WITH `64` in slot 0 and `61` entries in `1..63`.
        (64, *range(2, 63)),
    ]

    for versions in cases:
        assert versions_fit_mask(versions, mask)
        buf = (ct.c_uint32 * (mask + 1))()
        populate_version_table(ct.addressof(buf), versions, mask)
        vset = set(versions)
        probes = set(range(260)) | vset | {v + mask + 1 for v in vset} | {v + 4096 for v in vset}
        for v in probes:
            assert _probe_table(buf, mask, v) is (v in vset), (versions, v)
