"""
CPython's own tests as a differential test of the JIT (docs/61): each named test module runs in a process of its own,
three rounds over, once plainly and once with paal installed (specializing) - the rounds so that the later ones run on
compiled code. What is reported is what differs: a test that fails or errors only under the JIT, a different number of
tests run, a process that died.

    python -m paal.tools.soak                    the quick set: 24 modules, two or three minutes - for every change
    python -m paal.tools.soak --full             the full set: 111 modules, as thorough as it gets - for the last tree
                                                 of a block of work
    python -m paal.tools.soak test.test_json ... these modules, the quick way (or with --full, the thorough way)

    --jobs N              processes at a time (every core unless said)
    --threshold N         calls before a code object is compiled. 2 unless said: what runs twice, which is what a
                          later round can run compiled. --full: 1 - everything that runs, module and class bodies too,
                          most of it never run again
    --wait S              the longest a round waits for the compile queue to empty before the next (45; --full: 120)
    --rounds N            (3)
    --engine NAME         which engine to install (paal.engines): 'hir' (default), 'rote'
    --hookless            ... installed with no eval-frame hook (paal.hookless): with --engine hir
    --direct-entries      ... its compiled functions entered directly by compiled callers (docs/80): with --engine hir
    --compile-workers N   compile threads with a worker process each (docs/54): the queue empties that many times
                          sooner. Unless said, as many as there are spare cores per module, up to 4 - and none, which
                          is install()'s own one compile thread in process, when there are no spare cores (--full)
    --vault-dir PATH      ... enable the persistent LSM code vault rooted at PATH (run twice for cold + warm reload)

A round's tests run while earlier compiles land; between rounds the queue is given time to empty, so that the next
round runs what the last one made hot. Nothing is waited for after the last round but the compile in flight - however
long that takes (the largest functions take a while at the optimizing tier, longer than shutdown() waits). A module's
two runs go side by side, and it is reported as soon as both are done, with how long the run under the JIT took and
how much it compiled - what a setting buys is in those numbers.

In both runs `gc.collect()` is made to collect (`_collect_when_asked`): CPython's returns at once, having done
nothing, when another thread's collection is in progress - and under the JIT there is another thread. And in both
the tests' allocation-failure hook is put in once, before there is a second thread, and left in
(`paal.testing.keep_allocation_hook_in`): swapped in and out around a call, as the tests do it, it crashes whatever
thread is allocating at that instant.

A module's tests that fail plainly too - on being run three times in one process, usually - are not the JIT's and are
not reported. Tests that look at the interpreter itself (tracing, frame internals, reference counts of code objects) can
differ legitimately: CAVEATS.md lists what the JIT may be told apart by, and KNOWN below the tests that do - reported
as known, not counted.
"""
import concurrent.futures as cf
import gc
import importlib
import io
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import typing as ta
import unittest
import warnings

from ..testing import keep_allocation_hook_in


##


# the quick set: generators, coroutines, context managers, the containers, classes and descriptors, exceptions, the
# standard library's most-used glue - and the modules whose tests have found something before
DEFAULT_MODULES: tuple[str, ...] = (
    'test.test_generators',
    'test.test_genexps',
    'test.test_yield_from',
    'test.test_coroutines',
    'test.test_asyncgen',
    'test.test_contextlib',
    'test.test_itertools',
    'test.test_dict',
    'test.test_list',
    'test.test_set',
    'test.test_tuple',
    'test.test_class',
    'test.test_descr',
    'test.test_scope',
    'test.test_with',
    'test.test_exceptions',
    'test.test_functools',
    'test.test_collections',
    'test.test_dataclasses',
    'test.test_enum',
    'test.test_abc',
    'test.test_operator',
    'test.test_argparse',
    'test.test_json',
)

