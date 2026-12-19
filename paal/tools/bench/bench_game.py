"""
The composition suite (docs/45): whole small programs, where the optimizations meet - six in the style of the
benchmarks game (nbody, fannkuch-redux, spectral-norm, binary-trees, fasta, mandelbrot), and four shaped like the glue
paal is for: a ray tracer over frozen-dataclass vectors and the same over NamedTuples (the escape-analysis targets of
the future, docs/45), frozen-dataclass records with validation, and an OO scheduler. Each `work` takes a few
milliseconds in the interpreter.

    python -m paal.tools.bench game [workload ...]
"""
import typing as ta


class Expr(str):
    """A workload arg given as an expression evaluated in the workload's namespace (as bench.Expr)."""

    __slots__ = ()


##

# float arithmetic on lists of floats, tuple unpacking in loops (benchmarks game)
_NBODY = """
PI = 3.14159265358979323
SOLAR_MASS = 4 * PI * PI
DAYS_PER_YEAR = 365.24

def make_bodies():
    return [
        [
            [
                0.0,
                0.0,
                0.0,
            ],
            [
                0.0,
                0.0,
                0.0,
            ],
            SOLAR_MASS,
        ],
        [
            [
                4.84143144246472090e+00,
                -1.16032004402742839e+00,
                -1.03622044471123109e-01,
            ],
            [
                1.66007664274403694e-03 * DAYS_PER_YEAR,
                7.69901118419740425e-03 * DAYS_PER_YEAR,
                -6.90460016972063023e-05 * DAYS_PER_YEAR,
            ],
            9.54791938424326609e-04 * SOLAR_MASS,
        ],
        [
            [
                8.34336671824457987e+00,
                4.12479856412430479e+00,
                -4.03523417114321381e-01,
            ],
            [
                -2.76742510726862411e-03 * DAYS_PER_YEAR,
                4.99852801234917238e-03 * DAYS_PER_YEAR,
                2.30417297573763929e-05 * DAYS_PER_YEAR,
            ],
            2.85885980666130812e-04 * SOLAR_MASS,
        ],
        [
            [
                1.28943695621391310e+01,
                -1.51111514016986312e+01,
                -2.23307578892655734e-01,
            ],
            [
                2.96460137564761618e-03 * DAYS_PER_YEAR,
                2.37847173959480950e-03 * DAYS_PER_YEAR,
                -2.96589568540237556e-05 * DAYS_PER_YEAR,
            ],
            4.36624404335156298e-05 * SOLAR_MASS,
         ],
        [
            [
                1.53796971148509165e+01,
                -2.59193146099879641e+01,
                1.79258772950371181e-01,
            ],
            [
                2.68067772490389322e-03 * DAYS_PER_YEAR,
                1.62824170038242295e-03 * DAYS_PER_YEAR,
                -9.51592254519715870e-05 * DAYS_PER_YEAR,
            ],
            5.15138902046611451e-05 * SOLAR_MASS,
        ],
    ]

def advance(bodies, pairs, dt, n):
    for _ in range(n):
        for (r1, v1, m1), (r2, v2, m2) in pairs:
            x1, y1, z1 = r1
            x2, y2, z2 = r2
            dx = x1 - x2
            dy = y1 - y2
            dz = z1 - z2
            d2 = dx * dx + dy * dy + dz * dz
            mag = dt / (d2 * d2 ** 0.5)
            b1 = m1 * mag
            b2 = m2 * mag
            v1[0] -= dx * b2
            v1[1] -= dy * b2
            v1[2] -= dz * b2
            v2[0] += dx * b1
            v2[1] += dy * b1
            v2[2] += dz * b1
        for r, (vx, vy, vz), m in bodies:
            r[0] += dt * vx
            r[1] += dt * vy
            r[2] += dt * vz

def energy(bodies, pairs):
    e = 0.0
    for (r1, v1, m1), (r2, v2, m2) in pairs:
        dx = r1[0] - r2[0]
        dy = r1[1] - r2[1]
        dz = r1[2] - r2[2]
        e -= (m1 * m2) / ((dx * dx + dy * dy + dz * dz) ** 0.5)
    for r, (vx, vy, vz), m in bodies:
        e += m * (vx * vx + vy * vy + vz * vz) / 2.0
    return e

def work(n):
    bodies = make_bodies()
    pairs = [(bodies[i], bodies[j]) for i in range(len(bodies)) for j in range(i + 1, len(bodies))]
    advance(bodies, pairs, 0.01, n)
    return round(energy(bodies, pairs), 9)
"""

