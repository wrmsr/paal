"""
Shared Python workload fixtures for cross-process HIR code cache tests.
Covers every major HIR feature: arithmetic, loops, virtual iterators, generators, attributes, slots,
properties, cached_property, super(), LoadGetSet, GuardUnshadowed, GuardNoDict, CallKnown, CallBound,
CallC, CallBuiltin, CallEx, CallMapCtor, ResolveMethod, CallRecord (NamedTuple, dataclass, frozen, slots),
isinstance (plain, tuple, ABC, typing.Mapping), issubclass, AbcToken, Enum/IntEnum, closures, DepSet,
polymorphic caches, exceptions, and tracebacks.
"""
import abc
import enum
import functools
import io
import math
import re
import typing as ta
import weakref

from ....utils import dataclasses as dc


##


MUTABLE_COUNTER = 0
CONST_SCALE = 7
SCALAR_TYPES = (int, float, str)
RE_WORD = re.compile(r'[a-z]+')


class Color(enum.IntEnum):
    RED = 1
    GREEN = 2
    BLUE = 3


class Shape(abc.ABC):
    @abc.abstractmethod
    def area(self) -> float:
        raise NotImplementedError


class Rect(Shape):
    def __init__(self, w: int, h: int) -> None:
        self.w = w
        self.h = h

    def area(self) -> float:
        return float(self.w * self.h)


class Point:
    CLASS_BIAS = 10

    def __init__(self, x: int, y: int) -> None:
        self.x = x
        self.y = y

    def norm2(self) -> int:
        return self.x * self.x + self.y * self.y

    @property
    def manhattan(self) -> int:
        return abs(self.x) + abs(self.y)

    @functools.cached_property
    def label(self) -> str:
        return f'({self.x},{self.y})'

    @classmethod
    def origin(cls) -> Point:
        return cls(0, 0)

    @staticmethod
    def add_pair(a: int, b: int) -> int:
        return a + b


class Point3D(Point):
    def __init__(self, x: int, y: int, z: int) -> None:
        super().__init__(x, y)
        self.z = z

    def norm2(self) -> int:
        return super().norm2() + self.z * self.z


class SlottedVec:
    __slots__ = ('a', 'b')

    def __init__(self, a: int, b: int) -> None:
        self.a = a
        self.b = b

    def dot(self, other: SlottedVec) -> int:
        return self.a * other.a + self.b * other.b


class Defaulted:
    scale: int = 3

    def __init__(self, v: int, override: bool = False) -> None:
        self.v = v
        if override:
            self.scale = 5

    def scaled(self) -> int:
        return self.v * self.scale


class PairNT(ta.NamedTuple):
    left: int
    right: int


@dc.dataclass
class MutableDC:
    a: int
    b: int


@dc.dataclass(frozen=True)
class FrozenDC:
    a: int
    b: int


@dc.dataclass(slots=True)
class SlottedDC:
    a: int
    b: int


class PolyA:
    def __init__(self, v: int) -> None:
        self.v = v

    def calc(self) -> int:
        return self.v + 1


class PolyB:
    def __init__(self, v: int) -> None:
        self.v = v

    def calc(self) -> int:
        return self.v * 2


class PolyC:
    def __init__(self, v: int) -> None:
        self.v = v

    def calc(self) -> int:
        return self.v - 3


class LazyCacheObj:
    _cached: int

    def __init__(self, v: int) -> None:
        self.v = v

    def get_or_set(self) -> int:
        try:
            return self._cached
        except AttributeError:
            self._cached = self.v * 11
            return self._cached

    def clear_cache(self) -> None:
        try:
            del self._cached
        except AttributeError:
            pass


class CustomMeta(type):
    pass


class MetaDC(metaclass=CustomMeta):
    def __init__(self, x: int, y: int) -> None:
        self.x = x
        self.y = y


##
# Workload functions exercising all HIR features


