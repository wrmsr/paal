"""Declarative compiled dispatch rules for load-time `ValidationRecord` checks (`validate_record`)."""
import ctypes as ct
import sys
import types
import typing as ta

from ... import _rt
from ..lifting.plans import plan_class_attr
from ..lifting.plans import plan_class_member
from ..lifting.plans import plan_class_value
from ..lifting.plans import plan_delete
from ..lifting.plans import plan_delete_via_object
from ..lifting.plans import plan_method
from ..lifting.plans import plan_method_behind_dict
from ..lifting.plans import plan_property
from ..lifting.plans import plan_property_setter
from ..lifting.plans import plan_special_method
from ..lifting.plans import plan_super_attr_for_owner
from ..lifting.plans import plan_super_for_owner
from ..lifting.plans import uses_object_class
from ..lifting.subtypes import is_plain_dict_subclass
from ..lowering.entrymeta import layout as entry_layout
from ..matching import CompiledMatcher
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import define_matcher
from .keys import code_digest
from .refs import PrimitiveRef
from .refs import ResolveContext
from .refs import resolve_ref
from .validation import _IMMUTABLETYPE
from .validation import _OBJ
from .validation import CellValueCheck
from .validation import ClassAttrCheck
from .validation import CTargetCheck
from .validation import DeletePlanCheck
from .validation import FieldPlanCheck
from .validation import FuncCheck
from .validation import GetSetCheck
from .validation import GlobalValueCheck
from .validation import ImmortalCheck
from .validation import ImmutableVectorcallCheck
from .validation import InlineKeysPreseed
from .validation import LruCacheCheck
from .validation import NoDictCheck
from .validation import RecordCtorCheck
from .validation import RuntimeSetupCheck
from .validation import StorePlanCheck
from .validation import TypeCheck
from .validation import UnshadowedCheck
from .validation import ValidationError
from .validation import ValueEqualCheck
from .validation import _is_immortal
from .validation import _maybe_preseed_inline_keys
from .validation import _read_word
from .validation import _value_matches
from .validation import ensure_runtime_setup
from .validation import extract_c_target
from .validation import get_unshadowed_keys_version
from .validation import replan_single_record_ctor


##


_MISSING: object = object()


def _v_runtime_setup(_ctx: ResolveContext, rec: RuntimeSetupCheck) -> None:
    if not ensure_runtime_setup(rec.kind):
        raise ValidationError(f'runtime setup {rec.kind!r} unavailable')


def _v_type_check(ctx: ResolveContext, rec: TypeCheck) -> None:
    cls = resolve_ref(rec.cls, ctx)
    if not issubclass(type(cls), type):
        raise ValidationError(f'expected type, got {type(cls)}')
    tcls = ta.cast(type, cls)
    if _rt.type_version(tcls) == 0:
        raise ValidationError(f'type_version is 0 for {tcls}')
    if rec.require_immutable and not (tcls.__flags__ & _IMMUTABLETYPE):
        raise ValidationError(f'type {tcls} is no longer immutable')
    if (
            rec.require_ctor_alloc and
            not (_rt.plan_ctor_alloc(tcls) or _rt.plan_list_subclass_alloc(tcls))
    ):
        raise ValidationError(f'type {tcls} is no longer ctor-allocatable')


def _v_inline_keys_preseed(ctx: ResolveContext, rec: InlineKeysPreseed) -> None:
    cls = resolve_ref(rec.cls, ctx)
    if issubclass(type(cls), type):
        _maybe_preseed_inline_keys(ta.cast(type, cls), rec.keys)


