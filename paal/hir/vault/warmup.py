"""Lazy clean-thread warmup for `paal/hir/vault` pregen matchers (keeps load path free of compiler imports)."""
import threading
import typing as ta


##


_WARM_LOCK = threading.Lock()
_WARMED_LOADER = threading.Event()
_WARMED_COMPILER = threading.Event()
_WARMED_BACKEND = threading.Event()


def warm_vault_loader(*, run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None) -> None:
    """
    Materialize Vault's load-path pregen matchers (`refrules`, `validrules`, `slotrules`) and epoch once on the clean
    thread without importing any compiler modules (`qbe`, `asm`, `mir`, `llpy`, `hir.ir.ops`, `analyzerules`).
    """

    if _WARMED_LOADER.is_set():
        return

    # Acquire `_WARM_LOCK` inside the clean-thread callback (never across `run_clean`) because `try_load_clean`
    # calls `warm_vault_loader()` directly on the clean thread.
    def _do_warm_loader() -> None:
        with _WARM_LOCK:
            if _WARMED_LOADER.is_set():
                return
            from ...llpy import rtconsts as _rtconsts  # noqa: F401, PLC0415
            from . import loader as _loader  # noqa: PLC0415
            from . import profiles as _profiles  # noqa: F401, PLC0415
            from . import refs as _refs  # noqa: PLC0415
            from . import stubs_cache as _stubs_cache  # noqa: F401, PLC0415
            from . import validation as _validation  # noqa: PLC0415
            from .epoch import current_epoch  # noqa: PLC0415
            from .refrules import default_ref_resolver_matcher  # noqa: PLC0415
            from .slotrules import default_patch_slot_matcher  # noqa: PLC0415
            from .validrules import default_validation_matcher  # noqa: PLC0415

            current_epoch()
            _refs._REF_MATCHER = default_ref_resolver_matcher()  # noqa: SLF001
            _validation._VALIDATION_MATCHER = default_validation_matcher()  # noqa: SLF001
            _loader._SLOT_MATCHER = default_patch_slot_matcher()  # noqa: SLF001
            _WARMED_LOADER.set()

    if run_clean is not None:
        run_clean(_do_warm_loader)
    else:
        _do_warm_loader()


def warm_vault_compiler(
        *,
        run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None,
        include_backend: bool = True,
) -> None:
    """
    Materialize Vault's compile-path pregen matchers (`analyzerules`, `flowtypes`), `llpy` helpers, and optionally the
    in-process QBE+ASM backend (`_ensure_backend_loaded`) once on the clean thread.
    """

    warm_vault_loader(run_clean=run_clean)
    if _WARMED_COMPILER.is_set() and (not include_backend or _WARMED_BACKEND.is_set()):
        return

    def _do_warm_compiler() -> None:
        with _WARM_LOCK:
            if _WARMED_COMPILER.is_set() and (not include_backend or _WARMED_BACKEND.is_set()):
                return
            if not _WARMED_COMPILER.is_set():
                from ...llpy import compiler as _llpy_compiler  # noqa: F401, PLC0415
                from ...llpy.lib import typechecks as _llpy_typechecks  # noqa: F401, PLC0415

                # CodeBuffer.finish can inline Relocation.shifted. Resolve its lazy global on the clean
                # thread before the vault checks the watched module dict.
                from ...utils.dataclasses import replace_ as _replace  # noqa: F401, PLC0415
                from . import compact as _compact  # noqa: F401, PLC0415
                from . import reloc as _reloc  # noqa: F401, PLC0415
                from . import reloccommon as _reloccommon  # noqa: F401, PLC0415
                from . import worker as _worker  # noqa: PLC0415
                from .analyzerules import default_analyze_op_matcher  # noqa: PLC0415
                from .flowtypes import default_flow_type_matcher  # noqa: PLC0415

                # Materialize worker.py's lightweight lazy imports on `paal-clean` (zero non-lite backend imports).
                _ = (_worker.MirFunction, _worker.StageResult, _worker.QbeDieError, _worker.StackMapLoc)
                default_flow_type_matcher()
                default_analyze_op_matcher()
                _WARMED_COMPILER.set()
            if include_backend and not _WARMED_BACKEND.is_set():
                from ...llpy.preserve import warm_preserve as _warm_preserve  # noqa: PLC0415
                from ...mir.backend import _ensure_backend_loaded  # noqa: PLC0415
                from ...symbols import _get_resolve_preserve  # noqa: PLC0415
                from ...targets import get_native_target  # noqa: PLC0415
                from .mirrewrite import _warm_inproc_backend  # noqa: PLC0415

                arch = get_native_target().arch
                _ensure_backend_loaded(arch)
                _warm_inproc_backend(arch)
                _warm_preserve(arch)
                _get_resolve_preserve()
                _WARMED_BACKEND.set()

    if run_clean is not None:
        run_clean(_do_warm_compiler)
    else:
        _do_warm_compiler()


def warm_vault(*, run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None) -> None:
    """Warm both load-path and compile-path Vault matchers on the clean thread."""

    warm_vault_compiler(run_clean=run_clean, include_backend=True)
