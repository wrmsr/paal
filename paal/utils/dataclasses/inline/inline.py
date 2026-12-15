# ruff: noqa: SLF001 I001
"""
Pure-Python inline value-field planning for `field_extra_options(inline=True)`.

An inlined field replaces its own slot on the containing dataclass with flat backing slots for the target frozen+slots
dataclass's fields (recursively) and exposes the logical field via a generated `@property` (and setter on mutable
containers). Semantics are 100% identical between `ceval` and HIR; HIR inlines the property getter/setter and eliminates
temporary value allocations via escape analysis.
"""
import annotationlib
import dataclasses as dc
import sys
import typing as ta

from .. import internals as dci
from dataclasses import (  # type: ignore[attr-defined]  # noqa
    _DataclassParams,  # noqa
    _FIELD,  # noqa
    _FIELDS,  # noqa
    _FIELD_INITVAR,  # noqa
    _PARAMS,  # noqa
    _POST_INIT_NAME,  # noqa
    _fields_in_init_order,  # noqa
)

from ...reflect import get_optional_alias_arg
from ...reflect import is_optional_alias
from ..extras import get_field_extra_options
from ..fields_ import make_field
from ..names import _BUILTIN_TYPE_ERROR_LOCAL
from ..names import _BUILTIN_TYPE_LOCAL
from ..names import _COMPUTE_HASH_ATTR
from ..names import _GENERATED_ATTR
from ..names import _HAS_INLINE_ATTR_PREFIX
from ..names import _INLINE_CLS_ATTR_PREFIX
from ..names import _INLINE_PLANS_ATTR
from ..names import _INLINE_SLOT_ATTR_PREFIX
from ..names import _OBJECT_SETATTR_LOCAL
from ..processing.base import _AspectProcessor
from ..processing.codegen import _FuncSrc
from ..processing.codegen import _GenFunc
from ..processing.slots import _get_inherited_slots
from ..structs import field_struct_options
from ..structs import get_class_struct_options
from ..structs import get_field_struct_options
from ..unboxed import UnboxedType
from ..unboxed import _infer_auto_unboxed


##


_ZERO_EXPR_BY_UNBOXED: ta.Mapping[str, str] = {
    'bool': 'False',
    'i8': '0',
    'u8': '0',
    'i16': '0',
    'u16': '0',
    'i32': '0',
    'u32': '0',
    'i64': '0',
    'u64': '0',
    'f32': '0.0',
    'f64': '0.0',
}


def _inline_slot_name(parts: ta.Sequence[str]) -> str:
    # Starts and ends with `__` so Python never applies class-private name mangling even inside an AOT class body.
    return f'__{_INLINE_SLOT_ATTR_PREFIX}__{"__".join(parts)}__'


def _inline_present_slot_name(parts: ta.Sequence[str]) -> str:
    # Disjoint prefix from `_inline_slot_name` so a target field named `present` can never collide.
    return f'__{_HAS_INLINE_ATTR_PREFIX}__{"__".join(parts)}__'


def _inline_cls_local(parts: ta.Sequence[str]) -> str:
    return f'__{_INLINE_CLS_ATTR_PREFIX}__{"__".join(parts)}__'


def _make_present_field(slot_name: str) -> dc.Field:
    return field_struct_options(unboxed='bool')(make_field(slot_name, bool))


@dc.dataclass(frozen=True, kw_only=True)
class _InlineLeafSlot:
    slot_name: str
    source_attr: str
    field: dc.Field
    zero_expr: str


@dc.dataclass(frozen=True, kw_only=True)
class _InlineCtorArg:
    name: str
    kw_only: bool
    slot_name: str | None = None
    nested: _InlineCtorNode | None = None


@dc.dataclass(frozen=True, kw_only=True)
class _InlineCtorNode:
    cls_local: str
    target_cls: type
    args: tuple[_InlineCtorArg, ...]
    present_slot: str | None = None


