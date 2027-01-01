"""Declarative per-op analysis handlers & compiled op dispatch rules for relocatable vault compilation."""
import ctypes as ct
import struct
import sys
import types
import typing as ta

from ... import _rt
from ...opinfo.intrinsics import LeafCallTable
from ...opinfo.intrinsics import Oparg
from ...opinfo.intrinsics import OpargHi
from ...opinfo.intrinsics import OpargLo
from ...qbe.lite.bits import wrap64
from ...utils import check
from ..ir.ops import UNBOXED_MULTI_RECORD
from ..ir.ops import UNBOXED_RET_MULTI
from ..ir.ops import AbcToken
from ..ir.ops import AllocInstance
from ..ir.ops import ArrayCacheLoad
from ..ir.ops import Call
from ..ir.ops import CallBound
from ..ir.ops import CallBuiltin
from ..ir.ops import CallC
from ..ir.ops import CallEx
from ..ir.ops import CallGetter
from ..ir.ops import CallKnown
from ..ir.ops import CallLruCache
from ..ir.ops import CallMapCtor
from ..ir.ops import CallRecord
from ..ir.ops import Const
from ..ir.ops import ConstFloat
from ..ir.ops import ConstInt
from ..ir.ops import DeleteField
from ..ir.ops import GetAttrDefault
from ..ir.ops import GuardCell
from ..ir.ops import GuardCFunction
from ..ir.ops import GuardClassVersion
from ..ir.ops import GuardFieldIs
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import GuardNoDict
from ..ir.ops import GuardType
from ..ir.ops import GuardUnshadowed
from ..ir.ops import GuardVersionSet
from ..ir.ops import IntCompareObj
from ..ir.ops import IntMask
from ..ir.ops import IntWideChain
from ..ir.ops import IsInstance
from ..ir.ops import IsInstanceKnown
from ..ir.ops import IsTypeVersion
from ..ir.ops import Leaf
from ..ir.ops import LoadField
from ..ir.ops import LoadGetSet
from ..ir.ops import LoadMember
from ..ir.ops import LoadTupleItem
from ..ir.ops import MakeBoundMethod
from ..ir.ops import MakeGen1
from ..ir.ops import ReadGlobal
from ..ir.ops import StoreField
from ..ir.ops import StoreMember
from ..ir.ops import UnboxIntIndex
from ..ir.ops import VirtualRecord
from ..ir.ops import unpack_unboxed_sig_full
from ..ir.optraits import ARRAY_ITEM_OPS
from ..lifting.plans import plan_delete
from ..lifting.plans import plan_delete_via_object
from ..lifting.plans import plan_method_behind_dict
from ..lifting.subtypes import relocatable_version_mask
from ..lifting.tracking import IMMUTABLE_TYPES
from ..lifting.tracking import type_in
from ..lowering.entrymeta import layout as entry_layout
from ..matching import CompiledMatcher
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import define_matcher
from .analyzecommon import AnalyzeCtx
from .analyzecommon import _cls_candidate_attrs
from .analyzecommon import _find_owner_cls
from .analyzecommon import _record_guard_field_is_validation
from .analyzecommon import _record_load_field_validation
from .analyzecommon import _state_code_and_instr
from .analyzecommon import _validate_field_read_common
from .artifact import CodeStateSlot
from .artifact import CTargetSlot
from .artifact import FloatBitsSlot
from .artifact import FuncVersionSlot
from .artifact import GetSetSlot
from .artifact import HelperSlot
from .artifact import ImmutableVectorcallSlot
from .artifact import KeysVersionSlot
from .artifact import ObjAddrSlot
from .artifact import RecordFieldSlot
from .artifact import RecordSpec
from .artifact import RuntimeAddrSlot
from .artifact import TypeVersionSlot
from .keys import code_digest
from .refs import _CELL_TYPE
from .refs import ObjRef
from .refs import SymbolizeError
from .reloccommon import _FLOAT
from .reloccommon import _IMMUTABLETYPE
from .reloccommon import _LL
from .reloccommon import _OBJ
from .reloccommon import _TYPE
from .reloccommon import UncacheableError
from .validation import CellValueCheck
from .validation import CTargetCheck
from .validation import DeletePlanCheck
from .validation import FieldPlanCheck
from .validation import FuncCheck
from .validation import GetSetCheck
from .validation import GlobalValueCheck
from .validation import ImmutableVectorcallCheck
from .validation import LruCacheCheck
from .validation import NoDictCheck
from .validation import RecordCtorCheck
from .validation import RuntimeSetupCheck
from .validation import StorePlanCheck
from .validation import TypeCheck
from .validation import UnshadowedCheck
from .validation import extract_c_target
from .validation import get_unshadowed_keys_version


##
# Per-op analysis handlers


def _an_const_int(ctx: AnalyzeCtx, op: ConstInt) -> None:
    imms = ctx.op_extra_imms
    imms.add(op.value)
    imms.add(wrap64(op.value))
    imms.add(op.value - 1)
    imms.add(op.value + 1)
    imms.add(-op.value)


def _an_int_mask(ctx: AnalyzeCtx, op: IntMask) -> None:
    imms = ctx.op_extra_imms
    imms.add(op.mask)
    imms.add(wrap64(op.mask))


def _an_int_wide_chain(ctx: AnalyzeCtx, op: IntWideChain) -> None:
    imms = ctx.op_extra_imms
    for _name, idx, _rev, cval in op.steps:
        if idx < 0 and cval is not None:
            imms.add(cval)
            imms.add(wrap64(cval))
            imms.add(cval - 1)
            imms.add(cval + 1)
            imms.add(-cval)


def _an_const(ctx: AnalyzeCtx, op: Const) -> None:
    ref = ctx.register_obj(op.obj, allow_value=True)
    ctx.add_pin(ref)


