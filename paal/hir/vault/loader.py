"""
Materialize a `CachedArtifact` into live executable `_rt.CodeMemory` + `HirEngine` metadata.

On load in Process 2:
1. Verify epoch, code digest, and target architecture.
2. Run all `ValidationRecord`s (running required `RuntimeSetupCheck`s first).
3. Allocate fresh per-compile runtime structures (`SiteWords`, `GlobalCacheCells`, `DepSet`, `RecordCtor` stores)
   and verify every watched global / type / function / record constructor still matches.
4. Resolve every `PatchSlot` into its 64-bit Process-2 value and write the `.rodata` `$__pt` table.
5. On `arm64`, patch `.text` relocations against `CodeMemory.addr` using `Arm64Linker`. (On `amd64`, `.text` is
   already 100% PIC — zero instruction patching needed!)
6. Write `[text | pt]` into `_rt.CodeMemory`, mark executable, and return `(CodeMemory, metadata)`.

If ANY step fails, all newly allocated native C resources (`DepSet`, `GlobalCacheCells`) are released immediately
and `LoadError` is raised (fail-closed -> clean cache miss).
"""
import ctypes as ct
import gc
import struct
import sys
import threading
import types
import typing as ta

from ... import _rt
from ...asm.arm64.fields import Arm64RelocationKind
from ...asm.linking import Arm64Linker
from ...asm.relocations import Relocation
from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.layout import object_layout
from ...mir.asan import asan_addrs
from ...sites.caches import GlobalCacheCells
from ...sites.caches import RecordCtor
from ...symbols import SymbolTable
from ...targets import Target
from ...targets import get_native_target
from ...utils import dataclasses as dc
from ..lifting.subtypes import collect_subtype_versions
from ..lifting.subtypes import populate_version_table
from ..lifting.subtypes import versions_fit_mask
from ..lowering import mirlowering as _mirlowering
from ..lowering.deoptvm import DeoptTableBuilder
from ..lowering.deps import DepSet
from ..lowering.entries import CALL_BOUND
from ..lowering.entries import CALL_FOUND
from ..lowering.entries import CALL_KNOWN
from ..lowering.entries import CALL_VEC
from ..lowering.entries import FOR_ITER_STUB
from ..lowering.entries import SEND_STUB
from ..lowering.entries import layout as entry_layout
from ..lowering.entries import stubs as entry_stubs
from ..lowering.sitewords import SiteWords
from ..profiling.store import ProfileStore
from .artifact import BodyCellSlot
from .artifact import BodyCellSpec
from .artifact import CachedArtifact
from .artifact import CodeStateSlot
from .artifact import CStrSlot
from .artifact import CTargetSlot
from .artifact import DeoptTableSlot
from .artifact import DeoptTableSpec
from .artifact import DepFuncSpec
from .artifact import DepGlobalSpec
from .artifact import DepSetSlot
from .artifact import DepTypeSpec
from .artifact import FloatBitsSlot
from .artifact import FuncVersionSlot
from .artifact import GetSetSlot
from .artifact import HelperSlot
from .artifact import ImmutableVectorcallSlot
from .artifact import KeysVersionSlot
from .artifact import ObjAddrSlot
from .artifact import PatchSlot
from .artifact import RawU64Slot
from .artifact import RecordFieldSlot
from .artifact import RuntimeAddrSlot
from .artifact import SiteWordsSlot
from .artifact import SiteWordsSpec
from .artifact import SubtypeTableSlot
from .artifact import SubtypeTableSpec
from .artifact import TypeVersionSlot
from .epoch import current_epoch
from .keys import code_digest
from .refs import ResolveContext
from .refs import ResolveError
from .refs import resolve_ref
from .validation import ValidationError
from .validation import extract_c_target
from .validation import get_unshadowed_keys_version
from .validation import replan_single_record_ctor
from .validation import validate_all


##


_OBJ = object_layout()
_TYPE = _rt.get_type_layout()
_LONG = _rt.get_long_layout()
_FLOAT = _rt.get_float_layout()
_LL = _rt.get_ll_layout()
_WATCHED_WORD = 3 * 8
_WATCH_REFILL = ct.PYFUNCTYPE(None, ct.c_void_p, ct.c_void_p, ct.c_void_p, ct.c_void_p)


class LoadError(Exception):
    """A cached artifact could not be validated or materialized in the live process."""


@dc.dataclass(slots=True)
class LoadedCode:
    """Result of successfully materializing a `CachedArtifact` in Process 2."""

    mem: _rt.CodeMemory
    metadata: dict[str, ta.Any]
    artifact: CachedArtifact


_LIVE_HELPERS_LOCK = threading.Lock()
_LIVE_HELPERS_CACHE: dict[tuple[str, bool, str, bool], SymbolTable] = {}


