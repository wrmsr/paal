import pytest

from ..timeouts import CompositeTimeout
from ..timeouts import DeadlineTimeout
from ..timeouts import InfiniteTimeout
from ..timeouts import Timeout


##


def test_of():
    assert isinstance(Timeout.of(None), InfiniteTimeout)
    assert isinstance(Timeout.of(5), DeadlineTimeout)
    assert isinstance(Timeout.of(5.), DeadlineTimeout)
    assert isinstance(Timeout.of([5, 6]), CompositeTimeout)

    t = Timeout.of(5)
    assert Timeout.of(t) is t


def test_of_str_type_error():
    with pytest.raises(TypeError):
        Timeout.of('5')

    with pytest.raises(TypeError):
        Timeout.of(b'5')


def test_empty_composite():
    t = Timeout.of(())
    assert not t.can_expire
    assert not t.expired()
    assert t.remaining() == float('inf')
    assert t() == float('inf')
    assert t.remaining_or('x') == 'x'


def test_composite():
    t = Timeout.of([Timeout.of(5), Timeout.of(None)])
    assert t.can_expire
    assert not t.expired()
    assert t.remaining() <= 5.
    assert t() <= 5.
