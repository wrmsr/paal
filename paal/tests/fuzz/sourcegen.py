"""
High-level Python 3.15 source program generator for differential JIT fuzzing.

Generates self-contained, deterministic, guaranteed-terminating multi-function modules with paired typical (profile
warming), adversarial (guard-breaking / type-shifting), post-compile invalidation, and refcount-probe entrypoints.

Built strictly on pure standard-library Python 3.15 (zero paal-specific idioms) behind a pluggable `ProfileRegistry`
so project-specific or custom profiles can be registered externally without modifying core generator code.
"""
import abc
import random
import typing as ta

from .models import FuzzCase


##


_INT_EDGES: tuple[str, ...] = (
    '0', '1', '-1', '2', '-5', '-6', '7', '15', '31', '32', '63', '64',
    '255', '256', '257', '1024', '1025', '4096',
    '2147483647', '2147483648', '-2147483648',
    '576460752303423487',    # 2**59 - 1 (max signed 59-bit compact int)
    '576460752303423488',    # 2**59 (just outside s59)
    '-576460752303423488',   # -2**59
    '-576460752303423489',   # -2**59 - 1
    '9223372036854775807',   # 2**63 - 1
    '10**25',
    '-10**25',
)

_SMALL_INTS: tuple[str, ...] = ('0', '1', '-1', '2', '3', '-3', '5', '7', '11', '16', '31', '64', '256', '1024')

_FLOAT_EDGES: tuple[str, ...] = (
    '0.0', '-0.0', '1.0', '-1.0', '0.5', '-2.5', '3.125',
    '1e-308', '1e100', "float('inf')", "float('-inf')", "float('nan')",
)

_STR_EDGES: tuple[str, ...] = (
    "''", "'a'", "'z'", "'hello'", "'foo_bar'", "'caf\\xe9'", "'\\u03b1\\u03b2\\u03b3'", "'\\U0001f680'",
    "'0123456789'", "'  spaced  '",
)

_BYTES_EDGES: tuple[str, ...] = (
    "b''", "b'a'", "b'abcd'", "b'\\x00\\x01\\x7f\\x80\\xff'", "b'hello_world_1234'",
)


def _indent(lines: ta.Sequence[str], level: int = 1) -> list[str]:
    pad = '    ' * level
    return [pad + ln if ln else '' for ln in lines]


class _ExprBuilder:
    """Recursive pure-Python expression & statement synthesizer with strict depth and loop bounds."""

    def __init__(self, rng: random.Random) -> None:
        super().__init__()

        self._r = rng

    def int_lit(self, *, edge_prob: float = 0.25) -> str:
        if self._r.random() < edge_prob:
            return self._r.choice(_INT_EDGES)
        return self._r.choice(_SMALL_INTS)

    def float_lit(self) -> str:
        return self._r.choice(_FLOAT_EDGES)

    def str_lit(self) -> str:
        return self._r.choice(_STR_EDGES)

    def num_expr(self, vars_: ta.Sequence[str], depth: int = 2, *, allow_float: bool = True) -> str:
        r = self._r
        if depth <= 0 or (vars_ and r.random() < 0.35):
            if vars_ and r.random() < 0.65:
                return r.choice(vars_)
            if allow_float and r.random() < 0.3:
                return self.float_lit()
            return self.int_lit(edge_prob=0.15)
        kind = r.randrange(7)
        if kind == 0:
            a = self.num_expr(vars_, depth - 1, allow_float=allow_float)
            b = self.num_expr(vars_, depth - 1, allow_float=allow_float)
            op = r.choice(('+', '-', '*'))
            return f'({a} {op} {b})'
        if kind == 1:
            a = self.num_expr(vars_, depth - 1, allow_float=False)
            b = r.choice(('1', '2', '3', '5', '7', '13', '-3'))
            op = r.choice(('//', '%'))
            return f'({a} {op} {b})'
        if kind == 2:
            a = self.num_expr(vars_, depth - 1, allow_float=False)
            b = self.num_expr(vars_, depth - 1, allow_float=False)
            op = r.choice(('&', '|', '^'))
            return f'({a} {op} {b})'
        if kind == 3:
            a = self.num_expr(vars_, depth - 1, allow_float=False)
            sh = r.choice(('0', '1', '2', '3', '4', '7'))
            op = r.choice(('<<', '>>'))
            return f'((({a}) & 0xFFFF) {op} {sh})'
        if kind == 4:
            a = self.num_expr(vars_, depth - 1, allow_float=allow_float)
            return r.choice((f'(-({a}))', f'abs({a})', f'(~(({a}) & 0xFF))' if not allow_float else f'(-({a}))'))
        if kind == 5:
            c = self.cond_expr(vars_, depth - 1)
            t = self.num_expr(vars_, depth - 1, allow_float=allow_float)
            f = self.num_expr(vars_, depth - 1, allow_float=allow_float)
            return f'({t} if {c} else {f})'
        a = self.num_expr(vars_, depth - 1, allow_float=False)
        return f'((({a}) & 0xF) ** {r.choice(("0", "1", "2", "3"))})'

    def cond_expr(self, vars_: ta.Sequence[str], depth: int = 1) -> str:
        r = self._r
        if not vars_:
            return r.choice(('True', 'False'))
        if depth <= 0 or r.random() < 0.6:
            a = r.choice(vars_)
            b = r.choice(vars_) if r.random() < 0.5 else r.choice(('0', '1', '-1', '5', '10'))
            op = r.choice(('==', '!=', '<', '<=', '>', '>='))
            return f'({a} {op} {b})'
        a = self.cond_expr(vars_, depth - 1)
        b = self.cond_expr(vars_, depth - 1)
        comb = r.choice(('and', 'or'))
        if r.random() < 0.25:
            return f'(not ({a}))'
        return f'({a} {comb} {b})'


class SourceProfile(abc.ABC):
    """Pluggable interface for a domain-focused Python source generator profile."""

    @property
    @abc.abstractmethod
    def name(self) -> str:
        raise NotImplementedError

    @abc.abstractmethod
    def generate(self, rng: random.Random, seed: int) -> str:
        """Return a complete, deterministic, self-contained Python module string."""

        raise NotImplementedError


##
# Profile 1: Arithmetic, 59-bit/bigint cliffs, floats, ranges, array.array


