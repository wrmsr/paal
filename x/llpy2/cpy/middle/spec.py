"""
Decorator, frozen configuration, and error types for the `x.llpy2.cpy.middle` Cython/mypyc-style hybrid layer.
"""
import types
import typing as ta

from paal.utils import dataclasses as dc

from ...errors import Llpy2Error


F = ta.TypeVar('F', bound=ta.Callable[..., ta.Any])


##


_MIDDLE_ATTR = '__llpy2_middle__'


class MiddleError(Llpy2Error):
    """Raised when lowering or compiling a `@middle` hybrid static/dynamic Python function fails."""


@dc.dataclass(frozen=True, slots=True)
class MiddleConfig:
    """Feature flags injected into `MiddleExprLowerer` and `MiddleAstLowerer`."""

    no_fast_list: bool = False
    no_fast_dict: bool = False
    no_fast_pyclass: bool = False
    no_type_narrowing: bool = False


@dc.dataclass(frozen=True, slots=True)
class MiddleFnMeta:
    fn: types.FunctionType
    py_name: str
    doc: str = ''


def middle(
        func: F | None = None,
        *,
        name: str | None = None,
        doc: str = '',
) -> ta.Any:
    """
    Decorate a typed Python function mixing native scalars (`i64`, `f64`, `bool_`), `@cpy.pyclass` objects,
    `list`/`dict`, and dynamic Python `object`s for hybrid native compilation into a free-threaded `.so` extension.
    """

    def _wrap(f: F) -> F:
        if not isinstance(f, types.FunctionType):
            raise TypeError(f'@middle requires a Python function, got {type(f).__name__}')

        setattr(f, _MIDDLE_ATTR, MiddleFnMeta(
            fn=f,
            py_name=name or f.__name__,
            doc=doc or (f.__doc__ or '').strip(),
        ))
        return f

    return _wrap(func) if func is not None else _wrap


def get_middle_meta(obj: ta.Any) -> MiddleFnMeta | None:
    return getattr(obj, _MIDDLE_ATTR, None)
