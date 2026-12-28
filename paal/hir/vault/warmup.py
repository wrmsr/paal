"""Lazy clean-thread warmup for `paal/hir/vault` AOT matchers (keeps `vault` out of eager `paal` imports)."""
import threading
import typing as ta


##


_WARM_LOCK = threading.Lock()
_WARMED_VAULT = threading.Event()


def warm_vault(*, run_clean: ta.Callable[[ta.Callable[[], ta.Any]], ta.Any] | None = None) -> None:
    """
    Materialize all `paal/hir/vault` prebuilt AOT matchers once on the clean thread so ephemeral `paal-scratch`
    worker threads never lazily import matcher modules onto their disposable mimalloc heaps.
    """

    if _WARMED_VAULT.is_set():
        return
    with _WARM_LOCK:
        if _WARMED_VAULT.is_set():
            return

        def _do_warm() -> None:
            from ...llpy import compiler as _llpy_compiler  # noqa: F401, PLC0415
            from ...llpy.lib import typechecks as _llpy_typechecks  # noqa: F401, PLC0415
            from ...mir.backend import _ensure_backend_loaded  # noqa: PLC0415
            from ...targets import get_native_target  # noqa: PLC0415

            # CodeBuffer.finish can inline Relocation.shifted. Resolve its lazy global on the clean
            # thread before the vault checks the watched module dict.
            from ...utils.dataclasses import replace_ as _replace  # noqa: F401, PLC0415
            from . import compact as _compact  # noqa: F401, PLC0415
            from . import loader as _loader  # noqa: PLC0415
            from . import profiles as _profiles  # noqa: F401, PLC0415
            from . import refs as _refs  # noqa: PLC0415
            from . import stubs_cache as _stubs_cache  # noqa: F401, PLC0415
            from . import validation as _validation  # noqa: PLC0415
            from .analyzerules import default_analyze_op_matcher  # noqa: PLC0415
            from .epoch import current_epoch  # noqa: PLC0415
            from .flowtypes import default_flow_type_matcher  # noqa: PLC0415
            from .refrules import default_ref_resolver_matcher  # noqa: PLC0415
            from .slotrules import default_patch_slot_matcher  # noqa: PLC0415
            from .validrules import default_validation_matcher  # noqa: PLC0415

            _ensure_backend_loaded(get_native_target().arch)
            current_epoch()
            _refs._REF_MATCHER = default_ref_resolver_matcher()  # noqa: SLF001
            _validation._VALIDATION_MATCHER = default_validation_matcher()  # noqa: SLF001
            _loader._SLOT_MATCHER = default_patch_slot_matcher()  # noqa: SLF001
            default_flow_type_matcher()
            default_analyze_op_matcher()

        if run_clean is not None:
            run_clean(_do_warm)
        else:
            _do_warm()
        _WARMED_VAULT.set()