def _an_const_float(ctx: AnalyzeCtx, op: ConstFloat) -> None:
    fval = op.obj
    bits = int.from_bytes(struct.pack('<d', fval), 'little')
    addr = id(fval) + _FLOAT['fval_offset']
    try:
        fref = ctx.sym.symbolize(fval)
        ctx.addr_map.setdefault(addr, ObjAddrSlot(fref, addend=_FLOAT['fval_offset']))
        ctx.add_pin(fref)
    except SymbolizeError:
        ctx.addr_map.setdefault(addr, FloatBitsSlot(bits))


def _an_guard_is(ctx: AnalyzeCtx, op: GuardIs) -> None:
    ctx.add_pin(ctx.register_obj(op.obj))


def _an_guard_cfunction(ctx: AnalyzeCtx, op: GuardCFunction) -> None:
    if op.func is None:
        raise UncacheableError('guard_cfunction_none')
    fref = ctx.register_obj(op.func)
    ctx.add_pin(fref)
    ml = ct.c_void_p.from_address(id(op.func) + _OBJ.cfunction_ml_offset).value or 0
    cself = ct.c_void_p.from_address(id(op.func) + _OBJ.cfunction_self_offset).value or 0
    if ml:
        ctx.addr_map.setdefault(ml, CTargetSlot(fref, False, 'ml'))
    if cself:
        ctx.addr_map.setdefault(cself, CTargetSlot(fref, False, 'cself'))


def _an_guard_type(ctx: AnalyzeCtx, op: GuardType) -> None:
    cls_ref = ctx.register_obj(op.cls)
    ctx.add_pin(cls_ref)
    is_imm = type_in(op.cls, IMMUTABLE_TYPES) or bool(op.cls.__flags__ & _IMMUTABLETYPE)
    ctx.add_val(TypeCheck(cls_ref, require_immutable=is_imm))
    ctx.op_version_slots.setdefault(id(op), {})[op.version] = TypeVersionSlot(cls_ref)


def _an_guard_version_set(ctx: AnalyzeCtx, op: GuardVersionSet) -> None:
    # Set this before lowering so the index in each body and the serialized table agree.
    op.mask = relocatable_version_mask(op.versions, op.mask)
    ctx.add_pin(ctx.register_obj(op.base))
    if op.method_func is not None:
        ctx.add_pin(ctx.register_obj(op.method_func))


def _an_is_type_version(ctx: AnalyzeCtx, op: IsTypeVersion) -> None:
    cls_ref = ctx.register_obj(op.cls)
    ctx.add_pin(cls_ref)
    is_imm = type_in(op.cls, IMMUTABLE_TYPES)
    ctx.add_val(TypeCheck(cls_ref, require_immutable=is_imm))
    ctx.op_version_slots.setdefault(id(op), {})[op.version] = TypeVersionSlot(cls_ref)


def _an_guard_class_version(ctx: AnalyzeCtx, op: GuardClassVersion) -> None:
    cls_obj = (
        op.args[0].obj if (op.args and isinstance(op.args[0], Const))
        else ctx.type_by_version.get(op.version)
    )
    if cls_obj is None or not issubclass(type(cls_obj), type):
        raise UncacheableError('guard_class_version_unknown_cls', f'ver={op.version}')
    cls_ref = ctx.register_obj(cls_obj)
    ctx.add_pin(cls_ref)
    ctx.add_val(TypeCheck(cls_ref))
    ctx.op_version_slots.setdefault(id(op), {})[op.version] = TypeVersionSlot(cls_ref)


def _an_guard_unshadowed(ctx: AnalyzeCtx, op: GuardUnshadowed) -> None:
    cls_ref = ctx.register_obj(op.cls, extra_offsets=(_OBJ.heaptype_cached_keys_offset,))
    ctx.add_pin(cls_ref)
    attr_name = op.attr
    sci = _state_code_and_instr(ctx.code, op)
    if not attr_name and sci is not None:
        sc, sc_instr = sci
        if sc_instr.opinfo.name == 'LOAD_ATTR' and (sc_instr.oparg >> 1) < len(sc.co_names):
            attr_name = sc.co_names[sc_instr.oparg >> 1]

    got: tuple[int, int] | None = None
    if attr_name:
        got = get_unshadowed_keys_version(op.cls, attr_name)

    if got is None or got[0] != op.keys_version or got[1] != op.valid_offset:
        for cand in _cls_candidate_attrs(op.cls, ctx.graph_candidate_names):
            cand_got = get_unshadowed_keys_version(op.cls, cand)
            if cand_got is not None and cand_got[0] == op.keys_version and cand_got[1] == op.valid_offset:
                attr_name = cand
                got = cand_got
                break

    if (
            not attr_name or
            got is None or
            got[0] != op.keys_version or
            got[1] != op.valid_offset
    ):
        raise UncacheableError('guard_unshadowed_plan_mismatch', f'{op.cls}.{attr_name!r}')
    if op.managed_dict and op.attr:
        ctx.add_pin(ctx.register_obj(op.attr))
    ctx.add_val(UnshadowedCheck(cls_ref, attr_name, op.valid_offset))
    ctx.op_version_slots.setdefault(id(op), {})[op.keys_version] = KeysVersionSlot(cls_ref, attr_name)


def _an_guard_no_dict(ctx: AnalyzeCtx, op: GuardNoDict) -> None:
    owner_cls = _find_owner_cls(op.args[0] if op.args else None, ctx.guarded_types)
    attr_name = ''
    sci = _state_code_and_instr(ctx.code, op)
    if sci is not None:
        sc, sc_instr = sci
        if sc_instr.opinfo.name == 'LOAD_ATTR' and (sc_instr.oparg >> 1) < len(sc.co_names):
            attr_name = sc.co_names[sc_instr.oparg >> 1]

    if owner_cls is None:
        raise UncacheableError('guard_no_dict_unverified', f'off={op.offset}')
    cands_nd = ([attr_name] if attr_name else []) + _cls_candidate_attrs(owner_cls, ctx.graph_candidate_names)
    matched_nd = ''
    for cand in cands_nd:
        pm = plan_method_behind_dict(owner_cls, sys.intern(cand))
        if pm is not None and pm.dict_offset == op.offset:
            matched_nd = cand
            break

    if not matched_nd:
        raise UncacheableError('guard_no_dict_mismatch', f'{owner_cls}.{attr_name}')
    cls_ref = ctx.register_obj(owner_cls)
    ctx.add_pin(cls_ref)
    ctx.add_val(NoDictCheck(cls_ref, matched_nd, op.offset))


