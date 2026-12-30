"""
Pure-Python inline value-field planning (`InlineFieldPlan`, `InlinePlans` context item).

An inlined field replaces its own slot on the containing dataclass with flat backing slots for the target frozen+slots
dataclass's fields (recursively) and exposes the logical field via a generated `@property` (and setter on mutable
containers).
"""
import annotationlib
import dataclasses as dc
import sys
import typing as ta

from ...reflectlite import get_optional_alias_arg
from ...reflectlite import is_optional_alias
from .. import internals as dci
from ..fields_ import make_field
from ..names import INLINE_PLANS_ATTR
from ..names import STD_GENERATED_ATTR
from ..names import inline_present_slot_name
from ..names import inline_slot_name
from ..processing.base import ProcessingContext
from ..processing.base import Processor
from ..processing.fields import InstanceFields
from ..processing.phases import ProcessorPhase
from ..processing.registry import SlotPurpose
from ..processing.registry import register_processing_context_item_factory
from ..processing.registry import register_processor_type
from ..processing.registry import register_slot_contributor
from ..processing.slots import get_inherited_slots
from ..specs import field_options
from ..specs import get_class_options
from ..specs import get_field_options
from ..unboxed import UnboxedType
from ..unboxed import infer_auto_unboxed


##


_ZERO_EXPR_BY_UNBOXED: ta.Mapping[str, str] = frozendict({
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
})


def _cls_key(parts: ta.Sequence[str]) -> str:
    return '__'.join(parts)


def _make_present_field(slot_name: str) -> dc.Field:
    return make_field(slot_name, bool) | field_options(unboxed='bool')


@dc.dataclass(frozen=True, kw_only=True)
class InlineLeafSlot:
    slot_name: str
    source_attr: str
    field: dc.Field
    zero_expr: str

    def cache_key(self) -> tuple[str, str, str]:
        return (self.slot_name, self.source_attr, self.zero_expr)


@dc.dataclass(frozen=True, kw_only=True)
class InlineCtorArg:
    name: str
    kw_only: bool
    slot_name: str | None = None
    nested: InlineCtorNode | None = None

    def cache_key(self) -> tuple[ta.Any, ...]:
        return (
            self.name,
            self.kw_only,
            self.slot_name,
            self.nested.cache_key() if self.nested is not None else None,
        )


@dc.dataclass(frozen=True, kw_only=True)
class InlineCtorNode:
    cls_key: str
    target_cls: type
    args: tuple[InlineCtorArg, ...]
    present_slot: str | None = None

    def cache_key(self) -> tuple[ta.Any, ...]:
        return (
            self.cls_key,
            tuple(a.cache_key() for a in self.args),
            self.present_slot,
        )


@dc.dataclass(frozen=True, kw_only=True)
class InlineTupleNode:
    """Nested tuple expression tree over backing slot names (for flat `__hash__` / ordering)."""

    items: tuple[str | InlineTupleNode, ...]
    present_slot: str | None = None

    def cache_key(self) -> tuple[ta.Any, ...]:
        return (
            tuple(it.cache_key() if isinstance(it, InlineTupleNode) else it for it in self.items),
            self.present_slot,
        )


@dc.dataclass(frozen=True, kw_only=True)
class InlineFieldPlan:
    field_name: str
    target_cls: type
    cls_key: str
    cls_locals: ta.Mapping[str, type]
    leaf_slots: tuple[InlineLeafSlot, ...]
    ctor_node: InlineCtorNode
    flat_eq_slots: tuple[str, ...] | None
    flat_hash_tree: InlineTupleNode | None
    flat_order_tree: InlineTupleNode | None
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

    def cache_key(self) -> tuple[ta.Any, ...]:
        return (
            self.field_name,
            self.cls_key,
            tuple(leaf.cache_key() for leaf in self.leaf_slots),
            self.ctor_node.cache_key(),
            self.flat_eq_slots,
            self.flat_hash_tree.cache_key() if self.flat_hash_tree is not None else None,
            self.flat_order_tree.cache_key() if self.flat_order_tree is not None else None,
            self.nullable,
            self.present_slot,
            self.own,
        )


InlinePlans = ta.NewType('InlinePlans', ta.Mapping[str, InlineFieldPlan])


##


def _is_generated_fn(fn: ta.Any) -> bool:
    if fn is None:
        return False
    if getattr(fn, STD_GENERATED_ATTR, False):
        return True
    ann = getattr(fn, '__annotate__', None)
    return bool(ann is not None and getattr(ann, STD_GENERATED_ATTR, False))


def _is_generated_init(cls: type) -> bool:
    params = getattr(cls, dci.PARAMS, None)
    if params is None or not params.init:
        return False
    init = cls.__dict__.get('__init__')
    if init is None:
        return False
    return _is_generated_fn(init)


