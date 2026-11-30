"""
Persistent disk code cache for `paal`'s HIR JIT engine (`paal/hir/vault`).

Persists relocatable native machine code (using a per-function `.rodata` patch table `$__pt`), OpenJ9-style
load-time validation records, and symbolic `ProfileStore` profiles across processes on local disk.
"""
from .artifact import CachedArtifact  # noqa: F401
from .artifact import decode_artifact  # noqa: F401
from .artifact import encode_artifact  # noqa: F401
from .engine import CacheConfig  # noqa: F401
from .engine import CacheStats  # noqa: F401
from .engine import CachingHirEngine  # noqa: F401
from .engine import collect_module_codes  # noqa: F401
from .engine import preload_modules  # noqa: F401
from .engine import register_engine  # noqa: F401
from .epoch import compute_epoch  # noqa: F401
from .epoch import current_epoch  # noqa: F401
from .keys import VariantSpec  # noqa: F401
from .keys import code_digest  # noqa: F401
from .keys import code_key_hex  # noqa: F401
from .loader import LoadedCode  # noqa: F401
from .loader import LoadError  # noqa: F401
from .loader import materialize_artifact  # noqa: F401
from .loader import patch_arm64_text  # noqa: F401
from .reloc import UncacheableError  # noqa: F401
from .reloc import compile_relocatable  # noqa: F401
from .store import DiskCacheStore  # noqa: F401
from .stubs_cache import CachingSymbolTable  # noqa: F401
from .stubs_cache import ensure_cached_entry_stubs  # noqa: F401
from .stubs_cache import ensure_cached_ll_stub  # noqa: F401