@dc.dataclass(frozen=True, kw_only=True)
class _InlineTupleNode:
    """Nested tuple expression tree over backing slot names (for flat `__hash__` / ordering)."""

    items: tuple[str | _InlineTupleNode, ...]
    present_slot: str | None = None


@dc.dataclass(frozen=True, kw_only=True)
class _InlineFieldPlan:
    field_name: str
    target_cls: type
    cls_local: str
    cls_locals: ta.Mapping[str, type]
    leaf_slots: tuple[_InlineLeafSlot, ...]
    ctor_node: _InlineCtorNode
    flat_eq_slots: tuple[str, ...] | None
    flat_hash_tree: _InlineTupleNode | None
    flat_order_tree: _InlineTupleNode | None
    nullable: bool = False
    present_slot: str | None = None
    present_field: dc.Field | None = None
    own: bool = True

    def all_slot_names(self) -> tuple[str, ...]:
        if self.present_slot is not None:
            return (self.present_slot, *(leaf.slot_name for leaf in self.leaf_slots))
        return tuple(leaf.slot_name for leaf in self.leaf_slots)

    def all_slot_fields(self) -> tuple[dc.Field, ...]:
        if self.present_field is not None:
            return (self.present_field, *(leaf.field for leaf in self.leaf_slots))
        return tuple(leaf.field for leaf in self.leaf_slots)


##


def _is_generated_fn(fn: ta.Any) -> bool:
    if fn is None:
        return False
    if getattr(fn, _GENERATED_ATTR, False):
        return True
    ann = getattr(fn, '__annotate__', None)
    return bool(ann is not None and getattr(ann, _GENERATED_ATTR, False))


def _is_generated_init(cls: type) -> bool:
    params = getattr(cls, _PARAMS, None)
    if params is None or not params.init:
        return False
    init = cls.__dict__.get('__init__')
    if init is None:
        return False
    return _is_generated_fn(init)


def _has_default_eq(cls: type) -> bool:
    params = getattr(cls, _PARAMS, None)
    if params is None or not params.eq:
        return False
    eq_fn = cls.__dict__.get('__eq__')
    if eq_fn is None:
        return False
    return _is_generated_fn(eq_fn)


def _has_default_order(cls: type) -> bool:
    params = getattr(cls, _PARAMS, None)
    if params is None or not params.order or not params.eq:
        return False
    return all(_is_generated_fn(cls.__dict__.get(m)) for m in ('__lt__', '__le__', '__gt__', '__ge__'))


def _has_default_hash(cls: type) -> bool:
    params = getattr(cls, _PARAMS, None)
    if params is None or not params.eq or not params.frozen:
        return False
    compute = cls.__dict__.get(_COMPUTE_HASH_ATTR)
    if compute is not None and _is_generated_fn(compute):
        return True
    hash_fn = cls.__dict__.get('__hash__')
    if hash_fn is None:
        return False
    return _is_generated_fn(hash_fn)


def _resolve_type_expr(cls: type, field_name: str, raw: ta.Any) -> ta.Any:
    if isinstance(raw, type):
        return raw

    mod = sys.modules.get(cls.__module__)
    mod_globals: dict[str, ta.Any] = mod.__dict__ if mod is not None else {}

    if isinstance(raw, annotationlib.ForwardRef):
        try:
            return raw.evaluate(globals=mod_globals, owner=cls)
        except Exception as e:
            raise TypeError(
                f'{cls.__name__}.{field_name}: cannot resolve inline field annotation {raw!r}: {e}',
            ) from e

    if isinstance(raw, str):
        try:
            return eval(raw, mod_globals)  # noqa: S307
        except Exception as e:
            raise TypeError(
                f'{cls.__name__}.{field_name}: cannot resolve inline field annotation {raw!r}: {e}',
            ) from e

    return raw


