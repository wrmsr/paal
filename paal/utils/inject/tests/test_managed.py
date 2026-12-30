import contextlib
import typing as ta

import pytest

from ... import inject as inj


##


class SomeManager:
    ec = 0
    xc = 0

    def __enter__(self) -> ta.Self:
        self.ec += 1
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.xc += 1


@pytest.mark.parametrize('eager', [False, True])
def test_managed(eager):
    with inj.create_managed_injector(
        inj.bind(
            SomeManager,
            singleton=True,
            eager=eager,
            to_fn=inj.make_managed_provider(SomeManager),
        ),
    ) as i:
        sm = i[SomeManager]
        assert sm.ec == 1
        assert i[SomeManager] is sm
        assert sm.ec == 1
        assert sm.xc == 0
    assert sm.ec == 1
    assert sm.xc == 1


##


class SomeCloseable:
    closed = False

    def close(self):
        self.closed = True


def test_closing():
    with inj.create_managed_injector(
            inj.bind(
                SomeCloseable,
                singleton=True,
                to_fn=inj.make_managed_provider(SomeCloseable, contextlib.closing),
            ),
    ) as i:
        cl = i[SomeCloseable]
        assert not cl.closed
    assert cl.closed