def _fp_instance(ctx: ResolveContext, rec: FieldPlanCheck, tcls: type, iname: str) -> None:
    if rec.require_generic_getattr and not _rt.has_generic_getattr(tcls):
        raise ValidationError(f'{tcls} no longer has generic PyObject_GenericGetAttr for {iname!r}')
    planned = _rt.plan_instance_attr(tcls, iname)
    if planned is None:
        raise ValidationError(f'plan_instance_attr({tcls}, {iname!r}) returned None')

    if len(planned) == 3:
        _, off, voff = planned
        if rec.has_default:
            raise ValidationError(f'expected default for {tcls}.{iname}')
    else:
        _, off, voff, def_obj, _def_ver, fallback = planned
        if rec.has_default:
            if not fallback or rec.default is None:
                raise ValidationError(f'fallback mismatch for {tcls}.{iname}')
            if isinstance(rec.default, PrimitiveRef):
                if not _value_matches(def_obj, rec.default, ctx):
                    raise ValidationError(f'default value mismatch for {tcls}.{iname}')
            elif resolve_ref(rec.default, ctx) is not def_obj:
                raise ValidationError(f'default object mismatch for {tcls}.{iname}')

    if off != rec.offset or voff != rec.valid_offset:
        raise ValidationError(
            f'instance field offset mismatch for {tcls}.{iname}: '
            f'{(off, voff)} != {(rec.offset, rec.valid_offset)}',
        )


def _fp_slot(_ctx: ResolveContext, rec: FieldPlanCheck, tcls: type, iname: str) -> None:
    if rec.require_generic_getattr and not _rt.has_generic_getattr(tcls):
        raise ValidationError(f'{tcls} no longer has generic PyObject_GenericGetAttr for slot {iname!r}')
    ps_slot = _rt.plan_slot_attr(tcls, iname)
    if (
            ps_slot is None or
            ps_slot[1] != rec.offset or
            rec.valid_offset != 0
    ):
        raise ValidationError(f'slot offset mismatch for {tcls}.{iname}: {ps_slot} != {rec.offset}')


def _fp_member(_ctx: ResolveContext, rec: FieldPlanCheck, tcls: type, iname: str) -> None:
    pm_attr = _rt.plan_member_attr(tcls, iname)
    if (
            pm_attr is None or
            pm_attr[1] != rec.offset or
            pm_attr[2] != rec.member_kind or
            rec.valid_offset != 0
    ):
        raise ValidationError(
            f'member layout mismatch for {tcls}.{iname}: {pm_attr} != {(rec.offset, rec.member_kind)}',
        )


def _fp_own_value(_ctx: ResolveContext, rec: FieldPlanCheck, tcls: type, iname: str) -> None:
    po = _rt.plan_own_value(tcls, iname)
    if (
            po is None or
            po[1] != rec.offset or
            po[2] != rec.valid_offset
    ):
        raise ValidationError(f'own_value offset mismatch for {tcls}.{iname}: {po}')


def _fp_tuple_field(_ctx: ResolveContext, rec: FieldPlanCheck, tcls: type, iname: str) -> None:
    pt = _rt.plan_tuple_field(tcls, iname)
    if pt is None or pt[1] != rec.tuple_index:
        raise ValidationError(f'tuple_field mismatch for {tcls}.{iname}: {pt} != {rec.tuple_index}')


_FIELD_PLAN_HANDLERS: ta.Mapping[str, ta.Callable[[ResolveContext, FieldPlanCheck, type, str], None]] = frozendict({
    'instance': _fp_instance,
    'slot': _fp_slot,
    'member': _fp_member,
    'own_value': _fp_own_value,
    'tuple_field': _fp_tuple_field,
})


def _v_field_plan(ctx: ResolveContext, rec: FieldPlanCheck) -> None:
    if rec.plan_kind in ('method_field', 'cell_field'):
        # Build-constant MethodType / CellType C struct offsets (verified by epoch).
        return

    if rec.plan_kind == 'sga_origin':
        sga_lay = _rt.sga_origin_layout()
        if sga_lay is None:
            raise ValidationError('sga_origin_layout unavailable')
        _, val_off, valid_off = sga_lay
        if val_off != rec.offset or valid_off != rec.valid_offset:
            raise ValidationError(
                f'sga_origin offset mismatch: {(val_off, valid_off)} != {(rec.offset, rec.valid_offset)}',
            )
        return

    handler = _FIELD_PLAN_HANDLERS.get(rec.plan_kind)
    if handler is None:
        raise ValidationError(f'unknown FieldPlanCheck kind {rec.plan_kind!r}')

    cls = resolve_ref(rec.cls, ctx)
    if not issubclass(type(cls), type):
        raise ValidationError(f'FieldPlanCheck cls is not type: {type(cls)}')
    handler(ctx, rec, ta.cast(type, cls), sys.intern(rec.attr))


