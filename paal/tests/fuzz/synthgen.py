"""
Compositional randomized Python program synthesizers targeting deep JIT optimizer and runtime edge cases.

Unlike fixed template profiles, these generators randomly assemble multi-function programs, class hierarchies,
loop aliasing graphs, 3-path profiling/adversarial harnesses, nested virtual ownership chains, pure-C signal
polling probes, closure generators, and shared-object concurrency factories across seeds.
"""
import random

from .sourcegen import SourceProfile


##
# Compositional Profile 1: Cross-object field aliasing loops & non-dominating side-arm clobbers


class SynthAliasLoopsProfile(SourceProfile):
    """
    Synthesizes random multi-field slotted/dict classes with:
    - Loops mixing cross-object field reads/writes (`s.f1 = o.f2`) and conditional rewrites of `o.f2`,
      both same-class (distinct offsets) and cross-class (shared or distinct offsets), probing scalar-field
      unbox reuse and alias tracking (`HIR-B1` class).
    - Pre-loop diamond side-arms mutating `o.__class__`, class attributes, or descriptors after a dominating
      guard, followed by a loop reading `o`'s fields, probing non-dominating clobber propagation (`HIR-B2` class).
    """

    @property
    def name(self) -> str:
        return 'synth_alias_loops'

    def generate(self, rng: random.Random, seed: int) -> str:
        use_float = rng.random() < 0.70
        same_class_pair = rng.random() < 0.70
        n_fields = rng.randint(2, 4)
        field_names = tuple(f'f{i}' for i in range(n_fields))
        dst_idx = rng.randrange(n_fields)
        src_idx = (dst_idx + rng.randint(1, n_fields - 1)) % n_fields
        dst_f = field_names[dst_idx]
        src_f = field_names[src_idx]
        aux_f = field_names[(src_idx + 1) % n_fields] if n_fields > 2 else dst_f

        loop_n = rng.randint(8, 18)
        cond_mod = rng.choice((2, 3, 4))
        cond_rem = rng.randrange(cond_mod)
        bump_val = rng.choice((0.25, 1.0, 2.5)) if use_float else rng.randint(1, 5)
        use_dict_cls = rng.random() < 0.35
        clobber_kind = rng.choice(('class_swap', 'prop_override', 'class_swap'))

        init_params = ', '.join(field_names)
        slots_decl = '' if use_dict_cls else f'    __slots__ = {field_names!r}'

        lines = [
            f'# seed={seed} use_float={use_float} same_class={same_class_pair} clobber={clobber_kind}',
            'class RecA:',
        ]
        if slots_decl:
            lines.append(slots_decl)
        lines.append(f'    def __init__(self, {init_params}):')
        for fn in field_names:
            lines.append(f'        self.{fn} = {fn}')
        lines.append('')

        lines.append('class RecB:')
        if slots_decl:
            lines.append(slots_decl)
        lines.append(f'    def __init__(self, {init_params}):')
        for fn in field_names:
            lines.append(f'        self.{fn} = {fn}')
        lines.append('')

        # Dict-backed base + subclass for `__class__` side-arm clobber (always legal in Python).
        lines.extend([
            'class MorphBase:',
            '    scale = 1',
            '    def __init__(self, a, b):',
            '        self.a = a',
            '        self.b = b',
            '',
            'class MorphSub(MorphBase):',
            '    scale = 3',
            '    @property',
            '    def a(self):',
            '        return self.__dict__.get("a", 0) * 10 + 7',
            '    @a.setter',
            '    def a(self, val):',
            '        self.__dict__["a"] = val',
            '',
            'class MorphAlt(MorphBase):',
            '    scale = 5',
            '    def __init__(self, a, b):',
            '        self.a = a + 100',
            '        self.b = b',
            '',
            'def _maybe_morph(o, mode):',
            '    # mode==1 keeps the side-arm hot during profiling without mutating o.__class__;',
            '    # mode==2/3 performs the real class swap during adversarial execution.',
            '    if mode == 2:',
            '        o.__class__ = MorphSub',
            '    elif mode == 3:',
            '        o.__class__ = MorphAlt',
            '    return o.scale',
            '',
        ])

        # Function 1: Cross-object / same-class scalar field loop (stresses HIR-B1).
        if use_float:
            acc_init = '0.0'
            expr_new = f'acc + {bump_val!r}'
        else:
            acc_init = '0'
            expr_new = f'acc + {bump_val}'

        lines.extend([
            'def cross_field_loop(s, o, n, flip):',
            f'    acc = {acc_init}',
            '    for i in range(n):',
            f'        # Read & unbox both s.{dst_f} and o.{src_f} before the conditional write to o.{src_f}.',
            f'        acc = acc + s.{dst_f} + o.{src_f}',
            f'        if flip and (i % {cond_mod} == {cond_rem}):',
            f'            o.{src_f} = {expr_new}',
            f'        s.{dst_f} = o.{src_f}',
        ])
        if aux_f not in (dst_f, src_f):
            lines.append(f'        s.{aux_f} = acc + {bump_val!r}')
        lines.extend([
            f'    return (acc, s.{dst_f}, o.{src_f})',
            '',
        ])

        # Function 2: Pre-loop diamond side-arm clobber after dominating guard (stresses HIR-B2).
        lines.extend([
            'def side_arm_hoist_loop(o, n, clobber_mode):',
            '    # Dominating field read establishes GuardType(MorphBase, o) before the diamond.',
            '    head = o.a + o.b',
            '    extra = 0',
            '    if clobber_mode != 0:',
            '        extra = _maybe_morph(o, clobber_mode)',
            '    # Conditional read+write in loop triggers scalarfields preheader LoadField via entry_facts.',
            '    total = float(head + extra)',
            '    for i in range(n):',
            '        if i & 1:',
            '            total = total + float(o.a)',
            '            o.a = total',
            '    return (total, type(o).__name__)',
            '',
        ])

        # Function 3: Combined entry driver.
        def _mk_args(base_expr: str) -> str:
            parts = []
            for idx in range(n_fields):
                if use_float:
                    parts.append(f'float({base_expr} + {idx + 1})')
                else:
                    parts.append(f'{base_expr} + {idx + 1}')
            return ', '.join(parts)

        other_cls = 'RecA' if same_class_pair else 'RecB'
        lines.extend([
            'def target_alias_loops(step, flip, clobber_mode, alias_same):',
            f'    s = RecA({_mk_args("step")})',
            f'    o = s if alias_same else {other_cls}({_mk_args("step + 5")})',
            f'    r1 = cross_field_loop(s, o, {loop_n}, flip)',
            '    m = MorphBase(step + 2, step + 4)',
            f'    r2 = side_arm_hoist_loop(m, {max(6, loop_n - 2)}, clobber_mode)',
            '    return (r1, r2)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 4',
            'MUTATE_PHASES = 1',
            'TARGETS = ("cross_field_loop", "side_arm_hoist_loop", "target_alias_loops")',
            '',
            'def run_typical(step):',
            '    # Warm both clobber_mode=0 and clobber_mode=1 so the pre-loop side-arm is hot (not pruned).',
            '    return target_alias_loops(step, True, step & 1, False)',
            '',
            'def run_adversarial(step):',
            '    modes = (2, 3, 2, 0)',
            '    return target_alias_loops(step + 3, step % 2 == 0, modes[step % 4], step % 2 == 1)',
            '',
            'def mutate_state(phase):',
            '    MorphBase.scale = 2 + phase',
            '',
            'def refcount_probe(sentinels):',
            '    s = RecA(' + ', '.join(f'sentinels[{i % 4}]' for i in range(n_fields)) + ')',
            '    o = RecB(' + ', '.join(f'sentinels[{(i + 1) % 4}]' for i in range(n_fields)) + ')',
            '    s.f0 = o.f0',
            '    m = MorphBase(sentinels[0], sentinels[1])',
            '    _ = (m.a, m.b)',
            '    return len(sentinels)',
        ])
        return '\n'.join(lines) + '\n'


