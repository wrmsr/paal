"""Pydantic v2 models and async FastAPI dependencies for `fastapi:asgi` (module-level for clean Vault qualnames)."""
import dataclasses as dc
import typing as ta

from fastapi import Depends  # type: ignore[import-not-found]
from fastapi import FastAPI
from fastapi import Header
from fastapi import HTTPException
from fastapi import Query
from pydantic import BaseModel  # type: ignore[import-not-found]
from pydantic import Field


##


@dc.dataclass(frozen=True, slots=True)
class Viewer:
    shop: str
    customer: str


class Item(BaseModel):
    sku: str
    count: int = Field(ge=1, le=50)


class Cart(BaseModel):
    items: list[Item] = Field(min_length=1)
    coupon: str | None = None


class Quote(BaseModel):
    shop: str
    customer: str
    units: int
    cents: int


class Order(BaseModel):
    id: int
    status: str
    items: list[Item]


class Page(BaseModel):
    shop: str
    customer: str
    orders: list[Order]


PRICES: ta.Mapping[str, int] = frozendict({
    'A': 125,
    'B': 350,
    'C': 425,
})

ORDERS: ta.Mapping[int, dict[str, ta.Any]] = frozendict({
    i: {
        'id': i,
        'status': 'paid' if i % 2 else 'new',
        'items': [{'sku': 'A', 'count': i}, {'sku': 'B', 'count': 1}],
        'internal_notes': 'must be filtered by the response model',
    }
    for i in range(1, 17)
})


async def get_shop(x_shop: ta.Annotated[str, Header()]) -> str:
    if x_shop != 'west':
        raise HTTPException(404, 'unknown shop')
    return x_shop


async def get_viewer(
        shop: ta.Annotated[str, Depends(get_shop)],
        authorization: ta.Annotated[str, Header()],
) -> Viewer:
    if authorization != 'Bearer demo':
        raise HTTPException(401, 'invalid token')
    return Viewer(shop, 'alice')


User: ta.TypeAlias = ta.Annotated[Viewer, Depends(get_viewer)]


def build_app() -> ta.Any:
    app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)

    @app.get('/orders/{order_id}', response_model=Order)
    async def order_detail(order_id: int, viewer: User) -> dict[str, ta.Any]:
        if order_id not in ORDERS:
            raise HTTPException(404, 'unknown order')
        return ORDERS[order_id]

    @app.get('/orders', response_model=Page)
    async def orders(
            viewer: User,
            status: str,
            limit: ta.Annotated[int, Query(ge=1, le=8)] = 4,
    ) -> dict[str, ta.Any]:
        rows = [o for o in ORDERS.values() if o['status'] == status]
        return {'shop': viewer.shop, 'customer': viewer.customer, 'orders': rows[:limit]}

    @app.post('/quotes', response_model=Quote, status_code=201)
    async def quote(cart: Cart, viewer: User) -> Quote:
        units = sum(item.count for item in cart.items)
        cents = sum(PRICES[item.sku] * item.count for item in cart.items)
        if cart.coupon == 'WELCOME':
            cents -= 100
        return Quote(shop=viewer.shop, customer=viewer.customer, units=units, cents=cents)

    return app
