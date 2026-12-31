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

from ...targets import caps_compatible
from ...targets import get_native_target
from ...targets import host_cpu_caps
from ...utils import dataclasses as dc
from ...workers.threads import is_scratch_thread
from .artifact import CachedArtifact
from .compact import CompactResult
from .epoch import CACHE_FORMAT_VERSION
from .epoch import current_epoch
from .store import DEFAULT_PACK_STORE_CONFIG
from .store import DiskCacheStore
from .store import PackStore
from .store import PackStoreConfig


##


_ROOT_PKG = __name__.partition('.')[0]
PAAL_CACHE_DIRNAME = '__paal__'
BUNDLED_VAULT_DIRNAME = 'bundled'


def bundled_vault_dir(*, version: int = CACHE_FORMAT_VERSION) -> str:
    """Return the wheel-bundled read-only vault pack directory inside `paal/hir/vault/bundled/<version>`."""

    return os.path.join(os.path.dirname(os.path.abspath(__file__)), BUNDLED_VAULT_DIRNAME, str(version))


def default_shared_cache_dir() -> str:
    """
    Standard opt-in per-user shared vault directory (NEVER enabled by default).
    Respects `$XDG_CACHE_HOME` when set, uses `~/Library/Caches/paal/vault` on macOS, else `~/.cache/paal/vault`.
    """

    xdg = os.environ.get('XDG_CACHE_HOME')
    if xdg:
        return os.path.join(os.path.abspath(xdg), _ROOT_PKG, 'vault')
    home = os.path.expanduser('~')
    if getattr(sys, 'platform') == 'darwin':
        return os.path.join(home, 'Library', 'Caches', _ROOT_PKG, 'vault')
    return os.path.join(home, '.cache', _ROOT_PKG, 'vault')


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


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class VaultRouterConfig:
    """
    3-layer vault routing configuration:
    - Layer 1 (bundled read-only wheel pack): `use_bundled=True`, optional `bundled_dir` override.
    - Layer 2 (per-venv `__pycache__/__paal__/<ver>/` or explicit `cache_dir`).
    - Layer 3 (optional opt-in shared user/system cache): `shared_cache_dir` (off by default), plus `fallback_dir`.
    """

    cache_dir: str | None = None
    fallback_dir: str | None = None
    shared_cache_dir: str | None = None
    shared_cache_read_only: bool = False
    use_bundled: bool = True
    bundled_dir: str | None = None
    store: PackStoreConfig = DEFAULT_PACK_STORE_CONFIG


DEFAULT_VAULT_ROUTER_CONFIG = VaultRouterConfig()


def _resolve_bundled_pack_dir(bundled_dir: str | None) -> str | None:
    if bundled_dir is None:
        cand = bundled_vault_dir()
        return cand if os.path.isdir(cand) else None
    abs_b = os.path.abspath(bundled_dir)
    ver_sub = os.path.join(abs_b, str(CACHE_FORMAT_VERSION))
    if os.path.isdir(ver_sub):
        return ver_sub
    if os.path.isdir(abs_b):
        return abs_b
    return None


