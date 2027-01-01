"""Shared context (`AnalyzeCtx`) and field/state validation helpers for relocatable vault graph analysis."""
import sys
import types
import typing as ta

from ... import _rt
from ...utils import dataclasses as dc
from ..ir.ops import Const
from ..ir.ops import GuardFieldIs
from ..ir.ops import LoadField
from ..ir.ops import Op
from ..lowering.resumeframes import packed_next_offset
from .artifact import CodeStateSlot
from .artifact import ObjAddrSlot
from .artifact import PatchSlot
from .artifact import RecordSpec
from .flowtypes import strip_dup
from .refs import _CELL_TYPE
from .refs import ObjRef
from .refs import ObjTypeRef
from .refs import RefSymbolizer
from .refs import SymbolizeError
from .refs import TypeAttrRef
from .reloccommon import _CONST_VALUE_TYPES
from .reloccommon import _DYNAMIC_SLOT_REFS
from .reloccommon import _IMMUTABLE_SELF_VALID_REFS
from .reloccommon import _METHOD_FUNC
from .reloccommon import _METHOD_SELF
from .reloccommon import _OBJ
from .reloccommon import UncacheableError
from .reloccommon import _encode_const_value
from .validation import FieldPlanCheck
from .validation import RuntimeSetupCheck
from .validation import ValidationRecord
from .validation import ValueEqualCheck


##
# Context & low-level helpers


@dc.dataclass(slots=True)
class AnalyzeCtx:
    """Mutable state shared across compiled pre-lowering op analysis rules."""

    code: types.CodeType
    sym: RefSymbolizer = dc.field() | dc.field_options(repr_fn='short')
    helpers: ta.Mapping[str, int] = dc.field() | dc.field_options(repr_fn='short')
    addr_map: dict[int, PatchSlot] = dc.field() | dc.field_options(repr_fn='short')
    validations: list[ValidationRecord] = dc.field() | dc.field_options(repr_fn='short')
    seen_validations: set[ValidationRecord] = dc.field() | dc.field_options(repr_fn='short')
    records: list[RecordSpec] = dc.field() | dc.field_options(repr_fn='short')
    record_by_op: dict[int, int] = dc.field() | dc.field_options(repr_fn='short')
    op_version_slots: dict[int, dict[int, PatchSlot]] = dc.field() | dc.field_options(repr_fn='short')
    op_extra_imms: set[int] = dc.field() | dc.field_options(repr_fn='short')
    pin_refs: list[ObjRef] = dc.field() | dc.field_options(repr_fn='short')
    seen_pin_refs: set[ObjRef] = dc.field() | dc.field_options(repr_fn='short')
    obj_by_id: dict[int, object] = dc.field() | dc.field_options(repr_fn='short')
    cls_by_ref: dict[ObjRef, type] = dc.field() | dc.field_options(repr_fn='short')
    pins_by_id: dict[int, object] = dc.field() | dc.field_options(repr_fn='short')
    pins_types: list[type] = dc.field() | dc.field_options(repr_fn='short')
    type_by_version: dict[int, type] = dc.field() | dc.field_options(repr_fn='short')
    graph_candidate_names: list[str] = dc.field() | dc.field_options(repr_fn='short')
    vset_specs: set[tuple[type, str, str, int, str]] = dc.field() | dc.field_options(repr_fn='short')
    vset_slot_specs: set[tuple[type, int]] = dc.field() | dc.field_options(repr_fn='short')
    guarded_types: dict[ta.Any, type] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')

    def add_val(self, v: ValidationRecord) -> None:
        if v not in self.seen_validations:
            self.seen_validations.add(v)
            self.validations.append(v)

    def add_pin(self, ref: ObjRef) -> None:
        if ref not in self.seen_pin_refs:
            self.seen_pin_refs.add(ref)
            self.pin_refs.append(ref)

    def register_obj(
            self,
            obj: object,
            *,
            allow_value: bool = False,
            extra_offsets: ta.Sequence[int] = (),
    ) -> ObjRef:
        try:
            ref = self.sym.symbolize(obj, allow_value=allow_value)
        except SymbolizeError as e:
            raise UncacheableError('unsymbolizable_object', str(e)) from e

        oid = id(obj)
        self.obj_by_id[oid] = obj
        if issubclass(type(obj), type):
            self.cls_by_ref.setdefault(ref, ta.cast(type, obj))
        self.addr_map.setdefault(oid, ObjAddrSlot(ref, addend=0, tag_or=0))
        self.addr_map.setdefault(
            oid | _OBJ.stackref_tag_refcnt,
            ObjAddrSlot(ref, addend=0, tag_or=_OBJ.stackref_tag_refcnt),
        )
        for off in extra_offsets:
            self.addr_map.setdefault(oid + off, ObjAddrSlot(ref, addend=off, tag_or=0))
        return ref

    def register_callee_frames(self, callee: ta.Any) -> None:
        for cf in callee.chain():
            # Admit only the exact offset/flag combination emitted for this frame, still subject to the map audit.
            if cf.push_null or cf.discard_result:
                self.op_extra_imms.add(packed_next_offset(cf))
            fref = self.register_obj(cf.func)
            self.add_pin(fref)
            cf_code = cf.func.__code__
            cref = self.register_obj(cf_code)
            self.add_pin(cref)
            c_state = _rt.code_state_addr(cf_code)
            if c_state:
                self.addr_map.setdefault(c_state, CodeStateSlot(cref))
            for nm in cf_code.co_names:
                self.register_obj(nm)

    def validate_const_or_dynamic_slot(self, obj: object, ref: ObjRef, err_tag: str) -> None:
        if isinstance(ref, _IMMUTABLE_SELF_VALID_REFS):
            return
        if type(type(obj)) is type and type(obj) in _CONST_VALUE_TYPES:
            eval_ref = _encode_const_value(obj, self.sym)
            if eval_ref is None:
                raise UncacheableError(err_tag, type(obj).__name__)
            self.add_val(ValueEqualCheck(ref, eval_ref))
        elif isinstance(ref, (*_DYNAMIC_SLOT_REFS, TypeAttrRef)):
            self.add_val(ValueEqualCheck(ObjTypeRef(ref), self.register_obj(type(obj))))