##
# Compositional Profile 2: *args/**kw, kw-only defaults/required, and 3-path guard stitching


class SynthVarargsGuardsProfile(SourceProfile):
    """
    Synthesizes random `(*args, **kw)` wrappers, pure spliced inner callees, required and default
    keyword-only callees, and a 3-path profiling/adversarial harness:
    - Path A (`mode == 0`): hot empty `kw` warms guards at both calls.
    - Path B (`mode == 1`): mutates `kw[key] = val` and returns early so the mutator branch stays hot
      without failing the second call's guard during profiling.
    - Path C (`mode == 2`, adversarial): stitches Path B's mutation directly into the second call,
      catching stale `GuardEmptyDict` / mutable guard elimination (`HIR-B3` class).
    - Also includes spliced required & default kw-only + `**kw` callees (for `--depth-sweep` -> `RT-B5`).
    """

    @property
    def name(self) -> str:
        return 'synth_varargs_guards'

    def generate(self, rng: random.Random, seed: int) -> str:
        kw_key = rng.choice(('k', 'extra', 'flag', 'opt'))
        use_varargs_inner = rng.random() < 0.65
        bias = rng.randint(1, 13)
        use_posonly = rng.random() < 0.4

        if use_varargs_inner:
            sig_inner = '*args'
            inner_body = f'len(args) + {bias}'
        else:
            sig_inner = 'a, b'
            inner_body = f'a + b + {bias}'
        pos_prefix = 'a, /' if use_posonly else 'a'

        lines = [
            f'# seed={seed} kw_key={kw_key!r} varargs_inner={use_varargs_inner} posonly={use_posonly}',
            'class _DefaultTag:',
            "    __slots__ = ('v',)",
            '    def __init__(self, v):',
            '        self.v = v',
            '',
            f'_KW_DEFAULT_TAG = _DefaultTag({bias})',
            '',
            f'def pure_inner({sig_inner}):',
            f'    return {inner_body}',
            '',
            'def three_path_outer(mode, *args, **kw):',
            '    r1 = pure_inner(*args, **kw)',
            '    if mode >= 1:',
            f'        kw[{kw_key!r}] = mode + {bias}',
            '    if mode == 1:',
            '        return (r1, -1)',
            '    r2 = pure_inner(*args, **kw)',
            '    return (r1, r2)',
            '',
            'def _cb0(x): return x + 1',
            'def _cb1(x): return x + 2',
            'def _cb2(x): return x + 3',
            'def _cb3(x): return x + 4',
            'def _cb4(x): return x + 5',
            '_CBS = (_cb0, _cb1, _cb2, _cb3, _cb4)',
            '',
            f'def kwonly_req_callee(cb, {pos_prefix}, *, req_k, **kw):',
            '    # Polymorphic `cb` prevents leaf inlining so the spliced frame pushes via hir_push_callee.',
            '    return cb(a + req_k + len(kw))',
            '',
            f'def kwonly_def_callee(cb, {pos_prefix}, *, opt_k=_KW_DEFAULT_TAG, **kw):',
            '    val = opt_k.v if isinstance(opt_k, _DefaultTag) else int(opt_k)',
            '    return cb(a + val + len(kw))',
            '',
            'def splice_kwonly_driver(cb, step, pass_opt):',
            '    r_req = kwonly_req_callee(cb, step, req_k=step + 2)',
            '    if pass_opt:',
            '        r_def = kwonly_def_callee(cb, step, opt_k=step + 5)',
            '    else:',
            '        r_def = kwonly_def_callee(cb, step)',
            '    return (r_req, r_def)',
            '',
            'def target_varargs(step, mode):',
            '    cb = _CBS[step % 5]',
            '    r_tp = three_path_outer(mode, step + 1, step + 2)',
            '    r_kw = splice_kwonly_driver(cb, step, (step & 1) == 1)',
            '    return (r_tp, r_kw)',
            '',
            'TYPICAL_STEPS = 5',
            'ADVERSARIAL_STEPS = 3',
            'MUTATE_PHASES = 0',
            (
                'TARGETS = ("pure_inner", "three_path_outer", "kwonly_req_callee", '
                '"kwonly_def_callee", "splice_kwonly_driver", "target_varargs")'
            ),
            'REFCOUNT_WATCH = ("_KW_DEFAULT_TAG", "pure_inner", "three_path_outer", "kwonly_def_callee")',
            '',
            'def run_typical(step):',
            '    # Warm Path A (mode=0), Path B (mode=1, early return after kw mutation), and all 5 callbacks.',
            '    mode = 0 if (step % 2 == 0) else 1',
            '    return target_varargs(step, mode)',
            '',
            'def run_adversarial(step):',
            '    # Path C (mode=2) stitches Path B kw mutation into the second pure_inner(*args, **kw) call.',
            '    if step == 0:',
            '        return target_varargs(step + 1, 2)',
            '    if step == 1:',
            '        return three_path_outer(2, 10, 20)',
            '    return splice_kwonly_driver(_CBS[step % 5], step + 7, False)',
            '',
            'def refcount_probe(sentinels):',
            '    r0 = three_path_outer(0, 1, 2)',
            '    r1 = three_path_outer(1, 3, 4)',
            '    _ = splice_kwonly_driver(_CBS[0], 1, False)',
            '    return (r0[0], r1[0], len(sentinels))',
        ]
        return '\n'.join(lines) + '\n'


