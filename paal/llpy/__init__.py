"""
Low-level pure-Python AST -> MIR intrinsic compiler and immortal stub library (`paal/llpy`).

Replaces hand-written C++ helpers in `paal/_rt/helpers.cc` with readable, type-checked Python functions compiled
strictly from AST into `paal.mir.Function` SSA IR — emitting either immortal shared native stubs in `CodeMemory`
(resolved transparently through `paal.symbols.SymbolTable`) or inline MIR directly into a `FunctionBuilder`.
"""
from .compiler import CompiledStub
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


__all__ = [
    'ArrayField',
    'CStruct',
    'CompiledStub',
    'Field',
    'MType',
    'Ptr',
    'StubRegistry',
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