def fn_arith_and_float(n: int) -> float:
    s = 0
    f = 0.5
    for i in range(n):
        s += (i * 3 - 1) // 2 + (i % 5)
        f = f + float(i) * 1.25 - 0.125
    return float(s) + f


def fn_big_int_and_bits(n: int) -> int:
    acc = 1 << 40
    for i in range(1, n + 1):
        acc += i * (1 << 32)
    return acc.bit_length() + acc.bit_count()


def fn_virtual_iters(items: list[int], tup: tuple[int, ...]) -> int:
    total = 0
    for i, x in enumerate(items):
        total += i * x
    for y in reversed(tup):
        total += y
    for z in (items[0], tup[0], len(items)):
        total += z
    return total


def fn_attrs_and_slots(n: int) -> int:
    total = 0
    for i in range(n):
        p = Point(i, i + 1)
        p3 = Point3D(i, i + 1, i + 2)
        sv1 = SlottedVec(i, i + 2)
        sv2 = SlottedVec(3, 4)
        d0 = Defaulted(i, False)
        d1 = Defaulted(i, True)
        total += p.norm2() + p.manhattan + len(p.label) + Point.CLASS_BIAS
        total += p3.norm2() + Point.add_pair(i, 1)
        total += sv1.dot(sv2) + d0.scaled() + d1.scaled()
    return total


def fn_own_dict_and_delete(n: int) -> int:
    obj = LazyCacheObj(n)
    a = obj.get_or_set()
    b = obj.__dict__['v']
    obj.clear_cache()
    c = obj.get_or_set()
    return a + b + c


def fn_records(n: int) -> int:
    total = 0
    for i in range(n):
        nt = PairNT(i, i + 1)
        mdc = MutableDC(i, i + 2)
        fdc = FrozenDC(i, i + 3)
        sdc = SlottedDC(i, i + 4)
        mc = MetaDC(i, i + 5)
        total += nt.left + nt.right + mdc.a + mdc.b + fdc.a + fdc.b + sdc.a + sdc.b + mc.x + mc.y
    return total


def fn_polymorphic(objs: list[ta.Any]) -> int:
    total = 0
    for o in objs:
        total += o.v + o.calc()
    return total


def _helper_kw(a: int, b: int = 10, *, c: int = 20) -> int:
    return a + b * 2 + c * 3


def _helper_varargs(*args: int) -> int:
    s = 0
    for a in args:
        s += a
    return s


def fn_calls_and_builtins(s: str, n: int) -> int:
    total = 0
    total += _helper_kw(n)
    total += _helper_kw(n, c=5)
    total += _helper_kw(n, b=4, c=6)
    total += _helper_varargs(n, n + 1, n + 2)
    m = RE_WORD.search(s)
    if m is not None:
        total += m.end() - m.start()
    total += len(s.lower().strip())
    buf = io.StringIO()
    buf.write(s)
    total += len(buf.getvalue())
    p = Point(n, n + 1)
    r = weakref.ref(p)
    got = r()
    if got is not None:
        total += got.x
    # LoadGetSet on C built-ins (complex.real, slice.start)
    sl = slice(n, n + 10, 2)
    total += sl.start + sl.stop
    # ResolveMethod via getattr(obj, name)(...)
    total += getattr(p, 'norm2')()
    return total


def _add_offset(x: int, offset: int) -> int:
    return x + offset


def fn_map_partial(xs: list[int]) -> list[int]:
    return list(map(functools.partial(_add_offset, offset=5), xs))


def fn_isinstance_and_abc(objs: list[ta.Any]) -> int:
    hits = 0
    tok = abc.get_cache_token()
    for o in objs:
        if isinstance(o, SCALAR_TYPES):
            hits += 1
        if isinstance(o, Shape):
            hits += 2
        if isinstance(o, ta.Mapping):
            hits += 4
        if isinstance(o, int) and not isinstance(o, bool):
            hits += 8
    if issubclass(Rect, Shape):
        hits += 16
    if isinstance(tok, int) and tok >= 0:
        hits += 32
    return hits