def _build_live_helpers(
        tgt: Target,
        *,
        direct_entries: bool,
        store: ta.Any = None,
        read_only: bool = False,
) -> SymbolTable:
    store_key = getattr(store, 'epoch_dir', '') if store is not None else ''
    key = (tgt.arch, direct_entries, store_key, bool(read_only))
    cached = _LIVE_HELPERS_CACHE.get(key)
    if cached is not None:
        return cached

    with _LIVE_HELPERS_LOCK:
        cached = _LIVE_HELPERS_CACHE.get(key)
        if cached is not None:
            return cached
        helpers: SymbolTable
        if store is not None:
            from .stubs_cache import CachingSymbolTable  # noqa: PLC0415

            helpers = CachingSymbolTable(_rt.get_helper_addrs(), store=store, target=tgt, read_only=read_only)
        else:
            helpers = SymbolTable(_rt.get_helper_addrs())

        if direct_entries:
            entries = entry_stubs(helpers, tgt)
            helpers[CALL_KNOWN] = entries.known
            helpers[CALL_FOUND] = entries.found
            helpers[CALL_BOUND] = entries.bound
            helpers[CALL_VEC] = entries.vec
            helpers[FOR_ITER_STUB] = entries.for_iter
            helpers[SEND_STUB] = entries.send

        _LIVE_HELPERS_CACHE[key] = helpers
        return helpers


def _resolve_runtime_addr(slot: RuntimeAddrSlot) -> int:  # noqa: PLR0911
    k = slot.kind

    if k == 'deopt_sentinel':
        return DEOPT_SENTINEL | slot.tag_or

    if k == 'oom_message':
        return ct.addressof(_mirlowering._OOM_MESSAGE) | slot.tag_or  # noqa: SLF001

    if k == 'abc_counter':
        addr = _rt.abc_counter_addr()
        if not addr:
            raise LoadError('abc_counter_addr is 0')
        return addr | slot.tag_or

    if k == 'small_int':
        return _OBJ.small_int_addr(slot.arg) | slot.tag_or

    if k == 'bool_false':
        return id(False) | slot.tag_or

    if k == 'bool_true':
        return id(True) | slot.tag_or

    if k == 'none':
        return id(None) | slot.tag_or

    if k.startswith('obj_layout:'):
        fname = k.split(':', 1)[1]
        return int(getattr(object_layout(), fname)) | slot.tag_or

    if k.startswith('entry_layout:'):
        fname = k.split(':', 1)[1]
        return int(getattr(entry_layout(), fname)) | slot.tag_or

    if k.startswith('long_layout:'):
        fname = k.split(':', 1)[1]
        return int(_LONG[fname]) | slot.tag_or

    if k.startswith('float_layout:'):
        fname = k.split(':', 1)[1]
        return int(_FLOAT[fname]) | slot.tag_or

    if k.startswith('ll_layout:'):
        fname = k.split(':', 1)[1]
        return (int(_LL[fname]) + slot.arg) | slot.tag_or

    if k.startswith('mod_const:'):
        _, mod_name, attr_name = k.split(':', 2)
        mod = sys.modules.get(mod_name)
        if mod is None:
            import importlib  # noqa: PLC0415

            mod = importlib.import_module(mod_name)

        val = getattr(mod, attr_name, None)
        if type(val) is not int:
            raise LoadError(f'mod_const {mod_name}.{attr_name} is not int')
        return (val + slot.arg) | slot.tag_or

    if k.startswith('asan:'):
        aname = k.split(':', 1)[1]
        amap = asan_addrs()
        if amap is None or aname not in amap:
            raise LoadError(f'missing asan helper {aname!r}')
        return int(amap[aname]) | slot.tag_or

    raise LoadError(f'unknown RuntimeAddrSlot kind {k!r}')


def patch_arm64_raw(
        text_bytes: bytes,
        *,
        base_addr: int,
        pt_offset: int,
        arm64_relocs: ta.Sequence[ta.Any],
) -> bytes:
    """Apply `Arm64Linker` relocations targeting `'__pt'` at `base_addr + pt_offset`."""

    buf = bytearray(text_bytes)
    linker = Arm64Linker()
    pt_sym_addr = base_addr + pt_offset
    for rspec in arm64_relocs:
        kind = Arm64RelocationKind(rspec.kind)
        reloc = Relocation(offset=rspec.offset, kind=kind, target='__pt', addend=rspec.addend)
        linker.apply(buf, reloc, symbol_addr=pt_sym_addr, field_addr=base_addr + rspec.offset)

    return bytes(buf)


