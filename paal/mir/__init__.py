# flake8: noqa: E402
import importlib
import typing as ta

from ..utils import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)


##


if ta.TYPE_CHECKING:
    from .backend import InsMemoCache
    from .backend import assemble
    from .backend import qbe_to_asm
    from .backend import qbe_to_code
    from .backend import records_to_asm
    from .backend import records_to_code
    from .builder import FunctionBuilder
    from .nodes import Function
    from .nodes import Ty
    from .render import render_function
    from .render import render_records


_LAZY_EXPORTS: ta.Mapping[str, str] = frozendict({
    'InsMemoCache': '.backend',
    'assemble': '.backend',
    'qbe_to_asm': '.backend',
    'qbe_to_code': '.backend',
    'records_to_asm': '.backend',
    'records_to_code': '.backend',
    'FunctionBuilder': '.builder',
    'Function': '.nodes',
    'Ty': '.nodes',
    'render_function': '.render',
    'render_records': '.render',
})

def __getattr__(name: str) -> ta.Any:
    rel = _LAZY_EXPORTS.get(name)
    if rel is None:
        raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
    mod = importlib.import_module(rel, __name__)
    val = getattr(mod, name)
    globals()[name] = val
    return val


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_LAZY_EXPORTS))
