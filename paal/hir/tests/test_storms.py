# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Code that keeps leaving for the interpreter at one instruction is made again with that instruction lifted as itself
(paal.hir.runtime.engine): the runtime says where each leave went on from, an instruction that took a quarter of a
storm's is the one whose typed form - or whose plan - keeps failing, and the function stays this engine's with that
one site given up, where before it was handed whole to the built-in tier.
"""
import threading
import types

from ... import get_code_state
from ... import get_compiled_metadata
from ...testing import wait_jit_idle
from ..runtime import engine as engine_module
from ..runtime.storms import STORM
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
class A:
    def __init__(self, v):
        self.v = v
        self.w = v * 2


class B:
    def __init__(self, v):
        self.w = -v
        self.v = v


def read(x, k):
    return x.v + x.w + k


def total(xs):
    t = 0
    for x in xs:
        t += x.w
    return t
"""


def _fresh() -> types.SimpleNamespace:
    ns: dict = {'__name__': 'paal_hir_storms'}
    exec(compile(_SRC, '<hir-storms>', 'exec'), ns)  # noqa: S102
    return types.SimpleNamespace(**ns)


def _settle(fn, args, want, *, until) -> dict:
    md: dict = {}
    for _ in range(40):
        for _ in range(40):
            assert fn(*args) == want
        assert wait_jit_idle()
        md = dict(get_compiled_metadata(fn) or {})
        if until(md):
            break
    return md


def test_a_read_whose_guard_keeps_failing_is_lifted_as_itself_and_nothing_else_is_given_up() -> None:
    m = _fresh()
    a = m.A(3)
    # Same class A, with a dict-subclass __dict__ so inline-values + exact-dict LoadField misses even after
    # re-profiling confirms the receiver is still A: both reads permanently despecialize while `+` stays typed.

    class _SubDict(dict):
        pass

    combined = m.A(0)
    combined.__dict__ = _SubDict({'v': 0, 'w': 0})
    with hir_session():
        drive(m.read, [(a, 1)])
        assert 'LOAD_ATTR' not in graph_of(m.read)
        md = _settle(
            m.read, (combined, 1), 1,
            until=lambda md: md.get('despecialized') and not md.get('reprofile_sites'),
        )
        assert md.get('kind') == 'hir' and md.get('despecialized'), md
        assert not md.get('observed'), md  # (no guard on the frame was what left)
        md = _settle(
            m.read, (combined, 1), 1,
            until=lambda md: len(md.get('despecialized', ())) >= 2 and not md.get('reprofile_sites'),
        )
        assert md.get('kind') == 'hir' and len(md['despecialized']) == 2, md
        graph = graph_of(m.read)
        assert graph.count('Generic LOAD_ATTR') == 2, graph
        assert 'IntBinary' in graph, graph  # (the additions are what they were)
        before = get_code_state(m.read)['deopts']
        for _ in range(200):
            assert m.read(combined, 1) == 1
            assert m.read(a, 1) == 10
        assert get_code_state(m.read)['deopts'] == before  # (nothing leaves any more)
        assert (get_compiled_metadata(m.read) or {}).get('kind') == 'hir'


def test_a_loop_that_keeps_leaving_on_the_way_round_stays_this_engines() -> None:
    m = _fresh()
    ints = [m.A(i) for i in range(12)]
    floats = [m.A(i + 0.5) for i in range(12)]
    want = m.total(floats)
    with hir_session():
        drive(m.total, [(ints,)])
        md = _settle(m.total, (floats,), want, until=lambda md: md.get('storms'))
        assert md.get('kind') == 'hir', md
        for _ in range(6):
            md = _settle(m.total, (floats,), want, until=lambda md: False)
        before = get_code_state(m.total)['deopts']
        for _ in range(100):
            assert m.total(floats) == want
        assert get_code_state(m.total)['deopts'] == before
        assert (get_compiled_metadata(m.total) or {}).get('kind') == 'hir'


