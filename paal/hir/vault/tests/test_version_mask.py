"""Version tags which fit in the writer can collide after different imports in the reader."""
import unittest.mock

import pytest

from ...ir.ops import GuardVersionSet
from ...lifting.subtypes import pick_version_mask
from ...lifting.subtypes import versions_fit_mask
from ..analyzerules import _an_guard_version_set


@pytest.mark.parametrize(('count', 'gap'), [(3, 3328), (22, 256), (206, 2048)])
def test_relocatable_version_mask_reserves_room_for_reassigned_tags(count: int, gap: int) -> None:
    versions = tuple(range(1, count + 1))
    mask = pick_version_mask(versions)
    assert mask is not None
    fresh = (*versions[:-1], gap + 1)
    assert not versions_fit_mask(fresh, mask)

    guard = GuardVersionSet(base=object, attr='field', kind='slot', versions=versions, mask=mask)
    _an_guard_version_set(unittest.mock.Mock(), guard)
    assert versions_fit_mask(versions, guard.mask)
    assert versions_fit_mask(fresh, guard.mask)
    # A true collision, an invalidated tag and an empty set must still fail in the loader.
    assert not versions_fit_mask((1, guard.mask + 2), guard.mask)
    assert not versions_fit_mask((0, 1), guard.mask)
    assert not versions_fit_mask((), guard.mask)


def test_relocatable_version_mask_keeps_required_bits_and_bounds_table_size() -> None:
    for versions in ((1, 2049), tuple(range(1, 1001))):
        mask = pick_version_mask(versions)
        assert mask is not None
        guard = GuardVersionSet(base=object, attr='field', kind='slot', versions=versions, mask=mask)
        _an_guard_version_set(unittest.mock.Mock(), guard)
        assert mask <= guard.mask <= 4095
        assert versions_fit_mask(versions, guard.mask)
