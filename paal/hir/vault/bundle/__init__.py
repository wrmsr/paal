"""
Programmatic compiler hot-set discovery and portable wheel-bundle builder (`paal/hir/vault/bundle`).

Pipeline:
1. Hot-set discovery (`discover_hot_set`): profiles real optimizing compilations over a deterministic corpus and
   ranks hot compiler + vault functions.
2. Profiled portable compilation (`build_bundle`): trains and compiles the hot set at portable baseline CPU
   capabilities, pre-settling deopted sites and emitting one compacted `L1` `.pvpack` + JSON manifest.
3. Wheel injection (`inject_bundle_into_wheel`): inserts bundled packs into an existing `.whl` atomically.
"""
from .config import (
    BUNDLE_MANIFEST_FILENAME,
    DEFAULT_BUNDLE_PACKAGES,
    DEFAULT_CORPUS_MODULES,
    BundleConfig,
    BundleResult,
    DiscoveryResult,
    HotFuncEntry,
    ProgressCallback,
)

from .discovery import (
    discover_hot_set,
)

from .packing import (
    build_bundle,
    inject_bundle_into_wheel,
)
