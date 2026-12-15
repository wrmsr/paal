import errno
import socket
import typing as ta

from omcore.http.pipelines.requests import IoPipelineHttpRequestHead
from omcore.http.pipelines.requests import IoPipelineHttpRequestObject
from omcore.http.pipelines.responses import FullIoPipelineHttpResponse
from omcore.http.pipelines.servers.requests import IoPipelineHttpRequestDecoder
from omcore.http.pipelines.servers.responses import IoPipelineHttpResponseEncoder
from omcore.io.pipelines.core import IoPipeline
from omcore.io.pipelines.core import IoPipelineHandler
from omcore.io.pipelines.core import IoPipelineHandlerContext
from omcore.io.pipelines.drivers.sync.sockets import SocketSyncIoPipelineDriver


class PingHandler(IoPipelineHandler):
    def inbound(self, ctx: IoPipelineHandlerContext, msg: ta.Any) -> None:
        if not isinstance(msg, IoPipelineHttpRequestHead):
            if not isinstance(msg, IoPipelineHttpRequestObject):
                ctx.feed_in(msg)
            return

        if msg.method == 'GET' and msg.target == '/ping':
            ctx.feed_out(FullIoPipelineHttpResponse.simple(
                status=200,
                body=b'pong',
            ))

        else:
            ctx.feed_out(FullIoPipelineHttpResponse.simple(
                status=404,
                body=b'not found',
            ))

        ctx.feed_final_output()


def build_http_ping_spec() -> IoPipeline.Spec:
    return IoPipeline.Spec([
        IoPipelineHttpRequestDecoder(),
        IoPipelineHttpResponseEncoder(),
        PingHandler(),
    ])


def serve_ping(
        *,
        host: str = '127.0.0.1',
        port: int = 8087,
) -> None:
    def _handle_client(conn: socket.socket, addr: ta.Any) -> None:  # noqa
        try:
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        except OSError as e:
            if e.errno != errno.ENOPROTOOPT:
                raise

        drv = SocketSyncIoPipelineDriver(
            build_http_ping_spec(),
            conn,
        )

        drv.loop_until_done()

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as server:
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        server.bind((host, port))
        server.listen()

        while True:
            conn, addr = server.accept()
            _handle_client(conn, addr)


REQUESTS = (
    b'GET /ping HTTP/1.1\r\nHost: x\r\n\r\n',
    b'GET /nope HTTP/1.1\r\nHost: x\r\n\r\n',
    b'POST /ping HTTP/1.1\r\nHost: x\r\nContent-Length: 3\r\n\r\nabc',
)


def one(request: bytes) -> bytes:
    client, conn = socket.socketpair()
    try:
        client.sendall(request)
        client.shutdown(socket.SHUT_WR)
        SocketSyncIoPipelineDriver(build_http_ping_spec(), conn).loop_until_done()
        conn.close()
        out = []
        while chunk := client.recv(65536):
            out.append(chunk)
        return b''.join(out)
    finally:
        client.close()
        conn.close()


def work(n: int) -> list[bytes]:
    responses = []
    for i in range(n):
        responses.append(one(REQUESTS[i % len(REQUESTS)]))
    return responses
