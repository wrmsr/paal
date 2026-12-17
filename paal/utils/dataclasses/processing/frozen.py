"""`FrozenGenerator`: validates frozen base-class inheritance and generates `__setattr__` / `__delattr__`."""
from ...pygen import PyWriter
from .. import internals as dci
from ..generation.base import Generation
from ..generation.base import Generator
from ..generation.globals import FROZEN_INSTANCE_ERROR_GLOBAL
from ..generation.ops import AddMethodOp
from ..generation.ops import Ref
from ..generation.ops import add_ref
from ..generation.registry import register_generator_type
from ..inline.planning import InlinePlans
from ..names import CLS_IDENT
from ..names import IDENT_PREFIX
from .base import ProcessingContext
from .fields import InstanceFields


##


_FROZEN_FIELD_NAMES_IDENT = f'{IDENT_PREFIX}frozen_field_names__'


def check_frozen_bases(cls: type, *, frozen: bool) -> None:
    """Enforce stdlib frozen/non-frozen dataclass inheritance rules."""

    any_frozen_base = False
    all_frozen_bases: bool | None = None
    has_dataclass_bases = False

    for b in cls.__mro__[-1:0:-1]:
        base_flds = getattr(b, dci.FIELDS, None)
        if base_flds is not None:
            has_dataclass_bases = True
            if all_frozen_bases is None:
                all_frozen_bases = True
            current_frozen = getattr(b, dci.PARAMS).frozen
            all_frozen_bases = all_frozen_bases and current_frozen
            any_frozen_base = any_frozen_base or current_frozen

    if has_dataclass_bases:
        if any_frozen_base and not frozen:
            raise TypeError('cannot inherit non-frozen dataclass from a frozen one')
        if all_frozen_bases is False and frozen:
            raise TypeError('cannot inherit frozen dataclass from a non-frozen one')


@register_generator_type
class FrozenGenerator(Generator):
    cache_version = 1

    def check(self, ctx: ProcessingContext) -> None:
        check_frozen_bases(ctx.cls, frozen=ctx.cs.frozen)
        if ctx.cs.frozen:
            for name in ('__setattr__', '__delattr__'):
                if name in ctx.cls.__dict__:
                    raise TypeError(f'Cannot overwrite attribute {name} in class {ctx.cls.__name__}')

    def generate(self, ctx: ProcessingContext) -> Generation | None:
        if not ctx.cs.frozen:
            return None

        flds = ctx[InstanceFields]
        inline_slots = [
            slot_name
            for ip in ctx[InlinePlans].values()
            for slot_name in ip.all_slot_names()
        ]
        frozen_names = tuple(dict.fromkeys([*(f.name for f in flds), *inline_slots]))

        condition = f'type(self) is {CLS_IDENT}'
        preamble: tuple[str, ...] = ()
        if frozen_names:
            condition += f' or name in {_FROZEN_FIELD_NAMES_IDENT}'
            preamble = (f'{_FROZEN_FIELD_NAMES_IDENT} = frozenset({frozen_names!r})',)

        refs: set[Ref] = set()
        err_id = add_ref(FROZEN_INSTANCE_ERROR_GLOBAL, refs).ident

        sw = PyWriter()
        with sw.def_('__setattr__', ('self', 'name', 'value')):
            with sw.block(f'if {condition}:'):
                sw.line(f'raise {err_id}(f"cannot assign to field {{name!r}}")')
            sw.line(f'super({CLS_IDENT}, self).__setattr__(name, value)')

        dw = PyWriter()
        with dw.def_('__delattr__', ('self', 'name')):
            with dw.block(f'if {condition}:'):
                dw.line(f'raise {err_id}(f"cannot delete field {{name!r}}")')
            dw.line(f'super({CLS_IDENT}, self).__delattr__(name)')

        return Generation([
            AddMethodOp(
                '__setattr__',
                tuple(sw.get_lines()),
                frozenset(refs),
                if_present='raise',
                preamble_lines=preamble,
            ),
            AddMethodOp(
                '__delattr__',
                tuple(dw.get_lines()),
                frozenset(refs),
                if_present='raise',
            ),
        ])
