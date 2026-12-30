"""
IR-level Link-Time Optimization (LTO) module merger and parallel-codegen partitioner for `paal.tools.c`.

Merges multiple translation-unit `IrModule`s into a single verifiable `IrModule`:
1. Structurally deduplicates and canonicalizes `IrTypeDef`s across translation units.
2. Renames TU-private (`Linkage.INTERNAL`) functions and globals to prevent name collisions.
3. Resolves `EXTERNAL`, `WEAK`, and `COMMON` definitions across TUs following C/ELF linkage rules.
4. Internalizes non-exported / `SymbolVisibility.HIDDEN` symbols into `Linkage.INTERNAL` and relaxes
   `SymAddr.extern` -> `False` for direct PC-relative addressing and cross-TU inlining.
5. Optionally partitions the post-LTO `IrModule` into balanced chunks (`partition_ir_module`) for parallel
   QBE codegen while preserving `SymbolVisibility.HIDDEN` on any cross-chunk private symbols.
"""
import typing as ta

from ....utils import dataclasses as dc
from ..configs import OutputKind
from ..configs import SymbolVisibility
from ..errors import LinkError
from .module import DataItem
from .module import DataSymRef
from .module import DataZero
from .module import IrBlock
from .module import IrFunction
from .module import IrGlobal
from .module import IrModule
from .module import IrParam
from .module import IrTypeDef
from .module import IrTypeField
from .module import Linkage
from .ops import Alloca
from .ops import AtomicCas
from .ops import AtomicFence
from .ops import AtomicLoad
from .ops import AtomicRmw
from .ops import AtomicStore
from .ops import BinOp
from .ops import Blit
from .ops import Branch
from .ops import Call
from .ops import CallArg
from .ops import Cast
from .ops import CmpOp
from .ops import Copy
from .ops import DbgLoc
from .ops import DynAlloca
from .ops import IrInst
from .ops import IrTerm
from .ops import IrValue
from .ops import Jump
from .ops import Load
from .ops import Phi
from .ops import PtrAdd
from .ops import ReadTp
from .ops import Reg
from .ops import Return
from .ops import Store
from .ops import Switch
from .ops import SymAddr
from .ops import UnaryOp
from .ops import Unreachable
from .ops import VaArg
from .ops import VaStart
from .ops import ZeroMem
from .types import AggType
from .types import IrType


##


def _rewrite_type(ty: IrType, td_map: ta.Mapping[str, str]) -> IrType:
    if isinstance(ty, AggType):
        mapped = td_map.get(ty.name)
        if mapped is not None and mapped != ty.name:
            return AggType(mapped, ty.size, ty.align)
    return ty


def _rewrite_reg(r: Reg, td_map: ta.Mapping[str, str]) -> Reg:
    nt = _rewrite_type(r.ty, td_map)
    if nt is r.ty:
        return r
    return Reg(r.name, nt)


def _rewrite_val(
        v: IrValue,
        sym_map: ta.Mapping[str, str],
        td_map: ta.Mapping[str, str],
        relax_extern: ta.AbstractSet[str],
) -> IrValue:
    if isinstance(v, Reg):
        return _rewrite_reg(v, td_map)
    if isinstance(v, SymAddr):
        if not v.extern and v.name in sym_map:
            return SymAddr(sym_map[v.name], extern=False, thread_local=v.thread_local)
        if v.extern and v.name in relax_extern:
            return SymAddr(v.name, extern=False, thread_local=v.thread_local)
        return v
    return v