def fn_enum_compare(c: Color, n: int) -> int:
    arr = [10, 20, 30, 40]
    acc = arr[c]
    if c == Color.GREEN or c < n:
        acc += 100
    return acc


def fn_globals_and_module(n: int) -> int:
    global MUTABLE_COUNTER
    MUTABLE_COUNTER += 1
    return math.floor(float(n) * 1.5) + CONST_SCALE + MUTABLE_COUNTER


def _make_closure(base: int) -> ta.Callable[[int], int]:
    scale = CONST_SCALE

    def inner(x: int) -> int:
        return x * scale + base

    return inner


MODULE_CLOSURE = _make_closure(13)


def fn_closure_caller(n: int) -> int:
    total = 0
    for i in range(n):
        total += MODULE_CLOSURE(i)
    return total


def _gen_squares(n: int) -> ta.Iterator[int]:
    for i in range(n):
        yield i * i


def fn_generator_sum(n: int) -> int:
    total = 0
    for v in _gen_squares(n):
        total += v
    return total


def _inner_may_raise(x: int) -> int:
    if x < 0:
        raise ValueError(f'neg:{x}')
    return x * 2 + 1


def fn_spliced_exception(xs: list[int]) -> int:
    total = 0
    for x in xs:
        try:
            total += _inner_may_raise(x)
        except ValueError:
            total -= 1
    return total


def fn_mutate_dep_target(x: int) -> int:
    return x * CONST_SCALE + Point.add_pair(x, 1)


def fn_bound_method_attr(p: Point) -> int:
    m = p.norm2
    return m()


def run_all_workloads() -> dict[str, ta.Any]:
    """Execute every fixture workload and return a deterministic result dictionary for cross-process checking."""

    global MUTABLE_COUNTER
    MUTABLE_COUNTER = 0
    poly_objs = [PolyA(1), PolyB(2), PolyC(3), PolyA(4), PolyB(5), PolyC(6)]
    inst_objs: list[ta.Any] = [1, 'hi', 2.5, Rect(3, 4), {'a': 1}, True, Point(1, 2)]
    return {
        'arith_float': fn_arith_and_float(20),
        'big_int': fn_big_int_and_bits(10),
        'viters': fn_virtual_iters([1, 2, 3, 4, 5], (10, 20, 30)),
        'attrs_slots': fn_attrs_and_slots(10),
        'own_dict_del': fn_own_dict_and_delete(7),
        'records': fn_records(10),
        'poly': fn_polymorphic(poly_objs),
        'calls_builtins': fn_calls_and_builtins('  HelloWorld123  ', 5),
        'map_partial': fn_map_partial([1, 2, 3, 4]),
        'isinstance_abc': fn_isinstance_and_abc(inst_objs),
        'enum_cmp': fn_enum_compare(Color.GREEN, 5),
        'globals_mod': fn_globals_and_module(9),
        'closure': fn_closure_caller(15),
        'gen': fn_generator_sum(12),
        'spliced_exc': fn_spliced_exception([1, 2, -1, 3, -5, 4]),
        'dep_target': fn_mutate_dep_target(6),
        'bound_attr': fn_bound_method_attr(Point(3, 4)),
    }


ALL_WORKLOAD_FUNCS: tuple[ta.Any, ...] = (
    fn_arith_and_float,
    fn_big_int_and_bits,
    fn_virtual_iters,
    fn_attrs_and_slots,
    fn_own_dict_and_delete,
    fn_records,
    fn_polymorphic,
    fn_calls_and_builtins,
    fn_map_partial,
    fn_isinstance_and_abc,
    fn_enum_compare,
    fn_globals_and_module,
    fn_closure_caller,
    fn_generator_sum,
    fn_spliced_exception,
    fn_mutate_dep_target,
    fn_bound_method_attr,
)