def test_storm_detaches_entry_while_recompile_is_in_flight(monkeypatch) -> None:
    m = _fresh()
    a = m.A(3)

    class _SubDict(dict):
        pass

    combined = m.A(0)
    combined.__dict__ = _SubDict({'v': 0, 'w': 0})

    orig_compile_one = engine_module.HirEngine.compile_one
    gate_armed = threading.Event()
    storm_entered = threading.Event()
    release_storm = threading.Event()

    def gated_compile_one(self, runtime, worker, job):  # noqa: ANN001, ANN202
        code = job.code
        if code is m.read.__code__ and gate_armed.is_set():
            prev = runtime.get_compiled_metadata(code)
            if prev is not None and prev.get('kind') == 'hir':
                st = get_code_state(code)
                if st['deopts'] - prev.get('deopts_at_compile', 0) >= STORM // 2:
                    storm_entered.set()
                    release_storm.wait(timeout=10.0)
        return orig_compile_one(self, runtime, worker, job)

    monkeypatch.setattr(engine_module.HirEngine, 'compile_one', gated_compile_one)
    with hir_session():
        drive(m.read, [(a, 1)])
        before = get_code_state(m.read)['deopts']
        gate_armed.set()
        try:
            for _ in range(1000):
                assert m.read(combined, 1) == 1
            assert storm_entered.wait(timeout=10.0)
            st_mid = get_code_state(m.read)
            # Detached while storm recompile is in flight: entry is 0, status stays READY, and deopts stopped
            # climbing immediately after tripping STORM // 2 instead of spinning all 1,000 calls.
            assert st_mid['state'] == 'READY', st_mid
            assert st_mid['entry'] == 0, st_mid
            assert st_mid['deopts'] - before <= STORM, st_mid
        finally:
            release_storm.set()

        assert wait_jit_idle()
        st_after = get_code_state(m.read)
        assert st_after['state'] == 'READY' and st_after['entry'] != 0, st_after
        assert m.read(combined, 1) == 1
        assert m.read(a, 1) == 10