class ArithProfile(SourceProfile):
    @property
    def name(self) -> str:
        return 'arith'

    def generate(self, rng: random.Random, seed: int) -> str:
        eb = _ExprBuilder(rng)
        n_helpers = rng.randint(2, 4)
        mask = rng.choice((7, 15, 31, 63))
        loop_n = rng.randint(6, 18)
        tc = rng.choice(('i', 'I', 'B', 'd'))
        is_dbl = tc == 'd'
        init_arr = [round(rng.uniform(-5.0, 5.0), 3) for _ in range(loop_n)] if is_dbl else [
            rng.randrange(0, 120) for _ in range(loop_n)
        ]

        lines = [
            'import array',
            'import math',
            '',
            'K_MASK = ' + str(mask),
            'K_SCALE = ' + str(rng.choice((3, 5, 7, 11))),
            '',
        ]

        helper_names: list[str] = []
        for h in range(n_helpers):
            hname = f'arith_h{h}'
            helper_names.append(hname)
            lines.append(f'def {hname}(a, b, c):')
            lines.append(f'    x = {eb.num_expr(["a", "b", "c"], depth=2, allow_float=False)}')
            lines.append(f'    y = {eb.num_expr(["a", "b", "x"], depth=2, allow_float=True)}')
            lines.append(f'    if {eb.cond_expr(["a", "b"], depth=1)}:')
            lines.append(f'        z = {eb.num_expr(["x", "b", "c"], depth=1, allow_float=False)}')
            lines.append('    else:')
            lines.append(f'        z = {eb.num_expr(["c", "a"], depth=1, allow_float=True)}')
            lines.append('    return (x, y, z)')
            lines.append('')

        lines.extend([
            'def range_loop(n, seed_v):',
            '    acc = seed_v',
            '    idx = 0',
            '    w = (seed_v & 0xFFFF) | 1',
            '    out = []',
            '    for i in range(n):',
            '        idx = (idx + 1) & K_MASK',
            '        if w > 0:',
            '            w = w & (w - 1)',
            '        else:',
            '            w = (i + 3) << 1',
            f'        acc = {eb.num_expr(["acc", "i", "idx", "w"], depth=1, allow_float=False)}',
            '        if i % 3 == 0:',
            '            out.append((idx, w, acc & 0xFFFFFFFF))',
            '    return (acc, out)',
            '',
            'def float_trig_and_conv(xs):',
            '    total = 0.0',
            '    ints = []',
            '    for x in xs:',
            '        try:',
            '            v = float(x)',
            '            if math.isfinite(v) and v >= 0.0 and v < 1e12:',
            '                s = math.sqrt(v) + math.sin(v) - math.cos(v)',
            '                total = total + s',
            '                if abs(s) < 1e9:',
            '                    ints.append(int(s))',
            '            else:',
            '                ints.append(bool(v))',
            '        except (TypeError, ValueError, OverflowError) as e:',
            '            ints.append(type(e).__name__)',
            '    return (total, ints)',
            '',
            'def array_kernel(arr, n):',
            '    s = 0.0' if is_dbl else '    s = 0',
            '    m = len(arr)',
            '    for i in range(min(n, m)):',
            '        v = arr[i]',
            '        if i % 2 == 0:' if not is_dbl else '        if v > 0.0:',
            '            s = s + v',
            '        else:',
            '            s = s - v',
            '        if i + 1 < m:',
            '            arr[i] = (v + 1.5) if isinstance(v, float) else ((v + 1) & 0x7F)',
            '    return (s, list(arr))',
            '',
            'def target_main(a, b, c, xs):',
            '    res = []',
        ])
        for hname in helper_names:
            lines.append(f'    res.append({hname}(a, b, c))')
        lines.extend([
            f'    res.append(range_loop({loop_n}, a))',
            '    res.append(float_trig_and_conv(xs))',
            f'    arr = array.array({tc!r}, {init_arr!r})',
            f'    res.append(array_kernel(arr, {loop_n}))',
            '    return res',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 4',
            'MUTATE_PHASES = 1',
            'TARGETS = (' + ', '.join(
                repr(x) for x in (*helper_names, 'range_loop', 'float_trig_and_conv', 'array_kernel', 'target_main')
            ) + ',)',
            '',
            'def run_typical(step):',
            '    a = step * 7 + 3',
            '    b = step * 3 - 5',
            '    c = (step + 1) * K_SCALE',
            '    xs = [0.25 * (i + step) for i in range(8)]',
            '    return target_main(a, b, c, xs)',
            '',
            'def run_adversarial(step):',
            '    edge_a = [576460752303423487, 576460752303423488, -576460752303423489, 10**25][step % 4]',
            '    edge_b = [True, False, -1, 1025][step % 4]',
            '    edge_c = [0, 2147483648, -2147483648, 2**63][step % 4]',
            "    xs = [0.0, -0.0, float('nan'), float('inf'), float('-inf'), -4.0, 1e-308, True, 10**25, None]",
            '    return target_main(edge_a, edge_b, edge_c, xs)',
            '',
            'def mutate_state(phase):',
            '    global K_MASK, K_SCALE',
            '    K_MASK = 15 if phase % 2 == 0 else 31',
            '    K_SCALE = 13 + phase',
            '',
            'def refcount_probe(sentinels):',
            '    out = []',
            '    for i, s in enumerate(sentinels):',
            '        out.append((i, s, target_main(i + 1, i + 2, 3, [float(i), 1.5])[0]))',
            '    return len(out)',
        ])
        return '\n'.join(lines) + '\n'


##
# Profile 2: OOP, PEA torture shapes, dataclasses, slots, NamedTuple, ABC, super, properties


