# ruff: noqa: SLF001 I001
"""
Pure-Python Structure-of-Arrays (SoA) dataclass container (`Soa[T]`) and aspect processor (`_SoaProcessor`).

When a slotted dataclass opts in with `@dc.class_extra_options(soa=True)`:
- `_SoaProcessor` generates two classes via `_GenClass` inside the same `__create_fn__` block (fully amenable to future
  AOT/build-time dataclass codegen):
  1. `__dataclass_soa_view__` (`__final__ = True`, slotted): a lightweight row view `(self._soa, self._idx)` that
     exposes all logical fields via `@property` (including `inline=True` and nullable `T | None` inline fields) and
     pretends to be a dataclass for `dc` utilities (`_FIELDS`, `_PARAMS`, `dc.fields`, `dc.is_dataclass`, `dc.asdict`,
     `dc.astuple`, `dc.replace` -> returns an instance of the real owning dataclass).
  2. `__dataclass_soa_storage__` (`__final__ = True`, slotted subclass of `Soa`): holds one typed `array.array` slot per
     unboxed primitive backing field and one `list` slot per boxed backing field.
- `dc.Soa(RowCls)` returns an instance of `RowCls.__dataclass_soa_storage__`, statically typed as `Soa[RowCls]`.
- Under HIR JIT, `__getitem__` / `__setitem__` / `__len__` / property getters & setters splice and escape-analyze so
  non-escaping views and temporary row constructions compile down to direct unboxed `array.array` loads/stores with zero
  heap allocations.
"""
import array
import copy
import dataclasses as dc
import reprlib
import types
import typing as ta

from dataclasses import (  # type: ignore[attr-defined]  # noqa
    _FIELDS,  # noqa
    _PARAMS,  # noqa
    _hash_action,  # noqa
    _hash_add,  # noqa
    _hash_set_none,  # noqa
)

from ..inline.inline import _InlineFieldPlan
from ..inline.inline import render_ctor_expr
from ..inline.inline import render_tuple_expr
from ..misc import replace
from ..names import _FIELD_NAMES_ATTR
from ..names import _GENERATED_ATTR
from ..names import _SOA_ARRAY_LOCAL
from ..names import _SOA_BASE_LOCAL
from ..names import _SOA_BOOL_LOCAL
from ..names import _SOA_CLS_ATTR
from ..names import _SOA_CLS_LOCAL
from ..names import _SOA_DEEPCOPY_LOCAL
from ..names import _SOA_EMPTY_ATTR_PREFIX
from ..names import _SOA_FROZEN_ERROR_LOCAL
from ..names import _SOA_INDEX_ERROR_LOCAL
from ..names import _SOA_INT_LOCAL
from ..names import _SOA_OBJ_NEW_LOCAL
from ..names import _SOA_OBJ_SETATTR_LOCAL
from ..names import _SOA_RECURSIVE_REPR_LOCAL
from ..names import _SOA_REPLACE_LOCAL
from ..names import _SOA_SLICE_LOCAL
from ..names import _SOA_SLOT_NAMES_ATTR
from ..names import _SOA_STORAGE_ATTR
from ..names import _SOA_TYPE_ERROR_LOCAL
from ..names import _SOA_TYPE_LOCAL
from ..names import _SOA_UNPICKLE_LOCAL
from ..names import _SOA_VIEW_ATTR
from ..processing.base import _AspectProcessor
from ..processing.codegen import _ClassSrc
from ..processing.codegen import _FuncSrc
from ..processing.codegen import _GenClass
from ..processing.codegen import _GenFunc
from ..processing.context import _ClassProcessingContext
from ..structs import get_field_struct_options
from ..unboxed import _infer_auto_unboxed


T = ta.TypeVar('T')


##


_OBJECT_NEW = object.__new__


def _pick_typecode(candidates: tuple[str, ...], size: int) -> str:
    for tc in candidates:
        if array.array(tc).itemsize == size:
            return tc
    raise RuntimeError(f'no array.array typecode of size {size} in {candidates!r}')


_ARRAY_TYPECODES: ta.Mapping[str, str] = {
    'bool': 'B',
    'i8': 'b',
    'u8': 'B',
    'i16': _pick_typecode(('h', 'i'), 2),
    'u16': _pick_typecode(('H', 'I'), 2),
    'i32': _pick_typecode(('i', 'l'), 4),
    'u32': _pick_typecode(('I', 'L'), 4),
    'i64': _pick_typecode(('q', 'l'), 8),
    'u64': _pick_typecode(('Q', 'L'), 8),
    'f32': 'f',
    'f64': 'd',
}


##


class Soa(ta.Generic[T]):
    """
    Generic Structure-of-Arrays sequence container for a slotted dataclass marked `@dc.class_extra_options(soa=True)`.

    `dc.Soa(RowCls)` constructs an instance of the pre-generated concrete storage subclass
    `RowCls.__dataclass_soa_storage__` while exposing a standard `Generic[T]` sequence interface to static type
    checkers.
    """

    __slots__ = ()

    if ta.TYPE_CHECKING:
        def __init__(self, row_cls: type[T], items: ta.Iterable[T] = (), /) -> None: ...

        def __len__(self) -> int: ...

        def __bool__(self) -> bool: ...

        @ta.overload
        def __getitem__(self, idx: int) -> T: ...

        @ta.overload
        def __getitem__(self, idx: slice) -> Soa[T]: ...

        def __getitem__(self, idx: int | slice) -> T | Soa[T]: ...

        @ta.overload
        def __setitem__(self, idx: int, value: T) -> None: ...

        @ta.overload
        def __setitem__(self, idx: slice, value: ta.Iterable[T]) -> None: ...

        def __setitem__(self, idx: int | slice, value: T | ta.Iterable[T]) -> None: ...

        def __delitem__(self, idx: int | slice) -> None: ...

        def __iter__(self) -> ta.Iterator[T]: ...

        def __reversed__(self) -> ta.Iterator[T]: ...

        def __add__(self, other: Soa[T]) -> Soa[T]: ...

        def __iadd__(self, other: ta.Iterable[T]) -> Soa[T]: ...

        def append(self, item: T) -> None: ...

        def extend(self, items: ta.Iterable[T]) -> None: ...

        def insert(self, idx: int, item: T) -> None: ...

        def pop(self, idx: int = -1) -> T: ...

        def clear(self) -> None: ...

        def copy(self) -> Soa[T]: ...

        def reverse(self) -> None: ...

        def replace_reversed(self, src: Soa[T], n: int) -> None: ...

        def materialize(self, idx: int) -> T: ...

        def to_list(self) -> list[T]: ...

    else:
        def __new__(cls, row_cls: type[T] | None = None, items: ta.Iterable[T] = (), /) -> Soa[T]:
            if cls is Soa:
                if type(row_cls) is not type and not isinstance(row_cls, type):
                    raise TypeError('Soa() requires a dataclass type with class_extra_options(soa=True)')
                storage_cls = getattr(row_cls, _SOA_STORAGE_ATTR, None)
                if storage_cls is None or getattr(storage_cls, _SOA_CLS_ATTR, None) is not row_cls:
                    raise TypeError(f'{row_cls.__qualname__} is not configured with class_extra_options(soa=True)')
                inst = _OBJECT_NEW(storage_cls)
                inst._init_columns()
                if items:
                    inst.extend(items)
                return inst
            return _OBJECT_NEW(cls)