def _validate_target_cls(owner_cls: type, field_name: str, target: ta.Any) -> type:
    if not isinstance(target, type) or not dc.is_dataclass(target):
        raise TypeError(
            f'{owner_cls.__name__}.{field_name}: inline target must be a concrete dataclass type, got {target!r}',
        )

    params = getattr(target, _PARAMS, None)
    if params is None:
        raise TypeError(f'{owner_cls.__name__}.{field_name}: inline target {target.__name__} has no dataclass params')
    if not params.frozen:
        raise TypeError(
            f'{owner_cls.__name__}.{field_name}: inline target {target.__name__} must be frozen=True',
        )
    if not params.slots or getattr(target, '__dictoffset__', 0) != 0:
        raise TypeError(
            f'{owner_cls.__name__}.{field_name}: inline target {target.__name__} must have slots=True and no __dict__',
        )

    if hasattr(target, _POST_INIT_NAME):
        raise TypeError(
            f'{owner_cls.__name__}.{field_name}: inline target {target.__name__} must not define __post_init__',
        )
    if not _is_generated_init(target):
        raise TypeError(
            f'{owner_cls.__name__}.{field_name}: inline target {target.__name__} must use default generated __init__',
        )

    target_fields = getattr(target, _FIELDS)
    for tf in target_fields.values():
        if tf._field_type is _FIELD_INITVAR:
            raise TypeError(
                f'{owner_cls.__name__}.{field_name}: inline target {target.__name__} must not have InitVar {tf.name!r}',
            )
        if tf._field_type is _FIELD and not tf.init:
            raise TypeError(
                f'{owner_cls.__name__}.{field_name}: inline target {target.__name__} '
                f'field {tf.name!r} must have init=True',
            )

    return target


def _effective_leaf_unboxed(target_cls: type, tf: dc.Field) -> UnboxedType | ta.Literal[False]:
    cso = get_class_struct_options(target_cls)
    fso = get_field_struct_options(target_cls, tf)
    if cso.unboxed is False or fso.unboxed is False:
        return False
    if isinstance(fso.unboxed, str):
        return fso.unboxed
    if cso.unboxed == 'auto':
        inferred = _infer_auto_unboxed(target_cls, tf)
        return ta.cast(UnboxedType, inferred) if inferred != 'obj' else False
    return False