def test_noop_storm_review_restores_detached_entry(monkeypatch) -> None:
    m = _fresh()
    a = m.A(3)

    class _SubDict(dict):
        pass

    combined = m.A(0)
    combined.__dict__ = _SubDict({'v': 0, 'w': 0})

    orig_review = engine_module.HirEngine._review
    swallow_armed = threading.Event()
    swallowed = threading.Event()

    def review_once_noop(self, code, prev, *, runtime=None):  # noqa: ANN001, ANN202
        if code is m.read.__code__ and swallow_armed.is_set() and not swallowed.is_set():
            st = get_code_state(code)
            if st['deopts'] - prev.get('deopts_at_compile', 0) >= STORM // 2:
                swallowed.set()
                return None
        return orig_review(self, code, prev, runtime=runtime)

    monkeypatch.setattr(engine_module.HirEngine, '_review', review_once_noop)
    with hir_session():
        drive(m.read, [(a, 1)])
        orig_entry = get_code_state(m.read)['entry']
        assert orig_entry != 0
        swallow_armed.set()
        # Drive exactly enough guard misses to detach at STORM // 2, then let the worker run the noop review.
        for _ in range(STORM // 2 + 4):
            assert m.read(combined, 1) == 1
        assert wait_jit_idle()
        assert swallowed.is_set()
        # Because _review returned None (engine_compiled_nothing), finish_compile_request must restore the
        # detached entry rather than stranding the function at entry == 0.
        st_restored = get_code_state(m.read)
        assert st_restored['state'] == 'READY', st_restored
        assert st_restored['entry'] == orig_entry, st_restored
        assert m.read(a, 1) == 10


def test_multi_site_storm_attributes_sites_without_demoting() -> None:
    src = """
class Five:
    def __init__(self, v):
        self.a = v
        self.b = v + 1
        self.c = v + 2
        self.d = v + 3
        self.e = v + 4


def pick(x, k):
    if k == 0:
        return x.a
    if k == 1:
        return x.b
    if k == 2:
        return x.c
    if k == 3:
        return x.d
    return x.e
"""
    ns: dict = {'__name__': 'paal_hir_storms_multi'}
    exec(compile(src, '<hir-storms-multi>', 'exec'), ns)  # noqa: S102
    five_cls, pick = ns['Five'], ns['pick']

    class _SubDict(dict):
        pass

    good = five_cls(10)
    bad = five_cls(0)
    bad.__dict__ = _SubDict({'a': 1, 'b': 2, 'c': 3, 'd': 4, 'e': 5})

    with hir_session():
        drive(pick, [(good, k) for k in range(5)])
        assert 'Generic LOAD_ATTR' not in graph_of(pick)

        # Round-robin across all 5 LOAD_ATTR sites so each accumulates ~13 deopts when the 64-deopt storm
        # detaches (below `STORM // 4 = 16`). Multi-site attribution must despecialize all 5 sites without
        # falsely marking the function `observed` or demoting it to `hir_first`.
        md: dict = {}
        for _ in range(30):
            for i in range(65):
                k = i % 5
                assert pick(bad, k) == k + 1
            assert wait_jit_idle()
            md = dict(get_compiled_metadata(pick) or {})
            if len(md.get('despecialized', ())) >= 5 and not md.get('reprofile_sites'):
                break

        assert md.get('kind') == 'hir', md
        assert not md.get('settled'), md
        assert not md.get('observed'), md
        assert len(md.get('despecialized', ())) == 5, md
        before = get_code_state(pick)['deopts']
        for i in range(100):
            k = i % 5
            assert pick(bad, k) == k + 1
            assert pick(good, k) == 10 + k
        assert get_code_state(pick)['deopts'] == before


def test_pure_c_join_on_generator_skips_blind_list_tuple_guard() -> None:
    src = """
def join_gen(sep, xs):
    return sep.join(str(x) for x in xs)
"""
    ns: dict = {'__name__': 'paal_hir_storms_pure_c'}
    exec(compile(src, '<hir-storms-pure-c>', 'exec'), ns)  # noqa: S102
    join_gen = ns['join_gen']

    with hir_session():
        drive(join_gen, [(',', [1, 2, 3])])
        before = get_code_state(join_gen)['deopts']
        for _ in range(100):
            assert join_gen(',', [1, 2, 3]) == '1,2,3'
        assert get_code_state(join_gen)['deopts'] == before
        assert (get_compiled_metadata(join_gen) or {}).get('storms', 0) == 0


def test_spliced_callee_attr_miss_upgrades_callee_and_keeps_splice() -> None:
    src = """
class P:
    def __init__(self, x):
        self.seen = 0
        self.x = x


class Q:
    def __init__(self, x):
        self.seen = 0
        self.pad = 1
        self.x = x


def read_x(o):
    o.seen = 1
    return o.x


def outer(o):
    return read_x(o) + 1
"""
    ns: dict = {'__name__': 'paal_hir_storms_spliced_miss'}
    exec(compile(src, '<hir-storms-spliced-miss>', 'exec'), ns)  # noqa: S102
    cls_p, cls_q, read_x, outer = ns['P'], ns['Q'], ns['read_x'], ns['outer']
    p, q = cls_p(10), cls_q(20)

    with hir_session():
        drive(read_x, [(p,)])
        drive(outer, [(p,)])
        assert ' in read_x@' in graph_of(outer)

        # Calling `outer(q)` misses inside the spliced body of `read_x` after `o.seen = 1` (`callee.done == True`).
        # Cold miss recording updates `read_x`'s ProfileStore, `hir_note_resume` notifies `read_x`, `read_x`
        # upgrades to a 2-way PIC and wakes `outer` via `_splicers`, keeping `read_x` spliced with zero despec.
        for _ in range(20):
            for _ in range(40):
                assert outer(q) == 21
                assert outer(p) == 11
            assert wait_jit_idle()
            cmd = dict(get_compiled_metadata(read_x) or {})
            omd = dict(get_compiled_metadata(outer) or {})
            if cmd.get('splice_rev', 0) > 0 and omd.get('callee_splice_rev', {}).get(read_x.__code__, 0) > 0:
                break

        omd = dict(get_compiled_metadata(outer) or {})
        assert omd.get('kind') == 'hir' and not omd.get('despecialized'), omd
        assert ' in read_x@' in graph_of(outer)
        before_outer = get_code_state(outer)['deopts']
        before_callee = get_code_state(read_x)['deopts']
        for _ in range(100):
            assert outer(p) == 11
            assert outer(q) == 21
        assert get_code_state(outer)['deopts'] == before_outer
        assert get_code_state(read_x)['deopts'] == before_callee


def test_dynamic_callee_miss_upgrades_to_poly_pic_via_miss_store() -> None:
    src = """
def f1(x):
    return x + 1


def f2(x):
    return x + 2


def f3(x):
    return x + 3


def dispatch(fn, x):
    return fn(x)
"""
    ns: dict = {'__name__': 'paal_hir_storms_callee_pic'}
    exec(compile(src, '<hir-storms-callee-pic>', 'exec'), ns)  # noqa: S102
    f1, f2, f3, dispatch = ns['f1'], ns['f2'], ns['f3'], ns['dispatch']

    with hir_session():
        drive(f1, [(10,)])
        drive(f2, [(10,)])
        drive(dispatch, [(f1, 10)])
        assert 'GuardIs' in graph_of(dispatch)

        md: dict = {}
        for _ in range(20):
            for _ in range(40):
                assert dispatch(f2, 10) == 12
                assert dispatch(f1, 10) == 11
            assert wait_jit_idle()
            md = dict(get_compiled_metadata(dispatch) or {})
            if md.get('instant_reprofiles', 0) >= 1:
                break

        assert md.get('kind') == 'hir', md
        assert md.get('instant_reprofiles', 0) >= 1 and md.get('reprofiles', 0) == 0, md
        assert not md.get('despecialized'), md
        # Upgraded to `_call_poly_profiled`: zero deopts for f1, f2, AND a 3rd unseen callable f3.
        before = get_code_state(dispatch)['deopts']
        for _ in range(100):
            assert dispatch(f1, 10) == 11
            assert dispatch(f2, 10) == 12
            assert dispatch(f3, 10) == 13
        assert get_code_state(dispatch)['deopts'] == before


def test_periodic_backedge_gc_does_not_cause_deopt_storm() -> None:
    """
    Periodic runtime events (`_PY_GC_SCHEDULED_BIT`, `_PY_EVAL_PLEASE_STOP_BIT` from concurrent GC/STW) handing
    over at a loop `BackEdge` (`deopt_on_pending=True` framed or frameless) must not count as speculation deopts,
    detach the code, or cascade `StormReviewer` into `observed=True` / Tier-1 demotion.
    """

    import dis  # noqa: PLC0415
    import gc  # noqa: PLC0415
    import threading  # noqa: PLC0415
    import time  # noqa: PLC0415

    src = """
class Box:
    def __init__(self, k):
        self.k = k


def frameless_loop(xs):
    s = 0
    for x in xs:
        s += x
    return s


def hoisted_alloc_loop(box, xs):
    out = []
    for x in xs[1:]:
        out.append((x + box.k, x))
    return len(out)
"""
    ns: dict = {'__name__': 'paal_hir_storms_periodic_backedge'}
    exec(compile(src, '<hir-storms-periodic-backedge>', 'exec'), ns)  # noqa: S102
    box_cls = ns['Box']
    frameless_loop = ns['frameless_loop']
    hoisted_alloc_loop = ns['hoisted_alloc_loop']

    box = box_cls(7)
    small = list(range(40))
    big = list(range(1000))

    jb_offs_by_fn = {
        fn: {i.offset for i in dis.get_instructions(fn) if i.opname.startswith('JUMP_BACKWARD')}
        for fn in (frameless_loop, hoisted_alloc_loop)
    }
    for fn, jb_offs in jb_offs_by_fn.items():
        assert jb_offs, fn.__name__

    with hir_session():
        drive(frameless_loop, [(small,)])
        drive(hoisted_alloc_loop, [(box, small)])

        md_fl = dict(get_compiled_metadata(frameless_loop) or {})
        md_ho = dict(get_compiled_metadata(hoisted_alloc_loop) or {})
        assert md_fl.get('kind') == 'hir' and md_fl.get('frameless_offset') is not None, md_fl
        assert md_ho.get('kind') == 'hir', md_ho

        # Neither function should expose JUMP_BACKWARD in `site_leaves`.
        for fn, md in ((frameless_loop, md_fl), (hoisted_alloc_loop, md_ho)):
            jb_offs = jb_offs_by_fn[fn]
            assert not (jb_offs & set(md.get('site_leaves', ()))), (fn.__name__, jb_offs, md.get('site_leaves'))

        deopts_fl_before = get_code_state(frameless_loop)['deopts']
        deopts_ho_before = get_code_state(hoisted_alloc_loop)['deopts']

        stop = threading.Event()

        def gc_poker() -> None:
            from ... import _rt  # noqa: PLC0415

            _rt.set_thread_disabled(True)
            try:
                for _ in range(80):
                    if stop.is_set():
                        break
                    gc.collect(0)
                    time.sleep(0.005)
            finally:
                _rt.set_thread_disabled(False)

        t = threading.Thread(target=gc_poker)
        t.start()
        try:
            for _ in range(25):
                assert frameless_loop(big) == 499500
                assert hoisted_alloc_loop(box, big) == 999
        finally:
            stop.set()
            t.join(10)

        assert wait_jit_idle()
        assert get_code_state(frameless_loop)['deopts'] == deopts_fl_before
        assert get_code_state(hoisted_alloc_loop)['deopts'] == deopts_ho_before
        for fn in (frameless_loop, hoisted_alloc_loop):
            md_after = dict(get_compiled_metadata(fn) or {})
            assert md_after.get('kind') == 'hir', md_after
            assert md_after.get('storms', 0) == 0, md_after
            assert not md_after.get('observed'), md_after


def test_large_code_bytes_dampens_retier_and_probe_reprofile() -> None:
    """
    Functions at or above `StormPolicy.large_code_bytes` skip speculative retiers and 2-compile probe-reprofile
    rounds and cap storm recompiles so large polymorphic functions (e.g. sympy `Mul.flatten`) do not serialize
    6-8 multi-second recompiles.
    """

    from ..runtime.storms import StormPolicy  # noqa: PLC0415
    from ..runtime.storms import StormReviewer  # noqa: PLC0415

    def sample(x: int) -> int:
        return x + 1

    small_rev = StormReviewer(StormPolicy(large_code_bytes=4096))
    large_rev = StormReviewer(StormPolicy(large_code_bytes=1))

    prev_retier = {
        'kind': 'hir',
        'held_back': 2,
        'retiers': 0,
        'deopts_at_compile': 0,
        'deopt_sites_at_compile': {},
        'native_calls_at_compile': 0,
    }
    p_small = small_rev.review(sample.__code__, prev_retier)
    p_large = large_rev.review(sample.__code__, prev_retier)
    assert p_small is not None and p_small.retiers == 1, p_small
    assert p_large is None, p_large


def test_local_class_factory_cascades_same_local_receiver_and_bounds_compiles(monkeypatch) -> None:
    """
    A factory defining a fresh `class` per call shares one `PyCodeObject` across unbounded receiver types. Once a
    `self.*` site overflows to `SEVERAL` (no common user base), `StormReviewer` must cascade despecialization across
    sibling `self.*` sites in one compile, avoid bogus `managed_dict` detours and wasted probe reprofiles, and leave
    unrelated monomorphic parameters (`cfg.scale`) specialized.
    """

    src = """
class Cfg:
    def __init__(self, scale):
        self.scale = scale


def make_runner(cfg):
    class Counter:
        def __init__(self, limit):
            self.limit = limit
            self.cur = 0
            self.acc = 0

        def run(self, c):
            if self.cur >= self.limit:
                return self.acc
            self.cur += 1
            self.acc += self.cur * c.scale
            return self.acc

    return Counter
"""
    ns: dict = {'__name__': 'paal_hir_storms_local_cls'}
    exec(compile(src, '<hir-storms-local-cls>', 'exec'), ns)  # noqa: S102
    cfg_cls, make_runner = ns['Cfg'], ns['make_runner']
    cfg = cfg_cls(3)

    opt_counts: dict[types.CodeType, int] = {}
    orig_compile = engine_module.HirEngine._compile

    def count_compile(self, runtime, code, dicts, prev, plan):  # noqa: ANN001, ANN202
        if plan.tier.speculates:
            opt_counts[code] = opt_counts.get(code, 0) + 1
        return orig_compile(self, runtime, code, dicts, prev, plan)

    monkeypatch.setattr(engine_module.HirEngine, '_compile', count_compile)

    with hir_session():
        run_code: types.CodeType | None = None
        init_code: types.CodeType | None = None
        for _ in range(30):
            cls = make_runner(cfg)
            run_code = cls.run.__code__
            init_code = cls.__init__.__code__
            for _ in range(35):
                obj = cls(3)
                assert obj.run(cfg) == 3
                assert obj.run(cfg) == 9
                assert obj.run(cfg) == 18
                assert obj.run(cfg) == 18
            assert wait_jit_idle()

        assert run_code is not None and init_code is not None
        md_run = dict(get_compiled_metadata(run_code) or {})
        md_init = dict(get_compiled_metadata(init_code) or {})
        assert md_run.get('kind') == 'hir', md_run
        assert md_init.get('kind') == 'hir', md_init
        # Bounded optimizing compiles (no 20-compile cascade), no wasted probe reprofiles or bogus managed_dict.
        assert opt_counts.get(run_code, 0) <= 8, (opt_counts.get(run_code), md_run)
        assert opt_counts.get(init_code, 0) <= 8, (opt_counts.get(init_code), md_init)
        assert md_run.get('reprofiles', 0) == 0, md_run
        assert md_run.get('managed_dict_sites', ()) == (), md_run
        # Sibling `self.*` sites despecialized together, while monomorphic `c.scale` stayed specialized.
        g_run = graph_of(cls.run)
        assert 'LoadField' in g_run, g_run

        # 20 more brand-new local classes must execute with zero further deopts or recompiles.
        deopts_before = get_code_state(run_code)['deopts']
        init_deopts_before = get_code_state(init_code)['deopts']
        compiles_before = opt_counts.get(run_code, 0)
        for _ in range(20):
            cls2 = make_runner(cfg)
            obj2 = cls2(3)
            assert obj2.run(cfg) == 3
            assert obj2.run(cfg) == 9
            assert obj2.run(cfg) == 18
        assert wait_jit_idle()
        assert get_code_state(run_code)['deopts'] == deopts_before
        assert get_code_state(init_code)['deopts'] == init_deopts_before
        assert opt_counts.get(run_code, 0) == compiles_before


def test_max_opt_compiles_caps_total_optimizing_compiles() -> None:
    """
    `StormPolicy.max_opt_compiles` provides a hard per-code ceiling across retiers, reprofiles, and storms so
    pathological functions settle to `hir_first` instead of recompiling indefinitely.
    """

    from ..runtime.storms import StormPolicy  # noqa: PLC0415
    from ..runtime.storms import StormReviewer  # noqa: PLC0415
    from ..runtime.tiers import ENTRY  # noqa: PLC0415

    def sample(x: int) -> int:
        return x + 1

    rev = StormReviewer(StormPolicy(max_opt_compiles=4))

    # Retier suppressed once opt_compiles reaches cap.
    prev_retier = {
        'kind': 'hir',
        'held_back': 2,
        'retiers': 0,
        'opt_compiles': 4,
        'deopts_at_compile': 0,
        'deopt_sites_at_compile': {},
        'native_calls_at_compile': 0,
    }
    assert rev.review(sample.__code__, prev_retier) is None

    # Regular storm at cap settles to ENTRY instead of continuing to recompile optimizing.
    prev_storm = {
        'kind': 'hir',
        'storms': 0,
        'opt_compiles': 4,
        'deopts_at_compile': -100,
        'deopt_sites_at_compile': {},
        'native_calls_at_compile': 0,
        'site_leaves': (2,),
    }
    plan = rev.review(sample.__code__, prev_storm)
    assert plan is not None and plan.tier is ENTRY and plan.settled is True, plan


def test_spliced_callee_entering_reprofile_wakes_splicer_and_converges_without_starvation() -> None:
    """
    When a spliced callee enters `reprofile_sites` (because a new receiver type arrives only through its spliced
    caller), its `splice_rev` increments and wakes `_splicers`. The caller drops the stale splice and calls the
    callee's own recording entry so the callee collects `reprofile_for` samples, finishes reprofiling, and wakes
    the caller back to re-splice with zero settled deopts.
    """

    src = """
class Left:
    def __init__(self, v):
        self.v = v


class Right:
    def __init__(self, v):
        self.pad = 0
        self.v = v


def step(obj, k):
    return obj.v + k


def run_many(objs, k):
    s = 0
    for o in objs:
        s += step(o, k)
    return s
"""
    ns: dict = {'__name__': 'paal_hir_storms_splice_reprofile'}
    exec(compile(src, '<hir-storms-splice-reprofile>', 'exec'), ns)  # noqa: S102
    left_cls = ns['Left']
    right_cls = ns['Right']
    step = ns['step']
    run_many = ns['run_many']

    lefts = [left_cls(i) for i in range(8)]
    rights = [right_cls(i) for i in range(8)]
    mixed = [left_cls(i) if i % 2 == 0 else right_cls(i) for i in range(10)]
    want_left = sum(range(8)) + 8 * 3
    want_right = sum(range(8)) + 8 * 3
    want_mixed = sum(range(10)) + 10 * 3

    with hir_session():
        # Warm `step` and `run_many` strictly on `Left` so `run_many` splices `step`.
        drive(step, [(lefts[0], 3), (lefts[1], 3)])
        drive(run_many, [(lefts, 3)])
        md_caller = dict(get_compiled_metadata(run_many) or {})
        assert md_caller.get('kind') == 'hir', md_caller
        assert step.__code__ in md_caller.get('callee_profiles', {}), md_caller

        # Now feed `Right` ONLY through `run_many` (never calling `step` directly from Python).
        for _ in range(40):
            for _ in range(12):
                assert run_many(rights, 3) == want_right
            assert wait_jit_idle()
            md_callee = dict(get_compiled_metadata(step) or {})
            md_caller = dict(get_compiled_metadata(run_many) or {})
            if (
                md_callee.get('kind') == 'hir' and
                not md_callee.get('reprofile_sites') and
                md_callee.get('reprofiles', 0) >= 1 and
                md_caller.get('kind') == 'hir' and
                not md_caller.get('held_back') and
                step.__code__ in md_caller.get('callee_profiles', {})
            ):
                break

        md_callee = dict(get_compiled_metadata(step) or {})
        md_caller = dict(get_compiled_metadata(run_many) or {})
        assert md_callee.get('kind') == 'hir' and not md_callee.get('reprofile_sites'), md_callee
        assert md_caller.get('kind') == 'hir' and not md_caller.get('held_back'), md_caller
        assert step.__code__ in md_caller.get('callee_profiles', {}), md_caller

        d_callee = get_code_state(step)['deopts']
        d_caller = get_code_state(run_many)['deopts']
        for _ in range(100):
            assert run_many(lefts, 3) == want_left
            assert run_many(rights, 3) == want_right
            assert run_many(mixed, 3) == want_mixed
        assert get_code_state(step)['deopts'] == d_callee
        assert get_code_state(run_many)['deopts'] == d_caller


def test_hoisted_load_field_and_int_binary_do_not_pollute_inline_attr_or_big_int_sites() -> None:
    """
    When `LICM` hoists a `LoadField` and a dependent `IntBinary` to a loop preheader, they inherit the loop
    header's `FOR_ITER` `FrameState`. `collect_leave_sites` must not classify that `FOR_ITER` offset as an
    `inline_attr_sites` or `int_binary_sites` target, so overflowing the hoisted `IntBinary` never causes
    `StormReviewer` to waste an identical `managed_dict={for_iter_off}` recompile.
    """

    import dis  # noqa: PLC0415

    src = """
class Box:
    def __init__(self, c, d):
        self.c = c
        self.d = d


def loop_hoisted_mul(box, n):
    t = 0
    for i in range(n):
        c = box.c + 0
        d = box.d + 0
        t = c * d + i
    return t
"""
    ns: dict = {'__name__': 'paal_hir_storms_hoisted_sites'}
    exec(compile(src, '<hir-storms-hoisted-sites>', 'exec'), ns)  # noqa: S102
    box_cls = ns['Box']
    fn = ns['loop_hoisted_mul']
    for_iter_offs = {ins.offset for ins in dis.get_instructions(fn.__code__) if ins.opname == 'FOR_ITER'}
    assert for_iter_offs

    small = box_cls(17, 23)
    big = box_cls((1 << 40) + 3, (1 << 40) + 5)
    want_small = 17 * 23 + 4
    want_big = ((1 << 40) + 3) * ((1 << 40) + 5) + 4

    with hir_session():
        drive(fn, [(small, 5)])
        md = dict(get_compiled_metadata(fn) or {})
        assert md.get('kind') == 'hir', md
        assert not (for_iter_offs & set(md.get('inline_attr_sites', ()))), md
        assert not (for_iter_offs & set(md.get('int_binary_sites', ()))), md

        # Overflowing the hoisted `c * d` at the preheader must never promote `FOR_ITER` into `managed_dict_sites`.
        for _ in range(100):
            assert fn(big, 5) == want_big
        assert wait_jit_idle()
        md_after = dict(get_compiled_metadata(fn) or {})
        assert not (for_iter_offs & set(md_after.get('managed_dict_sites', ()))), md_after
        assert fn(small, 5) == want_small
        assert fn(big, 5) == want_big
