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
        backtrack_n = 20  # ~15-40ms; adaptive retry expands backtrack_n if timer coalesces or fires early.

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
            "    __slots__ = ('stop', 'done', 'hits')",
            '    def __init__(self):',
            '        self.stop = False',
            '        self.done = False',
            '        self.hits = 0',
            '',
            'def regex_and_field(state, text):',
            '    before = state.stop',
            f'    m = PAT.{re_method}(text)',
            '    after = state.stop',
            '    state.done = True',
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
            '        if not state.done:',
            '            state.stop = True',
            '            state.hits += 1',
            '    prev_handler = signal.signal(signal.SIGALRM, _on_alarm)',
            '    prev_itimer = signal.getitimer(signal.ITIMER_REAL)',
            '    try:',
            '        a, b, matched = False, False, False',
            '        for delay, extra in ((0.005, 0), (0.015, 2), (0.040, 4), (0.100, 6)):',
            '            state.stop = False',
            '            state.done = False',
            '            state.hits = 0',
            '            cur_text = text if extra == 0 else ("a" * (len(text) - 1 + extra) + "c")',
            '            signal.setitimer(signal.ITIMER_REAL, delay)',
            '            a, b, matched = regex_and_field(state, cur_text)',
            '            signal.setitimer(signal.ITIMER_REAL, 0.0)',
            '            if not a and state.hits > 0:',
            '                break',
            '    finally:',
            '        signal.setitimer(signal.ITIMER_REAL, 0.0)',
            '        signal.signal(signal.SIGALRM, prev_handler)',
            '        if prev_itimer[0] > 0.0 or prev_itimer[1] > 0.0:',
            '            signal.setitimer(signal.ITIMER_REAL, prev_itimer[0], prev_itimer[1])',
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


##
# Compositional Profile 5: Protocol-entry direct/frameless lifetimes, dict subclasses & vectorcall_entry


class SynthProtocolLifetimesProfile(SourceProfile):
    """
    Synthesizes programs hammering protocol-entry direct/frameless `CallGetter`/`CallDunder`,
    ephemeral receiver/argument lifetimes, plain vs polymorphic `dict` subclasses (`__missing__`,
    `__getitem__`, `__contains__`, `__len__`), hookless `vectorcall_entry`, and post-compile
    dunder hot-swapping (`mutate_state`).
    """

    @property
    def name(self) -> str:
        return 'synth_protocol_lifetimes'

    def generate(self, rng: random.Random, seed: int) -> str:
        use_slots = rng.random() < 0.6
        churn_n = rng.randint(3, 7)
        bias = rng.randint(1, 17)
        slots_line = "    __slots__ = ('val', 'tag')" if use_slots else ''

        lines = [
            f'# seed={seed} use_slots={use_slots} churn_n={churn_n} bias={bias}',
            'import gc',
            '',
            'class ProtoItem:',
        ]
        if slots_line:
            lines.append(slots_line)
        lines.extend([
            '    def __init__(self, val, tag=0):',
            '        self.val = val',
            '        self.tag = tag',
            '    def __len__(self):',
            f'        _ = [ProtoPad(i) for i in range({churn_n})]',
            f'        return abs(int(self.val)) + {bias}',
            '    def __bool__(self):',
            '        return (self.val & 1) == 1',
            '    def __hash__(self):',
            f'        return (self.val * 31 + self.tag + {bias}) & 0xFFFF',
            '    def __eq__(self, other):',
            '        if isinstance(other, ProtoItem):',
            f'            _ = [ProtoPad(i) for i in range({churn_n})]',
            '            return self.val == other.val and self.tag == other.tag',
            '        return NotImplemented',
            '    def __lt__(self, other):',
            '        if isinstance(other, ProtoItem):',
            '            return (self.val, self.tag) < (other.val, other.tag)',
            '        return NotImplemented',
            '    def __index__(self):',
            '        return self.val & 3',
            '    def __getitem__(self, key):',
            f'        return self.val + key * {bias}',
            '    def __contains__(self, item):',
            '        return item == self.val or item == self.tag',
            '    def __add__(self, other):',
            '        if isinstance(other, ProtoItem):',
            '            return ProtoItem(self.val + other.val, self.tag ^ other.tag)',
            '        return NotImplemented',
            '    def __str__(self):',
            '        return f"P({self.val},{self.tag})"',
            '',
            'class ProtoPad:',
            "    __slots__ = ('x', 'y')",
            '    def __init__(self, x):',
            '        self.x = x',
            '        self.y = x + 1',
            '',
            'class ProtoAlt:',
            "    __slots__ = ('val', 'tag')",
            '    def __init__(self, val, tag=0):',
            '        self.val = val',
            '        self.tag = tag',
            '    def __len__(self):',
            f'        return (abs(int(self.val)) * 2) + {bias}',
            '    def __bool__(self):',
            '        return self.val != 0',
            '    def __getitem__(self, key):',
            '        return self.val - key',
            '    def __contains__(self, item):',
            '        return item == self.val + 1',
            '',
            'class MissingDict(dict):',
            '    def __missing__(self, key):',
            f'        return (key * 3 + {bias}) if isinstance(key, int) else -1',
            '',
            'class OverrideDict(dict):',
            '    def __getitem__(self, key):',
            f'        return super().get(key, 0) + {bias}',
            '    def __contains__(self, key):',
            '        return True if key == -99 else super().__contains__(key)',
            '    def __len__(self):',
            '        return super().__len__() + 100',
            '',
            'class PlainSubDict(dict):',
            '    pass',
            '',
            'def ephemeral_protocol_calls(n, do_gc):',
            '    # Fresh temporary receivers & operands die immediately after the protocol call.',
            '    a = len(ProtoItem(n + 1, 2))',
            '    b = bool(ProtoItem(n + 2, 3))',
            '    c = hash(ProtoItem(n + 3, 4))',
            '    eq1 = (ProtoItem(n, 1) == ProtoItem(n, 1))',
            '    eq2 = (ProtoItem(n, 1) == ProtoItem(n + 1, 1))',
            '    lt1 = (ProtoItem(n, 1) < ProtoItem(n + 2, 0))',
            '    arr = (10, 20, 30, 40)',
            '    idx_val = arr[ProtoItem(n, 0)]',
            '    sub_val = ProtoItem(n + 4, 5)[3]',
            '    has_val = ((n + 4) in ProtoItem(n + 4, 5))',
            '    summed = ProtoItem(n, 1) + ProtoItem(n + 2, 3)',
            '    s_val = str(ProtoItem(n, 2))',
            '    if do_gc:',
            '        gc.collect()',
            '    return (a, b, c, eq1, eq2, lt1, idx_val, sub_val, has_val, summed.val, summed.tag, s_val)',
            '',
            'def polymorphic_protocol_loop(objs, key):',
            '    total = 0',
            '    hits = 0',
            '    for o in objs:',
            '        total = total + len(o) + o[key]',
            '        if bool(o):',
            '            hits = hits + 1',
            '        if key in o:',
            '            hits = hits + 2',
            '    return (total, hits)',
            '',
            'def dict_subclass_dispatch(d, k_present, k_missing):',
            '    v1 = d[k_present]',
            '    v2 = d.get(k_missing, -7)',
            '    has_m = k_missing in d',
            '    has_neg = -99 in d',
            '    ln = len(d)',
            '    try:',
            '        v3 = d[k_missing]',
            '    except KeyError:',
            '        v3 = -55',
            '    return (v1, v2, v3, has_m, has_neg, ln)',
            '',
            'def dict_reentrant_lookup(step):',
            '    k1 = ProtoItem(step, 1)',
            '    k2 = ProtoItem(step + 1, 2)',
            '    d = {k1: step * 10, k2: step * 20}',
            '    probe = ProtoItem(step, 1)',
            '    return (d[probe], probe in d, len({ProtoItem(step, 1), ProtoItem(step, 1), k2}))',
            '',
            'def target_protocols(step, poly, do_gc):',
            '    r1 = ephemeral_protocol_calls(step, do_gc)',
            '    if poly:',
            '        objs = (ProtoItem(step + 1, 1), ProtoAlt(step + 2, 2), ProtoItem(step + 3, 0))',
            '    else:',
            '        objs = (ProtoItem(step + 1, 1), ProtoItem(step + 2, 2))',
            '    r2 = polymorphic_protocol_loop(objs, step + 1)',
            '    plain = {1: step + 10, 2: step + 20}',
            '    sub_p = PlainSubDict({1: step + 11, 2: step + 21})',
            '    sub_m = MissingDict({1: step + 12})',
            '    sub_o = OverrideDict({1: step + 13})',
            '    if poly:',
            '        r3 = tuple(dict_subclass_dispatch(d, 1, 99) for d in (plain, sub_p, sub_m, sub_o))',
            '    else:',
            '        r3 = (dict_subclass_dispatch(plain, 1, 99), dict_subclass_dispatch(sub_p, 1, 99))',
            '    r4 = dict_reentrant_lookup(step)',
            '    return (r1, r2, r3, r4)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 3',
            'MUTATE_PHASES = 2',
            (
                'TARGETS = ("ephemeral_protocol_calls", "polymorphic_protocol_loop", '
                '"dict_subclass_dispatch", "dict_reentrant_lookup", "target_protocols")'
            ),
            'REFCOUNT_WATCH = ("ProtoItem", "MissingDict", "OverrideDict", "ephemeral_protocol_calls")',
            '',
            'def run_typical(step):',
            '    return target_protocols(step, False, False)',
            '',
            'def run_adversarial(step):',
            '    return target_protocols(step + 5, True, step == 0)',
            '',
            'def mutate_state(phase):',
            '    if phase == 0:',
            '        ProtoItem.__len__ = lambda self: abs(int(self.val)) + 101',
            '    else:',
            '        OverrideDict.__getitem__ = lambda self, k: dict.get(self, k, -3) + 202',
            '',
            'def refcount_probe(sentinels):',
            '    d = MissingDict({0: sentinels[0]})',
            '    _ = d[0]',
            '    _ = d[99]',
            '    p = ProtoItem(3, 1)',
            '    _ = len(ProtoItem(4, 2))',
            '    _ = (ProtoItem(3, 1) == p)',
            '    return (d[0] is sentinels[0], len(sentinels))',
        ])
        return '\n'.join(lines) + '\n'


