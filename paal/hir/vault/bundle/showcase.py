"""
Zero-dependency feature showcase used during Wave A portable-bundle training to exercise diverse HIR/MIR/QBE features.
"""
import types
import typing as ta

from .config import _ROOT_PKG


##


_SHOWCASE_SOURCE = """\
import dataclasses
import math
import struct

class BaseItem:
    def score(self, k):
        return k

class SlottedItem(BaseItem):
    __slots__ = ('a', 'b', 'label')
    def __init__(self, a, b, label):
        self.a = a
        self.b = b
        self.label = label
    def score(self, k):
        return self.a * k + self.b

class DictItem(BaseItem):
    def __init__(self, a, b, tag):
        self.a = a
        self.b = b
        self.tag = tag
    def score(self, k):
        return (self.a ^ k) + self.b

@dataclasses.dataclass
class VecRecord:
    x: float
    y: float
    n: int

def showcase_poly_and_records(n):
    items = [SlottedItem(i, i + 1, 's') if (i & 1) else DictItem(i, i + 2, 'd') for i in range(n)]
    acc = 0
    for i, it in enumerate(items):
        acc += it.score(i)
        if isinstance(it, SlottedItem):
            it.a += 1
        else:
            it.b += 1
    recs = [VecRecord(float(i), float(i) * 0.5, i) for i in range(n)]
    fsum = 0.0
    for r in recs:
        fsum += math.sqrt(r.x * r.x + r.y * r.y + 1.0)
    return acc + int(fsum)

def showcase_wide_ints_and_struct(n):
    mask = 0x123456789ABCDEF0
    big = (1 << 70) + 12345
    acc = 0
    for i in range(n):
        v = ((i * 0x9E3779B97F4A7C15) ^ mask) & 0xFFFFFFFFFFFFFFFF
        packed = struct.pack('<Qd', v, float(i) * 1.25)
        u, f = struct.unpack('<Qd', packed)
        acc += (u & 0xFFFF) + int(f) + ((big + i) >> 68)
    return acc

def showcase_containers_and_strings(n):
    d = {f'k{i}': i * 3 for i in range(n)}
    s = {i % 7 for i in range(n)}
    vals = [d.get(f'k{i}', 0) for i in range(n) if (i % 7) in s]
    parts = [f'{v:04x}' for v in vals[:12]]
    joined = ':'.join(parts)
    b = joined.encode('utf-8')
    return sum(vals) + len(b) + (1 if all(x >= 0 for x in vals) else 0) + (1 if any(x > 5 for x in vals) else 0)

def _gen_inner(n):
    for i in range(n):
        yield i * 2 + 1

def showcase_gen_closure_exc(n):
    total = 0
    def bump(x):
        nonlocal total
        total += x
        return total
    def outer(m):
        yield from _gen_inner(m)
    for v in outer(n):
        try:
            if v == 7:
                raise ValueError('seven')
            bump(v)
        except ValueError:
            bump(1)
        finally:
            total += 0
    return total
"""


def _build_feature_showcase() -> list[tuple[types.FunctionType, tuple[ta.Any, ...]]]:
    """
    Build a small zero-dependency showcase covering diverse HIR/MIR/QBE features (Tier-1 fast, profiled Tier-2,
    ColdCall/deopt tables, records/dataclasses, floats, wide 64-bit constants, generators, closures, exceptions)
    so Wave A profiles every hot compiler branch and avoids post-preload deopt storms on real workloads.
    """

    ns: dict[str, ta.Any] = {'__name__': f'{_ROOT_PKG}._bundle_showcase'}
    exec(compile(_SHOWCASE_SOURCE, '<paal-bundle-showcase>', 'exec'), ns)  # noqa: S102
    return [
        (ns['showcase_poly_and_records'], (12,)),
        (ns['showcase_wide_ints_and_struct'], (12,)),
        (ns['showcase_containers_and_strings'], (16,)),
        (ns['showcase_gen_closure_exc'], (12,)),
    ]
