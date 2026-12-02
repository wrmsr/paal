"""
Low-level pure-Python AST -> MIR intrinsic compiler and immortal stub library (`paal/llpy`).

Replaces hand-written C++ helpers in `paal/_rt/helpers.cc` with readable, type-checked Python functions compiled
strictly from AST into `paal.mir.Function` SSA IR — emitting either immortal shared native stubs in `CodeMemory`
(resolved transparently through `paal.symbols.SymbolTable`) or inline MIR directly into a `FunctionBuilder`.
"""
from .compiler import (
    CompiledStub,
    StubRegistry,
    compile_ast,
    compile_stub,
    emit_inline,
)

from .types import (
    ArrayField,
    CStruct,
    Field,
    MType,
    Ptr,
    bool_,
    cpy,
    f64,
    i8,
    i16,
    i32,
    i64,
    mir_fn,
    mir_inline,
    ptr,
    rt,
    sr,
    u8,
    u16,
    u32,
    u64,
    void,
)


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