def _an_load_field(ctx: AnalyzeCtx, op: LoadField) -> None:
    if op.attr:
        ctx.add_pin(ctx.register_obj(op.attr))
    if op.cold_attr:
        ctx.add_pin(ctx.register_obj(op.cold_attr))
    def_ref: ObjRef | None = None
    if op.has_default:
        def_ref = ctx.register_obj(op.default, allow_value=True)
        ctx.add_pin(def_ref)
        ctx.validate_const_or_dynamic_slot(op.default, def_ref, 'unvalidatable_field_default')

    if op.keys_version and op.cls is not None:
        cls_ref = ctx.register_obj(op.cls, extra_offsets=(_OBJ.heaptype_cached_keys_offset,))
        ctx.add_pin(cls_ref)
        got_kv = get_unshadowed_keys_version(op.cls, op.attr)
        if got_kv is None or got_kv[0] != op.keys_version or got_kv[1] != op.valid_offset:
            raise UncacheableError('load_field_keys_mismatch', f'{op.cls}.{op.attr!r}')
        ctx.add_val(UnshadowedCheck(cls_ref, op.attr, op.valid_offset))
        ctx.op_version_slots.setdefault(id(op), {})[op.keys_version] = KeysVersionSlot(cls_ref, op.attr)
        return

    owner_lf = op.cls or _find_owner_cls(op.args[0] if op.args else None, ctx.guarded_types)
    if (
            op.valid_offset == 0 and
            owner_lf is not None and
            (
                (op.attr and (owner_lf, op.attr, 'slot', op.offset, '') in ctx.vset_specs) or
                (not op.attr and (owner_lf, op.offset) in ctx.vset_slot_specs)
            )
    ):
        ctx.add_pin(ctx.register_obj(owner_lf))
        return

    _record_load_field_validation(ctx, op, def_ref)


def _an_getattr_default(ctx: AnalyzeCtx, op: GetAttrDefault) -> None:
    ctx.add_pin(ctx.register_obj(op.attr))


def _an_load_tuple_item(ctx: AnalyzeCtx, op: LoadTupleItem) -> None:
    owner_cls = _find_owner_cls(op.args[0] if op.args else None, ctx.guarded_types)
    attr_name = ''
    sci = _state_code_and_instr(ctx.code, op)
    if sci is not None:
        sc, sc_instr = sci
        if sc_instr.opinfo.name == 'LOAD_ATTR' and (sc_instr.oparg >> 1) < len(sc.co_names):
            attr_name = sc.co_names[sc_instr.oparg >> 1]

    if owner_cls is None:
        raise UncacheableError('load_tuple_item_unverified', f'idx={op.index}')
    cands_lt = ([attr_name] if attr_name else []) + _cls_candidate_attrs(owner_cls, ctx.graph_candidate_names)
    matched_lt = ''
    for cand in cands_lt:
        pt = _rt.plan_tuple_field(owner_cls, sys.intern(cand))
        if pt is not None and pt[1] == op.index:
            matched_lt = cand
            break

    if not matched_lt:
        raise UncacheableError('load_tuple_item_mismatch', f'{owner_cls}.{attr_name}')
    cls_ref = ctx.register_obj(owner_cls)
    ctx.add_pin(cls_ref)
    ctx.add_val(FieldPlanCheck(cls_ref, matched_lt, 'tuple_field', 0, 0, tuple_index=op.index))


def _an_load_member(ctx: AnalyzeCtx, op: LoadMember) -> None:
    owner_cls = op.cls or _find_owner_cls(op.args[0] if op.args else None, ctx.guarded_types)
    if owner_cls is None or not op.attr:
        raise UncacheableError('load_member_unverified', f'+{op.offset} {op.kind}')
    cls_ref = ctx.register_obj(owner_cls)
    ctx.add_pin(cls_ref)
    if (owner_cls, op.attr, 'member', op.offset, op.kind) not in ctx.vset_specs:
        pm_attr = _rt.plan_member_attr(owner_cls, sys.intern(op.attr))
        if pm_attr is None or pm_attr[1] != op.offset or pm_attr[2] != op.kind:
            raise UncacheableError('load_member_mismatch', f'{owner_cls}.{op.attr} +{op.offset} {op.kind}')
        ctx.add_val(FieldPlanCheck(cls_ref, op.attr, 'member', op.offset, 0, member_kind=op.kind))


def _an_store_member(ctx: AnalyzeCtx, op: StoreMember) -> None:
    owner_cls = op.cls or _find_owner_cls(op.args[0] if op.args else None, ctx.guarded_types)
    if owner_cls is None or not op.attr:
        raise UncacheableError('store_member_unverified', f'+{op.offset} {op.kind}')
    cls_ref = ctx.register_obj(owner_cls)
    ctx.add_pin(cls_ref)
    if op.via_object_setattr or (owner_cls, op.attr, 'store_member', op.offset, op.kind) not in ctx.vset_specs:
        pms = _rt.plan_member_store(owner_cls, sys.intern(op.attr), op.via_object_setattr)
        if pms is None or pms[1] != op.offset or pms[2] != op.kind:
            raise UncacheableError('store_member_mismatch', f'{owner_cls}.{op.attr} +{op.offset} {op.kind}')
        ctx.add_val(StorePlanCheck(
            cls_ref,
            op.attr,
            op.via_object_setattr,
            True,
            op.offset,
            member_kind=op.kind,
        ))