def _unpickle_soa(row_cls: type[T], cols_state: tuple[ta.Any, ...]) -> Soa[T]:
    storage_cls = row_cls.__dict__.get(_SOA_STORAGE_ATTR)
    if storage_cls is None:
        raise TypeError(f'{row_cls.__qualname__} is not configured with class_extra_options(soa=True)')
    inst = object.__new__(storage_cls)
    inst.__setstate__(cols_state)
    return inst


def _deepcopy_view(view: ta.Any, memo: dict[int, ta.Any]) -> ta.Any:
    cls = type(view)
    target_cls = getattr(cls, _SOA_CLS_ATTR, cls)
    obj = object.__new__(target_cls)
    memo[id(view)] = obj
    storage_cls = target_cls.__dict__.get(_SOA_STORAGE_ATTR)
    if storage_cls is not None:
        slot_names: tuple[tuple[str, str, bool], ...] = getattr(storage_cls, _SOA_SLOT_NAMES_ATTR, ())
        soa = view._soa
        idx = view._idx
        for sname, cname, is_bool in slot_names:
            raw = getattr(soa, cname)[idx]
            val = (raw != 0) if is_bool else copy.deepcopy(raw, memo)
            object.__setattr__(obj, sname, val)
        return obj
    return copy.deepcopy(replace(view), memo)


##


@dc.dataclass(frozen=True, kw_only=True)
class _SoaCol:
    slot_name: str
    col_attr: str
    kind: str
    typecode: str | None
    is_bool: bool

    def read_expr(self, soa_expr: str, idx_expr: str) -> str:
        raw = f'{soa_expr}.{self.col_attr}[{idx_expr}]'
        return f'({raw} != 0)' if self.is_bool else raw

    def encode_expr(self, val_expr: str) -> str:
        return f'(1 if {val_expr} else 0)' if self.is_bool else val_expr


def _plan_soa_columns(ctx: _ClassProcessingContext) -> tuple[_SoaCol, ...]:
    cls = ctx.cls
    cso = ctx.class_struct_options()
    cols: list[_SoaCol] = []
    for sf in ctx.all_slot_fields():
        f_opt = get_field_struct_options(cls, sf)
        if cso.unboxed is False or f_opt.unboxed is False:
            kind = 'obj'
        elif isinstance(f_opt.unboxed, str):
            kind = f_opt.unboxed
        elif cso.unboxed == 'auto':
            kind = _infer_auto_unboxed(cls, sf)
        else:
            kind = 'obj'
        tc = _ARRAY_TYPECODES.get(kind)
        cols.append(_SoaCol(
            slot_name=sf.name,
            col_attr=f'_col_{sf.name}',
            kind=kind,
            typecode=tc,
            is_bool=kind == 'bool',
        ))
    return tuple(cols)


def _rebind_closure_cells(target_cls: type, replacements: ta.Mapping[int, ta.Any]) -> None:
    if not replacements:
        return

    def _visit_fn(fn: ta.Any) -> None:
        if not isinstance(fn, types.FunctionType) or not fn.__closure__:
            return
        for cell in fn.__closure__:
            try:
                cur = cell.cell_contents
            except ValueError:
                continue
            if (new := replacements.get(id(cur))) is not None:
                cell.cell_contents = new

    for v in target_cls.__dict__.values():
        if isinstance(v, property):
            _visit_fn(v.fget)
            _visit_fn(v.fset)
            _visit_fn(v.fdel)
        elif isinstance(v, types.FunctionType):
            _visit_fn(v)
        elif isinstance(v, (classmethod, staticmethod)):
            _visit_fn(v.__func__)


def _make_soa_view_struct(view_cls: type) -> type:
    """Rebuild a SoA view class as a `no_gc=True` struct with `('_soa', 'obj')` and unboxed `('_idx', 'i64')`."""

    from .... import _rt  # noqa: PLC0415

    cls_dict = dict(view_cls.__dict__)
    cls_dict.pop('__slots__', None)
    cls_dict.pop('__dict__', None)
    cls_dict.pop('__weakref__', None)
    cls_dict.pop('_soa', None)
    cls_dict.pop('_idx', None)
    module = cls_dict.pop('__module__', None)
    qualname = view_cls.__qualname__
    spec_name = f'{module}.{view_cls.__name__}' if isinstance(module, str) and module else view_cls.__name__

    new_cls = _rt.make_struct_type(
        spec_name,
        (object,),
        type,
        (('_soa', 'obj'), ('_idx', 'i64')),
        no_gc=True,
        weakref=False,
        arena=False,
        cache_hash=False,
    )
    if module is not None:
        new_cls.__module__ = module  # noqa
    new_cls.__qualname__ = qualname
    setattr(new_cls, '__slots__', ('_soa', '_idx'))

    for k, v in cls_dict.items():
        setattr(new_cls, k, v)
        if k != '__doc__' and (set_name := getattr(type(v), '__set_name__', None)) is not None:
            set_name(v, new_cls, k)  # noqa

    return new_cls


def _copy_user_methods_to_view(real_cls: type, view_cls: type) -> None:
    """Copy non-generated user methods and properties from `real_cls` (and bases) onto `view_cls`."""

    for base in real_cls.__mro__[:-1]:
        for name, val in base.__dict__.items():
            if name.startswith('__') and name.endswith('__'):
                continue
            if name in view_cls.__dict__:
                continue

            if getattr(val, _GENERATED_ATTR, False):
                continue

            if isinstance(val, types.FunctionType):
                # Skip methods using zero-arg `super()` (`__class__` cell bound to `real_cls`).
                if val.__code__.co_freevars and '__class__' in val.__code__.co_freevars:
                    continue
                setattr(view_cls, name, val)

            elif isinstance(val, (classmethod, staticmethod)):
                fn = val.__func__
                if isinstance(fn, types.FunctionType) and not getattr(fn, _GENERATED_ATTR, False):
                    if fn.__code__.co_freevars and '__class__' in fn.__code__.co_freevars:
                        continue
                    setattr(view_cls, name, val)

            elif isinstance(val, property):
                if (
                        (val.fget is not None and getattr(val.fget, _GENERATED_ATTR, False)) or
                        (val.fset is not None and getattr(val.fset, _GENERATED_ATTR, False))
                ):
                    continue
                setattr(view_cls, name, val)