# list permutations: slicing, slice assignment, index loops (benchmarks game fannkuch-redux)
_FANNKUCH = """
def work(n):
    perm1 = list(range(n))
    count = [0] * n
    max_flips = 0
    checksum = 0
    r = n
    perm_count = 0
    while True:
        while r != 1:
            count[r - 1] = r
            r -= 1
        perm = perm1[:]
        flips = 0
        k = perm[0]
        while k:
            perm[:k + 1] = perm[k::-1]
            flips += 1
            k = perm[0]
        if flips > max_flips:
            max_flips = flips
        checksum += flips if perm_count % 2 == 0 else -flips
        while True:
            if r == n:
                return checksum, max_flips
            p0 = perm1[0]
            for i in range(r):
                perm1[i] = perm1[i + 1]
            perm1[r] = p0
            count[r] -= 1
            if count[r] > 0:
                break
            r += 1
        perm_count += 1
"""

# a small float function called in nested loops (benchmarks game)
_SPECTRAL_NORM = """
def eval_a(i, j):
    return 1.0 / ((i + j) * (i + j + 1) // 2 + i + 1)

def a_times_u(u, n):
    out = []
    for i in range(n):
        s = 0.0
        for j in range(n):
            s += eval_a(i, j) * u[j]
        out.append(s)
    return out

def at_times_u(u, n):
    out = []
    for i in range(n):
        s = 0.0
        for j in range(n):
            s += eval_a(j, i) * u[j]
        out.append(s)
    return out

def work(n):
    u = [1.0] * n
    for _ in range(4):
        v = at_times_u(a_times_u(u, n), n)
        u = at_times_u(a_times_u(v, n), n)
    vbv = 0.0
    vv = 0.0
    for i in range(n):
        vbv += u[i] * v[i]
        vv += v[i] * v[i]
    return round((vbv / vv) ** 0.5, 9)
"""

# recursion building and walking tuples (benchmarks game)
_BINARY_TREES = """
def make_tree(d):
    if d == 0:
        return (None, None)
    d -= 1
    return (make_tree(d), make_tree(d))

def check_tree(node):
    left, right = node
    if left is None:
        return 1
    return 1 + check_tree(left) + check_tree(right)

def work(max_depth):
    total = check_tree(make_tree(max_depth + 1))
    long_lived = make_tree(max_depth)
    for d in range(4, max_depth + 1, 2):
        iterations = 2 ** (max_depth - d + 4)
        for _ in range(iterations):
            total += check_tree(make_tree(d))
    return total + check_tree(long_lived)
"""

# a method-based LCG, bisect, string joins (benchmarks game)
_FASTA = """
import bisect

IM = 139968
IA = 3877
IC = 29573

IUB = [
    ('a', 0.27),
    ('c', 0.12),
    ('g', 0.12),
    ('t', 0.27),
    ('B', 0.02),
    ('D', 0.02),
    ('H', 0.02),
    ('K', 0.02),
    ('M', 0.02),
    ('N', 0.02),
    ('R', 0.02),
    ('S', 0.02),
    ('V', 0.02),
    ('W', 0.02),
    ('Y', 0.02),
]

def cumulative(table):
    probs = []
    chars = []
    p = 0.0
    for c, q in table:
        p += q
        probs.append(p * IM)
        chars.append(c)
    return chars, probs

class Random:
    def __init__(self, seed):
        self.seed = seed

    def next(self):
        self.seed = (self.seed * IA + IC) % IM
        return self.seed

def random_fasta(table, n, rng):
    chars, probs = cumulative(table)
    lines = []
    line = []
    for _ in range(n):
        line.append(chars[bisect.bisect(probs, rng.next())])
        if len(line) == 60:
            lines.append(''.join(line))
            line = []
    lines.append(''.join(line))
    return lines

def work(n):
    lines = random_fasta(IUB, n, Random(42))
    return len(lines), sum(map(ord, lines[-2])), lines[0][:10]
"""

# a float function with an early-exit loop, called per pixel (benchmarks game, scalar)
_MANDELBROT = """
def pixel(cr, ci, limit):
    zr = 0.0
    zi = 0.0
    i = 0
    while i < limit:
        tr = zr * zr - zi * zi + cr
        zi = 2.0 * zr * zi + ci
        zr = tr
        if zr * zr + zi * zi > 4.0:
            return i
        i = i + 1
    return limit

def work(size):
    total = 0
    for y in range(size):
        ci = 2.0 * y / size - 1.0
        for x in range(size):
            cr = 2.0 * x / size - 1.5
            total += pixel(cr, ci, 50)
    return total
"""