class OopProfile(SourceProfile):
    @property
    def name(self) -> str:
        return 'oop'

    def generate(self, rng: random.Random, seed: int) -> str:
        frozen_dc = rng.choice((True, False))
        slots_dc = rng.choice((True, False))
        loop_n = rng.randint(5, 14)
        cold_thresh = rng.randint(2, loop_n - 1)
        use_multi_entry = rng.random() < 0.6

        lines = [
            'import abc',
            'import dataclasses',
            'import typing',
            'import weakref',
            '',
            'class BaseIface(abc.ABC):',
            '    @abc.abstractmethod',
            '    def score(self):',
            '        raise NotImplementedError',
            '',
            'class SlotNode:',
            "    __slots__ = ('x', 'y', 'tag', '__weakref__')",
            '    def __init__(self, x, y, tag="s"):',
            '        self.x = x',
            '        self.y = y',
            '        self.tag = tag',
            '    @property',
            '    def mag(self):',
            '        return self.x * 2 + self.y',
            '    def bump(self, d):',
            '        self.x = self.x + d',
            '        return self.x',
            '    def score(self):',
            '        return self.mag',
            '    def __eq__(self, other):',
            '        if not isinstance(other, SlotNode):',
            '            return NotImplemented',
            '        return self.x == other.x and self.y == other.y',
            '    def __add__(self, other):',
            '        if isinstance(other, SlotNode):',
            '            return SlotNode(self.x + other.x, self.y + other.y, self.tag)',
            '        return NotImplemented',
            '',
            'class SubSlotNode(SlotNode):',
            "    __slots__ = ('extra',)",
            '    def __init__(self, x, y, extra=1):',
            '        super().__init__(x, y, "sub")',
            '        self.extra = extra',
            '    @property',
            '    def mag(self):',
            '        return super().mag + self.extra',
            '    def score(self):',
            '        return super().score() + self.extra * 3',
            '',
            'class DictNode:',
            '    kind = "dict"',
            '    def __init__(self, x, y):',
            '        self.x = x',
            '        self.y = y',
            '    def bump(self, d):',
            '        self.x = self.x + d * 2',
            '        return self.x',
            '    def score(self):',
            '        return self.x - self.y',
            '',
            'class AfterItemsTuple(tuple):',
            "    __slots__ = ('label',)",
            '    def __new__(cls, a, b, label):',
            '        obj = super().__new__(cls, (a, b))',
            '        obj.label = label',
            '        return obj',
            '',
            'class PairNT(typing.NamedTuple):',
            '    a: object',
            '    b: object',
            '',
            f'@dataclasses.dataclass(frozen={frozen_dc!r}, slots={slots_dc!r})',
            'class RecDC:',
            '    a: object',
            '    b: object = 1',
            '    def scaled(self, k):',
            '        return self.a * k + self.b',
            '',
            '_MISSING = object()',
            '',
            'class SentinelRec:',
            "    __slots__ = ('a', 'b', 'c')",
            '    def __init__(self, a, b, c=0):',
            '        self.a = a',
            '        self.b = b',
            '        self.c = c',
            '    def replace(self, *, a=_MISSING, b=_MISSING, c=_MISSING):',
            '        return SentinelRec(',
            '            self.a if a is _MISSING else a,',
            '            self.b if b is _MISSING else b,',
            '            self.c if c is _MISSING else c,',
            '        )',
            '',
            'class RegisteredVirtual:',
            '    def __init__(self, v):',
            '        self.v = v',
            '    def score(self):',
            '        return self.v * 5',
            '',
            'class LateVirtual:',
            '    def __init__(self, v):',
            '        self.v = v',
            '    def score(self):',
            '        return self.v * 9',
            '',
            'BaseIface.register(SlotNode)',
            'BaseIface.register(RegisteredVirtual)',
            '',
            'def pea_cold_escape(n, escape_at):',
            '    escaped = []',
            '    acc = 0',
            '    for i in range(n):',
            '        p = SlotNode(i, i + 1)',
            '        r = RecDC(i, i * 2)',
            '        t = (p.x, r.b)',
            '        if i == escape_at:',
            '            escaped.append((p, r, t))',
            '        acc = acc + p.mag + r.scaled(2) + t[0] + t[1]',
            '    return (acc, len(escaped), [(e[0].x, e[1].a, e[2]) for e in escaped])',
            '',
            'def pea_diamond_and_nullable(flag, n):',
            '    out = 0',
            '    kept = None',
            '    for i in range(n):',
            '        if (i + flag) % 2 == 0:',
            '            obj = SlotNode(i, 3)',
            '            obj.bump(2)',
            '        else:',
            '            obj = SlotNode(i * 2, 1)',
            '            obj.y = obj.y + 4',
            '        maybe = SentinelRec(obj.x, obj.y, i) if (i % 3 != 0) else None',
            '        if maybe is not None:',
            '            m2 = maybe.replace(b=maybe.b + 1)',
            '            out = out + m2.a + m2.b + m2.c',
            '            if i == n - 1 and flag == 2:',
            '                kept = m2',
            '        else:',
            '            out = out + obj.x',
            '    return (out, None if kept is None else (kept.a, kept.b, kept.c))',
            '',
            'def pea_loop_carried(n, start_alt):',
            '    if start_alt:' if use_multi_entry else '    if False:',
            '        cur = PairNT(10, 20)',
            '        box = SlotNode(2, 3)',
            '    else:',
            '        cur = PairNT(1, 2)',
            '        box = SlotNode(1, 1)',
            '    for i in range(n):',
            '        if i % 4 == 3:',
            '            cur = PairNT(cur.b, cur.a + i)',
            '            continue',
            '        box.bump(i)',
            '        cur = PairNT(cur.a + box.x, cur.b + 1)',
            '    return (cur.a, cur.b, box.x, box.y)',
            '',
            'def poly_dispatch(items):',
            '    total = 0',
            '    flags = []',
            '    for o in items:',
            '        flags.append(isinstance(o, BaseIface))',
            '        if hasattr(o, "score"):',
            '            total = total + o.score()',
            '        elif isinstance(o, AfterItemsTuple):',
            '            total = total + o[0] + o[1] + len(o.label)',
            '        elif isinstance(o, RecDC):',
            '            total = total + o.scaled(3)',
            '    return (total, flags)',
            '',
            'def target_oop(step, items, escape_at):',
            f'    r1 = pea_cold_escape({loop_n}, escape_at)',
            f'    r2 = pea_diamond_and_nullable(step % 3, {loop_n})',
            f'    r3 = pea_loop_carried({loop_n}, step % 2 == 1)',
            '    r4 = poly_dispatch(items)',
            '    at = AfterItemsTuple(step, step + 1, "lbl")',
            '    s_add = SlotNode(step, 2) + SlotNode(1, step)',
            '    dc1 = RecDC(step, step + 3)',
            '    dc2 = dataclasses.replace(dc1, b=step * 2)',
            '    return (r1, r2, r3, r4, (at[0], at[1], at.label), (s_add.x, s_add.y), (dc2.a, dc2.b))',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 4',
            'MUTATE_PHASES = 2',
            (
                'TARGETS = ("pea_cold_escape", "pea_diamond_and_nullable", "pea_loop_carried", '
                '"poly_dispatch", "target_oop")'
            ),
            '',
            'def run_typical(step):',
            '    items = [SlotNode(step, 1), SubSlotNode(step, 2, 3), RegisteredVirtual(step + 1), RecDC(step, 2)]',
            f'    return target_oop(step, items, -1)',
            '',
            'def run_adversarial(step):',
            '    items = [',
            '        DictNode(step, 5),',
            '        LateVirtual(step + 2),',
            '        AfterItemsTuple(step, 9, "adv"),',
            '        SlotNode(10**22, 1),',
            '        SubSlotNode(step, 3, 4),',
            '    ]',
            f'    return target_oop(step + 2, items, {cold_thresh} if step % 2 == 0 else 0)',
            '',
            'def mutate_state(phase):',
            '    if phase == 0:',
            '        BaseIface.register(LateVirtual)',
            '        DictNode.kind = "dict_v2"',
            '    else:',
            '        orig_bump = SlotNode.bump',
            '        def bumped(self, d):',
            '            return orig_bump(self, d + 1)',
            '        SlotNode.bump = bumped',
            '',
            'def refcount_probe(sentinels):',
            '    sink = []',
            '    for i, s in enumerate(sentinels):',
            '        p = SlotNode(i, s)',
            '        r = RecDC(s, i)',
            '        sr = SentinelRec(s, p, r).replace(c=s)',
            '        if i == 0:',
            '            sink.append(sr.a)',
            '        wr = weakref.ref(p)',
            '        _ = wr()',
            '    sink.clear()',
            '    return len(sentinels)',
        ]
        return '\n'.join(lines) + '\n'


