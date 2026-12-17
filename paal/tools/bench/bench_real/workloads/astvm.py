"""Run a closed-object-space guest program with classes, generators, capabilities and checkpoint replay."""
import typing as ta

from omxtra.astvm import astvm


Result: ta.TypeAlias = tuple[
    ta.Any,
    ta.Any,
    ta.Any,
    tuple[ta.Any, ...],
    tuple[ta.Any, ...],
    int,
    int,
]


##


_RULES_SOURCE = """\
REGISTRY = []
CACHE_HITS = 0


def register_kind(cls):
    REGISTRY.append(cls.__name__)
    return cls


class ValidationError(ValueError):
    def __new__(cls, message, code=1):
        return super().__new__(cls, message)

    def __init__(self, message, code=1):
        super().__init__(message)
        self.code = code


class PositiveField:
    def __set_name__(self, owner, name):
        self.attr = '_' + name

    def __get__(self, obj, cls=None):
        if obj is None:
            return self
        return getattr(obj, self.attr)

    def __set__(self, obj, value):
        if value <= 0:
            raise ValidationError(f'{self.attr} must be positive: {value}', code=2)
        setattr(obj, self.attr, value)


def memoize(fn):
    cache = {}
    hits = 0

    def wrapped(*args, **kwargs):
        global CACHE_HITS
        nonlocal hits
        key = (args, tuple(sorted(kwargs.items())))
        if key in cache:
            hits += 1
            CACHE_HITS += 1
            return cache[key]
        out = fn(*args, **kwargs)
        cache[key] = out
        return out

    return wrapped


class AuditMixin:
    def __init_subclass__(cls, *, kind='record', **kwargs):
        cls.kind = kind
        super().__init_subclass__(**kwargs)

    def label(self):
        return f'{self.kind}:{self.sku}'


class RecordBase:
    def __init_subclass__(cls, **kwargs):
        super().__init_subclass__(**kwargs)

    def __init__(self, sku):
        self.sku = sku

    def subtotal(self):
        return 0


@register_kind
class OrderLine(AuditMixin, RecordBase, kind='line'):
    qty = PositiveField()
    __bias = 3

    def __init__(self, sku, qty, unit_price, tier='std'):
        super().__init__(sku)
        self.qty = qty
        self._unit_price = unit_price
        self.tier = tier

    @property
    def unit_price(self):
        return self._unit_price

    @unit_price.setter
    def unit_price(self, value):
        if value < 0:
            raise ValidationError('negative price', code=3)
        self._unit_price = value

    @classmethod
    def from_raw(cls, row, price):
        return cls(row['sku'], row['qty'], price, row.get('tier', 'std'))

    @staticmethod
    def clamp_discount(pct, /):
        return 0 if pct < 0 else (25 if pct > 25 else pct)

    def subtotal(self):
        return super(OrderLine, self).subtotal() + self.qty * self._unit_price

    def weighted(self):
        return self.subtotal() + self.__bias

    def __add__(self, other):
        if isinstance(other, OrderLine):
            return self.subtotal() + other.subtotal()
        if isinstance(other, int):
            return self.subtotal() + other
        return NotImplemented

    def __radd__(self, other):
        if isinstance(other, int):
            return other + self.subtotal()
        return NotImplemented

    def __iadd__(self, delta):
        self.qty += delta
        return self

    def __lt__(self, other):
        return (self.subtotal(), self.sku) < (other.subtotal(), other.sku)

    def __eq__(self, other):
        if not isinstance(other, OrderLine):
            return NotImplemented
        return (self.sku, self.qty, self._unit_price) == (other.sku, other.qty, other._unit_price)

    def __hash__(self):
        return self.qty * 31 + self._unit_price

    def __repr__(self):
        return f'OrderLine({self.sku!r}, {self.qty}, {self._unit_price})'

    def __format__(self, spec):
        if spec == 'short':
            return f'{self.sku}x{self.qty}@{self._unit_price}'
        return repr(self)

    def __getattr__(self, name):
        if name == 'fallback_tag':
            return f'fallback:{self.sku}'
        raise AttributeError(name)


class LineLedger:
    def __init__(self, lines):
        self._lines = list(lines)

    def __len__(self):
        return len(self._lines)

    def __bool__(self):
        return len(self._lines) > 0

    def __getitem__(self, idx):
        return self._lines[idx]

    def __contains__(self, sku):
        return any(line.sku == sku for line in self._lines)

    def __iter__(self):
        index = 0
        while index < len(self._lines):
            yield self._lines[index]
            index += 1


T = 'int'


def compute_tax(amount: T, *, rate: T = 8) -> T:
    return (amount * rate + 50) // 100


@memoize
def compute_fee(tier, qty, *, rush=False):
    base = 4 if tier == 'vip' else (2 if tier == 'bulk' else 5)
    return base * qty + (3 if rush else 0)
"""


