# ruff: noqa: UP037 UP045
import concurrent.futures
import typing as ta  # noqa

from ..injectinspect import _do_injection_inspect  # noqa
from ..injectinspect import injection_inspect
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


def test_annotated_extras_preserved():
    def fn(x: ta.Annotated[int, 'my_tag']) -> None:
        pass

    insp = injection_inspect(fn)
    assert insp.type_hints['x'] == ta.Annotated[int, 'my_tag']


def test_new_and_namedtuple_and_callable():
    class CustomNew:
        def __new__(cls, x: int) -> ta.Self:
            _ = x
            return super().__new__(cls)

    insp_cn = _do_injection_inspect(CustomNew)
    assert insp_cn.args_offset == 0
    assert list(insp_cn.signature.parameters) == ['x']
    assert insp_cn.type_hints['x'] is int

    class BothNewAndInit:
        def __new__(cls, *args: ta.Any, **kwargs: ta.Any) -> ta.Self:
            _ = (args, kwargs)
            return super().__new__(cls)

        def __init__(self, x: str) -> None:
            super().__init__()
            self.x = x

    insp_both = _do_injection_inspect(BothNewAndInit)
    assert insp_both.args_offset == 1
    assert list(insp_both.signature.parameters)[insp_both.args_offset:] == ['x']
    assert insp_both.type_hints['x'] is str

    insp_nt = _do_injection_inspect(futanns.FutNt)
    assert insp_nt.args_offset == 0
    assert insp_nt.type_hints['a'] is int
    assert insp_nt.type_hints['b'] is str

    class CallableObj:
        def __call__(self, v: int) -> str:
            return str(v)

    insp_call = _do_injection_inspect(CallableObj())
    assert list(insp_call.signature.parameters) == ['v']
    assert insp_call.type_hints['v'] is int


def test_concurrent_injection_inspect():
    def make_fn(i: int) -> ta.Callable[[int], int]:
        def fn(x: int) -> int:
            return x + i
        return fn

    fns = [make_fn(i) for i in range(64)]

    def worker(idx: int) -> bool:
        for fn in fns:
            insp = injection_inspect(fn)
            if insp.type_hints['x'] is not int:
                return False
        return True

    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        results = list(ex.map(worker, range(8)))
    assert all(results)