def _an_guard_field_is(ctx: AnalyzeCtx, op: GuardFieldIs) -> None:
    ctx.add_pin(ctx.register_obj(op.obj))
    owner_gfi = _find_owner_cls(op.args[0] if op.args else None, ctx.guarded_types)
    if op.valid_offset == 0 and owner_gfi is not None and (owner_gfi, op.offset) in ctx.vset_slot_specs:
        ctx.add_pin(ctx.register_obj(owner_gfi))
    else:
        _record_guard_field_is_validation(ctx, op)


def _an_store_field_nonfresh(ctx: AnalyzeCtx, op: StoreField, sci: tuple[types.CodeType, ta.Any] | None) -> None:
    if op.version == 0 and op.slot:
        sf_vcls = op.cls or _find_owner_cls(op.args[0] if op.args else None, ctx.guarded_types)
        if (
                sf_vcls is None or
                not op.attr or
                (sf_vcls, op.attr, 'store_slot', op.offset, '') not in ctx.vset_specs
        ):
            raise UncacheableError('store_field_vset_unverified', f'{sf_vcls}.{op.attr!r} +{op.offset}')
        ctx.add_pin(ctx.register_obj(sf_vcls))
        return

    sf_cls = ctx.type_by_version.get(op.version)
    if sf_cls is None and op.slot and op.offset == _OBJ.cell_ref_offset:
        if _rt.type_version(_CELL_TYPE) == op.version:
            sf_cls = _CELL_TYPE

    if sf_cls is None:
        raise UncacheableError('store_field_unknown_cls', f'ver={op.version}')
    cls_ref = ctx.register_obj(sf_cls)
    ctx.add_pin(cls_ref)
    if sf_cls is _CELL_TYPE and op.slot and op.offset == _OBJ.cell_ref_offset:
        ctx.add_val(TypeCheck(cls_ref))
        ctx.op_version_slots.setdefault(id(op), {})[op.version] = TypeVersionSlot(cls_ref)
        return

    attr_name = op.attr
    via_setattr = False
    if not attr_name and sci is not None:
        sc, sc_instr = sci
        iname_op = sc_instr.opinfo.name
        if iname_op == 'STORE_ATTR' and sc_instr.oparg < len(sc.co_names):
            attr_name = sc.co_names[sc_instr.oparg]
        elif iname_op == 'CALL':
            for cand in sc.co_consts:
                if type(cand) is str:
                    ps = _rt.plan_field_store(sf_cls, sys.intern(cand), True)
                    if (
                            ps is not None and
                            ps[1] == op.version and
                            ps[2] == op.offset and
                            (ps[0] == 'slot') == op.slot
                    ):
                        attr_name = cand
                        via_setattr = True
                        break

    cands_sf = ([attr_name] if attr_name else []) + _cls_candidate_attrs(sf_cls, ctx.graph_candidate_names)
    matched_sf = ''
    matched_via = via_setattr
    for cand in cands_sf:
        icand = sys.intern(cand)
        if not via_setattr:
            ps_c = _rt.plan_store_attr(sf_cls, icand)
            if ps_c is not None and ps_c[2] == op.offset and (ps_c[0] == 'slot') == op.slot:
                matched_sf, matched_via = cand, False
                break

        ps_c = _rt.plan_field_store(sf_cls, icand, True)
        if ps_c is not None and ps_c[2] == op.offset and (ps_c[0] == 'slot') == op.slot:
            matched_sf, matched_via = cand, True
            break

    if not matched_sf:
        raise UncacheableError('store_field_plan_mismatch', f'{sf_cls}.{attr_name!r} +{op.offset}')
    ctx.add_val(StorePlanCheck(cls_ref, matched_sf, matched_via, op.slot, op.offset))
    ctx.op_version_slots.setdefault(id(op), {})[op.version] = TypeVersionSlot(cls_ref)


def _an_store_field_fresh(ctx: AnalyzeCtx, op: StoreField, sci: tuple[types.CodeType, ta.Any] | None) -> None:
    owner_cls = _find_owner_cls(op.args[0] if op.args else None, ctx.guarded_types)
    if owner_cls is None:
        raise UncacheableError('store_field_fresh_no_cls', f'+{op.offset}')
    cls_ref = ctx.register_obj(owner_cls)
    ctx.add_pin(cls_ref)
    attr_name = op.attr
    if not attr_name and sci is not None:
        sc, sc_instr = sci
        if sc_instr.opinfo.name == 'STORE_ATTR' and sc_instr.oparg < len(sc.co_names):
            attr_name = sc.co_names[sc_instr.oparg]
        elif sc_instr.opinfo.name == 'CALL':
            for cand in sc.co_consts:
                if type(cand) is str:
                    ps = _rt.plan_field_store(owner_cls, sys.intern(cand), True)
                    if ps is not None and ps[2] == op.offset and (ps[0] == 'slot') == op.slot:
                        attr_name = cand
                        break

    cands_fr = ([attr_name] if attr_name else []) + _cls_candidate_attrs(owner_cls, ctx.graph_candidate_names)
    matched_fr = ''
    matched_fr_via = False
    for cand in cands_fr:
        icand = sys.intern(cand)
        ps_c = _rt.plan_store_attr(owner_cls, icand)
        if ps_c is not None and ps_c[2] == op.offset and (ps_c[0] == 'slot') == op.slot:
            matched_fr, matched_fr_via = cand, False
            break

        ps_c = _rt.plan_field_store(owner_cls, icand, True)
        if ps_c is not None and ps_c[2] == op.offset and (ps_c[0] == 'slot') == op.slot:
            matched_fr, matched_fr_via = cand, True
            break

    if not matched_fr:
        raise UncacheableError('store_field_fresh_mismatch', f'{owner_cls}.{attr_name!r} +{op.offset}')
    ctx.add_val(StorePlanCheck(cls_ref, matched_fr, matched_fr_via, op.slot, op.offset))