##


class _SoaProcessor(_AspectProcessor):
    def _build_view_class(
            self,
            cols: tuple[_SoaCol, ...],
            col_by_slot: ta.Mapping[str, _SoaCol],
    ) -> _GenClass:
        ctx = self._ctx
        cls = ctx.cls
        params = ctx.params
        inline_plans = ctx.inline_plans()
        flds = ctx.instance_fields()
        frozen = params.frozen

        view_locals: dict[str, ta.Any] = {
            _SOA_CLS_LOCAL: cls,
            _SOA_TYPE_LOCAL: type,
            _SOA_TYPE_ERROR_LOCAL: TypeError,
            _SOA_REPLACE_LOCAL: replace,
            _SOA_DEEPCOPY_LOCAL: _deepcopy_view,
        }
        if frozen:
            view_locals[_SOA_OBJ_SETATTR_LOCAL] = object.__setattr__
            view_locals[_SOA_FROZEN_ERROR_LOCAL] = dc.FrozenInstanceError
        if any(c.is_bool for c in cols):
            view_locals[_SOA_BOOL_LOCAL] = bool
        for ip_item in inline_plans.values():
            view_locals.update(ip_item.cls_locals)

        view_funcs: list[_GenFunc] = []

        # __init__
        if frozen:
            init_body = [
                f'        {_SOA_OBJ_SETATTR_LOCAL}(self, "_soa", _soa)',
                f'        {_SOA_OBJ_SETATTR_LOCAL}(self, "_idx", _idx)',
            ]
        else:
            init_body = [
                '        self._soa = _soa',
                '        self._idx = _idx',
            ]
        view_funcs.append(_GenFunc('__init__', _FuncSrc(('self', '_soa', '_idx'), init_body)))

        # Field properties (plain + inline)
        def _view_slot_expr(slot_name: str) -> str:
            return col_by_slot[slot_name].read_expr('self._soa', 'self._idx')

        for f in flds:
            if (ip := inline_plans.get(f.name)) is not None:
                getter_src = self._build_view_inline_getter(ip, _view_slot_expr)
                setter_src = None if frozen else self._build_view_inline_setter(ip, col_by_slot)
                view_funcs.append(_GenFunc(f.name, getter_src, setter_src=setter_src))
            else:
                col = col_by_slot[f.name]
                getter_body = [f'        return {col.read_expr("self._soa", "self._idx")}']
                getter_src = _FuncSrc(('self',), getter_body, decorator='@property')
                setter_src = None
                if not frozen:
                    if col.is_bool:
                        setter_body = [
                            f'        if {_SOA_TYPE_LOCAL}(value) is not {_SOA_BOOL_LOCAL}:',
                            (
                                f'            raise {_SOA_TYPE_ERROR_LOCAL}('
                                f'f"attribute value type must be bool, got {{{_SOA_TYPE_LOCAL}(value).__name__}}"'
                                f')'
                            ),
                            f'        self._soa.{col.col_attr}[self._idx] = 1 if value else 0',
                        ]
                    else:
                        setter_body = [f'        self._soa.{col.col_attr}[self._idx] = value']
                    setter_src = _FuncSrc(('self', 'value'), setter_body, decorator=f'@{f.name}.setter')
                view_funcs.append(_GenFunc(f.name, getter_src, setter_src=setter_src))

        # Frozen guards
        if frozen:
            view_funcs.append(_GenFunc(
                '__setattr__',
                _FuncSrc(
                    ('self', 'name', 'value'),
                    [f'        raise {_SOA_FROZEN_ERROR_LOCAL}(f"cannot assign to field {{name!r}}")'],
                ),
            ))
            view_funcs.append(_GenFunc(
                '__delattr__',
                _FuncSrc(
                    ('self', 'name'),
                    [f'        raise {_SOA_FROZEN_ERROR_LOCAL}(f"cannot delete field {{name!r}}")'],
                ),
            ))

        # __repr__
        if params.repr:
            repr_flds = [f for f in flds if f.repr]
            view_locals[_SOA_RECURSIVE_REPR_LOCAL] = reprlib.recursive_repr
            if not repr_flds:
                repr_body = [f'        return f"{{{_SOA_CLS_LOCAL}.__qualname__}}()"']
            else:
                repr_body = [
                    '        return (',
                    f'            f"{{{_SOA_CLS_LOCAL}.__qualname__}}("',
                    *[
                        f'            f"{f.name}={{self.{f.name}!r}}{", " if i < len(repr_flds) - 1 else ""}"'
                        for i, f in enumerate(repr_flds)
                    ],
                    '            ")"',
                    '        )',
                ]
            view_funcs.append(_GenFunc(
                '__repr__',
                _FuncSrc(('self',), repr_body, decorator=f'@{_SOA_RECURSIVE_REPR_LOCAL}()'),
            ))

        # __eq__ (accepts both view and owning dataclass!)
        if params.eq:
            cmp_flds = [f for f in flds if f.compare]
            if not cmp_flds:
                eq_cmp = ['            return True']
            else:
                eq_cmp = [
                    '            return (',
                    *[
                        f'                self.{f.name} == other.{f.name}{" and" if i < len(cmp_flds) - 1 else ""}'
                        for i, f in enumerate(cmp_flds)
                    ],
                    '            )',
                ]
            view_funcs.append(_GenFunc(
                '__eq__',
                _FuncSrc(
                    ('self', 'other'),
                    [
                        '        if self is other:',
                        '            return True',
                        '        ocls = other.__class__',
                        f'        if ocls is self.__class__ or ocls is {_SOA_CLS_LOCAL}:',
                        *eq_cmp,
                        '        return NotImplemented',
                    ],
                ),
            ))

        # Ordering (__lt__/__le__/__gt__/__ge__)
        if params.order:
            ord_flds = [f for f in flds if f.compare]
            for mname, op, zv in (
                ('__lt__', '<', False),
                ('__le__', '<=', True),
                ('__gt__', '>', False),
                ('__ge__', '>=', True),
            ):
                if not ord_flds:
                    ord_lines = [f'            return {zv!r}']
                else:
                    ord_lines = [
                        '            return (',
                        *[f'                self.{f.name},' for f in ord_flds],
                        f'            ) {op} (',
                        *[f'                other.{f.name},' for f in ord_flds],
                        '            )',
                    ]
                view_funcs.append(_GenFunc(
                    mname,
                    _FuncSrc(
                        ('self', 'other'),
                        [
                            '        ocls = other.__class__',
                            f'        if ocls is self.__class__ or ocls is {_SOA_CLS_LOCAL}:',
                            *ord_lines,
                            '        return NotImplemented',
                        ],
                    ),
                ))

        # __hash__ (mirrors _HashProcessor decision on cls)
        class_hash = cls.__dict__.get('__hash__', dc.MISSING)
        has_explicit_hash = not (class_hash is dc.MISSING or (class_hash is None and '__eq__' in cls.__dict__))
        hash_action = _hash_action[
            bool(params.unsafe_hash),
            bool(params.eq),
            bool(params.frozen),
            has_explicit_hash,
        ]
        view_body: list[str] = [
            '__final__ = True',
            "__slots__ = ('_soa', '_idx')",
        ]
        if hash_action is _hash_set_none:
            view_body.append('__hash__ = None')
        elif hash_action is _hash_add:
            hash_flds = [f for f in flds if (f.compare if f.hash is None else f.hash)]
            hash_exprs: list[str] = []
            for f in hash_flds:
                if (ip := inline_plans.get(f.name)) is not None and ip.flat_hash_tree is not None:
                    hash_exprs.append(render_tuple_expr(ip.flat_hash_tree, 'self', slot_expr=_view_slot_expr))
                else:
                    hash_exprs.append(f'self.{f.name}')
            if not hash_exprs:
                h_body = ['        return hash(())']
            else:
                h_body = [
                    '        return hash((',
                    *[f'            {expr},' for expr in hash_exprs],
                    '        ))',
                ]
            view_funcs.append(_GenFunc('__hash__', _FuncSrc(('self',), h_body)))

        # __copy__ / __deepcopy__ -> produce real owning dataclass instance!
        view_funcs.append(_GenFunc(
            '__copy__',
            _FuncSrc(('self',), [f'        return {_SOA_REPLACE_LOCAL}(self)']),
        ))
        view_funcs.append(_GenFunc(
            '__deepcopy__',
            _FuncSrc(('self', 'memo'), [f'        return {_SOA_DEEPCOPY_LOCAL}(self, memo)']),
        ))

        return _GenClass(
            _SOA_VIEW_ATTR,
            _ClassSrc(
                body=view_body,
                funcs=view_funcs,
            ),
            locals=view_locals,
            unconditional_add=True,
        )

    @staticmethod
    def _build_view_inline_getter(
            plan: _InlineFieldPlan,
            slot_expr: ta.Callable[[str], str],
    ) -> _FuncSrc:
        ctor_lines = render_ctor_expr(plan.ctor_node, 'self', '        ', slot_expr=slot_expr)
        ctor_lines[0] = f'        return {ctor_lines[0].lstrip()}'
        if plan.nullable:
            present_slot = plan.present_slot
            if present_slot is None:
                raise TypeError(f'nullable inline plan {plan.field_name!r} missing present_slot')
            body = [
                f'        if not {slot_expr(present_slot)}:',
                '            return None',
                *ctor_lines,
            ]
        else:
            body = ctor_lines
        return _FuncSrc(('self',), body, decorator='@property')

    @staticmethod
    def _build_view_inline_setter(
            plan: _InlineFieldPlan,
            col_by_slot: ta.Mapping[str, _SoaCol],
    ) -> _FuncSrc:
        if plan.nullable:
            present_slot = plan.present_slot
            if present_slot is None:
                raise TypeError(f'nullable inline plan {plan.field_name!r} missing present_slot')
            pcol = col_by_slot[present_slot]
            body: list[str] = [
                '        if value is None:',
                f'            self._soa.{pcol.col_attr}[self._idx] = 0',
                *[
                    f'            self._soa.{col_by_slot[leaf.slot_name].col_attr}[self._idx] = '
                    f'{("0" if col_by_slot[leaf.slot_name].is_bool else leaf.zero_expr)}'
                    for leaf in plan.leaf_slots
                ],
                '        else:',
                f'            if {_SOA_TYPE_LOCAL}(value) is not {plan.cls_local}:',
                (
                    f'                raise {_SOA_TYPE_ERROR_LOCAL}('
                    f'f"expected {{{plan.cls_local}.__qualname__}} or None, '
                    f'got {{{_SOA_TYPE_LOCAL}(value).__qualname__}}"'
                    f')'
                ),
                f'            self._soa.{pcol.col_attr}[self._idx] = 1',
                *[
                    f'            self._soa.{col_by_slot[leaf.slot_name].col_attr}[self._idx] = '
                    f'{col_by_slot[leaf.slot_name].encode_expr(f"value.{leaf.source_attr}")}'
                    for leaf in plan.leaf_slots
                ],
            ]
        else:
            body = [
                f'        if {_SOA_TYPE_LOCAL}(value) is not {plan.cls_local}:',
                (
                    f'            raise {_SOA_TYPE_ERROR_LOCAL}('
                    f'f"expected {{{plan.cls_local}.__qualname__}}, got {{{_SOA_TYPE_LOCAL}(value).__qualname__}}"'
                    f')'
                ),
                *[
                    f'        self._soa.{col_by_slot[leaf.slot_name].col_attr}[self._idx] = '
                    f'{col_by_slot[leaf.slot_name].encode_expr(f"value.{leaf.source_attr}")}'
                    for leaf in plan.leaf_slots
                ],
            ]
        return _FuncSrc(('self', 'value'), body, decorator=f'@{plan.field_name}.setter')

    def _build_storage_class(self, cols: tuple[_SoaCol, ...]) -> _GenClass:
        cls = self._ctx.cls

        storage_locals: dict[str, ta.Any] = {
            _SOA_BASE_LOCAL: Soa,
            _SOA_CLS_LOCAL: cls,
            _SOA_ARRAY_LOCAL: array.array,
            _SOA_OBJ_NEW_LOCAL: object.__new__,
            _SOA_OBJ_SETATTR_LOCAL: object.__setattr__,
            _SOA_TYPE_LOCAL: type,
            _SOA_INT_LOCAL: int,
            _SOA_SLICE_LOCAL: slice,
            _SOA_TYPE_ERROR_LOCAL: TypeError,
            _SOA_INDEX_ERROR_LOCAL: IndexError,
            _SOA_UNPICKLE_LOCAL: _unpickle_soa,
        }

        empty_locals: dict[str, str] = {}
        for c in cols:
            if c.typecode is not None and c.typecode not in empty_locals:
                ename = f'__{_SOA_EMPTY_ATTR_PREFIX}_{c.typecode}__'
                empty_locals[c.typecode] = ename
                storage_locals[ename] = array.array(c.typecode)

        if not cols:
            slots_lines = ["__slots__ = ('_len',)"]
            len_expr = 'self._len'
            bool_expr = 'self._len != 0'
        else:
            slots_lines = [
                '__slots__ = (',
                *[f'    {c.col_attr!r},' for c in cols],
                ')',
            ]
            len_expr = f'len(self.{cols[0].col_attr})'
            bool_expr = f'bool(self.{cols[0].col_attr})'

        storage_body = [
            '__final__ = True',
            *slots_lines,
        ]
        funcs: list[_GenFunc] = []

        # _init_columns (slice-copy prebuilt empty array prototypes: ~2.3x faster than `array.array(tc)`)
        if not cols:
            init_cols_body = ['        self._len = 0']
        else:
            init_cols_body = [
                (
                    f'        self.{c.col_attr} = {empty_locals[c.typecode]}[:]'
                    if c.typecode is not None
                    else f'        self.{c.col_attr} = []'
                )
                for c in cols
            ]
        funcs.append(_GenFunc('_init_columns', _FuncSrc(('self',), init_cols_body)))

        # __len__ & __bool__ (1-op functions so HIR always splices them cleanly!)
        funcs.append(_GenFunc('__len__', _FuncSrc(('self',), [f'        return {len_expr}'])))
        funcs.append(_GenFunc('__bool__', _FuncSrc(('self',), [f'        return {bool_expr}'])))

        # __getitem__ (fast int path including negative wrap inline, <= 48 bytecode insns so HIR always splices
        # even when slices and negative indices are both hot, with a single unmerged _View return!)
        funcs.append(_GenFunc(
            '__getitem__',
            _FuncSrc(
                ('self', 'idx'),
                [
                    f'        if {_SOA_TYPE_LOCAL}(idx) is {_SOA_INT_LOCAL}:',
                    f'            n = {len_expr}',
                    '            if idx < 0:',
                    '                idx += n',
                    '            if idx >= 0:',
                    '                if idx < n:',
                    f'                    return {_SOA_VIEW_ATTR}(self, idx)',
                    f'            raise {_SOA_INDEX_ERROR_LOCAL}("Soa index out of range")',
                    '        return self._getitem_slow(idx)',
                ],
            ),
        ))

        # _getitem_slow (slices, int subclasses like IntEnum/bool, and TypeError)
        if not cols:
            getitem_slow_body = [
                f'        if {_SOA_TYPE_LOCAL}(idx) is {_SOA_SLICE_LOCAL}:',
                '            start, stop, step = idx.indices(self._len)',
                f'            out = {_SOA_OBJ_NEW_LOCAL}(self.__class__)',
                '            out._len = len(range(start, stop, step))',
                '            return out',
                f'        if isinstance(idx, {_SOA_INT_LOCAL}):',
                '            return self[int(idx)]',
                (
                    f'        raise {_SOA_TYPE_ERROR_LOCAL}('
                    f'f"Soa indices must be integers or slices, not {{{_SOA_TYPE_LOCAL}(idx).__name__}}")'
                ),
            ]
        else:
            getitem_slow_body = [
                f'        if {_SOA_TYPE_LOCAL}(idx) is {_SOA_SLICE_LOCAL}:',
                f'            out = {_SOA_OBJ_NEW_LOCAL}(self.__class__)',
                *[f'            out.{c.col_attr} = self.{c.col_attr}[idx]' for c in cols],
                '            return out',
                f'        if isinstance(idx, {_SOA_INT_LOCAL}):',
                '            return self[int(idx)]',
                (
                    f'        raise {_SOA_TYPE_ERROR_LOCAL}('
                    f'f"Soa indices must be integers or slices, not {{{_SOA_TYPE_LOCAL}(idx).__name__}}")'
                ),
            ]
        funcs.append(_GenFunc('_getitem_slow', _FuncSrc(('self', 'idx'), getitem_slow_body)))

        # __setitem__ (fast non-negative int + real cls path; negative/view/slice/errors outlined to _setitem_slow!)
        if not cols:
            setitem_body = [
                f'        if {_SOA_TYPE_LOCAL}(idx) is {_SOA_INT_LOCAL} and 0 <= idx < self._len:',
                f'            vcls = {_SOA_TYPE_LOCAL}(value)',
                f'            if vcls is {_SOA_CLS_LOCAL} or vcls is {_SOA_VIEW_ATTR}:',
                '                return',
                '        self._setitem_slow(idx, value)',
            ]
            setitem_slow_body = [
                f'        if {_SOA_TYPE_LOCAL}(idx) is {_SOA_INT_LOCAL}:',
                '            n = self._len',
                '            if idx < 0:',
                '                idx += n',
                '            if idx < 0 or idx >= n:',
                f'                raise {_SOA_INDEX_ERROR_LOCAL}("Soa assignment index out of range")',
                f'            vcls = {_SOA_TYPE_LOCAL}(value)',
                f'            if vcls is not {_SOA_CLS_LOCAL} and vcls is not {_SOA_VIEW_ATTR}:',
                (
                    f'                raise {_SOA_TYPE_ERROR_LOCAL}('
                    f'f"expected {{{_SOA_CLS_LOCAL}.__qualname__}}, got {{vcls.__qualname__}}")'
                ),
                '            return',
                '        self._set_slice(idx, value)',
            ]
            funcs.append(_GenFunc('__setitem__', _FuncSrc(('self', 'idx', 'value'), setitem_body)))
            funcs.append(_GenFunc('_setitem_slow', _FuncSrc(('self', 'idx', 'value'), setitem_slow_body)))
        else:
            setitem_body = [
                (
                    f'        if {_SOA_TYPE_LOCAL}(idx) is {_SOA_INT_LOCAL} '
                    f'and {_SOA_TYPE_LOCAL}(value) is {_SOA_CLS_LOCAL}:'
                ),
                f'            if 0 <= idx < {len_expr}:',
                *[
                    f'                self.{c.col_attr}[idx] = {c.encode_expr(f"value.{c.slot_name}")}'
                    for c in cols
                ],
                '                return',
                '        self._setitem_slow(idx, value)',
            ]
            setitem_slow_body = [
                f'        if {_SOA_TYPE_LOCAL}(idx) is not {_SOA_INT_LOCAL}:',
                '            self._set_slice(idx, value)',
                '            return',
                f'        n = {len_expr}',
                '        if idx < 0:',
                '            idx += n',
                '        if idx < 0 or idx >= n:',
                f'            raise {_SOA_INDEX_ERROR_LOCAL}("Soa assignment index out of range")',
                f'        vcls = {_SOA_TYPE_LOCAL}(value)',
                f'        if vcls is {_SOA_CLS_LOCAL}:',
                *[
                    f'            self.{c.col_attr}[idx] = {c.encode_expr(f"value.{c.slot_name}")}'
                    for c in cols
                ],
                f'        elif vcls is {_SOA_VIEW_ATTR}:',
                '            src = value._soa',
                '            si = value._idx',
                *[
                    f'            self.{c.col_attr}[idx] = src.{c.col_attr}[si]'
                    for c in cols
                ],
                '        else:',
                (
                    f'            raise {_SOA_TYPE_ERROR_LOCAL}('
                    f'f"expected {{{_SOA_CLS_LOCAL}.__qualname__}}, got {{vcls.__qualname__}}")'
                ),
            ]
            funcs.append(_GenFunc('__setitem__', _FuncSrc(('self', 'idx', 'value'), setitem_body)))
            funcs.append(_GenFunc('_setitem_slow', _FuncSrc(('self', 'idx', 'value'), setitem_slow_body)))

        # _set_slice
        if not cols:
            set_slice_body = [
                f'        if isinstance(idx, {_SOA_INT_LOCAL}):',
                '            self[int(idx)] = value',
                '            return',
                f'        if {_SOA_TYPE_LOCAL}(idx) is not {_SOA_SLICE_LOCAL}:',
                (
                    f'            raise {_SOA_TYPE_ERROR_LOCAL}('
                    f'f"Soa indices must be integers or slices, not {{{_SOA_TYPE_LOCAL}(idx).__name__}}")'
                ),
                '        if value.__class__ is not self.__class__:',
                '            tmp = ' + f'{_SOA_OBJ_NEW_LOCAL}(self.__class__)',
                '            tmp._init_columns()',
                '            tmp.extend(value)',
                '            value = tmp',
                '        dummy = [None] * self._len',
                '        dummy[idx] = [None] * value._len',
                '        self._len = len(dummy)',
            ]
        else:
            set_slice_body = [
                f'        if isinstance(idx, {_SOA_INT_LOCAL}):',
                '            self[int(idx)] = value',
                '            return',
                f'        if {_SOA_TYPE_LOCAL}(idx) is not {_SOA_SLICE_LOCAL}:',
                (
                    f'            raise {_SOA_TYPE_ERROR_LOCAL}('
                    f'f"Soa indices must be integers or slices, not {{{_SOA_TYPE_LOCAL}(idx).__name__}}")'
                ),
                '        if value.__class__ is not self.__class__:',
                f'            tmp = {_SOA_OBJ_NEW_LOCAL}(self.__class__)',
                '            tmp._init_columns()',
                '            tmp.extend(value)',
                '            value = tmp',
                *[f'        self.{c.col_attr}[idx] = value.{c.col_attr}' for c in cols],
            ]
        funcs.append(_GenFunc('_set_slice', _FuncSrc(('self', 'idx', 'value'), set_slice_body)))

        # __delitem__
        if not cols:
            delitem_body = [
                f'        if {_SOA_TYPE_LOCAL}(idx) is {_SOA_INT_LOCAL}:',
                '            n = self._len',
                '            if idx < 0:',
                '                idx += n',
                '            if idx < 0 or idx >= n:',
                f'                raise {_SOA_INDEX_ERROR_LOCAL}("Soa assignment index out of range")',
                '            self._len = n - 1',
                f'        elif {_SOA_TYPE_LOCAL}(idx) is {_SOA_SLICE_LOCAL}:',
                '            dummy = [None] * self._len',
                '            del dummy[idx]',
                '            self._len = len(dummy)',
                '        else:',
                (
                    f'            raise {_SOA_TYPE_ERROR_LOCAL}('
                    f'f"Soa indices must be integers or slices, not {{{_SOA_TYPE_LOCAL}(idx).__name__}}")'
                ),
            ]
        else:
            delitem_body = [
                *[f'        del self.{c.col_attr}[idx]' for c in cols],
            ]
        funcs.append(_GenFunc('__delitem__', _FuncSrc(('self', 'idx'), delitem_body)))

        # append (view path outlined to _append_view so both paths stay small and splice cleanly in HIR!)
        if not cols:
            append_body = [
                f'        icls = {_SOA_TYPE_LOCAL}(item)',
                f'        if icls is not {_SOA_CLS_LOCAL} and icls is not {_SOA_VIEW_ATTR}:',
                (
                    f'            raise {_SOA_TYPE_ERROR_LOCAL}('
                    f'f"expected {{{_SOA_CLS_LOCAL}.__qualname__}}, got {{icls.__qualname__}}")'
                ),
                '        self._len += 1',
            ]
            funcs.append(_GenFunc('append', _FuncSrc(('self', 'item'), append_body)))
        else:
            append_body = [
                f'        if {_SOA_TYPE_LOCAL}(item) is {_SOA_CLS_LOCAL}:',
                *[
                    f'            self.{c.col_attr}.append({c.encode_expr(f"item.{c.slot_name}")})'
                    for c in cols
                ],
                '            return',
                '        self._append_slow(item)',
            ]
            append_slow_body = [
                f'        if {_SOA_TYPE_LOCAL}(item) is {_SOA_VIEW_ATTR}:',
                '            src = item._soa',
                '            si = item._idx',
                *[
                    f'            self.{c.col_attr}.append(src.{c.col_attr}[si])'
                    for c in cols
                ],
                '            return',
                (
                    f'        raise {_SOA_TYPE_ERROR_LOCAL}('
                    f'f"expected {{{_SOA_CLS_LOCAL}.__qualname__}}, got {{{_SOA_TYPE_LOCAL}(item).__qualname__}}")'
                ),
            ]
            funcs.append(_GenFunc('append', _FuncSrc(('self', 'item'), append_body)))
            funcs.append(_GenFunc('_append_slow', _FuncSrc(('self', 'item'), append_slow_body)))

        # extend
        if not cols:
            extend_body = [
                '        if items.__class__ is self.__class__:',
                '            self._len += items._len',
                '            return',
                '        for item in items:',
                '            self.append(item)',
            ]
        else:
            extend_body = [
                '        if items.__class__ is self.__class__:',
                *[f'            self.{c.col_attr}.extend(items.{c.col_attr})' for c in cols],
                '            return',
                '        for item in items:',
                '            self.append(item)',
            ]
        funcs.append(_GenFunc('extend', _FuncSrc(('self', 'items'), extend_body)))

        # insert
        if not cols:
            insert_body = [
                f'        icls = {_SOA_TYPE_LOCAL}(item)',
                f'        if icls is not {_SOA_CLS_LOCAL} and icls is not {_SOA_VIEW_ATTR}:',
                (
                    f'            raise {_SOA_TYPE_ERROR_LOCAL}('
                    f'f"expected {{{_SOA_CLS_LOCAL}.__qualname__}}, got {{icls.__qualname__}}")'
                ),
                '        self._len += 1',
            ]
        else:
            insert_body = [
                f'        icls = {_SOA_TYPE_LOCAL}(item)',
                f'        if icls is {_SOA_CLS_LOCAL}:',
                *[
                    f'            self.{c.col_attr}.insert(idx, {c.encode_expr(f"item.{c.slot_name}")})'
                    for c in cols
                ],
                f'        elif icls is {_SOA_VIEW_ATTR}:',
                '            src = item._soa',
                '            si = item._idx',
                *[
                    f'            self.{c.col_attr}.insert(idx, src.{c.col_attr}[si])'
                    for c in cols
                ],
                '        else:',
                (
                    f'            raise {_SOA_TYPE_ERROR_LOCAL}('
                    f'f"expected {{{_SOA_CLS_LOCAL}.__qualname__}}, got {{icls.__qualname__}}")'
                ),
            ]
        funcs.append(_GenFunc('insert', _FuncSrc(('self', 'idx', 'item'), insert_body)))

        # materialize(idx) -> real owning dataclass instance (direct slot population, skips __post_init__!)
        if not cols:
            mat_body = [
                '        n = self._len',
                '        if idx < 0:',
                '            idx += n',
                '        if idx < 0 or idx >= n:',
                f'            raise {_SOA_INDEX_ERROR_LOCAL}("Soa index out of range")',
                f'        return {_SOA_OBJ_NEW_LOCAL}({_SOA_CLS_LOCAL})',
            ]
        else:
            mat_body = [
                f'        n = {len_expr}',
                '        if idx < 0:',
                '            idx += n',
                '        if idx < 0 or idx >= n:',
                f'            raise {_SOA_INDEX_ERROR_LOCAL}("Soa index out of range")',
                f'        obj = {_SOA_OBJ_NEW_LOCAL}({_SOA_CLS_LOCAL})',
                *[
                    f'        {_SOA_OBJ_SETATTR_LOCAL}(obj, {c.slot_name!r}, {c.read_expr("self", "idx")})'
                    for c in cols
                ],
                '        return obj',
            ]
        funcs.append(_GenFunc('materialize', _FuncSrc(('self', 'idx'), mat_body)))

        # pop(idx=-1) -> materialized real dataclass instance (never a dangling view!)
        if not cols:
            pop_body = [
                '        n = self._len',
                '        if n == 0:',
                f'            raise {_SOA_INDEX_ERROR_LOCAL}("pop from empty Soa")',
                '        if idx < 0:',
                '            idx += n',
                '        if idx < 0 or idx >= n:',
                f'            raise {_SOA_INDEX_ERROR_LOCAL}("pop index out of range")',
                '        self._len = n - 1',
                f'        return {_SOA_OBJ_NEW_LOCAL}({_SOA_CLS_LOCAL})',
            ]
        else:
            pop_body = [
                f'        n = {len_expr}',
                '        if n == 0:',
                f'            raise {_SOA_INDEX_ERROR_LOCAL}("pop from empty Soa")',
                '        if idx < 0:',
                '            idx += n',
                '        if idx < 0 or idx >= n:',
                f'            raise {_SOA_INDEX_ERROR_LOCAL}("pop index out of range")',
                '        res = self.materialize(idx)',
                *[f'        self.{c.col_attr}.pop(idx)' for c in cols],
                '        return res',
            ]
        funcs.append(_GenFunc('pop', _FuncSrc(('self', 'idx=-1'), pop_body)))

        # clear
        if not cols:
            clear_body = ['        self._len = 0']
        else:
            clear_body = [
                (
                    f'        del self.{c.col_attr}[:]'
                    if c.typecode is not None
                    else f'        self.{c.col_attr}.clear()'
                )
                for c in cols
            ]
        funcs.append(_GenFunc('clear', _FuncSrc(('self',), clear_body)))

        # copy
        if not cols:
            copy_body = [
                f'        out = {_SOA_OBJ_NEW_LOCAL}(self.__class__)',
                '        out._len = self._len',
                '        return out',
            ]
        else:
            copy_body = [
                f'        out = {_SOA_OBJ_NEW_LOCAL}(self.__class__)',
                *[
                    (
                        f'        out.{c.col_attr} = self.{c.col_attr}[:]'
                        if c.typecode is not None
                        else f'        out.{c.col_attr} = self.{c.col_attr}.copy()'
                    )
                    for c in cols
                ],
                '        return out',
            ]
        funcs.append(_GenFunc('copy', _FuncSrc(('self',), copy_body)))

        # reverse
        if not cols:
            rev_body = ['        pass']
        else:
            rev_body = [f'        self.{c.col_attr}.reverse()' for c in cols]
        funcs.append(_GenFunc('reverse', _FuncSrc(('self',), rev_body)))

        # _shrink_tail(n): cold helper for large tail deletions (> 64) so `replace_reversed` stays Generic-free.
        if cols:
            funcs.append(_GenFunc(
                '_shrink_tail',
                _FuncSrc(('self', 'n'), [f'        del self.{c.col_attr}[n:]' for c in cols]),
            ))

        # replace_reversed(src, n): replace `self` in-place with `src[n - 1::-1]`, reusing column buffers in place.
        if not cols:
            rep_rev_body = [
                '        if src.__class__ is not self.__class__:',
                (
                    f'            raise {_SOA_TYPE_ERROR_LOCAL}('
                    f'f"expected Soa({{{_SOA_CLS_LOCAL}.__qualname__}}), got {{{_SOA_TYPE_LOCAL}(src).__qualname__}}")'
                ),
                '        if n < 0 or n > src._len:',
                f'            raise {_SOA_INDEX_ERROR_LOCAL}("Soa slice length out of range")',
                '        self._len = n',
            ]
        else:
            rep_rev_body = [
                '        if src.__class__ is not self.__class__:',
                (
                    f'            raise {_SOA_TYPE_ERROR_LOCAL}('
                    f'f"expected Soa({{{_SOA_CLS_LOCAL}.__qualname__}}), got {{{_SOA_TYPE_LOCAL}(src).__qualname__}}")'
                ),
                f'        if n < 0 or n > len(src.{cols[0].col_attr}):',
                f'            raise {_SOA_INDEX_ERROR_LOCAL}("Soa slice length out of range")',
                '        if n == 0:',
                *[f'            self.{c.col_attr}.clear()' for c in cols],
                '            return',
                '        if self is src:',
                f'            cur_s = len(self.{cols[0].col_attr})',
                '            if n < cur_s:',
                '                if cur_s - n <= 64:',
                *[f'                    d{i} = self.{c.col_attr}' for i, c in enumerate(cols)],
                '                    for _ in range(cur_s - n):',
                *[f'                        d{i}.pop()' for i in range(len(cols))],
                '                else:',
                '                    self._shrink_tail(n)',
                *[f'            self.{c.col_attr}.reverse()' for c in cols],
                '            return',
                f'        cur = len(self.{cols[0].col_attr})',
                *[f'        d{i} = self.{c.col_attr}' for i, c in enumerate(cols)],
                *[f'        s{i} = src.{c.col_attr}' for i, c in enumerate(cols)],
                '        if n <= cur:',
                '            j = n - 1',
                '            for k in range(n):',
                *[f'                d{i}[k] = s{i}[j]' for i in range(len(cols))],
                '                j -= 1',
                '            if n < cur:',
                '                if cur - n <= 64:',
                '                    for _ in range(cur - n):',
                *[f'                        d{i}.pop()' for i in range(len(cols))],
                '                else:',
                '                    self._shrink_tail(n)',
                '            return',
                '        j = n - 1',
                '        for k in range(cur):',
                *[f'            d{i}[k] = s{i}[j]' for i in range(len(cols))],
                '            j -= 1',
                '        while j >= 0:',
                *[f'            d{i}.append(s{i}[j])' for i in range(len(cols))],
                '            j -= 1',
            ]
        funcs.append(_GenFunc('replace_reversed', _FuncSrc(('self', 'src', 'n'), rep_rev_body)))

        # __add__ / __iadd__
        if not cols:
            add_body = [
                '        if other.__class__ is not self.__class__:',
                '            return NotImplemented',
                f'        out = {_SOA_OBJ_NEW_LOCAL}(self.__class__)',
                '        out._len = self._len + other._len',
                '        return out',
            ]
        else:
            add_body = [
                '        if other.__class__ is not self.__class__:',
                '            return NotImplemented',
                f'        out = {_SOA_OBJ_NEW_LOCAL}(self.__class__)',
                *[f'        out.{c.col_attr} = self.{c.col_attr} + other.{c.col_attr}' for c in cols],
                '        return out',
            ]
        funcs.append(_GenFunc('__add__', _FuncSrc(('self', 'other'), add_body)))
        funcs.append(_GenFunc(
            '__iadd__',
            _FuncSrc(('self', 'other'), ['        self.extend(other)', '        return self']),
        ))

        # to_list / __iter__ / __reversed__
        funcs.append(_GenFunc(
            'to_list',
            _FuncSrc(('self',), [f'        return [self.materialize(i) for i in range({len_expr})]']),
        ))
        funcs.append(_GenFunc(
            '__iter__',
            _FuncSrc(
                ('self',),
                [
                    f'        for i in range({len_expr}):',
                    f'            yield {_SOA_VIEW_ATTR}(self, i)',
                ],
            ),
        ))
        funcs.append(_GenFunc(
            '__reversed__',
            _FuncSrc(
                ('self',),
                [
                    f'        for i in range({len_expr} - 1, -1, -1):',
                    f'            yield {_SOA_VIEW_ATTR}(self, i)',
                ],
            ),
        ))

        # __eq__ / __repr__
        if not cols:
            eq_body = [
                '        if self is other:',
                '            return True',
                '        if other.__class__ is self.__class__:',
                '            return self._len == other._len',
                '        return NotImplemented',
            ]
        else:
            eq_body = [
                '        if self is other:',
                '            return True',
                '        if other.__class__ is self.__class__:',
                '            return (',
                *[
                    f'                self.{c.col_attr} == other.{c.col_attr}{" and" if i < len(cols) - 1 else ""}'
                    for i, c in enumerate(cols)
                ],
                '            )',
                '        return NotImplemented',
            ]
        funcs.append(_GenFunc('__eq__', _FuncSrc(('self', 'other'), eq_body)))
        funcs.append(_GenFunc(
            '__repr__',
            _FuncSrc(
                ('self',),
                [
                    f'        items = ", ".join(repr(self[i]) for i in range({len_expr}))',
                    f'        return f"Soa({{{_SOA_CLS_LOCAL}.__qualname__}}, [{{items}}])"',
                ],
            ),
        ))

        # Pickle support (__getstate__ / __setstate__ / __reduce__)
        if not cols:
            getstate_body = ['        return (self._len,)']
            setstate_body = ['        self._len = state[0]']
        else:
            getstate_body = [
                '        return (',
                *[f'            self.{c.col_attr},' for c in cols],
                '        )',
            ]
            setstate_body = [
                *[f'        self.{c.col_attr} = state[{i}]' for i, c in enumerate(cols)],
            ]
        funcs.append(_GenFunc('__getstate__', _FuncSrc(('self',), getstate_body)))
        funcs.append(_GenFunc('__setstate__', _FuncSrc(('self', 'state'), setstate_body)))
        funcs.append(_GenFunc(
            '__reduce__',
            _FuncSrc(('self',), [f'        return ({_SOA_UNPICKLE_LOCAL}, ({_SOA_CLS_LOCAL}, self.__getstate__()))']),
        ))

        return _GenClass(
            _SOA_STORAGE_ATTR,
            _ClassSrc(
                bases=(_SOA_BASE_LOCAL,),
                body=storage_body,
                funcs=funcs,
            ),
            locals=storage_locals,
            unconditional_add=True,
        )

    def process(self) -> _AspectProcessor._ProcessResult | None:
        if not self._ctx.class_extra_options().soa:
            return None

        cols = _plan_soa_columns(self._ctx)
        col_by_slot = {c.slot_name: c for c in cols}
        orig_cls = self._ctx.cls
        use_nogc_view = bool(self._ctx.class_struct_options().no_gc)
        slot_meta = tuple((c.slot_name, c.col_attr, c.is_bool) for c in cols)

        view_gen = self._build_view_class(cols, col_by_slot)
        storage_gen = self._build_storage_class(cols)

        def post_rebuild(ret_cls: type) -> None:
            orig_view_cls: type = getattr(ret_cls, _SOA_VIEW_ATTR)
            storage_cls: type = getattr(ret_cls, _SOA_STORAGE_ATTR)

            view_cls = orig_view_cls
            if use_nogc_view:
                view_cls = _make_soa_view_struct(orig_view_cls)
                setattr(ret_cls, _SOA_VIEW_ATTR, view_cls)

            repl: dict[int, ta.Any] = {}
            if ret_cls is not orig_cls:
                repl[id(orig_cls)] = ret_cls
            if view_cls is not orig_view_cls:
                repl[id(orig_view_cls)] = view_cls
            if repl:
                _rebind_closure_cells(view_cls, repl)
                _rebind_closure_cells(storage_cls, repl)

            # Attach dataclass introspection metadata so `view` works with `dc` utilities (`dc.fields`,
            # `dc.is_dataclass`, `dc.asdict`, `dc.astuple`, `dc.replace` -> returns an instance of `ret_cls`).
            setattr(view_cls, _FIELDS, getattr(ret_cls, _FIELDS))
            setattr(view_cls, _PARAMS, getattr(ret_cls, _PARAMS))
            setattr(view_cls, _FIELD_NAMES_ATTR, getattr(ret_cls, _FIELD_NAMES_ATTR))
            setattr(view_cls, _SOA_CLS_ATTR, ret_cls)
            setattr(view_cls, '__replace__', replace)
            if hasattr(ret_cls, '__match_args__'):
                setattr(view_cls, '__match_args__', getattr(ret_cls, '__match_args__'))

            setattr(storage_cls, _SOA_CLS_ATTR, ret_cls)
            setattr(storage_cls, _SOA_VIEW_ATTR, view_cls)
            setattr(storage_cls, _SOA_SLOT_NAMES_ATTR, slot_meta)

            _copy_user_methods_to_view(ret_cls, view_cls)

        return _AspectProcessor._ProcessResult(
            classes=[view_gen, storage_gen],
            post_rebuild=post_rebuild,
        )
