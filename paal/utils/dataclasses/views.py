"""
Shared row-view class generator (`build_container_view_class_op`) and post-install finalizer
(`finalize_container_view`) used by container companion generators (`soa` and `packed`).

Storage backends supply a small `ViewFieldAdapter` describing their view slots, field read/write expressions,
finalizer hook, and deepcopy helper; all property emission (including nested `@field_options(inline=True)`
flattening), frozen guards, `__repr__`, `__eq__`, ordering, `__hash__`, `__copy__`/`__deepcopy__`, user method
forwarding, and optional `no_gc` struct rebuilding live here in one place.
"""
import types
import typing as ta

from ..pygen import GlobalRef
from ..pygen import Item
from ..pygen import PyWriter
from . import internals as dci
from .generation.globals import BOOL_GLOBAL
from .generation.globals import FROZEN_INSTANCE_ERROR_GLOBAL
from .generation.globals import OBJECT_SETATTR_GLOBAL
from .generation.globals import TYPE_ERROR_GLOBAL
from .generation.globals import TYPE_GLOBAL
from .generation.globals import register_fn_global
from .generation.ops import AddClassOp
from .generation.ops import OpRef
from .generation.ops import Ref
from .generation.ops import add_ref
from .generation.values import ContextVal
from .generation.values import Val
from .inline.generator import inline_cls_op_ref
from .inline.planning import InlineFieldPlan
from .inline.planning import InlinePlans
from .inline.rendering import render_inline_ctor_lines
from .inline.rendering import render_inline_tuple_expr
from .misc import replace
from .names import FIELD_NAMES_ATTR
from .names import OWNER_CLS_IDENT
from .names import PACKED_VIEW_ATTR
from .names import SOA_VIEW_ATTR
from .names import STD_GENERATED_ATTR
from .processing.base import ProcessingContext
from .processing.fields import InstanceFields
from .processing.hash import HashPlan
from .processing.repr import build_repr_method


##


VIEW_REPLACE_GLOBAL = register_fn_global('view_replace', replace)


class ViewFieldAdapter(ta.Protocol):
    """Storage-specific field access contract consumed by `build_container_view_class_op`."""

    @property
    def view_attr(self) -> str: ...

    @property
    def slot_names(self) -> tuple[str, ...]: ...

    @property
    def finalize_hook(self) -> GlobalRef: ...

    @property
    def deepcopy_global(self) -> GlobalRef: ...

    def is_bool(self, slot_name: str) -> bool: ...

    def read_expr(self, slot_name: str, refs: set[Ref]) -> str: ...

    def write_stmt(self, slot_name: str, val_expr: str, refs: set[Ref]) -> str: ...

    def write_zero_stmt(self, slot_name: str, zero_expr: str, refs: set[Ref]) -> str: ...


##


def make_nogc_view_struct(
        view_cls: type,
        member_specs: tuple[tuple[str, str], ...],
        slot_names: tuple[str, ...],
) -> type:
    """Rebuild a container view class as a `no_gc=True` struct with `member_specs`."""

    from ... import _rt  # noqa: PLC0415

    cls_dict = dict(view_cls.__dict__)
    cls_dict.pop('__slots__', None)
    cls_dict.pop('__dict__', None)
    cls_dict.pop('__weakref__', None)
    for sname in slot_names:
        cls_dict.pop(sname, None)
    module = cls_dict.pop('__module__', None)
    qualname = view_cls.__qualname__
    spec_name = f'{module}.{view_cls.__name__}' if isinstance(module, str) and module else view_cls.__name__

    new_cls = _rt.make_struct_type(
        spec_name,
        (object,),
        type,
        member_specs,
        no_gc=True,
        weakref=False,
    )
    if module is not None:
        new_cls.__module__ = module  # noqa
    new_cls.__qualname__ = qualname
    setattr(new_cls, '__slots__', slot_names)

    for k, v in cls_dict.items():
        setattr(new_cls, k, v)
        if k != '__doc__' and (set_name := getattr(type(v), '__set_name__', None)) is not None:
            set_name(v, new_cls, k)  # noqa

    return new_cls


