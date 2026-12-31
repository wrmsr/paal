# flake8: noqa: E402
"""
Persistent disk code cache for `paal`'s HIR JIT engine (`paal/hir/vault`).

Persists relocatable native machine code (using a per-function `.rodata` patch table `$__pt`), OpenJ9-style
load-time validation records, and symbolic `ProfileStore` profiles across processes on local disk.

Exports are resolved lazily via `__getattr__` so importing `paal.hir.vault` or `paal.hir.vault.engine` on a warm
restart does not pull in heavy compile-only modules (`bundle`, `reloc`, `qbe`, `asm`, `llpy`, `hir.ir.ops`).
"""
import importlib
import typing as ta

from ...utils import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)


##


from ...config import VaultConfig


if ta.TYPE_CHECKING:
    from .artifact import CachedArtifact
    from .artifact import decode_artifact
    from .artifact import encode_artifact
    from .artifact import variant_subkey
    from .bundle import BUNDLE_MANIFEST_FILENAME
    from .bundle import DEFAULT_BUNDLE_PACKAGES
    from .bundle import DEFAULT_CORPUS_MODULES
    from .bundle import BundleConfig
    from .bundle import BundleResult
    from .bundle import DiscoveryResult
    from .bundle import HotFuncEntry
    from .bundle import build_bundle
    from .bundle import discover_hot_set
    from .bundle import inject_bundle_into_wheel
    from .compact import CompactResult
    from .compact import compact_pack_dir
    from .compact import live_code_digests_for_source
    from .config import CacheConfig
    from .config import CacheStats
    from .engine import CachingHirEngine
    from .engine import register_engine
    from .preloading import collect_module_codes
    from .preloading import preload_modules
    from .epoch import CACHE_FORMAT_VERSION
    from .epoch import EpochMode
    from .epoch import compute_epoch
    from .epoch import current_epoch
    from .epoch import current_epoch_inputs
    from .epoch import epoch_inputs
    from .epoch import epoch_manifest
    from .epoch import format_epoch_manifest
    from .keys import VariantSpec
    from .keys import code_digest
    from .keys import code_key_hex
    from .loader import LoadedCode
    from .loader import LoadError
    from .loader import materialize_artifact
    from .loader import patch_arm64_text
    from .pack import PACK_EXT
    from .pack import PACK_FLAG_BUNDLED
    from .pack import PACK_FLAG_COMPACTED
    from .pack import PACK_MAGIC
    from .pack import Codec
    from .pack import EntryKind
    from .pack import PackEntryMeta
    from .pack import PackFormatError
    from .pack import PackHeader
    from .pack import PackReader
    from .pack import PackWriteItem
    from .pack import ParsedPackName
    from .pack import pack_filename
    from .pack import parse_pack_filename
    from .pack import write_pack
    from .reloc import UncacheableError
    from .reloc import compile_relocatable
    from .routing import BUNDLED_VAULT_DIRNAME
    from .routing import DEFAULT_VAULT_ROUTER_CONFIG
    from .routing import PAAL_CACHE_DIRNAME
    from .routing import SourceProvenance
    from .routing import VaultRouter
    from .routing import VaultRouterConfig
    from .routing import bundled_vault_dir
    from .routing import compute_source_provenance
    from .routing import default_shared_cache_dir
    from .routing import discover_vault_dirs
    from .routing import pycache_vault_dir
    from .routing import resolve_root_package_dir
    from .store import DEFAULT_PACK_BATCH_CONFIG
    from .store import DEFAULT_PACK_COMPACTION_CONFIG
    from .store import DEFAULT_PACK_STORE_CONFIG
    from .store import DEFAULT_PACK_STORE_IDENTITY
    from .store import DiskCacheStore
    from .store import PackBatchConfig
    from .store import PackCompactionConfig
    from .store import PackStore
    from .store import PackStoreConfig
    from .store import PackStoreIdentity
    from .stubs_cache import CachingSymbolTable
    from .stubs_cache import ensure_cached_entry_stubs
    from .stubs_cache import ensure_cached_ll_stub


