"""
Cleanroom pure-stdlib Python 3.15 stress profiles targeting compiler recursion limits, local-class deopt storms,
and hostile post-warmup protocol/MRO mutations:
  - `deep_cfg_ssa`: medium-bytecode functions (~2.5-5 KB) expanding to deep CFG/SSA/copy/load chains under the
    default recursion limit (`sys.getrecursionlimit() == 1000`).
  - `local_class_storm`: per-call locally-defined classes (sync, generator, and coroutine methods sharing one
    `PyCodeObject` across unbounded receiver types) stressing PIC overflow and storm convergence.
  - `hostile_protocols`: phase-flipping dunders (`__hash__`, `__eq__`, `__len__`, `__getitem__`, `__iter__`,
    `__bool__`, `__getattr__`), mid-loop `cls.__bases__`/method swaps, and `T.__new__(T)` uninitialized instances.

Zero paal-specific imports or idioms; registered cleanly on `DEFAULT_REGISTRY`.
"""
import random

from .sourcegen import SourceProfile


##
# Profile: Deep CFG / SSA / Copy / Load chains under default recursion limit


class DeepCfgSsaProfile(SourceProfile):
    @property
    def name(self) -> str:
        return 'deep_cfg_ssa'

    def generate(self, rng: random.Random, seed: int) -> str:
        n_cfg = rng.randint(24, 34)
        n_ssa = rng.randint(40, 55)
        n_globals = 6
        g_init = [rng.randint(1, 29) for _ in range(n_globals)]
        mask = rng.choice((0xFFFF, 0x3FFFF, 0xFFFFF))

        lines = [
            f'CFG_MASK = {mask}',
        ]
        for gi, gv in enumerate(g_init):
            lines.append(f'G{gi} = {gv}')

        lines.extend([
            '',
            'class Box:',
            '    def __init__(self, v, w):',
            '        self.v = v',
            '        self.w = w',
            '',
            'class AltBox:',
            '    def __init__(self, v, w):',
            '        self.pad = 1',
            '        self.v = v',
            '        self.w = w',
            '',
            'def deep_branch_and_container_chain(x, flag):',
            '    acc = x',
            '    last_len = 0',
        ])

        # Generate a deep chain of conditional branches + container builds referencing globals/locals so the
        # lowered CFG expands past 1,000 basic blocks while remaining well under the bytecode size cap.
        for i in range(n_cfg):
            g_a = f'G{i % n_globals}'
            g_b = f'G{(i + 2) % n_globals}'
            k = (i * 7 + 3) % 19 + 1
            mode = i % 4
            if mode == 0:
                lines.extend([
                    f'    if (acc + {g_a}) & 1:',
                    f'        t_{i} = (acc, {g_a}, {g_b}, {k})',
                    f'        acc = (acc + t_{i}[1] + t_{i}[3]) & CFG_MASK',
                    f'        last_len = len(t_{i})',
                    '    else:',
                    f'        acc = (acc ^ ({g_b} + {k})) & CFG_MASK',
                ])
            elif mode == 1:
                lines.extend([
                    f'    if flag or ((acc + {i}) & 3) == 0:',
                    f'        l_{i} = [acc, {g_a}, {k}]',
                    f'        acc = (acc + l_{i}[0] + l_{i}[2]) & CFG_MASK',
                    f'        last_len = len(l_{i})',
                    '    else:',
                    f'        acc = (acc + {g_a} + {k}) & CFG_MASK',
                ])
            elif mode == 2:
                lines.extend([
                    f'    if (acc & 2) != 0:',
                    f'        d_{i} = {{"a": acc, "b": {g_a}, "c": {k}}}',
                    f'        acc = (acc + d_{i}["b"] + d_{i}["c"]) & CFG_MASK',
                    f'        last_len = len(d_{i})',
                    '    else:',
                    f'        acc = (acc - {k}) & CFG_MASK',
                ])
            else:
                lines.extend([
                    f'    if (acc + {k}) > {g_b}:',
                    f'        acc = ((acc + {g_a}) ^ {k}) & CFG_MASK',
                    '    else:',
                    f'        acc = (acc + {g_b} + 1) & CFG_MASK',
                ])

        lines.extend([
            '    return (acc, last_len)',
            '',
            'def deep_ssa_and_load_chain(box, seed_v):',
            '    a = seed_v',
            '    b = seed_v ^ 17',
        ])

        # Generate a long straight-line SSA/copy/bitwise/attribute-load chain exercising GCM, copy, and load passes.
        for i in range(n_ssa):
            k = (i * 11 + 5) % 31 + 1
            op_kind = i % 5
            if op_kind == 0:
                lines.append(f'    a = ((a + box.v + {k}) ^ (b & 255)) & CFG_MASK')
            elif op_kind == 1:
                lines.append(f'    b = ((b + box.w + {k}) ^ (a >> 1)) & CFG_MASK')
            elif op_kind == 2:
                lines.append(f'    if (a & 1) == 0:')
                lines.append(f'        a = (a + box.v + b) & CFG_MASK')
                lines.append('    else:')
                lines.append(f'        b = (b + box.w + {k}) & CFG_MASK')
            elif op_kind == 3:
                lines.append(f'    a = (a + (b & {k})) & CFG_MASK')
            else:
                lines.append(f'    b = (b ^ ((a + {k}) & 0x7FF)) & CFG_MASK')

        lines.extend([
            '    return (a, b, box.v + box.w)',
            '',
            'TARGETS = ("deep_branch_and_container_chain", "deep_ssa_and_load_chain")',
            'TYPICAL_STEPS = 3',
            'ADVERSARIAL_STEPS = 3',
            'MUTATE_PHASES = 1',
            '',
            'def run_typical(step):',
            '    r1 = deep_branch_and_container_chain(step * 13 + 5, (step & 1) == 0)',
            '    r2 = deep_ssa_and_load_chain(Box(step + 3, step + 7), step * 19 + 11)',
            '    return (r1, r2)',
            '',
            'def run_adversarial(step):',
            '    if step == 0:',
            '        return (',
            '            deep_branch_and_container_chain(576460752303423488, True),',
            '            deep_ssa_and_load_chain(AltBox(10**22, 9), 576460752303423487),',
            '        )',
            '    if step == 1:',
            '        return (',
            '            deep_branch_and_container_chain(-10**20, False),',
            '            deep_ssa_and_load_chain(Box(-5, 13), -999),',
            '        )',
            '    return (',
            '        deep_branch_and_container_chain(0, True),',
            '        deep_ssa_and_load_chain(AltBox(7, -11), 42),',
            '    )',
            '',
            'def mutate_state(phase):',
            '    global G0, G1, G2',
            '    G0 = 41 + phase * 3',
            '    G1 = 53 + phase * 5',
            '    G2 = 67 + phase * 7',
            '',
            'def refcount_probe(sentinels):',
            '    b = Box(1, 2)',
            '    t = (sentinels[0], sentinels[1], b)',
            '    out = deep_branch_and_container_chain(len(t), True)',
            '    return out[0] + len(sentinels)',
        ])
        return '\n'.join(lines) + '\n'