def copy_user_methods_to_view(real_cls: type, view_cls: type) -> None:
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


def finalize_container_view(
        ret_cls: type,
        view_cls: type,
        *,
        cls_attr: str,
        view_attr: str,
        nogc_member_specs: tuple[tuple[str, str], ...] | None = None,
        slot_names: tuple[str, ...] = (),
) -> type:
    """Finalize view struct layout, dataclass introspection attrs, and user methods; return final view class."""

    if nogc_member_specs is not None:
        view_cls = make_nogc_view_struct(view_cls, nogc_member_specs, slot_names)
        setattr(ret_cls, view_attr, view_cls)

    setattr(view_cls, dci.FIELDS, getattr(ret_cls, dci.FIELDS))
    setattr(view_cls, dci.PARAMS, getattr(ret_cls, dci.PARAMS))
    setattr(view_cls, FIELD_NAMES_ATTR, getattr(ret_cls, FIELD_NAMES_ATTR))
    setattr(view_cls, cls_attr, ret_cls)
    setattr(view_cls, '__replace__', replace)
    if hasattr(ret_cls, '__match_args__'):
        setattr(view_cls, '__match_args__', getattr(ret_cls, '__match_args__'))

    copy_user_methods_to_view(ret_cls, view_cls)
    return view_cls


##


def _emit_view_init(
        w: PyWriter,
        slot_names: tuple[str, ...],
        *,
        frozen: bool,
        refs: set[Ref],
) -> None:
    with w.def_('__init__', ('self', *slot_names)):
        if frozen:
            setattr_id = add_ref(OBJECT_SETATTR_GLOBAL, refs).ident
            for sname in slot_names:
                w.line(f'{setattr_id}(self, {sname!r}, {sname})')
        else:
            for sname in slot_names:
                w.line(f'self.{sname} = {sname}')


