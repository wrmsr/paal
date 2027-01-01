"""Graph seeding and top-level pre-lowering analysis orchestrator (`analyze_graph`) for relocatable vault compiles."""
import functools
import sys
import types
import typing as ta

from ... import _rt
from ..ir.graphs import Block as HirBlock
from ..ir.graphs import ForIter
from ..ir.graphs import Graph
from ..ir.graphs import Leave
from ..ir.ops import ArrayCacheLoad
from ..ir.ops import CallBound
from ..ir.ops import CallGetter
from ..ir.ops import CallKnown
from ..ir.ops import Const
from ..ir.ops import GuardCFunction
from ..ir.ops import GuardFunction
from ..ir.ops import GuardGlobal
from ..ir.ops import GuardIs
from ..ir.ops import GuardType
from ..ir.ops import GuardVersionSet
from ..ir.ops import IsTypeVersion
from ..ir.ops import MakeBoundMethod
from ..ir.ops import MakeGen1
from ..ir.ops import ReadGlobal
from ..ir.optraits import is_array_item_op
from ..matching import CompiledMatcher
from .analyzecommon import AnalyzeCtx
from .analyzerules import default_analyze_op_matcher
from .flowtypes import FlowTypeCtx
from .flowtypes import compute_flow_types
from .flowtypes import default_flow_type_matcher
from .keys import code_digest
from .refs import ObjRef
from .refs import RefSymbolizer
from .refs import SymbolizeError
from .refs import TypeAttrRef
from .reloccommon import _CONST_VALUE_TYPES
from .reloccommon import _OBJ
from .reloccommon import UncacheableError
from .reloccommon import _Analysis
from .reloccommon import _build_runtime_addr_map
from .reloccommon import _encode_const_value
from .validation import ClassAttrCheck
from .validation import DeletePlanCheck
from .validation import FieldPlanCheck
from .validation import InlineKeysPreseed
from .validation import StorePlanCheck
from .validation import UnshadowedCheck
from .validation import ValidationRecord


##
# Graph seeding & top-level orchestrator


def _seed_reloc_pins_and_hints(
        order: list[HirBlock],
        graph: Graph,
        site_keep: ta.Sequence[object],
        sym: RefSymbolizer,
) -> tuple[dict[int, object], list[type]]:
    """Collect pinned objects/types from `graph.pins`, `site_keep`, and ops, and seed function/global hints."""

    pins_by_id: dict[int, object] = {}
    pins_types: list[type] = []
    for p in (*graph.pins, *site_keep):
        pins_by_id[id(p)] = p
        if issubclass(type(p), type) and p not in pins_types:
            pins_types.append(ta.cast(type, p))

    for _, a_cls, _, a_exp, _, a_extra, _ in graph.class_assumptions:
        pins_by_id.setdefault(id(a_cls), a_cls)
        if a_cls not in pins_types:
            pins_types.append(a_cls)
        if a_extra is not None:
            pins_by_id.setdefault(id(a_extra), a_extra)
            if issubclass(type(a_extra), type) and a_extra not in pins_types:
                pins_types.append(ta.cast(type, a_extra))
        if type(a_exp) is types.FunctionType:
            pins_by_id.setdefault(id(a_exp), a_exp)

    for blk in order:
        for op in blk.ops:
            if isinstance(op, Const):
                pins_by_id.setdefault(id(op.obj), op.obj)
                if issubclass(type(op.obj), type) and op.obj not in pins_types:
                    pins_types.append(op.obj)
            elif isinstance(op, (GuardType, IsTypeVersion)):
                pins_by_id.setdefault(id(op.cls), op.cls)
                if op.cls not in pins_types:
                    pins_types.append(op.cls)
            elif isinstance(op, GuardVersionSet):
                pins_by_id.setdefault(id(op.base), op.base)
                if op.base not in pins_types:
                    pins_types.append(op.base)
                if op.method_func is not None:
                    pins_by_id.setdefault(id(op.method_func), op.method_func)
            elif isinstance(op, GuardIs):
                pins_by_id.setdefault(id(op.obj), op.obj)
                if issubclass(type(op.obj), type) and op.obj not in pins_types:
                    pins_types.append(op.obj)
            elif isinstance(op, GuardCFunction) and op.func is not None:
                pins_by_id.setdefault(id(op.func), op.func)
            elif isinstance(op, ArrayCacheLoad):
                for oc in op.owner_classes:
                    if oc is not None:
                        pins_by_id.setdefault(id(oc), oc)
                        if oc not in pins_types:
                            pins_types.append(oc)
            elif is_array_item_op(op) and op.owner_cls is not None:
                pins_by_id.setdefault(id(op.owner_cls), op.owner_cls)
                if op.owner_cls not in pins_types:
                    pins_types.append(op.owner_cls)

    for blk in order:
        for op in blk.ops:
            if isinstance(op, GuardFunction):
                sym.hint_function(op.func)
            elif isinstance(op, GuardVersionSet) and type(op.method_func) is types.FunctionType:
                sym.hint_function(op.method_func)
            elif isinstance(op, MakeBoundMethod):
                sym.hint_function(op.func)
            elif isinstance(op, MakeGen1) and type(op.func) is types.FunctionType:
                sym.hint_function(op.func)
            elif isinstance(op, (CallKnown, CallBound)) and op.args and isinstance(op.args[0], Const):
                fn0 = op.args[0].obj
                if type(fn0) is types.FunctionType:
                    sym.hint_function(fn0)
            elif isinstance(op, CallGetter):
                gfn = pins_by_id.get(op.func_addr)
                if type(gfn) is types.FunctionType:
                    sym.hint_function(gfn)
                if op.getattr_addr:
                    ga = pins_by_id.get(op.getattr_addr)
                    if type(ga) is types.FunctionType:
                        sym.hint_function(ga)

            if op.state is not None and op.state.callee is not None:
                for cf in op.state.callee.chain():
                    if type(cf.func) is types.FunctionType:
                        sym.hint_function(cf.func)

        if isinstance(blk.term, (Leave, ForIter)) and blk.term.state.callee is not None:
            for cf in blk.term.state.callee.chain():
                if type(cf.func) is types.FunctionType:
                    sym.hint_function(cf.func)

    for blk in order:
        for op in blk.ops:
            if isinstance(op, GuardGlobal):
                sym.hint_global_lookup(op.globals, op.builtins, op.global_name, op.obj)
            elif isinstance(op, ReadGlobal):
                sym.hint_dict(op.globals)
                sym.hint_dict(op.builtins)

    return pins_by_id, pins_types