def _rewrite_inst(
        inst: IrInst,
        sym_map: ta.Mapping[str, str],
        td_map: ta.Mapping[str, str],
        relax_extern: ta.AbstractSet[str],
) -> IrInst:
    def rv(v: IrValue) -> IrValue:
        return _rewrite_val(v, sym_map, td_map, relax_extern)

    def rr(r: Reg) -> Reg:
        return _rewrite_reg(r, td_map)

    if isinstance(inst, (Alloca, AtomicFence, ReadTp, DbgLoc)):
        return inst
    if isinstance(inst, DynAlloca):
        return DynAlloca(inst.result, rv(inst.size), inst.align)
    if isinstance(inst, Load):
        return Load(inst.result, rv(inst.addr), inst.load_ty, inst.volatile)
    if isinstance(inst, Store):
        return Store(rv(inst.addr), rv(inst.value), inst.store_ty, inst.volatile)
    if isinstance(inst, Blit):
        return Blit(rv(inst.dst), rv(inst.src), inst.size)
    if isinstance(inst, ZeroMem):
        return ZeroMem(rv(inst.dst), inst.size)
    if isinstance(inst, BinOp):
        return BinOp(inst.result, inst.op, rv(inst.lhs), rv(inst.rhs))
    if isinstance(inst, UnaryOp):
        return UnaryOp(inst.result, inst.op, rv(inst.operand))
    if isinstance(inst, CmpOp):
        return CmpOp(inst.result, inst.pred, rv(inst.lhs), rv(inst.rhs))
    if isinstance(inst, Cast):
        return Cast(inst.result, rv(inst.src), inst.dst_ty, inst.to_bool)
    if isinstance(inst, PtrAdd):
        return PtrAdd(inst.result, rv(inst.base), rv(inst.offset))
    if isinstance(inst, Copy):
        return Copy(rr(inst.result), rv(inst.src))
    if isinstance(inst, Call):
        nres = None if inst.result is None else rr(inst.result)
        nargs = tuple(CallArg(rv(a.value), _rewrite_type(a.ty, td_map)) for a in inst.args)
        return Call(nres, rv(inst.callee), nargs, _rewrite_type(inst.ret_ty, td_map), inst.vararg_start)
    if isinstance(inst, Phi):
        return Phi(rr(inst.result), tuple((lbl, rv(val)) for lbl, val in inst.incoming))
    if isinstance(inst, VaStart):
        return VaStart(rv(inst.ap))
    if isinstance(inst, VaArg):
        return VaArg(inst.result, rv(inst.ap), inst.arg_ty)
    if isinstance(inst, AtomicLoad):
        return AtomicLoad(inst.result, rv(inst.addr), inst.load_ty, inst.order, inst.volatile)

    if isinstance(inst, AtomicStore):
        return AtomicStore(rv(inst.addr), rv(inst.value), inst.store_ty, inst.order, inst.volatile)
    if isinstance(inst, AtomicRmw):
        return AtomicRmw(inst.result, inst.op, rv(inst.addr), rv(inst.value), inst.val_ty, inst.order)
    if isinstance(inst, AtomicCas):
        return AtomicCas(
            inst.result,
            rv(inst.addr),
            rv(inst.expected_ptr),
            rv(inst.desired),
            inst.val_ty,
            inst.weak,
            inst.succ_order,
            inst.fail_order,
        )
    return inst


def _rewrite_term(
        term: IrTerm,
        sym_map: ta.Mapping[str, str],
        td_map: ta.Mapping[str, str],
        relax_extern: ta.AbstractSet[str],
) -> IrTerm:
    if isinstance(term, (Jump, Unreachable)):
        return term
    if isinstance(term, Branch):
        return Branch(_rewrite_val(term.cond, sym_map, td_map, relax_extern), term.if_true, term.if_false)
    if isinstance(term, Switch):
        return Switch(_rewrite_val(term.value, sym_map, td_map, relax_extern), term.cases, term.default)
    if isinstance(term, Return):
        if term.value is None:
            return term
        return Return(_rewrite_val(term.value, sym_map, td_map, relax_extern))
    return term


def _rewrite_function(
        fn: IrFunction,
        *,
        new_name: str | None = None,
        sym_map: ta.Mapping[str, str] = (),  # type: ignore[assignment]
        td_map: ta.Mapping[str, str] = (),  # type: ignore[assignment]
        relax_extern: ta.AbstractSet[str] = frozenset(),
) -> IrFunction:
    smap = sym_map if isinstance(sym_map, ta.Mapping) else {}
    tmap = td_map if isinstance(td_map, ta.Mapping) else {}
    if not smap and not tmap and not relax_extern and (new_name is None or new_name == fn.name):
        return fn

    nparams = tuple(IrParam(p.name, _rewrite_type(p.ty, tmap)) for p in fn.params)
    nret = _rewrite_type(fn.ret_ty, tmap)
    nblocks = tuple(
        IrBlock(
            blk.label,
            tuple(_rewrite_inst(i, smap, tmap, relax_extern) for i in blk.insts),
            _rewrite_term(blk.term, smap, tmap, relax_extern),
        )
        for blk in fn.blocks
    )
    return dc.replace(
        fn,
        name=new_name if new_name is not None else fn.name,
        ret_ty=nret,
        params=nparams,
        blocks=nblocks,
    )