def _build_inline_plan(
        owner_cls: type,
        f: dc.Field,
        target_cls: type,
        *,
        nullable: bool = False,
) -> _InlineFieldPlan:
    cls_locals: dict[str, type] = {}
    leaf_slots: list[_InlineLeafSlot] = []

    def build_node(
            tcls: type,
            path: tuple[str, ...],
            *,
            node_nullable: bool,
            top_level: bool,
    ) -> tuple[_InlineCtorNode, list[str] | None, _InlineTupleNode | None, _InlineTupleNode | None]:
        cls_local = _inline_cls_local(path)
        cls_locals[cls_local] = tcls

        present_slot: str | None = _inline_present_slot_name(path) if node_nullable else None
        if present_slot is not None and not top_level:
            # Nested nullable inline field: copy presence flag directly from the immediate target's backing slot.
            nested_src_present = _inline_present_slot_name(path[1:])
            leaf_slots.append(_InlineLeafSlot(
                slot_name=present_slot,
                source_attr=nested_src_present,
                field=_make_present_field(present_slot),
                zero_expr='False',
            ))

        t_fields_map: ta.Mapping[str, dc.Field] = getattr(tcls, _FIELDS)
        t_inst_fields = [tf for tf in t_fields_map.values() if tf._field_type is _FIELD]  # type: ignore[attr-defined]
        std_flds, kw_flds = _fields_in_init_order(t_inst_fields)
        kw_names = {tf.name for tf in kw_flds}
        ordered_init = [*std_flds, *kw_flds]

        t_inline_plans: ta.Mapping[str, _InlineFieldPlan] = getattr(tcls, _INLINE_PLANS_ATTR, {})

        ctor_args: list[_InlineCtorArg] = []
        eq_ok = _has_default_eq(tcls)
        hash_ok = _has_default_hash(tcls)
        order_ok = _has_default_order(tcls) and not node_nullable

        eq_by_name: dict[str, list[str] | None] = {}
        hash_by_name: dict[str, str | _InlineTupleNode | None] = {}
        order_by_name: dict[str, str | _InlineTupleNode | None] = {}

        for tf in ordered_init:
            sub_path = (*path, tf.name)
            sub_plan = t_inline_plans.get(tf.name)
            if sub_plan is not None:
                sub_node, sub_eq, sub_hash, sub_order = build_node(
                    sub_plan.target_cls,
                    sub_path,
                    node_nullable=sub_plan.nullable,
                    top_level=False,
                )
                ctor_args.append(_InlineCtorArg(name=tf.name, kw_only=tf.name in kw_names, nested=sub_node))
                eq_by_name[tf.name] = sub_eq
                hash_by_name[tf.name] = sub_hash
                order_by_name[tf.name] = sub_order
            else:
                slot_name = _inline_slot_name(sub_path)
                # When unpacking the immediate target instance, read its flat backing slot directly if nested, or
                # `tf.name` if top-level leaf.
                if top_level:
                    src_attr = tf.name
                else:
                    # `path[1:]` is the path relative to `target_cls` itself.
                    src_attr = _inline_slot_name((*path[1:], tf.name))
                eff_ub = _effective_leaf_unboxed(tcls, tf)
                backing_fld = field_struct_options(unboxed=eff_ub)(make_field(slot_name, tf.type))
                zero_expr = _ZERO_EXPR_BY_UNBOXED[eff_ub] if isinstance(eff_ub, str) else 'None'
                leaf_slots.append(_InlineLeafSlot(
                    slot_name=slot_name,
                    source_attr=src_attr,
                    field=backing_fld,
                    zero_expr=zero_expr,
                ))
                ctor_args.append(_InlineCtorArg(name=tf.name, kw_only=tf.name in kw_names, slot_name=slot_name))
                eq_by_name[tf.name] = [slot_name]
                hash_by_name[tf.name] = slot_name
                order_by_name[tf.name] = slot_name

        # Assemble flat eq / hash / order in declaration order (`t_inst_fields`).
        flat_eq: list[str] | None = ([present_slot] if present_slot is not None else []) if eq_ok else None
        if flat_eq is not None:
            for tf in t_inst_fields:
                if not tf.compare:
                    continue
                sub_eq = eq_by_name[tf.name]
                if sub_eq is None:
                    flat_eq = None
                    break
                flat_eq.extend(sub_eq)

        flat_hash: _InlineTupleNode | None = None
        if hash_ok:
            h_items: list[str | _InlineTupleNode] = []
            for tf in t_inst_fields:
                if not (tf.compare if tf.hash is None else tf.hash):
                    continue
                sub_h = hash_by_name[tf.name]
                if sub_h is None:
                    h_items = []
                    hash_ok = False
                    break
                h_items.append(sub_h)
            if hash_ok:
                flat_hash = _InlineTupleNode(items=tuple(h_items), present_slot=present_slot)

        flat_order: _InlineTupleNode | None = None
        if order_ok:
            o_items: list[str | _InlineTupleNode] = []
            for tf in t_inst_fields:
                if not tf.compare:
                    continue
                sub_o = order_by_name[tf.name]
                if sub_o is None:
                    o_items = []
                    order_ok = False
                    break
                o_items.append(sub_o)
            if order_ok:
                flat_order = _InlineTupleNode(items=tuple(o_items))

        return (
            _InlineCtorNode(
                cls_local=cls_local,
                target_cls=tcls,
                args=tuple(ctor_args),
                present_slot=None if top_level else present_slot,
            ),
            flat_eq,
            flat_hash,
            flat_order,
        )

    ctor_node, flat_eq, flat_hash, flat_order = build_node(
        target_cls,
        (f.name,),
        node_nullable=nullable,
        top_level=True,
    )
    top_present_slot = _inline_present_slot_name((f.name,)) if nullable else None
    top_present_field = _make_present_field(top_present_slot) if top_present_slot is not None else None

    return _InlineFieldPlan(
        field_name=f.name,
        target_cls=target_cls,
        cls_local=_inline_cls_local((f.name,)),
        cls_locals=cls_locals,
        leaf_slots=tuple(leaf_slots),
        ctor_node=ctor_node,
        flat_eq_slots=tuple(flat_eq) if flat_eq is not None else None,
        flat_hash_tree=flat_hash,
        flat_order_tree=flat_order,
        nullable=nullable,
        present_slot=top_present_slot,
        present_field=top_present_field,
        own=True,
    )