def _seed_class_and_global_hints(
        pins_types: ta.Sequence[type],
        own_globals: dict[str, ta.Any] | None,
        site_keep: ta.Sequence[object],
        sym: RefSymbolizer,
) -> None:
    for tcls in pins_types:
        try:
            cls_ref = sym.symbolize(tcls)
        except SymbolizeError:
            continue

        td = type.__dict__['__dict__'].__get__(tcls)
        for aname, aval in td.copy().items():
            if type(aname) is not str:
                continue
            sym.add_fallback_hint(aval, TypeAttrRef(cls_ref, aname))
            if type(aval) is types.FunctionType:
                sym.hint_function(aval)
            elif type(aval) is classmethod:
                inner = classmethod.__dict__['__func__'].__get__(aval)
                if type(inner) is types.FunctionType:
                    sym.hint_function(inner)
            elif type(aval) is staticmethod:
                inner = staticmethod.__dict__['__func__'].__get__(aval)
                if type(inner) is types.FunctionType:
                    sym.hint_function(inner)
            elif type(aval) is property or issubclass(type(aval), property):
                fg = property.fget.__get__(aval)  # type: ignore[union-attr]
                fs = property.fset.__get__(aval)  # type: ignore[union-attr]
                # Generated accessors (e.g. Con.sym) can live in a module that doesn't bind the owner class.
                # Retain the verified path through the pinned class when the function has no canonical name.
                if type(fg) is types.FunctionType:
                    sym.add_fallback_hint(fg, TypeAttrRef(cls_ref, aname, unwrap='fget'))
                    sym.hint_function(fg)
                if type(fs) is types.FunctionType:
                    sym.add_fallback_hint(fs, TypeAttrRef(cls_ref, aname, unwrap='fset'))
                    sym.hint_function(fs)
            elif type(aval) is functools.cached_property or issubclass(type(aval), functools.cached_property):
                od = object.__getattribute__(aval, '__dict__')
                if type(od) is dict and type(od.get('func')) is types.FunctionType:
                    sym.hint_function(od['func'])

    if own_globals is not None:
        for val in dict.copy(own_globals).values():
            if type(val) is types.FunctionType:
                sym.hint_function(val)

    for kept in site_keep:
        if type(kept) is types.CodeType and id(kept) not in sym._hints:  # noqa: SLF001
            for mod in list(sys.modules.values()):
                if type(mod) is not types.ModuleType or type(mod.__dict__) is not dict:
                    continue
                if getattr(mod, '__file__', None) == kept.co_filename:
                    for val in dict.copy(mod.__dict__).values():
                        if type(val) is types.FunctionType and val.__code__ is kept:
                            sym.hint_function(val)
                            break
                        if issubclass(type(val), type):
                            for mv in type.__dict__['__dict__'].__get__(val).copy().values():
                                if type(mv) is types.FunctionType and mv.__code__ is kept:
                                    sym.hint_function(mv)
                                    break
                                if (
                                        type(mv) is functools.cached_property or
                                        issubclass(type(mv), functools.cached_property)
                                ):
                                    od = object.__getattribute__(mv, '__dict__')
                                    cp_fn = od.get('func') if type(od) is dict else None
                                    if type(cp_fn) is types.FunctionType and cp_fn.__code__ is kept:
                                        sym.hint_function(cp_fn)
                                        break
                    break


