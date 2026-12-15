import pytest

from ..strings import format_num_bytes
from ..strings import is_sunder
from ..strings import split_keep_delimiter


##


def test_format_num_bytes():
    assert format_num_bytes(4096) == '4kB'
    assert format_num_bytes(4321500) == '4.12MB'
    assert format_num_bytes(4294967296) == '4GB'


def test_is_sunder():
    assert is_sunder('_foo_')
    assert not is_sunder('__foo__')
    assert not is_sunder('_')
    assert not is_sunder('__')
    assert not is_sunder('')


def test_split_keep_delimiter():
    assert split_keep_delimiter('a\nb\nc', '\n') == ['a\n', 'b\n', 'c']
    assert split_keep_delimiter('a\nb\n', '\n') == ['a\n', 'b\n']
    assert split_keep_delimiter('abc', '\n') == ['abc']
    assert split_keep_delimiter('', '\n') == []
    assert split_keep_delimiter('abXYcdXY', 'XY') == ['abXY', 'cdXY']
    assert split_keep_delimiter('abXYcd', 'XY') == ['abXY', 'cd']
    assert split_keep_delimiter(b'a\r\nb', b'\r\n') == [b'a\r\n', b'b']

    with pytest.raises(ValueError):  # noqa: PT011
        split_keep_delimiter('ab', '')
