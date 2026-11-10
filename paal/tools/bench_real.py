"""
Real code (docs/48): programs paal does not shape, run as written. The first is x/http_server_ping_sync.py - a
synchronous HTTP server on omcore's pipeline I/O stack (a dev dependency, for these targets only: paal itself has none).
Its workload drives the server's own pipeline over in-process socket pairs: each request is written to one end, the
other end's driver decodes it, routes it, encodes the response and closes - the server's whole per-connection path,
without a listening socket or another thread.

    python -m paal.tools.bench real [workload ...]

Empty when omcore is not installed (the suite and its test skip).
"""
import importlib.util
import typing as ta


##


_HTTP_PING = """
import socket

from x import http_server_ping_sync as server

REQUESTS = (
    b'GET /ping HTTP/1.1\\r\\nHost: x\\r\\n\\r\\n',
    b'GET /nope HTTP/1.1\\r\\nHost: x\\r\\n\\r\\n',
    b'POST /ping HTTP/1.1\\r\\nHost: x\\r\\nContent-Length: 3\\r\\n\\r\\nabc',
)

def one(request):
    client, conn = socket.socketpair()
    try:
        client.sendall(request)
        client.shutdown(socket.SHUT_WR)
        server.SocketSyncIoPipelineDriver(server.build_http_ping_spec(), conn).loop_until_done()
        conn.close()
        out = []
        while chunk := client.recv(65536):
            out.append(chunk)
        return b''.join(out)
    finally:
        client.close()
        conn.close()

def work(n):
    responses = []
    for i in range(n):
        responses.append(one(REQUESTS[i % len(REQUESTS)]))
    return responses
"""


def _available() -> bool:
    try:
        return importlib.util.find_spec('omcore') is not None and importlib.util.find_spec('x') is not None
    except (ImportError, ValueError):
        return False


REAL_WORKLOADS: dict[str, tuple[str, ta.Any]] = {
    'http_ping': (_HTTP_PING, 30),
} if _available() else {}


##


def picture(name: str = 'http_ping', *, rounds: int = 20, warm_s: float = 60.0, top: int = 20) -> None:
    """
    Where a real program's time goes (docs/49): its hottest functions by self time in the interpreter (a cProfile),
    then the tier each one reached after `warm_s` seconds under the JIT.

        python -m paal.tools.bench_real picture [workload]
    """

    import cProfile  # noqa: PLC0415
    import pstats  # noqa: PLC0415
    import time  # noqa: PLC0415

    from ..runtime import _RUNTIME  # noqa: PLC0415
    from ..testing import jit_session  # noqa: PLC0415
    from ..testing import wait_jit_idle  # noqa: PLC0415
    from .bench import _make  # noqa: PLC0415

    src, arg = REAL_WORKLOADS[name]
    fn, a = _make(src, arg)
    for _ in range(3):
        fn(a)
    pr = cProfile.Profile()
    pr.enable()
    for _ in range(rounds):
        fn(a)
    pr.disable()
    rows = []
    total = 0.0
    stats = pstats.Stats(pr).stats  # type: ignore[attr-defined]
    for (file, line, func), (_cc, nc, tt, _ct, _callers) in stats.items():
        total += tt
        rows.append((tt, nc, file.rsplit('/', 1)[-1], line, func))
    rows.sort(reverse=True)
    rows = rows[:top]
    print(f'{name}: {total * 1e6 / rounds / a:.0f} us self time per unit in the interpreter (cProfile-inflated)')
    print(f'{"self":>6} {"calls/unit":>10}  function')
    for tt, nc, file, line, func in rows:
        print(f'{tt / total * 100:5.1f}% {nc / rounds / a:10.1f}  {file}:{line} {func}')

    with jit_session(threshold=20, specialize=True):
        end = time.monotonic() + warm_s
        while time.monotonic() < end:
            fn(a)
        idle = wait_jit_idle(timeout=30.0)
        tiers: dict[tuple[str, int], str | None] = {}
        for ref, md in list(_RUNTIME._compiled_metadata._entries.values()):  # noqa: SLF001
            code = ref()
            if code is not None:
                tiers[(code.co_filename.rsplit('/', 1)[-1], code.co_firstlineno)] = (md or {}).get('kind')
        print(f'\nafter {warm_s:.0f} s under the JIT (queue {"idle" if idle else "still busy"}), the tier of each:')
        for tt, _nc, file, line, func in rows:
            print(f'{tt / total * 100:5.1f}% {tiers.get((file, line)) or "-":10}  {func}')


if __name__ == '__main__':
    import sys  # noqa: PLC0415

    if len(sys.argv) >= 2 and sys.argv[1] == 'picture':
        picture(*sys.argv[2:3])
    else:
        raise SystemExit('usage: python -m paal.tools.bench_real picture [workload]')
