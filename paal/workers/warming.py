"""Runtime bridge wiring `paal.workers.threads` scratch-thread deferral into `paal.asm.warming`."""
import typing as ta

from .threads import defer_clean_warm
from .threads import is_scratch_thread


##


_INSTALLED = False


def ensure_asm_cache_warmer() -> None:
    """Install the scratch-thread `CacheWarmer` hook into `paal.asm.warming` once (lazy on backend load)."""

    global _INSTALLED  # noqa: PLW0603
    if _INSTALLED:
        return

    from ..asm.warming import CacheWarmer  # noqa: PLC0415
    from ..asm.warming import set_cache_warmer  # noqa: PLC0415

    class _ScratchCacheWarmer(CacheWarmer):
        def should_defer(self) -> bool:
            return is_scratch_thread()

        def defer(self, fn: ta.Callable[..., None], *args: ta.Any) -> None:
            defer_clean_warm(fn, *args)

    set_cache_warmer(_ScratchCacheWarmer())
    _INSTALLED = True