def _collect_candidate_names_and_vsets(
        code: types.CodeType,
        graph: Graph,
        order: list[HirBlock],
) -> tuple[list[str], set[tuple[type, str, str, int, str]], set[tuple[type, int]]]:
    graph_candidate_names: list[str] = list(code.co_names)
    seen_cand_names: set[str] = set(graph_candidate_names)
    for p in graph.pins:
        if type(p) is types.CodeType:
            for nm in p.co_names:
                if nm not in seen_cand_names:
                    seen_cand_names.add(nm)
                    graph_candidate_names.append(nm)
        elif type(p) is types.FunctionType:
            for nm in p.__code__.co_names:
                if nm not in seen_cand_names:
                    seen_cand_names.add(nm)
                    graph_candidate_names.append(nm)

    vset_specs: set[tuple[type, str, str, int, str]] = set()
    vset_slot_specs: set[tuple[type, int]] = set()
    for blk in order:
        for op in blk.ops:
            if isinstance(op, GuardVersionSet):
                vset_specs.add((op.base, op.attr, op.kind, op.offset, op.member_kind))
                if op.kind == 'slot':
                    vset_slot_specs.add((op.base, op.offset))
                for ea, ek, eo, emk in op.extra_checks:
                    vset_specs.add((op.base, ea, ek, eo, emk))
                    if ek == 'slot':
                        vset_slot_specs.add((op.base, eo))

    return graph_candidate_names, vset_specs, vset_slot_specs


def _analyze_class_assumptions(ctx: AnalyzeCtx, graph: Graph) -> None:
    """Emit `ClassAttrCheck` validation records for every class-level MRO lookup recorded during lifting."""

    seen: set[tuple[str, int, str, int, bool, int, str]] = set()
    for kind, cls, attr, expected, flag, extra_obj, extra_str in graph.class_assumptions:
        key = (kind, id(cls), attr, id(expected), flag, id(extra_obj), extra_str)
        if key in seen:
            continue
        seen.add(key)

        cls_ref = ctx.register_obj(cls)
        ctx.add_pin(cls_ref)
        extra_ref: ObjRef | None = None
        if extra_obj is not None:
            extra_ref = ctx.register_obj(extra_obj)
            ctx.add_pin(extra_ref)

        if kind in ('object_class', 'plain_dict'):
            ctx.add_val(ClassAttrCheck(kind, cls_ref, attr))
            continue

        if type(type(expected)) is type and type(expected) in _CONST_VALUE_TYPES:
            exp_ref = _encode_const_value(expected, ctx.sym)
            if exp_ref is None:
                raise UncacheableError('unvalidatable_class_attr', f'{kind}:{cls}.{attr}')
            ctx.add_val(ClassAttrCheck(
                kind,
                cls_ref,
                attr,
                expected=exp_ref,
                by_value=True,
                flag=flag,
                extra_ref=extra_ref,
                extra_str=extra_str,
            ))
        else:
            if type(expected) is types.FunctionType:
                ctx.sym.hint_function(expected)
            exp_ref = ctx.register_obj(expected)
            ctx.add_pin(exp_ref)
            ctx.validate_const_or_dynamic_slot(expected, exp_ref, 'unvalidatable_class_attr')
            cdig = code_digest(expected.__code__) if type(expected) is types.FunctionType else b''
            ctx.add_val(ClassAttrCheck(
                kind,
                cls_ref,
                attr,
                expected=exp_ref,
                by_value=False,
                flag=flag,
                extra_ref=extra_ref,
                extra_str=extra_str,
                expected_code_digest=cdig,
            ))


def _prepend_inline_keys_preseeds(
        validations: list[ValidationRecord],
        cls_by_ref: ta.Mapping[ObjRef, type],
) -> list[ValidationRecord]:
    preseeds: list[ValidationRecord] = []
    seen_preseed_cls: set[ObjRef] = set()
    for vrec in validations:
        p_cref: ObjRef | None = None
        if isinstance(vrec, FieldPlanCheck) and vrec.plan_kind in ('instance', 'own_value'):
            p_cref = vrec.cls
        elif isinstance(vrec, StorePlanCheck) and not vrec.slot:
            p_cref = vrec.cls
        elif isinstance(vrec, (DeletePlanCheck, UnshadowedCheck)):
            p_cref = vrec.cls
        elif isinstance(vrec, ClassAttrCheck) and vrec.kind in ('class_value', 'method'):
            p_cref = vrec.cls
        if p_cref is not None and p_cref not in seen_preseed_cls:
            seen_preseed_cls.add(p_cref)
            tcls_p = cls_by_ref.get(p_cref)
            if tcls_p is not None:
                ikeys = _rt.type_inline_keys(tcls_p)
                if ikeys:
                    preseeds.append(InlineKeysPreseed(p_cref, ikeys))
    return preseeds + validations if preseeds else validations


