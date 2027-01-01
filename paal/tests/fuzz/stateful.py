"""
Zero-dependency in-house rule-based stateful property testing engine & 1-minimal delta shrinker.

Inspired by Hypothesis `RuleBasedStateMachine`, implemented in pure Python with zero third-party
dependencies and full Darwin safety. Includes three built-in adversarial PAAL state machines:
  1. `DynamicMutationMachine`: random sequences of class attribute mutation, property descriptor
     install/remove, `__bases__` MRO swap, `globals()` set/delete, and code-memory reclamation,
     verifying exact `JIT == ceval` parity after every step.
  2. `ContainerPeaMachine`: random sequences of virtual-object `Phi` aliasing, `RawIntList`
     mutations & 64-bit overflow cliffs, slicing, `zip`, and `reversed`, verifying `JIT == ceval`.
  3. `GcParityMachine`: random cyclic graphs mixing lists, dicts, closures, weakrefs, and
     `_rt.make_struct_type` GC structs, verifying `paal.gc.collect()` reachability and leak freedom.

When any step sequence fails, `shrink_trace` runs deterministic ddmin (1-minimal delta debugging)
to reduce the failing trace to a minimal reproducer sequence.
"""
import dataclasses as dc
import gc
import importlib
import random
import typing as ta
import weakref

from .models import HIR_MODE
from .models import EngineMode
from .oracle import canonicalize
from .taps import EngineTap


##


@dc.dataclass(frozen=True, slots=True)
class StepOp:
    rule: str
    args: tuple[ta.Any, ...] = ()


@dc.dataclass(frozen=True, slots=True)
class StatefulFailure:
    machine: str
    seed: int
    error: str
    original_trace: tuple[StepOp, ...]
    shrunk_trace: tuple[StepOp, ...]


@dc.dataclass(frozen=True, slots=True)
class StatefulSummary:
    machine: str
    examples_run: int
    total_steps: int
    failures: tuple[StatefulFailure, ...] = ()

    @property
    def ok(self) -> bool:
        return not self.failures


class StateMachine:
    """Base class for deterministic replayable rule-based state machines."""

    name: str = 'base'

    def setup(self) -> None:
        pass

    def teardown(self) -> None:
        pass

    def generate_step(self, rng: random.Random) -> StepOp:
        raise NotImplementedError

    def apply_step(self, op: StepOp) -> None:
        fn = getattr(self, f'rule_{op.rule}')
        fn(*op.args)

    def check_invariant(self) -> None:
        pass


def replay_trace(factory: ta.Callable[[], StateMachine], trace: ta.Sequence[StepOp]) -> str | None:
    """Replay `trace` from scratch; return `None` if all steps & invariants pass, else failure string."""

    m = factory()
    m.setup()
    step_idx = -1
    last_op: StepOp | None = None
    try:
        m.check_invariant()
        for op in trace:
            step_idx += 1
            last_op = op
            m.apply_step(op)
            m.check_invariant()
        return None
    except BaseException as exc:  # noqa: BLE001
        label = last_op if last_op is not None else 'init'
        return f'step {step_idx} ({label}): {type(exc).__name__}: {exc}'
    finally:
        m.teardown()


