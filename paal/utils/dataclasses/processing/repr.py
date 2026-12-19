"""`ReprGenerator`: generates `__repr__` with `repr_id`, `terse_repr`, `default_repr_fn`, `repr_fn`, `repr_priority`."""
import dataclasses as dc
import typing as ta

from ...pygen import PyWriter
from ..generation.base import Generation
from ..generation.base import Generator
from ..generation.globals import RECURSIVE_REPR_GLOBAL
from ..generation.globals import SHORT_REPR_GLOBAL
from ..generation.ops import AddMethodOp
from ..generation.ops import OpRef
from ..generation.ops import Ref
from ..generation.ops import add_ref
from ..generation.registry import register_generator_type
from ..generation.values import SpecVal
from ..generation.values import Val
from ..specs import FieldSpec
from ..specs import FieldType
from ..specs import ReprFn
from .base import ProcessingContext
from .fields import InitFields


##


def build_repr_method(
        ctx: ProcessingContext,
        *,
        cls_expr: str = 'self.__class__',
) -> tuple[tuple[str, ...], frozenset[Ref], dict[OpRef[ta.Any], Val]]:
    """
    Build `__repr__` lines, refs, and bindings for `ctx`.

    Shared between `ReprGenerator` (`cls_expr='self.__class__'`) and companion views (`soa`, using `CLS_IDENT`).
    Uses a zero-allocation f-string fast path whenever no `repr_fn`/`default_repr_fn` applies; otherwise builds
    `parts = []` omitting any field whose `repr_fn` returns `None` (exact `omcore` semantics).
    """

    cs = ctx.cs
    fs: ta.Sequence[FieldSpec]
    kw_only_names: set[str]
    if cs.terse_repr:
        init_flds = ctx[InitFields]
        kw_only_names = {f.name for f in init_flds.kw_only}
        all_init_specs = [f for f in cs.fields if f.field_type in (FieldType.INSTANCE, FieldType.INIT_VAR)]
        fs = [
            *[f for f in all_init_specs if not f.kw_only],
            *[f for f in all_init_specs if f.kw_only],
        ]
    else:
        kw_only_names = set()
        fs = sorted(cs.fields, key=lambda f: f.repr_priority or 0)

    repr_specs = [f for f in fs if f.field_type is FieldType.INSTANCE and f.repr]

    refs: set[Ref] = set()
    bindings: dict[OpRef[ta.Any], Val] = {}

    rec_repr_id = add_ref(RECURSIVE_REPR_GLOBAL, refs).ident
    name_prefix = f'{{{cls_expr}.__qualname__}}' + ('@{id(self):x}' if cs.repr_id else '')

    uses_custom_fn = bool(repr_specs) and (
        cs.default_repr_fn is not None or
        any(f.repr_fn is not None for f in repr_specs)
    )

    w = PyWriter()
    w.line(f'@{rec_repr_id}()')
    with w.def_('__repr__', ('self',)):
        if not repr_specs:
            w.line(f'return f"{name_prefix}()"')

        elif not uses_custom_fn:
            with w.parens('return (', ')'):
                w.line(f'f"{name_prefix}("')
                for i, f in enumerate(repr_specs):
                    pfx = '' if (cs.terse_repr and f.name not in kw_only_names) else f'{f.name}='
                    sep = ', ' if i < len(repr_specs) - 1 else ''
                    w.line(f'f"{pfx}{{self.{f.name}!r}}{sep}"')
                w.line('")"')

        else:
            drf: OpRef[ReprFn] | None = None

            w.line('parts = []')
            for f in repr_specs:
                eff_fn = f.repr_fn if f.repr_fn is not None else cs.default_repr_fn
                pfx = '' if (cs.terse_repr and f.name not in kw_only_names) else f'{f.name}='
                if eff_fn == 'or_none':
                    with w.block(f'if (v := self.{f.name}) is not None:'):
                        w.line(f'parts.append(f"{pfx}{{v!r}}")')
                elif eff_fn == 'short':
                    short_id = add_ref(SHORT_REPR_GLOBAL, refs).ident
                    with w.block(f'if (s := {short_id}(self.{f.name})) is not None:'):
                        w.line(f'parts.append(f"{pfx}{{s}}")')
                elif eff_fn is not None:
                    if f.repr_fn is not None:
                        fn: OpRef[ReprFn] = OpRef(f'repr.fn.{f.name}')
                        bindings[fn] = SpecVal(('fields', cs.field_indexes_by_name[f.name], 'repr_fn'))
                    else:
                        if drf is None:
                            drf = OpRef('repr.default_fn')
                            bindings[drf] = SpecVal(('default_repr_fn',))
                        fn = drf
                    fn_id = add_ref(fn, refs).ident()
                    with w.block(f'if (s := {fn_id}(self.{f.name})) is not None:'):
                        w.line(f'parts.append(f"{pfx}{{s}}")')
                else:
                    w.line(f'parts.append(f"{pfx}{{self.{f.name}!r}}")')

            with w.parens('return (', ')'):
                w.line(f'f"{name_prefix}("')
                w.line('f"{\', \'.join(parts)}"')
                w.line('")"')

    return (tuple(w.get_lines()), frozenset(refs), bindings)


##


@dc.dataclass(frozen=True)
class _ReprCacheKey:
    has_own_repr: bool


@register_generator_type
class ReprGenerator(Generator):
    cache_version = 2
    cache_schema = (_ReprCacheKey,)

    def cache_key(self, ctx: ProcessingContext) -> _ReprCacheKey:
        return _ReprCacheKey(
            has_own_repr='__repr__' in ctx.cls.__dict__,
        )

    def generate(self, ctx: ProcessingContext) -> Generation | None:
        if not ctx.cs.repr or self.cache_key(ctx).has_own_repr:
            return None

        lines, refs, bindings = build_repr_method(ctx, cls_expr='self.__class__')
        return Generation(
            [
                AddMethodOp(
                    '__repr__',
                    lines,
                    refs,
                    if_present='skip',
                ),
            ],
            bindings=bindings,
        )