def analyze_graph(
        code: types.CodeType,
        graph: Graph,
        *,
        helpers: ta.Mapping[str, int],
        own_globals: dict[str, ta.Any] | None,
        own_builtins: dict[str, ta.Any] | None,
        watch_dicts: tuple[int, int] | None,
        site_keep: ta.Sequence[object] = (),
        op_matcher: CompiledMatcher[AnalyzeCtx, None] | None = None,
        flow_matcher: CompiledMatcher[FlowTypeCtx, None] | None = None,
) -> _Analysis:
    sym = RefSymbolizer(code, own_globals=own_globals, own_builtins=own_builtins)
    addr_map = _build_runtime_addr_map(helpers)
    order: list[HirBlock] = graph.reachable()

    pins_by_id, pins_types = _seed_reloc_pins_and_hints(order, graph, site_keep, sym)
    type_by_version: dict[int, type] = {}
    for tcls in pins_types:
        v = _rt.type_version(tcls)
        if v:
            type_by_version[v] = tcls

    _seed_class_and_global_hints(pins_types, own_globals, site_keep, sym)
    graph_candidate_names, vset_specs, vset_slot_specs = _collect_candidate_names_and_vsets(code, graph, order)

    ctx = AnalyzeCtx(
        code=code,
        sym=sym,
        helpers=helpers,
        addr_map=addr_map,
        validations=[],
        seen_validations=set(),
        records=[],
        record_by_op={},
        op_version_slots={},
        op_extra_imms=set(),
        pin_refs=[],
        seen_pin_refs=set(),
        obj_by_id={},
        cls_by_ref={},
        pins_by_id=pins_by_id,
        pins_types=pins_types,
        type_by_version=type_by_version,
        graph_candidate_names=graph_candidate_names,
        vset_specs=vset_specs,
        vset_slot_specs=vset_slot_specs,
    )

    watch_dicts_refs: tuple[ObjRef, ObjRef] | None = None
    if watch_dicts is not None:
        if own_globals is None or own_builtins is None or (id(own_globals), id(own_builtins)) != watch_dicts:
            raise UncacheableError('watch_dicts_mismatch', 'watch_dicts do not match compile dicts')
        watch_dicts_refs = (ctx.register_obj(own_globals), ctx.register_obj(own_builtins))

    ctx.register_obj(code, extra_offsets=(
        _OBJ.code_monitoring_offset,
        _OBJ.code_instrumentation_version_offset,
    ))
    for nm in code.co_names:
        ctx.register_obj(nm)

    fm = flow_matcher if flow_matcher is not None else default_flow_type_matcher()
    flow_dispatch = fm.table
    in_types = compute_flow_types(order, pins_by_id, type_by_version, matcher=fm)
    op_dispatch = (op_matcher if op_matcher is not None else default_analyze_op_matcher()).table

    for blk in order:
        guarded_types = dict(in_types.get(blk, {}))
        ctx.guarded_types = guarded_types
        ft_ctx = FlowTypeCtx(cur=guarded_types, pins_by_id=pins_by_id, type_by_version=type_by_version)
        for op in blk.ops:
            ft_fn = flow_dispatch.get(type(op))
            if ft_fn is not None:
                ft_fn(ft_ctx, op)
            elif op.type is not None and issubclass(type(op.type), type):
                guarded_types[id(op)] = op.type

            if op.state is not None and op.state.callee is not None:
                ctx.register_callee_frames(op.state.callee)

            an_fn = op_dispatch.get(type(op))
            if an_fn is not None:
                an_fn(ctx, op)

        if isinstance(blk.term, (Leave, ForIter)) and blk.term.state.callee is not None:
            ctx.register_callee_frames(blk.term.state.callee)

    _analyze_class_assumptions(ctx, graph)
    validations = _prepend_inline_keys_preseeds(ctx.validations, ctx.cls_by_ref)
    return _Analysis(
        sym=sym,
        addr_map=addr_map,
        validations=validations,
        records=ctx.records,
        record_by_op=ctx.record_by_op,
        op_version_slots=ctx.op_version_slots,
        op_extra_imms=ctx.op_extra_imms,
        pin_refs=ctx.pin_refs,
        watch_dicts_refs=watch_dicts_refs,
        obj_by_id=ctx.obj_by_id,
    )