##
# Compositional Profile 3: Nested allocations, VirtualTuple, chained borrowed indexing & walrus drops


class SynthOwnershipPeaProfile(SourceProfile):
    """
    Synthesizes random spliced factory helpers returning 2- and 3-level nested tuples containing fresh
    slotted/dict instances, paired with callers that:
    - Chain tuple indexing (`t[i][j]`, `t[i][j][k]`)
    - Drop/rebind the container mid-expression via walrus (`(t[0][1], (t := None))[0]`) or local overwrite
    - Immediately allocate fresh instances of the same class to overwrite any prematurely freed memory
    Probes both chained borrowed-item ownership (`HIR-B4` class) and PEA `VirtualTuple` lifetime/refcount
    tracking (the live `VirtualTuple` UAF class).
    """

    @property
    def name(self) -> str:
        return 'synth_ownership_pea'

    def generate(self, rng: random.Random, seed: int) -> str:
        use_slots = rng.random() < 0.55
        depth = rng.choice((2, 3))
        pad_count = rng.randint(2, 6)
        cold_escape = rng.random() < 0.65

        box_slots = "    __slots__ = ('v', 'w')" if use_slots else ''
        lines = [
            f'# seed={seed} use_slots={use_slots} depth={depth} pad_count={pad_count}',
            'class Box:',
        ]
        if box_slots:
            lines.append(box_slots)
        lines.extend([
            '    def __init__(self, v, w=0):',
            '        self.v = v',
            '        self.w = w',
            '',
            'class HeapBox:',
            '    # Branch in __init__ keeps HeapBox as AllocInstance rather than VirtualRecord, stressing',
            '    # real heap-allocated instances nested inside PEA VirtualTuple containers.',
            '    def __init__(self, v):',
            '        if v < -999999:',
            '            v = 0',
            '        self.v = v',
            '',
            'def make_nested_1(n):',
            '    b = HeapBox(n * 3 + 1)',
            '    return ((1, b),)',
            '',
            'def make_nested_2(n):',
            '    b = Box(n * 3 + 1, n + 7)',
            '    return ((1, b), (2, Box(n + 2, n)))',
            '',
            'def make_nested_3(n):',
            '    b = Box(n * 5 + 3, n + 11)',
            '    return (((b, n), 1),)',
            '',
            'def walrus_drop_direct(n):',
            '    # Direct spliced nested VirtualTuple + walrus drop returning the extracted HeapBox.',
            '    t = make_nested_1(n)',
            '    return (t[0][1], (t := None))[0]',
            '',
            'def walrus_drop_spliced(n, escape):',
            '    t = make_nested_2(n)',
            '    if escape:' if cold_escape else '    if False:',
            '        kept = t',
            '        return (kept[0][1].v, kept[1][1].w)',
            '    picked = (t[0][1], (t := None))[0]',
            f'    _churn = [Box(-i, i) for i in range({pad_count})]',
            '    return (picked.v, picked.w, len(_churn))',
            '',
            'def walrus_drop_arg(t):',
            '    # External nested tuple argument: chained borrowed indexing surviving walrus SwapLocal+Release.',
            '    picked = (t[0][1], (t := None))[0]',
            f'    _churn = [Box(-i - 10, i) for i in range({pad_count})]',
            '    return (picked.v, picked.w, len(_churn))',
            '',
        ])

        if depth == 3:
            lines.extend([
                'def walrus_drop_deep(n):',
                '    t = make_nested_3(n)',
                '    picked = (t[0][0][0], (t := None))[0]',
                f'    _churn = [Box(-i - 20, i) for i in range({pad_count})]',
                '    return (picked.v, picked.w, len(_churn))',
                '',
            ])
        else:
            lines.extend([
                'def walrus_drop_deep(n):',
                '    t = ((Box(n + 1, n + 2), 9),)',
                '    x = t[0]',
                '    y = x[0]',
                '    t = None',
                '    x = None',
                f'    _churn = [Box(-i - 20, i) for i in range({pad_count})]',
                '    return (y.v, y.w, len(_churn))',
                '',
            ])

        lines.extend([
            'def target_ownership(step, escape):',
            '    r0 = walrus_drop_direct(step + 1)',
            '    r1 = walrus_drop_spliced(step + 1, escape)',
            '    r2 = walrus_drop_arg(((step, Box(step + 10, step + 20)),))',
            '    r3 = walrus_drop_deep(step + 2)',
            '    return (r0, r1, r2, r3)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 3',
            'MUTATE_PHASES = 0',
            (
                'TARGETS = ("make_nested_1", "make_nested_2", "make_nested_3", "walrus_drop_direct", '
                '"walrus_drop_spliced", "walrus_drop_arg", "walrus_drop_deep", "target_ownership")'
            ),
            '',
            'def run_typical(step):',
            '    return (walrus_drop_direct(step + 1).v, target_ownership(step, False))',
            '',
            'def run_adversarial(step):',
            '    return (walrus_drop_direct(step + 5).v, target_ownership(step + 5, step % 2 == 0))',
            '',
            'def refcount_probe(sentinels):',
            '    t = ((0, Box(sentinels[0], sentinels[1])),)',
            '    res = walrus_drop_arg(t)',
            '    _ = walrus_drop_spliced(2, False)',
            '    return (res[0] is sentinels[0], res[1] is sentinels[1])',
        ])
        return '\n'.join(lines) + '\n'