##
# Profile 3: Containers, frozendict, bytearray/struct, bisect, functools.cache, virtual containers


class ContainersProfile(SourceProfile):
    @property
    def name(self) -> str:
        return 'containers'

    def generate(self, rng: random.Random, seed: int) -> str:
        fmt = rng.choice(('<II', '<iH', '>qB', '<dd', '=ihb'))
        struct_n = rng.randint(4, 10)
        is_dbl_fmt = 'd' in fmt

        lines = [
            'import bisect',
            'import functools',
            'import struct',
            '',
            f'_STRUCT = struct.Struct({fmt!r})',
            'FROZEN_MAP = frozendict({"a": 10, "b": 20, "c": 30, 1: 100, 2: 200})',
            'ASCII_CHARS = frozenset("abcdef012345")',
            'PAIR_DICT = {("k", 0): 11, ("k", 1): 22, ("m", 2): 33}',
            '',
            '@functools.cache',
            'def cached_metric(key):',
            '    if isinstance(key, str):',
            '        return len(key) * 3 + (ord(key[0]) if key else 0)',
            '    return int(key) * 7 + 1',
            '',
            'def virtual_list_and_dict(n, escape_flag, **extra):',
            '    xs = [1, 2, 3]',
            '    d = {"a": n, "b": n + 1}',
            '    for i in range(n):',
            '        xs.append(i * 2)',
            '        d["a"] = d["a"] + i',
            '    if escape_flag:',
            '        xs.append(99)',
            '        merged = {**d, **extra}',
            '        return (len(xs), xs[-1], merged.get("a"), merged.get("z", -1))',
            '    return (len(xs), xs[0] + xs[-1], d["a"], d.get("missing", -5))',
            '',
            'def frozendict_and_sets(keys, s1, s2, s3):',
            '    acc = 0',
            '    for k in keys:',
            '        if k in FROZEN_MAP:',
            '            acc = acc + FROZEN_MAP[k]',
            '        acc = acc + FROZEN_MAP.get(k, 1)',
            '    a = set(s1)',
            '    a |= s2 - s3',
            '    inter_n = len(a & s2)',
            '    a.add(42)',
            '    a.discard(1)',
            '    return (acc, inter_n, sorted(x for x in a if isinstance(x, int)))',
            '',
            'def tuple_splice_and_bisect(tup, idx, val, sorted_ints):',
            '    t2 = (*tup[:idx], val, *tup[idx + 1:])',
            '    t3 = tup[:idx] + tup[idx:]',
            '    pos_l = bisect.bisect_left(sorted_ints, val)',
            '    pos_r = bisect.bisect_right(sorted_ints, val)',
            '    cmp_r = (t2 < t3, t2 == t3, t2 > t3)',
            '    return (t2, len(t3), pos_l, pos_r, cmp_r)',
            '',
            'def bytes_and_struct_loop(n, mutate_size):',
            '    sz = _STRUCT.size',
            '    ba = bytearray(sz * n)',
            '    for i in range(n):',
            '        if ' + ('True' if is_dbl_fmt else 'False') + ':',
            '            _STRUCT.pack_into(ba, i * sz, float(i) + 0.5, float(i * 2))',
            '        elif len(_STRUCT.format) == 4:',
            '            _STRUCT.pack_into(ba, i * sz, i + 1, i * 3, i & 0x7F)',
            '        else:',
            '            _STRUCT.pack_into(ba, i * sz, i + 1, (i * 5) & 0xFF)',
            '    acc = 0.0' if is_dbl_fmt else '    acc = 0',
            '    for i in range(n):',
            '        unpacked = _STRUCT.unpack_from(ba, i * sz)',
            '        acc = acc + unpacked[0]',
            '        if mutate_size and i == n // 2:',
            '            ba.extend(b"\\x00" * sz)',
            '    raw = bytes(ba[:min(len(ba), 8)])',
            '    ib = int.from_bytes(raw[0:4], "little") if len(raw) >= 4 else 0',
            '    b_sum = sum(b for b in ba[:min(len(ba), 16)])',
            '    return (acc, ib, b_sum, len(ba))',
            '',
            'def strings_and_comps(text, step):',
            '    ords = [ord(text[i]) for i in range(len(text))]',
            '    hits = sum(1 for c in text if c in ASCII_CHARS)',
            '    parts = text.strip().split("_")',
            '    joined = "-".join(parts)',
            '    rep = joined * (step % 4)',
            '    pair_v = PAIR_DICT.get(("k", step % 3), -1)',
            '    cm = cached_metric(parts[0] if parts else "")',
            '    unpacked = [*parts, *("x", "y")]',
            '    return (ords, hits, rep, pair_v, cm, unpacked)',
            '',
            'def target_containers(step, text, keys, mutate_size, escape_flag):',
            '    r1 = virtual_list_and_dict(4 + (step % 3), escape_flag, z=step * 10)',
            '    r2 = frozendict_and_sets(keys, [1, 2, step], {2, 3, 4}, {4})',
            '    r3 = tuple_splice_and_bisect((1, 3, 5, 7, 9), step % 4, step * 2, (0, 2, 4, 6, 8, 10))',
            f'    r4 = bytes_and_struct_loop({struct_n}, mutate_size)',
            '    r5 = strings_and_comps(text, step)',
            '    return (r1, r2, r3, r4, r5)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 4',
            'MUTATE_PHASES = 1',
            (
                'TARGETS = ("virtual_list_and_dict", "frozendict_and_sets", "tuple_splice_and_bisect", '
                '"bytes_and_struct_loop", "strings_and_comps", "target_containers")'
            ),
            '',
            'def run_typical(step):',
            '    text = ["ab_cd_01", "ef_23_45", "a0_b1_c2", "hello_world"][step % 4]',
            '    keys = ["a", "b", 1, "missing"]',
            '    return target_containers(step, text, keys, False, False)',
            '',
            'def run_adversarial(step):',
            '    texts = ["", "caf\\xe9_\\u03b1\\u03b2", "\\U0001f680_test", "  _a_  "]',
            '    keys = ["c", 2, True, ("k", 0), None]',
            '    return target_containers(step + 1, texts[step % 4], keys, step % 2 == 0, True)',
            '',
            'def mutate_state(phase):',
            '    global FROZEN_MAP, PAIR_DICT',
            '    FROZEN_MAP = frozendict({"a": 99 + phase, "c": 30, 1: 101})',
            '    PAIR_DICT = {("k", 0): 111 + phase, ("k", 1): 222}',
            '',
            'def refcount_probe(sentinels):',
            '    xs = [sentinels[0], sentinels[1]]',
            '    d = {"s": sentinels[2], "t": sentinels[0]}',
            '    xs.append(sentinels[2])',
            '    xs.clear()',
            '    _ = d.pop("s", None)',
            '    _ = virtual_list_and_dict(3, True, extra_s=sentinels[0])',
            '    return len(d)',
        ]
        return '\n'.join(lines) + '\n'


