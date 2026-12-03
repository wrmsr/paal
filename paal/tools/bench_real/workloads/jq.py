"""Walk nested orders and fan them out into one projected result per billable line."""
import typing as ta

from omcore.specs.jq import compile_jq


def make_work() -> ta.Callable[[int], list[list[ta.Any]]]:
    program = compile_jq('.orders[] as $o | $o.lines[] | select(.qty > 1) | {id: $o.id, sku, total: (.qty * .price)}')
    orders = [
        {'id': i, 'lines': [{'sku': f'p-{j}', 'qty': (i + j) % 5, 'price': 5 + j} for j in range(6)]}
        for i in range(16)
    ]

    def work(n: int) -> list[list[ta.Any]]:
        return [list(program.evaluate({'orders': orders})) for _ in range(n)]

    return work
