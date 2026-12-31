# flake8: noqa: E402
"""
Low-level pure-Python AST -> MIR intrinsic compiler and immortal stub library (`paal/llpy`).

Replaces hand-written C++ helpers in `paal/_rt/helpers.cc` with readable, type-checked Python functions compiled
strictly from AST into `paal.mir.Function` SSA IR - emitting either immortal shared native stubs in `CodeMemory`
(resolved transparently through `paal.symbols.SymbolTable`) or inline MIR directly into a `FunctionBuilder`.
"""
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
    from .astcache import AstCache
    from .compiler import CompiledStub
    from .compiler import LlpyCompiler
    from .compiler import StubRegistry
    from .compiler import compile_ast
    from .compiler import compile_stub
    from .compiler import emit_inline
    from .types import ArrayField
    from .types import CStruct
    from .types import Field
    from .types import MType
    from .types import Ptr
    from .types import bool_
    from .types import cpy
    from .types import f64
    from .types import i8
    from .types import i16
    from .types import i32
    from .types import i64
    from .types import mir_fn
    from .types import mir_inline
    from .types import ptr
    from .types import rt
    from .types import sr
    from .types import u8
    from .types import u16
    from .types import u32
    from .types import u64
    from .types import void


_LAZY_EXPORTS: ta.Mapping[str, str] = frozendict({
    'AstCache': '.astcache',
    'CompiledStub': '.compiler',
    'LlpyCompiler': '.compiler',
    'StubRegistry': '.compiler',
    'compile_ast': '.compiler',
    'compile_stub': '.compiler',
    'emit_inline': '.compiler',
    'ArrayField': '.types',
    'CStruct': '.types',
    'Field': '.types',
    'MType': '.types',
    'Ptr': '.types',
    'bool_': '.types',
    'cpy': '.types',
    'f64': '.types',
    'i8': '.types',
    'i16': '.types',
    'i32': '.types',
    'i64': '.types',
    'mir_fn': '.types',
    'mir_inline': '.types',
    'ptr': '.types',
    'rt': '.types',
    'sr': '.types',
    'u8': '.types',
    'u16': '.types',
    'u32': '.types',
    'u64': '.types',
    'void': '.types',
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
