"""
Injectable cache-warming policy for lazy assembler lookup tables.

Keeps `paal.asm` independent of the outer runtime worker-thread layer: standalone callers populate lazy caches
immediately via `DirectCacheWarmer`, while the JIT runtime injects a deferred clean-thread warmer via
`set_cache_warmer` so ephemeral scratch threads never pin long-lived objects in global lookup tables.
"""
import abc
import typing as ta

from ..utils.abstract import Abstract


##


class CacheWarmer(Abstract):
    """Policy governing whether lazy lookup-table entries populate in-place or defer warmup."""

    @abc.abstractmethod
    def should_defer(self) -> bool:
        raise NotImplementedError

    @abc.abstractmethod
    def defer(self, fn: ta.Callable[..., None], *args: ta.Any) -> None:
        raise NotImplementedError


class DirectCacheWarmer(CacheWarmer):
    """Default standalone warmer: populate lazy caches immediately in-place."""

    def should_defer(self) -> bool:
        return False

    def defer(self, fn: ta.Callable[..., None], *args: ta.Any) -> None:
        fn(*args)


_DIRECT_WARMER = DirectCacheWarmer()
_DEFAULT_WARMER: CacheWarmer = _DIRECT_WARMER


def get_cache_warmer() -> CacheWarmer:
    return _DEFAULT_WARMER


def set_cache_warmer(warmer: CacheWarmer | None) -> CacheWarmer:
    global _DEFAULT_WARMER  # noqa: PLW0603
    prev = _DEFAULT_WARMER
    _DEFAULT_WARMER = warmer if warmer is not None else _DIRECT_WARMER
    return prev
