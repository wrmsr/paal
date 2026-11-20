"""
What the interpreter itself specializes while paal is installed and nothing is compiled yet: with the eval-frame
hook, with no hook (hookless), and with paal off. With the hook CPython may not push a Python frame in line, so
the forms that do - a call of a Python function, a property read - stay unspecialized; everything else is there.

    for m in plain hook hookless; do ./python x/specunderhook.py $m; done
"""
import dis
import sys


class P:
    def __init__(self, x):
        self.x = x

    @property
    def twice(self):
        return self.x * 2

    def get(self):
        return self.x


def helper(a, b):
    return a + b


def subject(p, xs, d):
    t = 0
    for x in xs:                 # FOR_ITER
        t += helper(x, p.x)      # CALL of a Python function, LOAD_ATTR instance value, BINARY_OP
        if x < 3 and d:          # COMPARE_OP, TO_BOOL
            t += len(xs)         # CALL of a builtin
        t += p.get()             # method call
        t += p.twice             # property
        t += xs[0]               # subscript
    return t


def opnames(fn):
    return [i.opname for i in dis.get_instructions(fn, adaptive=True)]


mode = sys.argv[1]
if mode != 'plain':
    import paal
    paal.install(threshold=10**9, **(dict(engine='hir', hookless=True) if mode == 'hookless' else {}))  # (nothing is ever compiled)
p, xs, d = P(2), [1, 2, 3, 4], {'k': 1}
for _ in range(200):
    subject(p, xs, d)
names = opnames(subject)
interesting = [n for n in names if any(n.startswith(h) for h in (
    'CALL', 'LOAD_ATTR', 'BINARY_OP', 'COMPARE_OP', 'TO_BOOL', 'FOR_ITER', 'LOAD_GLOBAL', 'POP_JUMP'))
    and not n.startswith('POP_JUMP')]
print(f'{mode:9}', ' '.join(interesting))