def _v_store_plan(ctx: ResolveContext, rec: StorePlanCheck) -> None:
    cls = resolve_ref(rec.cls, ctx)
    if not issubclass(type(cls), type):
        raise ValidationError(f'StorePlanCheck cls is not type: {type(cls)}')
    tcls = ta.cast(type, cls)
    iname = sys.intern(rec.attr)
    if rec.member_kind:
        pm_store = _rt.plan_member_store(tcls, iname, rec.via_object_setattr)
        if (
                pm_store is None or
                pm_store[1] != rec.offset or
                pm_store[2] != rec.member_kind
        ):
            raise ValidationError(
                f'member store plan mismatch for {tcls}.{iname}: {pm_store} != {(rec.offset, rec.member_kind)}',
            )
        return

    if rec.via_object_setattr:
        ps_store = _rt.plan_field_store(tcls, iname, True)
    else:
        ps_store = _rt.plan_store_attr(tcls, iname)

    if ps_store is None:
        raise ValidationError(f'store plan returned None for {tcls}.{iname}')
    kind, _, off = ps_store
    if (kind == 'slot') != rec.slot or off != rec.offset:
        raise ValidationError(f'store plan mismatch for {tcls}.{iname}: {(kind, off)} != {(rec.slot, rec.offset)}')


def _v_delete_plan(ctx: ResolveContext, rec: DeletePlanCheck) -> None:
    cls = resolve_ref(rec.cls, ctx)
    if not issubclass(type(cls), type):
        raise ValidationError(f'DeletePlanCheck cls is not type: {type(cls)}')
    tcls = ta.cast(type, cls)
    iname = sys.intern(rec.attr)
    pd = plan_delete_via_object(tcls, iname) if rec.via_object_delattr else plan_delete(tcls, iname)
    if (
            pd is None or
            pd.offset != rec.offset or
            pd.valid_offset != rec.valid_offset
    ):
        raise ValidationError(f'delete plan mismatch for {tcls}.{iname}')


def _v_unshadowed(ctx: ResolveContext, rec: UnshadowedCheck) -> None:
    cls = resolve_ref(rec.cls, ctx)
    if not issubclass(type(cls), type):
        raise ValidationError(f'UnshadowedCheck cls is not type: {type(cls)}')
    got = get_unshadowed_keys_version(ta.cast(type, cls), rec.attr)
    if got is None or got[1] != rec.valid_offset:
        raise ValidationError(f'unshadowed check failed for {cls}.{rec.attr}')


def _v_no_dict(ctx: ResolveContext, rec: NoDictCheck) -> None:
    cls = resolve_ref(rec.cls, ctx)
    if not issubclass(type(cls), type):
        raise ValidationError(f'NoDictCheck cls is not type: {type(cls)}')
    pm = plan_method_behind_dict(ta.cast(type, cls), sys.intern(rec.attr))
    if pm is None or pm.dict_offset != rec.dict_offset:
        raise ValidationError(f'no-dict check failed for {cls}.{rec.attr}')


def _v_getset(ctx: ResolveContext, rec: GetSetCheck) -> None:
    cls = resolve_ref(rec.cls, ctx)
    if not issubclass(type(cls), type):
        raise ValidationError(f'GetSetCheck cls is not type: {type(cls)}')
    pg = _rt.plan_getset_attr(ta.cast(type, cls), sys.intern(rec.attr))
    if pg is None:
        raise ValidationError(f'plan_getset_attr failed for {cls}.{rec.attr}')


