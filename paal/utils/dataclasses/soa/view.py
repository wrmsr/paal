"""
SoA row view class generator (`build_view_class_op`) and post-install finalizer (`finalize_soa_view`).

Runs in `POST_SLOTS` so `OWNER_CLS_IDENT` is already the final rebuilt dataclass and `finalize_soa_view` returns the
final `no_gc` view class directly back into the installer's local scope with zero closure-cell rebinding.
"""
import types
import typing as ta

from ...pygen import Item
from ...pygen import PyWriter
from .. import internals as dci
from ..generation.globals import BOOL_GLOBAL
from ..generation.globals import FROZEN_INSTANCE_ERROR_GLOBAL
from ..generation.globals import OBJECT_SETATTR_GLOBAL
from ..generation.globals import TYPE_ERROR_GLOBAL
from ..generation.globals import TYPE_GLOBAL
from ..generation.globals import register_fn_global
from ..generation.ops import AddClassOp
from ..generation.ops import OpRef
from ..generation.ops import Ref
from ..generation.ops import add_ref
from ..generation.values import ContextVal
from ..generation.values import Val
from ..inline.generator import inline_cls_op_ref
from ..inline.planning import InlineFieldPlan
from ..inline.planning import InlinePlans
from ..inline.rendering import render_inline_ctor_lines
from ..inline.rendering import render_inline_tuple_expr
from ..misc import replace
from ..names import FIELD_NAMES_ATTR
from ..names import OWNER_CLS_IDENT
from ..names import SOA_CLS_ATTR
from ..names import SOA_VIEW_ATTR
from ..names import STD_GENERATED_ATTR
from ..processing.base import ProcessingContext
from ..processing.fields import InstanceFields
from ..processing.hash import HashPlan
from ..processing.repr import build_repr_method
from .base import SOA_DEEPCOPY_GLOBAL
from .base import SOA_REPLACE_GLOBAL
from .planning import SoaCol
from .planning import SoaPlan


##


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

            if getattr(val, STD_GENERATED_ATTR, False):
                continue

            if isinstance(val, types.FunctionType):
                # Skip methods using zero-arg `super()` (`__class__` cell bound to `real_cls`).
                if val.__code__.co_freevars and '__class__' in val.__code__.co_freevars:
                    continue
                setattr(view_cls, name, val)

            elif isinstance(val, (classmethod, staticmethod)):
                fn = val.__func__
                if isinstance(fn, types.FunctionType) and not getattr(fn, STD_GENERATED_ATTR, False):
                    if fn.__code__.co_freevars and '__class__' in fn.__code__.co_freevars:
                        continue
                    setattr(view_cls, name, val)

            elif isinstance(val, property):
                if (
                        (val.fget is not None and getattr(val.fget, STD_GENERATED_ATTR, False)) or
                        (val.fset is not None and getattr(val.fset, STD_GENERATED_ATTR, False))
                ):
                    continue
                setattr(view_cls, name, val)


def finalize_soa_view(
        ret_cls: type,
        view_cls: type,
        ctx: ProcessingContext,
) -> type:
    """Finalize view struct layout, dataclass introspection attrs, and user methods; return final view class."""

    plan = ctx[SoaPlan]
    if plan is not None and plan.use_nogc_view:
        view_cls = _make_soa_view_struct(view_cls)
        setattr(ret_cls, SOA_VIEW_ATTR, view_cls)

    setattr(view_cls, dci.FIELDS, getattr(ret_cls, dci.FIELDS))
    setattr(view_cls, dci.PARAMS, getattr(ret_cls, dci.PARAMS))
    setattr(view_cls, FIELD_NAMES_ATTR, getattr(ret_cls, FIELD_NAMES_ATTR))
    setattr(view_cls, SOA_CLS_ATTR, ret_cls)
    setattr(view_cls, '__replace__', replace)
    if hasattr(ret_cls, '__match_args__'):
        setattr(view_cls, '__match_args__', getattr(ret_cls, '__match_args__'))

    _copy_user_methods_to_view(ret_cls, view_cls)
    return view_cls


FINALIZE_SOA_VIEW_GLOBAL = register_fn_global('finalize_soa_view', finalize_soa_view)


##


def _emit_view_init(w: PyWriter, *, frozen: bool, refs: set[Ref]) -> None:
    with w.def_('__init__', ('self', '_soa', '_idx')):
        if frozen:
            setattr_id = add_ref(OBJECT_SETATTR_GLOBAL, refs).ident
            w.line(f'{setattr_id}(self, "_soa", _soa)')
            w.line(f'{setattr_id}(self, "_idx", _idx)')
        else:
            w.line('self._soa = _soa')
            w.line('self._idx = _idx')


