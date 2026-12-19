"""Declarative compiled dispatch rules for `PatchSlot` materialization (`_resolve_patch_slot`)."""
import ctypes as ct
import struct
import sys
import types
import typing as ta

from ... import _rt
from ...sites.caches import GlobalCacheCells
from ...sites.caches import RecordCtor
from ...utils import dataclasses as dc
from ..lowering.deps import DepSet
from ..matching import CompiledMatcher
from ..matching import RuleBuilder
from ..matching import RuleSet
from ..matching import define_matcher
from .artifact import BodyCellSlot
from .artifact import CodeStateSlot
from .artifact import CStrSlot
from .artifact import CTargetSlot
from .artifact import DeoptTableSlot
from .artifact import DepSetSlot
from .artifact import FloatBitsSlot
from .artifact import FuncVersionSlot
from .artifact import GetSetSlot
from .artifact import HelperSlot
from .artifact import ImmutableVectorcallSlot
from .artifact import KeysVersionSlot
from .artifact import ObjAddrSlot
from .artifact import RawU64Slot
from .artifact import RecordFieldSlot
from .artifact import RuntimeAddrSlot
from .artifact import SiteWordsSlot
from .artifact import SubtypeTableSlot
from .artifact import TypeVersionSlot
from .loader import _FLOAT
from .loader import _OBJ
from .loader import LoadError
from .loader import _resolve_runtime_addr
from .refs import ResolveContext
from .refs import resolve_ref
from .validation import extract_c_target
from .validation import get_unshadowed_keys_version


##


@dc.dataclass(frozen=True, slots=True)
class SlotResolveCtx:
    """Immutable bundle of live Process-2 addresses and tables used to materialize `PatchSlot`s."""

    ctx: ResolveContext = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    helpers: ta.Mapping[str, int] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    site_word_addrs: ta.Sequence[int] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    subtype_table_addrs: ta.Sequence[int] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    body_cells: GlobalCacheCells | None = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    deps: DepSet | None = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    live_records: ta.Sequence[tuple[RecordCtor, GlobalCacheCells | None]] = (
        dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    )
    extra_pins: list[object] = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    deopt_table_addr: int = 0


##


def _s_raw_u64(_sctx: SlotResolveCtx, slot: RawU64Slot) -> int:
    return slot.value


def _s_deopt_table(sctx: SlotResolveCtx, _slot: DeoptTableSlot) -> int:
    if not sctx.deopt_table_addr:
        raise LoadError('DeoptTableSlot without materialized deopt_table')
    return sctx.deopt_table_addr


def _s_helper(sctx: SlotResolveCtx, slot: HelperSlot) -> int:
    try:
        addr = sctx.helpers[slot.name]
    except KeyError as e:
        raise LoadError(f'missing helper {slot.name!r}') from e
    return addr + slot.addend


def _s_runtime_addr(_sctx: SlotResolveCtx, slot: RuntimeAddrSlot) -> int:
    return _resolve_runtime_addr(slot)


def _s_obj_addr(sctx: SlotResolveCtx, slot: ObjAddrSlot) -> int:
    obj = resolve_ref(slot.ref, sctx.ctx)
    sctx.extra_pins.append(obj)
    return (id(obj) + slot.addend) | slot.tag_or


def _s_float_bits(sctx: SlotResolveCtx, slot: FloatBitsSlot) -> int:
    fobj = struct.unpack('<d', (slot.bits & 0xFFFF_FFFF_FFFF_FFFF).to_bytes(8, 'little'))[0]
    sctx.extra_pins.append(fobj)
    return id(fobj) + _FLOAT['fval_offset']


def _s_cstr(_sctx: SlotResolveCtx, slot: CStrSlot) -> int:
    from ...llpy.compiler import _pin_cstr  # noqa: PLC0415

    return _pin_cstr(slot.text)


def _s_code_state(sctx: SlotResolveCtx, slot: CodeStateSlot) -> int:
    cobj = resolve_ref(slot.code_ref, sctx.ctx)
    if type(cobj) is not types.CodeType:
        raise LoadError(f'CodeStateSlot target is not CodeType: {type(cobj)}')
    sctx.extra_pins.append(cobj)
    addr = _rt.code_state_addr(cobj)
    if not addr:
        raise LoadError(f'code_state_addr returned 0 for {cobj.co_qualname}')
    return addr


