"""
Root-package `__pycache__/__paal__/<CACHE_FORMAT_VERSION>/` routing with CPython `.pyc` semantics.

Maps any compiled `types.CodeType` + `(globals_dict, builtins_dict)` to the `PackStore` living in the `__pycache__`
directory of its relevant root package:
    <root_pkg_dir>/__pycache__/__paal__/<CACHE_FORMAT_VERSION>/p-<arch>-<epoch>-L<level>-<uuid7>.pvpack

CPython `.pyc` semantics:
- Respects `sys.pycache_prefix` when set and `sys.dont_write_bytecode` (read-only) in pycache mode.
- Never creates `__pycache__/__paal__/<ver>/` on disk until at least one entry is flushed.
- Silently degrades read-only packages (`site-packages`, containers, zipimports) to read-only / uncached (or routes
  to an optional `fallback_dir` if explicitly configured).
- Routes `paal`'s own direct-entry & `llpy` native stubs into `paal/__pycache__/__paal__/<ver>/`.
"""
import os
import sys
import threading
import types
import typing as ta

from ...clean import is_scratch_thread
from ...targets import get_native_target
from ...utils import dataclasses as dc
from .compact import CompactResult
from .epoch import CACHE_FORMAT_VERSION
from .epoch import EpochMode
from .epoch import current_epoch
from .store import DiskCacheStore
from .store import PackStore


##


_ROOT_PKG = __name__.partition('.')[0]
PAAL_CACHE_DIRNAME = '__paal__'


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True)
class SourceProvenance:
    relpath: str = ''
    mtime_ns: int = 0
    size: int = 0


def pycache_vault_dir(base_dir: str, *, version: int = CACHE_FORMAT_VERSION) -> str:
    """Return `<base_dir>/__pycache__/__paal__/<version>` (honoring `sys.pycache_prefix` when set)."""

    abs_base = os.path.abspath(base_dir)
    prefix = sys.pycache_prefix
    if prefix:
        rel = os.path.splitdrive(abs_base)[1].lstrip(os.sep)
        return os.path.join(os.path.abspath(prefix), rel, PAAL_CACHE_DIRNAME, str(version))
    return os.path.join(abs_base, '__pycache__', PAAL_CACHE_DIRNAME, str(version))


def _existing_dirs(locs: ta.Iterable[object]) -> list[str]:
    out: list[str] = []
    for loc in locs:
        if type(loc) is str and loc and os.path.isdir(loc):
            out.append(os.path.abspath(loc))
    return out


def _pick_namespace_dir(dir_locs: list[str], filename: str) -> str:
    if filename and not filename.startswith('<'):
        abs_fn = os.path.abspath(filename)
        for d in dir_locs:
            try:
                if os.path.commonpath([d, abs_fn]) == d:
                    return d
            except ValueError:
                continue
    return dir_locs[0]


def _module_root_dir(root_name: str, *, mod_name: str = '', filename: str = '') -> str | None:
    root_mod = sys.modules.get(root_name)
    if type(root_mod) is not types.ModuleType:
        return None

    md = root_mod.__dict__
    spec = md.get('__spec__')
    if spec is not None:
        locs = getattr(spec, 'submodule_search_locations', None)
        if locs is not None:
            dir_locs = _existing_dirs(locs)
            if len(dir_locs) == 1:
                return dir_locs[0]
            if len(dir_locs) > 1:
                hint_fn = filename
                if not hint_fn and mod_name and mod_name != root_name:
                    sub_mod = sys.modules.get(mod_name)
                    if type(sub_mod) is types.ModuleType:
                        sf = sub_mod.__dict__.get('__file__')
                        if type(sf) is str:
                            hint_fn = sf
                return _pick_namespace_dir(dir_locs, hint_fn)

        origin = getattr(spec, 'origin', None)
        if getattr(spec, 'has_location', False) and type(origin) is str and os.path.isfile(origin):
            return os.path.dirname(os.path.abspath(origin))

    mpath = md.get('__path__')
    if mpath is not None and not isinstance(mpath, (str, bytes)):
        try:
            dir_locs = _existing_dirs(mpath)
        except TypeError:
            dir_locs = []
        if dir_locs:
            return _pick_namespace_dir(dir_locs, filename)

    mfile = md.get('__file__')
    if type(mfile) is str and os.path.isfile(mfile):
        return os.path.dirname(os.path.abspath(mfile))

    return None