def _an_store_field(ctx: AnalyzeCtx, op: StoreField) -> None:
    if op.attr:
        ctx.add_pin(ctx.register_obj(op.attr))
    sci = _state_code_and_instr(ctx.code, op)
    if not op.fresh:
        _an_store_field_nonfresh(ctx, op, sci)
    else:
        _an_store_field_fresh(ctx, op, sci)


def _an_delete_field(ctx: AnalyzeCtx, op: DeleteField) -> None:
    ctx.add_pin(ctx.register_obj(op.attr))
    owner_cls = _find_owner_cls(op.args[0] if op.args else None, ctx.guarded_types)
    if owner_cls is None:
        raise UncacheableError('delete_field_no_cls', op.attr)
    pd = (
        plan_delete_via_object(owner_cls, sys.intern(op.attr))
        if op.via_object_delattr else
        plan_delete(owner_cls, sys.intern(op.attr))
    )
    if pd is None or pd.offset != op.offset or pd.valid_offset != op.valid_offset:
        raise UncacheableError('delete_field_mismatch', f'{owner_cls}.{op.attr}')
    cls_ref = ctx.register_obj(owner_cls)
    ctx.add_pin(cls_ref)
    ctx.add_val(DeletePlanCheck(cls_ref, op.attr, op.via_object_delattr, op.offset, op.valid_offset))


def _an_load_getset(ctx: AnalyzeCtx, op: LoadGetSet) -> None:
    owner_cls = _find_owner_cls(op.args[0] if op.args else None, ctx.guarded_types)
    matched_cls: type | None = None
    gs_cands: list[type] = ([owner_cls] if owner_cls is not None else []) + list(ctx.pins_types)
    for gs_cls in gs_cands:
        pg = _rt.plan_getset_attr(gs_cls, sys.intern(op.attr))
        if pg is not None and pg[1] == op.getter_addr and pg[2] == op.closure_addr:
            matched_cls = gs_cls
            break

    if matched_cls is None:
        raise UncacheableError('load_getset_unknown_cls', op.attr)
    cls_ref = ctx.register_obj(matched_cls)
    ctx.add_pin(cls_ref)
    ctx.add_val(GetSetCheck(cls_ref, op.attr))
    ctx.addr_map.setdefault(op.getter_addr, GetSetSlot(cls_ref, op.attr, 'getter'))
    if op.closure_addr:
        ctx.addr_map.setdefault(op.closure_addr, GetSetSlot(cls_ref, op.attr, 'closure'))


def _an_guard_cell(ctx: AnalyzeCtx, op: GuardCell) -> None:
    cell_ref = ctx.register_obj(op.cell, extra_offsets=(_OBJ.cell_ref_offset,))
    obj_ref = ctx.register_obj(op.obj)
    ctx.add_pin(cell_ref)
    ctx.add_pin(obj_ref)
    ctx.add_val(CellValueCheck(cell_ref, obj_ref))
    ctx.validate_const_or_dynamic_slot(op.obj, obj_ref, 'unvalidatable_const_cell')


def _an_guard_global(ctx: AnalyzeCtx, op: GuardGlobal) -> None:
    gref = ctx.register_obj(op.globals)
    bref = ctx.register_obj(op.builtins)
    nref = ctx.register_obj(op.global_name)
    oref = ctx.register_obj(op.obj)
    ctx.add_pin(oref)
    ctx.add_pin(nref)
    ctx.add_val(GlobalValueCheck(gref, bref, op.global_name, oref))
    ctx.validate_const_or_dynamic_slot(op.obj, oref, 'unvalidatable_const_global')


def _an_read_global(ctx: AnalyzeCtx, op: ReadGlobal) -> None:
    ctx.register_obj(op.globals)
    ctx.register_obj(op.builtins)
    ctx.add_pin(ctx.register_obj(op.global_name))


def _an_guard_function(ctx: AnalyzeCtx, op: GuardFunction) -> None:
    ent = entry_layout()
    fref = ctx.register_obj(op.func, extra_offsets=(
        _OBJ.function_version_offset,
        _OBJ.function_code_offset,
        _OBJ.function_defaults_offset,
        _OBJ.function_kwdefaults_offset,
        ent.function_vectorcall_offset,
    ))
    cref = ctx.register_obj(op.code, extra_offsets=(
        _OBJ.code_monitoring_offset,
        _OBJ.code_instrumentation_version_offset,
    ))
    ctx.add_pin(fref)
    ctx.add_pin(cref)
    dref: ObjRef | None = None
    if op.defaults is not None:
        dref = ctx.register_obj(op.defaults)
        ctx.add_pin(dref)

    kwref: ObjRef | None = None
    if op.kwdefaults is not None:
        kwref = ctx.register_obj(op.kwdefaults)
        ctx.add_pin(kwref)

    ctx.add_val(FuncCheck(
        func=fref,
        expected_digest=code_digest(op.code),
        has_defaults=op.defaults is not None,
        defaults=dref,
        has_kwdefaults=op.kwdefaults is not None,
        kwdefaults=kwref,
        own=op.own,
        require_version=not op.own,
    ))
    if not op.own:
        ctx.op_version_slots.setdefault(id(op), {})[op.version] = FuncVersionSlot(fref)


def _an_make_bound_method(ctx: AnalyzeCtx, op: MakeBoundMethod) -> None:
    ctx.add_pin(ctx.register_obj(op.func))


def _an_alloc_instance(ctx: AnalyzeCtx, op: AllocInstance) -> None:
    cls_ref = ctx.register_obj(op.cls, extra_offsets=(_LL['type_alloc_offset'],))
    ctx.add_pin(cls_ref)
    ctx.add_val(TypeCheck(
        cls_ref,
        require_ctor_alloc=True,
    ))


def _an_unbox_int_index(ctx: AnalyzeCtx, op: UnboxIntIndex) -> None:
    if op.cls is not None:
        cls_ref = ctx.register_obj(op.cls)
        ctx.add_pin(cls_ref)
        ctx.add_val(TypeCheck(cls_ref))


