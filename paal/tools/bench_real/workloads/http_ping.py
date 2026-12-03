import socket

from x import http_server_ping_sync as server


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
        server.SocketSyncIoPipelineDriver(server.build_http_ping_spec(), conn).loop_until_done()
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
