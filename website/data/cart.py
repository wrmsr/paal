"""Run with ./python cart.py or ./python cart.py shadow to inspect two different guard failures."""
import sys
from dataclasses import dataclass

import paal
from paal.testing import wait_jit_idle
from paal.viz.capture import capture_function
from paal.viz.html import write_report
from paal.viz.trace import JitTrace


@dataclass
class Item:
    qty: int
    price: int | float

    def total(self):
        return self.qty * self.price


def subtotal(cart):
    amount = 0
    for item in cart:
        amount += item.total()
    return amount


def inspect_cart(shadow=False):
    cart = [Item(2, 12), Item(1, 5)]
    print('CPython', subtotal(cart))
    paal.install(threshold=2, call_stats=True)
    try:
        with JitTrace() as trace:
            for _ in range(12):
                for _ in range(100):
                    result = subtotal(cart)
                    assert result == 29
                if not wait_jit_idle(timeout=30.):
                    raise TimeoutError('Waiting for paal')
            state = paal.get_code_state(subtotal)
            metadata = paal.get_compiled_metadata(subtotal) or {}
            print('Tier', metadata.get('kind'), 'native entries', state['native_calls'])
            views = [capture_function(subtotal), capture_function(Item.total)]
            if shadow:
                cart[-1].total = lambda: 99
            else:
                cart[-1].price = 5.5
            result = subtotal(cart)
            assert result == (123 if shadow else 29.5)
            print('Result', result, 'subtotal exits', paal.get_code_state(subtotal)['deopt_sites'])
            trace.snapshot_deopts(include_zero=True)
        path = 'shadow.html' if shadow else 'cart.html'
        write_report(path, views, trace=trace, title='paal · Inside subtotal')
        print('Wrote', path)
    finally:
        paal.shutdown()


if __name__ == '__main__':
    inspect_cart(shadow=sys.argv[1:] == ['shadow'])