##
# Profile 4: Deep call chains, [FL]/[UB], closures, polymorphic PICs, *args/**kwargs, >64 locals


class CallsProfile(SourceProfile):
    @property
    def name(self) -> str:
        return 'calls'

    def generate(self, rng: random.Random, seed: int) -> str:
        n_locals_many = rng.choice((36, 68, 72))
        chain_depth = rng.randint(3, 6)
        n_poly = rng.randint(3, 6)

        lines = [
            'OFFSET = ' + str(rng.randint(1, 9)),
            '',
            'def ub_leaf(a, b, c, d):',
            '    return (a * 3 + b) - (c ^ d) + OFFSET',
            '',
            'def ub_mid(a, b, c, d, e):',
            '    t = ub_leaf(a, b, c, d)',
            '    return t + e * 2',
            '',
        ]

        # Deep call chain to stress splicing + lazy callee frames.
        lines.append('def chain_0(x, y):')
        lines.append('    return (x + y) * 2 + OFFSET')
        lines.append('')
        for i in range(1, chain_depth):
            lines.append(f'def chain_{i}(x, y):')
            lines.append(f'    v = chain_{i - 1}(x + 1, y - {i})')
            lines.append(f'    return v + (x if x > 0 else -y)')
            lines.append('')

        # Polymorphic receiver & callable-instance classes (3..6 classes).
        for i in range(n_poly):
            lines.extend([
                f'class Handler{i}:',
                "    __slots__ = ('k',)",
                '    def __init__(self, k):',
                '        self.k = k',
                '    def handle(self, x):',
                f'        return x * {i + 2} + self.k',
                '    def __call__(self, x, y=1):',
                f'        return self.handle(x) + y * {i + 1}',
                '',
            ])

        # Many-locals function (>32 / >64 locals to test 32/64-bit bitmasks!).
        lines.append('def many_locals(x):')
        for j in range(n_locals_many):
            if j == 0:
                lines.append('    l0 = x + 1')
            elif j % 5 == 0:
                lines.append(f'    l{j} = l{j - 1} + {j} + OFFSET')
            elif j % 7 == 0:
                lines.append(f'    l{j} = float(l{j - 1}) + 0.25')
            else:
                lines.append(f'    l{j} = (x + {j}) ^ {j * 3}')
        sample_idxs = sorted({0, 1, 31, 32, 33, n_locals_many - 2, n_locals_many - 1} & set(range(n_locals_many)))
        sum_expr = ' + '.join(f'int(l{idx})' for idx in sample_idxs)
        lines.append(f'    return ({sum_expr}, l31, l32)' if n_locals_many > 32 else f'    return {sum_expr}')
        lines.append('')

        lines.extend([
            'def kw_and_varargs(a, /, b=2, *args, scale=3, **kwargs):',
            '    tot = a * scale + b',
            '    for v in args:',
            '        tot = tot + v',
            '    for k in sorted(kwargs):',
            '        tot = tot + kwargs[k]',
            '    return tot',
            '',
            'def forward_wrapper(a, *args, **kwargs):',
            '    return kw_and_varargs(a, *args, **kwargs)',
            '',
            'def make_closure(base):',
            '    state = base',
            '    def inner(delta):',
            '        nonlocal state',
            '        state = state + delta + OFFSET',
            '        return state',
            '    return inner',
            '',
            'def mutual_a(n):',
            '    if n <= 0:',
            '        return 1',
            '    return n + mutual_b(n - 1)',
            '',
            'def mutual_b(n):',
            '    if n <= 0:',
            '        return 2',
            '    return n * 2 + mutual_a(n - 1)',
            '',
            'def dispatch_poly(objs, x):',
            '    acc = 0',
            '    for o in objs:',
            '        acc = acc + o.handle(x) + o(x, 2)',
            '    return acc',
            '',
            'def target_calls(step, objs, xs):',
            '    r1 = ub_mid(step, step + 1, step + 2, step + 3, step + 4)',
            f'    r2 = chain_{chain_depth - 1}(step, step * 2)',
            '    r3 = dispatch_poly(objs, step + 1)',
            '    r4 = forward_wrapper(step, 4, 5, scale=2, m=step, n=1)',
            '    c = make_closure(step)',
            '    r5 = (c(1), c(2), c(3))',
            '    r6 = many_locals(step)',
            '    r7 = mutual_a(step % 8)',
            (
                '    r8 = (list(map(ub_leaf, xs, xs, xs, xs)), sum(filter(lambda v: v > 1, xs)), '
                'sorted(xs, key=lambda v: -v))'
            ),
            '    return (r1, r2, r3, r4, r5, r6, r7, r8)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 4',
            'MUTATE_PHASES = 1',
            (
                f'TARGETS = ("ub_leaf", "ub_mid", "chain_{chain_depth - 1}", "many_locals", '
                '"forward_wrapper", "dispatch_poly", "target_calls")'
            ),
            '',
            'def run_typical(step):',
            '    objs = [Handler0(1), Handler1(2)]',
            '    xs = [step + i for i in range(5)]',
            '    return target_calls(step, objs, xs)',
            '',
            'def run_adversarial(step):',
            f'    objs = [{", ".join(f"Handler{i}({i + 1})" for i in range(n_poly))}]',
            '    xs = [step, -step, 10**20 if step == 0 else step + 1, 2, 0]',
            '    return target_calls(step + 3, objs, xs)',
            '',
            'def mutate_state(phase):',
            '    global OFFSET',
            '    OFFSET = 10 + phase',
            '',
            'def refcount_probe(sentinels):',
            '    def id_fn(x, *args, **kw):',
            '        return (x, len(args), len(kw))',
            '    out = [id_fn(s, sentinels[0], k=s) for s in sentinels]',
            '    return len(out)',
        ])
        return '\n'.join(lines) + '\n'


##
# Profile 5: Control flow, exceptions, landings, with, f_locals / observed, DELETE_FAST, invalidations


