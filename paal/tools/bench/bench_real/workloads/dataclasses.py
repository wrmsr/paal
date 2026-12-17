"""Apply incoming adjustments to an inventory book of immutable keys, line items and mutable batches."""
from omcore import dataclasses as dc


@dc.dataclass(frozen=True, order=True)
@dc.extra_class_params(cache_hash=True)
class StockKey:
    aisle: int
    product: int


@dc.dataclass(frozen=True, kw_only=True)
class Line:
    key: StockKey
    units: int = dc.xfield(coerce=int, validate=lambda value: value > 0)
    price: int = dc.xfield(validate=lambda value: value >= 0)

    @property
    def cost(self) -> int:
        return self.price * self.units


@dc.dataclass(frozen=True, kw_only=True)
class DiscountLine(Line):
    rebate: int = 0

    @property
    def cost(self) -> int:
        return super().cost - self.rebate * self.units


@dc.dataclass()
class Batch:
    lines: list[Line] = dc.field(default_factory=list)
    totals: dict[StockKey, int] = dc.field(default_factory=dict)

    def receive(self, line: Line) -> None:
        self.lines.append(line)
        self.totals[line.key] = self.totals.get(line.key, 0) + line.cost


def _batch(offset: int) -> tuple[list[tuple[int, int, int]], int]:
    batch = Batch()
    for i in range(96):
        key = StockKey(i % 4, (i + offset) % 24)
        if i % 3:
            line = Line(key=key, units=str(i % 6 + 1), price=i + 20)  # type: ignore[arg-type]  # coerced on input
        else:
            line = DiscountLine(key=key, units=2, price=i + 20, rebate=5)
        batch.receive(line)
        batch.receive(dc.replace(line, units=line.units + 1))
    return [(k.aisle, k.product, batch.totals[k]) for k in sorted(batch.totals)], sum(x.cost for x in batch.lines)


def work(n: int) -> list[tuple[list[tuple[int, int, int]], int]]:
    return [_batch(i) for i in range(n)]