def _has_default_eq(cls: type) -> bool:
    params = getattr(cls, dci.PARAMS, None)
    if params is None or not params.eq:
        return False
    eq_fn = cls.__dict__.get('__eq__')
    if eq_fn is None:
        return False
    return _is_generated_fn(eq_fn)


def _has_default_order(cls: type) -> bool:
    params = getattr(cls, dci.PARAMS, None)
    if params is None or not params.order or not params.eq:
        return False
    return all(_is_generated_fn(cls.__dict__.get(m)) for m in ('__lt__', '__le__', '__gt__', '__ge__'))


def _has_default_hash(cls: type) -> bool:
    params = getattr(cls, dci.PARAMS, None)
    if params is None or not params.eq or not params.frozen:
        return False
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

    params = getattr(target, dci.PARAMS, None)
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

    if hasattr(target, dci.POST_INIT_NAME):
        raise TypeError(
            f'{owner_cls.__name__}.{field_name}: inline target {target.__name__} must not define __post_init__',
        )
    if not _is_generated_init(target):
        raise TypeError(
            f'{owner_cls.__name__}.{field_name}: inline target {target.__name__} must use default generated __init__',
        )

    target_fields = getattr(target, dci.FIELDS)
    for tf in target_fields.values():
        if tf._field_type is dci.FIELD_INITVAR:  # noqa: SLF001
            raise TypeError(
                f'{owner_cls.__name__}.{field_name}: inline target {target.__name__} must not have InitVar {tf.name!r}',
            )
        if tf._field_type is dci.FIELD and not tf.init:  # noqa: SLF001
            raise TypeError(
                f'{owner_cls.__name__}.{field_name}: inline target {target.__name__} '
                f'field {tf.name!r} must have init=True',
            )

    return target


def _effective_leaf_unboxed(target_cls: type, tf: dc.Field) -> UnboxedType | ta.Literal[False]:
    co = get_class_options(target_cls)
    fo = get_field_options(tf)
    if co.unboxed is False or fo.unboxed is False:
        return False
    if isinstance(fo.unboxed, str):
        return fo.unboxed
    if co.unboxed == 'auto':
        inferred = infer_auto_unboxed(target_cls, tf)
        return ta.cast('UnboxedType', inferred) if inferred != 'obj' else False
    return False