def _s_type_version(sctx: SlotResolveCtx, slot: TypeVersionSlot) -> int:
    cls = resolve_ref(slot.cls_ref, sctx.ctx)
    if not issubclass(type(cls), type):
        raise LoadError(f'TypeVersionSlot target is not type: {type(cls)}')
    sctx.extra_pins.append(cls)
    ver = _rt.type_version(ta.cast(type, cls))
    if not ver:
        raise LoadError(f'type_version is 0 for {cls}')
    return ver


def _s_keys_version(sctx: SlotResolveCtx, slot: KeysVersionSlot) -> int:
    cls = resolve_ref(slot.cls_ref, sctx.ctx)
    if not issubclass(type(cls), type):
        raise LoadError(f'KeysVersionSlot target is not type: {type(cls)}')
    sctx.extra_pins.append(cls)
    got = get_unshadowed_keys_version(ta.cast(type, cls), slot.attr)
    if got is None or not got[0]:
        raise LoadError(f'KeysVersionSlot failed for {cls}.{slot.attr}')
    return got[0]


def _s_func_version(sctx: SlotResolveCtx, slot: FuncVersionSlot) -> int:
    fn = resolve_ref(slot.func_ref, sctx.ctx)
    if type(fn) is not types.FunctionType:
        raise LoadError(f'FuncVersionSlot target is not FunctionType: {type(fn)}')
    sctx.extra_pins.append(fn)
    fver = ct.c_uint32.from_address(id(fn) + _OBJ.function_version_offset).value
    if not fver:
        raise LoadError(f'func_version is 0 for {fn.__qualname__}')
    return fver


def _s_c_target(sctx: SlotResolveCtx, slot: CTargetSlot) -> int:
    obj = resolve_ref(slot.callable_ref, sctx.ctx)
    sctx.extra_pins.append(obj)
    if slot.field == 'ml':
        if slot.is_method:
            if type(obj) is not types.MethodDescriptorType:
                raise LoadError(f'CTargetSlot ml target is not MethodDescriptorType: {type(obj)}')
            val = ct.c_void_p.from_address(id(obj) + _OBJ.method_descr_method_offset).value or 0
        else:
            if type(obj) is not types.BuiltinFunctionType:
                raise LoadError(f'CTargetSlot ml target is not BuiltinFunctionType: {type(obj)}')
            val = ct.c_void_p.from_address(id(obj) + _OBJ.cfunction_ml_offset).value or 0
        if not val:
            raise LoadError('CTargetSlot ml is 0')
        return val

    if slot.field == 'cself':
        if type(obj) is not types.BuiltinFunctionType:
            raise LoadError(f'CTargetSlot cself target is not BuiltinFunctionType: {type(obj)}')
        val = ct.c_void_p.from_address(id(obj) + _OBJ.cfunction_self_offset).value or 0
        if not val:
            raise LoadError('CTargetSlot cself is 0')
        return val

    extracted = extract_c_target(obj, is_method=slot.is_method)
    if extracted is None:
        raise LoadError(f'CTargetSlot extract failed for {type(obj)}')
    meth, _, self_addr, cls_addr = extracted
    if slot.field == 'meth':
        return meth
    if slot.field == 'self':
        if self_addr is None:
            raise LoadError('CTargetSlot self is None')
        return self_addr
    if slot.field == 'cls':
        if not cls_addr:
            raise LoadError('CTargetSlot cls is 0')
        return cls_addr
    raise LoadError(f'unknown CTargetSlot field {slot.field!r}')


def _s_getset(sctx: SlotResolveCtx, slot: GetSetSlot) -> int:
    cls = resolve_ref(slot.cls_ref, sctx.ctx)
    if not issubclass(type(cls), type):
        raise LoadError('GetSetSlot cls is not type')
    pg = _rt.plan_getset_attr(ta.cast(type, cls), sys.intern(slot.attr))
    if pg is None:
        raise LoadError(f'GetSetSlot plan failed for {cls}.{slot.attr}')
    if slot.field == 'getter':
        return pg[1]
    if slot.field == 'closure':
        return pg[2]
    raise LoadError(f'unknown GetSetSlot field {slot.field!r}')