class ControlProfile(SourceProfile):
    @property
    def name(self) -> str:
        return 'control'

    def generate(self, rng: random.Random, seed: int) -> str:
        n_outer = rng.randint(4, 9)

        lines = [
            'import collections',
            'import sys',
            '',
            'G_VAL = 5',
            'G_OPT = 17',
            '',
            'class Holder:',
            '    def __init__(self, v, has_b=True):',
            '        self.v = v',
            '        if has_b:',
            '            self.b = v * 2',
            '',
            'class FallbackAttr:',
            '    def __init__(self, v):',
            '        self.v = v',
            '    def __getattr__(self, name):',
            '        return f"fallback:{name}:{self.v}"',
            '',
            'class Ctx:',
            '    def __init__(self, log, suppress):',
            '        self.log = log',
            '        self.suppress = suppress',
            '    def __enter__(self):',
            '        self.log.append("enter")',
            '        return self',
            '    def __exit__(self, exc_type, exc_val, tb):',
            '        self.log.append(("exit", None if exc_type is None else exc_type.__name__))',
            '        return self.suppress and exc_type is KeyError',
            '',
            'def attr_landing(o):',
            '    try:',
            '        return o.b',
            '    except AttributeError:',
            '        return -1',
            '',
            'def key_landing(d, k):',
            '    try:',
            '        return d[k]',
            '    except KeyError:',
            '        return -99',
            '',
            'def nested_loops_and_else(n, stop_at):',
            '    out = []',
            '    for i in range(n):',
            '        for j in range(4):',
            '            if j == stop_at:',
            '                break',
            '            if (i + j) % 2 == 0:',
            '                continue',
            '            out.append(i * 10 + j)',
            '        else:',
            '            out.append(-i - 1)',
            '    return out',
            '',
            'def try_finally_and_with(xs, d, suppress):',
            '    log = []',
            '    acc = 0',
            '    for x in xs:',
            '        with Ctx(log, suppress):',
            '            try:',
            '                if x == 3:',
            '                    raise KeyError(x)',
            '                if x == 5:',
            '                    raise ValueError(x)',
            '                acc = acc + d[x]',
            '            except ValueError as e:',
            '                log.append(("valerr", e.args))',
            '            else:',
            '                log.append(("ok", x))',
            '            finally:',
            '                acc = acc + 1',
            '    return (acc, log)',
            '',
            'def inspect_caller_locals(mutate_flag):',
            '    f = sys._getframe(1)',
            '    snap = f.f_locals.get("acc", -1)',
            '    if mutate_flag:',
            '        f.f_locals["acc"] = snap + 50',
            '    return snap',
            '',
            'def observed_and_del(n, do_inspect, do_mutate, do_del):',
            '    acc = G_VAL',
            '    tmp = n + 1',
            '    if do_del:',
            '        del tmp',
            '    snaps = []',
            '    for i in range(n):',
            '        acc = acc + i',
            '        if do_inspect and i == 2:',
            '            snaps.append(inspect_caller_locals(do_mutate))',
            '    try:',
            '        end_v = tmp',
            '    except UnboundLocalError:',
            '        end_v = -777',
            '    try:',
            '        gv = G_OPT',
            '    except NameError:',
            '        gv = -888',
            '    return (acc, end_v, gv, snaps)',
            '',
            'def walrus_and_chain(xs):',
            '    out = []',
            '    for x in xs:',
            '        if (y := x * 2) > 0 and 0 < y <= 20:',
            '            out.append(y)',
            '    return out',
            '',
            'def target_control(step, h, d, do_inspect, do_mutate, do_del):',
            '    r1 = attr_landing(h)',
            '    r2 = key_landing(d, step)',
            f'    r3 = nested_loops_and_else({n_outer}, step % 5)',
            '    r4 = try_finally_and_with([0, 1, 3, 5, 2], d, True)',
            '    r5 = observed_and_del(5, do_inspect, do_mutate, do_del)',
            '    r6 = walrus_and_chain([-2, 0, 1, 5, 10, 15])',
            '    return (r1, r2, r3, r4, r5, r6)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 4',
            'MUTATE_PHASES = 2',
            (
                'TARGETS = ("attr_landing", "key_landing", "nested_loops_and_else", '
                '"try_finally_and_with", "observed_and_del", "target_control")'
            ),
            '',
            'def run_typical(step):',
            '    h = Holder(step, has_b=(step % 2 == 0))',
            '    d = {0: 10, 1: 20, 2: 30, 3: 40}',
            '    return target_control(step, h, d, False, False, False)',
            '',
            'def run_adversarial(step):',
            '    h = FallbackAttr(step) if step % 2 == 0 else Holder(step, has_b=False)',
            '    d = collections.defaultdict(lambda: 777, {0: 1, 1: 2, 2: 3})',
            '    return target_control(step + 5, h, d, True, step % 2 == 1, step % 2 == 0)',
            '',
            'def mutate_state(phase):',
            '    global G_VAL, G_OPT',
            '    if phase == 0:',
            '        G_VAL = 100',
            '        if "G_OPT" in globals():',
            '            del globals()["G_OPT"]',
            '    else:',
            '        G_VAL = 200',
            '        G_OPT = 999',
            '',
            'def refcount_probe(sentinels):',
            '    d = {0: sentinels[0], 1: sentinels[1]}',
            '    h = Holder(sentinels[2], has_b=True)',
            '    _ = attr_landing(h)',
            '    _ = key_landing(d, 0)',
            '    _ = key_landing(d, 999)',
            '    return len(d)',
        ]
        return '\n'.join(lines) + '\n'


##
# Profile 6: Generators, yield from, genexpr fusion, send/throw/close, deterministic sync/suspending coroutines


