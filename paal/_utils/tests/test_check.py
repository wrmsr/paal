import pytest

from .. import check


def test_check_isinstance() -> None:
    with pytest.raises(TypeError) as e:
        check.isinstance(4., int)
    assert e.value.args == ('Must be instance', 4., int)


def test_check_isinstance_given_args() -> None:
    with pytest.raises(TypeError) as e:
        check.isinstance(4., int, 'blaah')
    assert e.value.args == ('blaah',)


def test_check_isinstance_given_lambda() -> None:
    with pytest.raises(TypeError) as e:
        check.isinstance(4., int, lambda: f'blaah')
    assert e.value.args == ('blaah',)


def test_check_isinstance_given_lambda_varargs() -> None:
    with pytest.raises(TypeError) as e:
        check.isinstance(4., int, lambda: (f'blaah', 420))
    assert e.value.args == ('blaah', 420)
