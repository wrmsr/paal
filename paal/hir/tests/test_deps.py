"""
Watcher-driven compile dependencies (`DepSet`): dict, type (incl. base class), and function mutation invalidation,
in-flight post-call-out invalidation, dynamic `sys.monitoring` attachment, re-tier recovery, and concurrent mutation.
"""
import builtins
import sys
import threading

from ... import api
from ...testing import wait_jit_idle
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


def test_type_and_base_class_mutation_invalidates_deps() -> None:
    src = """
class Base:
    FACTOR = 2
    def scale(self, x):
        return x * Sub.FACTOR

class Sub(Base):
    def __init__(self, v):
        self.v = v

class Other:
    def __init__(self, v):
        self.v = v
    def scale(self, x):
        return x * 10

def run(items):
    t = 0
    for o in items:
        t += o.scale(o.v) + Sub.FACTOR
    return t
"""
    ns: dict = {'__builtins__': builtins}
    exec(compile(src, '<hir-deps-type>', 'exec'), ns)  # noqa: S102
    sub_cls, base_cls, other_cls, run = ns['Sub'], ns['Base'], ns['Other'], ns['run']
    items = [sub_cls(i) for i in range(10)]
    mixed = [sub_cls(i) if i % 2 == 0 else other_cls(i) for i in range(10)]

    with hir_session():
        md = drive(run, [(mixed,)])
        assert md['kind'] == 'hir' and md['deps'] is not None, md
        assert md['deps'].is_valid()
        assert run(items) == sum(i * 2 + 2 for i in range(10))

        # Mutating the BASE class attribute must invalidate Sub's watched GuardClassVersion immediately.
        base_cls.FACTOR = 3
        assert not md['deps'].is_valid()
        assert run(items) == sum(i * 3 + 3 for i in range(10))

        # After enough calls, engine re-tiers with the new class value without falling back to observed=True.
        for _ in range(120):
            assert run(items) == sum(i * 3 + 3 for i in range(10))
        assert wait_jit_idle()
        md2 = api.get_compiled_metadata(run)
        assert md2 is not None and md2['kind'] == 'hir' and not md2['observed'], md2
        assert run(items) == sum(i * 3 + 3 for i in range(10))


def test_function_mutation_between_and_during_callouts() -> None:
    src = """
def helper(x, k=1):
    return x + k

def mutate_default():
    helper.__defaults__ = (10,)

def mutate_code():
    def alt(x, k=1):
        return x * 100 + k
    helper.__code__ = alt.__code__

def call_across(x, hook):
    a = helper(x)
    hook()
    b = helper(x)
    return a, b
"""
    ns: dict = {'__builtins__': builtins}
    exec(compile(src, '<hir-deps-func>', 'exec'), ns)  # noqa: S102
    call_across = ns['call_across']
    mutate_default = ns['mutate_default']
    mutate_code = ns['mutate_code']
    noop = lambda: None  # noqa: E731

    with hir_session():
        md = drive(call_across, [(5, noop)])
        assert md['kind'] == 'hir' and md['deps'] is not None, md
        assert call_across(5, noop) == (6, 6)

        # Mid-function mutation inside a call-out must be seen by the very next spliced call!
        assert call_across(5, mutate_default) == (6, 15)
        assert not md['deps'].is_valid()
        assert call_across(5, noop) == (15, 15)

        # Recompile and test __code__ mutation mid-call-out as well.
        for _ in range(120):
            assert call_across(5, noop) == (15, 15)
        assert wait_jit_idle()
        assert call_across(5, mutate_code) == (15, 510)
        assert call_across(5, noop) == (510, 510)