##
# Compositional Profile 6: VirtualFunc, generalized genexpr fusion, Neumaier float sum & ABC tuple cache


class SynthVirtualFuncGenexprProfile(SourceProfile):
    """
    Synthesizes programs exercising:
    - `VirtualFunc` (non-escaping nested closures/lambdas with cells, defaults, kw-only defaults) and
      cold-path escape/materialization with `nonlocal` cell writes.
    - Generalized `<genexpr>` fusion (`sum`, `any`, `all`, `list`, `tuple`, `set`, `dict`, `min`, `max`,
      `"".join`) including mid-iteration exceptions and main-thread-guarded `__builtins__` swap traps.
    - Bit-exact Neumaier compensated float `sum` on cancellation, overflow, signed-zero, inf/nan, and
      mixed int/float/float-subclass inputs (checked via `.hex()` + `math.isnan` parity).
    - `**kw` `VirtualTuple` forwarding and `ll_issubclass` tuple-ABC caching invalidated via `ABCMeta.register`.
    """

    @property
    def name(self) -> str:
        return 'synth_virtualfunc_genexpr'

    def generate(self, rng: random.Random, seed: int) -> str:
        bias = rng.randint(1, 9)
        scale = rng.choice((0.5, 1.25, 2.0, 3.5))
        use_filter = rng.random() < 0.7

        filter_clause = ' if (x & 1) == 0' if use_filter else ''

        lines = [
            f'# seed={seed} bias={bias} scale={scale!r} use_filter={use_filter}',
            'import abc',
            'import collections.abc as cabc',
            'import math',
            'import threading',
            '',
            'class MyFloat(float):',
            '    pass',
            '',
            'class CustomABC(metaclass=abc.ABCMeta):',
            '    pass',
            '',
            'class VirtCandidate:',
            "    __slots__ = ('v',)",
            '    def __init__(self, v):',
            '        self.v = v',
            '',
            'class AlwaysReg:',
            '    pass',
            'CustomABC.register(AlwaysReg)',
            '',
            'def _float_bits(v):',
            '    if isinstance(v, float):',
            '        if math.isnan(v):',
            '            return ("nan", type(v).__name__)',
            '        return (v.hex(), math.copysign(1.0, v), type(v).__name__)',
            '    return (v, type(v).__name__)',
            '',
            'def apply_ho(fn, items):',
            '    acc = 0',
            '    for x in items:',
            '        acc = acc + fn(x)',
            '    return acc',
            '',
            'def virtual_func_runner(n, escape_fn):',
            f'    total = n + {bias}',
            f'    def adder(x, step={bias}, *, mul=2):',
            '        nonlocal total',
            '        total = total + x',
            '        return x * mul + step + total',
            '    items = (1, 2, 3, 4)',
            '    r_ho = apply_ho(adder, items)',
            '    r_sort = tuple(sorted((4, 1, 3, 2), key=lambda z: (z * 3 + n) % 5))',
            '    r_min = min((5, 2, 8, 1), key=lambda z: (z + n) % 4)',
            '    r_map = tuple(map(lambda z: z + total, (1, 2, 3)))',
            '    if escape_fn:',
            '        esc = adder',
            '        r_esc = esc(5, mul=3)',
            '        return (r_ho, r_sort, r_min, r_map, r_esc, total, esc.__defaults__, esc.__kwdefaults__)',
            '    return (r_ho, r_sort, r_min, r_map, -1, total, None, None)',
            '',
            'def genexpr_suite(xs, trigger_err):',
            f'    s_int = sum(x * 2 + {bias} for x in xs{filter_clause})',
            f'    a_any = any((x + {bias}) % 5 == 0 for x in xs)',
            '    a_all = all(x >= -100 for x in xs)',
            '    l_vals = list(x + 1 for x in xs if x != 999)',
            '    t_vals = tuple(x * x for x in xs)',
            '    st_vals = sorted(set(x & 7 for x in xs))',
            '    d_vals = dict((x, x + 3) for x in xs)',
            '    j_val = ",".join(str(x) for x in xs)',
            '    mn = min(x + 1 for x in xs)',
            '    mx = max(x + 1 for x in xs)',
            '    nested = sum(x + y for x in xs[:3] for y in (1, 2))',
            '    err_tag = "ok"',
            '    if trigger_err:',
            '        try:',
            '            _ = sum(10 // (x - xs[-1]) for x in xs)',
            '        except ZeroDivisionError:',
            '            err_tag = "zdiv"',
            '    return (',
            '        s_int, a_any, a_all, l_vals, t_vals, st_vals,',
            '        sorted(d_vals.items()), j_val, mn, mx, nested, err_tag,',
            '    )',
            '',
            'def neumaier_float_sum_suite(step, adversarial):',
            '    # Cancellation, tiny residual, signed zeros, inf/nan, mixed int/float/MyFloat.',
            '    c1 = sum(x for x in (1.0, 1e100, 1.0, -1e100))',
            '    c2 = sum(x for x in (1e-16, 1.0, 1e-16, -1.0))',
            '    c3 = sum((x * 1.0 for x in (0.0, -0.0)), -0.0)',
            '    c4 = sum(x for x in (-0.0, -0.0))',
            f'    c5 = sum(x * {scale!r} for x in range(1, 8 + (step & 3)))',
            '    c6 = sum(x for x in (1, 2.5, True, 3, -0.5))',
            '    if adversarial:',
            '        c7 = sum(x for x in (1e308, 1e308, -1e308))',
            '        c8 = sum(x for x in (float("inf"), float("-inf")))',
            '        c9 = sum(x for x in (1.0, float("nan"), 2.0))',
            '        c10 = sum(x for x in (MyFloat(1.5), 2.5, MyFloat(-0.25)))',
            '    else:',
            '        c7 = sum(x for x in (1.5, 2.25, -0.75))',
            '        c8 = sum(x for x in (0.1, 0.2, 0.3))',
            '        c9 = sum(x for x in (10.0, 1e-15, -10.0))',
            '        c10 = sum(x for x in (1.0, 2.0, 3.0))',
            '    return tuple(_float_bits(v) for v in (c1, c2, c3, c4, c5, c6, c7, c8, c9, c10))',
            '',
            'def _kw_sink(a, b=0, **kw):',
            '    return (a + b, tuple(sorted(kw.items())))',
            '',
            'def kw_virtual_tuple_and_abc(step, cand):',
            '    kw = {"x": step + 1, "y": step + 2}',
            '    r_kw = _kw_sink(step, **kw)',
            '    t1 = issubclass(type(cand), (cabc.Mapping, cabc.Sequence, CustomABC))',
            '    t2 = isinstance(cand, (cabc.Mapping, CustomABC, int))',
            '    t3 = issubclass(AlwaysReg, (cabc.Sequence, CustomABC))',
            '    return (r_kw, t1, t2, t3)',
            '',
            'def builtins_swap_sum(xs, swap):',
            '    if swap and threading.current_thread() is threading.main_thread():',
            '        orig_b = globals().get("__builtins__")',
            '        try:',
            '            bdict = dict(orig_b if isinstance(orig_b, dict) else vars(orig_b))',
            '            bdict["sum"] = lambda it, start=0: -777',
            '            globals()["__builtins__"] = bdict',
            '            return sum(x + 1 for x in xs)',
            '        finally:',
            '            globals()["__builtins__"] = orig_b',
            '    return sum(x + 1 for x in xs)',
            '',
            'def target_virtualfunc_genexpr(step, adversarial):',
            '    xs = tuple(range(step, step + 6))',
            '    r1 = virtual_func_runner(step, adversarial)',
            '    r2 = genexpr_suite(xs, adversarial)',
            '    r3 = neumaier_float_sum_suite(step, adversarial)',
            '    r4 = kw_virtual_tuple_and_abc(step, VirtCandidate(step))',
            '    r5 = builtins_swap_sum(xs, adversarial)',
            '    return (r1, r2, r3, r4, r5)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 3',
            'MUTATE_PHASES = 1',
            (
                'TARGETS = ("apply_ho", "virtual_func_runner", "genexpr_suite", '
                '"neumaier_float_sum_suite", "kw_virtual_tuple_and_abc", '
                '"builtins_swap_sum", "target_virtualfunc_genexpr")'
            ),
            'REFCOUNT_WATCH = ("CustomABC", "VirtCandidate", "virtual_func_runner", "genexpr_suite")',
            '',
            'def run_typical(step):',
            '    return target_virtualfunc_genexpr(step + 1, False)',
            '',
            'def run_adversarial(step):',
            '    return target_virtualfunc_genexpr(step + 3, True)',
            '',
            'def mutate_state(phase):',
            '    CustomABC.register(VirtCandidate)',
            '',
            'def refcount_probe(sentinels):',
            '    r = virtual_func_runner(2, True)',
            '    _ = genexpr_suite((1, 2, 3, 4), True)',
            '    _ = kw_virtual_tuple_and_abc(1, VirtCandidate(sentinels[0]))',
            '    return (r[0], len(sentinels))',
        ]
        return '\n'.join(lines) + '\n'


##
# Compositional Profile 7: LOAD_SUPER_ATTR, 3-arg GetAttrDefault/lazy-dict, __getattr__ & quiet OP_XCLOSE