def _emit_view_inline_property(
        w: PyWriter,
        ip: InlineFieldPlan,
        col_by_slot: ta.Mapping[str, SoaCol],
        slot_expr: ta.Callable[[str], str],
        *,
        frozen: bool,
        refs: set[Ref],
) -> None:
    def _cid(ck: str) -> str:
        return add_ref(inline_cls_op_ref(ck), refs).ident()

    ctor_lines = render_inline_ctor_lines(ip.ctor_node, 'self', cls_ident=_cid, slot_expr=slot_expr)
    ctor_lines[0] = f'return {ctor_lines[0]}'

    w.blank()
    w.line('@property')
    with w.def_(ip.field_name, ('self',)):
        if ip.nullable:
            present_slot = ip.present_slot
            if present_slot is None:
                raise TypeError(f'nullable inline plan {ip.field_name!r} missing present_slot')
            with w.block(f'if not {slot_expr(present_slot)}:'):
                w.line('return None')
        w.embed(ctor_lines)

    if frozen:
        return

    type_id = add_ref(TYPE_GLOBAL, refs).ident
    type_err_id = add_ref(TYPE_ERROR_GLOBAL, refs).ident
    cls_id = _cid(ip.cls_key)

    w.blank()
    w.line(f'@{ip.field_name}.setter')
    with w.def_(ip.field_name, ('self', 'value')):
        if ip.nullable:
            present_slot = ip.present_slot
            if present_slot is None:
                raise TypeError(f'nullable inline plan {ip.field_name!r} missing present_slot')
            pcol = col_by_slot[present_slot]
            with w.block('if value is None:'):
                w.line(f'self._soa.{pcol.col_attr}[self._idx] = 0')
                for leaf in ip.leaf_slots:
                    lcol = col_by_slot[leaf.slot_name]
                    z = '0' if lcol.is_bool else leaf.zero_expr
                    w.line(f'self._soa.{lcol.col_attr}[self._idx] = {z}')
            with w.block('else:'):
                with w.block(f'if {type_id}(value) is not {cls_id}:'):
                    w.line(
                        f'raise {type_err_id}('
                        f'f"expected {{{cls_id}.__qualname__}} or None, '
                        f'got {{{type_id}(value).__qualname__}}"'
                        f')',
                    )
                w.line(f'self._soa.{pcol.col_attr}[self._idx] = 1')
                for leaf in ip.leaf_slots:
                    lcol = col_by_slot[leaf.slot_name]
                    w.line(f'self._soa.{lcol.col_attr}[self._idx] = {lcol.encode_expr(f"value.{leaf.source_attr}")}')
        else:
            with w.block(f'if {type_id}(value) is not {cls_id}:'):
                w.line(
                    f'raise {type_err_id}('
                    f'f"expected {{{cls_id}.__qualname__}}, '
                    f'got {{{type_id}(value).__qualname__}}"'
                    f')',
                )
            for leaf in ip.leaf_slots:
                lcol = col_by_slot[leaf.slot_name]
                w.line(f'self._soa.{lcol.col_attr}[self._idx] = {lcol.encode_expr(f"value.{leaf.source_attr}")}')


def _emit_view_plain_property(
        w: PyWriter,
        field_name: str,
        col: SoaCol,
        *,
        frozen: bool,
        refs: set[Ref],
) -> None:
    w.blank()
    w.line('@property')
    with w.def_(field_name, ('self',)):
        w.line(f'return {col.read_expr("self._soa", "self._idx")}')

    if frozen:
        return

    w.blank()
    w.line(f'@{field_name}.setter')
    with w.def_(field_name, ('self', 'value')):
        if col.is_bool:
            type_id = add_ref(TYPE_GLOBAL, refs).ident
            bool_id = add_ref(BOOL_GLOBAL, refs).ident
            type_err_id = add_ref(TYPE_ERROR_GLOBAL, refs).ident
            with w.block(f'if {type_id}(value) is not {bool_id}:'):
                w.line(
                    f'raise {type_err_id}('
                    f'f"attribute value type must be bool, got {{{type_id}(value).__name__}}"'
                    f')',
                )
            w.line(f'self._soa.{col.col_attr}[self._idx] = 1 if value else 0')
        else:
            w.line(f'self._soa.{col.col_attr}[self._idx] = value')


def _emit_view_frozen_guards(w: PyWriter, refs: set[Ref]) -> None:
    err_id = add_ref(FROZEN_INSTANCE_ERROR_GLOBAL, refs).ident
    w.blank()
    with w.def_('__setattr__', ('self', 'name', 'value')):
        w.line(f'raise {err_id}(f"cannot assign to field {{name!r}}")')
    w.blank()
    with w.def_('__delattr__', ('self', 'name')):
        w.line(f'raise {err_id}(f"cannot delete field {{name!r}}")')