def _v_func(ctx: ResolveContext, rec: FuncCheck) -> None:
    fn = resolve_ref(rec.func, ctx)
    if type(fn) is not types.FunctionType:
        raise ValidationError(f'FuncCheck target is not function: {type(fn)}')
    if code_digest(fn.__code__) != rec.expected_digest:
        raise ValidationError(f'FuncCheck code digest mismatch for {fn.__qualname__}')

    if rec.has_defaults:
        if rec.defaults is None or fn.__defaults__ is not resolve_ref(rec.defaults, ctx):
            raise ValidationError(f'FuncCheck defaults mismatch for {fn.__qualname__}')
    elif fn.__defaults__ is not None:
        raise ValidationError(f'FuncCheck expected None defaults for {fn.__qualname__}')

    if rec.has_kwdefaults:
        if rec.kwdefaults is None or fn.__kwdefaults__ is not resolve_ref(rec.kwdefaults, ctx):
            raise ValidationError(f'FuncCheck kwdefaults mismatch for {fn.__qualname__}')
    elif fn.__kwdefaults__ is not None:
        raise ValidationError(f'FuncCheck expected None kwdefaults for {fn.__qualname__}')

    elay = entry_layout()
    vc = _read_word(id(fn) + elay.function_vectorcall_offset)
    if rec.own:
        if vc not in (elay.function_default_vectorcall_addr, elay.function_rt_vectorcall_addr):
            raise ValidationError(f'FuncCheck unexpected vectorcall for {fn.__qualname__}')
    elif vc != elay.function_default_vectorcall_addr:
        raise ValidationError(f'FuncCheck non-default vectorcall for {fn.__qualname__}')

    if rec.require_version:
        fver = ct.c_uint32.from_address(id(fn) + _OBJ.function_version_offset).value
        cver = _rt.code_version(fn.__code__)
        if not fver or not cver or fver != cver:
            raise ValidationError(f'FuncCheck version mismatch ({fver} vs {cver}) for {fn.__qualname__}')


def _v_global_value(ctx: ResolveContext, rec: GlobalValueCheck) -> None:
    g = resolve_ref(rec.globals_dict, ctx)
    b = resolve_ref(rec.builtins_dict, ctx)
    exp = resolve_ref(rec.expected, ctx)
    if type(g) is not dict or type(b) is not dict:
        raise ValidationError('GlobalValueCheck dict is not dict')

    found = g.get(rec.name, _MISSING)
    if found is _MISSING:
        found = b.get(rec.name, _MISSING)
        if found is _MISSING:
            raise ValidationError(f'global {rec.name!r} missing')

    if type(found) is types.LazyImportType:
        raise ValidationError(f'global {rec.name!r} is a lazy import')
    if found is not exp:
        raise ValidationError(f'global {rec.name!r} identity mismatch')


def _v_cell_value(ctx: ResolveContext, rec: CellValueCheck) -> None:
    cell = resolve_ref(rec.cell, ctx)
    exp = resolve_ref(rec.expected, ctx)
    try:
        got = ta.cast(ta.Any, cell).cell_contents
    except (AttributeError, ValueError) as e:
        raise ValidationError(f'cell empty or invalid: {e}') from e

    if got is not exp:
        raise ValidationError('cell contents mismatch')


def _v_c_target(ctx: ResolveContext, rec: CTargetCheck) -> None:
    obj = resolve_ref(rec.callable_ref, ctx)
    extracted = extract_c_target(obj, is_method=rec.is_method)
    if extracted is None:
        raise ValidationError(f'extract_c_target failed for {type(obj)}')
    _, flags, _, cls_addr = extracted
    if flags != rec.flags or (cls_addr != 0) != rec.has_cls:
        raise ValidationError(f'CTarget flags/cls mismatch: {flags} != {rec.flags}')