def _rewrite_data_items(items: tuple[DataItem, ...], sym_map: ta.Mapping[str, str]) -> tuple[DataItem, ...]:
    if not sym_map:
        return items
    changed = False
    out: list[DataItem] = []
    for item in items:
        if isinstance(item, DataSymRef) and item.symbol in sym_map:
            out.append(DataSymRef(sym_map[item.symbol], item.offset))
            changed = True
        else:
            out.append(item)
    return tuple(out) if changed else items


def _global_zero_size(g: IrGlobal) -> int:
    if len(g.items) == 1 and isinstance(g.items[0], DataZero):
        return g.items[0].size
    return 0


def _fn_ref_symbols(fn: IrFunction) -> set[str]:
    refs: set[str] = set()
    for blk in fn.blocks:
        for inst in blk.insts:
            for op in inst.operands():
                if isinstance(op, SymAddr):
                    refs.add(op.name)
        for op in blk.term.operands():
            if isinstance(op, SymAddr):
                refs.add(op.name)
    return refs


def _global_ref_symbols(g: IrGlobal) -> set[str]:
    return {item.symbol for item in g.items if isinstance(item, DataSymRef)}


##


class _TypeDefCanonicalizer:
    """Structurally deduplicates `IrTypeDef`s across translation units in topological dependency order."""

    def __init__(self) -> None:
        super().__init__()

        self._by_key: dict[ta.Any, str] = {}
        self._out: list[IrTypeDef] = []

    @property
    def typedefs(self) -> tuple[IrTypeDef, ...]:
        return tuple(self._out)

    def register_module(self, typedefs: ta.Sequence[IrTypeDef]) -> dict[str, str]:
        by_name = {td.name: td for td in typedefs}
        local_map: dict[str, str] = {}

        def resolve_one(name: str) -> str:
            if name in local_map:
                return local_map[name]
            td = by_name[name]

            def canon_field(f: IrTypeField) -> IrTypeField:
                if isinstance(f.ty, AggType) and f.ty.name in by_name:
                    cname = resolve_one(f.ty.name)
                    return IrTypeField(AggType(cname, f.ty.size, f.ty.align), f.count)
                return f

            cfields = tuple(canon_field(f) for f in td.fields)
            cvariants = tuple(tuple(canon_field(f) for f in v) for v in td.variants)
            key = (td.align, td.size, td.is_union, cfields, cvariants)
            existing = self._by_key.get(key)
            if existing is not None:
                local_map[name] = existing
                return existing

            cname = f'lto_t{len(self._out)}'
            self._by_key[key] = cname
            local_map[name] = cname
            self._out.append(IrTypeDef(
                name=cname,
                align=td.align,
                size=td.size,
                fields=cfields,
                variants=cvariants,
                is_union=td.is_union,
            ))
            return cname

        for td in typedefs:
            resolve_one(td.name)
        return local_map


def _alloc_private_name(tu_idx: int, orig: str, used: set[str]) -> str:
    if orig.startswith('.L'):
        base = f'.Ltu{tu_idx}_{orig[2:]}'
    else:
        base = f'__tu{tu_idx}_{orig}'
    cand = base
    n = 0
    while cand in used:
        n += 1
        cand = f'{base}_{n}'
    used.add(cand)
    return cand