class SynthSuperGetattr3XcloseProfile(SourceProfile):
    """
    Synthesizes programs exercising:
    - `LOAD_SUPER_ATTR` (`super().method()`, `super().prop`, `super(Mid, self).method()`, `@classmethod super()`)
      across a diamond MRO with post-compile base-class attribute/method mutation.
    - 3-arg `getattr(obj, name, default)` (`GetAttrDefault` / `ATTR_ABSENT`) over unmaterialized lazy dicts,
      deleted split-dict keys, unset `__slots__`, `@property` raising `AttributeError`, `__getattr__` returning
      values vs raising `AttributeError` vs raising non-`AttributeError`, and non-str `name` raising `TypeError`.
    - Wide bound generator calls (`CallBound(is_generator=True)`) and quiet `OP_XCLOSE` on abandoned generators
      (both with and without `try/finally` blocks).
    """

    @property
    def name(self) -> str:
        return 'synth_super_getattr3_xclose'

    def generate(self, rng: random.Random, seed: int) -> str:
        bias = rng.randint(1, 15)
        wide_n = rng.randint(4, 7)

        lines = [
            f'# seed={seed} bias={bias} wide_n={wide_n}',
            'class Base:',
            f'    tag = {bias}',
            '    def __init__(self, x):',
            '        self.x = x',
            '    def calc(self, v):',
            '        return self.x + v + self.tag',
            '    @property',
            '    def prop_v(self):',
            '        return self.x * 2 + self.tag',
            '    @classmethod',
            '    def cm(cls, v):',
            '        return cls.tag + v',
            '',
            'class Left(Base):',
            '    def calc(self, v):',
            '        return super().calc(v + 1) + 10',
            '    @property',
            '    def prop_v(self):',
            '        return super().prop_v + 3',
            '',
            'class Right(Base):',
            '    def calc(self, v):',
            '        return super().calc(v + 2) + 20',
            '',
            'class Leaf(Left, Right):',
            '    def calc(self, v):',
            '        a = super().calc(v)',
            '        b = super(Left, self).calc(v)',
            '        c = super().prop_v',
            '        return a + b + c',
            '    @classmethod',
            '    def cm(cls, v):',
            '        return super().cm(v) + 100',
            '',
            'class LazyObj:',
            '    cls_attr = 77',
            '    def __init__(self, x, set_y=True):',
            '        self.x = x',
            '        if set_y:',
            '            self.y = x + 1',
            '    @property',
            '    def maybe_prop(self):',
            '        if self.x < 0:',
            '            raise AttributeError("neg")',
            '        return self.x * 3',
            '',
            'class SlotObj:',
            "    __slots__ = ('a', 'b')",
            '    def __init__(self, a, set_b=False):',
            '        self.a = a',
            '        if set_b:',
            '            self.b = a + 5',
            '',
            'class HookObj:',
            '    def __init__(self, x):',
            '        self.x = x',
            '    def __getattr__(self, name):',
            '        if name == "dyn":',
            f'            return self.x + {bias}',
            '        if name == "boom":',
            '            raise ValueError("hook-boom")',
            '        raise AttributeError(name)',
            '',
            'class WideGenHost:',
            "    __slots__ = ('base',)",
            '    def __init__(self, base):',
            '        self.base = base',
            '    def quiet_gen(self, a, b, c, d, e):',
            '        acc = self.base + a + b + c + d + e',
            f'        for i in range({wide_n}):',
            '            yield acc + i',
            '    def finally_gen(self, a, b, c, d, log):',
            '        try:',
            f'            for i in range({wide_n}):',
            '                yield self.base + a + b + c + d + i',
            '        finally:',
            '            log.append(self.base + a)',
            '',
            'def getattr3_probe(obj, names, default_val):',
            '    out = []',
            '    for nm in names:',
            '        try:',
            '            out.append(("ok", getattr(obj, nm, default_val)))',
            '        except Exception as exc:',
            '            out.append(("exc", type(exc).__name__))',
            '    return tuple(out)',
            '',
            'def exercise_lazy_and_deleted_getattr3(step, adversarial):',
            '    # Fresh LazyObj without touching __dict__ exercises lazy-dict probing.',
            '    fresh = LazyObj(step if not adversarial else -step - 1, set_y=not adversarial)',
            '    r_fresh = (',
            '        getattr(fresh, "x", -1),',
            '        getattr(fresh, "y", -2),',
            '        getattr(fresh, "missing", -3),',
            '        getattr(fresh, "cls_attr", -4),',
            '        getattr(fresh, "maybe_prop", -5),',
            '    )',
            '    # Delete an attribute to leave a NULL split-dict slot (ATTR_ABSENT).',
            '    del_obj = LazyObj(step + 2, set_y=True)',
            '    del del_obj.y',
            '    r_del = (getattr(del_obj, "x", -1), getattr(del_obj, "y", -2))',
            '    sl = SlotObj(step + 3, set_b=not adversarial)',
            '    r_slot = (getattr(sl, "a", -1), getattr(sl, "b", -2), getattr(sl, "nope", -3))',
            '    hk = HookObj(step + 4)',
            '    names = ("x", "dyn", "absent", "boom", 123) if adversarial else ("x", "dyn", "absent")',
            '    r_hook = getattr3_probe(hk, names, -9)',
            '    return (r_fresh, r_del, r_slot, r_hook)',
            '',
            'def exercise_wide_bound_xclose(step, abandon):',
            '    host = WideGenHost(step)',
            '    # Wide CallBound(is_generator=True) with 5 positional args.',
            '    g1 = host.quiet_gen(1, 2, 3, 4, 5)',
            '    first1 = next(g1)',
            '    if abandon:',
            '        # Abandon suspended generator -> quiet OP_XCLOSE on dealloc.',
            '        del g1',
            '        tail1 = -1',
            '    else:',
            '        tail1 = sum(g1)',
            '    log = []',
            '    g2 = host.finally_gen(1, 2, 3, 4, log)',
            '    first2 = next(g2)',
            '    if abandon:',
            '        del g2',
            '        tail2 = -1',
            '    else:',
            '        tail2 = sum(g2)',
            '    return (first1, tail1, first2, tail2, tuple(log))',
            '',
            'def target_super_getattr3_xclose(step, adversarial):',
            '    lf = Leaf(step + 1)',
            '    r_sup = (lf.calc(step), lf.prop_v, Leaf.cm(step))',
            '    r_ga = exercise_lazy_and_deleted_getattr3(step, adversarial)',
            '    r_xc = exercise_wide_bound_xclose(step, adversarial)',
            '    return (r_sup, r_ga, r_xc)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 3',
            'MUTATE_PHASES = 1',
            (
                'TARGETS = ("getattr3_probe", "exercise_lazy_and_deleted_getattr3", '
                '"exercise_wide_bound_xclose", "target_super_getattr3_xclose")'
            ),
            'REFCOUNT_WATCH = ("Base", "Leaf", "HookObj", "WideGenHost")',
            '',
            'def run_typical(step):',
            '    return target_super_getattr3_xclose(step + 1, False)',
            '',
            'def run_adversarial(step):',
            '    return target_super_getattr3_xclose(step + 5, True)',
            '',
            'def mutate_state(phase):',
            f'    Base.tag = {bias} + 50 + phase',
            '    LazyObj.cls_attr = 99 + phase',
            '',
            'def refcount_probe(sentinels):',
            '    lo = LazyObj(sentinels[0], set_y=False)',
            '    v1 = getattr(lo, "x", sentinels[1])',
            '    v2 = getattr(lo, "y", sentinels[2])',
            '    host = WideGenHost(1)',
            '    g = host.quiet_gen(1, 2, 3, 4, 5)',
            '    _ = next(g)',
            '    del g',
            '    return (v1 is sentinels[0], v2 is sentinels[2], len(sentinels))',
        ]
        return '\n'.join(lines) + '\n'


##
# Compositional Profile 8: Strict/Relaxed MemoryModel, ins_memos shape sharing & multi-thread safe stress