def plan_inline_fields(
        cls: type,
        params: dci.DataclassParams,
        instance_fields: ta.Sequence[dc.Field],
) -> dict[str, _InlineFieldPlan]:
    """Validate and build `_InlineFieldPlan`s (own and inherited) for `cls`."""

    inherited: dict[str, _InlineFieldPlan] = {}
    for base in cls.__mro__[-1:0:-1]:
        base_plans = getattr(base, _INLINE_PLANS_ATTR, None)
        if base_plans:
            for name, bp in base_plans.items():
                inherited[name] = dc.replace(bp, own=False)

    plans: dict[str, _InlineFieldPlan] = dict(inherited)
    taken_slots: set[str] = set(_get_inherited_slots(cls))
    for f in instance_fields:
        taken_slots.add(f.name)

    cls_ann = annotationlib.get_annotations(cls, format=annotationlib.Format.FORWARDREF)

    for f in instance_fields:
        f_extra = get_field_extra_options(cls, f)
        inh = inherited.get(f.name)
        if not f_extra.inline:
            if inh is not None:
                raise TypeError(
                    f'{cls.__name__}.{f.name}: cannot override inherited inline field without inline=True',
                )
            continue

        # If this field is strictly inherited without redeclaration on `cls`, keep the inherited plan (`own=False`).
        if inh is not None and f.name not in cls_ann:
            continue

        f_struct = get_field_struct_options(cls, f)
        if f_struct.unboxed is not None:
            raise TypeError(f'{cls.__name__}.{f.name}: inline cannot be combined with unboxed')
        if not params.slots:
            raise TypeError(f'{cls.__name__}.{f.name}: inline requires slots=True')

        resolved = _resolve_type_expr(cls, f.name, f.type)
        if is_optional_alias(resolved):
            nullable = True
            target_raw = _resolve_type_expr(cls, f.name, get_optional_alias_arg(resolved))
        else:
            nullable = False
            target_raw = resolved
        target_cls = _validate_target_cls(cls, f.name, target_raw)
        if f.default is not dc.MISSING:
            if f.default is None:
                if not nullable:
                    raise TypeError(
                        f'{cls.__name__}.{f.name}: inline default must be exact {target_cls.__qualname__}, '
                        f'got NoneType',
                    )
            elif type(f.default) is not target_cls:
                expected_desc = f'{target_cls.__qualname__} or None' if nullable else target_cls.__qualname__
                raise TypeError(
                    f'{cls.__name__}.{f.name}: inline default must be exact {expected_desc}, '
                    f'got {type(f.default).__qualname__}',
                )

        if inh is not None:
            if inh.target_cls is not target_cls or inh.nullable != nullable:
                new_desc = f'{target_cls.__name__} | None' if nullable else target_cls.__name__
                old_desc = f'{inh.target_cls.__name__} | None' if inh.nullable else inh.target_cls.__name__
                raise TypeError(
                    f'{cls.__name__}.{f.name}: cannot redeclare inherited inline field with different type '
                    f'({new_desc} vs {old_desc})',
                )
            continue

        plan = _build_inline_plan(cls, f, target_cls, nullable=nullable)
        for slot_name in plan.all_slot_names():
            if slot_name in taken_slots or slot_name in cls.__dict__:
                raise TypeError(
                    f'{cls.__name__}.{f.name}: inline backing slot {slot_name!r} collides with existing attribute',
                )
            taken_slots.add(slot_name)
        plans[f.name] = plan

    return plans