def _an_int_compare_obj(ctx: AnalyzeCtx, op: IntCompareObj) -> None:
    for c in (op.cls_l, op.cls_r):
        if c is not None:
            cls_ref = ctx.register_obj(c)
            ctx.add_pin(cls_ref)
            ctx.add_val(TypeCheck(cls_ref))


def _an_isinstance(ctx: AnalyzeCtx, op: IsInstance | IsInstanceKnown) -> None:
    if op.abc_cached:
        ctx.add_val(RuntimeSetupCheck('abc'))
    for c in op.exact_types:
        cls_ref = ctx.register_obj(c)
        ctx.add_pin(cls_ref)
        ctx.add_val(TypeCheck(cls_ref))


def _an_abc_token(ctx: AnalyzeCtx, op: AbcToken) -> None:
    ctx.add_val(RuntimeSetupCheck('abc'))
    ctx.addr_map.setdefault(op.addr, RuntimeAddrSlot('abc_counter'))


def _an_call_map_ctor(ctx: AnalyzeCtx, _op: CallMapCtor) -> None:
    ctx.add_val(RuntimeSetupCheck('partial'))


def _an_call_known(ctx: AnalyzeCtx, op: CallKnown) -> None:
    cobj = ctx.pins_by_id.get(op.code_addr)
    if type(cobj) is not types.CodeType:
        raise UncacheableError('call_known_unknown_code', f'{op.code_addr:#x}')
    cref = ctx.register_obj(cobj)
    ctx.add_pin(cref)
    ctx.addr_map.setdefault(op.state_addr, CodeStateSlot(cref))
    if op.unboxed_sig:
        info = unpack_unboxed_sig_full(op.unboxed_sig)
        if info.ret_kind == UNBOXED_RET_MULTI and info.multi_kind == UNBOXED_MULTI_RECORD:
            raise UncacheableError('call_known_unboxed_multi_record', f'{op.unboxed_sig:#x}')
        ctx.op_extra_imms.add(op.unboxed_sig)


def _an_call_bound(ctx: AnalyzeCtx, op: CallBound) -> None:
    fn0 = op.args[0].obj if (op.args and isinstance(op.args[0], Const)) else None
    if type(fn0) is not types.FunctionType:
        raise UncacheableError('call_bound_unknown_func')
    cref = ctx.register_obj(fn0.__code__)
    ctx.add_pin(cref)
    ctx.addr_map.setdefault(op.state_addr, CodeStateSlot(cref))
    if op.unboxed_sig:
        info = unpack_unboxed_sig_full(op.unboxed_sig)
        if info.ret_kind == UNBOXED_RET_MULTI and info.multi_kind == UNBOXED_MULTI_RECORD:
            raise UncacheableError('call_bound_unboxed_multi_record', f'{op.unboxed_sig:#x}')
        ctx.op_extra_imms.add(op.unboxed_sig)


def _an_call_getter(ctx: AnalyzeCtx, op: CallGetter) -> None:
    gfn = ctx.pins_by_id.get(op.func_addr)
    if type(gfn) is not types.FunctionType:
        raise UncacheableError('call_getter_unknown_func', f'{op.func_addr:#x}')
    fref = ctx.register_obj(gfn)
    cref = ctx.register_obj(gfn.__code__)
    ctx.add_pin(fref)
    ctx.add_pin(cref)
    ctx.addr_map.setdefault(op.state_addr, CodeStateSlot(cref))
    if op.getattr_addr:
        ga = ctx.pins_by_id.get(op.getattr_addr)
        if ga is None:
            raise UncacheableError('call_getter_unknown_getattr', f'{op.getattr_addr:#x}')
        garef = ctx.register_obj(ga)
        ctx.add_pin(garef)


def _an_make_gen1(ctx: AnalyzeCtx, op: MakeGen1) -> None:
    if type(op.func) is not types.FunctionType:
        raise UncacheableError('make_gen1_unknown_func')
    fref = ctx.register_obj(op.func)
    cref = ctx.register_obj(op.func.__code__)
    ctx.add_pin(fref)
    ctx.add_pin(cref)
    ctx.addr_map.setdefault(op.state_addr, CodeStateSlot(cref))


def _an_call_builtin(ctx: AnalyzeCtx, op: CallBuiltin) -> None:
    bobj = ctx.pins_by_id.get(op.func_addr)
    if bobj is None:
        import builtins as _bi  # noqa: PLC0415
        import weakref as _wr  # noqa: PLC0415

        for bcand in (*dict.copy(_bi.__dict__).values(), _wr.ref, object.__init__, list.sort, list.clear):
            if id(bcand) == op.func_addr:
                bobj = bcand
                break

    if bobj is None:
        raise UncacheableError('call_builtin_unknown_target', f'{op.kind}')
    ctx.add_pin(ctx.register_obj(bobj))


def _an_call_lru_cache(ctx: AnalyzeCtx, op: CallLruCache) -> None:
    wref = ctx.register_obj(op.wrapper)
    ctx.add_pin(wref)
    ctx.add_val(LruCacheCheck(wref))


def _an_call_c(ctx: AnalyzeCtx, op: CallC) -> None:
    if op.target is None:
        return
    callee_obj = (
        op.bound_descr if op.bound_descr is not None else
        (op.args[0].obj if (op.args and isinstance(op.args[0], Const)) else None)
    )
    if callee_obj is None:
        raise UncacheableError('call_c_target_no_const_callee')
    cal_ref = ctx.register_obj(callee_obj)
    ctx.add_pin(cal_ref)
    is_method = op.bound_descr is not None or op.target.self_addr is None
    extracted = extract_c_target(callee_obj, is_method=is_method)
    if extracted is None or extracted[0] != op.target.meth or extracted[1] != op.target.flags:
        raise UncacheableError('call_c_target_extract_mismatch')
    ctx.add_val(CTargetCheck(cal_ref, op.target.flags, is_method, op.target.cls_addr != 0))
    if op.target.meth:
        ctx.addr_map.setdefault(op.target.meth, CTargetSlot(cal_ref, is_method, 'meth'))
    if op.target.self_addr:
        ctx.addr_map.setdefault(op.target.self_addr, CTargetSlot(cal_ref, is_method, 'self'))
    if op.target.cls_addr:
        ctx.addr_map.setdefault(op.target.cls_addr, CTargetSlot(cal_ref, is_method, 'cls'))
    if op.bound_ml:
        ctx.addr_map.setdefault(op.bound_ml, CTargetSlot(cal_ref, True, 'ml'))
    for _, g_types in op.arg_guards:
        for g_cls in g_types:
            if id(g_cls) not in ctx.addr_map:
                ctx.add_pin(ctx.register_obj(g_cls))