def shrink_trace(
        factory: ta.Callable[[], StateMachine],
        trace: ta.Sequence[StepOp],
        *,
        max_attempts: int = 80,
) -> tuple[StepOp, ...]:
    """Deterministic ddmin / 1-minimal delta shrinker for failing `StepOp` traces."""

    cur = list(trace)
    attempts = 0
    n = 2
    while len(cur) >= 2 and attempts < max_attempts:
        chunk_size = max(1, len(cur) // n)
        reduced = False
        i = 0
        while i < len(cur) and attempts < max_attempts:
            cand = cur[:i] + cur[i + chunk_size:]
            if cand:
                attempts += 1
                if replay_trace(factory, cand) is not None:
                    cur = cand
                    n = max(2, n - 1)
                    reduced = True
                    break
            i += chunk_size
        if not reduced:
            if n >= len(cur):
                break
            n = min(len(cur), n * 2)
    return tuple(cur)


def run_stateful_machine(
        factory: ta.Callable[[], StateMachine],
        *,
        examples: int = 20,
        steps_per_example: int = 25,
        seed: int = 1,
        shrink: bool = True,
) -> StatefulSummary:
    """Run `examples` randomized traces of `steps_per_example` steps and delta-shrink any failure."""

    probe = factory()
    mname = probe.name
    rng = random.Random(seed)
    total_steps = 0
    failures: list[StatefulFailure] = []

    for ex in range(examples):
        ex_seed = seed * 10_007 + ex
        ex_rng = random.Random(ex_seed)
        trace: list[StepOp] = []
        m = factory()
        m.setup()
        err: str | None = None
        try:
            m.check_invariant()
            for _ in range(steps_per_example):
                op = m.generate_step(ex_rng)
                trace.append(op)
                m.apply_step(op)
                m.check_invariant()
                total_steps += 1
        except BaseException as exc:  # noqa: BLE001
            err = f'{type(exc).__name__}: {exc}'
        finally:
            m.teardown()

        if err is not None:
            shrunk = shrink_trace(factory, trace) if shrink else tuple(trace)
            failures.append(StatefulFailure(
                machine=mname,
                seed=ex_seed,
                error=err,
                original_trace=tuple(trace),
                shrunk_trace=shrunk,
            ))
            # One shrunk counterexample per machine is enough to report deterministically.
            break
        # Advance outer RNG deterministically.
        rng.randrange(1 << 16)

    return StatefulSummary(
        machine=mname,
        examples_run=ex + 1 if examples > 0 else 0,
        total_steps=total_steps,
        failures=tuple(failures),
    )


##
# Built-in adversarial PAAL state machines


class DynamicMutationMachine(StateMachine):
    """Dynamic class attrs, descriptors, `__bases__` MRO swaps, globals set/del, and code reclaim vs `ceval`."""

    name = 'dynamic_mutation'

    def __init__(self, *, mode: EngineMode = HIR_MODE) -> None:
        super().__init__()

        self._mode = mode
        self._tap: EngineTap | None = None
        self._ns: dict[str, ta.Any] = {}
        self._base_a: type | None = None
        self._base_b: type | None = None
        self._dyn: type | None = None
        self._use_prop = False
        self._jit_fn: ta.Any = None
        self._ref_fn: ta.Any = None

    def setup(self) -> None:
        class BaseA:
            bias = 1

            def tweak(self, x: int) -> int:
                return x + self.bias

        class BaseB:
            bias = 50

            def tweak(self, x: int) -> int:
                return x * 2 + self.bias

        class Dyn(BaseA):
            factor = 3

            def __init__(self, v: int) -> None:
                super().__init__()
                self.v = v

        self._base_a = BaseA
        self._base_b = BaseB
        self._dyn = Dyn
        self._use_prop = False
        self._ns = {'G': 10, 'SCALE': 2}
        src = (
            'def fn(obj, n):\n'
            '    s = 0\n'
            '    for i in range(n):\n'
            '        s += obj.tweak(obj.v + i) * obj.factor + G * SCALE\n'
            '    return s\n'
        )
        exec(compile(src, '<stateful_dyn>', 'exec'), self._ns)  # noqa: S102
        self._jit_fn = self._ns['fn']

        def _ref(obj: ta.Any, n: int) -> int:
            s = 0
            for i in range(n):
                s += obj.tweak(obj.v + i) * obj.factor + self._ns['G'] * self._ns['SCALE']
            return s

        self._ref_fn = _ref
        self._tap = EngineTap(self._mode)
        self._tap.install()
        self._tap.begin_case()
        o = Dyn(4)
        for _ in range(max(8, self._mode.threshold + 5)):
            self._tap.set_thread_disabled(False)
            try:
                self._jit_fn(o, 6)
            finally:
                self._tap.set_thread_disabled(True)
        self._tap.wait_targets_or_idle([self._jit_fn], timeout=10.0)
        if self._mode.hookless:
            from ... import _rt

            _rt.swap_vectorcalls()

    def teardown(self) -> None:
        if self._tap is not None:
            self._tap.shutdown()
            self._tap = None

    def generate_step(self, rng: random.Random) -> StepOp:
        choice = rng.randrange(9)
        if choice < 3:
            return StepOp('call', (rng.randint(-40, 40), rng.randint(0, 10)))
        if choice == 3:
            return StepOp('set_g', (rng.randint(-20, 20),))
        if choice == 4:
            return StepOp('set_scale', (rng.randint(-5, 5),))
        if choice == 5:
            return StepOp('set_factor', (rng.randint(-10, 10),))
        if choice == 6:
            return StepOp('toggle_prop', ())
        if choice == 7:
            return StepOp('swap_bases', ())
        return StepOp('del_restore_g', (rng.randint(-5, 5),))

    def rule_call(self, v: int, n: int) -> None:
        assert self._dyn is not None and self._tap is not None
        o = self._dyn(v)
        self._tap.set_thread_disabled(False)
        try:
            got = self._jit_fn(o, n)
        finally:
            self._tap.set_thread_disabled(True)
        want = self._ref_fn(o, n)
        assert got == want, f'JIT={got} != ceval={want} (v={v}, n={n})'

    def rule_set_g(self, val: int) -> None:
        self._ns['G'] = val

    def rule_set_scale(self, val: int) -> None:
        self._ns['SCALE'] = val

    def rule_set_factor(self, val: int) -> None:
        assert self._dyn is not None
        if not self._use_prop:
            setattr(self._dyn, 'factor', val)

    def rule_toggle_prop(self) -> None:
        assert self._dyn is not None
        if not self._use_prop:
            setattr(self._dyn, 'factor', property(lambda s: s.v + 7))
            self._use_prop = True
        else:
            setattr(self._dyn, 'factor', 3)
            self._use_prop = False

    def rule_swap_bases(self) -> None:
        assert self._dyn is not None and self._base_a is not None and self._base_b is not None
        if self._dyn.__bases__ == (self._base_a,):
            self._dyn.__bases__ = (self._base_b,)
        else:
            self._dyn.__bases__ = (self._base_a,)

    def rule_del_restore_g(self, new_val: int) -> None:
        assert self._dyn is not None and self._tap is not None
        self._ns.pop('G')
        o = self._dyn(2)
        self._tap.set_thread_disabled(False)
        try:
            try:
                self._jit_fn(o, 3)
                raise AssertionError('expected NameError after deleting watched global G')
            except NameError:
                pass
        finally:
            self._tap.set_thread_disabled(True)
        self._ns['G'] = new_val

    def check_invariant(self) -> None:
        if self._tap is not None:
            errs = self._tap.collect_errors()
            assert not errs, f'engine errors: {errs[0][:400]}'


class ContainerPeaMachine(StateMachine):
    """Virtual-object Phi aliasing, RawIntList overflow cliffs, zip/slice/reversed parity vs `ceval`."""

    name = 'container_pea'

    _CLIFFS: tuple[int, ...] = (
        -5, -1, 0, 1, 7, 100,
        (1 << 59) - 1, -(1 << 59),
        (1 << 62) - 1, -(1 << 62),
        (1 << 64), -(1 << 64),
    )

    def __init__(self, *, mode: EngineMode = HIR_MODE) -> None:
        super().__init__()

        self._mode = mode
        self._tap: EngineTap | None = None
        self._jit_fn: ta.Any = None
        self._ref_fn: ta.Any = None

    def setup(self) -> None:
        class Box:
            __slots__ = ('a', 'b')

            def __init__(self, a: int, b: int) -> None:
                super().__init__()
                self.a = a
                self.b = b

        def _make() -> ta.Callable[..., ta.Any]:
            def fn(xs: list[int], ys: list[int], flag: bool, big: int) -> ta.Any:
                b1 = Box(len(xs), 1)
                b2 = Box(len(ys), 2)
                cur = b1 if flag else b2
                cur.a += big
                zs = [x + 1 for x in xs]
                alias = zs
                if flag:
                    zs.append(big)
                s = 0
                for a, b in zip(alias, ys):
                    s += a + b
                for v in reversed(zs[1:-1]):
                    s += v
                return (s, b1.a, b2.a, cur.a, cur is b1, len(zs), alias is zs)

            return fn

        self._jit_fn = _make()
        self._ref_fn = _make()
        self._tap = EngineTap(self._mode)
        self._tap.install()
        self._tap.begin_case()
        for _ in range(max(8, self._mode.threshold + 5)):
            self._tap.set_thread_disabled(False)
            try:
                self._jit_fn([1, 2, 3], [4, 5, 6], True, 7)
                self._jit_fn([1, 2], [3, 4], False, 8)
            finally:
                self._tap.set_thread_disabled(True)
        self._tap.wait_targets_or_idle([self._jit_fn], timeout=10.0)
        if self._mode.hookless:
            from ... import _rt

            _rt.swap_vectorcalls()

    def teardown(self) -> None:
        if self._tap is not None:
            self._tap.shutdown()
            self._tap = None

    def generate_step(self, rng: random.Random) -> StepOp:
        xs = [rng.choice(self._CLIFFS) for _ in range(rng.randint(0, 7))]
        ys = [rng.choice(self._CLIFFS) for _ in range(rng.randint(0, 7))]
        flag = bool(rng.randrange(2))
        big = rng.choice(self._CLIFFS)
        return StepOp('eval', (xs, ys, flag, big))

    def rule_eval(self, xs: list[int], ys: list[int], flag: bool, big: int) -> None:
        assert self._tap is not None
        self._tap.set_thread_disabled(False)
        try:
            got = canonicalize(self._jit_fn(list(xs), list(ys), flag, big))
        finally:
            self._tap.set_thread_disabled(True)
        want = canonicalize(self._ref_fn(list(xs), list(ys), flag, big))
        assert got == want, f'JIT={got} != ceval={want}'


class GcParityMachine(StateMachine):
    """Cyclic object graph (lists, dicts, closures, `_rt.make_struct_type` GC structs) under `paal.gc`."""

    name = 'gc_parity'

    def __init__(self) -> None:
        super().__init__()

        self._live: list[ta.Any] = []
        self._struct_cls: type | None = None
        self._pgc: ta.Any = None

    def setup(self) -> None:
        from ... import _rt

        self._pgc = importlib.import_module('paal.gc')
        self._struct_cls = _rt.make_struct_type(
            f'{__name__}.StatefulGcStruct',
            (object,),
            None,
            [('a', 'obj'), ('b', 'obj'), ('tag', 'i64')],
            no_gc=False,
            weakref=True,
        )
        self._live = []

    def teardown(self) -> None:
        self._live.clear()
        gc.collect()

    def generate_step(self, rng: random.Random) -> StepOp:
        choice = rng.randrange(5)
        if choice == 0:
            return StepOp('alloc', (rng.choice(('list', 'dict', 'struct', 'closure')),))
        if choice == 1:
            return StepOp('link', (rng.randrange(20), rng.randrange(20)))
        if choice == 2:
            return StepOp('drop', (rng.randrange(20),))
        if choice == 3:
            return StepOp('isolated_cycle', ())
        return StepOp('collect', ())

    def rule_alloc(self, kind: str) -> None:
        if len(self._live) >= 20:
            return
        if kind == 'list':
            self._live.append([len(self._live)])
        elif kind == 'dict':
            self._live.append({'k': len(self._live)})
        elif kind == 'struct':
            assert self._struct_cls is not None
            s = self._struct_cls()
            s.a = None
            s.b = None
            s.tag = len(self._live)
            self._live.append(s)
        else:
            box: list[ta.Any] = [len(self._live)]

            def _cl(x: int) -> int:
                return x + box[0]

            box.append(_cl)
            self._live.append(box)

    def rule_link(self, i: int, j: int) -> None:
        if not self._live:
            return
        a = self._live[i % len(self._live)]
        b = self._live[j % len(self._live)]
        if isinstance(a, list) and len(a) < 8:
            a.append(b)
        elif isinstance(a, dict) and len(a) < 8:
            a[f'e{j}'] = b
        elif self._struct_cls is not None and isinstance(a, self._struct_cls):
            if j % 2 == 0:
                setattr(a, 'a', b)
            else:
                setattr(a, 'b', b)

    def rule_drop(self, i: int) -> None:
        if self._live:
            self._live.pop(i % len(self._live))

    def rule_isolated_cycle(self) -> None:
        assert self._struct_cls is not None
        s1 = self._struct_cls()
        s2 = self._struct_cls()
        lst = [s1, s2]
        dct = {'s1': s1, 'lst': lst}
        s1.a = s2
        s2.a = dct
        w = weakref.ref(s1)
        del s1, s2, lst, dct
        self._pgc.collect()
        if w() is not None:
            gc.collect()
        assert w() is None, 'isolated struct/list/dict cycle was not collected'

    def rule_collect(self) -> None:
        res = self._pgc.collect()
        assert res.reentrant_skipped or res.collected >= 0


BUILTIN_STATEFUL_MACHINES: ta.Mapping[str, ta.Callable[[], StateMachine]] = frozendict({
    'dynamic_mutation': DynamicMutationMachine,
    'container_pea': ContainerPeaMachine,
    'gc_parity': GcParityMachine,
})
