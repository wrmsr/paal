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