def _v_lru_cache(ctx: ResolveContext, rec: LruCacheCheck) -> None:
    from ...cpy.layout import lru_cache_layout as _lru_layout  # noqa: PLC0415

    lay = _lru_layout()
    wobj = resolve_ref(rec.wrapper_ref, ctx)
    if not lay.valid or type(wobj) is not lay.wrapper_type:
        raise ValidationError(f'LruCacheCheck failed for {type(wobj)}')
    w_any: ta.Any = wobj
    if w_any.cache_info().maxsize is not None or w_any.cache_parameters().get('typed'):
        raise ValidationError(f'LruCacheCheck failed for {type(wobj)}')


def _v_record_ctor(ctx: ResolveContext, rec: RecordCtorCheck) -> None:
    cls = resolve_ref(rec.cls, ctx)
    if not issubclass(type(cls), type):
        raise ValidationError(f'RecordCtorCheck cls is not type: {type(cls)}')
    ctor_planned = replan_single_record_ctor(ta.cast(type, cls), rec.nfields, rec.kind)
    if ctor_planned is None:
        raise ValidationError(f'replan_single_record_ctor failed for {cls}')
    ctor, _, _ = ctor_planned
    if (
            ctor.kind != rec.kind or
            ctor.nfields != rec.nfields or
            bool(ctor.meta_addr) != rec.has_meta or
            bool(ctor.cell_addr) != rec.has_cell or
            bool(ctor.cell_addr & 1) != rec.cell_is_setattr
    ):
        raise ValidationError(f'RecordCtorCheck shape mismatch for {cls}')


def _v_immortal(ctx: ResolveContext, rec: ImmortalCheck) -> None:
    obj = resolve_ref(rec.obj, ctx)
    if not _is_immortal(obj):
        raise ValidationError(f'object {type(obj).__name__} is not immortal in target process')


def _v_immutable_vectorcall(ctx: ResolveContext, rec: ImmutableVectorcallCheck) -> None:
    obj = resolve_ref(rec.callable_ref, ctx)
    if not _rt.immutable_vectorcall(obj):
        raise ValidationError(f'immutable_vectorcall returned 0 for {type(obj).__name__}')


def _v_value_equal(ctx: ResolveContext, rec: ValueEqualCheck) -> None:
    val_got = resolve_ref(rec.target, ctx)
    if not _value_matches(val_got, rec.expected, ctx):
        raise ValidationError(f'ValueEqualCheck mismatch for {rec.target!r}')


def _check_class_expected(got: object, rec: ClassAttrCheck, ctx: ResolveContext, tcls: type) -> None:
    if rec.expected is None:
        raise ValidationError(f'ClassAttrCheck({rec.kind}) missing expected for {tcls}.{rec.attr}')
    if rec.by_value:
        if not _value_matches(got, rec.expected, ctx):
            raise ValidationError(f'ClassAttrCheck({rec.kind}) value mismatch for {tcls}.{rec.attr}')
    elif got is not resolve_ref(rec.expected, ctx):
        raise ValidationError(f'ClassAttrCheck({rec.kind}) object mismatch for {tcls}.{rec.attr}')

    if rec.expected_code_digest:
        if type(got) is not types.FunctionType or code_digest(got.__code__) != rec.expected_code_digest:
            raise ValidationError(f'ClassAttrCheck({rec.kind}) code digest mismatch for {tcls}.{rec.attr}')