##
# Profile: Local-class factory storm (sync + generator + coroutine sharing one PyCodeObject)


class LocalClassStormProfile(SourceProfile):
    @property
    def name(self) -> str:
        return 'local_class_storm'

    def generate(self, rng: random.Random, seed: int) -> str:
        n_classes = rng.randint(10, 14)
        n_steps = rng.randint(4, 7)
        bias = rng.randint(1, 9)

        lines = [
            f'LC_BIAS = {bias}',
            f'LC_CLASSES = {n_classes}',
            f'LC_STEPS = {n_steps}',
            '',
            'class OuterCfg:',
            '    def __init__(self, scale):',
            '        self.scale = scale',
            '',
            'class SharedBase:',
            '    def __init__(self, base_v):',
            '        self.base_v = base_v',
            '',
            'def make_sync_counter(offset):',
            '    class LocalCounter:',
            '        def __init__(self, limit):',
            '            self.limit = limit',
            '            self.cur = 0',
            '            self.acc = offset',
            '            self.tag = offset + LC_BIAS',
            '',
            '        def step(self, cfg):',
            '            if self.cur >= self.limit:',
            '                return self.acc',
            '            self.cur += 1',
            '            self.acc += self.cur * cfg.scale + self.tag',
            '            return self.acc',
            '',
            '        def drain(self, cfg):',
            '            last = 0',
            '            while self.cur < self.limit:',
            '                last = self.step(cfg)',
            '            return (last, self.cur, self.tag)',
            '',
            '    return LocalCounter',
            '',
            'def make_stream_cls(delta):',
            '    class LocalStream:',
            '        def __init__(self, n):',
            '            self.n = n',
            '            self.idx = 0',
            '            self.total = 0',
            '',
            '        def gen(self):',
            '            while self.idx < self.n:',
            '                self.idx += 1',
            '                self.total += self.idx + delta + LC_BIAS',
            '                yield self.total',
            '',
            '        async def coro_sum(self):',
            '            s = 0',
            '            for v in self.gen():',
            '                s += v',
            '            return (s, self.total, self.idx)',
            '',
            '    return LocalStream',
            '',
            'def _drive_coro(coro):',
            '    try:',
            '        coro.send(None)',
            '    except StopIteration as stop:',
            '        return stop.value',
            '    return None',
            '',
            'def drive_local_factories(seed_v, n_classes):',
            '    cfg = OuterCfg((seed_v % 5) + 1)',
            '    acc = 0',
            '    for i in range(n_classes):',
            '        c_cls = make_sync_counter(i + seed_v)',
            '        obj = c_cls(LC_STEPS)',
            '        d = obj.drain(cfg)',
            '        acc = (acc + d[0] + d[1] + d[2]) & 0xFFFFFF',
            '        s_cls = make_stream_cls(i)',
            '        st = s_cls(LC_STEPS)',
            '        cs = _drive_coro(st.coro_sum())',
            '        acc = (acc + cs[0] + cs[1] + cs[2]) & 0xFFFFFF',
            '    return acc',
            '',
            'def drive_shared_base_subclasses(seed_v):',
            '    tot = 0',
            '    for i in range(10):',
            '        class LocalSub(SharedBase):',
            '            def __init__(self, v, extra):',
            '                super().__init__(v)',
            '                self.extra = extra',
            '',
            '            def value(self):',
            '                return self.base_v * 3 + self.extra + LC_BIAS',
            '',
            '        inst = LocalSub(seed_v + i, i * 2)',
            '        tot += inst.value()',
            '    return tot',
            '',
            'TARGETS = ("drive_local_factories", "drive_shared_base_subclasses")',
            'TYPICAL_STEPS = 3',
            'ADVERSARIAL_STEPS = 3',
            'MUTATE_PHASES = 1',
            '',
            'def run_typical(step):',
            '    return (',
            '        drive_local_factories(step + 1, LC_CLASSES),',
            '        drive_shared_base_subclasses(step + 2),',
            '    )',
            '',
            'def run_adversarial(step):',
            '    if step == 0:',
            '        class SubDict(dict):',
            '            pass',
            '        cls = make_sync_counter(9)',
            '        obj = cls(3)',
            '        obj.__dict__ = SubDict({"limit": 3, "cur": 0, "acc": 5, "tag": 2})',
            '        return obj.drain(OuterCfg(2))',
            '    if step == 1:',
            '        return drive_local_factories(10**20, 4)',
            '    return (drive_local_factories(step + 7, 16), drive_shared_base_subclasses(step + 100))',
            '',
            'def mutate_state(phase):',
            '    global LC_BIAS',
            '    LC_BIAS = 17 + phase * 3',
            '',
            'def refcount_probe(sentinels):',
            '    cls = make_sync_counter(1)',
            '    obj = cls(2)',
            '    obj.hold = sentinels[0]',
            '    res = obj.drain(OuterCfg(1))',
            '    obj.hold = None',
            '    return res[0] + len(sentinels)',
        ]
        return '\n'.join(lines) + '\n'