_LAZY_EXPORTS: ta.Mapping[str, str] = frozendict({
    # artifact
    'CachedArtifact': '.artifact',
    'decode_artifact': '.artifact',
    'encode_artifact': '.artifact',
    'variant_subkey': '.artifact',
    # bundle
    'BUNDLE_MANIFEST_FILENAME': '.bundle',
    'DEFAULT_BUNDLE_PACKAGES': '.bundle',
    'DEFAULT_CORPUS_MODULES': '.bundle',
    'BundleConfig': '.bundle',
    'BundleResult': '.bundle',
    'DiscoveryResult': '.bundle',
    'HotFuncEntry': '.bundle',
    'build_bundle': '.bundle',
    'discover_hot_set': '.bundle',
    'inject_bundle_into_wheel': '.bundle',
    # compact
    'CompactResult': '.compact',
    'compact_pack_dir': '.compact',
    'live_code_digests_for_source': '.compact',
    # config
    'CacheConfig': '.config',
    'CacheStats': '.config',
    # engine
    'CachingHirEngine': '.engine',
    'register_engine': '.engine',
    # preloading
    'collect_module_codes': '.preloading',
    'preload_modules': '.preloading',
    # epoch
    'CACHE_FORMAT_VERSION': '.epoch',
    'EpochMode': '.epoch',
    'compute_epoch': '.epoch',
    'current_epoch': '.epoch',
    'current_epoch_inputs': '.epoch',
    'epoch_inputs': '.epoch',
    'epoch_manifest': '.epoch',
    'format_epoch_manifest': '.epoch',
    # keys
    'VariantSpec': '.keys',
    'code_digest': '.keys',
    'code_key_hex': '.keys',
    # loader
    'LoadedCode': '.loader',
    'LoadError': '.loader',
    'materialize_artifact': '.loader',
    'patch_arm64_text': '.loader',
    # pack
    'PACK_EXT': '.pack',
    'PACK_FLAG_BUNDLED': '.pack',
    'PACK_FLAG_COMPACTED': '.pack',
    'PACK_MAGIC': '.pack',
    'Codec': '.pack',
    'EntryKind': '.pack',
    'PackEntryMeta': '.pack',
    'PackFormatError': '.pack',
    'PackHeader': '.pack',
    'PackReader': '.pack',
    'PackWriteItem': '.pack',
    'ParsedPackName': '.pack',
    'pack_filename': '.pack',
    'parse_pack_filename': '.pack',
    'write_pack': '.pack',
    # reloc
    'UncacheableError': '.reloc',
    'compile_relocatable': '.reloc',
    # routing
    'BUNDLED_VAULT_DIRNAME': '.routing',
    'DEFAULT_VAULT_ROUTER_CONFIG': '.routing',
    'PAAL_CACHE_DIRNAME': '.routing',
    'SourceProvenance': '.routing',
    'VaultRouter': '.routing',
    'VaultRouterConfig': '.routing',
    'bundled_vault_dir': '.routing',
    'compute_source_provenance': '.routing',
    'default_shared_cache_dir': '.routing',
    'discover_vault_dirs': '.routing',
    'pycache_vault_dir': '.routing',
    'resolve_root_package_dir': '.routing',
    # store
    'DEFAULT_PACK_BATCH_CONFIG': '.store',
    'DEFAULT_PACK_COMPACTION_CONFIG': '.store',
    'DEFAULT_PACK_STORE_CONFIG': '.store',
    'DEFAULT_PACK_STORE_IDENTITY': '.store',
    'DiskCacheStore': '.store',
    'PackBatchConfig': '.store',
    'PackCompactionConfig': '.store',
    'PackStore': '.store',
    'PackStoreConfig': '.store',
    'PackStoreIdentity': '.store',
    # stubs_cache
    'CachingSymbolTable': '.stubs_cache',
    'ensure_cached_entry_stubs': '.stubs_cache',
    'ensure_cached_ll_stub': '.stubs_cache',
})

def __getattr__(name: str) -> ta.Any:
    rel = _LAZY_EXPORTS.get(name)
    if rel is None:
        raise AttributeError(f'module {__name__!r} has no attribute {name!r}')
    mod = importlib.import_module(rel, __name__)
    val = getattr(mod, name)
    globals()[name] = val
    return val


def __dir__() -> list[str]:
    return sorted(set(globals()) | set(_LAZY_EXPORTS))