def _v_class_attr(ctx: ResolveContext, rec: ClassAttrCheck) -> None:  # noqa: C901, PLR0911, PLR0912
    cls = resolve_ref(rec.cls, ctx)
    if not issubclass(type(cls), type):
        raise ValidationError(f'ClassAttrCheck cls is not type: {type(cls)}')
    tcls = ta.cast(type, cls)
    k = rec.kind
    if k == 'object_class':
        if not uses_object_class(tcls):
            raise ValidationError(f'object.__class__ mismatch for {tcls}')
        return

    if k == 'plain_dict':
        if not is_plain_dict_subclass(tcls, rec.attr):
            raise ValidationError(f'plain_dict mismatch for {tcls}.{rec.attr}')
        return

    iname = sys.intern(rec.attr)
    if k == 'class_value':
        cv = plan_class_value(tcls, iname)
        if cv is None:
            raise ValidationError(f'plan_class_value failed for {tcls}.{iname}')
        _check_class_expected(cv.value, rec, ctx, tcls)
        return

    if k == 'class_attr':
        ca = plan_class_attr(tcls, iname)
        if ca is None:
            raise ValidationError(f'plan_class_attr failed for {tcls}.{iname}')
        _check_class_expected(ca.value, rec, ctx, tcls)
        return

    if k == 'class_member':
        cm = plan_class_member(tcls, iname)
        if cm is None or cm.bound != rec.flag:
            raise ValidationError(f'plan_class_member mismatch for {tcls}.{iname}')
        _check_class_expected(cm.member, rec, ctx, tcls)
        return

    if k == 'method':
        pm = plan_method(tcls, iname)
        if pm is None:
            raise ValidationError(f'plan_method failed for {tcls}.{iname}')
        if rec.extra_ref is not None:
            if pm.bound_cls is not resolve_ref(rec.extra_ref, ctx):
                raise ValidationError(f'plan_method bound_cls mismatch for {tcls}.{iname}')
        elif pm.bound_cls is not None:
            raise ValidationError(f'plan_method unexpected bound_cls for {tcls}.{iname}')
        _check_class_expected(pm.member, rec, ctx, tcls)
        return

    if k == 'method_lazy':
        pl = plan_method_behind_dict(tcls, iname)
        if pl is None:
            raise ValidationError(f'plan_method_behind_dict failed for {tcls}.{iname}')
        _check_class_expected(pl.member, rec, ctx, tcls)
        return

    if k == 'property':
        pp = plan_property(tcls, iname)
        if pp is None:
            raise ValidationError(f'plan_property failed for {tcls}.{iname}')
        if rec.extra_ref is not None:
            if pp.prop_obj is not resolve_ref(rec.extra_ref, ctx):
                raise ValidationError(f'plan_property prop_obj mismatch for {tcls}.{iname}')
        elif pp.prop_obj is not None:
            raise ValidationError(f'plan_property unexpected prop_obj for {tcls}.{iname}')
        _check_class_expected(pp.getter, rec, ctx, tcls)
        return

    if k == 'property_setter':
        ps = plan_property_setter(tcls, iname)
        if ps is None:
            raise ValidationError(f'plan_property_setter failed for {tcls}.{iname}')
        _check_class_expected(ps.setter, rec, ctx, tcls)
        return

    if k == 'special':
        sp = plan_special_method(tcls, iname)
        if sp is None or sp.receiver != rec.extra_str:
            raise ValidationError(f'plan_special_method mismatch for {tcls}.{iname}')
        _check_class_expected(sp.member, rec, ctx, tcls)
        return

    if k == 'dunder':
        found_d = next((c.__dict__[iname] for c in tcls.__mro__ if iname in c.__dict__), None)
        if type(found_d) is not types.FunctionType or not _rt.type_version(tcls):
            raise ValidationError(f'dunder lookup failed for {tcls}.{iname}')
        if iname == '__getattribute__':
            has_ga = any('__getattr__' in c.__dict__ for c in tcls.__mro__ if c is not object)
            if has_ga != rec.flag:
                raise ValidationError(f'dunder __getattr__ hook mismatch for {tcls}')
        _check_class_expected(found_d, rec, ctx, tcls)
        return

    if k == 'getattr_hook':
        found_ga = next(
            (c.__dict__['__getattr__'] for c in tcls.__mro__ if c is not object and '__getattr__' in c.__dict__),
            _MISSING,
        )
        if found_ga is _MISSING:
            raise ValidationError(f'getattr_hook missing for {tcls}')
        _check_class_expected(found_ga, rec, ctx, tcls)
        return

    if k == 'super':
        owner_s = resolve_ref(rec.extra_ref, ctx) if rec.extra_ref is not None else None
        if not issubclass(type(owner_s), type):
            raise ValidationError(f'super owner is not type for {tcls}.{iname}')
        psup = plan_super_for_owner(tcls, ta.cast(type, owner_s), iname)
        if psup is None:
            raise ValidationError(f'plan_super_for_owner failed for {tcls}.{iname}')
        _check_class_expected(psup.found, rec, ctx, tcls)
        return

    if k == 'super_attr':
        owner_sa = resolve_ref(rec.extra_ref, ctx) if rec.extra_ref is not None else None
        if not issubclass(type(owner_sa), type):
            raise ValidationError(f'super_attr owner is not type for {tcls}.{iname}')
        psupa = plan_super_attr_for_owner(tcls, ta.cast(type, owner_sa), iname)
        if psupa is None or (psupa.getter is not None) != rec.flag:
            raise ValidationError(f'plan_super_attr_for_owner mismatch for {tcls}.{iname}')
        _check_class_expected(psupa.getter if rec.flag else psupa.found, rec, ctx, tcls)
        return

    if k == 'ctor_init':
        found_init = next((c.__dict__['__init__'] for c in tcls.__mro__ if '__init__' in c.__dict__), None)
        if found_init is None:
            raise ValidationError(f'ctor __init__ missing for {tcls}')
        _check_class_expected(found_init, rec, ctx, tcls)
        return

    if k == 'ctor_new':
        if type(tcls) is not type or not _rt.type_version(tcls):
            raise ValidationError(f'ctor __new__ metaclass/version mismatch for {tcls}')
        found_new = next((c.__dict__['__new__'] for c in tcls.__mro__ if '__new__' in c.__dict__), None)
        if found_new is None:
            raise ValidationError(f'ctor __new__ missing for {tcls}')
        _check_class_expected(found_new, rec, ctx, tcls)
        return

    raise ValidationError(f'unknown ClassAttrCheck kind {k!r}')


