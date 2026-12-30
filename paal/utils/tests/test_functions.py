import pickle
import typing as ta

import pytest

from ..functions import attrsetter
from ..functions import itemsetter


def test_attrsetter():
    class A:
        pass

    a = A()

    attrsetter('abc')(a, 420)
    assert a.abc == 420  # type: ignore[attr-defined]

    attrsetter('ghi', 532)(a)
    assert a.ghi == 532  # type: ignore[attr-defined]


def test_itemsetter():
    d: dict = {}

    itemsetter('abc')(d, 420)
    assert d['abc'] == 420

    itemsetter('ghi', 532)(d)
    assert d['ghi'] == 532


@pytest.mark.parametrize('protocol', range(pickle.HIGHEST_PROTOCOL + 1))
def test_setter_pickle(protocol) -> None:
    for is_item, setter, call_args, expected in [
        (False, attrsetter('value'), (420,), 420),
        (False, attrsetter('value', None), (), None),
        (True, itemsetter('value'), (420,), 420),
        (True, itemsetter('value', None), (), None),
    ]:
        payload = pickle.dumps(setter, protocol)

        setter2 = pickle.loads(payload)  # noqa
        if is_item:
            target: ta.Any = {}
            setter2(target, *call_args)
            assert target['value'] == expected
        else:
            class Target:
                pass

            target = Target()
            setter2(target, *call_args)
            assert target.value == expected