def resolve_root_package_dir(
        code: types.CodeType,
        dicts: tuple[dict, dict] | None,
) -> str | None:
    """
    Resolve the filesystem root directory for `code`'s relevant root package (or script/module directory for
    top-level modules and `__main__`), using zero imports and zero side-effecting attribute lookups.
    """

    mod_name = ''
    if dicts is not None and type(dicts[0]) is dict:
        raw = dicts[0].get('__name__')
        if type(raw) is str:
            mod_name = raw

    co_fn = code.co_filename if type(code.co_filename) is str else ''

    if mod_name == '__main__':
        main_mod = sys.modules.get('__main__')
        if type(main_mod) is types.ModuleType:
            spec = main_mod.__dict__.get('__spec__')
            spec_name = getattr(spec, 'name', None) if spec is not None else None
            if type(spec_name) is str and '.' in spec_name:
                pkg_dir = _module_root_dir(spec_name.partition('.')[0], mod_name=spec_name, filename=co_fn)
                if pkg_dir is not None:
                    return pkg_dir
            if co_fn and not co_fn.startswith('<') and os.path.isfile(co_fn):
                return os.path.dirname(os.path.abspath(co_fn))
            mfile = main_mod.__dict__.get('__file__')
            if type(mfile) is str and os.path.isfile(mfile):
                return os.path.dirname(os.path.abspath(mfile))
        elif co_fn and not co_fn.startswith('<') and os.path.isfile(co_fn):
            return os.path.dirname(os.path.abspath(co_fn))
        return None

    if mod_name:
        root_name = mod_name.partition('.')[0]
        pkg_dir = _module_root_dir(root_name, mod_name=mod_name, filename=co_fn)
        if pkg_dir is not None:
            return pkg_dir

    if co_fn and not co_fn.startswith('<') and os.path.isfile(co_fn):
        return os.path.dirname(os.path.abspath(co_fn))

    return None


def compute_source_provenance(code: types.CodeType, pkg_root_dir: str | None) -> SourceProvenance:
    """Compute relative source path + `(st_mtime_ns, st_size)` for `code` inside `pkg_root_dir`."""

    if pkg_root_dir is None:
        return SourceProvenance()
    co_fn = code.co_filename
    if type(co_fn) is not str or not co_fn or co_fn.startswith('<'):
        return SourceProvenance()

    abs_fn = os.path.abspath(co_fn)
    abs_root = os.path.abspath(pkg_root_dir)
    try:
        if os.path.commonpath([abs_root, abs_fn]) != abs_root:
            return SourceProvenance()
        st = os.stat(abs_fn)
    except (OSError, ValueError):
        return SourceProvenance()

    rel = os.path.relpath(abs_fn, abs_root).replace(os.sep, '/')
    return SourceProvenance(relpath=rel, mtime_ns=st.st_mtime_ns, size=st.st_size)