class GeneratorsProfile(SourceProfile):
    @property
    def name(self) -> str:
        return 'generators'

    def generate(self, rng: random.Random, seed: int) -> str:
        depth = rng.randint(2, 4)

        lines = [
            'G_MULT = ' + str(rng.choice((2, 3, 5))),
            '',
            'def leaf_gen(n, raise_at):',
            '    acc = 0',
            '    try:',
            '        for i in range(n):',
            '            if i == raise_at:',
            '                raise ValueError(f"boom:{i}")',
            '            sent = yield (i * G_MULT)',
            '            if sent is not None:',
            '                acc = acc + sent',
            '            else:',
            '                acc = acc + i',
            '    except KeyError as e:',
            '        yield ("caught_throw", e.args)',
            '        return -50',
            '    finally:',
            '        acc = acc + 1',
            '    return acc',
            '',
            'def yf_gen(n, raise_at):',
            '    res = yield from leaf_gen(n, raise_at)',
            '    yield ("after_yf", res)',
            '    return res * 2',
            '',
            'def deep_yf(n, raise_at):',
            '    res = yield from yf_gen(n, raise_at)',
            '    return res + 1',
            '',
            'def genexpr_fusions(xs):',
            '    s = sum(x * x for x in xs if x > 0)',
            '    a = any(x > 5 for x in xs)',
            '    al = all(x >= 0 for x in xs)',
            '    t = tuple(x + 1 for x in xs)',
            '    j = ",".join(str(x) for x in xs)',
            '    return (s, a, al, t, j)',
            '',
            'class YieldOnce:',
            '    def __init__(self, val):',
            '        self.val = val',
            '    def __await__(self):',
            '        got = yield self.val',
            '        return (self.val, got)',
            '',
            'class AsyncCtx:',
            '    def __init__(self, log):',
            '        self.log = log',
            '    async def __aenter__(self):',
            '        self.log.append("aenter")',
            '        return self',
            '    async def __aexit__(self, t, v, tb):',
            '        self.log.append("aexit")',
            '        return False',
            '',
            'async def sync_coro(x):',
            '    return x * G_MULT + 1',
            '',
            'async def chain_coro(x, do_suspend, log):',
            '    async with AsyncCtx(log):',
            '        v = await sync_coro(x)',
            '        if do_suspend:',
            '            w = await YieldOnce(v)',
            '            return (v, w)',
            '        return (v, None)',
            '',
            'def drive_coro(coro):',
            '    yielded = []',
            '    send_val = None',
            '    while True:',
            '        try:',
            '            y = coro.send(send_val)',
            '            yielded.append(y)',
            '            send_val = len(yielded) * 10',
            '        except StopIteration as stop:',
            '            return (stop.value, yielded)',
            '',
            'def drive_gen_protocol(n, do_throw, do_close, raise_at):',
            '    g = deep_yf(n, raise_at)',
            '    out = []',
            '    try:',
            '        v = next(g)',
            '        out.append(v)',
            '        if do_close:',
            '            g.close()',
            '            return (out, "closed")',
            '        if do_throw:',
            '            out.append(g.throw(KeyError("k")))',
            '        while True:',
            '            out.append(g.send(3))',
            '    except StopIteration as stop:',
            '        return (out, ("stop", stop.value))',
            '    except ValueError as e:',
            '        return (out, ("valerr", str(e)))',
            '',
            'def bounce(n):',
            '    if n <= 0:',
            '        return 0',
            '    return sum(bounce_gen(n))',
            '',
            'def bounce_gen(n):',
            '    yield n',
            '    yield bounce(n - 1)',
            '',
            'def target_generators(step, do_throw, do_close, do_suspend, raise_at):',
            '    r1 = drive_gen_protocol(4 + (step % 3), do_throw, do_close, raise_at)',
            '    r2 = genexpr_fusions([step - 1, step, step + 2, step + 5])',
            '    log = []',
            '    r3 = drive_coro(chain_coro(step, do_suspend, log))',
            f'    r4 = bounce({depth} + (step % 3))',
            '    return (r1, r2, r3, log, r4)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 4',
            'MUTATE_PHASES = 1',
            (
                'TARGETS = ("leaf_gen", "yf_gen", "deep_yf", "genexpr_fusions", '
                '"sync_coro", "chain_coro", "drive_gen_protocol", "target_generators")'
            ),
            '',
            'def run_typical(step):',
            '    return target_generators(step, False, False, step % 2 == 1, -1)',
            '',
            'def run_adversarial(step):',
            '    return target_generators(',
            '        step,',
            '        do_throw=(step == 0),',
            '        do_close=(step == 1),',
            '        do_suspend=True,',
            '        raise_at=(2 if step == 2 else -1),',
            '    )',
            '',
            'def mutate_state(phase):',
            '    global G_MULT',
            '    G_MULT = 7 + phase',
            '',
            'def refcount_probe(sentinels):',
            '    def g(xs):',
            '        for x in xs:',
            '            yield (x, 1)',
            '    res = list(g(sentinels))',
            '    return len(res)',
        ]
        return '\n'.join(lines) + '\n'


##
# Profile 7: Kitchen Sink - compositional random AST-like cross-feature synthesizer