class SynthStrictRelaxedRacesProfile(SourceProfile):
    """
    Synthesizes programs probing:
    - `MemoryModel` (`strict` vs `relaxed`) global/class/field/cell reloads across pure loops,
      Python helper calls, pure-C stdlib calls, and post-compile global/class watchpoint mutations.
    - Structurally similar hot helpers (`memo_helper_a`..`memo_helper_d`) stimulating cross-function
      QBE `ins_memos` reuse and `MirStage` worker offloading (`hir-reloc-worker`).
    - Multi-threaded free-threaded execution via `SHARED_GEN_FACTORIES` and thread-local isolated
      mutation without cross-thread data races.
    """

    @property
    def name(self) -> str:
        return 'synth_strict_relaxed_races'

    def generate(self, rng: random.Random, seed: int) -> str:
        loop_n = rng.randint(10, 22)
        k_a = rng.randint(1, 7)
        k_b = rng.randint(2, 9)

        lines = [
            f'# seed={seed} loop_n={loop_n} k_a={k_a} k_b={k_b}',
            'import threading',
            '',
            f'G_SCALE = {k_a}',
            f'G_OFFSET = {k_b}',
            '',
            'class Config:',
            f'    mult = {k_a + 1}',
            '    def __init__(self, a, b):',
            '        self.a = a',
            '        self.b = b',
            '',
            '# Structurally isomorphic helpers to stress cross-function QBE ins_memos & reloc-worker.',
            'def memo_helper_a(x, y):',
            '    acc = x + G_OFFSET',
            f'    for i in range({loop_n}):',
            '        acc = acc + ((y + i) * G_SCALE)',
            '    return acc',
            '',
            'def memo_helper_b(x, y):',
            '    acc = x + G_OFFSET',
            f'    for i in range({loop_n}):',
            '        acc = acc + ((y + i) * G_SCALE)',
            '    return acc + 1',
            '',
            'def memo_helper_c(x, y):',
            '    acc = x + G_OFFSET',
            f'    for i in range({loop_n}):',
            '        acc = acc + ((y + i) * G_SCALE)',
            '    return acc + 2',
            '',
            'def memo_helper_d(x, y):',
            '    acc = x + G_OFFSET',
            f'    for i in range({loop_n}):',
            '        acc = acc + ((y + i) * G_SCALE)',
            '    return acc + 3',
            '',
            'def _bump_local(cfg, step):',
            '    cfg.a = cfg.a + step',
            '    return cfg.a * Config.mult',
            '',
            'def reload_across_calls(step, mutate_global):',
            '    cfg = Config(step + 1, step + 2)',
            '    total = 0',
            '    for i in range(6):',
            '        before_g = G_SCALE',
            '        before_a = cfg.a',
            '        mid = _bump_local(cfg, i + 1)',
            '        # Main-thread-only global flip verifies strict/relaxed reload across call boundary.',
            '        if mutate_global and i == 2 and threading.current_thread() is threading.main_thread():',
            '            old = globals()["G_SCALE"]',
            '            try:',
            '                globals()["G_SCALE"] = old + 5',
            '                after_g = G_SCALE',
            '            finally:',
            '                globals()["G_SCALE"] = old',
            '        else:',
            '            after_g = G_SCALE',
            '        after_a = cfg.a',
            '        total = total + before_g + after_g + before_a + after_a + mid',
            '    return (total, cfg.a, cfg.b)',
            '',
            'def cell_reload_loop(step):',
            '    acc = step',
            '    def inc(v):',
            '        nonlocal acc',
            '        acc = acc + v + G_OFFSET',
            '        return acc',
            '    s = 0',
            '    for i in range(8):',
            '        before = acc',
            '        mid = inc(i)',
            '        after = acc',
            '        s = s + before + mid + after',
            '    return (s, acc)',
            '',
            'def target_memory_model(step, mutate_global):',
            '    r1 = memo_helper_a(step, step + 1)',
            '    r2 = memo_helper_b(step + 1, step + 2)',
            '    r3 = memo_helper_c(step + 2, step + 3)',
            '    r4 = memo_helper_d(step + 3, step + 4)',
            '    r5 = reload_across_calls(step, mutate_global)',
            '    r6 = cell_reload_loop(step)',
            '    return (r1, r2, r3, r4, r5, r6)',
            '',
            'def _shared_mm_gen():',
            '    for i in range(5):',
            '        yield memo_helper_a(i, i + 1) + Config.mult',
            '',
            'SHARED_GEN_FACTORIES = (_shared_mm_gen,)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 3',
            'MUTATE_PHASES = 1',
            (
                'TARGETS = ("memo_helper_a", "memo_helper_b", "memo_helper_c", "memo_helper_d", '
                '"reload_across_calls", "cell_reload_loop", "target_memory_model")'
            ),
            'REFCOUNT_WATCH = ("Config", "memo_helper_a", "reload_across_calls")',
            '',
            'def run_typical(step):',
            '    return target_memory_model(step, False)',
            '',
            'def run_adversarial(step):',
            '    return target_memory_model(step + 3, True)',
            '',
            'def mutate_state(phase):',
            '    global G_SCALE, G_OFFSET',
            f'    G_SCALE = {k_a} + 3 + phase',
            f'    G_OFFSET = {k_b} + 4 + phase',
            f'    Config.mult = {k_a} + 7 + phase',
            '',
            'def refcount_probe(sentinels):',
            '    c = Config(sentinels[0], sentinels[1])',
            '    _ = memo_helper_a(1, 2)',
            '    _ = reload_across_calls(2, False)',
            '    return (c.a is sentinels[0], c.b is sentinels[1], len(sentinels))',
        ]
        return '\n'.join(lines) + '\n'


##
# Compositional Profile 9: Dense jump tables, match/case & ARM64 adr cross-arch lowering


class SynthJumpTablesAndSwitchesProfile(SourceProfile):
    """
    Synthesizes dense 16-24 arm integer and IntEnum dispatch tables using both `match`/`case` and chained
    `if`/`elif`, with loop-carried accumulators, nested loops, out-of-range defaults, and cold exception/deopt
    arms to stress QBE jump-table emission and ARM64 `adr` cross-arch lowering.
    """

    @property
    def name(self) -> str:
        return 'synth_jump_tables_and_switches'

    def generate(self, rng: random.Random, seed: int) -> str:
        n_arms = rng.randint(16, 22)
        base_k = rng.randint(0, 7)
        bias = rng.randint(1, 13)
        weights = [rng.randint(1, 19) for _ in range(n_arms)]
        offsets = [rng.randint(-9, 17) for _ in range(n_arms)]

        lines = [
            f'# seed={seed} n_arms={n_arms} base_k={base_k} bias={bias}',
            'import enum',
            '',
            'class OpCode(enum.IntEnum):',
        ]
        for i in range(n_arms):
            lines.append(f'    OP_{i} = {base_k + i}')
        lines.extend([
            '',
            'def dense_elif_dispatch(ops, seed_acc, raise_bad):',
            '    acc = seed_acc',
            '    alt = 1',
            '    for op in ops:',
        ])
        for i in range(n_arms):
            kw = 'if' if i == 0 else 'elif'
            w = weights[i]
            off = offsets[i]
            lines.append(f'        {kw} op == {base_k + i}:')
            if i % 5 == 0:
                lines.append(f'            acc = acc + {w} + (alt & 7)')
                lines.append(f'            alt = (alt + {i + 3}) & 255')
            elif i % 5 == 1:
                lines.append(f'            acc = (acc ^ {w + bias}) + {off}')
            elif i % 5 == 2:
                lines.append(f'            acc = acc + ({w} * (i_inner := (alt & 3) + 1)) + {off}')
            elif i % 5 == 3:
                lines.append(f'            acc = acc - {w} + {off * 2}')
                lines.append('            alt = (alt * 3 + 1) & 255')
            else:
                lines.append(f'            acc = acc + ({w} << 1) + {off}')
        lines.extend([
            '        else:',
            '            if raise_bad:',
            '                raise ValueError(f"bad_op:{op}")',
            f'            acc = acc + {bias} + (op if isinstance(op, int) else 0)',
            '    return (acc, alt)',
            '',
            'def match_case_dispatch(ops, init_v):',
            '    tot = init_v',
            '    for idx, op in enumerate(ops):',
            '        match op:',
        ])
        for i in range(n_arms):
            w = weights[n_arms - 1 - i]
            lines.append(f'            case {base_k + i}:')
            lines.append(f'                tot = tot + {w} + idx')
        lines.extend([
            '            case _:',
            f'                tot = tot - {bias} - idx',
            '    return tot',
            '',
            'def target_jump_tables(step, adversarial):',
            f'    seq = tuple({base_k} + ((i * 5 + step) % {n_arms}) for i in range({n_arms + 6}))',
            '    if adversarial:',
            f'        seq = seq + ({base_k - 1}, {base_k + n_arms + 3}, OpCode.OP_0, OpCode.OP_{n_arms - 1})',
            '    r1 = dense_elif_dispatch(seq, step * 3, False)',
            '    r2 = match_case_dispatch(seq, step * 7)',
            '    if adversarial:',
            '        try:',
            f'            dense_elif_dispatch(({base_k}, {base_k + n_arms + 5}), step, True)',
            '            r3 = ("no_exc", 0)',
            '        except ValueError as e:',
            '            r3 = ("exc", str(e))',
            '    else:',
            '        r3 = ("ok", r1[0] + r2)',
            '    return (r1, r2, r3)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 3',
            'MUTATE_PHASES = 0',
            'TARGETS = ("dense_elif_dispatch", "match_case_dispatch", "target_jump_tables")',
            'REFCOUNT_WATCH = ("OpCode", "dense_elif_dispatch", "match_case_dispatch")',
            '',
            'def run_typical(step):',
            '    return target_jump_tables(step, False)',
            '',
            'def run_adversarial(step):',
            '    return target_jump_tables(step + 4, True)',
            '',
            'def refcount_probe(sentinels):',
            f'    seq = ({base_k}, {base_k + 1}, {base_k + n_arms - 1})',
            '    r = dense_elif_dispatch(seq, 1, False)',
            '    return (r[0], sentinels[0] is sentinels[0], len(sentinels))',
        ])
        return '\n'.join(lines) + '\n'


##
# Compositional Profile 10: Protocol-entry HIR_FINISH_POST_LEAF, frame introspection & __del__ ordering