def _an_virtual_record_no_ctor(ctx: AnalyzeCtx, op: VirtualRecord) -> None:
    rcls_t = op.type
    if rcls_t is None or not issubclass(type(rcls_t), type):
        raise UncacheableError('virtual_record_unknown_cls')
    cls_ref = ctx.register_obj(rcls_t, extra_offsets=(_LL['type_alloc_offset'],))
    ctx.add_pin(cls_ref)
    ctx.add_val(TypeCheck(cls_ref, require_ctor_alloc=True))
    for st_off, st_kind, st_attr in op.alloc_stores:
        if st_kind in ('obj', 'inline_obj'):
            is_slot = st_kind == 'obj'
            want_plan_kind = 'slot' if is_slot else 'values'
            cands_vr = ([st_attr] if st_attr else []) + _cls_candidate_attrs(rcls_t, ctx.graph_candidate_names)
            matched_vr = ''
            matched_vr_via = False
            for cand in cands_vr:
                icand = sys.intern(cand)
                ps_c = _rt.plan_store_attr(rcls_t, icand)
                if ps_c is not None and ps_c[2] == st_off and ps_c[0] == want_plan_kind:
                    matched_vr, matched_vr_via = cand, False
                    break
                ps_c = _rt.plan_field_store(rcls_t, icand, True)
                if ps_c is not None and ps_c[2] == st_off and ps_c[0] == want_plan_kind:
                    matched_vr, matched_vr_via = cand, True
                    break

            if not matched_vr:
                raise UncacheableError('virtual_record_slot_mismatch', f'{rcls_t}.{st_attr!r} +{st_off}')
            ctx.add_val(StorePlanCheck(cls_ref, matched_vr, matched_vr_via, is_slot, st_off))
        else:
            if not st_attr:
                raise UncacheableError('virtual_record_member_no_attr', f'{rcls_t} +{st_off} {st_kind}')
            iattr = sys.intern(st_attr)
            pms_f = _rt.plan_member_store(rcls_t, iattr, False)
            if pms_f is not None and pms_f[1] == st_off and pms_f[2] == st_kind:
                ctx.add_val(StorePlanCheck(cls_ref, st_attr, False, True, st_off, member_kind=st_kind))
            else:
                pms_t = _rt.plan_member_store(rcls_t, iattr, True)
                if pms_t is None or pms_t[1] != st_off or pms_t[2] != st_kind:
                    raise UncacheableError(
                        'virtual_record_member_mismatch', f'{rcls_t}.{st_attr} +{st_off} {st_kind}',
                    )
                ctx.add_val(StorePlanCheck(cls_ref, st_attr, True, True, st_off, member_kind=st_kind))


def _an_record_with_ctor(ctx: AnalyzeCtx, op: CallRecord | VirtualRecord) -> None:
    ctor = check.not_none(op.ctor)
    rcls = ctx.pins_by_id.get(ctor.type_addr)
    if rcls is None or not issubclass(type(rcls), type):
        raise UncacheableError('call_record_unknown_cls', f'{ctor.type_addr:#x}')
    rcls_t = ta.cast(type, rcls)
    cls_ref = ctx.register_obj(rcls_t)
    ctx.add_pin(cls_ref)
    rec_idx = len(ctx.records)
    ctx.records.append(RecordSpec(cls_ref, ctor.kind, ctor.nfields))
    ctx.record_by_op[id(op)] = rec_idx
    ctx.add_val(RecordCtorCheck(
        cls=cls_ref,
        kind=ctor.kind,
        nfields=ctor.nfields,
        has_meta=bool(ctor.meta_addr),
        has_cell=bool(ctor.cell_addr),
        cell_is_setattr=bool(ctor.cell_addr & 1),
    ))
    if ctor.meta_addr:
        meta_ref = ctx.register_obj(type(rcls_t), extra_offsets=(_TYPE['version_offset'],))
        ctx.add_pin(meta_ref)
        ctx.op_version_slots.setdefault(id(op), {})[ctor.meta_version] = RecordFieldSlot(rec_idx, 'meta_version')

    ctx.op_version_slots.setdefault(id(op), {})[ctor.version] = RecordFieldSlot(rec_idx, 'version')
    if ctor.stores_addr:
        ctx.addr_map[ctor.stores_addr] = RecordFieldSlot(rec_idx, 'stores')
    if ctor.cell_addr:
        ctx.addr_map[ctor.cell_addr] = RecordFieldSlot(rec_idx, 'cell')
    if isinstance(op, CallRecord) and op.cell:
        ctx.addr_map[op.cell] = RecordFieldSlot(rec_idx, 'tuple_cell')
    ctx.addr_map.setdefault(ctor.new_fn_addr, RecordFieldSlot(rec_idx, 'new_fn'))
    ctx.addr_map.setdefault(ctor.new_code_addr, RecordFieldSlot(rec_idx, 'new_code'))


def _an_virtual_record(ctx: AnalyzeCtx, op: VirtualRecord) -> None:
    if op.ctor is None:
        _an_virtual_record_no_ctor(ctx, op)
    else:
        _an_record_with_ctor(ctx, op)