# (not test.test_dynamic: it swaps `builtins.len` for `lambda x: 4` while it runs, and the compiler - Python, in the
# same interpreter - calls `len`. Not something the JIT sets out to survive: CAVEATS.md.)
FULL_MODULES: tuple[str, ...] = (
    'test.test_dict',
    'test.test_list',
    'test.test_set',
    'test.test_tuple',
    'test.test_class',
    'test.test_scope',
    'test.test_with',
    'test.test_exceptions',
    'test.test_functools',
    'test.test_collections',
    'test.test_dataclasses',
    'test.test_enum',
    'test.test_abc',
    'test.test_descr',
    'test.test_unpack',
    'test.test_extcall',
    'test.test_keywordonlyarg',
    'test.test_grammar',
    'test.test_closures',
    'test.test_property',
    'test.test_super',
    'test.test_weakref',
    'test.test_json',
    'test.test_string',
    'test.test_operator',
    'test.test_bool',
    'test.test_compare',
    'test.test_contains',
    'test.test_int',
    'test.test_float',
    'test.test_str',
    'test.test_bytes',
    'test.test_slice',
    'test.test_types',
    'test.test_typing',
    'test.test_copy',
    'test.test_pickle',
    'test.test_heapq',
    'test.test_bisect',
    'test.test_deque',
    'test.test_defaultdict',
    'test.test_ordered_dict',
    'test.test_userdict',
    'test.test_queue',
    'test.test_sort',
    'test.test_iter',
    'test.test_enumerate',
    'test.test_range',
    'test.test_long',
    'test.test_math',
    'test.test_statistics',
    'test.test_decimal',
    'test.test_fractions',
    'test.test_random',
    'test.test_textwrap',
    'test.test_re',
    'test.test_fstring',
    'test.test_format',
    'test.test_unicode_identifiers',
    'test.test_raise',
    'test.test_baseexception',
    'test.test_exception_group',
    'test.test_except_star',
    'test.test_patma',
    'test.test_named_expressions',
    'test.test_positional_only_arg',
    'test.test_lambda',
    'test.test_global',
    'test.test_funcattrs',
    'test.test_decorators',
    'test.test_opcodes',
    'test.test_augassign',
    'test.test_binop',
    'test.test_unary',
    'test.test_pow',
    'test.test_listcomps',
    'test.test_dictcomps',
    'test.test_setcomps',
    'test.test_isinstance',
    'test.test_dictviews',
    'test.test_userlist',
    'test.test_userstring',
    'test.test_array',
    'test.test_struct',
    'test.test_base64',
    'test.test_difflib',
    'test.test_shlex',
    'test.test_csv',
    'test.test_configparser',
    'test.test_argparse',
    'test.test_html',
    'test.test_htmlparser',
    'test.test_urlparse',
    'test.test_ipaddress',
    'test.test_datetime',
    'test.test_calendar',
    'test.test_ast',
    'test.test_tokenize',
    'test.test_dis',
    'test.test_generators',
    'test.test_genexps',
    'test.test_yield_from',
    'test.test_generator_stop',
    'test.test_coroutines',
    'test.test_asyncgen',
    'test.test_contextlib',
    'test.test_contextlib_async',
    'test.test_itertools',
    'test.test_call',
    'test.test_signal',
    'test.test_lazy_import',

)

# tests that differ under the JIT for a reason that is the JIT's to have (CAVEATS.md): said, not counted
KNOWN: ta.Mapping[str, str] = frozendict({
    'test_slots (test.test_descr.ClassPropertiesAndMethods.test_slots)':
        'counts gc.get_objects() around a statement while the compile thread allocates',
    'test_callback_in_cycle_resurrection (test.test_weakref.ReferencesTestCase.test_callback_in_cycle_resurrection)':
        'collects a class its recording code has just noted: the note is its reference until the compile thread '
        'settles it',
    'test_clearing_weakrefs_in_gc (test.test_weakref.ReferencesTestCase.test_clearing_weakrefs_in_gc)':
        'collects a class its recording code has just noted: the note is its reference until the compile thread '
        'settles it',
    'test_original_class_is_gced (test.test_dataclasses.TestSlots.test_original_class_is_gced)':
        'expects a class it has just replaced to be collected: the same note (docs/72: a loop making such classes '
        'sees one survive a collection in a tenth of its rounds, on any tree, and never without the JIT)',
    'test_no_types_no_typing_import (test.test_dataclasses.TestMakeDataclass.test_no_types_no_typing_import)':
        'temporarily removes typing from sys.modules with CleanImport("typing") and asserts it stays absent while '
        'the background compile thread lazily imports paal.hir compiler modules that import typing',
    'test_free_after_iterating (test.test_iter.TestCase.test_free_after_iterating)':
        'collects a local SequenceClass subclass whose __del__ closes over its iterator: recording code in '
        'SequenceClass.__init__/__getitem__ notes the class until the compile thread settles it',
    'test_super_deep (test.test_call.TestRecursion.test_super_deep)':
        'recurses 90,000 deep: compiled code makes each call on the machine stack (CAVEATS.md, Depth)',
    'test_list_overwrite_local (test.test_list.ListTest.test_list_overwrite_local)':
        'asserts sys.getrefcount(x) == 1 inside a called Python function: CPython disables inline frame push when a '
        'PEP 523 eval-frame hook is installed, adding one extra reference on the caller stack before direct entry '
        '(passes under --hookless)',
    **{
        f'test_loop_quicken (test.test_dis.{cls}.test_loop_quicken)':
            'asserts CALL_PY_GENERAL in dis(loop_test, adaptive=True): at low JIT threshold under hooked mode PAAL '
            'compiles loop_test before CPython adaptive specialization quickens CALL'
        for cls in ('DisTests', 'DisWithFileTests')
    },
    **{
        f'{meth} (test.test_dis.{cls}.{meth})':
            'asserts RESUME_CHECK in dis(fn, adaptive=True): under --hookless, sys.monitoring instruments entry '
            'opcodes as INSTRUMENTED_RESUME'
        for cls in ('DisTests', 'DisWithFileTests')
        for meth in ('test_call_specialize', 'test_load_attr_specialize', 'test_super_instructions')
    },
    **{
        f'test_reentrancy (test.test_queue.{cls}.test_reentrancy)':
            'its __del__ and its loop each take the next number and put it, and it expects them out in order: a '
            'collection on the compile thread runs the __del__ beside the loop (CAVEATS.md; x/finalizerthread.py: '
            'any second thread that allocates does it, with no JIT)'
        for cls in ('CSimpleQueueTest', 'PySimpleQueueTest')
    },
})


