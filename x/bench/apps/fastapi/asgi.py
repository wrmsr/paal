"""
In-process FastAPI 0.170.1 direct-ASGI order service benchmark (`fa1`).

One cycle of `work(24)` runs a fixed mix of 24 serial ASGI requests on a reused `asyncio` event loop: nested async
dependencies (`get_shop` -> `get_viewer`), header/path/query validation, Pydantic v2 nested POST validation and
response-model filtering, 12 detail GETs, 6 list GETs, 3 POST quotes, and one each 401, 404, and 422. No sockets or
worker pool.
"""
import asyncio
import json
import typing as ta

from ..types import WorkloadUnit


##


def _request(
        path: str,
        query: bytes = b'',
        body: bytes = b'',
        *,
        authorized: bool = True,
        status: int = 200,
) -> tuple[dict[str, ta.Any], bytes, int]:
    headers: list[tuple[bytes, bytes]] = [
        (b'host', b'store.test'),
        (b'authorization', b'Bearer demo' if authorized else b'Bearer other'),
        (b'x-shop', b'west'),
    ]
    if body:
        headers.extend([
            (b'content-type', b'application/json'),
            (b'content-length', str(len(body)).encode()),
        ])
    scope: dict[str, ta.Any] = {
        'type': 'http',
        'asgi': {'version': '3.0', 'spec_version': '2.4'},
        'http_version': '1.1',
        'scheme': 'http',
        'method': 'POST' if body else 'GET',
        'path': path,
        'raw_path': path.encode(),
        'query_string': query,
        'root_path': '',
        'headers': headers,
        'client': ('127.0.0.1', 53100),
        'server': ('store.test', 80),
    }
    return (scope, body, status)


def _mix() -> tuple[tuple[dict[str, ta.Any], bytes, int], ...]:
    requests: list[tuple[dict[str, ta.Any], bytes, int]] = []
    for k in range(3):
        cart = {'items': [{'sku': 'A', 'count': k + 1}, {'sku': 'C', 'count': 2}], 'coupon': 'WELCOME'}
        requests.extend([
            _request(f'/orders/{4 * k + 1}'),
            _request('/orders', b'status=new&limit=3'),
            _request(f'/orders/{4 * k + 2}'),
            _request('/quotes', body=json.dumps(cart).encode(), status=201),
            _request(f'/orders/{4 * k + 3}'),
            _request('/orders', b'status=paid&limit=4'),
            _request(f'/orders/{4 * k + 4}'),
        ])
        error_req = (
            _request('/orders/999', status=404),
            _request('/orders/1', authorized=False, status=401),
            _request('/quotes', body=b'{"items":[{"sku":"B","count":0}]}', status=422),
        )[k]
        requests.append(error_req)
    return tuple(requests)


async def _issue(
        app: ta.Any,
        template: dict[str, ta.Any],
        body: bytes,
        expected: int,
) -> tuple[int, bytes]:
    # FastAPI mutates the top-level scope and Starlette can replace scope['headers'].
    scope = template.copy()
    scope['headers'] = template['headers'].copy()
    messages: list[dict[str, ta.Any]] = []
    consumed = False

    async def receive() -> dict[str, ta.Any]:
        nonlocal consumed
        if consumed:
            return {'type': 'http.disconnect'}
        consumed = True
        return {'type': 'http.request', 'body': body, 'more_body': False}

    async def send(message: dict[str, ta.Any]) -> None:
        messages.append(message)

    await app(scope, receive, send)
    start, response = messages
    status = int(start['status'])
    if status != expected or response.get('more_body'):
        raise AssertionError((scope['path'], expected, messages))
    return (status, bytes(response['body']))


def check_result(result: ta.Sequence[tuple[int, bytes]]) -> None:
    """Validate all 24 serialized JSON responses produced by `work(24)`."""

    def public_order(i: int) -> dict[str, ta.Any]:
        return {
            'id': i,
            'status': 'paid' if i % 2 else 'new',
            'items': [{'sku': 'A', 'count': i}, {'sku': 'B', 'count': 1}],
        }

    if len(result) != 24:
        raise AssertionError(f'expected 24 FastAPI responses, got {len(result)}')
    for k in range(3):
        data = [json.loads(body) for _, body in result[8 * k:8 * k + 8]]
        if [data[i] for i in (0, 2, 4, 6)] != [public_order(i) for i in range(4 * k + 1, 4 * k + 5)]:
            raise AssertionError(('detail mismatch', k, data))
        for idx, ids in [(1, (2, 4, 6)), (5, (1, 3, 5, 7))]:
            expected_page = {'shop': 'west', 'customer': 'alice', 'orders': [public_order(i) for i in ids]}
            if data[idx] != expected_page:
                raise AssertionError(('page mismatch', k, idx, data[idx]))
        expected_quote = {'shop': 'west', 'customer': 'alice', 'units': k + 3, 'cents': 875 + 125 * k}
        if data[3] != expected_quote:
            raise AssertionError(('quote mismatch', k, data[3]))
        if k == 2:
            err0 = data[7]['detail'][0]
            if err0['loc'] != ['body', 'items', 0, 'count'] or err0['type'] != 'greater_than_equal':
                raise AssertionError(('422 mismatch', err0))
        else:
            expected_err = {'detail': ('unknown order', 'invalid token')[k]}
            if data[7] != expected_err:
                raise AssertionError(('error mismatch', k, data[7]))


def make_work() -> tuple[ta.Callable[[int], list[tuple[int, bytes]]], ta.Callable[[], None]]:
    """Construct the FastAPI app and reusable event loop, returning `(work, close)`."""

    from . import models  # noqa: PLC0415

    app = models.build_app()
    requests = _mix()
    loop = asyncio.new_event_loop()

    async def batch(n: int) -> list[tuple[int, bytes]]:
        return [await _issue(app, *requests[i % len(requests)]) for i in range(n)]

    def work(n: int) -> list[tuple[int, bytes]]:
        return loop.run_until_complete(batch(n))

    return (work, loop.close)


def build_workloads(
        *,
        server_mask: ta.Sequence[int] = (),
        restore_mask: ta.Sequence[int] = (),
) -> tuple[WorkloadUnit, ...]:
    work, close = make_work()
    return (
        WorkloadUnit(
            label='fastapi',
            fn=work,
            arg=24,
            units=24,
            close=close,
            check=check_result,
        ),
    )


def _main() -> None:
    fn, close = make_work()
    try:
        baseline = fn(24)
        check_result(baseline)
        if fn(24) != baseline:
            raise RuntimeError('non-deterministic FastAPI ASGI response')
        print(f'fastapi:asgi ok ({len(baseline)} checked requests)')
    finally:
        close()


if __name__ == '__main__':
    _main()