# a tiny ray tracer over frozen-dataclass vectors: allocation-heavy method chains
_RAY_DC = """
import dataclasses as dc

@dc.dataclass(frozen=True)
class Vec:
    x: float
    y: float
    z: float

    def add(self, o):
        return Vec(self.x + o.x, self.y + o.y, self.z + o.z)

    def sub(self, o):
        return Vec(self.x - o.x, self.y - o.y, self.z - o.z)

    def scale(self, k):
        return Vec(self.x * k, self.y * k, self.z * k)

    def dot(self, o):
        return self.x * o.x + self.y * o.y + self.z * o.z

@dc.dataclass(frozen=True)
class Ray:
    origin: Vec
    direction: Vec

    def at(self, t):
        return self.origin.add(self.direction.scale(t))

@dc.dataclass(frozen=True)
class Sphere:
    center: Vec
    radius: float
    shade: float

    def hit(self, ray):
        oc = ray.origin.sub(self.center)
        b = oc.dot(ray.direction)
        c = oc.dot(oc) - self.radius * self.radius
        disc = b * b - c
        if disc < 0.0:
            return -1.0
        return -b - disc ** 0.5

SCENE = [
    Sphere(Vec(0.0, 0.0, -3.0), 1.0, 0.9),
    Sphere(Vec(1.5, 0.5, -4.0), 0.7, 0.6),
    Sphere(Vec(-1.5, -0.5, -2.5), 0.5, 0.3),
    Sphere(Vec(0.0, -101.0, -3.0), 100.0, 0.5),
]
LIGHT = Vec(0.577, 0.577, 0.577)

def trace(ray):
    best = 1e9
    hit = None
    for s in SCENE:
        t = s.hit(ray)
        if 0.001 < t < best:
            best = t
            hit = s
    if hit is None:
        return 0.1
    p = ray.at(best)
    n = p.sub(hit.center).scale(1.0 / hit.radius)
    lam = n.dot(LIGHT)
    return hit.shade * (lam if lam > 0.0 else 0.0)

def work(size):
    eye = Vec(0.0, 0.0, 0.0)
    total = 0.0
    for j in range(size):
        for i in range(size):
            d = Vec((i - size / 2) / size, (j - size / 2) / size, -1.0)
            total += trace(Ray(eye, d.scale(1.0 / d.dot(d) ** 0.5)))
    return round(total, 6)
"""

# the same ray tracer over NamedTuple vectors
_RAY_NT = """
import typing as ta


class Vec(ta.NamedTuple):
    x: float
    y: float
    z: float

    def add(self, o):
        return Vec(self.x + o.x, self.y + o.y, self.z + o.z)

    def sub(self, o):
        return Vec(self.x - o.x, self.y - o.y, self.z - o.z)

    def scale(self, k):
        return Vec(self.x * k, self.y * k, self.z * k)

    def dot(self, o):
        return self.x * o.x + self.y * o.y + self.z * o.z


class Ray(ta.NamedTuple):
    origin: Vec
    direction: Vec

    def at(self, t):
        return self.origin.add(self.direction.scale(t))


class Sphere(ta.NamedTuple):
    center: Vec
    radius: float
    shade: float

    def hit(self, ray):
        oc = ray.origin.sub(self.center)
        b = oc.dot(ray.direction)
        c = oc.dot(oc) - self.radius * self.radius
        disc = b * b - c
        if disc < 0.0:
            return -1.0
        return -b - disc ** 0.5

SCENE = [
    Sphere(Vec(0.0, 0.0, -3.0), 1.0, 0.9),
    Sphere(Vec(1.5, 0.5, -4.0), 0.7, 0.6),
    Sphere(Vec(-1.5, -0.5, -2.5), 0.5, 0.3),
    Sphere(Vec(0.0, -101.0, -3.0), 100.0, 0.5),
]
LIGHT = Vec(0.577, 0.577, 0.577)

def trace(ray):
    best = 1e9
    hit = None
    for s in SCENE:
        t = s.hit(ray)
        if 0.001 < t < best:
            best = t
            hit = s
    if hit is None:
        return 0.1
    p = ray.at(best)
    n = p.sub(hit.center).scale(1.0 / hit.radius)
    lam = n.dot(LIGHT)
    return hit.shade * (lam if lam > 0.0 else 0.0)

def work(size):
    eye = Vec(0.0, 0.0, 0.0)
    total = 0.0
    for j in range(size):
        for i in range(size):
            d = Vec((i - size / 2) / size, (j - size / 2) / size, -1.0)
            total += trace(Ray(eye, d.scale(1.0 / d.dot(d) ** 0.5)))
    return round(total, 6)
"""

