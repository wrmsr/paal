import types
import typing as ta

from .utils import dataclasses as dc


##


@dc.dataclass(frozen=True, slots=True)
class CodeInfo:
    code: types.CodeType
    argcount: int
    posonlyargcount: int
    kwonlyargcount: int
    nlocals: int
    nlocalsplus: int
    stacksize: int
    flags: int
    bytecode: bytes = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    consts: tuple[ta.Any, ...] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    names: tuple[str, ...]
    varnames: tuple[str, ...]
    cellvars: tuple[str, ...]
    freevars: tuple[str, ...]
    filename: str
    qualname: str
    firstlineno: int
    exceptiontable: bytes = dc.field(metadata=dc.field_options(repr_fn='short').metadata)

    @classmethod
    def from_raw(cls, raw: ta.Mapping[str, ta.Any]) -> CodeInfo:
        return cls(
            code=ta.cast(types.CodeType, raw['code']),
            argcount=ta.cast(int, raw['argcount']),
            posonlyargcount=ta.cast(int, raw['posonlyargcount']),
            kwonlyargcount=ta.cast(int, raw['kwonlyargcount']),
            nlocals=ta.cast(int, raw['nlocals']),
            nlocalsplus=ta.cast(int, raw['nlocalsplus']),
            stacksize=ta.cast(int, raw['stacksize']),
            flags=ta.cast(int, raw['flags']),
            bytecode=ta.cast(bytes, raw['bytecode']),
            consts=ta.cast(tuple[ta.Any, ...], raw['consts']),
            names=ta.cast(tuple[str, ...], raw['names']),
            varnames=ta.cast(tuple[str, ...], raw['varnames']),
            cellvars=ta.cast(tuple[str, ...], raw['cellvars']),
            freevars=ta.cast(tuple[str, ...], raw['freevars']),
            filename=ta.cast(str, raw['filename']),
            qualname=ta.cast(str, raw['qualname']),
            firstlineno=ta.cast(int, raw['firstlineno']),
            exceptiontable=ta.cast(bytes, raw['exceptiontable']),
        )