_GUEST_PROGRAM = """\
import rules
from config import discounts
from config import tax_pct
from config import threshold
from rules import LineLedger
from rules import OrderLine
from rules import RecordBase
from rules import ValidationError
from rules import compute_fee
from rules import compute_tax


events = []


class Stage:
    def __init__(self, name, *, suppress=False):
        self.name = name
        self.suppress = suppress

    def __enter__(self):
        events.append(('enter', self.name))
        return self

    def __exit__(self, cls, exc, tb):
        events.append(('exit', self.name, None if cls is None else cls.__name__))
        return self.suppress and cls is not None


def fold_tree(values):
    if len(values) <= 1:
        return values[0] if values else 0
    mid = len(values) // 2
    return fold_tree(values[:mid]) + fold_tree(values[mid:])


lines = []
rejected = []

with audit as sink:
    sink.record('start')
    for row in batch:
        line = None
        try:
            with Stage(row['sku'], suppress=(row['sku'] == 'promo-skip')):
                if row['sku'] == 'promo-skip':
                    raise ValidationError('skipped promo', code=4)
                try:
                    info = lookup_price(row['sku'])
                except LookupError as err:
                    raise ValidationError(f"unknown:{row['sku']}", code=5) from err
                line = OrderLine.from_raw(row, info['price'])
                if row.get('bump'):
                    line += row['bump']
                if row.get('override') is not None:
                    line.unit_price = row['override']
                lines.append(line)
        except ValidationError as exc:
            cause = None if exc.__cause__ is None else type(exc.__cause__).__name__
            rejected.append((row['sku'], exc.code, cause))
        else:
            if line is not None:
                sink.record(f'{line:short}')

host_exc_propagated = False
try:
    with audit:
        raise ValidationError('audit-probe', code=9)
except ValidationError as exc:
    host_exc_propagated = exc.code == 9

ledger = LineLedger(lines)
ordered = sorted(ledger, key=lambda item: (-item.subtotal(), item.sku))
first, *middle, last = ordered

totals_by_tier = {}
for item in ledger:
    totals_by_tier[item.tier] = totals_by_tier.get(item.tier, 0) + item.subtotal()

view_it = iter(totals_by_tier.items())
first_tier = next(view_it)
totals_by_tier[first_tier[0]] = first_tier[1] + 1
tier_view = [first_tier, *list(view_it)]

sku_map = {item.sku: item.subtotal() for item in ordered}
subtotals = [item.subtotal() for item in ordered]
discounted = [
    net
    for item in ordered
    if (pct := OrderLine.clamp_discount(discounts.get(item.tier, 0))) >= 0
    and (net := item.subtotal() - (item.subtotal() * pct) // 100) > 0
]
taxes = [compute_tax(val, rate=tax_pct) for val in discounted]
fees = [compute_fee(item.tier, item.qty, rush=(item.tier == 'vip')) for item in ordered + ordered[:2]]
tax_sum = sum(taxes) + sum(fees)

paired = [
    (idx, left.label(), right.fallback_tag)
    for idx, (left, right) in enumerate(zip(ordered, reversed(ordered), strict=True))
]
found_high = None
for val in subtotals:
    if val < threshold:
        continue
    found_high = val
    break
else:
    found_high = -1

tree_sum = fold_tree(subtotals)
op_probe = (
    first + last,
    10 + first,
    first == first,
    first < last,
    'alpha' in ledger,
    'missing' not in ledger,
    first.weighted(),
    hash(first),
    all(v > 0 for v in subtotals),
    any(v >= threshold for v in subtotals),
    min(subtotals),
    max(subtotals),
    len(list(filter(lambda v: v >= threshold, map(lambda x: x.subtotal(), ledger)))),
    sum(1 for key in vars(OrderLine) if key in ('qty', 'subtotal', 'unit_price')),
    issubclass(OrderLine, RecordBase),
    hasattr(first, 'qty'),
    rules.compute_tax.__annotations__,
    tuple(rules.REGISTRY),
    rules.CACHE_HITS,
    bytes([65, 66, 67]).hex(),
    '-'.join(item.sku.upper() for item in ordered[:3]),
    len({item.tier for item in ordered} | frozenset({'std'})),
    (0b10110 & 0b01110) | (1 << 4),
    round(tree_sum * (tax_pct / 100.0), 2),
    sku_map[first.sku],
    host_exc_propagated,
    found_high,
)

summary = (
    len(ledger),
    len(middle),
    tree_sum,
    tax_sum,
    tuple(sorted(tier_view)),
    tuple(rejected),
    len(paired),
    len(events),
    op_probe,
)


def score_batch(left, right, *, bonus=0):
    same = left is right
    return same, sum(r['qty'] * (r['weight'] + bonus) for r in left)
"""


