"""`InlineGenerator`: generates `@property` getter/setters and frozen pickle hooks for `inline=True` fields."""
import dataclasses as dc
import typing as ta

from ...pygen import Item
from ...pygen import PyWriter
from ..generation.base import Generation
from ..generation.base import Generator
from ..generation.globals import OBJECT_SETATTR_GLOBAL
from ..generation.globals import TYPE_ERROR_GLOBAL
from ..generation.globals import TYPE_GLOBAL
from ..generation.ops import AddMethodOp
from ..generation.ops import AddPropertyOp
from ..generation.ops import Op
from ..generation.ops import OpRef
from ..generation.ops import Ref
from ..generation.ops import add_ref
from ..generation.registry import register_generator_type
from ..generation.values import ContextVal
from ..generation.values import Val
from ..processing.base import ProcessingContext
from .planning import InlineFieldPlan
from .planning import InlinePlans
from .planning import all_physical_slot_names
from .rendering import render_inline_ctor_lines


##


def inline_cls_op_ref(cls_key: str) -> OpRef[type]:
    return OpRef(f'inline.cls.{cls_key}')


@dc.dataclass(frozen=True)
class _InlineCacheKey:
    plans: tuple[tuple[ta.Any, ...], ...]
    physical_slots: tuple[str, ...]
    has_own_getstate: bool
    has_own_setstate: bool


@register_generator_type
class InlineGenerator(Generator):
    cache_version = 1
    cache_schema = (_InlineCacheKey,)

    def cache_key(self, ctx: ProcessingContext) -> _InlineCacheKey:
        plans = ctx[InlinePlans]
        if not plans:
            return _InlineCacheKey((), (), False, False)
        return _InlineCacheKey(
            plans=tuple(ip.cache_key() for ip in plans.values()),
            physical_slots=tuple(all_physical_slot_names(ctx)) if ctx.cs.frozen else (),
            has_own_getstate='__getstate__' in ctx.cls.__dict__,
            has_own_setstate='__setstate__' in ctx.cls.__dict__,
        )

    def _build_getter_lines(
            self,
            plan: InlineFieldPlan,
            refs: set[Ref],
    ) -> tuple[str, ...]:
        def _cid(ck: str) -> str:
            return add_ref(inline_cls_op_ref(ck), refs).ident()

        ctor_lines = render_inline_ctor_lines(plan.ctor_node, 'self', cls_ident=_cid)
        ctor_lines[0] = f'return {ctor_lines[0]}'

        w = PyWriter()
        with w.def_(plan.field_name, ('self',)):
            if plan.nullable:
                present_slot = plan.present_slot
                if present_slot is None:
                    raise TypeError(f'nullable inline plan {plan.field_name!r} missing present_slot')
                with w.block(f'if not self.{present_slot}:'):
                    w.line('return None')
            w.embed(ctor_lines)
        return tuple(w.get_lines())

    def _build_setter_lines(
            self,
            plan: InlineFieldPlan,
            refs: set[Ref],
    ) -> tuple[str, ...]:
        type_id = add_ref(TYPE_GLOBAL, refs).ident
        type_err_id = add_ref(TYPE_ERROR_GLOBAL, refs).ident
        cls_id = add_ref(inline_cls_op_ref(plan.cls_key), refs).ident()

        w = PyWriter()
        with w.def_(plan.field_name, ('self', 'value')):
            if plan.nullable:
                present_slot = plan.present_slot
                if present_slot is None:
                    raise TypeError(f'nullable inline plan {plan.field_name!r} missing present_slot')
                with w.block('if value is None:'):
                    w.line(f'self.{present_slot} = False')
                    for leaf in plan.leaf_slots:
                        w.line(f'self.{leaf.slot_name} = {leaf.zero_expr}')
                with w.block('else:'):
                    with w.block(f'if {type_id}(value) is not {cls_id}:'):
                        w.line(
                            f'raise {type_err_id}('
                            f'f"expected {{{cls_id}.__qualname__}} or None, '
                            f'got {{{type_id}(value).__qualname__}}"'
                            f')',
                        )
                    w.line(f'self.{present_slot} = True')
                    for leaf in plan.leaf_slots:
                        w.line(f'self.{leaf.slot_name} = value.{leaf.source_attr}')
            else:
                with w.block(f'if {type_id}(value) is not {cls_id}:'):
                    w.line(
                        f'raise {type_err_id}('
                        f'f"expected {{{cls_id}.__qualname__}}, '
                        f'got {{{type_id}(value).__qualname__}}"'
                        f')',
                    )
                for leaf in plan.leaf_slots:
                    w.line(f'self.{leaf.slot_name} = value.{leaf.source_attr}')
        return tuple(w.get_lines())

    def generate(self, ctx: ProcessingContext) -> Generation | None:
        all_plans = ctx[InlinePlans]
        if not all_plans:
            return None

        frozen = ctx.cs.frozen
        ops: list[Op] = []
        bindings: dict[OpRef[ta.Any], Val] = {}

        for ip in all_plans.values():
            if not ip.own:
                continue
            for ck in ip.cls_locals:
                ref = inline_cls_op_ref(ck)
                bindings[ref] = ContextVal.of(InlinePlans, (Item(ip.field_name), 'cls_locals', Item(ck)))

            refs: set[Ref] = set()
            get_lines = self._build_getter_lines(ip, refs)
            set_lines = None if frozen else self._build_setter_lines(ip, refs)
            ops.append(AddPropertyOp(
                ip.field_name,
                get_lines,
                set_lines=set_lines,
                refs=frozenset(refs),
                if_present='replace',
            ))

        if frozen:
            phys_slots = all_physical_slot_names(ctx)

            if '__getstate__' not in ctx.cls.__dict__:
                gw = PyWriter()
                with gw.def_('__getstate__', ('self',)):
                    if not phys_slots:
                        gw.line('return ()')
                    else:
                        with gw.parens('return (', ')'):
                            for s in phys_slots:
                                gw.line(f'self.{s},')
                ops.append(AddMethodOp('__getstate__', tuple(gw.get_lines()), if_present='skip'))

            if '__setstate__' not in ctx.cls.__dict__:
                sw = PyWriter()
                s_refs: set[Ref] = set()
                with sw.def_('__setstate__', ('self', 'state')):
                    if phys_slots:
                        setattr_id = add_ref(OBJECT_SETATTR_GLOBAL, s_refs).ident
                        for i, s in enumerate(phys_slots):
                            sw.line(f'{setattr_id}(self, {s!r}, state[{i}])')
                ops.append(AddMethodOp(
                    '__setstate__',
                    tuple(sw.get_lines()),
                    refs=frozenset(s_refs),
                    if_present='skip',
                ))

        if not ops:
            return None
        return Generation(ops, bindings=bindings)