def _an_call_vectorcall(ctx: AnalyzeCtx, op: Call) -> None:
    if not op.vectorcall:
        return
    callee_obj = op.args[0].obj if (op.args and isinstance(op.args[0], Const)) else None
    if callee_obj is None:
        raise UncacheableError('call_vectorcall_no_const')
    cal_ref = ctx.register_obj(callee_obj)
    ctx.add_pin(cal_ref)
    ctx.add_val(ImmutableVectorcallCheck(cal_ref))
    ctx.addr_map.setdefault(op.vectorcall, ImmutableVectorcallSlot(cal_ref))


def _an_array_cache_load(ctx: AnalyzeCtx, op: ArrayCacheLoad) -> None:
    for oc in op.owner_classes:
        if oc is not None:
            ctx.add_pin(ctx.register_obj(oc))
    for slot, aidx, field_off, tc_ord in op.specs:
        packed = (slot & 0xFF) | ((tc_ord & 0xFF) << 8) | (field_off << 16)
        ctx.op_extra_imms.add(packed)
        ctx.op_extra_imms.add(wrap64(packed))
        if field_off >= 0:
            oc = op.owner_classes[aidx] if 0 <= aidx < len(op.owner_classes) else None
            _validate_field_read_common(
                ctx,
                op,
                field_off,
                0,
                '',
                '',
                False,
                None,
                oc,
                err_prefix='array_cache_load',
            )


def _an_array_item_op(ctx: AnalyzeCtx, op: ta.Any) -> None:
    if op.cache_slot >= 0 and op.owner_cls is not None:
        ctx.add_pin(ctx.register_obj(op.owner_cls))
        if op.field_off >= 0:
            _validate_field_read_common(
                ctx,
                op,
                op.field_off,
                0,
                '',
                '',
                False,
                None,
                op.owner_cls,
                err_prefix='array_cache_op',
            )


def _an_leaf(ctx: AnalyzeCtx, op: Leaf) -> None:
    for intr in op.instr.opinfo.recipe:
        if isinstance(intr, LeafCallTable):
            base = ctx.helpers[intr.table]
            if isinstance(intr.index, Oparg):
                idx_val = op.instr.oparg
            elif isinstance(intr.index, OpargHi):
                idx_val = op.instr.oparg >> 4
            elif isinstance(intr.index, OpargLo):
                idx_val = op.instr.oparg & 15
            else:
                raise UncacheableError('leaf_call_table_unknown_index', repr(intr.index))
            ctx.addr_map.setdefault(base + idx_val * 8, HelperSlot(intr.table, addend=idx_val * 8))


def build_analyze_op_ruleset() -> RuleSet[AnalyzeCtx, None]:
    rb: RuleBuilder[AnalyzeCtx, None] = RuleBuilder(name='vault_analyze_op', infallible=True)
    rb.dispatch(ConstInt, _an_const_int)
    rb.dispatch(IntMask, _an_int_mask)
    rb.dispatch(IntWideChain, _an_int_wide_chain)
    rb.dispatch(Const, _an_const)
    rb.dispatch(ConstFloat, _an_const_float)
    rb.dispatch(GuardIs, _an_guard_is)
    rb.dispatch(GuardCFunction, _an_guard_cfunction)
    rb.dispatch(GuardType, _an_guard_type)
    rb.dispatch(GuardVersionSet, _an_guard_version_set)
    rb.dispatch(IsTypeVersion, _an_is_type_version)
    rb.dispatch(GuardClassVersion, _an_guard_class_version)
    rb.dispatch(GuardUnshadowed, _an_guard_unshadowed)
    rb.dispatch(GuardNoDict, _an_guard_no_dict)
    rb.dispatch(LoadField, _an_load_field)
    rb.dispatch(GetAttrDefault, _an_getattr_default)
    rb.dispatch(LoadTupleItem, _an_load_tuple_item)
    rb.dispatch(LoadMember, _an_load_member)
    rb.dispatch(StoreMember, _an_store_member)
    rb.dispatch(GuardFieldIs, _an_guard_field_is)
    rb.dispatch(StoreField, _an_store_field)
    rb.dispatch(DeleteField, _an_delete_field)
    rb.dispatch(LoadGetSet, _an_load_getset)
    rb.dispatch(GuardCell, _an_guard_cell)
    rb.dispatch(GuardGlobal, _an_guard_global)
    rb.dispatch(ReadGlobal, _an_read_global)
    rb.dispatch(GuardFunction, _an_guard_function)
    rb.dispatch(MakeBoundMethod, _an_make_bound_method)
    rb.dispatch(AllocInstance, _an_alloc_instance)
    rb.dispatch(UnboxIntIndex, _an_unbox_int_index)
    rb.dispatch(IntCompareObj, _an_int_compare_obj)
    rb.dispatch((IsInstance, IsInstanceKnown), _an_isinstance)
    rb.dispatch(AbcToken, _an_abc_token)
    rb.dispatch(CallMapCtor, _an_call_map_ctor)
    rb.dispatch(CallKnown, _an_call_known)
    rb.dispatch(CallBound, _an_call_bound)
    rb.dispatch(CallGetter, _an_call_getter)
    rb.dispatch(MakeGen1, _an_make_gen1)
    rb.dispatch(CallBuiltin, _an_call_builtin)
    rb.dispatch(CallLruCache, _an_call_lru_cache)
    rb.dispatch(CallC, _an_call_c)
    rb.dispatch(VirtualRecord, _an_virtual_record)
    rb.dispatch(CallRecord, _an_record_with_ctor)
    rb.dispatch((Call, CallEx), _an_call_vectorcall)
    rb.dispatch(ArrayCacheLoad, _an_array_cache_load)
    rb.dispatch(tuple(sorted(ARRAY_ITEM_OPS, key=lambda c: c.__name__)), _an_array_item_op)
    rb.dispatch(Leaf, _an_leaf)
    return rb.build()


default_analyze_op_matcher: ta.Callable[[], CompiledMatcher[AnalyzeCtx, None]] = define_matcher(
    build_analyze_op_ruleset,
    module=__name__,
)