class SynthPostLeafProtocolsProfile(SourceProfile):
    """
    Synthesizes temporary protocol-entry receivers across frameless, spliced, and framed callers (`in`, `not in`,
    `len`, `__setitem__`, `bool`) whose protocol return values inspect `sys._getframe`, check receiver weakref
    liveness in `__bool__`/`__index__`/`__del__`, or raise mid-post-conversion (`HIR_FINISH_POST_LEAF`).
    """

    @property
    def name(self) -> str:
        return 'synth_post_leaf_protocols'

    def generate(self, rng: random.Random, seed: int) -> str:
        good_len = rng.randint(3, 19)
        bias = rng.randint(1, 9)

        lines = [
            f'# seed={seed} good_len={good_len} bias={bias}',
            'import sys',
            'import weakref',
            '',
            'class PostResult:',
            '    def __init__(self, owner, mode, log):',
            '        self.ref = weakref.ref(owner)',
            '        self.mode = mode',
            '        self.log = log',
            '    def __bool__(self):',
            '        alive = self.ref() is not None',
            '        if self.mode == "frame":',
            '            _ = sys._getframe(0).f_code.co_name',
            '        self.log.append(("bool", alive))',
            '        if self.mode == "boom_bool":',
            '            raise RuntimeError("post_bool_boom")',
            '        return alive',
            '    def __index__(self):',
            '        alive = self.ref() is not None',
            '        if self.mode == "frame":',
            '            _ = sys._getframe(0).f_code.co_name',
            '        self.log.append(("index", alive))',
            '        if self.mode == "boom_index":',
            '            raise TypeError("post_index_boom")',
            '        if self.mode == "neg_len":',
            '            return -1',
            f'        return {good_len} if alive else 0',
            '    def __del__(self):',
            '        if hasattr(self, "mode") and self.mode == "drop":',
            '            self.log.append(("del", self.ref() is not None))',
            '',
            'class PostBox:',
            '    def __init__(self, mode, log):',
            '        self.mode = mode',
            '        self.log = log',
            '    def __contains__(self, item):',
            '        if self.mode == "frame":',
            '            _ = sys._getframe(1).f_code.co_name',
            '        if self.mode == "boom_in":',
            '            raise KeyError("contains_boom")',
            '        return PostResult(self, self.mode, self.log)',
            '    def __len__(self):',
            '        if self.mode == "frame":',
            '            _ = sys._getframe(1).f_code.co_name',
            '        return PostResult(self, self.mode, self.log)',
            '    def __setitem__(self, k, v):',
            '        if self.mode == "frame":',
            '            _ = sys._getframe(1).f_code.co_name',
            '        return PostResult(self, "drop", self.log)',
            '',
            'def _make_box(mode, log):',
            '    return PostBox(mode, log)',
            '',
            'def splice_in_tmp(mode, log):',
            '    a = ("k" in _make_box(mode, log))',
            '    b = ("k" not in _make_box(mode, log))',
            '    return (a, b)',
            '',
            'def splice_len_tmp(mode, log):',
            '    return len(_make_box(mode, log))',
            '',
            'def splice_setitem_tmp(mode, log, v):',
            '    _make_box(mode, log)["k"] = v',
            f'    return v + {bias}',
            '',
            'def target_post_leaf(step, mode):',
            '    log = []',
            '    out = []',
            '    for tag, fn in (',
            '        ("in", lambda: splice_in_tmp(mode, log)),',
            '        ("len", lambda: splice_len_tmp(mode, log)),',
            '        ("set", lambda: splice_setitem_tmp(mode, log, step)),',
            '    ):',
            '        try:',
            '            out.append((tag, "ok", fn()))',
            '        except Exception as e:',
            '            out.append((tag, "exc", type(e).__name__))',
            '    return (tuple(out), tuple(log))',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 5',
            'MUTATE_PHASES = 0',
            (
                'TARGETS = ("_make_box", "splice_in_tmp", "splice_len_tmp", '
                '"splice_setitem_tmp", "target_post_leaf")'
            ),
            'REFCOUNT_WATCH = ("PostResult", "PostBox", "splice_in_tmp")',
            '',
            'def run_typical(step):',
            '    return target_post_leaf(step, "ok" if (step & 1) == 0 else "frame")',
            '',
            'def run_adversarial(step):',
            '    modes = ("frame", "boom_bool", "boom_index", "neg_len", "boom_in")',
            '    return target_post_leaf(step + 3, modes[step % len(modes)])',
            '',
            'def refcount_probe(sentinels):',
            '    log = []',
            '    a = splice_in_tmp("ok", log)',
            '    b = splice_len_tmp("ok", log)',
            '    c = splice_setitem_tmp("ok", log, 1)',
            '    return (a, b, c, sentinels[0] is sentinels[0])',
        ]
        return '\n'.join(lines) + '\n'


##
# Compositional Profile 11: C11 paal.gc + unboxed/packed structs + cycles + resurrection


class SynthGcUnboxedResurrectionProfile(SourceProfile):
    """
    Synthesizes programs combining `paal.utils.dataclasses` (`unboxed=True`, `packed=True`), cyclic object graphs,
    weakrefs, `__del__` finalizer resurrection, dynamic class/watcher churn, and `paal.gc.collect()` (when
    available) to torture the C11 `gc.c`, `structs.c`, `htab.h`, and `watches.c` subsystems.
    """

    @property
    def name(self) -> str:
        return 'synth_gc_unboxed_resurrection'

    def generate(self, rng: random.Random, seed: int) -> str:
        n_nodes = rng.randint(6, 14)
        bias = rng.randint(1, 11)

        lines = [
            f'# seed={seed} n_nodes={n_nodes} bias={bias}',
            'import gc',
            'import weakref',
            'from paal.utils import dataclasses as pdc',
            '',
            'try:',
            '    import paal.gc as _pgc',
            'except Exception:',
            '    _pgc = None',
            '',
            '@pdc.dataclass(slots=True)',
            '@pdc.class_options(unboxed=True)',
            'class GcStructNode:',
            '    tag: int = pdc.field(default=0) | pdc.field_options(unboxed="i32")',
            '    val: int = pdc.field(default=0) | pdc.field_options(unboxed="i32")',
            '    nxt: object = None',
            '',
            '@pdc.dataclass(slots=True)',
            '@pdc.class_options(unboxed=True, packed=True)',
            'class GcPackedItem:',
            '    k: int = pdc.field(default=0) | pdc.field_options(unboxed="i32")',
            '    v: int = pdc.field(default=0) | pdc.field_options(unboxed="i32")',
            '    ref: object = None',
            '',
            'class ResurrectingNode:',
            '    def __init__(self, ident, vault, allow_resurrect):',
            '        self.ident = ident',
            '        self.vault = vault',
            '        self.allow_resurrect = allow_resurrect',
            '        self.peer = None',
            '    def __del__(self):',
            '        if self.allow_resurrect:',
            '            self.allow_resurrect = False',
            '            self.vault.append(self)',
            '',
            'def _run_gc(use_paal_gc):',
            '    if use_paal_gc and _pgc is not None:',
            '        _pgc.collect()',
            '    else:',
            '        gc.collect()',
            '',
            'def build_and_collect_cycles(step, use_paal_gc):',
            '    # 1. Cyclic unboxed structs + packed container.',
            '    nodes = [GcStructNode(i, i * 2 + step, None) for i in range(6)]',
            '    for i in range(len(nodes)):',
            '        nodes[i].nxt = nodes[(i + 1) % len(nodes)]',
            '    pk = pdc.Packed(GcPackedItem)',
            f'    for i in range({n_nodes}):',
            '        pk.append(GcPackedItem(i + step, i * 3 + 1, nodes[i % len(nodes)]))',
            '    s_sum = sum(pk[i].k + pk[i].v + pk[i].ref.val for i in range(len(pk)))',
            '    del pk, nodes',
            '',
            '    # 2. Pure Python cycle with weakrefs + one resurrecting finalizer.',
            '    saved = []',
            '    wrs = []',
            '    a = ResurrectingNode(step + 1, saved, True)',
            '    b = ResurrectingNode(step + 2, saved, False)',
            '    a.peer = b',
            '    b.peer = a',
            '    wrs.append(weakref.ref(a))',
            '    wrs.append(weakref.ref(b))',
            '    del a, b',
            '    _run_gc(use_paal_gc)',
            '    resurrected_ids = tuple(sorted(o.ident for o in saved))',
            '    saved.clear()',
            '    _run_gc(use_paal_gc)',
            '    alive_after = sum(1 for w in wrs if w() is not None)',
            f'    return (s_sum + {bias}, resurrected_ids, alive_after)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 2',
            'MUTATE_PHASES = 0',
            'TARGETS = ("_run_gc", "build_and_collect_cycles")',
            'REFCOUNT_WATCH = ("GcStructNode", "GcPackedItem", "ResurrectingNode")',
            '',
            'def run_typical(step):',
            '    return build_and_collect_cycles(step, (step & 1) == 0)',
            '',
            'def run_adversarial(step):',
            '    return build_and_collect_cycles(step + 10, True)',
            '',
            'def refcount_probe(sentinels):',
            '    n = GcStructNode(1, 2, sentinels[0])',
            '    pk = pdc.Packed(GcPackedItem)',
            '    pk.append(GcPackedItem(3, 4, sentinels[1]))',
            '    ok = (n.nxt is sentinels[0]) and (pk[0].ref is sentinels[1])',
            '    del n, pk',
            '    return (ok, len(sentinels))',
        ]
        return '\n'.join(lines) + '\n'


##
# Compositional Profile 12: Portable immortality & Vault -B relocatable constant folding


class SynthPortableImmortalsProfile(SourceProfile):
    """
    Synthesizes programs exercising `is_portably_immortal` and `graph.relocating` with non-small ints,
    runtime-constructed tuples, strings, frozensets, frozendicts, enums, ranges, phis, and closures that must
    never bake non-portable process-local immortal addresses into relocatable Vault artifacts.
    """

    @property
    def name(self) -> str:
        return 'synth_portable_immortals'

    def generate(self, rng: random.Random, seed: int) -> str:
        big1 = rng.randint(10_000_000, 99_999_999)
        big2 = (1 << rng.randint(66, 78)) + rng.randint(1, 999)
        tag = f'pi_{seed}_{rng.randint(100, 999)}'

        lines = [
            f'# seed={seed} big1={big1} tag={tag}',
            'import enum',
            '',
            'class Color(enum.Enum):',
            f'    RED = ({big1}, "{tag}_r")',
            f'    GREEN = ({big1 + 1}, "{tag}_g")',
            f'    BLUE = ({big1 + 2}, "{tag}_b")',
            '',
            f'NON_SMALL_INT = {big1}',
            f'BIG_INT = {big2}',
            f'RUNTIME_TUPLE = tuple(range({big1}, {big1 + 5}))',
            f'RUNTIME_FSET = frozenset(("{tag}_a", "{tag}_b", {big1}))',
            f'RUNTIME_FDICT = frozendict({{"k1": {big1}, "k2": {big2}, "k3": "{tag}"}})',
            'RUNTIME_STR = "".join(["x", "y", str(NON_SMALL_INT)])',
            '',
            'def fold_constants(step, flag):',
            '    x = NON_SMALL_INT if flag else BIG_INT',
            '    t = RUNTIME_TUPLE if (step & 1) == 0 else (NON_SMALL_INT, BIG_INT)',
            '    acc = x + t[0] + len(RUNTIME_STR)',
            '    if (f"{tag}_a" in RUNTIME_FSET) and (NON_SMALL_INT in RUNTIME_FSET):',
            '        acc = acc + RUNTIME_FDICT["k1"]',
            '    if flag:',
            '        c = Color.RED',
            '    else:',
            '        c = Color.BLUE',
            '    return (acc, c.value, RUNTIME_FDICT["k3"], len(t))',
            '',
            'def closure_over_non_portable(step, default_t=RUNTIME_TUPLE, default_n=NON_SMALL_INT):',
            '    local_s = f"{RUNTIME_STR}:{step}"',
            '    def inner(v):',
            '        return v + default_n + default_t[v % len(default_t)] + len(local_s)',
            '    tot = 0',
            '    for i in range(6):',
            '        tot = tot + inner(i + step)',
            '    return tot',
            '',
            'def target_portable_immortals(step, flag):',
            '    r1 = fold_constants(step, flag)',
            '    r2 = closure_over_non_portable(step)',
            '    return (r1, r2)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 3',
            'MUTATE_PHASES = 1',
            'TARGETS = ("fold_constants", "closure_over_non_portable", "target_portable_immortals")',
            'REFCOUNT_WATCH = ("RUNTIME_TUPLE", "RUNTIME_FSET", "RUNTIME_FDICT", "fold_constants")',
            '',
            'def run_typical(step):',
            '    return target_portable_immortals(step, (step & 1) == 0)',
            '',
            'def run_adversarial(step):',
            '    return target_portable_immortals(step + 7, (step & 1) == 1)',
            '',
            'def mutate_state(phase):',
            '    global NON_SMALL_INT',
            f'    NON_SMALL_INT = {big1} + 100 + phase',
            '',
            'def refcount_probe(sentinels):',
            '    r = fold_constants(1, True)',
            '    c = closure_over_non_portable(2)',
            '    return (r[3], c, sentinels[0] is sentinels[0])',
        ]
        return '\n'.join(lines) + '\n'