class KitchenSinkProfile(SourceProfile):
    """
    Randomly synthesizes novel combinations of nested control flow, PEA virtual objects/containers, closures,
    generators, exceptions, frozendict, bytearray/struct, and polymorphic calls within a single module.
    """

    @property
    def name(self) -> str:
        return 'kitchen_sink'

    def generate(self, rng: random.Random, seed: int) -> str:
        eb = _ExprBuilder(rng)
        n_stmts = rng.randint(5, 11)
        n_funcs = rng.randint(2, 4)

        lines = [
            'import array',
            'import dataclasses',
            'import struct',
            '',
            'K_G = ' + str(rng.randint(1, 9)),
            'K_FD = frozendict({"x": 1, "y": 2, 0: 10, 1: 20})',
            '_ST = struct.Struct("<iH")',
            '',
            '@dataclasses.dataclass(slots=True)',
            'class Cell:',
            '    a: object',
            '    b: object',
            '    def mix(self, k):',
            '        return self.a * k + self.b',
            '',
            'class AltCell:',
            "    __slots__ = ('a', 'b')",
            '    def __init__(self, a, b):',
            '        self.a = a',
            '        self.b = b',
            '    def mix(self, k):',
            '        return self.a + self.b * k',
            '',
            'def _step_gen(n):',
            '    for i in range(n):',
            '        yield i + K_G',
            '',
        ]

        # Build several interacting helper functions with random nested blocks.
        fn_names: list[str] = []
        for fi in range(n_funcs):
            fname = f'ks_fn{fi}'
            fn_names.append(fname)
            lines.append(f'def {fname}(x, y, obj, bag):')
            lines.append('    acc = x + K_G')
            lines.append('    tmp_list = [x, y]')
            lines.append('    tmp_dict = {"k": x}')
            local_vars = ['x', 'y', 'acc']

            for _ in range(n_stmts):
                pick = rng.randrange(12)
                if pick == 0:
                    expr = eb.num_expr(local_vars, depth=2, allow_float=False)
                    lines.append(f'    acc = (acc + ({expr})) & 0xFFFFF')
                elif pick == 1:
                    lines.append(f'    if {eb.cond_expr(local_vars, depth=1)}:')
                    lines.append('        c = Cell(acc, y)')
                    lines.append('        acc = acc + c.mix(2)')
                    lines.append('        if x == 99:')
                    lines.append('            bag.append(c)')
                    lines.append('    else:')
                    lines.append('        tmp_list.append(acc & 0xFF)')
                elif pick == 2:
                    lines.append('    try:')
                    lines.append('        acc = acc + obj.a + obj.mix(2)')
                    lines.append('    except AttributeError:')
                    lines.append('        acc = acc - 1')
                elif pick == 3:
                    lines.append('    try:')
                    lines.append('        acc = acc + tmp_dict["k"] + K_FD.get(x & 1, 3)')
                    lines.append('    except KeyError:')
                    lines.append('        acc = acc - 2')
                elif pick == 4:
                    lines.append('    for g in _step_gen(3):')
                    lines.append('        acc = acc + g')
                    lines.append('        if g > 8:')
                    lines.append('            break')
                elif pick == 5:
                    lines.append('    t = (acc, y, x)')
                    lines.append('    t2 = (*t[:1], acc + 1, *t[2:])')
                    lines.append('    acc = acc + t2[0] + t2[1]')
                elif pick == 6:
                    lines.append('    ba = bytearray(_ST.size * 2)')
                    lines.append('    _ST.pack_into(ba, 0, acc & 0xFFFF, y & 0xFF)')
                    lines.append('    u0, u1 = _ST.unpack_from(ba, 0)')
                    lines.append('    acc = acc + u0 + u1')
                elif pick == 7:
                    lines.append('    arr = array.array("i", [x & 0xFF, y & 0xFF, acc & 0xFF])')
                    lines.append('    for ai in range(len(arr)):')
                    lines.append('        acc = acc + arr[ai]')
                elif pick == 8:
                    lines.append('    s = sum(k * k for k in range(4))')
                    lines.append('    acc = acc + s')
                elif pick == 9 and fi > 0:
                    callee = fn_names[rng.randrange(fi)]
                    lines.append(f'    sub = {callee}(x - 1, y + 1, obj, bag)')
                    lines.append('    acc = acc + sub[0]')
                elif pick == 10:
                    lines.append('    maybe = Cell(x, y) if (acc & 1) == 0 else None')
                    lines.append('    if maybe is not None:')
                    lines.append('        acc = acc + maybe.a - maybe.b')
                else:
                    lines.append('    tmp_dict["k"] = acc & 0xFFF')
                    lines.append('    if len(tmp_list) > 2:')
                    lines.append('        acc = acc + tmp_list[-1]')

            lines.append('    return (acc, len(tmp_list), tmp_dict["k"])')
            lines.append('')

        lines.extend([
            'def target_sink(step, obj, extra_x):',
            '    bag = []',
            '    out = []',
        ])
        for fname in fn_names:
            lines.append(f'    out.append({fname}(extra_x, step + 1, obj, bag))')
        lines.extend([
            '    return (out, len(bag))',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 4',
            'MUTATE_PHASES = 1',
            f'TARGETS = ({", ".join(repr(x) for x in (*fn_names, "target_sink"))},)',
            '',
            'def run_typical(step):',
            '    return target_sink(step, Cell(step + 1, step + 2), step + 3)',
            '',
            'def run_adversarial(step):',
            '    objs = [AltCell(step, 5), object(), Cell(10**20, 1), Cell(step, 9)]',
            '    xs = [99, -1, 0, 576460752303423487]',
            '    return target_sink(step, objs[step % 4], xs[step % 4])',
            '',
            'def mutate_state(phase):',
            '    global K_G, K_FD',
            '    K_G = 11 + phase',
            '    K_FD = frozendict({"x": 7, 0: 33 + phase})',
            '',
            'def refcount_probe(sentinels):',
            '    bag = []',
            '    c = Cell(sentinels[0], sentinels[1])',
            '    bag.append(c)',
            '    d = {"a": sentinels[2], "b": c}',
            '    bag.clear()',
            '    d.clear()',
            '    return len(sentinels)',
        ])
        return '\n'.join(lines) + '\n'


##
# Pluggable Profile Registry (carveout for future custom / project-specific profiles)


class ProfileRegistry:
    """Registry of named `SourceProfile` implementations with weighted random selection."""

    def __init__(self) -> None:
        super().__init__()

        self._profiles: dict[str, tuple[SourceProfile, float]] = {}

    def register(self, profile: SourceProfile, *, weight: float = 1.0) -> None:
        if weight <= 0:
            raise ValueError(f'profile weight must be positive, got {weight}')
        self._profiles[profile.name] = (profile, float(weight))

    def names(self) -> tuple[str, ...]:
        return tuple(sorted(self._profiles))

    def get(self, name: str) -> SourceProfile:
        if name not in self._profiles:
            valid = ', '.join(self.names())
            raise KeyError(f'unknown source profile {name!r}; available: {valid}')
        return self._profiles[name][0]

    def choose(self, rng: random.Random, *, allowed: ta.Sequence[str] = ()) -> SourceProfile:
        if allowed:
            pool = [(self._profiles[n][0], self._profiles[n][1]) for n in allowed if n in self._profiles]
            if not pool:
                raise KeyError(f'no matching source profiles in {allowed!r}; available: {self.names()}')
        else:
            pool = list(self._profiles.values())
        profiles = [p for p, _ in pool]
        weights = [w for _, w in pool]
        return rng.choices(profiles, weights=weights, k=1)[0]


def default_profile_registry() -> ProfileRegistry:
    from .extprofiles import EXTRA_SOURCE_PROFILES
    from .stressprofiles import STRESS_SOURCE_PROFILES
    from .synthgen import SYNTH_SOURCE_PROFILES

    reg = ProfileRegistry()
    reg.register(ArithProfile(), weight=1.0)
    reg.register(OopProfile(), weight=1.4)
    reg.register(ContainersProfile(), weight=1.3)
    reg.register(CallsProfile(), weight=1.2)
    reg.register(ControlProfile(), weight=1.2)
    reg.register(GeneratorsProfile(), weight=1.1)
    reg.register(KitchenSinkProfile(), weight=1.8)
    for prof, weight in EXTRA_SOURCE_PROFILES:
        reg.register(prof, weight=weight)
    for prof, weight in STRESS_SOURCE_PROFILES:
        reg.register(prof, weight=weight)
    for prof, weight in SYNTH_SOURCE_PROFILES:
        reg.register(prof, weight=weight)
    return reg


DEFAULT_REGISTRY = default_profile_registry()


def generate_source_case(
        seed: int,
        *,
        profile: str | None = None,
        registry: ProfileRegistry = DEFAULT_REGISTRY,
        allowed_profiles: ta.Sequence[str] = (),
) -> FuzzCase:
    """Synthesize a deterministic `FuzzCase` of kind `'source'` from `seed`."""

    rng = random.Random(seed)
    prof = registry.get(profile) if profile is not None else registry.choose(rng, allowed=allowed_profiles)
    source = prof.generate(rng, seed)
    return FuzzCase(
        case_id=f'src_{prof.name}_{seed}',
        seed=seed,
        kind='source',
        profile=prof.name,
        origin='gen',
        source=source,
    )
