# ruff: noqa: UP037 UP045
import typing as ta  # noqa

from ..injectinspect import _do_injection_inspect  # noqa
from . import futanns


T = ta.TypeVar('T')


##


def test_overridden_new():
    # See note in _do_injection_inspect about failing on 3.8.

    class NonGenericNullary:
        pass

    class GenericNullary(ta.Generic[T]):
        pass

    cls: ta.Any
    for cls in [NonGenericNullary, GenericNullary]:
        insp = _do_injection_inspect(cls)

        assert len(insp.signature.parameters) - insp.args_offset == 0

    class NonGenericFoo:
        def __init__(self, t: T) -> None:
            pass

    class GenericFoo(ta.Generic[T]):
        def __init__(self, t: T) -> None:
            pass

    for cls in [NonGenericFoo, GenericFoo]:
        insp = _do_injection_inspect(cls)

        assert len(insp.signature.parameters) - insp.args_offset == 1
        assert insp.signature.parameters['t'].annotation is T


def test_class_hints_come_from_init():
    class A:
        pass

    class B:
        pass

    class C:
        x: ta.Optional[A] = None

        def __init__(self, x: B) -> None:
            super().__init__()

            self.x = x  # type: ignore[assignment]

    # A class-level annotation sharing a ctor param's name must not shadow the ctor's own annotation.
    insp = _do_injection_inspect(C)
    assert insp.type_hints['x'] is B


def test_future_annotations_class():
    insp = _do_injection_inspect(futanns.Bar)
    assert insp.type_hints['foo'] is futanns.Foo