##
# Compositional Profile 13: Round-trip wide-int (wrap_u64 + wide_i128 + wrapping side-op CSE)


class SynthWideIntChainsProfile(SourceProfile):
    """
    Synthesizes programs hammering `FuseWideInts` (`wrap_u64` and 2-word `wide_i128`), `IntBinary(wrapping=True)` vs
    checked `IntBinary` loop hoisting/CSE, dynamic/negative masks and shifts, Knuth 58-bit divisors, and 62-bit
    boxed LCG constants across `s59`, `i64`, `i128`, and arbitrary-precision `PyLong` boundaries.
    """

    @property
    def name(self) -> str:
        return 'synth_wide_int_chains'

    def generate(self, rng: random.Random, seed: int) -> str:
        lcg_mul = 6364136223846793005
        lcg_add = 1442695040888963407 + rng.randint(0, 97)
        mask_bits = rng.choice((16, 24, 32, 48, 52, 58))
        mask_val = (1 << mask_bits) - 1
        knuth_div = ((1 << 63) + (1 << 32) - 1) >> 6
        mod_50 = (1 << 50) + rng.randint(3, 99)
        rshift_k = rng.randint(17, 45)
        lshift_k = rng.randint(25, 48)
        bias = rng.randint(1, 50)

        lines = [
            f'# seed={seed} mask_bits={mask_bits} mod_50={mod_50}',
            'class WideBox:',
            '    def __init__(self, c, d):',
            '        self.c = c',
            '        self.d = d',
            '        self.z = 0',
            '',
            f'LCG_MASK = {mask_val}',
            f'MOD_VAL = {mod_50}',
            f'KNUTH_DIV = {knuth_div}',
            'USE_BIG = False',
            '',
            'def lcg_and_wrap_cse(seed_v, box, other, n):',
            '    x = seed_v',
            '    s = 0',
            '    t = 0',
            '    for i in range(n):',
            f'        x = (x * {lcg_mul} + {lcg_add}) & {mask_val}',
            '        c1 = box.c + 0',
            '        d1 = box.d + 0',
            f'        s += (((x + i) * 17 + (c1 * d1) + (i << {lshift_k})) ^ {bias}) & LCG_MASK',
            '        other.z = i',
            '        c2 = box.c + 0',
            '        d2 = box.d + 0',
            '        t = c2 * d2',
            '    return (x, s, t)',
            '',
            'def wide_i128_mix(a, b, c, d, m):',
            '    r1 = (a * b + c) % m',
            '    r2 = (c - (a * b)) % m',
            '    r3 = ((a * b + c) ^ d) % KNUTH_DIV',
            f'    r4 = ((a * b) - c + d) >> {rshift_k}',
            '    r5 = ((a * b + c) >> 20) & 0x3FFFFFFF',
            '    return (r1, r2, r3, r4, r5)',
            '',
            'def dyn_shift_and_mask(a, b, k, mask):',
            '    try:',
            '        v1 = ((a << k) + b) & mask',
            '    except ValueError as e:',
            '        v1 = ("valerr", str(e))',
            '    v2 = (a * b + 12345) & mask',
            '    return (v1, v2)',
            '',
            'def target_wide_ints(step):',
            '    if USE_BIG or step >= 4:',
            '        b = WideBox((1 << 40) + step + 3, (1 << 40) + step + 5)',
            '        a_v, b_v = (1 << 45) + step, -(1 << 44) - step - 1',
            '    else:',
            f'        b = WideBox(step + 7, step + {bias + 3})',
            '        a_v, b_v = step * 1000 + 13, step * 777 - 9',
            '    other = WideBox(0, 0)',
            '    r_wrap = lcg_and_wrap_cse(step + 42, b, other, 6)',
            '    m_use = -MOD_VAL if (step & 1) else MOD_VAL',
            '    r_wide = wide_i128_mix(a_v, b_v, step * 19 - 5, step * 31 + 7, m_use)',
            '    shifts = (0, 1, 31, 58, 63, 64, -1 if step >= 5 else 12)',
            '    masks = (0xFFFF, LCG_MASK, -7 if step >= 5 else 0x3FFFFFF)',
            '    r_dyn = dyn_shift_and_mask(a_v, b_v, shifts[step % len(shifts)], masks[step % len(masks)])',
            '    return (r_wrap, r_wide, r_dyn)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 4',
            'MUTATE_PHASES = 1',
            'TARGETS = ("lcg_and_wrap_cse", "wide_i128_mix", "dyn_shift_and_mask", "target_wide_ints")',
            'REFCOUNT_WATCH = ("WideBox", "lcg_and_wrap_cse", "wide_i128_mix")',
            '',
            'def run_typical(step):',
            '    return target_wide_ints(step)',
            '',
            'def run_adversarial(step):',
            '    return target_wide_ints(step + 4)',
            '',
            'def mutate_state(phase):',
            '    global USE_BIG, LCG_MASK',
            '    USE_BIG = True',
            '    LCG_MASK = 0xFFFFFF if (phase & 1) == 0 else -15',
            '',
            'def refcount_probe(sentinels):',
            '    b = WideBox((1 << 40) + 1, (1 << 40) + 2)',
            '    o = WideBox(0, 0)',
            '    r = lcg_and_wrap_cse(5, b, o, 3)',
            '    w = wide_i128_mix(1 << 42, 1 << 41, 7, 9, MOD_VAL)',
            '    return (r[0], w[0], sentinels[0] is sentinels[0])',
        ]
        return '\n'.join(lines) + '\n'


##
# Compositional Profile 14: Unboxed divmod, VirtualStrIter / VirtualEnumIter(str), zip & pure genexpr splice


class SynthDivmodStrIterZipGenexprProfile(SourceProfile):
    """
    Synthesizes programs stressing unboxed `divmod` -> `VirtualTuple` (unpack, escape, negative/zero/float/bigint),
    `VirtualStrIter` & `VirtualEnumIter(str)` across ASCII/Latin-1/UCS-2/UCS-4 strings, and pure `<genexpr>` callee
    splicing + `zip(...)` fusion (including `strict=True` unequal-length `ValueError`).
    """

    @property
    def name(self) -> str:
        return 'synth_divmod_str_iter_zip_genexpr'

    def generate(self, rng: random.Random, seed: int) -> str:
        mult = rng.randint(2, 9)
        bias = rng.randint(1, 31)
        ascii_s = f'paal_{seed}_abcXYZ0123'
        latin1_s = f'caf\\xe9_{seed}_\\xff\\xe0'
        ucs2_s = f'hi\\u2603\\u03b1_{seed}_\\ufffd'
        ucs4_s = f'go\\U0001f680\\U00010400_{seed}_z'

        lines = [
            f'# seed={seed} mult={mult} bias={bias}',
            f'STRINGS = ("{ascii_s}", "{latin1_s}", "{ucs2_s}", "{ucs4_s}")',
            'STRICT_ZIP = False',
            '',
            'def _pure_weight(x, y):',
            f'    return (x * {mult} + y + {bias}) ^ (x & 7)',
            '',
            'def divmod_kernels(a, b):',
            '    try:',
            '        q, r = divmod(a, b)',
            '        escaped = divmod(a + 1, b)',
            '        return (q, r, escaped[0] + escaped[1])',
            '    except ZeroDivisionError as e:',
            '        return ("zde", type(e).__name__)',
            '',
            'def str_viter_kernel(s, stop_at):',
            '    acc = 0',
            '    for ch in s:',
            '        acc += ord(ch)',
            '    acc2 = 0',
            '    for idx, ch in enumerate(s):',
            '        if idx == stop_at:',
            '            break',
            '        acc2 += (idx + 1) * ord(ch)',
            '    return (acc, acc2)',
            '',
            'def zip_genexpr_kernel(xs, ys, strict_flag):',
            '    s1 = sum(_pure_weight(a, b) for a, b in zip(xs, ys))',
            '    s2 = sum(i * (a + b) for i, (a, b) in enumerate(zip(xs, ys)))',
            '    has_big = any((a * b) > 50 for a, b in zip(xs, ys))',
            '    try:',
            '        pairs = tuple((a, b) for a, b in zip(xs, ys, strict=strict_flag))',
            '        n_pairs = len(pairs)',
            '    except ValueError:',
            '        n_pairs = -1',
            '    return (s1, s2, has_big, n_pairs)',
            '',
            'def target_divmod_str_zip(step):',
            '    divs = (7, -5, 13, 0 if step >= 6 else 3, (1 << 70) + 1 if step >= 5 else 11)',
            '    d = divs[step % len(divs)]',
            '    a = (-1000 - step * 17) if (step & 1) else (1000 + step * 23)',
            '    r_dm = divmod_kernels(a, d)',
            '    s = STRINGS[step % len(STRINGS)]',
            '    r_str = str_viter_kernel(s, 4 + (step % 5))',
            '    xs = [step + i for i in range(6)]',
            '    ys = [step * 2 + i for i in range(5 if (step >= 5 or STRICT_ZIP) else 6)]',
            '    r_zip = zip_genexpr_kernel(xs, ys, STRICT_ZIP or step >= 5)',
            '    return (r_dm, r_str, r_zip)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 4',
            'MUTATE_PHASES = 1',
            'TARGETS = ("_pure_weight", "divmod_kernels", "str_viter_kernel",',
            '           "zip_genexpr_kernel", "target_divmod_str_zip")',
            'REFCOUNT_WATCH = ("STRINGS", "divmod_kernels", "zip_genexpr_kernel")',
            '',
            'def run_typical(step):',
            '    return target_divmod_str_zip(step)',
            '',
            'def run_adversarial(step):',
            '    return target_divmod_str_zip(step + 4)',
            '',
            'def mutate_state(phase):',
            '    global STRICT_ZIP',
            '    STRICT_ZIP = (phase % 2 == 0)',
            '',
            'def refcount_probe(sentinels):',
            '    r1 = divmod_kernels(123, 7)',
            '    r2 = str_viter_kernel(STRINGS[2], 3)',
            '    r3 = zip_genexpr_kernel([1, 2, 3], [4, 5, 6], False)',
            '    return (r1[0], r2[0], r3[0], sentinels[0] is sentinels[0])',
        ]
        return '\n'.join(lines) + '\n'