class VaultRouter:
    """
    3-layer vault router unifying:
    - Layer 2: explicit `cache_dir` or per-root-package `<root_pkg>/__pycache__/__paal__/<CACHE_FORMAT_VERSION>/`
    - Layer 3: optional opt-in `shared_cache_dir` (and/or `fallback_dir`)
    - Layer 1: read-only wheel-bundled packs under `paal/hir/vault/bundled/<CACHE_FORMAT_VERSION>/`

    Across all readable layers, compatible artifacts/stubs (`(req_caps & host_caps) == req_caps`) are ranked by
    highest matching `cpu_caps` first, breaking ties by Layer 2 > Layer 3 > Layer 1, so local host-CPU-specialized
    compiles transparently shadow bundled portable baseline packs without mutating the wheel.
    """

    def __init__(self, config: VaultRouterConfig = DEFAULT_VAULT_ROUTER_CONFIG) -> None:
        super().__init__()

        ident = config.store.identity
        native = get_native_target()
        self._cache_dir = os.path.abspath(config.cache_dir) if config.cache_dir is not None else None
        self._fallback_dir = os.path.abspath(config.fallback_dir) if config.fallback_dir is not None else None
        self._shared_cache_dir = (
            os.path.abspath(config.shared_cache_dir) if config.shared_cache_dir is not None else None
        )
        self._shared_cache_read_only = bool(config.shared_cache_read_only)
        self._use_bundled = bool(config.use_bundled)
        self._arch = ident.arch if ident.arch is not None else native.arch
        if ident.cpu_caps is not None:
            self._cpu_caps = int(ident.cpu_caps)
        elif self._arch == native.arch:
            self._cpu_caps = native.effective_cpu_caps
        else:
            self._cpu_caps = host_cpu_caps(self._arch)
        self._epoch = ident.epoch if ident.epoch is not None else current_epoch(mode=ident.epoch_mode)
        self._store_config = dc.replace(
            config.store,
            identity=dc.replace(
                ident,
                arch=self._arch,
                cpu_caps=self._cpu_caps,
                epoch=self._epoch,
                pkg_root_dir=None,
            ),
        )

        self._lock = threading.Lock()
        self._stores: dict[str, PackStore] = {}
        self._fixed_store: DiskCacheStore | None = None
        self._fallback_store: DiskCacheStore | None = None
        self._shared_store: DiskCacheStore | None = None
        self._bundled_store: PackStore | None = None
        self._stubs_store: PackStore | None = None
        self._cache_key: str | None = None

        if self._cache_dir is not None:
            self._fixed_store = DiskCacheStore(self._cache_dir, self._store_config)
            self._stores[self._fixed_store.pack_dir] = self._fixed_store
            self._stubs_store = self._fixed_store
        if self._shared_cache_dir is not None:
            shared_cfg = dc.replace(
                self._store_config,
                read_only=bool(self._store_config.read_only or self._shared_cache_read_only),
            )
            self._shared_store = DiskCacheStore(self._shared_cache_dir, shared_cfg)
            self._stores.setdefault(self._shared_store.pack_dir, self._shared_store)
        if self._cache_dir is None and self._fallback_dir is not None:
            self._fallback_store = DiskCacheStore(self._fallback_dir, self._store_config)
            self._stores.setdefault(self._fallback_store.pack_dir, self._fallback_store)

        if self._use_bundled:
            bdir = _resolve_bundled_pack_dir(config.bundled_dir)
            if bdir is not None:
                bcfg = dc.replace(
                    self._store_config,
                    read_only=True,
                    compaction=dc.replace(self._store_config.compaction, auto_compact=False),
                )
                self._bundled_store = PackStore(bdir, bcfg)

    @property
    def arch(self) -> str:
        return self._arch

    @property
    def cpu_caps(self) -> int:
        return self._cpu_caps

    @property
    def epoch(self) -> str:
        return self._epoch

    @property
    def read_only(self) -> bool:
        return self._store_config.read_only

    @property
    def stubs_read_only(self) -> bool:
        ws = self.stubs_write_store()
        return ws is None or ws.read_only

    @property
    def epoch_dir(self) -> str:
        st = self.stubs_store()
        return st.pack_dir if st is not None else ''

    @property
    def cache_key(self) -> str:
        if (key := self._cache_key) is not None:
            return key

        parts = [f'router:{self._arch}:{self._cpu_caps:x}:{self._epoch}']
        st = self.stubs_store()
        if st is not None:
            parts.append(st.pack_dir)
        if self._shared_store is not None:
            parts.append(self._shared_store.pack_dir)
        if self._bundled_store is not None:
            parts.append(self._bundled_store.pack_dir)
        key = '|'.join(parts)
        # Only the fixed or resolved paal pycache store is stable. A shared store can become read-only,
        # and a scratch thread may temporarily fall back to another layer before the pycache store exists.
        if st is not None and st is self._stubs_store:
            self._cache_key = key
        return key

    @property
    def is_fixed_dir(self) -> bool:
        return self._fixed_store is not None

    @property
    def fixed_store(self) -> DiskCacheStore | None:
        return self._fixed_store

    @property
    def shared_store(self) -> DiskCacheStore | None:
        return self._shared_store

    @property
    def bundled_store(self) -> PackStore | None:
        return self._bundled_store

    def _effective_read_only_for_pycache(self) -> bool:
        return self._store_config.read_only or bool(sys.dont_write_bytecode)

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
            dc.replace(
                self._store_config,
                identity=dc.replace(self._store_config.identity, pkg_root_dir=base_dir),
                read_only=self._effective_read_only_for_pycache(),
            ),
        )
        with self._lock:
            prev = self._stores.get(pack_dir)
            if prev is not None:
                st.close()
                return prev
            self._stores[pack_dir] = st
            return st

    def _paal_pycache_store(self) -> PackStore | None:
        if self._stubs_store is not None:
            return self._stubs_store
        paal_dir = _module_root_dir(_ROOT_PKG)
        if paal_dir is not None:
            st = self._store_for_base_dir(paal_dir)
            if st is not None:
                self._stubs_store = st
                return st
        return None

    def stubs_store(self) -> PackStore | None:
        """Return the primary writable/local `PackStore` for `paal`'s stubs (or bundled if none writable)."""

        if self._fixed_store is not None:
            return self._fixed_store
        if self._shared_store is not None and not self._shared_store.read_only:
            return self._shared_store
        st = self._paal_pycache_store()
        if st is not None:
            return st
        if self._shared_store is not None:
            return self._shared_store
        if self._fallback_store is not None:
            return self._fallback_store
        return self._bundled_store

    def stubs_write_store(self) -> PackStore | None:
        """Return the writable `PackStore` for saving stubs (never the read-only bundled wheel store)."""

        if self._store_config.read_only:
            return None
        if self._fixed_store is not None:
            return None if self._fixed_store.read_only else self._fixed_store
        if self._shared_store is not None and not self._shared_store.read_only:
            return self._shared_store
        st = self._paal_pycache_store()
        if st is not None and not st.read_only:
            return st
        if self._fallback_store is not None and not self._fallback_store.read_only:
            return self._fallback_store
        return None

    def read_stores_for_stubs(self) -> tuple[PackStore, ...]:
        """Return deduplicated readable stub stores in precedence order: Layer 2 -> Layer 3 -> Layer 1 (bundled)."""

        out: list[PackStore] = []
        seen: set[str] = set()

        def _add(st: PackStore | None) -> None:
            if st is not None and st.pack_dir not in seen:
                seen.add(st.pack_dir)
                out.append(st)

        if self._fixed_store is not None:
            _add(self._fixed_store)
        else:
            _add(self._paal_pycache_store())
        _add(self._shared_store)
        _add(self._fallback_store)
        _add(self._bundled_store)
        return tuple(out)

    def load_entry_stubs(self, code_extra_index: int, *, cpu_caps: int | None = None) -> bytes | None:
        avail_caps = self._cpu_caps if cpu_caps is None else cpu_caps
        best_raw: bytes | None = None
        best_rank = (-1, -1)
        for st in self.read_stores_for_stubs():
            hit = st.load_entry_stubs_with_caps(code_extra_index, cpu_caps=avail_caps)
            if hit is None:
                continue
            raw, ecaps = hit
            rank = (ecaps.bit_count(), ecaps)
            if rank > best_rank:
                best_raw = raw
                best_rank = rank
        return best_raw

    def save_entry_stubs(
            self,
            code_extra_index: int,
            data: bytes,
            *,
            cpu_caps: int | None = None,
    ) -> str | None:
        ws = self.stubs_write_store()
        if ws is None:
            return None
        return ws.save_entry_stubs(code_extra_index, data, cpu_caps=cpu_caps)

    def load_ll_stub(self, name: str, *, cpu_caps: int | None = None) -> bytes | None:
        avail_caps = self._cpu_caps if cpu_caps is None else cpu_caps
        best_raw: bytes | None = None
        best_rank = (-1, -1)
        for st in self.read_stores_for_stubs():
            hit = st.load_ll_stub_with_caps(name, cpu_caps=avail_caps)
            if hit is None:
                continue
            raw, ecaps = hit
            rank = (ecaps.bit_count(), ecaps)
            if rank > best_rank:
                best_raw = raw
                best_rank = rank
        return best_raw

    def has_ll_stub(self, name: str, *, cpu_caps: int | None = None) -> bool:
        avail_caps = self._cpu_caps if cpu_caps is None else cpu_caps
        return any(st.has_ll_stub(name, cpu_caps=avail_caps) for st in self.read_stores_for_stubs())

    def save_ll_stub(
            self,
            name: str,
            data: bytes,
            *,
            cpu_caps: int | None = None,
    ) -> str | None:
        ws = self.stubs_write_store()
        if ws is None:
            return None
        return ws.save_ll_stub(name, data, cpu_caps=cpu_caps)

    def read_stores_for_code_fast(
            self,
            code: types.CodeType,
            dicts: tuple[dict, dict] | None,
    ) -> tuple[PackStore, ...] | None:
        """
        Lock-safe fast lookup of readable stores for `code` that never allocates new `PackStore`s. Returns `None` if
        any store does not exist yet or has not yet completed its initial clean-heap scan (`is_scanned`).
        """

        out: list[PackStore] = []
        seen: set[str] = set()

        def _add_ready(st: PackStore | None) -> bool:
            if st is None:
                return True
            if st.pack_dir in seen:
                return True
            if not st.is_scanned:
                return False
            seen.add(st.pack_dir)
            out.append(st)
            return True

        if self._fixed_store is not None:
            if not _add_ready(self._fixed_store):
                return None
        else:
            base_dir = resolve_root_package_dir(code, dicts)
            if base_dir is not None:
                pack_dir = pycache_vault_dir(base_dir)
                with self._lock:
                    st = self._stores.get(pack_dir)
                if st is None or not _add_ready(st):
                    return None

        if not _add_ready(self._shared_store):
            return None
        if not _add_ready(self._fallback_store):
            return None
        if not _add_ready(self._bundled_store):
            return None
        return tuple(out)

    def warm_read_stores_for_code(
            self,
            code: types.CodeType,
            dicts: tuple[dict, dict] | None,
    ) -> tuple[PackStore, ...]:
        """Resolve readable stores for `code` on the clean thread and ensure every store has completed its scan."""

        stores = self.read_stores_for_code(code, dicts)
        for st in stores:
            if not st.is_scanned:
                st.refresh()
        return stores

    def read_stores_for_code(
            self,
            code: types.CodeType,
            dicts: tuple[dict, dict] | None,
    ) -> tuple[PackStore, ...]:
        """Return deduplicated readable stores for `code` in precedence order: Layer 2 -> Layer 3 -> Layer 1."""

        out: list[PackStore] = []
        seen: set[str] = set()

        def _add(st: PackStore | None) -> None:
            if st is not None and st.pack_dir not in seen:
                seen.add(st.pack_dir)
                out.append(st)

        if self._fixed_store is not None:
            _add(self._fixed_store)
        else:
            base_dir = resolve_root_package_dir(code, dicts)
            if base_dir is not None:
                _add(self._store_for_base_dir(base_dir))
        _add(self._shared_store)
        _add(self._fallback_store)
        _add(self._bundled_store)
        return tuple(out)

    def load_variants_from_stores(
            self,
            stores: ta.Sequence[PackStore],
            key_hex: str,
            *,
            cpu_caps: int | None = None,
    ) -> tuple[CachedArtifact, ...]:
        """
        Collect compatible variants across `stores`, preferring highest matching `cpu_caps`, then non-`HELD_BACK`,
        then higher-precedence layer (Layer 2 > Layer 3 > Layer 1).
        """

        avail_caps = self._cpu_caps if cpu_caps is None else cpu_caps
        if len(stores) == 1:
            return stores[0].load_variants(key_hex, cpu_caps=avail_caps)

        chosen: dict[tuple[ta.Any, ta.Any], tuple[int, CachedArtifact]] = {}
        for layer_idx, st in enumerate(stores):
            for art in st.load_variants(key_hex, cpu_caps=avail_caps):
                if not caps_compatible(art.variant.cpu_caps, avail_caps):
                    continue
                vk = (art.variant, art.watch_dicts_refs)
                prev = chosen.get(vk)
                if prev is None:
                    chosen[vk] = (layer_idx, art)
                elif prev[1].hir_meta.held_back and not art.hir_meta.held_back:
                    chosen[vk] = (layer_idx, art)

        if not chosen:
            return ()
        ranked = sorted(
            chosen.values(),
            key=lambda pair: (
                -pair[1].variant.cpu_caps.bit_count(),
                -pair[1].variant.cpu_caps,
                pair[1].hir_meta.held_back,
                pair[0],
            ),
        )
        return tuple(art for _idx, art in ranked)

    def load_profile_from_stores(
            self,
            stores: ta.Sequence[PackStore],
            key_hex: str,
    ) -> bytes | None:
        for st in stores:
            raw = st.load_profile_bytes(key_hex)
            if raw is not None:
                return raw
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

        if for_write:
            if self._shared_store is not None and not self._shared_store.read_only:
                return self._shared_store, SourceProvenance()
            base_dir = resolve_root_package_dir(code, dicts)
            if base_dir is not None:
                st = self._store_for_base_dir(base_dir)
                if st is not None:
                    if (
                        st.read_only and
                        self._fallback_store is not None and
                        not self._fallback_store.read_only
                    ):
                        return self._fallback_store, SourceProvenance()
                    prov = compute_source_provenance(code, st.pkg_root_dir)
                    return st, prov
            if self._fallback_store is not None:
                return self._fallback_store, SourceProvenance()
            return None, SourceProvenance()

        stores = self.read_stores_for_code(code, dicts)
        return (stores[0], SourceProvenance()) if stores else (None, SourceProvenance())

    def store_for_module_prefix(self, prefix: str) -> PackStore | None:
        if self._fixed_store is not None:
            return self._fixed_store
        root_name = prefix.partition('.')[0]
        base_dir = _module_root_dir(root_name)
        if base_dir is not None:
            return self._store_for_base_dir(base_dir)
        if self._shared_store is not None:
            return self._shared_store
        return self._fallback_store

    def stores(self) -> list[PackStore]:
        self._paal_pycache_store()
        with self._lock:
            return list(self._stores.values())

    def needs_warm_readers(self) -> bool:
        """Whether any active store still needs an initial clean-heap `refresh()`."""

        if self._bundled_store is not None and not self._bundled_store.is_scanned:
            return True
        if self._shared_store is not None and not self._shared_store.is_scanned:
            return True
        if self._fallback_store is not None and not self._fallback_store.is_scanned:
            return True
        if self._fixed_store is None and self._stubs_store is None:
            return True
        if self._stubs_store is not None and not self._stubs_store.is_scanned:
            return True
        with self._lock:
            return any(not s.is_scanned for s in self._stores.values())

    def warm_readers(self) -> None:
        """Warm/refresh open readers on the clean thread so scratch compiles never allocate `PackReader`s."""

        if self._bundled_store is not None:
            self._bundled_store.refresh()
        if self._shared_store is not None:
            self._shared_store.refresh()
        if self._fallback_store is not None:
            self._fallback_store.refresh()
        st = self._paal_pycache_store()
        if st is not None:
            st.refresh()
        with self._lock:
            all_stores = list(self._stores.values())
        for s in all_stores:
            s.refresh()

    def flush_all(self, *, compact: bool | None = None) -> int:
        """Flush buffered memtables across all active writable stores. Returns count of packs written."""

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
            if st.read_only:
                continue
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
        all_stores = list(self.stores())
        if self._bundled_store is not None and all(s.pack_dir != self._bundled_store.pack_dir for s in all_stores):
            all_stores.append(self._bundled_store)
        for st in all_stores:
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
        if self._bundled_store is not None:
            keys.update(self._bundled_store.list_code_keys())
        return sorted(keys)

    def close(self) -> None:
        self.flush_all(compact=False)
        with self._lock:
            stores = list(self._stores.values())
        for st in stores:
            st.close()
        if self._bundled_store is not None:
            self._bundled_store.close()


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
