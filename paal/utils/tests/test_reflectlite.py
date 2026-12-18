# ruff: noqa: UP007 UP045
import typing as ta

from .. import reflectlite as rfl


FooLiteral = ta.Literal['a', 'b', 'c']


##


def test_is_generic_alias():
    assert rfl.is_generic_alias(ta.Sequence[int])
    assert not rfl.is_generic_alias(int)


def test_is_callable_alias():
    assert rfl.is_callable_alias(ta.Callable[[int], str])
    assert rfl.is_callable_alias(ta.Callable[..., str])
    assert rfl.is_callable_alias(ta.Callable)
    assert not rfl.is_callable_alias(ta.Sequence[int])
    assert not rfl.is_callable_alias(int)


def test_is_union_alias():
    assert rfl.is_union_alias(ta.Union[int, str])
    assert rfl.is_union_alias(ta.Optional[int])
    assert not rfl.is_union_alias(int)


def test_is_optional_alias():
    assert rfl.is_optional_alias(ta.Optional[int])
    assert rfl.get_optional_alias_arg(ta.Optional[int]) is int
    assert not rfl.is_optional_alias(int)


def test_is_new_type():
    assert not rfl.is_new_type(int)
    assert rfl.is_new_type(ta.NewType('Foo', int))


def test_literals():
    assert not rfl.is_literal_type(int)
    assert rfl.is_literal_type(FooLiteral)
    assert set(rfl.get_literal_type_args(FooLiteral)) == {'a', 'b', 'c'}