##
# Compositional Profile 15: ObjectLock scalar-field caching & StoreField(locked=True, trylock_only=True)


class SynthObjectLockScalarFieldsProfile(SourceProfile):
    """
    Synthesizes programs hammering `ObjectLock` scalar-field caching and `StoreField(locked=True, trylock_only=True)`
    across plain and `__slots__` objects, aliased parameters (`o1 is o2`), `vars()` / `__dict__` mid-loop mutation,
    attribute deletion, type/descriptor swaps, and cross-thread contention via `chaos.py`.
    """

    @property
    def name(self) -> str:
        return 'synth_object_lock_scalar_fields'

    def generate(self, rng: random.Random, seed: int) -> str:
        k1 = rng.randint(2, 7)
        k2 = rng.randint(3, 11)
        iters = rng.randint(6, 12)

        lines = [
            f'# seed={seed} k1={k1} k2={k2}',
            'class PlainState:',
            '    def __init__(self, x, y, f):',
            '        self.x = x',
            '        self.y = y',
            '        self.f = f',
            '        self.tag = "ok"',
            '',
            'class SlottedState:',
            '    __slots__ = ("x", "y", "f", "tag")',
            '    def __init__(self, x, y, f):',
            '        self.x = x',
            '        self.y = y',
            '        self.f = f',
            '        self.tag = "slot"',
            '',
            'SHARED_PLAIN = PlainState(1, 2, 0.5)',
            'SHARED_SLOT = SlottedState(3, 4, 1.5)',
            '',
            'def locked_scalar_loop(a, b, n, mutate_dict):',
            '    acc = 0',
            '    for i in range(n):',
            f'        a.x = a.x + b.y + {k1}',
            f'        b.y = b.y + (i & 3) + {k2}',
            '        a.f = a.f + 0.25',
            '        if mutate_dict and i == 2 and hasattr(a, "__dict__"):',
            '            vars(a)["x"] = a.x + 100',
            '            vars(a)["extra"] = i',
            '        acc += a.x - b.y',
            '    return (acc, a.x, b.y, int(a.f * 4))',
            '',
            'def target_object_lock(step):',
            '    p1 = PlainState(step + 1, step + 2, 1.0)',
            '    p2 = PlainState(step + 3, step + 4, 2.0)',
            '    s1 = SlottedState(step + 5, step + 6, 0.5)',
            '    s2 = SlottedState(step + 7, step + 8, 1.5)',
            f'    r1 = locked_scalar_loop(p1, p2, {iters}, False)',
            f'    r2 = locked_scalar_loop(p1, p1, {iters}, step >= 4)',
            f'    r3 = locked_scalar_loop(s1, s2, {iters}, False)',
            f'    r4 = locked_scalar_loop(s1, s1, {iters}, False)',
            '    if step >= 5:',
            '        del p2.y',
            '        try:',
            '            r5 = locked_scalar_loop(p2, p1, 2, False)',
            '        except AttributeError:',
            '            r5 = ("attrerr",)',
            '    else:',
            '        r5 = ("ok",)',
            '    return (r1, r2, r3, r4, r5)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 3',
            'MUTATE_PHASES = 1',
            'TARGETS = ("locked_scalar_loop", "target_object_lock")',
            'REFCOUNT_WATCH = ("PlainState", "SlottedState", "SHARED_PLAIN", "SHARED_SLOT")',
            '',
            'def run_typical(step):',
            '    return target_object_lock(step)',
            '',
            'def run_adversarial(step):',
            '    return target_object_lock(step + 4)',
            '',
            'def mutate_state(phase):',
            '    PlainState.bonus = phase + 1',
            '',
            'def refcount_probe(sentinels):',
            '    p1 = PlainState(1, 2, 0.5)',
            '    p2 = PlainState(3, 4, 1.5)',
            '    p1.tag = sentinels[0]',
            '    r = locked_scalar_loop(p1, p2, 4, False)',
            '    p1.tag = None',
            '    return (r[0], sentinels[0] is sentinels[0])',
        ]
        return '\n'.join(lines) + '\n'


##
# Compositional Profile 16: Value-ranked inlining planner, post-lift [FL] retraction, & profitability gating


class SynthRankedInliningAndProfitProfile(SourceProfile):
    """
    Synthesizes programs hammering value-ranked inlining (`planner.py`), post-lift `[FL]` retraction, and two-stage
    profitability gating (`_retired_profiles` weak retention + caller splicing + wait-queue re-tiering on global/
    callee mutation).
    """

    @property
    def name(self) -> str:
        return 'synth_ranked_inlining_and_profit'

    def generate(self, rng: random.Random, seed: int) -> str:
        n_helpers = rng.randint(6, 9)
        coefs = [rng.randint(2, 13) for _ in range(n_helpers)]
        biases = [rng.randint(1, 29) for _ in range(n_helpers)]

        lines = [
            f'# seed={seed} n_helpers={n_helpers}',
            'SCALE = 3',
            'COLD_RAISE = False',
            '',
        ]
        for idx in range(n_helpers):
            lines.extend([
                f'def _hlp_{idx}(x):',
                f'    return (x * {coefs[idx]} + {biases[idx]}) ^ (x >> 1)',
                '',
            ])

        # Helper with a cold arm that allocates/raises (triggers [FL] retraction when spliced or taken).
        lines.extend([
            'def _maybe_cold(x, flag):',
            '    if flag:',
            '        return [x, x + 1, x + 2]',
            '    return x * SCALE + 1',
            '',
            '# Loop-free glue wrapper that hits Stage-2 profitability refusal while tiny `_hlp_0` stays spliceable.',
            'def _unprofitable_glue(a, b, c):',
            '    s = repr(_hlp_0(a)) + "|" + str(_hlp_1(b)) + "|" + repr(c)',
            '    return (len(s), s[:8])',
            '',
            'def hot_ranked_caller(n, flag):',
            '    acc = 0',
            '    for i in range(n):',
        ])
        for idx in range(n_helpers):
            lines.append(f'        acc += _hlp_{idx}(i + (acc & 15))')
        lines.extend([
            '        v = _maybe_cold(i, flag and i == n - 1)',
            '        acc += len(v) if isinstance(v, list) else v',
            '    return acc',
            '',
            'def target_ranked_profit(step):',
            '    g = _unprofitable_glue(step, step + 1, step + 2)',
            '    h = hot_ranked_caller(8 + (step % 4), COLD_RAISE or step >= 5)',
            '    return (g, h)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 3',
            'MUTATE_PHASES = 2',
            'TARGETS = ("_hlp_0", "_hlp_1", "_maybe_cold", "_unprofitable_glue",',
            '           "hot_ranked_caller", "target_ranked_profit")',
            'REFCOUNT_WATCH = ("_hlp_0", "_unprofitable_glue", "hot_ranked_caller")',
            '',
            'def run_typical(step):',
            '    return target_ranked_profit(step)',
            '',
            'def run_adversarial(step):',
            '    return target_ranked_profit(step + 4)',
            '',
            'def mutate_state(phase):',
            '    global SCALE, COLD_RAISE, _hlp_0',
            '    if phase == 0:',
            '        SCALE = 7',
            '        COLD_RAISE = True',
            '    else:',
            '        _hlp_0 = lambda x: (x * 5 + 11)',
            '',
            'def refcount_probe(sentinels):',
            '    r = hot_ranked_caller(5, False)',
            '    g = _unprofitable_glue(1, 2, 3)',
            '    return (r, g[0], sentinels[0] is sentinels[0])',
        ])
        return '\n'.join(lines) + '\n'


##
# Compositional Profile 17: RawIntList, VirtualZipIter, TupleIntItem, exact_i64 & same-block box elision


