"""
Drive the handler and pipeline from omcore/http/pipelines/servers/tests/demos/http_server_sha1.py over a socket pair.
The omcore wheel omits the demo module.
"""
import asyncio
import hashlib
import random
import socket
import typing as ta

from omcore.http.pipelines.requests import IoPipelineHttpRequestAborted
from omcore.http.pipelines.requests import IoPipelineHttpRequestBodyData
from omcore.http.pipelines.requests import IoPipelineHttpRequestEnd
from omcore.http.pipelines.requests import IoPipelineHttpRequestHead
from omcore.http.pipelines.responses import FullIoPipelineHttpResponse
from omcore.http.pipelines.servers.requests import IoPipelineHttpRequestDecoder
from omcore.http.pipelines.servers.responses import IoPipelineHttpResponseEncoder
from omcore.io.pipelines.core import IoPipeline
from omcore.io.pipelines.core import IoPipelineHandler
from omcore.io.pipelines.core import IoPipelineHandlerContext
from omcore.io.pipelines.drivers.asyncio.streams import PollAsyncioStreamIoPipelineDriver
from omcore.io.pipelines.flow.stub import StubIoPipelineFlowService
from omcore.io.streambufs.utils import ByteStreamBuffers


##


class Sha1Handler(IoPipelineHandler):
    """
    Handles:
      POST /sha1

    Reads the request body as a stream of HttpContentChunk and computes SHA1 incrementally. On DecodedHttpRequestEnd,
    responds with hex digest and closes.

    If the peer disconnects partway through upload (HttpRequestAborted), it closes quietly.
    """

    def __init__(self) -> None:
        super().__init__()

        self._active = False
        self._h: ta.Any = None  # hashlib object

    def inbound(self, ctx: IoPipelineHandlerContext, msg: ta.Any) -> None:
        if isinstance(msg, IoPipelineHttpRequestHead):
            if msg.method.upper() == 'POST' and msg.target.split('?', 1)[0] == '/sha1':
                self._active = True
                self._h = hashlib.sha1()  # noqa

            else:
                # Not our endpoint; reply 404 and close.
                ctx.feed_out(FullIoPipelineHttpResponse.simple(
                    status=404,
                    body=b'not found',
                ))

                ctx.feed_final_output()

            return

        if isinstance(msg, IoPipelineHttpRequestBodyData):
            if self._active and self._h is not None:
                for mv in ByteStreamBuffers.iter_segments(msg.data):
                    self._h.update(mv)

            return

        if isinstance(msg, IoPipelineHttpRequestEnd):
            if self._active and self._h is not None:
                hexd = self._h.hexdigest().encode('ascii')

                ctx.feed_out(FullIoPipelineHttpResponse.simple(
                    body=hexd,
                ))

                ctx.feed_final_output()

                self._active = False
                self._h = None

            return

        if isinstance(msg, IoPipelineHttpRequestAborted):
            # Graceful: nothing to do, just close and drop state.
            self._active = False
            self._h = None

            ctx.feed_final_output()

            return

        ctx.feed_in(msg)


def build_http_sha1_spec() -> IoPipeline.Spec:
    return IoPipeline.Spec(
        [
            IoPipelineHttpRequestDecoder(),
            IoPipelineHttpResponseEncoder(),
            Sha1Handler(),
        ],

        services=[
            StubIoPipelineFlowService(auto_read=True),
        ],
    )


# Random(513), 1,600 successive 64 KiB randbytes calls.
_EXPECTED = b'710ef2d3c1819a7ee1184742aa3b199766efec92'


async def _upload(chunks: tuple[bytes, ...]) -> bytes:
    client, server = socket.socketpair()
    with client, server:
        client.setblocking(False)
        reader, writer = await asyncio.open_connection(sock=server)
        loop = asyncio.get_running_loop()
        try:
            async with asyncio.TaskGroup() as tasks:
                driver = PollAsyncioStreamIoPipelineDriver(build_http_sha1_spec(), reader, writer)
                tasks.create_task(driver.loop_until_done())
                size = len(chunks) * len(chunks[0])
                header = f'POST /sha1 HTTP/1.1\r\nHost: x\r\nContent-Length: {size}\r\n\r\n'
                await loop.sock_sendall(client, header.encode('ascii'))
                for chunk in chunks:
                    await loop.sock_sendall(client, chunk)
                response = bytearray()
                while data := await loop.sock_recv(client, 4096):
                    response.extend(data)
        finally:
            writer.close()
            await writer.wait_closed()
    head, _, body = bytes(response).partition(b'\r\n\r\n')
    if head.partition(b'\r\n')[0] != b'HTTP/1.1 200 OK' or body != _EXPECTED:
        raise ValueError(f'unexpected SHA-1 response: {response!r}')
    return body


def make_work() -> ta.Callable[[int], list[bytes]]:
    rng = random.Random(513)
    chunks = tuple(rng.randbytes(64 * 1024) for _ in range(1600))

    def work(n: int) -> list[bytes]:
        return [asyncio.run(_upload(chunks)) for _ in range(n)]

    return work