_REPLAY_PROGRAM = """\
events = []


class Guard:
    def __init__(self, label):
        self.label = label

    def __enter__(self):
        events.append(('enter', self.label))
        return self

    def __exit__(self, cls, exc, tb):
        events.append(('exit', self.label, None if cls is None else cls.__name__))
        return False


def make_counter():
    n = 0

    def inc(delta=1):
        nonlocal n
        n += delta
        return n

    return inc


def sub_stream(values):
    total = 0
    try:
        for val in values:
            try:
                boost = yield val + total
            except ValueError as err:
                events.append(('sub-throw', err.args[0]))
                boost = yield -val
            total += 0 if boost is None else boost
        return total
    finally:
        events.append('sub-finally')


def pipeline(values, offset):
    try:
        with Guard('pipe'):
            acc = yield from sub_stream(values)
            yield acc + offset
            return acc
    finally:
        events.append('pipeline-finally')


bump = make_counter()
alias_a = [bump(2)]
alias_b = alias_a
stream = pipeline([10, 20, 30], seed)
"""


def _batch_for(unit: int) -> list[dict[str, ta.Any]]:
    return [
        {'sku': 'alpha', 'qty': 4 + (unit % 3), 'tier': 'vip', 'bump': 1},
        {'sku': 'beta', 'qty': 6, 'tier': 'bulk'},
        {'sku': 'promo-skip', 'qty': 1, 'tier': 'std'},
        {'sku': 'gamma', 'qty': 3, 'tier': 'vip', 'override': 39 + unit},
        {'sku': 'unknown-sku', 'qty': 2, 'tier': 'std'},
        {'sku': 'delta', 'qty': 9, 'tier': 'std'},
        {'sku': 'alpha', 'qty': -1, 'tier': 'std'},
    ]


def _catalog_for(unit: int) -> dict[str, dict[str, int]]:
    return {
        'alpha': {'price': 24 + unit},
        'beta': {'price': 17 + unit},
        'gamma': {'price': 35 + unit},
        'delta': {'price': 12 + unit},
    }