##
# Compositional Profile 4: Pure-C signal polling, closure generators, coroutine origin tracking & shared gens


class SynthSignalsGensProfile(SourceProfile):
    """
    Synthesizes programs exercising:
    - Pure-C stdlib operations (`re.Pattern.match`/`search`/`fullmatch`, `struct`, `BytesIO`) interleaved
      with field/global reads, with a Darwin/Linux-safe main-thread `SIGALRM` timer firing mid-backtrack
      in `run_adversarial` (`HIR-B1b` class).
    - Closure generators (`COPY_FREE_VARS`) and coroutines called via `CALL_FUNCTION_EX` (`*args`) plus
      `sys.set_coroutine_origin_tracking_depth(1)` toggling, with `REFCOUNT_WATCH` exposing the generator
      function objects (`RT-B2` class).
    - `SHARED_GEN_FACTORIES` for multi-threaded shared-generator chaos hammering (`RT-B7` class).
    """

    @property
    def name(self) -> str:
        return 'synth_signals_gens'

    def generate(self, rng: random.Random, seed: int) -> str:
        re_method = rng.choice(('match', 'search', 'fullmatch'))
        closure_bias = rng.randint(1, 11)
        gen_steps = rng.randint(3, 6)
        backtrack_n = 20  # ~35ms on CPython 3.15t (>250 PyErr_CheckSignals polls); 2ms timer fires deterministically.

        lines = [
            f'# seed={seed} re_method={re_method!r} closure_bias={closure_bias}',
            'import io',
            'import re',
            'import signal',
            'import struct',
            'import sys',
            'import threading',
            '',
            'PAT = re.compile(r"(a+)+b")',
            'ST = struct.Struct("<ii")',
            '',
            'class FlagState:',
            "    __slots__ = ('stop', 'hits')",
            '    def __init__(self):',
            '        self.stop = False',
            '        self.hits = 0',
            '',
            'def regex_and_field(state, text):',
            '    before = state.stop',
            f'    m = PAT.{re_method}(text)',
            '    after = state.stop',
            '    return (before, after, m is not None)',
            '',
            'def run_regex_with_signal(text, arm_signal):',
            '    state = FlagState()',
            '    can_sig = (',
            '        arm_signal and',
            '        hasattr(signal, "SIGALRM") and',
            '        hasattr(signal, "setitimer") and',
            '        threading.current_thread() is threading.main_thread()',
            '    )',
            '    if not can_sig:',
            '        a, b, matched = regex_and_field(state, text)',
            '        return (a, b, state.stop, matched)',
            '    def _on_alarm(_signum, _frame):',
            '        state.stop = True',
            '        state.hits += 1',
            '    prev = signal.signal(signal.SIGALRM, _on_alarm)',
            '    try:',
            '        signal.setitimer(signal.ITIMER_REAL, 0.002)',
            '        a, b, matched = regex_and_field(state, text)',
            '    finally:',
            '        signal.setitimer(signal.ITIMER_REAL, 0.0)',
            '        signal.signal(signal.SIGALRM, prev)',
            '    return (a, b, state.stop, matched)',
            '',
            'def _make_closure_gen_fn(base):',
            '    def _cgen(x, y):',
            '        acc = base + x',
            f'        for i in range({gen_steps}):',
            '            acc = acc + y + i',
            '            yield acc',
            '    return _cgen',
            '',
            f'CLOSURE_GEN = _make_closure_gen_fn({closure_bias})',
            '',
            'def plain_gen(x, y):',
            f'    for i in range({gen_steps}):',
            '        yield x + y * i',
            '',
            'async def simple_coro(x, y):',
            '    return x * 2 + y',
            '',
            'def call_gen_ex(gfn, args):',
            '    g = gfn(*args)',
            '    out = 0',
            '    for v in g:',
            '        out = out + v',
            '    return out',
            '',
            'def call_coro_ex(cfn, args):',
            '    c = cfn(*args)',
            '    try:',
            '        c.send(None)',
            '    except StopIteration as e:',
            '        return e.value',
            '    finally:',
            '        c.close()',
            '    return None',
            '',
            'def pure_c_io_struct(n):',
            '    buf = io.BytesIO()',
            '    buf.write(ST.pack(n, n + 1))',
            '    raw = buf.getvalue()',
            '    return ST.unpack_from(raw, 0)',
            '',
            'def target_signals_gens(step, text, arm_signal, track_origin):',
            '    r_re = run_regex_with_signal(text, arm_signal)',
            '    r_cg = call_gen_ex(CLOSURE_GEN, (step, 2))',
            '    r_pg = call_gen_ex(plain_gen, (step, 3))',
            '    prev_depth = sys.get_coroutine_origin_tracking_depth()',
            '    try:',
            '        if track_origin:',
            '            sys.set_coroutine_origin_tracking_depth(1)',
            '        r_co = call_coro_ex(simple_coro, (step, 4))',
            '    finally:',
            '        sys.set_coroutine_origin_tracking_depth(prev_depth)',
            '    r_io = pure_c_io_struct(step)',
            '    return (r_re, r_cg, r_pg, r_co, r_io)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 2',
            'MUTATE_PHASES = 0',
            (
                'TARGETS = ("regex_and_field", "call_gen_ex", "call_coro_ex", '
                '"pure_c_io_struct", "target_signals_gens")'
            ),
            'REFCOUNT_WATCH = ("CLOSURE_GEN", "plain_gen", "simple_coro")',
            '',
            'def _make_shared_gen():',
            '    return plain_gen(1, 2)',
            '',
            'def _make_shared_closure_gen():',
            '    return CLOSURE_GEN(3, 4)',
            '',
            'SHARED_GEN_FACTORIES = (_make_shared_gen, _make_shared_closure_gen)',
            '',
            'def run_typical(step):',
            '    return target_signals_gens(step, "aaaaaab", False, False)',
            '',
            'def run_adversarial(step):',
            '    if step == 0:',
            f'        return target_signals_gens(step + 1, "a" * {backtrack_n} + "c", True, True)',
            '    return target_signals_gens(step + 2, "aaab", False, True)',
            '',
            'def refcount_probe(sentinels):',
            '    _ = call_gen_ex(CLOSURE_GEN, (1, 2))',
            '    prev_depth = sys.get_coroutine_origin_tracking_depth()',
            '    try:',
            '        sys.set_coroutine_origin_tracking_depth(1)',
            '        _ = call_coro_ex(simple_coro, (1, 2))',
            '    finally:',
            '        sys.set_coroutine_origin_tracking_depth(prev_depth)',
            '    return len(sentinels)',
        ]
        return '\n'.join(lines) + '\n'


SYNTH_SOURCE_PROFILES: tuple[tuple[SourceProfile, float], ...] = (
    (SynthAliasLoopsProfile(), 1.8),
    (SynthVarargsGuardsProfile(), 1.8),
    (SynthOwnershipPeaProfile(), 1.8),
    (SynthSignalsGensProfile(), 1.6),
)