##
# Profile: Hostile post-warmup protocols, mid-loop __bases__/method swaps, and T.__new__(T) instances


class HostileProtocolsProfile(SourceProfile):
    @property
    def name(self) -> str:
        return 'hostile_protocols'

    def generate(self, rng: random.Random, seed: int) -> str:
        base_k = rng.randint(2, 11)
        loop_n = rng.randint(6, 12)

        lines = [
            f'HP_K = {base_k}',
            f'HP_N = {loop_n}',
            'HP_HOSTILE = 0',
            '',
            'class IntSub(int):',
            '    pass',
            '',
            'class DictSub(dict):',
            '    def __init__(self, v):',
            '        super().__init__(k=v)',
            '        self.tag = v',
            '',
            'class ListSub(list):',
            '    def __init__(self, items):',
            '        super().__init__(items)',
            '        self.label = "ok"',
            '',
            'class SlottedRec:',
            '    __slots__ = ("a", "b")',
            '    def __init__(self, a, b):',
            '        self.a = a',
            '        self.b = b',
            '',
            'class Shapeshifter:',
            '    def __init__(self, val, mode=0):',
            '        self.val = val',
            '        self.mode = mode',
            '',
            '    def _eff(self):',
            '        return self.mode if self.mode else HP_HOSTILE',
            '',
            '    def __hash__(self):',
            '        m = self._eff()',
            '        if m == 1:',
            '            return (self.val * 1000003) ^ 0x12345',
            '        if m == 2:',
            '            raise TypeError("hostile hash")',
            '        return self.val + 17',
            '',
            '    def __eq__(self, other):',
            '        m = self._eff()',
            '        if m == 1:',
            '            return "not-a-bool"',
            '        if m == 2:',
            '            return NotImplemented',
            '        if isinstance(other, Shapeshifter):',
            '            return self.val == other.val',
            '        return self.val == other',
            '',
            '    def __len__(self):',
            '        m = self._eff()',
            '        if m == 1:',
            '            return IntSub(max(0, self.val & 7))',
            '        if m == 2:',
            '            raise ValueError("hostile len")',
            '        return max(0, self.val & 7)',
            '',
            '    def __bool__(self):',
            '        m = self._eff()',
            '        if m == 1:',
            '            return (self.val & 1) == 0',
            '        if m == 2:',
            '            raise RuntimeError("hostile bool")',
            '        return self.val != 0',
            '',
            '    def __getitem__(self, idx):',
            '        m = self._eff()',
            '        if m == 1:',
            '            return f"s:{self.val}:{idx}"',
            '        if m == 2:',
            '            raise KeyError(("hostile", idx))',
            '        return self.val + idx + HP_K',
            '',
            '    def __iter__(self):',
            '        m = self._eff()',
            '        if m == 2:',
            '            raise RuntimeError("hostile iter")',
            '        if m == 1:',
            '            return iter((self.val, "alt", self.val + 1))',
            '        return iter((self.val, self.val + 1, self.val + 2))',
            '',
            '    def __getattr__(self, name):',
            '        m = self._eff()',
            '        if m == 2:',
            '            raise AttributeError(f"hostile:{name}")',
            '        if m == 1:',
            '            self.__dict__[name] = self.val + 99',
            '            return self.val + 99',
            '        return len(name) + self.val',
            '',
            'class BaseA:',
            '    def compute(self, x):',
            '        return x * 2 + HP_K',
            '',
            'class BaseB:',
            '    def compute(self, x):',
            '        return x * 5 - HP_K',
            '',
            'class Morph(BaseA):',
            '    pass',
            '',
            'def exercise_protocols(obj, other):',
            '    out = []',
            '    try:',
            '        out.append(("eq", bool(obj == other)))',
            '    except Exception as e:',
            '        out.append(("eq_err", type(e).__name__))',
            '    try:',
            '        d = {obj: 10, other: 20}',
            '        out.append(("dict", len(d), d.get(obj)))',
            '    except Exception as e:',
            '        out.append(("dict_err", type(e).__name__))',
            '    try:',
            '        out.append(("len", len(obj)))',
            '    except Exception as e:',
            '        out.append(("len_err", type(e).__name__))',
            '    try:',
            '        out.append(("bool", 1 if obj else 0))',
            '    except Exception as e:',
            '        out.append(("bool_err", type(e).__name__))',
            '    try:',
            '        out.append(("item", obj[2]))',
            '    except Exception as e:',
            '        out.append(("item_err", type(e).__name__))',
            '    try:',
            '        out.append(("iter", tuple(obj)))',
            '    except Exception as e:',
            '        out.append(("iter_err", type(e).__name__))',
            '    try:',
            '        out.append(("dyn", obj.missing_attr))',
            '    except Exception as e:',
            '        out.append(("dyn_err", type(e).__name__))',
            '    return tuple(out)',
            '',
            'def exercise_bases_and_method_swap(seed_v, do_swap):',
            '    m = Morph()',
            '    orig_bases = Morph.__bases__',
            '    orig_compute = BaseA.compute',
            '    acc = 0',
            '    try:',
            '        for i in range(HP_N):',
            '            if do_swap and i == HP_N // 2:',
            '                Morph.__bases__ = (BaseB,)',
            '            elif do_swap and i == HP_N - 2:',
            '                Morph.__bases__ = (BaseA,)',
            '                BaseA.compute = lambda self, x: x * 7 + 1',
            '            acc += m.compute(seed_v + i)',
            '    finally:',
            '        Morph.__bases__ = orig_bases',
            '        BaseA.compute = orig_compute',
            '    return acc',
            '',
            'def exercise_uninit_new(seed_v):',
            '    ds = DictSub.__new__(DictSub)',
            '    ls = ListSub.__new__(ListSub)',
            '    sr = SlottedRec.__new__(SlottedRec)',
            '    ds["x"] = seed_v',
            '    ls.append(seed_v + 1)',
            '    got_tag = "ok"',
            '    try:',
            '        _ = ds.tag',
            '    except AttributeError:',
            '        got_tag = "missing_tag"',
            '    got_slot = "ok"',
            '    try:',
            '        _ = sr.a',
            '    except AttributeError:',
            '        got_slot = "missing_slot"',
            '    sr.a = seed_v * 2',
            '    sr.b = seed_v + 3',
            '    return (ds["x"], ls[0], len(ds), len(ls), got_tag, got_slot, sr.a + sr.b)',
            '',
            'TARGETS = ("exercise_protocols", "exercise_bases_and_method_swap", "exercise_uninit_new")',
            'TYPICAL_STEPS = 3',
            'ADVERSARIAL_STEPS = 4',
            'MUTATE_PHASES = 2',
            '',
            'def run_typical(step):',
            '    a = Shapeshifter(step + 2, 0)',
            '    b = Shapeshifter(step + 3, 0)',
            '    return (',
            '        exercise_protocols(a, b),',
            '        exercise_bases_and_method_swap(step + 1, False),',
            '        exercise_uninit_new(step + 5),',
            '    )',
            '',
            'def run_adversarial(step):',
            '    if step == 0:',
            '        return exercise_protocols(Shapeshifter(4, 1), Shapeshifter(4, 1))',
            '    if step == 1:',
            '        return exercise_protocols(Shapeshifter(5, 2), Shapeshifter(6, 2))',
            '    if step == 2:',
            '        return exercise_bases_and_method_swap(step + 10, True)',
            '    return (',
            '        exercise_protocols(Shapeshifter(7, 1), Shapeshifter(8, 2)),',
            '        exercise_uninit_new(-step - 1),',
            '    )',
            '',
            'def mutate_state(phase):',
            '    global HP_K, HP_HOSTILE',
            '    HP_K = 19 + phase * 4',
            '    HP_HOSTILE = 1 if phase == 0 else 2',
            '',
            'def refcount_probe(sentinels):',
            '    sr = SlottedRec.__new__(SlottedRec)',
            '    sr.a = sentinels[0]',
            '    sr.b = sentinels[1]',
            '    ds = DictSub.__new__(DictSub)',
            '    ds["s"] = sentinels[2]',
            '    sr.a = None',
            '    sr.b = None',
            '    ds.clear()',
            '    return len(sentinels)',
        ]
        return '\n'.join(lines) + '\n'


STRESS_SOURCE_PROFILES: tuple[tuple[SourceProfile, float], ...] = (
    (DeepCfgSsaProfile(), 1.3),
    (LocalClassStormProfile(), 1.4),
    (HostileProtocolsProfile(), 1.5),
)