def link_ir_modules(
        modules: ta.Sequence[IrModule],
        *,
        name: str = '<lto>',
        output_kind: OutputKind = OutputKind.EXECUTABLE,
        entry_symbol: str = 'main',
        export_dynamic: bool = False,
        keep_exported: ta.AbstractSet[str] = frozenset(),
        internalize: bool = True,
        internalize_all_non_entry: bool | None = None,
) -> IrModule:
    """
    Merge multiple translation-unit `IrModule`s into one LTO `IrModule`.

    Parameters:
    - `output_kind`: Controls internalization policy (`EXECUTABLE` vs `SHARED_LIB`).
    - `entry_symbol`: Kept external when internalizing an executable (default `'main'`).
    - `export_dynamic`: When `True` for an executable, keeps `SymbolVisibility.DEFAULT` symbols external.
    - `keep_exported`: Additional symbol names that must never be internalized.
    - `internalize`: Master switch for post-merge internalization & `SymAddr.extern` relaxation.
    - `internalize_all_non_entry`: Optional explicit override; when `None`, executables without `export_dynamic`
      internalize every symbol except `entry_symbol`/`keep_exported`, whereas shared libraries internalize only
      `SymbolVisibility.HIDDEN` symbols.
    """

    if not modules:
        raise LinkError('link_ir_modules requires at least one IrModule')

    target = modules[0].target
    for m in modules[1:]:
        if m.target != target:
            raise LinkError(f'incompatible targets in IR LTO: {target.name!r} vs {m.target.name!r}')

    # Reserve all external/referenced names so renamed TU-private symbols never collide with globals.
    reserved: set[str] = set(keep_exported)
    for m in modules:
        reserved.update(m.extern_symbols)
        reserved.update(m.weak_extern_symbols)
        for fn in m.functions:
            if fn.linkage is not Linkage.INTERNAL:
                reserved.add(fn.name)
        for g in m.globals_:
            if g.linkage is not Linkage.INTERNAL:
                reserved.add(g.name)

    td_canon = _TypeDefCanonicalizer()

    internal_fns: list[IrFunction] = []
    internal_globs: list[IrGlobal] = []
    ext_fns: dict[str, IrFunction] = {}
    ext_globs: dict[str, IrGlobal] = {}
    all_externs: set[str] = set()
    all_weak_externs: set[str] = set()

    glob_strength: dict[Linkage, int] = {
        Linkage.COMMON: 1,
        Linkage.WEAK: 2,
        Linkage.EXTERNAL: 3,
    }

    for tu_idx, mod in enumerate(modules):
        td_map = td_canon.register_module(mod.typedefs)
        sym_map: dict[str, str] = {}

        for fn in mod.functions:
            if fn.linkage is Linkage.INTERNAL:
                sym_map[fn.name] = _alloc_private_name(tu_idx, fn.name, reserved)
        for g in mod.globals_:
            if g.linkage is Linkage.INTERNAL:
                sym_map[g.name] = _alloc_private_name(tu_idx, g.name, reserved)

        all_externs.update(mod.extern_symbols)
        all_weak_externs.update(mod.weak_extern_symbols)

        for g in mod.globals_:
            new_items = _rewrite_data_items(g.items, sym_map)
            if g.linkage is Linkage.INTERNAL:
                internal_globs.append(dc.replace(g, name=sym_map[g.name], items=new_items))
                continue

            rewritten_g = dc.replace(g, items=new_items) if new_items is not g.items else g
            prev_g = ext_globs.get(g.name)
            if prev_g is None:
                ext_globs[g.name] = rewritten_g
                continue

            s_prev = glob_strength[prev_g.linkage]
            s_cur = glob_strength[rewritten_g.linkage]
            if s_cur > s_prev:
                ext_globs[g.name] = rewritten_g
            elif s_cur < s_prev:
                pass
            elif prev_g.linkage is Linkage.COMMON:
                max_sz = max(_global_zero_size(prev_g), _global_zero_size(rewritten_g))
                max_al = max(prev_g.align, rewritten_g.align)
                vis = (
                    SymbolVisibility.DEFAULT
                    if (prev_g.visibility is SymbolVisibility.DEFAULT or rewritten_g.visibility is SymbolVisibility.DEFAULT)  # noqa: E501
                    else SymbolVisibility.HIDDEN
                )
                ext_globs[g.name] = dc.replace(prev_g, align=max_al, visibility=vis, items=(DataZero(max_sz),))
            elif prev_g.linkage is Linkage.WEAK:
                pass
            else:
                raise LinkError(f'duplicate external global definition in IR LTO: {g.name!r}')

        for fn in mod.functions:
            if fn.linkage is Linkage.INTERNAL:
                internal_fns.append(_rewrite_function(fn, new_name=sym_map[fn.name], sym_map=sym_map, td_map=td_map))
                continue

            rewritten_fn = _rewrite_function(fn, sym_map=sym_map, td_map=td_map)
            prev_fn = ext_fns.get(fn.name)
            if prev_fn is None:
                ext_fns[fn.name] = rewritten_fn
            elif prev_fn.linkage is Linkage.WEAK and rewritten_fn.linkage is Linkage.EXTERNAL:
                ext_fns[fn.name] = rewritten_fn
            elif prev_fn.linkage is Linkage.EXTERNAL and rewritten_fn.linkage is Linkage.WEAK:
                pass
            elif prev_fn.linkage is Linkage.WEAK and rewritten_fn.linkage is Linkage.WEAK:
                pass
            else:
                raise LinkError(f'duplicate external function definition in IR LTO: {fn.name!r}')

    merged_globs: list[IrGlobal] = [*internal_globs, *ext_globs.values()]
    merged_fns: list[IrFunction] = [*internal_fns, *ext_fns.values()]

    # Apply visibility-based / whole-program internalization and relax SymAddr.extern for direct PC-relative access.
    if internalize:
        full_exec = (
            internalize_all_non_entry
            if internalize_all_non_entry is not None
            else (output_kind is OutputKind.EXECUTABLE and not export_dynamic)
        )
        pinned = set(keep_exported)
        if output_kind is OutputKind.EXECUTABLE:
            pinned.add(entry_symbol)

        def should_internalize(sym_name: str, linkage: Linkage, vis: SymbolVisibility) -> bool:
            if linkage is Linkage.INTERNAL or sym_name in pinned:
                return False
            if full_exec:
                return True
            return vis is SymbolVisibility.HIDDEN

        merged_globs = [
            dc.replace(g, linkage=Linkage.INTERNAL, visibility=SymbolVisibility.HIDDEN)
            if should_internalize(g.name, g.linkage, g.visibility) else g
            for g in merged_globs
        ]
        merged_fns = [
            dc.replace(f, linkage=Linkage.INTERNAL, visibility=SymbolVisibility.HIDDEN)
            if should_internalize(f.name, f.linkage, f.visibility) else f
            for f in merged_fns
        ]

        # Any symbol defined in the merged module that cannot be ELF-interposed may use direct PC-relative addressing.
        direct_syms: set[str] = set()
        for g in merged_globs:
            if g.linkage is Linkage.INTERNAL or output_kind is OutputKind.EXECUTABLE:
                direct_syms.add(g.name)
        for f in merged_fns:
            if f.linkage is Linkage.INTERNAL or output_kind is OutputKind.EXECUTABLE:
                direct_syms.add(f.name)

        if direct_syms:
            merged_fns = [_rewrite_function(f, relax_extern=direct_syms) for f in merged_fns]

    defined_names = {g.name for g in merged_globs} | {f.name for f in merged_fns}
    return IrModule(
        name=name,
        target=target,
        typedefs=td_canon.typedefs,
        globals_=tuple(merged_globs),
        functions=tuple(merged_fns),
        extern_symbols=frozenset(all_externs - defined_names),
        weak_extern_symbols=frozenset(all_weak_externs - defined_names),
    )


