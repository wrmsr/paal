"""
In-memory Django 6.1.4 order management portal benchmark (`dj1`).

One cycle of `work(24)` executes 24 synchronous Django test-client requests (21 successes and 3 distinct error paths:
400, 403, 404), exercising Security/Common/Clickjacking/custom tenant middleware, URL resolution, class-based views,
inherited cached locmem templates with includes and URL reversal, JSON API responses, and Form POST validation. No
database or sockets.
"""
import html
import json
import logging
import typing as ta

from ..types import WorkloadUnit


##


_TEMPLATES: ta.Mapping[str, str] = frozendict({
    'base.html': '<main><h1>{{ heading }}</h1>{% block body %}{% endblock %}</main>',
    'orders.html': (
        '{% extends "base.html" %}{% block body %}<ul>'
        '{% for order in orders %}{% include "row.html" %}{% endfor %}'
        '</ul>{% endblock %}'
    ),
    'row.html': (
        '<li><a href="{% url \'order\' order.pk %}">{{ order.customer }}</a>'
        '{% if order.open %}<b>Open</b>{% else %}Paid{% endif %}</li>'
    ),
    'detail.html': (
        '{% extends "base.html" %}{% block body %}<dl>'
        '{% for item in order.items %}<dt>{{ item.sku }}</dt><dd>{{ item.qty }}</dd>{% endfor %}'
        '</dl><strong>{{ order.total }}</strong>{% endblock %}'
    ),
})

_VIEWS_MODULE = f'{__package__}.views'


def _configure_django() -> None:
    import django  # type: ignore[import-not-found]  # noqa: PLC0415
    from django.conf import settings  # type: ignore[import-not-found]  # noqa: PLC0415

    if not settings.configured:
        settings.configure(
            SECRET_KEY='isolated-local-benchmark',  # noqa: S106
            ROOT_URLCONF=_VIEWS_MODULE,
            ALLOWED_HOSTS=['testserver'],
            USE_I18N=False,
            USE_TZ=False,
            LOGGING_CONFIG=None,
            MIDDLEWARE=[
                'django.middleware.security.SecurityMiddleware',
                'django.middleware.common.CommonMiddleware',
                'django.middleware.clickjacking.XFrameOptionsMiddleware',
                f'{_VIEWS_MODULE}.tenant_middleware',
            ],
            TEMPLATES=[{
                'BACKEND': 'django.template.backends.django.DjangoTemplates',
                'OPTIONS': {
                    'loaders': [(
                        'django.template.loaders.cached.Loader',
                        [('django.template.loaders.locmem.Loader', dict(_TEMPLATES))],
                    )],
                },
            }],
        )
    django.setup()
    logging.getLogger('django.request').setLevel(logging.CRITICAL)


def make_work() -> ta.Callable[[int], list[tuple[int, bytes]]]:
    """Configure Django once and return `work(n)` executing `n` checked portal requests."""

    _configure_django()

    from django.test import Client  # type: ignore[import-not-found]  # noqa: PLC0415

    from . import views  # noqa: PLC0415

    client = Client()
    steps: list[tuple[str, str | None, dict[str, str], tuple[int, bytes]]] = []

    def expect(
            url: str,
            status: int,
            content: str | dict[str, ta.Any],
            *,
            body: str | None = None,
            tenant: str = 'demo',
    ) -> None:
        payload = content.encode() if isinstance(content, str) else json.dumps(content).encode()
        steps.append((url, body, {'X-Tenant': tenant}, (status, payload)))

    for k in range(8):
        page = k % 5 + 1
        rows = ''.join(
            f'<li><a href="/orders/{pk}/">A &amp; B &lt;{pk}&gt;</a>'
            + ('<b>Open</b>' if pk % 3 else 'Paid')
            + '</li>'
            for pk in range(8 * (page - 1) + 1, 8 * page + 1)
        )
        expect(f'/orders/?page={page}', 200, f'<main><h1>demo page {page}</h1><ul>{rows}</ul></main>')
        if k < 6:
            order = views.ORDERS[2 + 7 * k]
            lines = ''.join(f'<dt>{i.sku}</dt><dd>{i.qty}</dd>' for i in order.items)
            total = sum(i.cents * i.qty for i in order.items)
            expect(
                f'/orders/{order.pk}/',
                200,
                f'<main><h1>{html.escape(order.customer)}</h1><dl>{lines}</dl><strong>{total}</strong></main>',
            )
        if k % 2 == 0:
            pk = 4 + 5 * k
            expect(
                f'/api/orders/{pk}/',
                200,
                {
                    'order': pk,
                    'customer': f'A & B <{pk}>',
                    'total': sum((100 * pk + j) * (j + 1) for j in range(5)),
                    'items': [{'sku': f'SKU-{pk}-{j}', 'qty': j + 1} for j in range(5)],
                },
            )
        if k in (1, 3, 5):
            method = 'priority' if k == 3 else 'ground'
            expect(
                '/quote/',
                200,
                {'sku': f'SKU-{k}-0', 'shipping': {1: 325, 3: 975, 5: 425}[k]},
                body=f'sku=SKU-{k}-0&qty={k}&method={method}',
            )

    expect('/quote/', 400, {'invalid': ['sku', 'qty', 'method']}, body='sku=oops&qty=0&method=bad')
    expect('/api/orders/5/', 403, {'error': 'forbidden'}, tenant='other')
    expect('/orders/404/', 404, {'error': 'missing'})
    if len(steps) != 24:
        raise RuntimeError(f'expected 24 Django portal steps, got {len(steps)}')

    def work(n: int) -> list[tuple[int, bytes]]:
        result: list[tuple[int, bytes]] = []
        for i in range(n):
            url, body, headers, expected = steps[i % 24]
            if body is None:
                response = client.get(url, headers=headers)
            else:
                response = client.post(
                    url,
                    body,
                    content_type='application/x-www-form-urlencoded',
                    headers=headers,
                )
            actual = (response.status_code, response.content)
            if actual != expected or response['X-Frame-Options'] != 'DENY':
                raise AssertionError((url, expected, actual))
            result.append(actual)
        return result

    return work


def build_workloads(
        *,
        server_mask: ta.Sequence[int] = (),
        restore_mask: ta.Sequence[int] = (),
) -> tuple[WorkloadUnit, ...]:
    work = make_work()
    return (
        WorkloadUnit(
            label='django',
            fn=work,
            arg=24,
            units=24,
        ),
    )


def _main() -> None:
    fn = make_work()
    baseline = fn(24)
    if fn(24) != baseline:
        raise RuntimeError('non-deterministic Django portal response')
    print(f'django:portal ok ({len(baseline)} checked requests)')


if __name__ == '__main__':
    _main()
