"""
Why the hir engine did not splice a callee's body, by reason: over every compile it makes of a real-program
workload's functions, the instruction (or the rule) that stopped each attempt.

    ./python x/hirwhynot.py http_ping

An attempt is one call site with a known callee in one compile; a site compiled twice counts twice.
"""
import collections
import sys

import paal
from paal.hir.lifting import tracking
from paal.testing import wait_jit_idle
from paal.tools.bench import bench


def main() -> None:
    name = sys.argv[1]
    reasons: collections.Counter[str] = collections.Counter()
    orig = tracking.NotInlinedError.__init__

    def init(self: Exception, *args: object) -> None:
        reasons[' '.join(str(a) for a in args)] += 1
        orig(self, *args)

    tracking.NotInlinedError.__init__ = init  # type: ignore[method-assign]
    src, arg = bench.SUITES['real'][name]
    fn, a = bench._make(src, arg)
    paal.install(threshold=20, engine='hir')
    for _ in range(30):
        for _ in range(5):
            fn(a)
        wait_jit_idle(timeout=120.0)
    paal.shutdown()
    print(f'{name}: {sum(reasons.values())} attempts stopped')
    for reason, n in reasons.most_common(30):
        print(f'  {n:5d}  {reason}')


if __name__ == '__main__':
    main()
