"""Django views, forms, and URL configuration for `django:portal` (imported after `django.setup()`)."""
import dataclasses as dc
import typing as ta

from django import forms  # type: ignore[import-not-found]
from django.http import Http404  # type: ignore[import-not-found]
from django.http import JsonResponse
from django.shortcuts import render  # type: ignore[import-not-found]
from django.urls import path  # type: ignore[import-not-found]
from django.views import View  # type: ignore[import-not-found]
from django.views.decorators.http import require_POST  # type: ignore[import-not-found]


##


@dc.dataclass(frozen=True)
class Line:
    sku: str
    qty: int
    cents: int


@dc.dataclass(frozen=True)
class Order:
    pk: int
    customer: str
    open: bool
    items: tuple[Line, ...]

    @property
    def total(self) -> int:
        return sum(i.qty * i.cents for i in self.items)


ORDERS: ta.Mapping[int, Order] = frozendict({
    k: Order(
        k,
        f'A & B <{k}>',
        bool(k % 3),
        tuple(
            Line(f'SKU-{k}-{j}', j + 1, 100 * k + j)
            for j in range(1 + k % 5)
        ),
    )
    for k in range(1, 41)
})


def tenant_middleware(get_response: ta.Callable[[ta.Any], ta.Any]) -> ta.Callable[[ta.Any], ta.Any]:
    def dispatch(request: ta.Any) -> ta.Any:
        tenant = request.headers.get('X-Tenant')
        if tenant != 'demo':
            return JsonResponse({'error': 'forbidden'}, status=403)
        request.tenant = tenant
        response = get_response(request)
        response['X-Tenant'] = tenant
        return response

    return dispatch


def dashboard(request: ta.Any) -> ta.Any:
    page = int(request.GET['page'])
    start = 8 * (page - 1)
    return render(
        request,
        'orders.html',
        {
            'heading': f'{request.tenant} page {page}',
            'orders': list(ORDERS.values())[start:start + 8],
        },
    )


def lookup(pk: int) -> Order:
    if pk not in ORDERS:
        raise Http404
    return ORDERS[pk]


class Detail(View):
    def get(self, request: ta.Any, pk: int) -> ta.Any:
        order = lookup(pk)
        return render(request, 'detail.html', {'heading': order.customer, 'order': order})


def api_order(request: ta.Any, pk: int) -> ta.Any:
    order = lookup(pk)
    return JsonResponse({
        'order': pk,
        'customer': order.customer,
        'total': order.total,
        'items': [{'sku': i.sku, 'qty': i.qty} for i in order.items],
    })


class QuoteForm(forms.Form):
    sku = forms.RegexField(r'^SKU-[0-9]+-[0-9]+$')
    qty = forms.IntegerField(min_value=1, max_value=250)
    method = forms.ChoiceField(choices=[('priority', 'Priority'), ('ground', 'Ground')])


@require_POST
def quote(request: ta.Any) -> ta.Any:
    form = QuoteForm(request.POST)
    if not form.is_valid():
        return JsonResponse({'invalid': list(form.errors)}, status=400)
    values = form.cleaned_data
    base = 900 if values['method'] == 'priority' else 300
    return JsonResponse({'sku': values['sku'], 'shipping': base + 25 * values['qty']})


def handler404(request: ta.Any, exception: BaseException) -> ta.Any:
    return JsonResponse({'error': 'missing'}, status=404)


urlpatterns = [
    path('orders/', dashboard),
    path('orders/<int:pk>/', Detail.as_view(), name='order'),
    path('api/orders/<int:pk>/', api_order),
    path('quote/', quote),
]