##


def render_ctor_expr(
        node: _InlineCtorNode,
        self_name: str,
        indent: str,
        *,
        slot_expr: ta.Callable[[str], str] | None = None,
) -> list[str]:
    """Render a clean, readable constructor call for an inline property getter."""

    def _slot(name: str) -> str:
        return slot_expr(name) if slot_expr is not None else f'{self_name}.{name}'

    if node.present_slot is not None:
        if not node.args:
            return [f'{indent}({node.cls_local}() if {_slot(node.present_slot)} else None)']
        inner_indent = indent + '    '
        ctor_lines = render_ctor_expr(
            dc.replace(node, present_slot=None), self_name, inner_indent, slot_expr=slot_expr,
        )
        return [
            f'{indent}(',
            *ctor_lines,
            f'{inner_indent}if {_slot(node.present_slot)}',
            f'{inner_indent}else None',
            f'{indent})',
        ]

    if not node.args:
        return [f'{indent}{node.cls_local}()']
    lines = [f'{indent}{node.cls_local}(']
    inner_indent = indent + '    '
    for arg in node.args:
        prefix = f'{arg.name}=' if arg.kw_only else ''
        if arg.nested is not None:
            sub_lines = render_ctor_expr(arg.nested, self_name, inner_indent, slot_expr=slot_expr)
            if prefix:
                sub_lines[0] = f'{inner_indent}{prefix}{sub_lines[0].lstrip()}'
            sub_lines[-1] = f'{sub_lines[-1]},'
            lines.extend(sub_lines)
        else:
            if arg.slot_name is None:
                raise TypeError(f'inline ctor arg {arg.name!r} missing slot_name')
            lines.append(f'{inner_indent}{prefix}{_slot(arg.slot_name)},')
    lines.append(f'{indent})')
    return lines


def render_tuple_expr(
        node: _InlineTupleNode,
        obj_name: str,
        *,
        slot_expr: ta.Callable[[str], str] | None = None,
) -> str:
    """Render a clean inline tuple expression for flat `__hash__` / ordering."""

    def _slot(name: str) -> str:
        return slot_expr(name) if slot_expr is not None else f'{obj_name}.{name}'

    parts: list[str] = []
    for item in node.items:
        if isinstance(item, _InlineTupleNode):
            parts.append(render_tuple_expr(item, obj_name, slot_expr=slot_expr))
        else:
            parts.append(_slot(item))
    if not parts:
        tup = '()'
    elif len(parts) == 1:
        tup = f'({parts[0]},)'
    else:
        tup = f'({", ".join(parts)})'
    if node.present_slot is not None:
        return f'({tup} if {_slot(node.present_slot)} else None)'
    return tup


##