def patch_arm64_text(artifact: CachedArtifact, *, base_addr: int) -> bytes:
    """
    Apply `Arm64Linker` relocations for `artifact` at `base_addr`, returning patched `.text` bytes up to `pt_offset`.
    Works on any host (used both on real arm64 hosts and for cross-arch verification tests on amd64!).
    """

    return patch_arm64_raw(
        artifact.text_bytes,
        base_addr=base_addr,
        pt_offset=artifact.pt_offset,
        arm64_relocs=artifact.arm64_relocs,
    )


def _alloc_runtime_parts(
        *,
        site_word_specs: ta.Sequence[SiteWordsSpec],
        subtype_table_specs: ta.Sequence[SubtypeTableSpec],
        body_cell_specs: ta.Sequence[BodyCellSpec],
        dep_globals: ta.Sequence[DepGlobalSpec],
        dep_types: ta.Sequence[DepTypeSpec],
        dep_funcs: ta.Sequence[DepFuncSpec],
        ctx: ResolveContext,
        helpers: SymbolTable,
        extra_pins: list[object],
) -> tuple[SiteWords, list[int], list[int], GlobalCacheCells | None, DepSet | None]:
    site_words = SiteWords()
    site_word_addrs: list[int] = [site_words.words(sw.count, sw.initial) for sw in site_word_specs]

    subtype_table_addrs: list[int] = []
    gc_collected = False
    for st in subtype_table_specs:
        base = resolve_ref(st.base_ref, ctx)
        if not issubclass(type(base), type):
            raise LoadError('SubtypeTableSpec base is not a type')
        base_t = ta.cast(type, base)
        extra_pins.append(base_t)
        mfunc: ta.Any = None
        if st.method_ref is not None:
            mfunc = resolve_ref(st.method_ref, ctx)
            extra_pins.append(mfunc)

        def _collect_vers(
                _base_t: type = base_t,
                _st: SubtypeTableSpec = st,
                _mfunc: ta.Any = mfunc,
        ) -> tuple[int, ...]:
            vs = collect_subtype_versions(_base_t, _st.attr, _st.kind, _st.offset, _st.member_kind, _mfunc)
            for ea, ek, eo, emk in _st.extra_checks:
                v2 = set(collect_subtype_versions(_base_t, ea, ek, eo, emk))
                vs = tuple(v for v in vs if v in v2)
            return vs

        vers = _collect_vers()
        if vers and not versions_fit_mask(vers, st.mask) and not gc_collected:
            # `@dataclass(slots=True)` replaces the original class with a slotted copy, leaving the unreferenced
            # pre-decorator class in `base.__subclasses__()` (kept alive by its own class->dict cycle) until GC runs.
            # Reap dead subclasses once before rejecting a mask collision.
            gc.collect()
            gc_collected = True
            vers = _collect_vers()
        if not versions_fit_mask(vers, st.mask):
            raise LoadError(f'SubtypeTableSpec {base_t}.{st.attr} ({st.kind}) did not fit mask {st.mask:#x}')
        taddr = site_words.words((st.mask + 1) // 2, 0)
        populate_version_table(taddr, vers, st.mask)
        subtype_table_addrs.append(taddr)

    body_cells: GlobalCacheCells | None = None
    if body_cell_specs:
        _rt.global_watch_available()
        body_cells = GlobalCacheCells(
            range(len(body_cell_specs)),
            alloc=_rt.global_cells_alloc,
            release=_rt.global_cells_release,
        )
        refill = _WATCH_REFILL(helpers['paal_global_watch_refill_in'])
        for idx, bspec in enumerate(body_cell_specs):
            gdict = resolve_ref(bspec.globals_ref, ctx)
            bdict = resolve_ref(bspec.builtins_ref, ctx)
            if type(gdict) is not dict or type(bdict) is not dict:
                raise LoadError(f'body_cell {idx}: non-dict globals/builtins')
            iname = sys.intern(bspec.name)
            extra_pins.extend([gdict, bdict, iname])
            caddr = body_cells.addr(idx)
            refill(id(gdict), id(bdict), id(iname), caddr)
            word = _rt.atomic_read_u64(caddr + _WATCHED_WORD)
            if bspec.is_guard:
                if bspec.expected_ref is None:
                    raise LoadError(f'body_cell {idx}: missing expected_ref')
                exp = resolve_ref(bspec.expected_ref, ctx)
                extra_pins.append(exp)
                if (word & ~3) != id(exp):
                    raise LoadError(f'body_cell {idx}: watched global {bspec.name!r} mismatch')

            elif not word:
                raise LoadError(f'body_cell {idx}: ReadGlobal {bspec.name!r} could not be watched')

    deps: DepSet | None = None
    if dep_globals or dep_types or dep_funcs:
        deps = DepSet()
        try:
            for dg in dep_globals:
                gdict = resolve_ref(dg.globals_ref, ctx)
                bdict = resolve_ref(dg.builtins_ref, ctx)
                exp = resolve_ref(dg.expected_ref, ctx)
                if type(gdict) is not dict or type(bdict) is not dict:
                    raise LoadError(f'dep_global {dg.name!r}: non-dict')
                if not deps.watch_global(gdict, bdict, sys.intern(dg.name), exp):
                    raise LoadError(f'dep_global {dg.name!r} watch failed')

            for dt in dep_types:
                cls = resolve_ref(dt.cls_ref, ctx)
                if not issubclass(type(cls), type):
                    raise LoadError('dep_type: not a type')
                tcls = ta.cast(type, cls)
                ver = _rt.type_version(tcls)
                if not ver or not deps.watch_type(tcls, ver):
                    raise LoadError(f'dep_type {tcls} watch failed')

            for df in dep_funcs:
                fn = resolve_ref(df.func_ref, ctx)
                if type(fn) is not types.FunctionType:
                    raise LoadError('dep_func: not a function')
                fver = 0
                if not df.own:
                    fver = ct.c_uint32.from_address(id(fn) + _OBJ.function_version_offset).value
                    if not fver:
                        raise LoadError(f'dep_func {fn.__qualname__}: version is 0')

                if not deps.watch_func(fn, fn.__code__, fn.__defaults__, fn.__kwdefaults__, fver):
                    raise LoadError(f'dep_func {fn.__qualname__} watch failed')

            if not deps.is_valid():
                raise LoadError('DepSet invalidated during registration')
        except Exception:
            deps.release()
            raise

    return site_words, site_word_addrs, subtype_table_addrs, body_cells, deps


def materialize_artifact(
        artifact: CachedArtifact,
        code: types.CodeType,
        *,
        own_globals: dict[str, ta.Any] | None = None,
        own_builtins: dict[str, ta.Any] | None = None,
        direct_entries: bool = True,
        profile_store: ProfileStore | None = None,
        target: Target | None = None,
        verify_epoch: bool = True,
        expected_digest: bytes | None = None,
        cache_store: ta.Any = None,
        read_only: bool = False,
) -> LoadedCode:  # noqa: C901, PLR0912, PLR0915
    """Validate and materialize `artifact` for `code` into executable `_rt.CodeMemory` + metadata."""

    tgt = target if target is not None else get_native_target()
    if verify_epoch and artifact.epoch != current_epoch():
        raise LoadError(f'epoch mismatch: {artifact.epoch} != {current_epoch()}')
    if artifact.variant.arch != tgt.arch:
        raise LoadError(f'arch mismatch: {artifact.variant.arch} != {tgt.arch}')
    actual_digest = expected_digest if expected_digest is not None else code_digest(code)
    if artifact.code_digest != actual_digest:
        raise LoadError('code digest mismatch')
    if artifact.variant.direct_entries and not direct_entries:
        raise LoadError('artifact requires direct_entries=True')
    live_mode = _rt.entry_mode() or 'eval_frame'
    if artifact.variant.entry_mode != live_mode:
        raise LoadError(f'entry_mode mismatch: {artifact.variant.entry_mode} != {live_mode}')

    ctx = ResolveContext(code, own_globals=own_globals, own_builtins=own_builtins)

    # 1. Validate all OpenJ9-style assumptions BEFORE allocating any native resources!
    try:
        validate_all(artifact.validations, ctx)
    except ValidationError as e:
        raise LoadError(str(e)) from e

    # Track native allocations so any error releases them cleanly.
    deps: DepSet | None = None
    body_cells: GlobalCacheCells | None = None
    fl_deps: DepSet | None = None
    fl_body_cells: GlobalCacheCells | None = None
    fl_site_words: SiteWords | None = None
    ub_deps: DepSet | None = None
    ub_body_cells: GlobalCacheCells | None = None
    ub_site_words: SiteWords | None = None
    record_tuple_cells: list[GlobalCacheCells] = []
    extra_pins: list[object] = []

    try:
        helpers = _build_live_helpers(
            tgt, direct_entries=artifact.variant.direct_entries, store=cache_store, read_only=read_only,
        )

        # 2-4. Allocate fresh `SiteWords`, subtype tables, `body_cells`, and `DepSet` watchers for the normal body.
        site_words, site_word_addrs, subtype_table_addrs, body_cells, deps = _alloc_runtime_parts(
            site_word_specs=artifact.site_words,
            subtype_table_specs=artifact.subtype_tables,
            body_cell_specs=artifact.body_cells,
            dep_globals=artifact.dep_globals,
            dep_types=artifact.dep_types,
            dep_funcs=artifact.dep_funcs,
            ctx=ctx,
            helpers=helpers,
            extra_pins=extra_pins,
        )

        # 5. Replan every `RecordSpec` (fresh `stores` arrays and NamedTuple `GlobalCacheCells`).
        live_records: list[tuple[RecordCtor, GlobalCacheCells | None]] = []
        for rspec in artifact.records:
            cls = resolve_ref(rspec.cls_ref, ctx)
            if not issubclass(type(cls), type):
                raise LoadError('RecordSpec cls is not a type')
            planned = replan_single_record_ctor(ta.cast(type, cls), rspec.nfields, rspec.kind)
            if planned is None:
                raise LoadError(f'replan_single_record_ctor failed for {cls}')
            ctor, keep, tcells = planned
            extra_pins.extend(keep)
            if tcells is not None:
                record_tuple_cells.append(tcells)
            live_records.append((ctor, tcells))

        # 6. Materialize normal deopt mini-VM table (if present) and resolve every `PatchSlot` into its 64-bit word!
        deopt_rw = _materialize_deopt_table(
            artifact.deopt_table,
            ctx=ctx,
            helpers=helpers,
            site_word_addrs=site_word_addrs,
            subtype_table_addrs=subtype_table_addrs,
            body_cells=body_cells,
            deps=deps,
            live_records=live_records,
            extra_pins=extra_pins,
        )
        deopt_table_bytes = deopt_rw.nwords * 8 if deopt_rw is not None else 0
        deopt_addr = deopt_rw.addr if deopt_rw is not None else 0

        n_slots = len(artifact.patch_slots)
        pt_buf = bytearray(8 * n_slots)
        for idx, slot in enumerate(artifact.patch_slots):
            val = _resolve_patch_slot(
                slot,
                ctx=ctx,
                helpers=helpers,
                site_word_addrs=site_word_addrs,
                subtype_table_addrs=subtype_table_addrs,
                body_cells=body_cells,
                deps=deps,
                live_records=live_records,
                extra_pins=extra_pins,
                deopt_table_addr=deopt_addr,
            )
            struct.pack_into('<Q', pt_buf, 8 * idx, val & 0xFFFF_FFFF_FFFF_FFFF)

        # 6b. Optional secondary frameless entry (`fast_frameless_entry`).
        fl_part = artifact.frameless
        fl_pt_buf: bytearray | None = None
        fl_off: int | None = None
        fl_keep: tuple[object, ...] = ()
        normal_total = artifact.pt_offset + len(pt_buf)
        if fl_part is not None:
            fl_site_words, fl_sw_addrs, fl_st_addrs, fl_body_cells, fl_deps = _alloc_runtime_parts(
                site_word_specs=fl_part.site_words,
                subtype_table_specs=fl_part.subtype_tables,
                body_cell_specs=fl_part.body_cells,
                dep_globals=fl_part.dep_globals,
                dep_types=fl_part.dep_types,
                dep_funcs=fl_part.dep_funcs,
                ctx=ctx,
                helpers=helpers,
                extra_pins=extra_pins,
            )
            fl_deopt_rw = _materialize_deopt_table(
                fl_part.deopt_table,
                ctx=ctx,
                helpers=helpers,
                site_word_addrs=fl_sw_addrs,
                subtype_table_addrs=fl_st_addrs,
                body_cells=fl_body_cells,
                deps=fl_deps,
                live_records=live_records,
                extra_pins=extra_pins,
            )
            if fl_deopt_rw is not None:
                deopt_table_bytes += fl_deopt_rw.nwords * 8
            fl_deopt_addr = fl_deopt_rw.addr if fl_deopt_rw is not None else 0

            fl_pt_buf = bytearray(8 * len(fl_part.patch_slots))
            for idx, slot in enumerate(fl_part.patch_slots):
                val = _resolve_patch_slot(
                    slot,
                    ctx=ctx,
                    helpers=helpers,
                    site_word_addrs=fl_sw_addrs,
                    subtype_table_addrs=fl_st_addrs,
                    body_cells=fl_body_cells,
                    deps=fl_deps,
                    live_records=live_records,
                    extra_pins=extra_pins,
                    deopt_table_addr=fl_deopt_addr,
                )
                struct.pack_into('<Q', fl_pt_buf, 8 * idx, val & 0xFFFF_FFFF_FFFF_FFFF)

            fl_off = -(-normal_total // 16) * 16
            fl_total = fl_part.pt_offset + len(fl_pt_buf)
            total_size = fl_off + fl_total
            fl_keep = tuple(x for x in (fl_body_cells, fl_site_words, fl_deps, fl_deopt_rw) if x is not None)
        else:
            total_size = normal_total

        # 6c. Optional tertiary typed unboxed-int frameless entry (`fast_unboxed_target`).
        ub_part = artifact.unboxed
        ub_pt_buf: bytearray | None = None
        ub_off: int | None = None
        ub_keep: tuple[object, ...] = ()
        if ub_part is not None and artifact.unboxed_sig:
            ub_site_words, ub_sw_addrs, ub_st_addrs, ub_body_cells, ub_deps = _alloc_runtime_parts(
                site_word_specs=ub_part.site_words,
                subtype_table_specs=ub_part.subtype_tables,
                body_cell_specs=ub_part.body_cells,
                dep_globals=ub_part.dep_globals,
                dep_types=ub_part.dep_types,
                dep_funcs=ub_part.dep_funcs,
                ctx=ctx,
                helpers=helpers,
                extra_pins=extra_pins,
            )
            ub_deopt_rw = _materialize_deopt_table(
                ub_part.deopt_table,
                ctx=ctx,
                helpers=helpers,
                site_word_addrs=ub_sw_addrs,
                subtype_table_addrs=ub_st_addrs,
                body_cells=ub_body_cells,
                deps=ub_deps,
                live_records=live_records,
                extra_pins=extra_pins,
            )
            if ub_deopt_rw is not None:
                deopt_table_bytes += ub_deopt_rw.nwords * 8
            ub_deopt_addr = ub_deopt_rw.addr if ub_deopt_rw is not None else 0

            ub_pt_buf = bytearray(8 * len(ub_part.patch_slots))
            for idx, slot in enumerate(ub_part.patch_slots):
                val = _resolve_patch_slot(
                    slot,
                    ctx=ctx,
                    helpers=helpers,
                    site_word_addrs=ub_sw_addrs,
                    subtype_table_addrs=ub_st_addrs,
                    body_cells=ub_body_cells,
                    deps=ub_deps,
                    live_records=live_records,
                    extra_pins=extra_pins,
                    deopt_table_addr=ub_deopt_addr,
                )
                struct.pack_into('<Q', ub_pt_buf, 8 * idx, val & 0xFFFF_FFFF_FFFF_FFFF)

            ub_off = -(-total_size // 16) * 16
            ub_total = ub_part.pt_offset + len(ub_pt_buf)
            total_size = ub_off + ub_total
            ub_keep = tuple(x for x in (ub_body_cells, ub_site_words, ub_deps, ub_deopt_rw) if x is not None)

        # 7. Resolve explicit pins (ensuring every object referenced by address stays alive with the code!).
        pins_list: list[object] = []
        for pref in artifact.pin_refs:
            pins_list.append(resolve_ref(pref, ctx))
        pins_list.extend(extra_pins)
        if record_tuple_cells:
            pins_list.extend(record_tuple_cells)

        # 8. Allocate executable `CodeMemory`, patch `arm64` relocs if needed, write image, make executable!
        mem = _rt.CodeMemory(total_size)
        if tgt.arch == 'arm64' and artifact.arm64_relocs:
            text_data = patch_arm64_text(artifact, base_addr=mem.addr)
        else:
            text_data = artifact.text_bytes

        if len(text_data) != artifact.pt_offset:
            raise LoadError(f'text_data size mismatch: {len(text_data)} != {artifact.pt_offset}')
        mem.write(0, text_data + bytes(pt_buf))
        if fl_part is not None and fl_off is not None and fl_pt_buf is not None:
            if tgt.arch == 'arm64' and fl_part.arm64_relocs:
                fl_text = patch_arm64_raw(
                    fl_part.text_bytes,
                    base_addr=mem.addr + fl_off,
                    pt_offset=fl_part.pt_offset,
                    arm64_relocs=fl_part.arm64_relocs,
                )
            else:
                fl_text = fl_part.text_bytes

            if len(fl_text) != fl_part.pt_offset:
                raise LoadError(f'frameless text_data size mismatch: {len(fl_text)} != {fl_part.pt_offset}')
            mem.write(fl_off, fl_text + bytes(fl_pt_buf))
        if ub_part is not None and ub_off is not None and ub_pt_buf is not None:
            if tgt.arch == 'arm64' and ub_part.arm64_relocs:
                ub_text = patch_arm64_raw(
                    ub_part.text_bytes,
                    base_addr=mem.addr + ub_off,
                    pt_offset=ub_part.pt_offset,
                    arm64_relocs=ub_part.arm64_relocs,
                )
            else:
                ub_text = ub_part.text_bytes

            if len(ub_text) != ub_part.pt_offset:
                raise LoadError(f'unboxed text_data size mismatch: {len(ub_text)} != {ub_part.pt_offset}')
            mem.write(ub_off, ub_text + bytes(ub_pt_buf))

        mem.make_executable()

        # Re-check DepSet validity right before publishing so a concurrent mutation during load cannot slip through.
        if deps is not None and not deps.is_valid():
            raise LoadError('DepSet invalidated concurrently during load')
        if fl_deps is not None and not fl_deps.is_valid():
            raise LoadError('frameless DepSet invalidated concurrently during load')
        if ub_deps is not None and not ub_deps.is_valid():
            raise LoadError('unboxed DepSet invalidated concurrently during load')

        # 9. Assemble `HirEngine`-compatible metadata dictionary!
        hm = artifact.hir_meta
        store = profile_store if profile_store is not None else ProfileStore()

        md: dict[str, ta.Any] = {
            'kind': hm.kind,
            'tier': hm.tier,
            'records_into': None,
            'qualname': code.co_qualname,
            'code_bytes': total_size,
            'deopt_table_bytes': deopt_table_bytes,
            'typed': hm.typed,
            'generic': hm.generic,
            'leaves': hm.leaves,
            'sides': hm.sides,
            'has_loop': hm.has_loop,
            'observed': hm.observed,
            'held_back': hm.held_back,
            'settled': hm.settled,
            'use_deps': hm.use_deps,
            'dep_invalidations': 0,
            'retiers': 0,
            'storms': 0,
            'reprofile_sites': (),
            'reprofiles': 0,
            'reprofile_snap': (),
            'reprofile_int_sites': (),
            'reprofile_attr_sites': (),
            'hints': None,
            'profile': store,
            'callee_profiles': {},
            'callee_big_ints': {},
            'callee_despecialized': {},
            'callee_managed_dict': {},
            'site_plans': None,
            'frame_guards': hm.frame_guards,
            'site_leaves': hm.site_leaves,
            'int_binary_sites': hm.int_binary_sites,
            'bitop_int_sites': hm.bitop_int_sites,
            'inline_attr_sites': hm.inline_attr_sites,
            'despecialized': hm.despecialized,
            'spliced_sites': hm.spliced_sites,
            'quiet_sites': hm.quiet_sites,
            'big_int_sites': hm.big_int_sites,
            'managed_dict_sites': hm.managed_dict_sites,
            'reprofilable_sites': hm.reprofilable_sites,
            'body_cells': body_cells,
            'site_words': site_words,
            'deopt_table': deopt_rw,
            'deps': deps,
            'pins': tuple(pins_list),
            'frameless_offset': fl_off,
            'frameless_keepalive': fl_keep,
            'unboxed_offset': ub_off,
            'unboxed_sig': artifact.unboxed_sig if ub_off is not None else 0,
            'unboxed_keepalive': ub_keep,
            'from_disk_cache': True,
        }

        return LoadedCode(mem=mem, metadata=md, artifact=artifact)

    except Exception as e:
        if deps is not None:
            deps.release()
        if fl_deps is not None:
            fl_deps.release()
        if ub_deps is not None:
            ub_deps.release()
        body_cells = None
        fl_body_cells = None
        ub_body_cells = None
        record_tuple_cells.clear()
        if isinstance(e, LoadError):
            raise
        if isinstance(e, (ResolveError, ValidationError)):
            raise LoadError(str(e)) from e
        raise LoadError(f'unexpected load failure: {type(e).__name__}: {e}') from e


def _materialize_deopt_table(
        spec: DeoptTableSpec | None,
        *,
        ctx: ResolveContext,
        helpers: ta.Mapping[str, int],
        site_word_addrs: ta.Sequence[int],
        subtype_table_addrs: ta.Sequence[int],
        body_cells: GlobalCacheCells | None,
        deps: DepSet | None,
        live_records: ta.Sequence[tuple[RecordCtor, GlobalCacheCells | None]],
        extra_pins: list[object],
) -> _rt.RawWords | None:
    if spec is None:
        return None
    const_vals = [
        _resolve_patch_slot(
            cslot,
            ctx=ctx,
            helpers=helpers,
            site_word_addrs=site_word_addrs,
            subtype_table_addrs=subtype_table_addrs,
            body_cells=body_cells,
            deps=deps,
            live_records=live_records,
            extra_pins=extra_pins,
            deopt_table_addr=0,
        )
        for cslot in spec.const_slots
    ]
    return DeoptTableBuilder.materialize_raw_words(
        const_vals,
        spec.n_sites,
        spec.n_locs,
        spec.sites_bytes,
        spec.locs_bytes,
        spec.code_bytes,
    )


def _resolve_patch_slot(
        slot: PatchSlot,
        *,
        ctx: ResolveContext,
        helpers: ta.Mapping[str, int],
        site_word_addrs: ta.Sequence[int],
        subtype_table_addrs: ta.Sequence[int],
        body_cells: GlobalCacheCells | None,
        deps: DepSet | None,
        live_records: ta.Sequence[tuple[RecordCtor, GlobalCacheCells | None]],
        extra_pins: list[object],
        deopt_table_addr: int = 0,
) -> int:  # noqa: C901, PLR0911, PLR0912
    if isinstance(slot, RawU64Slot):
        return slot.value

    if isinstance(slot, DeoptTableSlot):
        if not deopt_table_addr:
            raise LoadError('DeoptTableSlot without materialized deopt_table')
        return deopt_table_addr

    if isinstance(slot, HelperSlot):
        try:
            addr = helpers[slot.name]
        except KeyError as e:
            raise LoadError(f'missing helper {slot.name!r}') from e

        return addr + slot.addend

    if isinstance(slot, RuntimeAddrSlot):
        return _resolve_runtime_addr(slot)

    if isinstance(slot, ObjAddrSlot):
        obj = resolve_ref(slot.ref, ctx)
        extra_pins.append(obj)
        return (id(obj) + slot.addend) | slot.tag_or

    if isinstance(slot, FloatBitsSlot):
        fobj = struct.unpack('<d', (slot.bits & 0xFFFF_FFFF_FFFF_FFFF).to_bytes(8, 'little'))[0]
        extra_pins.append(fobj)
        return id(fobj) + _FLOAT['fval_offset']

    if isinstance(slot, CStrSlot):
        from ...llpy.compiler import _pin_cstr  # noqa: PLC0415

        return _pin_cstr(slot.text)

    if isinstance(slot, CodeStateSlot):
        cobj = resolve_ref(slot.code_ref, ctx)
        if type(cobj) is not types.CodeType:
            raise LoadError(f'CodeStateSlot target is not CodeType: {type(cobj)}')
        extra_pins.append(cobj)
        addr = _rt.code_state_addr(cobj)
        if not addr:
            raise LoadError(f'code_state_addr returned 0 for {cobj.co_qualname}')
        return addr

    if isinstance(slot, TypeVersionSlot):
        cls = resolve_ref(slot.cls_ref, ctx)
        if not issubclass(type(cls), type):
            raise LoadError(f'TypeVersionSlot target is not type: {type(cls)}')
        extra_pins.append(cls)
        ver = _rt.type_version(ta.cast(type, cls))
        if not ver:
            raise LoadError(f'type_version is 0 for {cls}')
        return ver

    if isinstance(slot, KeysVersionSlot):
        cls = resolve_ref(slot.cls_ref, ctx)
        if not issubclass(type(cls), type):
            raise LoadError(f'KeysVersionSlot target is not type: {type(cls)}')
        extra_pins.append(cls)
        got = get_unshadowed_keys_version(ta.cast(type, cls), slot.attr)
        if got is None or not got[0]:
            raise LoadError(f'KeysVersionSlot failed for {cls}.{slot.attr}')
        return got[0]

    if isinstance(slot, FuncVersionSlot):
        fn = resolve_ref(slot.func_ref, ctx)
        if type(fn) is not types.FunctionType:
            raise LoadError(f'FuncVersionSlot target is not FunctionType: {type(fn)}')
        extra_pins.append(fn)
        fver = ct.c_uint32.from_address(id(fn) + _OBJ.function_version_offset).value
        if not fver:
            raise LoadError(f'func_version is 0 for {fn.__qualname__}')
        return fver

    if isinstance(slot, CTargetSlot):
        obj = resolve_ref(slot.callable_ref, ctx)
        extra_pins.append(obj)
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

    if isinstance(slot, GetSetSlot):
        cls = resolve_ref(slot.cls_ref, ctx)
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

    if isinstance(slot, ImmutableVectorcallSlot):
        obj = resolve_ref(slot.callable_ref, ctx)
        extra_pins.append(obj)
        vc = _rt.immutable_vectorcall(obj)
        if not vc:
            raise LoadError(f'immutable_vectorcall returned 0 for {type(obj)}')
        return vc

    if isinstance(slot, SiteWordsSlot):
        return site_word_addrs[slot.alloc_index] + slot.addend

    if isinstance(slot, SubtypeTableSlot):
        return subtype_table_addrs[slot.table_index]

    if isinstance(slot, BodyCellSlot):
        if body_cells is None:
            raise LoadError('BodyCellSlot without body_cells')
        return body_cells.addr(slot.cell_index) + slot.addend

    if isinstance(slot, DepSetSlot):
        if deps is None or not deps.has_deps:
            raise LoadError('DepSetSlot without deps')
        return deps.addr + slot.addend

    if isinstance(slot, RecordFieldSlot):
        ctor, tcells = live_records[slot.record_index]
        f = slot.field
        if f == 'stores':
            return ctor.stores_addr
        if f == 'cell':
            return ctor.cell_addr

        if f == 'tuple_cell':
            if tcells is None:
                raise LoadError('RecordFieldSlot tuple_cell missing')
            return tcells.addr(0)

        if f == 'new_fn':
            return ctor.new_fn_addr
        if f == 'new_code':
            return ctor.new_code_addr
        if f == 'version':
            return ctor.version
        if f == 'meta_version':
            return ctor.meta_version
        raise LoadError(f'unknown RecordFieldSlot field {f!r}')

    raise LoadError(f'unsupported PatchSlot: {type(slot).__name__}')