def _known(test: str) -> str | None:
    # the KNOWN entry a failed test's id is - or a subtest's of it: its test's id, then its parameters in parentheses
    for key in KNOWN:
        if test == key or test.startswith(key + ' ('):
            return key
    return None


# a wait for the compile in flight at shutdown that is said, and the longest one waited through
SLOW_SHUTDOWN_S = 5.0
MAX_SHUTDOWN_S = 900.0


class Settings(ta.NamedTuple):
    threshold: int = 2
    wait_s: float = 45.0
    rounds: int = 3
    compile_workers: int = 0
    engine: str | None = None  # another engine (paal.engines) than the built-in one
    hookless: bool = False  # ... installed with no eval-frame hook (paal.hookless)
    direct_entries: bool | None = None  # ... compiled functions entered directly (None: engine default)
    reclaim_code: bool = False  # ... opt-in Stage 2/3 code memory reclamation & eviction
    max_code_bytes: int = 0  # ... opt-in Stage 3 code cache budget cap in bytes (0: unlimited)
    self_accel: bool = False  # ... opt-in live self-acceleration on scratch threads
    sync_debug: bool = False  # ... interactive single-threaded DebugConfig(sync=True) mode
    vault_dir: str = ''  # ... opt-in persistent LSM code vault directory (empty: disabled)


QUICK = Settings()
FULL = Settings(threshold=1, wait_s=120.0)


def spare_workers(modules: int, jobs: int) -> int:
    """The compile workers a module can have when `modules` run at once on `jobs` cores: none without spare cores."""

    per = jobs // max(1, min(modules, jobs))
    return min(4, per) if per >= 2 else 0


# the longest a gc.collect() waits for another thread's collection to end before it gives up on running its own
COLLECT_WAIT_S = 120.0


def _collect_when_asked() -> None:
    """
    (in the child) gc.collect() made to collect. CPython's returns at once, having done nothing, when a collection
    is in progress on another thread (gc_collect_main: "Don't start a garbage collection if one is already in
    progress") - and with paal installed there is another thread, the compile thread, whose allocations bring
    collections on, each as long as the heap is large. A test that collects and then looks for what was freed
    (support.gc_collect(), then a weak reference or a __del__'s flag) is then a test of that race: three collections
    asked for, none run, the cycle still there - test_list's test_free_after_iterating and test_descr's
    test_cycle_through_dict each failed about once in eight runs of their modules on a busy machine, in the rounds
    with compiles in flight (docs/66). The race is CPython's, with any second thread (CAVEATS.md); what is under
    test here is the JIT. So a call that started no collection of its own waits for the one in progress and asks
    again - in the plain run too.

    Which thread a collection ran on is what gc.callbacks tell: 'start' and 'stop' are called on it.
    """

    real = gc.collect
    collecting_tids: set[int] = set()
    waiting_tids: set[int] = set()
    started_tids: set[int] = set()

    def on_gc(phase: str, info: ta.Mapping[str, int]) -> None:
        tid = threading.get_ident()
        if phase == 'start':
            collecting_tids.add(tid)
            if tid in waiting_tids:
                started_tids.add(tid)
        else:
            collecting_tids.discard(tid)

    def collect(*args: ta.Any, **kwargs: ta.Any) -> int:
        tid = threading.get_ident()
        if tid in collecting_tids or on_gc not in gc.callbacks:
            # asked from inside this thread's own collection (a finalizer's): there is nothing to wait for; and a
            # test that emptied gc.callbacks has taken away the means to tell
            return real(*args, **kwargs)
        deadline = time.monotonic() + COLLECT_WAIT_S
        try:
            while True:
                started_tids.discard(tid)
                waiting_tids.add(tid)
                n = real(*args, **kwargs)
                if tid in started_tids or time.monotonic() > deadline or on_gc not in gc.callbacks:
                    return n
                time.sleep(0.0005)
        finally:
            waiting_tids.discard(tid)
            started_tids.discard(tid)

    gc.callbacks.append(on_gc)
    gc.collect = collect