def _build_inline_plan(
        owner_cls: type,
        f: dc.Field,
        target_cls: type,
        *,
        nullable: bool = False,
) -> InlineFieldPlan:
    cls_locals: dict[str, type] = {}
    leaf_slots: list[InlineLeafSlot] = []

    def build_node(
            tcls: type,
            path: tuple[str, ...],
            *,
            node_nullable: bool,
            top_level: bool,
    ) -> tuple[InlineCtorNode, list[str] | None, InlineTupleNode | None, InlineTupleNode | None]:
        ck = _cls_key(path)
        cls_locals[ck] = tcls

        present_slot: str | None = inline_present_slot_name(path) if node_nullable else None
        if present_slot is not None and not top_level:
            nested_src_present = inline_present_slot_name(path[1:])
            leaf_slots.append(InlineLeafSlot(
                slot_name=present_slot,
                source_attr=nested_src_present,
                field=_make_present_field(present_slot),
                zero_expr='False',
            ))

        t_fields_map: ta.Mapping[str, dc.Field] = getattr(tcls, dci.FIELDS)
        t_inst_fields = [
            tf
            for tf in t_fields_map.values()
            if tf._field_type is dci.FIELD  # type: ignore[attr-defined]  # noqa: SLF001
        ]
        std_flds, kw_flds = dci.fields_in_init_order(t_inst_fields)
        kw_names = {tf.name for tf in kw_flds}
        ordered_init = [*std_flds, *kw_flds]

        t_inline_plans: ta.Mapping[str, InlineFieldPlan] = getattr(tcls, INLINE_PLANS_ATTR, {})

        ctor_args: list[InlineCtorArg] = []
        eq_ok = _has_default_eq(tcls)
        hash_ok = _has_default_hash(tcls)
        order_ok = _has_default_order(tcls) and not node_nullable

        eq_by_name: dict[str, list[str] | None] = {}
        hash_by_name: dict[str, str | InlineTupleNode | None] = {}
        order_by_name: dict[str, str | InlineTupleNode | None] = {}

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
                ctor_args.append(InlineCtorArg(name=tf.name, kw_only=tf.name in kw_names, nested=sub_node))
                eq_by_name[tf.name] = sub_eq
                hash_by_name[tf.name] = sub_hash
                order_by_name[tf.name] = sub_order
            else:
                slot_name = inline_slot_name(sub_path)
                if top_level:
                    src_attr = tf.name
                else:
                    src_attr = inline_slot_name((*path[1:], tf.name))
                eff_ub = _effective_leaf_unboxed(tcls, tf)
                backing_fld = make_field(slot_name, tf.type) | field_options(unboxed=eff_ub)
                zero_expr = _ZERO_EXPR_BY_UNBOXED[eff_ub] if isinstance(eff_ub, str) else 'None'
                leaf_slots.append(InlineLeafSlot(
                    slot_name=slot_name,
                    source_attr=src_attr,
                    field=backing_fld,
                    zero_expr=zero_expr,
                ))
                ctor_args.append(InlineCtorArg(name=tf.name, kw_only=tf.name in kw_names, slot_name=slot_name))
                eq_by_name[tf.name] = [slot_name]
                hash_by_name[tf.name] = slot_name
                order_by_name[tf.name] = slot_name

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

        flat_hash: InlineTupleNode | None = None
        if hash_ok:
            h_items: list[str | InlineTupleNode] = []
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
                flat_hash = InlineTupleNode(items=tuple(h_items), present_slot=present_slot)

        flat_order: InlineTupleNode | None = None
        if order_ok:
            o_items: list[str | InlineTupleNode] = []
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
                flat_order = InlineTupleNode(items=tuple(o_items))

        return (
            InlineCtorNode(
                cls_key=ck,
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
    top_present_slot = inline_present_slot_name((f.name,)) if nullable else None
    top_present_field = _make_present_field(top_present_slot) if top_present_slot is not None else None

    return InlineFieldPlan(
        field_name=f.name,
        target_cls=target_cls,
        cls_key=_cls_key((f.name,)),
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
) -> dict[str, InlineFieldPlan]:
    """Validate and build `InlineFieldPlan`s (own and inherited) for `cls`."""

    inherited: dict[str, InlineFieldPlan] = {}
    for base in cls.__mro__[-1:0:-1]:
        base_plans = getattr(base, INLINE_PLANS_ATTR, None)
        if base_plans:
            for name, bp in base_plans.items():
                inherited[name] = dc.replace(bp, own=False)

    has_own_inline = False
    for f in instance_fields:
        if f.metadata and get_field_options(f).inline:
            has_own_inline = True
            break

    if not inherited and not has_own_inline:
        return {}

    plans: dict[str, InlineFieldPlan] = dict(inherited)
    taken_slots: set[str] = set(get_inherited_slots(cls))
    for f in instance_fields:
        taken_slots.add(f.name)

    cls_ann = annotationlib.get_annotations(cls, format=annotationlib.Format.FORWARDREF)

    for f in instance_fields:
        fo = get_field_options(f)
        inh = inherited.get(f.name)
        if not fo.inline:
            if inh is not None:
                raise TypeError(
                    f'{cls.__name__}.{f.name}: cannot override inherited inline field without inline=True',
                )
            continue

        if inh is not None and f.name not in cls_ann:
            continue

        if fo.unboxed is not None:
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
# Context item, slot contributor, and pre-generation processor registration.

@register_processing_context_item_factory(InlinePlans)
def _inline_plans_factory(ctx: ProcessingContext) -> InlinePlans:
    return InlinePlans(plan_inline_fields(ctx.cls, ctx.params, ctx[InstanceFields]))


@register_slot_contributor('inline', priority=10)
def _inline_slot_contributor(
        ctx: ProcessingContext,
        flds: list[dc.Field],
        purpose: SlotPurpose,
) -> list[dc.Field]:
    plans = ctx[InlinePlans]
    if not plans:
        return flds
    include_inherited = purpose == 'data_slots'
    out: list[dc.Field] = []
    for f in flds:
        if (ip := plans.get(f.name)) is not None:
            if include_inherited or ip.own:
                out.extend(ip.all_slot_fields())
        else:
            out.append(f)
    return out


@register_processor_type(phase=ProcessorPhase.PRE_GENERATION)
class InlinePlanProcessor(Processor):
    def check(self) -> None:
        # Validate inline fields up front so errors fail fast even when init=False or on pregen hit.
        self._ctx[InlinePlans]

    def process(self, cls: type) -> type:
        plans = self._ctx[InlinePlans]
        if plans:
            setattr(cls, INLINE_PLANS_ATTR, plans)
        return cls


def all_physical_slot_names(ctx: ProcessingContext) -> list[str]:
    plans = ctx[InlinePlans]
    out: list[str] = []
    for f in ctx[InstanceFields]:
        if (ip := plans.get(f.name)) is not None:
            out.extend(ip.all_slot_names())
        else:
            out.append(f.name)
    return out