def _state_code_and_instr(code: types.CodeType, op: Op) -> tuple[types.CodeType, ta.Any] | None:
    """Return `(active_code, active_instr)` matching `op`'s innermost spliced `CalleeFrame` (or outer `code`)."""

    if op.state is None:
        return None
    if op.state.callee is not None:
        return op.state.callee.func.__code__, op.state.callee.instr
    return code, op.state.instr


def _find_owner_cls(
        owner_val: ta.Any,
        guarded_types: ta.Mapping[ta.Any, type],
) -> type | None:
    if owner_val is not None:
        base = strip_dup(owner_val)
        for cand in (owner_val, base):
            if id(cand) in guarded_types:
                return guarded_types[id(cand)]
            tp = getattr(cand, 'type', None)
            if tp is not None and issubclass(type(tp), type):
                return tp
            if isinstance(cand, Const):
                return type(cand.obj)
    return None


def _cls_candidate_attrs(cls: type, graph_names: ta.Sequence[str]) -> list[str]:
    """Collect candidate field names for `cls` (its MRO's `__slots__`, `__init__` names, and `graph_names`)."""

    out: list[str] = []
    seen: set[str] = set()

    def add(s: object) -> None:
        if type(s) is str and s not in seen:
            seen.add(s)
            out.append(s)

    for nm in graph_names:
        add(nm)

    for base in type.__dict__['__mro__'].__get__(cls):
        td = type.__dict__['__dict__'].__get__(base)
        slots = td.get('__slots__')
        if type(slots) is str:
            add(slots)
        elif type(slots) is tuple or type(slots) is list:
            for s in slots:
                add(s)

        for k, v in td.copy().items():
            add(k)
            if type(v) is types.FunctionType:
                for nm in v.__code__.co_names:
                    add(nm)

    return out


def _validate_field_read_common(
        ctx: AnalyzeCtx,
        op: Op,
        offset: int,
        valid_offset: int,
        attr: str,
        cold_attr: str,
        has_default: bool,
        def_ref: ObjRef | None,
        owner_cls: type | None,
        *,
        err_prefix: str,
        require_generic_getattr: bool = False,
) -> None:  # noqa: C901
    attr_name = attr or cold_attr
    is_own_value = False
    sci = _state_code_and_instr(ctx.code, op)
    if not attr_name and sci is not None:
        sc, instr = sci
        if instr.opinfo.name == 'LOAD_ATTR' and (instr.oparg >> 1) < len(sc.co_names):
            cand_name = sc.co_names[instr.oparg >> 1]
            if cand_name == '__dict__':
                is_own_value = True
                from ...bytecode.codeattrs import code_instructions  # noqa: PLC0415

                ins_list = list(code_instructions(sc))
                for idx, di in enumerate(ins_list):
                    if di.offset == instr.offset and idx + 1 < len(ins_list):
                        nxt = ins_list[idx + 1]
                        if nxt.opname == 'LOAD_CONST' and type(nxt.argval) is str:
                            attr_name = nxt.argval
                        break
            else:
                attr_name = cand_name

    if owner_cls is None:
        raise UncacheableError(f'{err_prefix}_no_owner', f'attr={attr_name!r} +{offset}')

    cls_ref = ctx.register_obj(owner_cls)
    ctx.add_pin(cls_ref)

    cands: list[str] = []
    if attr_name:
        cands.append(attr_name)

    for cn in _cls_candidate_attrs(owner_cls, ctx.graph_candidate_names):
        if cn != attr_name:
            cands.append(cn)

    if issubclass(owner_cls, property) and 'fget' not in cands:
        cands.insert(0, 'fget')

    for cname in cands:
        iname = sys.intern(cname)
        if is_own_value:
            po = _rt.plan_own_value(owner_cls, iname)
            if po is not None and po[1] == offset and po[2] == valid_offset:
                ctx.add_val(FieldPlanCheck(cls_ref, cname, 'own_value', offset, valid_offset))
                return

        if valid_offset > 0:
            pi = _rt.plan_instance_attr(owner_cls, iname)
            if pi is not None and pi[1] == offset and pi[2] == valid_offset:
                ctx.add_val(FieldPlanCheck(
                    cls_ref,
                    cname,
                    'instance',
                    offset,
                    valid_offset,
                    has_default=has_default,
                    default=def_ref,
                    require_generic_getattr=require_generic_getattr,
                ))
                return

            po = _rt.plan_own_value(owner_cls, iname)
            if po is not None and po[1] == offset and po[2] == valid_offset:
                ctx.add_val(FieldPlanCheck(cls_ref, cname, 'own_value', offset, valid_offset))
                return
        else:
            ps = _rt.plan_slot_attr(owner_cls, iname)
            if ps is not None and ps[1] == offset:
                ctx.add_val(FieldPlanCheck(
                    cls_ref,
                    cname,
                    'slot',
                    offset,
                    0,
                    require_generic_getattr=require_generic_getattr,
                ))
                return

    raise UncacheableError(f'{err_prefix}_plan_mismatch', f'{owner_cls}.{attr_name!r} +{offset}/{valid_offset}')