def _run_rounds(module: str, jit: bool, settings: Settings = Settings()) -> dict[str, ta.Any]:
    # (in the child) the module's tests, `rounds` times; what failed in each
    began = time.monotonic()
    _collect_when_asked()
    keep_allocation_hook_in()  # (before install(): before there is a second thread)
    if jit:
        from ..api import install  # noqa: PLC0415
        from ..api import shutdown  # noqa: PLC0415
        from ..config import CodeReclaimConfig  # noqa: PLC0415
        from ..config import DebugConfig  # noqa: PLC0415
        from ..runtime import _RUNTIME  # noqa: PLC0415
        from ..testing import wait_jit_idle  # noqa: PLC0415

        reclaim_cfg: CodeReclaimConfig | None = None
        if settings.reclaim_code or settings.max_code_bytes > 0:
            max_b = settings.max_code_bytes
            reclaim_cfg = CodeReclaimConfig(
                enabled=True,
                max_code_bytes=max_b if max_b > 0 else None,
                high_watermark_bytes=(max_b * 3) // 4 if max_b > 0 else None,
                low_watermark_bytes=max_b // 2 if max_b > 0 else None,
                evict_idle_s=0.1 if max_b > 0 else None,
            )
        debug_cfg = DebugConfig(sync=True) if settings.sync_debug else None
        vault_cfg: ta.Any = None
        if settings.vault_dir:
            from ..hir.vault import VaultConfig  # noqa: PLC0415

            vault_cfg = VaultConfig(cache_dir=settings.vault_dir)

        install(
            threshold=settings.threshold,
            engine=settings.engine,
            compile_workers=settings.compile_workers,
            hookless=settings.hookless,
            direct_entries=settings.direct_entries,
            self_accel=settings.self_accel,
            reclaim=reclaim_cfg,
            debug=debug_cfg,
            vault=vault_cfg,
        )
        if settings.hookless:
            # With no hook the interpreter's frames are counted by sys.monitoring, and CPython instruments a code
            # object - which allocates - the first time it starts after that was switched on. The function that ends
            # an allocation-failure window is called inside the window: started for that first time there, it would
            # raise, and the failures would never end. So it is started once now. (A program's own functions first
            # called while allocation fails do raise MemoryError at their start in this mode: CAVEATS.md.)
            try:
                importlib.import_module('_testcapi').remove_mem_hooks()
            except ImportError:
                pass
    warnings.simplefilter('ignore')
    rounds: list[dict[str, ta.Any]] = []
    for n in range(settings.rounds):
        try:
            suite = unittest.defaultTestLoader.loadTestsFromName(module)
        except Exception as e:  # noqa: BLE001
            return {'load_error': repr(e)[:300]}
        result = unittest.TextTestRunner(stream=io.StringIO(), verbosity=0).run(suite)
        rounds.append({
            'run': result.testsRun,
            'failed': sorted(str(t) for t, _ in [*result.failures, *result.errors]),
            'detail': [tb[-700:] for _, tb in [*result.failures, *result.errors][:40]],
        })
        if jit and n < settings.rounds - 1:
            # (not after the last round: nothing would run what that wait let land)
            wait_jit_idle(timeout=settings.wait_s)
    out: dict[str, ta.Any] = {'rounds': rounds}
    if jit:
        out['compiles'] = _RUNTIME.compiles
        out['optimized'] = _RUNTIME.optimized_compiles
        if settings.vault_dir:
            eng = _RUNTIME._engine  # noqa: SLF001
            vst = getattr(eng, 'stats', None)
            if vst is not None:
                out['vault_hits'] = getattr(vst, 'hits', 0)
                out['vault_saves'] = getattr(vst, 'saved', 0)
        started = time.monotonic()
        try:
            shutdown()
        except RuntimeError:
            # The compile in flight outlasted shutdown()'s wait, which says nothing of the tests. Its thread has been
            # told to stop, and does when that compile is done: wait for that - a thread that never stops is a
            # finding, and still one - and shut down again, which now has nothing to wait for.
            deadline = started + MAX_SHUTDOWN_S
            for t in threading.enumerate():
                if t.name.startswith('paal-jit'):
                    t.join(timeout=max(0.0, deadline - time.monotonic()))
                    if t.is_alive():
                        raise
            shutdown()
        if (waited := time.monotonic() - started) >= SLOW_SHUTDOWN_S:
            out['shutdown_s'] = round(waited)
    out['seconds'] = round(time.monotonic() - began)
    return out