def _run_replay(
        replay_program: astvm.Program,
        unit: int,
) -> tuple[tuple[ta.Any, ...], tuple[ta.Any, ...], int]:
    vm = astvm.Interpreter()
    vm.set('seed', 11 + unit)
    vm.start(replay_program)
    vm.step(120 + (unit % 3) * 20)
    mid_snap = vm.checkpoint()
    vm.run()

    stream = vm.get_value('stream')
    if not isinstance(stream, astvm.ObjectRef):
        raise TypeError('expected guest generator reference')

    first_yield = vm.resume_value(stream)
    gen_snap = vm.checkpoint()

    branch_a = (
        first_yield,
        vm.resume_value(stream, mode='send', value=5),
        vm.resume_value(stream, mode='send', value=3),
        vm.resume_value(stream, mode='close'),
        vm.evaluate('alias_a is alias_b, bump(3), len(events)'),
    )

    vm.restore(gen_snap)
    exc_ref = vm.evaluate_value("ValueError('rebalance')")
    branch_b = (
        vm.resume_value(stream, mode='send', value=9),
        vm.resume_value(stream, mode='throw', value=exc_ref),
        vm.resume_value(stream, mode='send', value=4),
        vm.resume_value(stream, mode='close'),
        vm.evaluate('alias_a is alias_b, bump(1), len(events)'),
    )

    vm.restore(mid_snap)
    vm.run()
    replayed_stream = vm.get_value('stream')
    if not isinstance(replayed_stream, astvm.ObjectRef):
        raise TypeError('expected guest generator reference')
    if vm.resume_value(replayed_stream) != first_yield:
        raise RuntimeError('mid-execution checkpoint replay mismatch')

    return branch_a, branch_b, vm.steps_used


def _run_unit(
        program: astvm.Program,
        replay_program: astvm.Program,
        rules_module: astvm.SourceModule,
        unit: int,
) -> Result:
    catalog = _catalog_for(unit)
    audit_log: list[str] = []

    def lookup_price(sku: str) -> dict[str, int]:
        if sku not in catalog:
            raise astvm.CapabilityFailure('LookupError', sku)
        return catalog[sku]

    def audit_exit(cls: object, exc: object, _tb: object) -> bool:
        if exc is not None and (type(cls) is not astvm.ObjectRef or type(exc) is not astvm.ObjectRef):
            raise TypeError('expected guest exception references')
        audit_log.append('exit-exc' if exc is not None else 'exit')
        return False

    audit_handle = astvm.HostObject({
        'record': audit_log.append,
        '__enter__': lambda: audit_handle,
        '__exit__': astvm.HostCall(audit_exit, guest_arguments=True),
    })

    limits = astvm.Limits(steps=200_000, objects=50_000, allocation=2_000_000)
    vm = astvm.Interpreter(
        limits=limits,
        modules={
            'config': {'tax_pct': 8, 'discounts': {'vip': 15, 'bulk': 10}, 'threshold': 100},
            'rules': rules_module,
        },
    )
    vm.grant('lookup_price', lookup_price)
    vm.grant_object('audit', audit_handle)
    vm.set('batch', _batch_for(unit))

    vm.start(program)
    vm.step(200)
    vm.run()

    summary = vm.get('summary')
    rows = [{'qty': i + 1, 'weight': 4 + unit} for i in range(4)]
    score_res = vm.call(vm.get_value('score_batch'), rows, rows, bonus=unit + 2)
    eval_res = vm.evaluate('len(ledger), ordered[0].sku, len(events)')

    branch_a, branch_b, replay_steps = _run_replay(replay_program, unit)

    return summary, score_res, eval_res, branch_a, branch_b, vm.steps_used + replay_steps, len(audit_log)


def make_work() -> ta.Callable[[int], list[Result]]:
    compiler = astvm.Interpreter()
    program = compiler.prepare(_GUEST_PROGRAM, filename='guest-pipeline.py')
    replay_program = compiler.prepare(_REPLAY_PROGRAM, filename='guest-replay.py')
    rules_module = astvm.SourceModule(_RULES_SOURCE, filename='rules.py')

    def work(n: int) -> list[Result]:
        return [_run_unit(program, replay_program, rules_module, i) for i in range(n)]

    return work
