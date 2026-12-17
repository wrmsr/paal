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


from .artifact import (
    CachedArtifact,
    decode_artifact,
    encode_artifact,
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
    compute_epoch,
    current_epoch,
    current_epoch_inputs,
    epoch_inputs,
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

from .reloc import (
    UncacheableError,
    compile_relocatable,
)

from .store import (
    DiskCacheStore,
)

from .stubs_cache import (
    CachingSymbolTable,
    ensure_cached_entry_stubs,
    ensure_cached_ll_stub,
)