def _emit_view_eq_and_order(w: PyWriter, ctx: ProcessingContext) -> None:
    flds = ctx[InstanceFields]
    cmp_flds = [f for f in flds if f.compare]

    if ctx.cs.eq:
        w.blank()
        with w.def_('__eq__', ('self', 'other')):
            with w.block('if self is other:'):
                w.line('return True')
            w.line('ocls = other.__class__')
            with w.block(f'if ocls is self.__class__ or ocls is {OWNER_CLS_IDENT}:'):
                if not cmp_flds:
                    w.line('return True')
                else:
                    with w.parens('return (', ')'):
                        for i, f in enumerate(cmp_flds):
                            suffix = ' and' if i < len(cmp_flds) - 1 else ''
                            w.line(f'self.{f.name} == other.{f.name}{suffix}')
            w.line('return NotImplemented')

    if ctx.cs.order:
        for mname, op, zv in (
            ('__lt__', '<', False),
            ('__le__', '<=', True),
            ('__gt__', '>', False),
            ('__ge__', '>=', True),
        ):
            w.blank()
            with w.def_(mname, ('self', 'other')):
                w.line('ocls = other.__class__')
                with w.block(f'if ocls is self.__class__ or ocls is {OWNER_CLS_IDENT}:'):
                    if not cmp_flds:
                        w.line(f'return {zv!r}')
                    else:
                        w.line('return (')
                        with w.indent():
                            for f in cmp_flds:
                                w.line(f'self.{f.name},')
                        w.line(f') {op} (')
                        with w.indent():
                            for f in cmp_flds:
                                w.line(f'other.{f.name},')
                        w.line(')')
                w.line('return NotImplemented')


def _emit_view_hash(
        w: PyWriter,
        ctx: ProcessingContext,
        slot_expr: ta.Callable[[str], str],
) -> None:
    hp = ctx[HashPlan]
    if hp.action == 'set_none':
        w.blank()
        w.line('__hash__ = None')
        return

    if hp.action != 'add':
        return

    flds = [f for f in ctx[InstanceFields] if (f.compare if f.hash is None else f.hash)]
    inline_plans = ctx[InlinePlans]

    hash_exprs: list[str] = []
    for f in flds:
        if (ip := inline_plans.get(f.name)) is not None and ip.flat_hash_tree is not None:
            hash_exprs.append(render_inline_tuple_expr(ip.flat_hash_tree, 'self', slot_expr=slot_expr))
        else:
            hash_exprs.append(f'self.{f.name}')

    w.blank()
    with w.def_('__hash__', ('self',)):
        if not hash_exprs:
            w.line('return hash(())')
        else:
            with w.parens('return hash((', '))'):
                for expr in hash_exprs:
                    w.line(f'{expr},')


def build_view_class_op(
        ctx: ProcessingContext,
        plan: SoaPlan,
) -> tuple[AddClassOp, dict[OpRef[ta.Any], Val]]:
    flds = ctx[InstanceFields]
    inline_plans = ctx[InlinePlans]
    frozen = ctx.cs.frozen

    refs: set[Ref] = set()
    bindings: dict[OpRef[ta.Any], Val] = {}

    # Bind ALL inline target classes (own AND inherited) since view inherits directly from `object`.
    for ip in inline_plans.values():
        for ck in ip.cls_locals:
            ref = inline_cls_op_ref(ck)
            bindings[ref] = ContextVal.of(InlinePlans, (Item(ip.field_name), 'cls_locals', Item(ck)))

    def _slot_expr(slot_name: str) -> str:
        return plan.col_by_slot[slot_name].read_expr('self._soa', 'self._idx')

    w = PyWriter()
    with w.class_(SOA_VIEW_ATTR):
        w.line('__final__ = True')
        w.line("__slots__ = ('_soa', '_idx')")
        w.blank()

        _emit_view_init(w, frozen=frozen, refs=refs)

        for f in flds:
            if (f_ip := inline_plans.get(f.name)) is not None:
                _emit_view_inline_property(w, f_ip, plan.col_by_slot, _slot_expr, frozen=frozen, refs=refs)
            else:
                _emit_view_plain_property(w, f.name, plan.col_by_slot[f.name], frozen=frozen, refs=refs)

        if frozen:
            _emit_view_frozen_guards(w, refs)

        if ctx.cs.repr:
            repr_lines, repr_refs, repr_bindings = build_repr_method(ctx, cls_expr=OWNER_CLS_IDENT)
            refs.update(repr_refs)
            bindings.update(repr_bindings)
            w.blank()
            w.embed(repr_lines)

        _emit_view_eq_and_order(w, ctx)
        _emit_view_hash(w, ctx, _slot_expr)

        replace_id = add_ref(SOA_REPLACE_GLOBAL, refs).ident
        deepcopy_id = add_ref(SOA_DEEPCOPY_GLOBAL, refs).ident
        w.blank()
        with w.def_('__copy__', ('self',)):
            w.line(f'return {replace_id}(self)')
        w.blank()
        with w.def_('__deepcopy__', ('self', 'memo')):
            w.line(f'return {deepcopy_id}(self, memo)')

    return (
        AddClassOp(
            SOA_VIEW_ATTR,
            tuple(w.get_lines()),
            frozenset(refs),
            if_present='replace',
            finalize_hook=FINALIZE_SOA_VIEW_GLOBAL,
            reassign_local_from_finalize=True,
        ),
        bindings,
    )