def _s_immutable_vectorcall(sctx: SlotResolveCtx, slot: ImmutableVectorcallSlot) -> int:
    obj = resolve_ref(slot.callable_ref, sctx.ctx)
    sctx.extra_pins.append(obj)
    vc = _rt.immutable_vectorcall(obj)
    if not vc:
        raise LoadError(f'immutable_vectorcall returned 0 for {type(obj)}')
    return vc


def _s_site_words(sctx: SlotResolveCtx, slot: SiteWordsSlot) -> int:
    return sctx.site_word_addrs[slot.alloc_index] + slot.addend


def _s_subtype_table(sctx: SlotResolveCtx, slot: SubtypeTableSlot) -> int:
    return sctx.subtype_table_addrs[slot.table_index]


def _s_body_cell(sctx: SlotResolveCtx, slot: BodyCellSlot) -> int:
    if sctx.body_cells is None:
        raise LoadError('BodyCellSlot without body_cells')
    return sctx.body_cells.addr(slot.cell_index) + slot.addend


def _s_dep_set(sctx: SlotResolveCtx, slot: DepSetSlot) -> int:
    if sctx.deps is None or not sctx.deps.has_deps:
        raise LoadError('DepSetSlot without deps')
    return sctx.deps.addr + slot.addend


_RECORD_CTOR_FIELD_ATTR: ta.Mapping[str, str] = frozendict({
    'stores': 'stores_addr',
    'cell': 'cell_addr',
    'new_fn': 'new_fn_addr',
    'new_code': 'new_code_addr',
    'version': 'version',
    'meta_version': 'meta_version',
})


def _s_record_field(sctx: SlotResolveCtx, slot: RecordFieldSlot) -> int:
    ctor, tcells = sctx.live_records[slot.record_index]
    f = slot.field
    if f == 'tuple_cell':
        if tcells is None:
            raise LoadError('RecordFieldSlot tuple_cell missing')
        return tcells.addr(0)
    attr = _RECORD_CTOR_FIELD_ATTR.get(f)
    if attr is None:
        raise LoadError(f'unknown RecordFieldSlot field {f!r}')
    return ta.cast(int, getattr(ctor, attr))


##


def build_patch_slot_ruleset() -> RuleSet[SlotResolveCtx, int]:
    rb: RuleBuilder[SlotResolveCtx, int] = RuleBuilder(name='resolve_patch_slot', infallible=True)
    rb.dispatch(RawU64Slot, _s_raw_u64)
    rb.dispatch(DeoptTableSlot, _s_deopt_table)
    rb.dispatch(HelperSlot, _s_helper)
    rb.dispatch(RuntimeAddrSlot, _s_runtime_addr)
    rb.dispatch(ObjAddrSlot, _s_obj_addr)
    rb.dispatch(FloatBitsSlot, _s_float_bits)
    rb.dispatch(CStrSlot, _s_cstr)
    rb.dispatch(CodeStateSlot, _s_code_state)
    rb.dispatch(TypeVersionSlot, _s_type_version)
    rb.dispatch(KeysVersionSlot, _s_keys_version)
    rb.dispatch(FuncVersionSlot, _s_func_version)
    rb.dispatch(CTargetSlot, _s_c_target)
    rb.dispatch(GetSetSlot, _s_getset)
    rb.dispatch(ImmutableVectorcallSlot, _s_immutable_vectorcall)
    rb.dispatch(SiteWordsSlot, _s_site_words)
    rb.dispatch(SubtypeTableSlot, _s_subtype_table)
    rb.dispatch(BodyCellSlot, _s_body_cell)
    rb.dispatch(DepSetSlot, _s_dep_set)
    rb.dispatch(RecordFieldSlot, _s_record_field)
    return rb.build()


default_patch_slot_matcher: ta.Callable[[], CompiledMatcher[SlotResolveCtx, int]] = define_matcher(
    build_patch_slot_ruleset,
    module=__name__,
)