_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))


def _child(module: str, mode: str, timeout_s: float, settings: Settings = Settings()) -> dict[str, ta.Any]:
    # In a directory of its own: tests write where they are run (test_argparse makes and removes a package there),
    # and a module's two runs go at the same time.
    env = dict(os.environ)
    env['PYTHONPATH'] = _ROOT + (os.pathsep + env['PYTHONPATH'] if env.get('PYTHONPATH') else '')
    with tempfile.TemporaryDirectory(prefix='paal-soak-') as cwd:
        try:
            proc = subprocess.run(
                [sys.executable, '-X', 'faulthandler', '-m', __spec__.name,  # noqa
                 '--child', module, mode, json.dumps(settings)],
                stdin=subprocess.DEVNULL,
                capture_output=True,
                text=True,
                timeout=timeout_s,
                check=False,
                cwd=cwd,
                env=env,
            )
        except subprocess.TimeoutExpired:
            return {'died': f'no result after {timeout_s:.0f} s'}
    lines = proc.stdout.strip().splitlines()
    try:
        return ta.cast('dict[str, ta.Any]', json.loads(lines[-1]))
    except (IndexError, ValueError):
        # (both ends of what it said: a fault handler's report begins with the frame that faulted and ends, a hundred
        # frames of unittest later, with the extension modules loaded)
        err = proc.stderr
        return {
            'died': f'exit status {proc.returncode}',
            'stderr': err if len(err) <= 5000 else err[:3000] + '\n   [...]\n' + err[-2000:],
        }


class Compared(ta.NamedTuple):
    differs: bool
    known: int  # tests that differ as KNOWN says they do
    lines: list[str]


def _compare(module: str, plain: dict[str, ta.Any], jit: dict[str, ta.Any]) -> Compared:
    # whether the two runs of a module differ, and the lines that say how
    if 'rounds' not in plain or 'rounds' not in jit:
        why_plain = plain.get('died') or plain.get('load_error') or 'ran'
        why_jit = jit.get('died') or jit.get('load_error') or 'ran'
        same = 'rounds' not in plain and 'rounds' not in jit
        lines = [f'{module}: plain: {why_plain}; under the JIT: {why_jit}' + ('' if same else '  <-- DIFFERS')]
        if not same:
            lines.append('    | ' + str(jit.get('stderr', '')).replace('\n', '\n    | '))
        return Compared(not same, 0, lines)
    notes: list[str] = []
    known: set[str] = set()
    for i, (rp, rj) in enumerate(zip(plain['rounds'], jit['rounds'])):
        only = sorted(set(rj['failed']) - set(rp['failed']))
        known.update(k for t in only if (k := _known(t)) is not None)
        only = [t for t in only if _known(t) is None]
        if only:
            notes.append(f'    round {i + 1}: only under the JIT: {only[:6]}')
            notes.extend('      | ' + d.replace('\n', '\n      | ')[-600:] for d in rj['detail'][:2])
        if rp['run'] != rj['run']:
            notes.append(f'    round {i + 1}: {rj["run"]} tests ran under the JIT, {rp["run"]} plainly')
    vinfo = (
        f', vault {jit["vault_hits"]}h/{jit["vault_saves"]}s'
        if 'vault_hits' in jit else ''
    )
    head = (
        f'{module}: {jit["rounds"][-1]["run"]} tests x{len(jit["rounds"])}, {jit.get("compiles")} compiles '
        f'({jit.get("optimized")} optimizing){vinfo}, {jit.get("seconds")} s: ' +
        ('DIFFERS' if notes else 'the same as plain')
    )
    if 'shutdown_s' in jit:
        head += f' (shutdown waited {jit["shutdown_s"]} s for the compile in flight)'
    differs = bool(notes)
    notes.extend(f'    known: {t.split(" ")[0]}: {KNOWN[t]}' for t in sorted(known))
    return Compared(differs, len(known), [head, *notes])