def test_dynamic_monitoring_attached_inside_callout_sees_spliced_callee() -> None:
    src = """
def leaf(x):
    return x + 1

def caller(x, hook):
    a = leaf(x)
    hook()
    b = leaf(x)
    return a + b
"""
    ns: dict = {'__builtins__': builtins}
    exec(compile(src, '<hir-deps-mon>', 'exec'), ns)  # noqa: S102
    leaf, caller = ns['leaf'], ns['caller']
    mon = sys.monitoring
    tool = 4
    seen: list[str] = []

    def attach() -> None:
        mon.use_tool_id(tool, 'paal-deps-mon-test')
        mon.register_callback(tool, mon.events.PY_START, lambda code, off: seen.append(code.co_name))
        mon.set_local_events(tool, leaf.__code__, mon.events.PY_START)

    noop = lambda: None  # noqa: E731
    with hir_session():
        md = drive(caller, [(7, noop)])
        assert md['kind'] == 'hir' and md['deps'] is not None, md
        assert caller(7, noop) == 16
        try:
            assert caller(7, attach) == 16
            assert 'leaf' in seen, seen
        finally:
            if mon.get_tool(tool) is not None:
                mon.set_local_events(tool, leaf.__code__, 0)
                mon.register_callback(tool, mon.events.PY_START, None)
                mon.free_tool_id(tool)
        assert caller(7, noop) == 16


def test_concurrent_global_and_type_mutations_are_safe() -> None:
    src = """
K = 1

class Box:
    def __init__(self, v):
        self.v = v
    def get(self):
        return self.v + K

def work(b):
    s = 0
    for _ in range(20):
        s += b.get()
    return s
"""
    ns: dict = {'__builtins__': builtins}
    exec(compile(src, '<hir-deps-mt>', 'exec'), ns)  # noqa: S102
    box_cls, work = ns['Box'], ns['work']
    box = box_cls(3)
    stop = threading.Event()
    errors: list[BaseException] = []

    def mutator() -> None:
        try:
            i = 0
            while not stop.is_set():
                i += 1
                ns['K'] = (i % 5) + 1
                if i % 17 == 0:
                    box_cls.extra = i
        except BaseException as e:  # noqa: BLE001
            errors.append(e)

    with hir_session():
        drive(work, [(box,)])
        t = threading.Thread(target=mutator)
        t.start()
        try:
            for _ in range(400):
                res = work(box)
                assert 20 * 4 <= res <= 20 * 8, res
        finally:
            stop.set()
            t.join(timeout=10.0)
        assert not errors, errors


def test_watched_call_known_code_mutation() -> None:
    """Watched CallKnown elides the code check and invalidates cleanly on `__code__` mutation (even mid-callout)."""

    src = """
def big(x):
    # Too large to splice (>84 bytecode instrs) so caller emits a watched CallKnown.
    acc = x
    for i in range(1, 5):
        acc += i
    a = acc + 1
    b = a * 2
    c = b + 3
    d = c - 1
    e = d + a
    f = e + b
    g = f + c
    h = g + d
    i = h + e
    j = i + f
    k = j + g
    l = k + h
    m = l + i
    n = m + j
    o = n + k
    p = o + l
    q = p + m
    r = q + n
    s = r + o
    t = s + p
    u = t + q
    v = u + r
    w = v + s
    y = w + t
    z = y + u
    return z + v + w + y + z

def alt(x):
    return x + 999

def mutate():
    big.__code__ = alt.__code__

def caller(x, hook):
    u = big(x)
    hook()
    v = big(x)
    return u, v
"""
    ns: dict = {'__builtins__': builtins}
    exec(compile(src, '<hir-deps-callknown>', 'exec'), ns)  # noqa: S102
    big, caller, mutate = ns['big'], ns['caller'], ns['mutate']
    noop = lambda: None  # noqa: E731
    orig = big(3)

    with hir_session():
        drive(big, [(3,)])
        md = drive(caller, [(3, noop)])
        assert md['kind'] == 'hir' and md['deps'] is not None, md
        assert 'CallKnown' in graph_of(caller), graph_of(caller)
        assert caller(3, noop) == (orig, orig)
        assert caller(3, mutate) == (orig, 1002)
        assert not md['deps'].is_valid()
        assert caller(3, noop) == (1002, 1002)
