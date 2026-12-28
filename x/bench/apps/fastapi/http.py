"""
FastAPI + Uvicorn + HTTPX loopback benchmark (`web1`, pyperformance `bm_fastapi` parity).

Starts an ephemeral Uvicorn loopback server pinned to `server_mask` (when provided), then drives two iterations of 150
concurrent HTTPX GET requests per cycle from the foreground thread.
"""
import typing as ta

import paal

from ..cpu import set_affinity
from ..types import WorkloadUnit


##


class _LoopbackRunner:
    """Callable wrapper preserving the inner server/client timing from `bm_fastapi.bench_fastapi`."""

    __slots__ = ('_bm', '_url', 'inner')

    def __init__(self, bm: ta.Any, url: str) -> None:
        super().__init__()

        self._bm = bm
        self._url = url
        self.inner: float = 0.0

    def __call__(self, n: int) -> int:
        self.inner = float(self._bm.bench_fastapi(n, self._url))
        return int(n) * int(self._bm.CONCURRENCY)


def build_workloads(
        *,
        server_mask: ta.Sequence[int] = (),
        restore_mask: ta.Sequence[int] = (),
) -> tuple[WorkloadUnit, ...]:
    from benchmarks.bm_fastapi import run_benchmark as bm  # type: ignore[import-not-found]  # noqa: PLC0415

    if server_mask:
        set_affinity(server_mask)
    try:
        url = bm.setup_server()
    finally:
        if restore_mask:
            set_affinity(restore_mask)

    runner = _LoopbackRunner(bm, url)
    paal.disable_code(_LoopbackRunner.__call__)
    return (
        WorkloadUnit(
            label='fastapi_http',
            fn=runner,
            arg=2,
            units=2 * int(bm.CONCURRENCY),
            inner_duration_attr='inner',
        ),
    )


def _main() -> None:
    units = build_workloads()
    unit = units[0]
    got = unit.fn(1)
    if got <= 0:
        raise RuntimeError(f'unexpected fastapi:http count: {got}')
    print(f'fastapi:http ok ({got} requests, inner={getattr(unit.fn, "inner", 0.0):.3f}s)')


if __name__ == '__main__':
    _main()