class VaultRouter:
    """
    Routes code objects and runtime stubs to either:
    - a single explicit `DiskCacheStore` (when `cache_dir` is set), or
    - per-root-package `<root_pkg>/__pycache__/__paal__/<CACHE_FORMAT_VERSION>/` `PackStore`s (CPython `.pyc`
      semantics, with optional `fallback_dir` for non-filesystem or read-only modules).
    """

    def __init__(
            self,
            *,
            cache_dir: str | None = None,
            fallback_dir: str | None = None,
            arch: str | None = None,
            epoch: str | None = None,
            epoch_mode: EpochMode = 'fast',
            read_only: bool = False,
            compress: bool = True,
            max_variants: int = 4,
            flush_entries: int = 32,
            flush_bytes: int = 262_144,
            compact_threshold: int = 6,
            auto_compact: bool = True,
            max_package_bytes: int = 0,
            fsync: bool = False,
    ) -> None:
        super().__init__()

        self._cache_dir = os.path.abspath(cache_dir) if cache_dir is not None else None
        self._fallback_dir = os.path.abspath(fallback_dir) if fallback_dir is not None else None
        self._arch = arch if arch is not None else get_native_target().arch
        self._epoch = epoch if epoch is not None else current_epoch(mode=epoch_mode)
        self._read_only = bool(read_only)
        self._compress = bool(compress)
        self._max_variants = max(1, int(max_variants))
        self._flush_entries = max(1, int(flush_entries))
        self._flush_bytes = max(1, int(flush_bytes))
        self._compact_threshold = max(2, int(compact_threshold))
        self._auto_compact = bool(auto_compact)
        self._max_package_bytes = max(0, int(max_package_bytes))
        self._fsync = bool(fsync)

        self._lock = threading.Lock()
        self._stores: dict[str, PackStore] = {}
        self._fixed_store: DiskCacheStore | None = None
        self._fallback_store: DiskCacheStore | None = None
        self._stubs_store: PackStore | None = None

        if self._cache_dir is not None:
            self._fixed_store = DiskCacheStore(
                self._cache_dir,
                arch=self._arch,
                epoch=self._epoch,
                read_only=self._read_only,
                compress=self._compress,
                max_variants=self._max_variants,
                flush_entries=self._flush_entries,
                flush_bytes=self._flush_bytes,
                compact_threshold=self._compact_threshold,
                auto_compact=self._auto_compact,
                max_bytes=self._max_package_bytes,
                fsync=self._fsync,
            )
            self._stores[self._fixed_store.pack_dir] = self._fixed_store
            self._stubs_store = self._fixed_store
        elif self._fallback_dir is not None:
            self._fallback_store = DiskCacheStore(
                self._fallback_dir,
                arch=self._arch,
                epoch=self._epoch,
                read_only=self._read_only,
                compress=self._compress,
                max_variants=self._max_variants,
                flush_entries=self._flush_entries,
                flush_bytes=self._flush_bytes,
                compact_threshold=self._compact_threshold,
                auto_compact=self._auto_compact,
                max_bytes=self._max_package_bytes,
                fsync=self._fsync,
            )
            self._stores[self._fallback_store.pack_dir] = self._fallback_store

    @property
    def arch(self) -> str:
        return self._arch

    @property
    def epoch(self) -> str:
        return self._epoch

    @property
    def epoch_dir(self) -> str:
        st = self.stubs_store()
        return st.pack_dir if st is not None else ''

    @property
    def cache_key(self) -> str:
        st = self.stubs_store()
        return st.cache_key if st is not None else f'router:{self._arch}:{self._epoch}'

    @property
    def is_fixed_dir(self) -> bool:
        return self._fixed_store is not None

    @property
    def fixed_store(self) -> DiskCacheStore | None:
        return self._fixed_store

    def _effective_read_only_for_pycache(self) -> bool:
        return self._read_only or bool(sys.dont_write_bytecode)

    def _store_for_base_dir(self, base_dir: str) -> PackStore | None:
        pack_dir = pycache_vault_dir(base_dir)
        with self._lock:
            existing = self._stores.get(pack_dir)
            if existing is not None:
                return existing

        if is_scratch_thread():
            return None

        st = PackStore(
            pack_dir,
            arch=self._arch,
            epoch=self._epoch,
            pkg_root_dir=base_dir,
            read_only=self._effective_read_only_for_pycache(),
            compress=self._compress,
            max_variants=self._max_variants,
            flush_entries=self._flush_entries,
            flush_bytes=self._flush_bytes,
            compact_threshold=self._compact_threshold,
            auto_compact=self._auto_compact,
            max_bytes=self._max_package_bytes,
            fsync=self._fsync,
        )
        with self._lock:
            prev = self._stores.get(pack_dir)
            if prev is not None:
                st.close()
                return prev
            self._stores[pack_dir] = st
            return st

    def stubs_store(self) -> PackStore | None:
        """Return the `PackStore` holding `paal`'s direct-entry and `llpy` stubs."""

        if self._stubs_store is not None:
            return self._stubs_store
        paal_dir = _module_root_dir(_ROOT_PKG)
        if paal_dir is not None:
            st = self._store_for_base_dir(paal_dir)
            if st is not None:
                self._stubs_store = st
                return st
        if self._fallback_store is not None:
            self._stubs_store = self._fallback_store
            return self._fallback_store
        return None

    def store_for_code(
            self,
            code: types.CodeType,
            dicts: tuple[dict, dict] | None,
            *,
            for_write: bool = False,
    ) -> tuple[PackStore | None, SourceProvenance]:
        """Resolve `(PackStore | None, SourceProvenance)` for `code` + `dicts`."""

        if self._fixed_store is not None:
            return self._fixed_store, SourceProvenance()

        base_dir = resolve_root_package_dir(code, dicts)
        if base_dir is not None:
            st = self._store_for_base_dir(base_dir)
            if st is not None:
                if (
                    for_write and
                    st.read_only and
                    self._fallback_store is not None and
                    not self._fallback_store.read_only
                ):
                    return self._fallback_store, SourceProvenance()
                prov = compute_source_provenance(code, st.pkg_root_dir) if for_write else SourceProvenance()
                return st, prov

        if self._fallback_store is not None:
            return self._fallback_store, SourceProvenance()
        return None, SourceProvenance()

    def store_for_module_prefix(self, prefix: str) -> PackStore | None:
        if self._fixed_store is not None:
            return self._fixed_store
        root_name = prefix.partition('.')[0]
        base_dir = _module_root_dir(root_name)
        if base_dir is not None:
            return self._store_for_base_dir(base_dir)
        return self._fallback_store

    def stores(self) -> list[PackStore]:
        self.stubs_store()
        with self._lock:
            return list(self._stores.values())

    def warm_readers(self) -> None:
        """Warm/refresh open readers on the clean thread so scratch compiles never allocate `PackReader`s."""

        st = self.stubs_store()
        if st is not None:
            st.refresh()
        with self._lock:
            all_stores = list(self._stores.values())
        for s in all_stores:
            s.refresh()

    def flush_all(self, *, compact: bool | None = None) -> int:
        """Flush buffered memtables across all active package stores. Returns count of packs written."""

        written = 0
        for st in self.stores():
            if st.flush(compact=compact) is not None:
                written += 1
        return written

    def compact_all(
            self,
            *,
            force: bool = False,
            blocking: bool = False,
            check_sources: bool = True,
            max_bytes: int | None = None,
    ) -> dict[str, CompactResult]:
        out: dict[str, CompactResult] = {}
        for st in self.stores():
            out[st.pack_dir] = st.compact(
                force=force,
                blocking=blocking,
                check_sources=check_sources,
                max_bytes=max_bytes,
            )
        return out

    def disk_usage(self) -> dict[str, int]:
        totals: dict[str, int] = {
            'stores': 0,
            'pack_files': 0,
            'l0_packs': 0,
            'l1_packs': 0,
            'code_files': 0,
            'code_entries': 0,
            'code_bytes': 0,
            'profile_files': 0,
            'profile_entries': 0,
            'profile_bytes': 0,
            'stub_entries': 0,
            'stub_bytes': 0,
            'total_bytes': 0,
        }
        for st in self.stores():
            u = st.disk_usage()
            totals['stores'] += 1
            for k, v in u.items():
                if k in totals:
                    totals[k] += v
        return totals

    def list_code_keys(self) -> list[str]:
        keys: set[str] = set()
        for st in self.stores():
            keys.update(st.list_code_keys())
        return sorted(keys)

    def close(self) -> None:
        self.flush_all(compact=False)
        with self._lock:
            stores = list(self._stores.values())
        for st in stores:
            st.close()