# frozen-dataclass money / order lines with __post_init__ validation, summed per customer
_RECORDS = """
import dataclasses as dc

@dc.dataclass(frozen=True)
class Money:
    cents: int
    currency: str

    def __post_init__(self):
        if self.cents < 0:
            raise ValueError('negative')

    def plus(self, o):
        if o.currency != self.currency:
            raise ValueError('currency')
        return Money(self.cents + o.cents, self.currency)

@dc.dataclass(frozen=True)
class Line:
    sku: str
    qty: int
    unit: Money

    def total(self):
        return Money(self.unit.cents * self.qty, self.unit.currency)

@dc.dataclass(frozen=True)
class Order:
    id: int
    customer: str
    lines: tuple

    def total(self):
        t = Money(0, 'EUR')
        for line in self.lines:
            t = t.plus(line.total())
        return t

def make_orders(n):
    out = []
    for i in range(n):
        lines = tuple(
            Line('sku%d' % (i * 3 + k), 1 + (i + k) % 4, Money(100 + (i * 7 + k) % 900, 'EUR'))
            for k in range(1 + i % 3)
        )
        out.append(Order(i, 'c%d' % (i % 17), lines))
    return out

ORDERS = make_orders(300)

def work(orders):
    by_customer = {}
    for o in orders:
        t = o.total()
        prev = by_customer.get(o.customer)
        by_customer[o.customer] = t if prev is None else prev.plus(t)
    best = max(by_customer.items(), key=lambda kv: kv[1].cents)
    return best[0], best[1].cents, len(by_customer)
"""

# an OO task scheduler: subclasses, method dispatch, attribute updates, lists as queues
_SCHEDULER = """
class Packet:
    def __init__(self, dest, kind, data):
        self.dest = dest
        self.kind = kind
        self.data = data
        self.link = None

class Task:
    def __init__(self, ident, prio, sched):
        self.ident = ident
        self.prio = prio
        self.sched = sched
        self.inbox = []
        self.count = 0

    def receive(self, p):
        self.inbox.append(p)

    def run(self):
        raise NotImplementedError

class Worker(Task):
    def run(self):
        if not self.inbox:
            return False
        p = self.inbox.pop()
        self.count += 1
        p.data = (p.data * 31 + self.ident) % 1000003
        dest = (self.ident + p.data) % self.sched.nworkers
        self.sched.send(Packet(dest, p.kind, p.data))
        return True

class Logger(Task):
    def __init__(self, ident, prio, sched):
        super().__init__(ident, prio, sched)
        self.total = 0

    def run(self):
        if not self.inbox:
            return False
        p = self.inbox.pop()
        self.total += p.data
        self.count += 1
        self.sched.tasks[p.data % self.sched.nworkers].receive(Packet(0, 'again', p.data // 3))
        return True

class Scheduler:
    def __init__(self, nworkers):
        self.nworkers = nworkers
        self.tasks = [Worker(i, i % 3, self) for i in range(nworkers)]
        self.log = Logger(nworkers, 0, self)
        self.sent = 0

    def send(self, p):
        self.sent += 1
        if self.sent % 7 == 0:
            self.log.receive(p)
        else:
            self.tasks[p.dest].receive(p)

    def step(self):
        busy = False
        for t in self.tasks:
            if t.run():
                busy = True
        self.log.run()
        return busy

def work(n):
    s = Scheduler(8)
    for i in range(8):
        s.tasks[i].receive(Packet(i, 'seed', i * 11))
    steps = 0
    while steps < n and s.step():
        steps += 1
    return steps, s.sent, s.log.total, sum(t.count for t in s.tasks)
"""


GAME_WORKLOADS: ta.Mapping[str, tuple[str, ta.Any]] = frozendict({
    'nbody': (_NBODY, 400),
    'fannkuch': (_FANNKUCH, 7),
    'spectral_norm': (_SPECTRAL_NORM, 40),
    'binary_trees': (_BINARY_TREES, 8),
    'fasta': (_FASTA, 3000),
    'mandelbrot': (_MANDELBROT, 24),
    'ray_dc': (_RAY_DC, 16),
    'ray_nt': (_RAY_NT, 16),
    'records': (_RECORDS, Expr('ORDERS')),
    'scheduler': (_SCHEDULER, 300),
})