class SynthRawIntListZipBoxElisionProfile(SourceProfile):
    """
    Synthesizes programs hammering:
    - Stack-resident `RawIntList` (`BuildIntList`, `IntListAppend`, `IntListItem`, `IntListStore`, `IntListLen`)
      across inline (`<= 64`), heap-spilled (`> 64`), 2-slot ping-pong outer-loop reassignment, negative/OOB
      indexing, `try/except` materialization, and `sys._getframe()` deopt inspection.
    - 2-arg `VirtualZipIter` + `ZipVal` over `list`/`tuple`/polymorphic pairs, unequal lengths, empty iterables,
      PEP 709 comprehensions, mid-loop mutation, and mid-loop exception materialization (`ll_make_zip2_iter_steal`).
    - Module-level immutable int-tuple tables (`TupleIntItem` + global rebinding invalidation).
    - `exact_i64` chains feeding `wrap_u64`/`wrap_u32` hardware rotates, locked-list borrowed reads (including
      aliased mutation), and same-block overwritten scalar `BoxInt`/`BoxFloat` stores with intervening `try/except`.
    """

    @property
    def name(self) -> str:
        return 'synth_raw_intlist_zip_boxelision'

    def generate(self, rng: random.Random, seed: int) -> str:
        rot1 = rng.randint(1, 31)
        rot2 = rng.randint(1, 31)
        spill_n = rng.randint(70, 96)
        inline_n = rng.randint(18, 42)
        c_mul = (rng.randint(1, 0xFFFF) << 16) | (rng.randint(1, 0xFFFF) | 1)
        c_xor = rng.randint(1, 0x7FFFFFFF)
        bias = rng.randint(3, 29)

        lines = [
            f'# seed={seed} rot1={rot1} rot2={rot2} spill_n={spill_n} inline_n={inline_n}',
            'import sys',
            '',
            f'_INT_TBL = tuple(((i * {c_mul}) ^ {c_xor}) & 0xFFFFFFFF for i in range(64))',
            '',
            'def raw_intlist_inline_and_spill(n, oob_at):',
            '    w = [0, 1, 2, 3]',
            '    acc = 0',
            '    for i in range(4, n):',
            '        prev1 = w[i - 1]',
            '        prev2 = w[i - 2]',
            '        v = (prev1 + prev2 + _INT_TBL[i & 63]) & 0xFFFFFFFF',
            '        w.append(v)',
            '        if (i & 3) == 0:',
            '            w[i - 3] = (w[i - 3] ^ v) & 0xFFFFFFFF',
            '        acc = (acc + w[-1] + len(w)) & 0xFFFFFFFF',
            '    if oob_at >= 0:',
            '        try:',
            '            acc = (acc + w[oob_at]) & 0xFFFFFFFF',
            '        except IndexError:',
            '            acc = (acc + len(w) + w[-2]) & 0xFFFFFFFF',
            '    return (acc, len(w), w[0], w[-1])',
            '',
            'def raw_intlist_pingpong_outer(outer_n, inner_n, do_inspect):',
            '    total = 0',
            '    for k in range(outer_n):',
            '        buf = [k, k + 1]',
            '        for j in range(2, inner_n):',
            '            buf.append((buf[j - 1] + buf[j - 2] + _INT_TBL[(j + k) & 63]) & 0xFFFFFFFF)',
            '        if do_inspect and k == outer_n - 1:',
            '            f_loc = sys._getframe(0).f_locals',
            '            total = (total + len(f_loc["buf"]) + f_loc["buf"][-1]) & 0xFFFFFFFF',
            '        else:',
            '            total = (total + buf[-1] + buf[0] + len(buf)) & 0xFFFFFFFF',
            '    return total',
            '',
            'def zip2_virtual_and_poly(seq0, seq1, mutate_mid, div_zero_at):',
            '    s = 0',
            '    idx = 0',
            '    for a, b in zip(seq0, seq1):',
            '        try:',
            '            if div_zero_at == idx:',
            '                _ = 1 // 0',
            '            s = (s + a * 3 + b * 5 + idx) & 0xFFFFFFFF',
            '        except ZeroDivisionError:',
            f'            s = (s + a + b + {bias}) & 0xFFFFFFFF',
            '        if mutate_mid and idx == 1 and isinstance(seq0, list):',
            '            seq0.append((a + b) & 0xFFFF)',
            '        idx += 1',
            '    comp = [(x ^ y) & 0xFFFFFFFF for x, y in zip(seq0, seq1)]',
            '    return (s, len(comp), comp[-1] if comp else -1)',
            '',
            'def exact_i64_rot32_and_boxelision(a, b, n, fail_div):',
            '    mask = 0xFFFFFFFF',
            '    wide = 0',
            '    fval = 1.25',
            '    x = 11',
            '    for i in range(n):',
            f'        r1 = ((a << {rot1}) | (a >> {32 - rot1})) & mask',
            f'        r2 = ((b << {rot2}) | (b >> {32 - rot2})) & mask',
            '        wide = ((a << 30) | (a >> 2)) ^ ((b << 19) | (b >> 13))',
            '        a = (wide + r1 + _INT_TBL[i & 63]) & mask',
            '        b = (b + r2 + 1) & mask',
            '        try:',
            '            x = (a + b) & 0xFFFF',
            '            fval = float(x) + 0.5',
            '            q = 100 // (0 if (fail_div and i == n - 1) else (i + 1))',
            '            x = (x + q) & 0xFFFF',
            '            fval = fval + 1.5',
            '        except ZeroDivisionError:',
            '            a = (a ^ x) & mask',
            '    return (a, b, wide, x, int(fval * 4))',
            '',
            'def locked_list_borrow_and_alias(xs, ys, n):',
            '    acc = 0',
            '    for i in range(n):',
            '        v0 = xs[i % len(xs)]',
            '        v1 = ys[i % len(ys)]',
            '        acc = (acc + v0 + v1) & 0xFFFFFFFF',
            '    # Separate loop mutating an aliased list verifies borrow elision stays sound.',
            '    for i in range(min(4, len(xs))):',
            '        ys[i % len(ys)] = (xs[i] + i + 1) & 0xFFFF',
            '        acc = (acc + xs[i]) & 0xFFFFFFFF',
            '    return acc',
            '',
            'def target_intlist_zip_box(step, adversarial):',
            f'    n_in = {inline_n} + (step % 5)',
            f'    n_sp = {spill_n} + (step % 7)',
            '    r_in = raw_intlist_inline_and_spill(n_in, n_in + 5 if adversarial else -1)',
            '    r_sp = raw_intlist_inline_and_spill(n_sp, n_sp + 5 if adversarial else -1)',
            '    r_pp = raw_intlist_pingpong_outer(4, n_sp if adversarial else n_in, adversarial)',
            '    l0 = [step + i for i in range(8)]',
            '    l1 = [step * 2 + i for i in range(6 if adversarial else 8)]',
            '    t0 = tuple(step + i for i in range(7))',
            '    t1 = tuple(step * 3 + i for i in range(9))',
            '    r_z1 = zip2_virtual_and_poly(l0, l1, adversarial, 2 if adversarial else -1)',
            '    r_z2 = zip2_virtual_and_poly(t0, t1, False, 1 if adversarial else -1)',
            '    r_z3 = zip2_virtual_and_poly(list(t0), t1, False, -1)',
            '    r_z4 = zip2_virtual_and_poly([], t1, False, -1)',
            '    r_w = exact_i64_rot32_and_boxelision(',
            '        (step * 17 + 0x1234567) & 0xFFFFFFFF,',
            '        (step * 29 + 0x89ABCDE) & 0xFFFFFFFF,',
            '        10 + (step % 5),',
            '        adversarial,',
            '    )',
            '    b_xs = [step + i for i in range(10)]',
            '    b_ys = [step + 2 * i for i in range(10)]',
            '    r_lb1 = locked_list_borrow_and_alias(b_xs, b_ys, 12)',
            '    r_lb2 = locked_list_borrow_and_alias(b_xs, b_xs, 12)',
            '    if adversarial:',
            '        try:',
            '            _ = _INT_TBL[999]',
            '            r_tbl = -1',
            '        except IndexError:',
            '            r_tbl = _INT_TBL[-1]',
            '    else:',
            '        r_tbl = _INT_TBL[step & 63]',
            '    return (r_in, r_sp, r_pp, r_z1, r_z2, r_z3, r_z4, r_w, r_lb1, r_lb2, r_tbl)',
            '',
            'TYPICAL_STEPS = 4',
            'ADVERSARIAL_STEPS = 3',
            'MUTATE_PHASES = 1',
            'TARGETS = (',
            '    "raw_intlist_inline_and_spill",',
            '    "raw_intlist_pingpong_outer",',
            '    "zip2_virtual_and_poly",',
            '    "exact_i64_rot32_and_boxelision",',
            '    "locked_list_borrow_and_alias",',
            '    "target_intlist_zip_box",',
            ')',
            'REFCOUNT_WATCH = ("_INT_TBL", "raw_intlist_inline_and_spill", "zip2_virtual_and_poly")',
            '',
            'def run_typical(step):',
            '    return target_intlist_zip_box(step, False)',
            '',
            'def run_adversarial(step):',
            '    return target_intlist_zip_box(step + 4, True)',
            '',
            'def mutate_state(phase):',
            '    global _INT_TBL',
            f'    _INT_TBL = tuple(((i * {c_mul}) ^ ({c_xor} + phase + 1)) & 0xFFFFFFFF for i in range(64))',
            '',
            'def refcount_probe(sentinels):',
            '    r1 = raw_intlist_inline_and_spill(72, -1)',
            '    r2 = raw_intlist_pingpong_outer(3, 70, False)',
            '    r3 = zip2_virtual_and_poly([1, 2, 3], (4, 5, 6), False, -1)',
            '    r4 = exact_i64_rot32_and_boxelision(123, 456, 6, False)',
            '    return (r1[0], r2, r3[0], r4[0], sentinels[0] is sentinels[0])',
        ]
        return '\n'.join(lines) + '\n'


SYNTH_SOURCE_PROFILES: tuple[tuple[SourceProfile, float], ...] = (
    (SynthAliasLoopsProfile(), 1.8),
    (SynthVarargsGuardsProfile(), 1.8),
    (SynthOwnershipPeaProfile(), 1.8),
    (SynthSignalsGensProfile(), 1.6),
    (SynthProtocolLifetimesProfile(), 1.9),
    (SynthVirtualFuncGenexprProfile(), 1.9),
    (SynthSuperGetattr3XcloseProfile(), 1.9),
    (SynthStrictRelaxedRacesProfile(), 1.8),
    (SynthJumpTablesAndSwitchesProfile(), 1.9),
    (SynthPostLeafProtocolsProfile(), 1.9),
    (SynthGcUnboxedResurrectionProfile(), 1.8),
    (SynthPortableImmortalsProfile(), 1.9),
    (SynthWideIntChainsProfile(), 2.0),
    (SynthDivmodStrIterZipGenexprProfile(), 2.0),
    (SynthObjectLockScalarFieldsProfile(), 2.0),
    (SynthRankedInliningAndProfitProfile(), 2.0),
    (SynthRawIntListZipBoxElisionProfile(), 2.2),
)