##
# Discovery helper for CLI maintenance (`python -m paal.hir.vault`)


def discover_vault_dirs(
        roots: ta.Sequence[str],
        *,
        version: int | None = CACHE_FORMAT_VERSION,
) -> list[tuple[str | None, str]]:
    """
    Walk `roots` and return sorted `(inferred_pkg_root_dir, pack_dir)` pairs for every
    `__pycache__/__paal__/<version>` directory discovered.
    """

    found: dict[str, str | None] = {}
    want_ver = str(version) if version is not None else None

    for root in roots:
        abs_root = os.path.abspath(root)
        if not os.path.isdir(abs_root):
            continue

        # Direct match if caller passed `__paal__` or `__paal__/<ver>` directly.
        base = os.path.basename(abs_root)
        parent = os.path.dirname(abs_root)
        if base == PAAL_CACHE_DIRNAME:
            pkg_root = os.path.dirname(parent) if os.path.basename(parent) == '__pycache__' else None
            _collect_version_subdirs(abs_root, pkg_root, want_ver, found)
            continue
        if base.isdigit() and os.path.basename(parent) == PAAL_CACHE_DIRNAME:
            gp = os.path.dirname(parent)
            pkg_root = os.path.dirname(gp) if os.path.basename(gp) == '__pycache__' else None
            if want_ver is None or base == want_ver:
                found[abs_root] = pkg_root
            continue

        for dirpath, dirnames, _filenames in os.walk(abs_root):
            if '__pycache__' in dirnames:
                paal_dir = os.path.join(dirpath, '__pycache__', PAAL_CACHE_DIRNAME)
                if os.path.isdir(paal_dir):
                    _collect_version_subdirs(paal_dir, dirpath, want_ver, found)
            dirnames[:] = sorted(
                d for d in dirnames
                if d not in ('__pycache__', '.git', '.venv', 'node_modules', '.pytest_cache')
            )

    return [(found[p], p) for p in sorted(found)]


def _collect_version_subdirs(
        paal_dir: str,
        pkg_root: str | None,
        want_ver: str | None,
        out: dict[str, str | None],
) -> None:
    try:
        with os.scandir(paal_dir) as it:
            for entry in it:
                if not entry.is_dir(follow_symlinks=False) or not entry.name.isdigit():
                    continue
                if want_ver is not None and entry.name != want_ver:
                    continue
                out[os.path.abspath(entry.path)] = pkg_root
    except OSError:
        pass
