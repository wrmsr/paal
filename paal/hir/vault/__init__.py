# flake8: noqa: E402
"""
Persistent disk code cache for `paal`'s HIR JIT engine (`paal/hir/vault`).

Persists relocatable native machine code (using a per-function `.rodata` patch table `$__pt`), OpenJ9-style
load-time validation records, and symbolic `ProfileStore` profiles across processes on local disk.
"""
from ...utils import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)


##


from ...config import VaultConfig

from .artifact import (
    CachedArtifact,
    decode_artifact,
    encode_artifact,
    variant_subkey,
)

from .bundle import (
    BUNDLE_MANIFEST_FILENAME,
    DEFAULT_BUNDLE_PACKAGES,
    DEFAULT_CORPUS_MODULES,
    BundleConfig,
    BundleResult,
    DiscoveryResult,
    HotFuncEntry,
    build_bundle,
    discover_hot_set,
    inject_bundle_into_wheel,
)

from .compact import (
    CompactResult,
    compact_pack_dir,
    live_code_digests_for_source,
)

from .engine import (
    CacheConfig,
    CacheStats,
    CachingHirEngine,
    collect_module_codes,
    preload_modules,
    register_engine,
)

from .epoch import (
    CACHE_FORMAT_VERSION,
    EpochMode,
    compute_epoch,
    current_epoch,
    current_epoch_inputs,
    epoch_inputs,
    epoch_manifest,
    format_epoch_manifest,
)

from .keys import (
    VariantSpec,
    code_digest,
    code_key_hex,
)

from .loader import (
    LoadedCode,
    LoadError,
    materialize_artifact,
    patch_arm64_text,
)

from .pack import (
    PACK_EXT,
    PACK_FLAG_BUNDLED,
    PACK_FLAG_COMPACTED,
    PACK_MAGIC,
    Codec,
    EntryKind,
    PackEntryMeta,
    PackFormatError,
    PackHeader,
    PackReader,
    PackWriteItem,
    ParsedPackName,
    pack_filename,
    parse_pack_filename,
    write_pack,
)

from .reloc import (
    UncacheableError,
    compile_relocatable,
)

from .routing import (
    BUNDLED_VAULT_DIRNAME,
    DEFAULT_VAULT_ROUTER_CONFIG,
    PAAL_CACHE_DIRNAME,
    SourceProvenance,
    VaultRouter,
    VaultRouterConfig,
    bundled_vault_dir,
    compute_source_provenance,
    default_shared_cache_dir,
    discover_vault_dirs,
    pycache_vault_dir,
    resolve_root_package_dir,
)

from .store import (
    DEFAULT_PACK_BATCH_CONFIG,
    DEFAULT_PACK_COMPACTION_CONFIG,
    DEFAULT_PACK_STORE_CONFIG,
    DEFAULT_PACK_STORE_IDENTITY,
    DiskCacheStore,
    PackBatchConfig,
    PackCompactionConfig,
    PackStore,
    PackStoreConfig,
    PackStoreIdentity,
)

from .stubs_cache import (
    CachingSymbolTable,
    ensure_cached_entry_stubs,
    ensure_cached_ll_stub,
)
