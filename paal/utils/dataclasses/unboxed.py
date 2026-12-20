import builtins
import dataclasses as dc
import sys
import typing as ta


##


UnboxedType: ta.TypeAlias = ta.Literal[
    'bool',
    'i8',
    'u8',
    'i16',
    'u16',
    'i32',
    'u32',
    'i64',
    'u64',
    'f32',
    'f64',
]

UNBOXED_TYPES: frozenset[str] = frozenset({
    'bool',
    'i8',
    'u8',
    'i16',
    'u16',
    'i32',
    'u32',
    'i64',
    'u64',
    'f32',
    'f64',
})

UNBOXED_MEMBER_ALIGNS: ta.Mapping[str, int] = frozendict({
    'bool': 1,
    'i8': 1,
    'u8': 1,
    'i16': 2,
    'u16': 2,
    'i32': 4,
    'u32': 4,
    'i64': 8,
    'u64': 8,
    'f32': 4,
    'f64': 8,
    'obj': 8,
})

_AUTO_UNBOXED_BY_NAME: ta.Mapping[str, UnboxedType] = frozendict({
    'bool': 'bool',
    'int': 'i64',
    'float': 'f64',
})


def infer_auto_unboxed(cls: type, f: dc.Field) -> str:
    ann = f.type
    if ann is bool:
        return 'bool'
    if ann is int:
        return 'i64'
    if ann is float:
        return 'f64'
    if isinstance(ann, str):
        s = ann.strip()
        if (inferred := _AUTO_UNBOXED_BY_NAME.get(s)) is not None:
            mod = sys.modules.get(cls.__module__)
            if mod is None or s not in mod.__dict__ or mod.__dict__[s] is getattr(builtins, s):
                return inferred
    return 'obj'


def resolve_unboxed_kind(
        cls: type,
        f: dc.Field,
        *,
        class_unboxed: bool | ta.Literal['auto'] | None,
        field_unboxed: str | bool | None,
) -> str:
    if class_unboxed is False or field_unboxed is False:
        return 'obj'
    if isinstance(field_unboxed, str):
        return field_unboxed
    if class_unboxed == 'auto':
        return infer_auto_unboxed(cls, f)
    return 'obj'
