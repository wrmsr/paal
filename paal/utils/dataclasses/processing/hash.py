"""`HashPlan`, `_hash_slot_contributor`, and `HashGenerator` (including `_rt` C-level `cache_hash` support)."""
import dataclasses as dc
import typing as ta

from ...pygen import PyWriter
from .. import internals as dci
from ..fields_ import make_field
from ..generation.base import Generation
from ..generation.base import Generator
from ..generation.globals import OBJECT_SETATTR_GLOBAL
from ..generation.ops import AddMethodOp
from ..generation.ops import Ref
from ..generation.ops import SetAttrOp
from ..generation.ops import add_ref
from ..generation.registry import register_generator_type
from ..inline.planning import InlinePlans
from ..inline.rendering import render_inline_tuple_expr
from ..names import CACHED_HASH_ATTR
from ..names import COMPUTE_HASH_ATTR
from ..specs import field_options
from .base import ProcessingContext
from .fields import InstanceFields
from .registry import SlotPurpose
from .registry import register_processing_context_item_factory
from .registry import register_slot_contributor
from .slots import get_inherited_slots
from .structs import has_struct_layout


##


HashActionKind: ta.TypeAlias = ta.Literal['none', 'set_none', 'exception', 'add']


@dc.dataclass(frozen=True, kw_only=True)
class HashPlan:
    action: HashActionKind
    use_cache: bool
    use_struct_cache_hash: bool

    @property
    def needs_python_cache_slot(self) -> bool:
        return self.action == 'add' and self.use_cache and not self.use_struct_cache_hash


def plan_hash(ctx: ProcessingContext) -> HashPlan:
    cls = ctx.cls
    params = ctx.params

    # Was this class defined with an explicit __hash__? Note that if __eq__ is defined in this class, then Python
    # automatically sets __hash__ to None.
    class_hash = cls.__dict__.get('__hash__', dc.MISSING)
    has_explicit_hash = not (class_hash is dc.MISSING or (class_hash is None and '__eq__' in cls.__dict__))

    raw_action = dci.hash_action[
        bool(params.unsafe_hash),
        bool(params.eq),
        bool(params.frozen),
        has_explicit_hash,
    ]

    action: HashActionKind
    if not raw_action:
        action = 'none'
    elif raw_action is dci.hash_set_none:
        action = 'set_none'
    elif raw_action is dci.hash_exception:
        action = 'exception'
    elif raw_action is dci.hash_add:
        action = 'add'
    else:
        raise ValueError(raw_action)

    use_cache = bool(ctx.cs.cache_hash)
    use_struct_cache_hash = (
        action == 'add' and
        use_cache and
        has_struct_layout(ctx) and
        CACHED_HASH_ATTR not in get_inherited_slots(cls)
    )

    return HashPlan(
        action=action,
        use_cache=use_cache,
        use_struct_cache_hash=use_struct_cache_hash,
    )


@register_processing_context_item_factory(HashPlan)
def _hash_plan_factory(ctx: ProcessingContext) -> HashPlan:
    return plan_hash(ctx)


@register_slot_contributor('hash_cache', priority=90)
def _hash_slot_contributor(
        ctx: ProcessingContext,
        flds: list[dc.Field],
        purpose: SlotPurpose,
) -> list[dc.Field]:
    if purpose != 'class_slots':
        return flds
    if ctx[HashPlan].needs_python_cache_slot:
        return [*flds, field_options(unboxed=False)(make_field(CACHED_HASH_ATTR, int))]
    return flds


##


@dc.dataclass(frozen=True)
class _HashCacheKey:
    action: HashActionKind
    use_struct_cache_hash: bool


@register_generator_type
class HashGenerator(Generator):
    cache_version = 1
    cache_schema = (_HashCacheKey,)

    def check(self, ctx: ProcessingContext) -> None:
        if ctx[HashPlan].action == 'exception':
            raise TypeError(f'Cannot overwrite attribute __hash__ in class {ctx.cls.__name__}')

    def cache_key(self, ctx: ProcessingContext) -> _HashCacheKey:
        hp = ctx[HashPlan]
        return _HashCacheKey(
            action=hp.action,
            use_struct_cache_hash=hp.use_struct_cache_hash,
        )

    def generate(self, ctx: ProcessingContext) -> Generation | None:
        hp = ctx[HashPlan]
        if hp.action == 'none':
            return None

        if hp.action == 'set_none':
            return Generation([
                SetAttrOp('__hash__', None, if_present='replace'),
            ])

        if hp.action != 'add':
            raise ValueError(hp.action)

        flds = [f for f in ctx[InstanceFields] if (f.compare if f.hash is None else f.hash)]
        inline_plans = ctx[InlinePlans]

        hash_exprs: list[str] = []
        for f in flds:
            if (ip := inline_plans.get(f.name)) is not None and ip.flat_hash_tree is not None:
                hash_exprs.append(render_inline_tuple_expr(ip.flat_hash_tree, 'self'))
            else:
                hash_exprs.append(f'self.{f.name}')

        fn_name = COMPUTE_HASH_ATTR if hp.use_struct_cache_hash else '__hash__'
        use_py_cache = hp.use_cache and not hp.use_struct_cache_hash and bool(hash_exprs)

        refs: set[Ref] = set()
        w = PyWriter()
        with w.def_(fn_name, ('self',)):
            if not hash_exprs:
                w.line('return hash(())')
            elif use_py_cache:
                setattr_id = add_ref(OBJECT_SETATTR_GLOBAL, refs).ident
                with w.block('try:'):
                    w.line(f'return self.{CACHED_HASH_ATTR}')
                with w.block('except AttributeError:'):
                    w.line('pass')
                with w.parens('h = hash((', '))'):
                    for expr in hash_exprs:
                        w.line(f'{expr},')
                w.line(f'{setattr_id}(self, {CACHED_HASH_ATTR!r}, h)')
                w.line('return h')
            else:
                with w.parens('return hash((', '))'):
                    for expr in hash_exprs:
                        w.line(f'{expr},')

        return Generation([
            AddMethodOp(
                fn_name,
                tuple(w.get_lines()),
                frozenset(refs),
                if_present='replace',
            ),
        ])