def _emit_view_inline_property(
        w: PyWriter,
        ip: InlineFieldPlan,
        adapter: ViewFieldAdapter,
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
            with w.block('if value is None:'):
                w.line(adapter.write_zero_stmt(present_slot, 'False', refs))
                for leaf in ip.leaf_slots:
                    w.line(adapter.write_zero_stmt(leaf.slot_name, leaf.zero_expr, refs))
            with w.block('else:'):
                with w.block(f'if {type_id}(value) is not {cls_id}:'):
                    w.line(
                        f'raise {type_err_id}('
                        f'f"expected {{{cls_id}.__qualname__}} or None, '
                        f'got {{{type_id}(value).__qualname__}}"'
                        f')',
                    )
                w.line(adapter.write_stmt(present_slot, 'True', refs))
                for leaf in ip.leaf_slots:
                    w.line(adapter.write_stmt(leaf.slot_name, f'value.{leaf.source_attr}', refs))
        else:
            with w.block(f'if {type_id}(value) is not {cls_id}:'):
                w.line(
                    f'raise {type_err_id}('
                    f'f"expected {{{cls_id}.__qualname__}}, '
                    f'got {{{type_id}(value).__qualname__}}"'
                    f')',
                )
            for leaf in ip.leaf_slots:
                w.line(adapter.write_stmt(leaf.slot_name, f'value.{leaf.source_attr}', refs))


def _emit_view_plain_property(
        w: PyWriter,
        field_name: str,
        adapter: ViewFieldAdapter,
        *,
        frozen: bool,
        refs: set[Ref],
) -> None:
    w.blank()
    w.line('@property')
    with w.def_(field_name, ('self',)):
        w.line(f'return {adapter.read_expr(field_name, refs)}')

    if frozen:
        return

    w.blank()
    w.line(f'@{field_name}.setter')
    with w.def_(field_name, ('self', 'value')):
        if adapter.is_bool(field_name):
            type_id = add_ref(TYPE_GLOBAL, refs).ident
            bool_id = add_ref(BOOL_GLOBAL, refs).ident
            type_err_id = add_ref(TYPE_ERROR_GLOBAL, refs).ident
            with w.block(f'if {type_id}(value) is not {bool_id}:'):
                w.line(
                    f'raise {type_err_id}('
                    f'f"attribute value type must be bool, got {{{type_id}(value).__name__}}"'
                    f')',
                )
        w.line(adapter.write_stmt(field_name, 'value', refs))


def _emit_view_frozen_guards(w: PyWriter, refs: set[Ref]) -> None:
    err_id = add_ref(FROZEN_INSTANCE_ERROR_GLOBAL, refs).ident
    w.blank()
    with w.def_('__setattr__', ('self', 'name', 'value')):
        w.line(f'raise {err_id}(f"cannot assign to field {{name!r}}")')
    w.blank()
    with w.def_('__delattr__', ('self', 'name')):
        w.line(f'raise {err_id}(f"cannot delete field {{name!r}}")')


def _emit_view_eq_and_order(w: PyWriter, ctx: ProcessingContext, adapter: ViewFieldAdapter) -> None:
    flds = ctx[InstanceFields]
    cmp_flds = [f for f in flds if f.compare]
    cond = f'ocls is self.__class__ or ocls is {OWNER_CLS_IDENT}'
    if ctx.cs.soa and ctx.cs.packed:
        other_attr = PACKED_VIEW_ATTR if adapter.view_attr == SOA_VIEW_ATTR else SOA_VIEW_ATTR
        cond += f' or ocls is {OWNER_CLS_IDENT}.{other_attr}'

    if ctx.cs.eq:
        w.blank()
        with w.def_('__eq__', ('self', 'other')):
            with w.block('if self is other:'):
                w.line('return True')
            w.line('ocls = other.__class__')
            with w.block(f'if {cond}:'):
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
                with w.block(f'if {cond}:'):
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


def build_container_view_class_op(
        ctx: ProcessingContext,
        adapter: ViewFieldAdapter,
) -> tuple[AddClassOp, dict[OpRef[ta.Any], Val]]:
    """Build the `POST_SLOTS` `AddClassOp` for a container row view class parameterized by `adapter`."""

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
        return adapter.read_expr(slot_name, refs)

    slots_tuple = ', '.join(repr(s) for s in adapter.slot_names)
    if len(adapter.slot_names) == 1:
        slots_tuple += ','

    w = PyWriter()
    with w.class_(adapter.view_attr):
        w.line('__final__ = True')
        w.line(f'__slots__ = ({slots_tuple})')
        w.blank()

        _emit_view_init(w, adapter.slot_names, frozen=frozen, refs=refs)

        for f in flds:
            if (f_ip := inline_plans.get(f.name)) is not None:
                _emit_view_inline_property(w, f_ip, adapter, _slot_expr, frozen=frozen, refs=refs)
            else:
                _emit_view_plain_property(w, f.name, adapter, frozen=frozen, refs=refs)

        if frozen:
            _emit_view_frozen_guards(w, refs)

        if ctx.cs.repr:
            repr_lines, repr_refs, repr_bindings = build_repr_method(ctx, cls_expr=OWNER_CLS_IDENT)
            refs.update(repr_refs)
            bindings.update(repr_bindings)
            w.blank()
            w.embed(repr_lines)

        _emit_view_eq_and_order(w, ctx, adapter)
        _emit_view_hash(w, ctx, _slot_expr)

        replace_id = add_ref(VIEW_REPLACE_GLOBAL, refs).ident
        deepcopy_id = add_ref(adapter.deepcopy_global, refs).ident
        w.blank()
        with w.def_('__copy__', ('self',)):
            w.line(f'return {replace_id}(self)')
        w.blank()
        with w.def_('__deepcopy__', ('self', 'memo')):
            w.line(f'return {deepcopy_id}(self, memo)')

    return (
        AddClassOp(
            adapter.view_attr,
            tuple(w.get_lines()),
            frozenset(refs),
            if_present='replace',
            finalize_hook=adapter.finalize_hook,
            reassign_local_from_finalize=True,
        ),
        bindings,
    )
