import dataclasses as dc
import enum
import typing as ta

from omcore import marshal as msh


class Kind(enum.Enum):
    A = 'a'
    B = 'b'


@dc.dataclass(frozen=True)
class Item:
    sku: str
    qty: int
    price: float
    kind: Kind = Kind.A
    tags: ta.Sequence[str] = ()


@dc.dataclass(frozen=True)
class Order:
    id: int
    customer: str
    items: ta.Sequence[Item]
    notes: str | None = None
    meta: ta.Mapping[str, int] = dc.field(default_factory=dict)


def make_work() -> ta.Callable[[int], list[tuple[int, int, str, float, str]]]:
    orders = [
        Order(
            i,
            f'customer{i}',
            [Item(f'sku{j}', j, j * 1.5, Kind.B if j % 2 else Kind.A, ('t', 'u')) for j in range(5)],
            'note' if i % 2 else None,
            {'a': i},
        )
        for i in range(12)
    ]

    def work(n: int) -> list[tuple[int, int, str, float, str]]:
        out = []
        for i in range(n):
            o = orders[i % len(orders)]
            m: ta.Any = msh.marshal(o)
            u = msh.unmarshal(m, Order)
            out.append((m['id'], len(m['items']), u.customer, u.items[-1].price, u.items[0].kind.name))
        return out

    return work