def soak(
        modules: ta.Sequence[str],
        *,
        jobs: int | None = None,
        timeout_s: float = 1800.0,
        settings: Settings = QUICK,
) -> int:
    """Run `modules` both ways, `jobs` processes at a time; print each as it finishes; the number that differ."""

    began = time.monotonic()
    differing = known = 0
    results: dict[str, dict[str, dict[str, ta.Any]]] = {m: {} for m in modules}
    with cf.ThreadPoolExecutor(max_workers=jobs or os.cpu_count() or 8) as pool:
        # (pair each module's JIT and plain runs so completed modules stream live rather than buffering all plain runs
        # behind the entire JIT queue; plain runs are much shorter so slots immediately move on to the next JIT run)
        futures = {
            pool.submit(_child, m, mode, timeout_s, settings): (m, mode)
            for m in modules for mode in ('jit', 'plain')
        }
        for done in cf.as_completed(futures):
            m, mode = futures[done]
            results[m][mode] = done.result()
            if len(results[m]) == 2:
                res = _compare(m, results[m]['plain'], results[m]['jit'])
                differing += res.differs
                known += res.known
                print('\n'.join(res.lines), flush=True)
    minutes = (time.monotonic() - began) / 60
    how = f'threshold {settings.threshold}, {settings.rounds} rounds, waits of up to {settings.wait_s:.0f} s'
    if settings.compile_workers:
        how += f', {settings.compile_workers} compile workers'
    if settings.engine is not None:
        how += f', the {settings.engine} engine' + (' with no hook' if settings.hookless else '')
        how += ', direct entries' if settings.direct_entries else ''
    if settings.reclaim_code or settings.max_code_bytes > 0:
        how += f', reclaim(max={settings.max_code_bytes})'
    if settings.self_accel:
        how += ', self-accel'
    if settings.sync_debug:
        how += ', sync'
    if settings.vault_dir:
        how += ', vault'
    print(
        f'{len(modules)} modules, {differing} differing' + (f' ({known} known)' if known else '') +
        f', {minutes:.1f} min ({how})',
        flush=True)
    return differing


def _main(argv: list[str]) -> None:
    if argv[:1] == ['--child']:
        print(json.dumps(_run_rounds(argv[1], argv[2] == 'jit', Settings(*json.loads(argv[3])))), flush=True)
        return
    jobs = os.cpu_count() or 8
    full = False
    opts: dict[str, ta.Any] = {}
    modules: list[str] = []
    it = iter(argv)
    for a in it:
        if a == '--jobs':
            jobs = int(next(it))
        elif a == '--full':
            full = True
        elif a == '--threshold':
            opts['threshold'] = int(next(it))
        elif a == '--wait':
            opts['wait_s'] = float(next(it))
        elif a == '--rounds':
            opts['rounds'] = int(next(it))
        elif a == '--compile-workers':
            opts['compile_workers'] = int(next(it))
        elif a == '--engine':
            opts['engine'] = next(it)
        elif a == '--hookless':
            opts['hookless'] = True
        elif a == '--direct-entries':
            opts['direct_entries'] = True
        elif a == '--reclaim':
            opts['reclaim_code'] = True
        elif a == '--max-code-bytes':
            opts['reclaim_code'] = True
            opts['max_code_bytes'] = int(next(it))
        elif a == '--self-accel':
            opts['self_accel'] = True
        elif a == '--sync':
            opts['sync_debug'] = True
        elif a == '--vault-dir':
            opts['vault_dir'] = os.path.abspath(next(it))
        elif a.startswith('-'):
            raise SystemExit(__doc__)
        else:
            modules.append(a)
    todo = modules or (FULL_MODULES if full else DEFAULT_MODULES)
    opts.setdefault('compile_workers', spare_workers(len(todo), jobs))
    settings = (FULL if full else QUICK)._replace(**opts)
    raise SystemExit(1 if soak(todo, jobs=jobs, settings=settings) else 0)


if __name__ == '__main__':
    _main(sys.argv[1:])