##


def build_validation_ruleset() -> RuleSet[ResolveContext, None]:
    rb: RuleBuilder[ResolveContext, None] = RuleBuilder(name='validate_vault_record', infallible=True)
    rb.dispatch(RuntimeSetupCheck, _v_runtime_setup)
    rb.dispatch(TypeCheck, _v_type_check)
    rb.dispatch(InlineKeysPreseed, _v_inline_keys_preseed)
    rb.dispatch(FieldPlanCheck, _v_field_plan)
    rb.dispatch(StorePlanCheck, _v_store_plan)
    rb.dispatch(DeletePlanCheck, _v_delete_plan)
    rb.dispatch(UnshadowedCheck, _v_unshadowed)
    rb.dispatch(NoDictCheck, _v_no_dict)
    rb.dispatch(GetSetCheck, _v_getset)
    rb.dispatch(FuncCheck, _v_func)
    rb.dispatch(GlobalValueCheck, _v_global_value)
    rb.dispatch(CellValueCheck, _v_cell_value)
    rb.dispatch(CTargetCheck, _v_c_target)
    rb.dispatch(LruCacheCheck, _v_lru_cache)
    rb.dispatch(RecordCtorCheck, _v_record_ctor)
    rb.dispatch(ImmortalCheck, _v_immortal)
    rb.dispatch(ImmutableVectorcallCheck, _v_immutable_vectorcall)
    rb.dispatch(ValueEqualCheck, _v_value_equal)
    rb.dispatch(ClassAttrCheck, _v_class_attr)
    return rb.build()


default_validation_matcher: ta.Callable[[], CompiledMatcher[ResolveContext, None]] = define_matcher(
    build_validation_ruleset,
    module=__name__,
)