def _record_load_field_validation(
        ctx: AnalyzeCtx,
        op: LoadField,
        def_ref: ObjRef | None,
) -> None:
    owner_cls = _find_owner_cls(op.args[0] if op.args else None, ctx.guarded_types)

    if (
            owner_cls is types.MethodType and
            op.valid_offset == 0 and
            op.offset in (_METHOD_FUNC, _METHOD_SELF)
    ):
        ctx.add_val(FieldPlanCheck(
            ctx.register_obj(types.MethodType),
            '__func__' if op.offset == _METHOD_FUNC else '__self__',
            'method_field',
            op.offset,
            0,
        ))
        return

    sci_lf = _state_code_and_instr(ctx.code, op)
    if (
            op.valid_offset == 0 and
            op.offset == _OBJ.cell_ref_offset and
            (
                owner_cls is _CELL_TYPE or
                (owner_cls is None and op.cls is _CELL_TYPE and not op.attr and not op.cold_attr) or
                (sci_lf is not None and sci_lf[1].opinfo.name in ('LOAD_DEREF', 'LOAD_CLASSDEREF'))
            )
    ):
        ctx.add_val(FieldPlanCheck(ctx.register_obj(_CELL_TYPE), 'cell_contents', 'cell_field', op.offset, 0))
        return

    _validate_field_read_common(
        ctx,
        op,
        op.offset,
        op.valid_offset,
        op.attr,
        op.cold_attr,
        op.has_default,
        def_ref,
        owner_cls,
        err_prefix='load_field',
        require_generic_getattr=op.landing is not None,
    )


def _record_guard_field_is_validation(ctx: AnalyzeCtx, op: GuardFieldIs) -> None:
    owner_cls = _find_owner_cls(op.args[0] if op.args else None, ctx.guarded_types)

    if owner_cls is types.MethodType and op.valid_offset == 0 and op.offset in (_METHOD_FUNC, _METHOD_SELF):
        ctx.add_val(FieldPlanCheck(
            ctx.register_obj(types.MethodType),
            '__func__' if op.offset == _METHOD_FUNC else '__self__',
            'method_field',
            op.offset,
            0,
        ))
        return

    sci_gfi = _state_code_and_instr(ctx.code, op)
    if (
            op.valid_offset == 0 and
            op.offset == _OBJ.cell_ref_offset and
            (
                owner_cls is _CELL_TYPE or
                (sci_gfi is not None and sci_gfi[1].opinfo.name in ('LOAD_DEREF', 'LOAD_CLASSDEREF'))
            )
    ):
        ctx.add_val(FieldPlanCheck(ctx.register_obj(_CELL_TYPE), 'cell_contents', 'cell_field', op.offset, 0))
        return

    sga_lay = _rt.sga_origin_layout()
    if (
            sga_lay is not None and
            sga_lay[1] == op.offset and
            sga_lay[2] == op.valid_offset and
            owner_cls is getattr(ta, '_SpecialGenericAlias', None)
    ):
        ctx.add_val(RuntimeSetupCheck('abc'))
        ctx.add_val(FieldPlanCheck(ctx.register_obj(owner_cls), '__origin__', 'sga_origin', op.offset, op.valid_offset))
        return

    _validate_field_read_common(
        ctx,
        op,
        op.offset,
        op.valid_offset,
        '',
        '',
        False,
        None,
        owner_cls,
        err_prefix='guard_field_is',
    )
