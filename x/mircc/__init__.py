"""
Prototype typed-Python AST -> MIR compiler (`x/mircc`).

Compiles a small, statically typed C-like subset of Python (parsed strictly from AST, never bytecode-executed) into
`paal.mir.Function` SSA IR — emitting either:
  1. Immortal shared native stubs in `CodeMemory` (compiled once per process via QBE + ASM), or
  2. Inline MIR directly into an existing `FunctionBuilder` / `FrameFunctionBuilder` (with compile-time constant
     specialization and `@cold` slow paths).
"""
from .compiler import CompiledStub
from .compiler import StubCache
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


__all__ = [
    'ArrayField',
    'CStruct',
    'CompiledStub',
    'Field',
    'MType',
    'Ptr',
    'StubCache',
    'bool_',
    'compile_ast',
    'compile_stub',
    'cpy',
    'emit_inline',
    'f64',
    'i8',
    'i16',
    'i32',
    'i64',
    'mir_fn',
    'mir_inline',
    'ptr',
    'rt',
    'sr',
    'u8',
    'u16',
    'u32',
    'u64',
    'void',
]