def partition_ir_module(mod: IrModule, num_chunks: int) -> tuple[IrModule, ...]:
    """
    Split a post-LTO `IrModule` into up to `num_chunks` instruction-balanced `IrModule` chunks for parallel QBE
    codegen. Any `Linkage.INTERNAL` function or global referenced across chunks is promoted to `Linkage.EXTERNAL`
    with `SymbolVisibility.HIDDEN` so linkers resolve it internally without exporting it in `.dynsym`.
    """

    if num_chunks <= 1 or len(mod.functions) <= 1:
        return (mod,)

    k = min(num_chunks, len(mod.functions))

    # Greedy LPT scheduling by function instruction weight so large functions compile in parallel with smaller ones.
    weighted_fns = sorted(
        enumerate(mod.functions),
        key=lambda item: sum(len(b.insts) + 1 for b in item[1].blocks),
        reverse=True,
    )
    chunk_fns: list[list[IrFunction]] = [[] for _ in range(k)]
    chunk_weights: list[int] = [0] * k
    fn_owner: dict[str, int] = {}

    for _orig_idx, fn in weighted_fns:
        best = min(range(k), key=lambda ci: chunk_weights[ci])
        chunk_fns[best].append(fn)
        chunk_weights[best] += sum(len(b.insts) + 1 for b in fn.blocks)
        fn_owner[fn.name] = best

    # Map which function chunks reference each symbol, and place single-chunk private globals with their sole owner.
    fn_refs_by_chunk: list[set[str]] = [set() for _ in range(k)]
    sym_fn_chunks: dict[str, set[int]] = {}
    for ci, fns in enumerate(chunk_fns):
        for fn in fns:
            refs = _fn_ref_symbols(fn)
            fn_refs_by_chunk[ci].update(refs)
            for s in refs:
                sym_fn_chunks.setdefault(s, set()).add(ci)

    glob_refs: dict[str, set[str]] = {g.name: _global_ref_symbols(g) for g in mod.globals_}
    glob_referenced_by_glob: set[str] = set()
    for rset in glob_refs.values():
        glob_referenced_by_glob.update(rset)

    chunk_globs: list[list[IrGlobal]] = [[] for _ in range(k)]
    glob_owner: dict[str, int] = {}
    for g in mod.globals_:
        fchunks = sym_fn_chunks.get(g.name)
        if (
            g.linkage is Linkage.INTERNAL
            and fchunks is not None
            and len(fchunks) == 1
            and g.name not in glob_referenced_by_glob
            and not glob_refs[g.name]
        ):
            owner = next(iter(fchunks))
        else:
            owner = 0
        chunk_globs[owner].append(g)
        glob_owner[g.name] = owner

    # Identify every symbol referenced from a chunk other than its owner.
    owner_of: dict[str, int] = {**fn_owner, **glob_owner}
    cross_chunk_refs: list[set[str]] = [set() for _ in range(k)]
    cross_syms: set[str] = set()

    for ci in range(k):
        refs = set(fn_refs_by_chunk[ci])
        for g in chunk_globs[ci]:
            refs.update(glob_refs[g.name])
        for sym in refs:
            own = owner_of.get(sym)
            if own is not None and own != ci:
                cross_chunk_refs[ci].add(sym)
                cross_syms.add(sym)

    # Promote cross-chunk INTERNAL symbols to EXTERNAL + HIDDEN (renaming `.L*` local labels to safe global names).
    used_names: set[str] = set(owner_of) | set(mod.extern_symbols) | set(mod.weak_extern_symbols)
    rename_map: dict[str, str] = {}
    for fn in mod.functions:
        if fn.linkage is Linkage.INTERNAL and fn.name in cross_syms and fn.name.startswith('.L'):
            rename_map[fn.name] = _alloc_promoted_name(fn.name, used_names)
    for g in mod.globals_:
        if g.linkage is Linkage.INTERNAL and g.name in cross_syms and g.name.startswith('.L'):
            rename_map[g.name] = _alloc_promoted_name(g.name, used_names)

    out_modules: list[IrModule] = []
    for ci in range(k):
        new_globs: list[IrGlobal] = []
        for g in chunk_globs[ci]:
            nitems = _rewrite_data_items(g.items, rename_map)
            if g.linkage is Linkage.INTERNAL and g.name in cross_syms:
                new_globs.append(dc.replace(
                    g,
                    name=rename_map.get(g.name, g.name),
                    linkage=Linkage.EXTERNAL,
                    visibility=SymbolVisibility.HIDDEN,
                    items=nitems,
                ))
            elif nitems is not g.items:
                new_globs.append(dc.replace(g, items=nitems))
            else:
                new_globs.append(g)

        new_fns: list[IrFunction] = []
        for fn in chunk_fns[ci]:
            rfn = _rewrite_function(fn, new_name=rename_map.get(fn.name), sym_map=rename_map) if rename_map else fn
            if rfn.linkage is Linkage.INTERNAL and fn.name in cross_syms:
                rfn = dc.replace(rfn, linkage=Linkage.EXTERNAL, visibility=SymbolVisibility.HIDDEN)
            new_fns.append(rfn)

        defined_here = {g.name for g in new_globs} | {f.name for f in new_fns}
        mapped_cross = {rename_map.get(s, s) for s in cross_chunk_refs[ci]}
        ext_here = (mod.extern_symbols | mapped_cross) - defined_here
        weak_here = mod.weak_extern_symbols & ext_here

        out_modules.append(IrModule(
            name=f'{mod.name}#part{ci}',
            target=mod.target,
            typedefs=mod.typedefs,
            globals_=tuple(new_globs),
            functions=tuple(new_fns),
            extern_symbols=frozenset(ext_here),
            weak_extern_symbols=frozenset(weak_here),
        ))

    return tuple(out_modules)


def _alloc_promoted_name(orig: str, used: set[str]) -> str:
    base = f'__lto_loc_{orig[2:]}'
    cand = base
    n = 0
    while cand in used:
        n += 1
        cand = f'{base}_{n}'
    used.add(cand)
    return cand
