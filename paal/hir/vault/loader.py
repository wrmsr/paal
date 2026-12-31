"""
Materialize a `CachedArtifact` into live executable `_rt.CodeMemory` + `HirEngine` metadata.

On load in Process 2:
1. Verify epoch, code digest, and target architecture.
2. Run all `ValidationRecord`s (running required `RuntimeSetupCheck`s first).
3. Allocate fresh per-compile runtime structures (`SiteWords`, `GlobalCacheCells`, `DepSet`, `RecordCtor` stores)
   and verify every watched global / type / function / record constructor still matches.
4. Resolve every `PatchSlot` into its 64-bit Process-2 value and write the `.rodata` `$__pt` table.
5. On `arm64`, patch `.text` relocations against `CodeMemory.addr` using `Arm64Linker`. (On `amd64`, `.text` is
   already 100% PIC - zero instruction patching needed!)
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
from ...clean import EMPTY_DICT
from ...cpy.conventions import DEOPT_SENTINEL
from ...cpy.layout import object_layout
from ...sites.caches import GlobalCacheCells
from ...sites.caches import RecordCtor
from ...symbols import SymbolTable
from ...targets import Target
from ...targets import caps_compatible
from ...targets import format_cpu_caps
from ...targets import get_native_target
from ...utils import dataclasses as dc
from ..lifting.subtypes import collect_subtype_versions
from ..lifting.subtypes import populate_version_table
from ..lifting.subtypes import versions_fit_mask
from ..lowering.deoptformat import materialize_deopt_raw_words
from ..lowering.deps import DepSet
from ..lowering.entrymeta import _STUBS
from ..lowering.entrymeta import CALL_BOUND
from ..lowering.entrymeta import CALL_FOUND
from ..lowering.entrymeta import CALL_KNOWN
from ..lowering.entrymeta import CALL_VEC
from ..lowering.entrymeta import FOR_ITER_STUB
from ..lowering.entrymeta import OOM_MESSAGE
from ..lowering.entrymeta import SEND_STUB
from ..lowering.entrymeta import layout as entry_layout
from ..lowering.sitewords import SiteWords
from ..matching import CompiledMatcher
from ..profiling.store import ProfileStore
from .artifact import BodyCellSpec
from .artifact import CachedArtifact
from .artifact import DeoptTableSpec
from .artifact import DepFuncSpec
from .artifact import DepGlobalSpec
from .artifact import DepTypeSpec
from .artifact import PatchSlot
from .artifact import RuntimeAddrSlot
from .artifact import SiteWordsSpec
from .artifact import SubtypeTableSpec
from .epoch import current_epoch
from .keys import code_digest
from .refs import ResolveContext
from .refs import ResolveError
from .refs import resolve_ref
from .validation import ValidationError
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
    metadata: dict[str, ta.Any] = dc.field() | dc.field_options(repr_fn='short')
    artifact: CachedArtifact = dc.field() | dc.field_options(repr_fn='short')


class LiveHelpersCache:
    """Instance-owned thread-safe cache of live `SymbolTable`s for vault artifact materialization."""

    def __init__(self) -> None:
        super().__init__()

        self._lock = threading.Lock()
        self._cache: dict[tuple[str, int, bool, str, bool], SymbolTable] = {}

    def get(
            self,
            tgt: Target,
            *,
            direct_entries: bool,
            store: ta.Any = None,
            read_only: bool = False,
            worker: ta.Any = None,
    ) -> SymbolTable:
        store_key = (getattr(store, 'cache_key', '') or getattr(store, 'epoch_dir', '')) if store is not None else ''
        key = (tgt.arch, tgt.effective_cpu_caps, direct_entries, store_key, bool(read_only))
        cached = self._cache.get(key)
        if cached is not None:
            return cached

        with self._lock:
            cached = self._cache.get(key)
            if cached is not None:
                return cached
            helpers = _build_live_helpers(
                tgt,
                direct_entries=direct_entries,
                store=store,
                read_only=read_only,
                worker=worker,
            )
            self._cache[key] = helpers
            return helpers

    def clear(self) -> None:
        with self._lock:
            self._cache.clear()


def _build_live_helpers(
        tgt: Target,
        *,
        direct_entries: bool,
        store: ta.Any = None,
        read_only: bool = False,
        worker: ta.Any = None,
) -> SymbolTable:
    helpers: SymbolTable
    if store is not None:
        from .stubs_cache import CachingSymbolTable  # noqa: PLC0415

        helpers = CachingSymbolTable(
            _rt.get_helper_addrs(),
            store=store,
            target=tgt,
            read_only=read_only,
            worker=worker,
        )
    else:
        helpers = SymbolTable(_rt.get_helper_addrs())

    if direct_entries:
        entries = _STUBS[0] if (_STUBS and tgt.arch == get_native_target().arch) else None
        if entries is None and store is not None:
            from .stubs_cache import try_load_cached_entry_stubs  # noqa: PLC0415

            entries = try_load_cached_entry_stubs(store, target=tgt, read_only=read_only)
        if entries is None:
            from ..lowering.entries import stubs as entry_stubs  # noqa: PLC0415

            entries = entry_stubs(helpers, tgt)
        helpers[CALL_KNOWN] = entries.known
        helpers[CALL_FOUND] = entries.found
        helpers[CALL_BOUND] = entries.bound
        helpers[CALL_VEC] = entries.vec
        helpers[FOR_ITER_STUB] = entries.for_iter
        helpers[SEND_STUB] = entries.send

    return helpers


def _resolve_runtime_addr(slot: RuntimeAddrSlot) -> int:  # noqa: PLR0911
    k = slot.kind

    if k == 'deopt_sentinel':
        return DEOPT_SENTINEL | slot.tag_or

    if k == 'oom_message':
        return ct.addressof(OOM_MESSAGE) | slot.tag_or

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
        from ...mir.asan import asan_addrs  # noqa: PLC0415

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

    from ...asm.arch.arm64.lite.fields import Arm64RelocationKind  # noqa: PLC0415
    from ...asm.arch.arm64.lite.linking import apply_arm64_relocation  # noqa: PLC0415

    buf = bytearray(text_bytes)
    pt_sym_addr = base_addr + pt_offset
    for rspec in arm64_relocs:
        kind = Arm64RelocationKind(rspec.kind)
        apply_arm64_relocation(
            buf,
            rspec.offset,
            kind,
            rspec.addend,
            pt_sym_addr,
            base_addr + rspec.offset,
        )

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
    site_word_addrs: list[int] = [
        site_words.words_from(sw.values) if sw.values else site_words.words(sw.count, sw.initial)
        for sw in site_word_specs
    ]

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
            # Reap dead subclasses once before rejecting a full version table.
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
        refill = _WATCH_REFILL(helpers['rt_global_watch_refill_in'])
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
            deps.finalize()
        except Exception:
            deps.release()
            raise

    return site_words, site_word_addrs, subtype_table_addrs, body_cells, deps


@dc.dataclass(frozen=True, slots=True)
class _MaterializedPart:
    """Materialized runtime structures and patch table for one secondary entry (frameless or unboxed)."""

    site_words: SiteWords | None = dc.field() | dc.field_options(repr_fn='short')
    body_cells: GlobalCacheCells | None = dc.field() | dc.field_options(repr_fn='short')
    deps: DepSet | None = dc.field() | dc.field_options(repr_fn='short')
    deopt_rw: _rt.RawWords | None = dc.field() | dc.field_options(repr_fn='short')
    pt_buf: bytearray = dc.field() | dc.field_options(repr_fn='short')
    offset: int
    end_offset: int
    keepalive: tuple[object, ...] = dc.field() | dc.field_options(repr_fn='short')


def _validate_artifact_header(
        artifact: CachedArtifact,
        code: types.CodeType,
        tgt: Target,
        *,
        direct_entries: bool,
        memory_model: str,
        verify_epoch: bool,
        expected_digest: bytes | None,
) -> None:
    if verify_epoch and artifact.epoch != current_epoch():
        raise LoadError(f'epoch mismatch: {artifact.epoch} != {current_epoch()}')
    if artifact.variant.arch != tgt.arch:
        raise LoadError(f'arch mismatch: {artifact.variant.arch} != {tgt.arch}')
    if not caps_compatible(artifact.variant.cpu_caps, tgt.effective_cpu_caps):
        raise LoadError(
            f'cpu_caps unsupported: requires {format_cpu_caps(tgt.arch, artifact.variant.cpu_caps)}, '
            f'host has {format_cpu_caps(tgt.arch, tgt.effective_cpu_caps)}',
        )

    actual_digest = expected_digest if expected_digest is not None else code_digest(code)
    if artifact.code_digest != actual_digest:
        raise LoadError('code digest mismatch')
    if artifact.variant.direct_entries and not direct_entries:
        raise LoadError('artifact requires direct_entries=True')
    if artifact.variant.memory_model != memory_model:
        raise LoadError(
            f'memory_model mismatch: {artifact.variant.memory_model} != {memory_model}',
        )

    live_mode = _rt.entry_mode() or 'eval_frame'
    if artifact.variant.entry_mode != live_mode:
        raise LoadError(f'entry_mode mismatch: {artifact.variant.entry_mode} != {live_mode}')


def _replan_records(
        records: ta.Sequence[ta.Any],
        ctx: ResolveContext,
        extra_pins: list[object],
        record_tuple_cells: list[GlobalCacheCells],
) -> list[tuple[RecordCtor, GlobalCacheCells | None]]:
    live_records: list[tuple[RecordCtor, GlobalCacheCells | None]] = []
    for rspec in records:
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

    return live_records


def _materialize_secondary_part(
        part: ta.Any,
        *,
        prev_total: int,
        ctx: ResolveContext,
        helpers: SymbolTable,
        live_records: ta.Sequence[tuple[RecordCtor, GlobalCacheCells | None]],
        extra_pins: list[object],
        active_deps: list[DepSet],
) -> _MaterializedPart:
    p_site_words, p_sw_addrs, p_st_addrs, p_body_cells, p_deps = _alloc_runtime_parts(
        site_word_specs=part.site_words,
        subtype_table_specs=part.subtype_tables,
        body_cell_specs=part.body_cells,
        dep_globals=part.dep_globals,
        dep_types=part.dep_types,
        dep_funcs=part.dep_funcs,
        ctx=ctx,
        helpers=helpers,
        extra_pins=extra_pins,
    )
    if p_deps is not None:
        active_deps.append(p_deps)

    p_deopt_rw = _materialize_deopt_table(
        part.deopt_table,
        ctx=ctx,
        helpers=helpers,
        site_word_addrs=p_sw_addrs,
        subtype_table_addrs=p_st_addrs,
        body_cells=p_body_cells,
        deps=p_deps,
        live_records=live_records,
        extra_pins=extra_pins,
    )
    p_deopt_addr = p_deopt_rw.addr if p_deopt_rw is not None else 0
    p_pt_buf = _pack_patch_table(
        part.patch_slots,
        ctx=ctx,
        helpers=helpers,
        site_word_addrs=p_sw_addrs,
        subtype_table_addrs=p_st_addrs,
        body_cells=p_body_cells,
        deps=p_deps,
        live_records=live_records,
        extra_pins=extra_pins,
        deopt_table_addr=p_deopt_addr,
    )

    p_off = -(-prev_total // 16) * 16
    p_end = p_off + part.pt_offset + len(p_pt_buf)
    p_sw_keep = p_site_words.detach()
    p_keep = tuple(x for x in (p_body_cells, p_sw_keep, p_deps, p_deopt_rw) if x is not None)
    return _MaterializedPart(
        site_words=None,
        body_cells=p_body_cells,
        deps=p_deps,
        deopt_rw=p_deopt_rw,
        pt_buf=p_pt_buf,
        offset=p_off,
        end_offset=p_end,
        keepalive=p_keep,
    )


def _write_secondary_part_image(
        mem: _rt.CodeMemory,
        part: ta.Any,
        mat: _MaterializedPart,
        *,
        arch: str,
        label: str,
) -> None:
    if arch == 'arm64' and part.arm64_relocs:
        text = patch_arm64_raw(
            part.text_bytes,
            base_addr=mem.addr + mat.offset,
            pt_offset=part.pt_offset,
            arm64_relocs=part.arm64_relocs,
        )
    else:
        text = part.text_bytes

    if len(text) != part.pt_offset:
        raise LoadError(f'{label} text_data size mismatch: {len(text)} != {part.pt_offset}')
    mem.write(mat.offset, text + bytes(mat.pt_buf))


def _build_loaded_metadata(
        artifact: CachedArtifact,
        code: types.CodeType,
        *,
        total_size: int,
        deopt_table_bytes: int,
        profile_store: ProfileStore | None,
        body_cells: GlobalCacheCells | None,
        site_words: _rt.RawWords | tuple[_rt.RawWords, ...] | None,
        deopt_rw: _rt.RawWords | None,
        deps: DepSet | None,
        pins: tuple[object, ...],
        fl_mat: _MaterializedPart | None,
        ub_mat: _MaterializedPart | None,
) -> dict[str, ta.Any]:
    hm = artifact.hir_meta
    store = profile_store if profile_store is not None else ProfileStore()
    return {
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
        'callee_profiles': EMPTY_DICT,
        'callee_big_ints': EMPTY_DICT,
        'callee_despecialized': EMPTY_DICT,
        'callee_managed_dict': EMPTY_DICT,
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
        'pins': pins,
        'frameless_offset': fl_mat.offset if fl_mat is not None else None,
        'frameless_keepalive': fl_mat.keepalive if fl_mat is not None else (),
        'unboxed_offset': ub_mat.offset if ub_mat is not None else None,
        'unboxed_sig': artifact.unboxed_sig if ub_mat is not None else 0,
        'unboxed_keepalive': ub_mat.keepalive if ub_mat is not None else (),
        'from_disk_cache': True,
    }


def materialize_artifact(
        artifact: CachedArtifact,
        code: types.CodeType,
        *,
        own_globals: dict[str, ta.Any] | None = None,
        own_builtins: dict[str, ta.Any] | None = None,
        direct_entries: bool = True,
        memory_model: str = 'strict',
        profile_store: ProfileStore | None = None,
        target: Target | None = None,
        verify_epoch: bool = True,
        expected_digest: bytes | None = None,
        cache_store: ta.Any = None,
        read_only: bool = False,
        helpers_cache: LiveHelpersCache | None = None,
        worker: ta.Any = None,
) -> LoadedCode:
    """Validate and materialize `artifact` for `code` into executable `_rt.CodeMemory` + metadata."""

    tgt = target if target is not None else get_native_target()
    _validate_artifact_header(
        artifact,
        code,
        tgt,
        direct_entries=direct_entries,
        memory_model=memory_model,
        verify_epoch=verify_epoch,
        expected_digest=expected_digest,
    )

    ctx = ResolveContext(code, own_globals=own_globals, own_builtins=own_builtins)

    # 1. Validate all assumptions BEFORE allocating any native resources.
    try:
        validate_all(artifact.validations, ctx)
    except ValidationError as e:
        raise LoadError(str(e)) from e

    # Track native allocations so any error releases them cleanly.
    active_deps: list[DepSet] = []
    record_tuple_cells: list[GlobalCacheCells] = []
    extra_pins: list[object] = []

    try:
        if helpers_cache is not None:
            helpers = helpers_cache.get(
                tgt,
                direct_entries=artifact.variant.direct_entries,
                store=cache_store,
                read_only=read_only,
                worker=worker,
            )
        else:
            helpers = _build_live_helpers(
                tgt,
                direct_entries=artifact.variant.direct_entries,
                store=cache_store,
                read_only=read_only,
                worker=worker,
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
        if deps is not None:
            active_deps.append(deps)

        # 5. Replan every `RecordSpec` (fresh `stores` arrays and NamedTuple `GlobalCacheCells`).
        live_records = _replan_records(artifact.records, ctx, extra_pins, record_tuple_cells)

        # 6. Materialize normal deopt mini-VM table and resolve every `PatchSlot` into its 64-bit word.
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
        pt_buf = _pack_patch_table(
            artifact.patch_slots,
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
        total_size = artifact.pt_offset + len(pt_buf)

        # 6b-6c. Optional secondary frameless & tertiary unboxed-int entries.
        fl_part = artifact.frameless
        fl_mat: _MaterializedPart | None = None
        if fl_part is not None:
            fl_mat = _materialize_secondary_part(
                fl_part,
                prev_total=total_size,
                ctx=ctx,
                helpers=helpers,
                live_records=live_records,
                extra_pins=extra_pins,
                active_deps=active_deps,
            )
            if fl_mat.deopt_rw is not None:
                deopt_table_bytes += fl_mat.deopt_rw.nwords * 8
            total_size = fl_mat.end_offset

        ub_part = artifact.unboxed
        ub_mat: _MaterializedPart | None = None
        if ub_part is not None and artifact.unboxed_sig:
            ub_mat = _materialize_secondary_part(
                ub_part,
                prev_total=total_size,
                ctx=ctx,
                helpers=helpers,
                live_records=live_records,
                extra_pins=extra_pins,
                active_deps=active_deps,
            )
            if ub_mat.deopt_rw is not None:
                deopt_table_bytes += ub_mat.deopt_rw.nwords * 8
            total_size = ub_mat.end_offset

        # 7. Resolve explicit pins (ensuring every object referenced by address stays alive with the code).
        pins_list: list[object] = [resolve_ref(pref, ctx) for pref in artifact.pin_refs]
        pins_list.extend(extra_pins)
        if record_tuple_cells:
            pins_list.extend(record_tuple_cells)
        if len(pins_list) > 1:
            seen_pins: set[int] = set()
            uniq_pins: list[object] = []
            for p_obj in pins_list:
                pid = id(p_obj)
                if pid not in seen_pins:
                    seen_pins.add(pid)
                    uniq_pins.append(p_obj)
            pins_list = uniq_pins

        # 8. Allocate executable `CodeMemory`, patch `arm64` relocs if needed, write image, make executable.
        mem = _rt.CodeMemory(total_size, pool='optimized')
        text_data = (
            patch_arm64_text(artifact, base_addr=mem.addr)
            if (tgt.arch == 'arm64' and artifact.arm64_relocs) else
            artifact.text_bytes
        )
        if len(text_data) != artifact.pt_offset:
            raise LoadError(f'text_data size mismatch: {len(text_data)} != {artifact.pt_offset}')
        mem.write(0, text_data + bytes(pt_buf))

        if fl_part is not None and fl_mat is not None:
            _write_secondary_part_image(mem, fl_part, fl_mat, arch=tgt.arch, label='frameless')
        if ub_part is not None and ub_mat is not None:
            _write_secondary_part_image(mem, ub_part, ub_mat, arch=tgt.arch, label='unboxed')
        mem.make_executable()

        # Re-check DepSet validity right before publishing so a concurrent mutation during load cannot slip through.
        for dep in active_deps:
            if not dep.is_valid():
                raise LoadError('DepSet invalidated concurrently during load')

        # 9. Assemble `HirEngine`-compatible metadata dictionary.
        md = _build_loaded_metadata(
            artifact,
            code,
            total_size=total_size,
            deopt_table_bytes=deopt_table_bytes,
            profile_store=profile_store,
            body_cells=body_cells,
            site_words=site_words.detach(),
            deopt_rw=deopt_rw,
            deps=deps,
            pins=tuple(pins_list),
            fl_mat=fl_mat,
            ub_mat=ub_mat,
        )
        return LoadedCode(mem=mem, metadata=md, artifact=artifact)

    except Exception as e:
        for dep in active_deps:
            dep.release()
        record_tuple_cells.clear()
        if isinstance(e, LoadError):
            raise
        if isinstance(e, (ResolveError, ValidationError)):
            raise LoadError(str(e)) from e
        raise LoadError(f'unexpected load failure: {type(e).__name__}: {e}') from e


_SLOT_MATCHER: CompiledMatcher[ta.Any, int] | None = None


def _get_slot_matcher() -> CompiledMatcher[ta.Any, int]:
    global _SLOT_MATCHER
    m = _SLOT_MATCHER
    if m is None:
        from .slotrules import default_patch_slot_matcher  # noqa: PLC0415

        m = default_patch_slot_matcher()
        _SLOT_MATCHER = m
    return m


def _pack_patch_table(
        patch_slots: ta.Sequence[PatchSlot],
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
        matcher: CompiledMatcher[ta.Any, int] | None = None,
) -> bytearray:
    from .slotrules import SlotResolveCtx  # noqa: PLC0415

    sctx = SlotResolveCtx(
        ctx=ctx,
        helpers=helpers,
        site_word_addrs=site_word_addrs,
        subtype_table_addrs=subtype_table_addrs,
        body_cells=body_cells,
        deps=deps,
        live_records=live_records,
        extra_pins=extra_pins,
        deopt_table_addr=deopt_table_addr,
    )
    dispatch = (matcher if matcher is not None else _get_slot_matcher()).table
    pt_buf = bytearray(8 * len(patch_slots))
    for idx, slot in enumerate(patch_slots):
        fn = dispatch.get(type(slot))
        if fn is None:
            raise LoadError(f'unsupported PatchSlot: {type(slot).__name__}')
        val = ta.cast(int, fn(sctx, slot))
        struct.pack_into('<Q', pt_buf, 8 * idx, val & 0xFFFF_FFFF_FFFF_FFFF)
    return pt_buf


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
        matcher: CompiledMatcher[ta.Any, int] | None = None,
) -> _rt.RawWords | None:
    if spec is None:
        return None
    from .slotrules import SlotResolveCtx  # noqa: PLC0415

    sctx = SlotResolveCtx(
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
    dispatch = (matcher if matcher is not None else _get_slot_matcher()).table
    const_vals: list[int] = []
    for cslot in spec.const_slots:
        fn = dispatch.get(type(cslot))
        if fn is None:
            raise LoadError(f'unsupported PatchSlot: {type(cslot).__name__}')
        const_vals.append(ta.cast(int, fn(sctx, cslot)))
    return materialize_deopt_raw_words(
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
        matcher: CompiledMatcher[ta.Any, int] | None = None,
) -> int:
    from .slotrules import SlotResolveCtx  # noqa: PLC0415

    sctx = SlotResolveCtx(
        ctx=ctx,
        helpers=helpers,
        site_word_addrs=site_word_addrs,
        subtype_table_addrs=subtype_table_addrs,
        body_cells=body_cells,
        deps=deps,
        live_records=live_records,
        extra_pins=extra_pins,
        deopt_table_addr=deopt_table_addr,
    )
    m = matcher if matcher is not None else _get_slot_matcher()
    fn = m.table.get(type(slot))
    if fn is None:
        raise LoadError(f'unsupported PatchSlot: {type(slot).__name__}')
    return ta.cast(int, fn(sctx, slot))