class _InlineProcessor(_AspectProcessor):
    def _build_getter_src(self, plan: _InlineFieldPlan) -> _FuncSrc:
        ctor_lines = render_ctor_expr(plan.ctor_node, 'self', '        ')
        ctor_lines[0] = f'        return {ctor_lines[0].lstrip()}'
        if plan.nullable:
            present_slot = plan.present_slot
            if present_slot is None:
                raise TypeError(f'nullable inline plan {plan.field_name!r} missing present_slot')
            body = [
                f'        if not self.{present_slot}:',
                '            return None',
                *ctor_lines,
            ]
        else:
            body = ctor_lines
        return _FuncSrc(
            ('self',),
            body,
            decorator='@property',
        )

    def _build_setter_src(self, plan: _InlineFieldPlan) -> _FuncSrc:
        if plan.nullable:
            present_slot = plan.present_slot
            if present_slot is None:
                raise TypeError(f'nullable inline plan {plan.field_name!r} missing present_slot')
            body: list[str] = [
                '        if value is None:',
                f'            self.{present_slot} = False',
                *[f'            self.{leaf.slot_name} = {leaf.zero_expr}' for leaf in plan.leaf_slots],
                '        else:',
                f'            if {_BUILTIN_TYPE_LOCAL}(value) is not {plan.cls_local}:',
                (
                    f'                raise {_BUILTIN_TYPE_ERROR_LOCAL}('
                    f'f"expected {{{plan.cls_local}.__qualname__}} or None, '
                    f'got {{{_BUILTIN_TYPE_LOCAL}(value).__qualname__}}"'
                    f')'
                ),
                f'            self.{present_slot} = True',
                *[f'            self.{leaf.slot_name} = value.{leaf.source_attr}' for leaf in plan.leaf_slots],
            ]
        else:
            body = [
                f'        if {_BUILTIN_TYPE_LOCAL}(value) is not {plan.cls_local}:',
                (
                    f'            raise {_BUILTIN_TYPE_ERROR_LOCAL}('
                    f'f"expected {{{plan.cls_local}.__qualname__}}, got {{{_BUILTIN_TYPE_LOCAL}(value).__qualname__}}"'
                    f')'
                ),
                *[f'        self.{leaf.slot_name} = value.{leaf.source_attr}' for leaf in plan.leaf_slots],
            ]
        return _FuncSrc(
            ('self', 'value'),
            body,
            decorator=f'@{plan.field_name}.setter',
        )

    def _all_physical_slot_names(self) -> list[str]:
        plans = self._ctx.inline_plans()
        out: list[str] = []
        for f in self._ctx.instance_fields():
            if (ip := plans.get(f.name)) is not None:
                out.extend(ip.all_slot_names())
            else:
                out.append(f.name)
        return out

    def _build_getstate_src(self, slots: ta.Sequence[str]) -> _FuncSrc:
        if not slots:
            body = ['        return ()']
        else:
            body = [
                '        return (',
                *[f'            self.{s},' for s in slots],
                '        )',
            ]
        return _FuncSrc(('self',), body)

    def _build_setstate_src(self, slots: ta.Sequence[str]) -> _FuncSrc:
        if not slots:
            body = ['        pass']
        else:
            body = [
                f'        {_OBJECT_SETATTR_LOCAL}(self, {s!r}, state[{i}])'
                for i, s in enumerate(slots)
            ]
        return _FuncSrc(('self', 'state'), body)

    def process(self) -> _AspectProcessor._ProcessResult | None:
        all_plans = self._ctx.inline_plans()
        if not all_plans:
            return None

        frozen = self._ctx.params.frozen
        funcs: list[_GenFunc] = []
        for ip in all_plans.values():
            if ip.own:
                ip_locals: dict[str, ta.Any] = dict(ip.cls_locals)
                if not frozen:
                    ip_locals[_BUILTIN_TYPE_LOCAL] = type
                    ip_locals[_BUILTIN_TYPE_ERROR_LOCAL] = TypeError
                funcs.append(_GenFunc(
                    ip.field_name,
                    lambda ip=ip: self._build_getter_src(ip),  # type: ignore[misc]
                    setter_src=None if frozen else (lambda ip=ip: self._build_setter_src(ip)),  # type: ignore[misc]
                    locals=ip_locals,
                    unconditional_add=True,
                ))

        if frozen:
            phys_slots = self._all_physical_slot_names()
            funcs.append(_GenFunc(
                '__getstate__',
                lambda phys_slots=phys_slots: self._build_getstate_src(phys_slots),  # type: ignore[misc]
            ))
            funcs.append(_GenFunc(
                '__setstate__',
                lambda phys_slots=phys_slots: self._build_setstate_src(phys_slots),  # type: ignore[misc]
                locals={_OBJECT_SETATTR_LOCAL: object.__setattr__},
            ))

        if not funcs:
            return None
        return _AspectProcessor._ProcessResult(funcs=funcs)
