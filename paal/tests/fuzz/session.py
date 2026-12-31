"""
Long-lived shared-process Session Fuzzing with polluter scripts.

Runs interleaved target scripts and aggressive polluter scripts inside a SINGLE persistent JIT worker process to
stress JIT state persistence, code-arena fragmentation & reclamation/eviction, watcher/DepSet tables, noted_types,
PaalVirtPool, LSM Vault packfiles, and cross-case memory layout.

Each target script is verified differentially against an untainted `ceval` worker. When a state-dependent bug
reproduces inside the polluted session (even if the target passes standalone), the full ordered session transcript
and a standalone `repro_session.py` replay script are saved to disk.
"""
import dataclasses as dc
import json
import os
import os.path
import random
import tempfile
import threading
import time
import typing as ta

from .asttransforms import AST_TRANSFORM_NAMES
from .asttransforms import apply_ast_transform
from .corpus import CoverageTracker
from .corpus import FindingStore
from .corpus import make_finding_from_result
from .models import CEVAL_MODE
from .models import EngineMode
from .models import FuzzCase
from .models import resolve_mode
from .sourcegen import DEFAULT_REGISTRY
from .sourcegen import ProfileRegistry
from .sourcegen import generate_source_case
from .workers import WorkerHandle
from .workers import run_standalone


##


POLLUTER_NAMES: tuple[str, ...] = (
    'code_arena_flood',
    'watcher_storm',
    'noted_types_churn',
    'virtpool_freelist_churn',
    'monitoring_gc_polluter',
    'polymorphic_pic_polluter',
    'protocol_getattr_polluter',
    'xclose_coro_func_churn',
    'fork_quiesce_polluter',
    'gc_unboxed_packed_churn',
    'profitability_retire_splice_polluter',
    'object_lock_and_wide_int_churn',
    'raw_intlist_zip_boxelision_churn',
)


def generate_polluter_case(seed: int, kind: str | None = None) -> FuzzCase:
    """Build a deterministic, fast, terminating polluter case designed to perturb persistent JIT state."""

    rng = random.Random(seed)
    chosen = kind if kind is not None else rng.choice(POLLUTER_NAMES)
    tag = abs(seed) % 100000

    if chosen == 'code_arena_flood':
        n_closures = rng.randint(12, 24)
        src = f"""
def _make_ephemeral(k):
    def _fn(x):
        return (x * 3 + k) ^ (k << 1)
    return _fn

def flood_step(step):
    acc = 0
    for k in range({n_closures}):
        f = _make_ephemeral(k + step)
        for j in range(6):
            acc += f(j)
    return acc

TARGETS = ('flood_step',)
TYPICAL_STEPS = 3
ADVERSARIAL_STEPS = 1
MUTATE_PHASES = 0

def run_typical(step):
    return flood_step(step)

def run_adversarial(step):
    return flood_step(step + 100)
"""
    elif chosen == 'watcher_storm':
        src = f"""
import abc

_WS_G0 = 10
_WS_G1 = 20

class _WsAbc(abc.ABC):
    pass

class _WsBase:
    v = 1
    def get(self):
        return self.v + _WS_G0

class _WsSub(_WsBase):
    pass

_WS_OBJ = _WsSub()

def _ws_helper_a(x):
    return x + _WS_G1

def _ws_helper_b(x):
    return x * 2 + _WS_G0

def ws_drive(step):
    return _WS_OBJ.get() + _ws_helper_a(step) + (1 if isinstance(_WS_OBJ, _WsAbc) else 0)

TARGETS = ('ws_drive', '_ws_helper_a', '_WsBase')
TYPICAL_STEPS = 3
ADVERSARIAL_STEPS = 2
MUTATE_PHASES = 2

def run_typical(step):
    return ws_drive(step)

def run_adversarial(step):
    return ws_drive(step + 7)

def mutate_state(phase):
    global _WS_G0, _WS_G1
    _WS_G0 = 100 + phase * 7
    _WS_G1 = 200 + phase * 11
    _WsBase.v = 5 + phase
    if phase == 0:
        _WsAbc.register(_WsSub)
    else:
        _ws_helper_a.__code__ = _ws_helper_b.__code__
"""
    elif chosen == 'noted_types_churn':
        n_cls = rng.randint(6, 12)
        src = f"""
import gc

def _read_x(obj):
    return obj.x + 1

def churn_types(step):
    total = 0
    for i in range({n_cls}):
        cls = type(f'_NtDyn_{tag}_{{step}}_{{i}}', (), {{'x': i + step}})
        inst = cls()
        total += _read_x(inst)
        del inst, cls
    if step == 1:
        gc.collect(0)
    return total

TARGETS = ('_read_x', 'churn_types')
TYPICAL_STEPS = 3
ADVERSARIAL_STEPS = 1
MUTATE_PHASES = 0

def run_typical(step):
    return churn_types(step)

def run_adversarial(step):
    return churn_types(step + 5)
"""
    elif chosen == 'virtpool_freelist_churn':
        src = """
def _kw_sink(a, *args, **kwargs):
    return a + len(args) + len(kwargs)

def _float_int_churn(n):
    acc = 0.0
    t = 0
    for i in range(n):
        f = (i + 0.5) * 1.25 - 0.125
        acc += f
        t += _kw_sink(i, i + 1, k=i)
    return (int(acc), t)

TARGETS = ('_kw_sink', '_float_int_churn')
TYPICAL_STEPS = 3
ADVERSARIAL_STEPS = 2
MUTATE_PHASES = 0

def run_typical(step):
    return _float_int_churn(8 + step)

def run_adversarial(step):
    return _float_int_churn(2)
"""
    elif chosen == 'monitoring_gc_polluter':
        src = """
import gc
import sys
import threading

_MON_POLL_LOCK = threading.Lock()

def _work(n):
    s = 0
    for i in range(n):
        s += (i * i) & 0xFFFF
    return s

def mon_gc_step(step):
    mon = sys.monitoring
    tid = 3
    if step == 1:
        if _MON_POLL_LOCK.acquire(blocking=False):
            owned = False
            try:
                try:
                    mon.use_tool_id(tid, 'paal-session-polluter')
                    owned = True
                    mon.set_events(tid, mon.events.PY_START)
                except ValueError:
                    pass
                out = _work(12 + step)
            finally:
                if owned:
                    try:
                        mon.set_events(tid, 0)
                        mon.free_tool_id(tid)
                    except ValueError:
                        pass
                _MON_POLL_LOCK.release()
        else:
            out = _work(12 + step)
    else:
        out = _work(12 + step)
    if step == 2:
        gc.collect(0)
    return out

TARGETS = ('_work', 'mon_gc_step')
TYPICAL_STEPS = 3
ADVERSARIAL_STEPS = 1
MUTATE_PHASES = 0

def run_typical(step):
    return mon_gc_step(step)

def run_adversarial(step):
    return mon_gc_step(0)
"""
    elif chosen == 'protocol_getattr_polluter':
        src = f"""
import abc

class _PgAbc_{tag}(abc.ABC):
    pass

class _PgPlainDict_{tag}(dict):
    pass

class _PgMissMixin_{tag}:
    def __missing__(self, k):
        return f'miss:{{k}}'

class _PgMissDict_{tag}(dict, _PgMissMixin_{tag}):
    pass

class _PgProxy_{tag}:
    def __getattribute__(self, name):
        if name == 'ok':
            return 11
        raise AttributeError(name)
    def __getattr__(self, name):
        return len(name) + 3

_PG_D1 = _PgPlainDict_{tag}(a=1)
_PG_D2 = _PgMissDict_{tag}(a=2)
_PG_P = _PgProxy_{tag}()

def pg_step(step):
    tot = _PG_D1['a'] + _PG_D2['a'] + len(_PG_D2['nope']) + _PG_P.ok + _PG_P.missing
    tot += 1 if issubclass(_PgPlainDict_{tag}, (_PgAbc_{tag}, dict, list)) else 0
    return tot + step

TARGETS = ('pg_step',)
TYPICAL_STEPS = 3
ADVERSARIAL_STEPS = 2
MUTATE_PHASES = 1

def run_typical(step):
    return pg_step(step)

def run_adversarial(step):
    return pg_step(step + 5)

def mutate_state(phase):
    _PgProxy_{tag}.__getattr__ = lambda self, name: len(name) + 10 + phase
    _PgAbc_{tag}.register(_PgPlainDict_{tag})
"""
    elif chosen == 'xclose_coro_func_churn':
        src = """
import contextvars
import gc

_XC_VAR = contextvars.ContextVar('_xc_poll_var', default=0)

class _XcDict(dict):
    pass

class _XcStr(str):
    pass

async def _xc_coro(x):
    return x + 1

def _xc_gen(x):
    yield x
    yield x + 1

def xclose_step(step):
    acc = 0
    for i in range(16):
        c = _xc_coro(i + step)
        try:
            c.send(None)
        except StopIteration as e:
            acc += e.value
        g = _xc_gen(i)
        acc += next(g)
        d = _XcDict(k=_XcStr('v'))
        z = zip((1, 2), (3, 4))
        tok = _XC_VAR.set(i)
        _XC_VAR.reset(tok)
        fn = lambda y, k=i: y + k
        pair = [d, d, (fn, fn), z, g]
        acc += len(pair)
        del pair, d, z, tok, fn, g, c
    if step == 1:
        gc.collect(0)
    return acc

TARGETS = ('xclose_step', '_xc_coro', '_xc_gen')
TYPICAL_STEPS = 3
ADVERSARIAL_STEPS = 1
MUTATE_PHASES = 0

def run_typical(step):
    return xclose_step(step)

def run_adversarial(step):
    return xclose_step(step + 4)
"""
    elif chosen == 'fork_quiesce_polluter':
        src = f"""
import os
import sys
import threading

def _fk_work(n):
    acc = 0
    for i in range(n):
        acc += (i * 3 + 1) ^ (i >> 1)
    return acc

def _can_safe_fork():
    if not hasattr(os, 'fork') or sys.platform == 'win32':
        return False
    if threading.current_thread() is not threading.main_thread() or len(threading.enumerate()) != 1:
        return False
    try:
        import paal._rt as _rt
        bi = _rt.get_build_info()
        if bi.get('asan') or bi.get('tsan'):
            return False
        if not _rt.is_installed() and len(sys._current_frames()) > 1:
            return False
    except Exception:
        if len(sys._current_frames()) > 1:
            return False
    return True

def fork_quiesce_step(step):
    parent_v = _fk_work(12 + step)
    if step == 1 and _can_safe_fork():
        r_fd, w_fd = os.pipe()
        pid = os.fork()
        if pid == 0:
            os.close(r_fd)
            try:
                child_v = _fk_work(12 + step)
                os.write(w_fd, str(child_v).encode('ascii'))
            finally:
                os.close(w_fd)
                os._exit(0)
        os.close(w_fd)
        chunks = []
        while True:
            b = os.read(r_fd, 64)
            if not b:
                break
            chunks.append(b)
        os.close(r_fd)
        _, status = os.waitpid(pid, 0)
        if not (os.WIFEXITED(status) and os.WEXITSTATUS(status) == 0):
            raise RuntimeError(f'fork_quiesce_child_failed:{{status}}')
        child_v = int(b''.join(chunks).decode('ascii'))
    else:
        child_v = _fk_work(12 + step)
    return (parent_v, child_v)

TARGETS = ('_fk_work', 'fork_quiesce_step')
TYPICAL_STEPS = 3
ADVERSARIAL_STEPS = 1
MUTATE_PHASES = 0

def run_typical(step):
    return fork_quiesce_step(step)

def run_adversarial(step):
    return fork_quiesce_step(step + 3)
"""
    elif chosen == 'gc_unboxed_packed_churn':
        src = f"""
import gc
from paal.utils import dataclasses as pdc

try:
    import paal.gc as _pgc
except Exception:
    _pgc = None

@pdc.dataclass(slots=True)
@pdc.class_options(unboxed=True)
class _GpNode_{tag}:
    x: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')
    nxt: object = None

@pdc.dataclass(slots=True)
@pdc.class_options(unboxed=True, packed=True)
class _GpRow_{tag}:
    a: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')
    b: int = pdc.field(default=0) | pdc.field_options(unboxed='i32')
    ref: object = None

def gc_unboxed_step(step):
    nodes = [_GpNode_{tag}(i + step, None) for i in range(8)]
    for i in range(len(nodes)):
        nodes[i].nxt = nodes[(i + 1) % len(nodes)]
    pk = pdc.Packed(_GpRow_{tag})
    for i in range(10):
        pk.append(_GpRow_{tag}(i, i + step, nodes[i % len(nodes)]))
    tot = sum(pk[i].a + pk[i].b + pk[i].ref.x for i in range(len(pk)))
    del pk, nodes
    if step == 1:
        if _pgc is not None:
            _pgc.collect()
        else:
            gc.collect()
    return tot

TARGETS = ('gc_unboxed_step',)
TYPICAL_STEPS = 3
ADVERSARIAL_STEPS = 1
MUTATE_PHASES = 0

def run_typical(step):
    return gc_unboxed_step(step)

def run_adversarial(step):
    return gc_unboxed_step(step + 5)
"""
    elif chosen == 'profitability_retire_splice_polluter':
        src = f"""
import gc

def _pr_tiny_{tag}(x):
    return (x * 3 + 7) ^ (x >> 1)

def _pr_glue_wrap_{tag}(a, b):
    # Loop-free glue wrapper that calls a tiny helper and builtins (profitability gate candidate).
    return repr(_pr_tiny_{tag}(a)) + ':' + str(b)

def _pr_hot_caller_{tag}(n):
    acc = 0
    for i in range(n):
        acc += _pr_tiny_{tag}(i)
    return acc

def prof_retire_step(step):
    g = _pr_glue_wrap_{tag}(step, step + 1)
    h = _pr_hot_caller_{tag}(16 + step)
    if step == 1:
        gc.collect(0)
    return (len(g), h)

TARGETS = ('_pr_tiny_{tag}', '_pr_glue_wrap_{tag}', '_pr_hot_caller_{tag}', 'prof_retire_step')
TYPICAL_STEPS = 4
ADVERSARIAL_STEPS = 2
MUTATE_PHASES = 0

def run_typical(step):
    return prof_retire_step(step)

def run_adversarial(step):
    return prof_retire_step(step + 5)
"""
    elif chosen == 'object_lock_and_wide_int_churn':
        src = f"""
import gc

class _OlWideBox_{tag}:
    def __init__(self, a, b):
        self.a = a
        self.b = b
        self.acc = 0

def _ol_wide_step_{tag}(box, other, s, step):
    tot = box.acc
    for idx, ch in enumerate(s):
        k = (box.a * box.b + ord(ch) + idx + step) & 0x3FFFFFFFFF
        tot = (tot + k) & 0x3FFFFFFFFF
        box.acc = tot
        other.a = box.a
    q, r = divmod(tot + 7, 19)
    return (tot, q, r)

def ol_wide_churn_step(step):
    b1 = _OlWideBox_{tag}((1 << 32) + step + 3, (1 << 30) + 5)
    b2 = _OlWideBox_{tag}(11, 13)
    r1 = _ol_wide_step_{tag}(b1, b2, 'ab\\xe9\\u2603\\U0001f680', step)
    r2 = _ol_wide_step_{tag}(b1, b1, 'xyz', step)
    vars(b1)['extra'] = step
    r3 = _ol_wide_step_{tag}(b1, b2, 'pq', step)
    if step == 1:
        gc.collect(0)
    return (r1, r2, r3)

TARGETS = ('_ol_wide_step_{tag}', 'ol_wide_churn_step')
TYPICAL_STEPS = 4
ADVERSARIAL_STEPS = 2
MUTATE_PHASES = 0

def run_typical(step):
    return ol_wide_churn_step(step)

def run_adversarial(step):
    return ol_wide_churn_step(step + 3)
"""
    elif chosen == 'raw_intlist_zip_boxelision_churn':
        src = f"""
import gc

_ILZ_TBL_{tag} = tuple(((i * 0x9E3779B1) ^ {tag + 17}) & 0xFFFFFFFF for i in range(64))

def _ilz_kernel_{tag}(n, trigger_exc):
    total = 0
    for outer in range(3):
        w = [outer, outer + 1]
        for i in range(2, n):
            w.append((w[i - 1] + w[i - 2] + _ILZ_TBL_{tag}[i & 63]) & 0xFFFFFFFF)
        w[0] = (w[-1] ^ len(w)) & 0xFFFFFFFF
        total = (total + w[0] + w[-1]) & 0xFFFFFFFF
    xs = [1, 2, 3, 4, 5, 6]
    ys = (10, 20, 30, 40)
    zacc = 0
    for idx, (a, b) in enumerate(zip(xs, ys)):
        try:
            if trigger_exc and idx == 2:
                _ = 1 // 0
            zacc = (zacc + a * 3 + b) & 0xFFFFFFFF
        except ZeroDivisionError:
            zacc = (zacc + a + b) & 0xFFFFFFFF
    return (total, zacc)

def ilz_churn_step(step):
    r1 = _ilz_kernel_{tag}(72 + (step % 5), step >= 3)
    if step == 1:
        gc.collect(0)
    return r1

TARGETS = ('_ilz_kernel_{tag}', 'ilz_churn_step')
TYPICAL_STEPS = 4
ADVERSARIAL_STEPS = 2
MUTATE_PHASES = 1

def run_typical(step):
    return ilz_churn_step(step)

def run_adversarial(step):
    return ilz_churn_step(step + 3)

def mutate_state(phase):
    global _ILZ_TBL_{tag}
    _ILZ_TBL_{tag} = tuple(((i * 0x9E3779B1) ^ ({tag + 31} + phase)) & 0xFFFFFFFF for i in range(64))
"""
    else:
        # polymorphic_pic_polluter
        src = """
class _P0:
    __slots__ = ('a',)
    def __init__(self, a): self.a = a
class _P1:
    def __init__(self, a): self.a = a
class _P2:
    a = 13
class _P3:
    @property
    def a(self): return 17
class _P4:
    def __getattr__(self, n):
        if n == 'a': return 23
        raise AttributeError(n)
class _P5:
    __slots__ = ('a', 'b')
    def __init__(self, a):
        self.a = a
        self.b = a + 1

_POOL = (_P0(3), _P1(5), _P2(), _P3(), _P4(), _P5(7))

def _read_a(o):
    return o.a

def poly_step(step):
    total = 0
    for i in range(len(_POOL)):
        total += _read_a(_POOL[(i + step) % len(_POOL)])
    return total

TARGETS = ('_read_a', 'poly_step')
TYPICAL_STEPS = 4
ADVERSARIAL_STEPS = 2
MUTATE_PHASES = 0

def run_typical(step):
    return poly_step(step)

def run_adversarial(step):
    return poly_step(step + 3)
"""

    return FuzzCase(
        case_id=f'pollute_{chosen}_{seed}',
        seed=seed,
        kind='source',
        profile=f'polluter:{chosen}',
        origin=f'polluter:{chosen}',
        source=src.lstrip('\n'),
    )


def render_session_repro_script(
        transcript: ta.Sequence[FuzzCase],
        mode_name: str,
        *,
        summary: str = '',
        mode: EngineMode | None = None,
) -> str:
    """Render a standalone Python script that replays an entire polluted session in one process."""

    cases_json = json.dumps([c.to_dict() for c in transcript], indent=2)
    if mode is not None:
        mode_json = json.dumps(mode.to_dict(), indent=2)
        mode_import = 'from paal.tests.fuzz.models import EngineMode'
        mode_const = f'MODE_DATA = json.loads({mode_json!r})'
        mode_init = 'mode = EngineMode.from_dict(MODE_DATA)'
    else:
        mode_import = 'from paal.tests.fuzz.models import resolve_mode'
        mode_const = f'MODE_NAME = {mode_name!r}'
        mode_init = 'mode = resolve_mode(MODE_NAME)'
    return f'''"""
Auto-generated paal SESSION fuzz reproducer.
Mode: {mode_name}
Transcript length: {len(transcript)} cases (polluters + targets in order)
Summary: {summary}
Run with: ./python <this_file>
"""
import json
import shutil
import tempfile

from paal.tests.fuzz.models import CEVAL_MODE
{mode_import}
from paal.tests.fuzz.models import FuzzCase
from paal.tests.fuzz.oracle import execute_case
from paal.tests.fuzz.taps import EngineTap

TRANSCRIPT = [FuzzCase.from_dict(d) for d in json.loads({cases_json!r})]
{mode_const}


def main() -> int:
    {mode_init}
    ceval_tap = EngineTap(CEVAL_MODE)
    refs = []
    for c in TRANSCRIPT:
        r = execute_case(c, ceval_tap)
        refs.append(r.phases if r.ok else None)

    vdir = tempfile.mkdtemp(prefix='paal_session_repro_') if mode.vault else None
    tap = EngineTap(mode, vault_dir=vdir)
    tap.install()
    try:
        for idx, (c, want) in enumerate(zip(TRANSCRIPT, refs)):
            got = execute_case(c, tap, expected=want)
            if not got.ok:
                print(f'REPRODUCED at session step {{idx}} ({{c.case_id}}): [{{got.failure_kind}}]')
                print(got.failure_detail)
                return 1
    finally:
        tap.shutdown()
        if vdir is not None:
            shutil.rmtree(vdir, ignore_errors=True)
    print('DID NOT REPRODUCE (entire session matched ceval)')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
'''


@dc.dataclass(frozen=True, slots=True)
class SessionConfig:
    out_dir: str
    modes: tuple[str, ...] = ('hir', 'hir-reclaim')
    profiles: tuple[str, ...] = ()
    jobs: int = 2
    sessions: int | None = None
    max_seconds: float | None = None
    steps_per_session: int = 24
    polluter_rate: float = 0.35
    ast_transform_rate: float = 0.40
    seed: int = 0
    case_timeout_s: float = 60.0
    refcount_calls: int = 4
    threads: bool = False
    forcing: bool = False
    status_interval_s: float = 5.0


@dc.dataclass(slots=True)
class SessionStats:
    sessions_completed: int = 0
    steps_executed: int = 0
    polluters_executed: int = 0
    targets_executed: int = 0
    unique_findings: int = 0
    state_dependent_findings: int = 0
    started_monotonic: float = 0.0


class SessionFuzzer:
    """
    Executes long-lived shared-process sessions combining polluter scripts and target scripts
    against persistent JIT state (watchers, code-arena reclamation, noted_types, self_accel, vault, paal.gc).
    """

    def __init__(
            self,
            config: SessionConfig,
            *,
            registry: ProfileRegistry = DEFAULT_REGISTRY,
            quiet: bool = False,
    ) -> None:
        super().__init__()

        self._cfg = config
        self._registry = registry
        self._quiet = quiet
        os.makedirs(config.out_dir, exist_ok=True)
        self._store = FindingStore(config.out_dir)
        self._coverage = CoverageTracker()
        self._stats = SessionStats()
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._next_session = 0
        self._last_status = 0.0
        self._modes = tuple(
            resolve_mode(m, forcing=config.forcing, threads=config.threads)
            for m in config.modes
            if m != 'ceval'
        )

    @property
    def stats(self) -> SessionStats:
        return self._stats

    @property
    def store(self) -> FindingStore:
        return self._store

    def _should_stop(self) -> bool:
        if self._stop.is_set():
            return True
        if self._cfg.max_seconds is not None:
            if (time.monotonic() - self._stats.started_monotonic) >= self._cfg.max_seconds:
                return True
        return False

    def _next_session_id(self) -> int | None:
        with self._lock:
            if self._should_stop():
                return None
            if self._cfg.sessions is not None and self._next_session >= self._cfg.sessions:
                return None
            sid = self._next_session
            self._next_session += 1
            return sid

    def _emit_status(self, *, force: bool = False) -> None:
        now = time.monotonic()
        with self._lock:
            if not force and (now - self._last_status) < self._cfg.status_interval_s:
                return
            self._last_status = now
            elapsed = max(0.001, now - self._stats.started_monotonic) if self._stats.started_monotonic else 0.0
            cov = self._coverage.summary_dict()
            snap: dict[str, ta.Any] = {
                'elapsed_s': round(elapsed, 2),
                'sessions_completed': self._stats.sessions_completed,
                'steps_executed': self._stats.steps_executed,
                'polluters_executed': self._stats.polluters_executed,
                'targets_executed': self._stats.targets_executed,
                'unique_findings': self._stats.unique_findings,
                'state_dependent_findings': self._stats.state_dependent_findings,
                'coverage': cov,
            }
        try:
            tmp = os.path.join(self._cfg.out_dir, 'session_stats.json.tmp')
            dst = os.path.join(self._cfg.out_dir, 'session_stats.json')
            with open(tmp, 'w') as f:
                json.dump(snap, f, indent=2)
            os.replace(tmp, dst)
        except OSError:
            pass
        if not self._quiet:
            print(
                f'[session {elapsed:6.1f}s] sessions={snap["sessions_completed"]} '
                f'steps={snap["steps_executed"]} (polluters={snap["polluters_executed"]} '
                f'targets={snap["targets_executed"]}) findings={snap["unique_findings"]}u '
                f'(state_dep={snap["state_dependent_findings"]}) | '
                f'ops={cov["hir_ops"]} deopts={cov["total_deopts"]} instab={cov["max_instability"]:.1f}',
                flush=True,
            )

    def _run_one_session(self, slot_idx: int, sid: int, tmp_root: str) -> None:
        rng = random.Random(self._cfg.seed * 100003 + sid * 7919 + slot_idx * 131)
        sess_dir = os.path.join(tmp_root, f'sess_{slot_idx}_{sid}')
        os.makedirs(sess_dir, exist_ok=True)
        vault_dir = os.path.join(sess_dir, 'vault')
        os.makedirs(vault_dir, exist_ok=True)

        ceval_w = WorkerHandle(
            CEVAL_MODE,
            work_dir=sess_dir,
            worker_id=f's{slot_idx}_{sid}_ceval',
            recycle_cases=self._cfg.steps_per_session * 2 + 8,
        )
        mode_workers: dict[str, WorkerHandle] = {
            m.name: WorkerHandle(
                m,
                work_dir=sess_dir,
                worker_id=f's{slot_idx}_{sid}_{m.name}',
                vault_dir=vault_dir if m.vault else None,
                # Never recycle mid-session so JIT state persists for the entire session!
                recycle_cases=self._cfg.steps_per_session + 8,
                max_rss_mb=4096,
            )
            for m in self._modes
        }

        transcript: list[FuzzCase] = []
        src_profiles = [p for p in self._cfg.profiles if not p.startswith('bc_')]
        try:
            for step in range(self._cfg.steps_per_session):
                if self._should_stop():
                    break
                step_seed = self._cfg.seed * 1_000_003 + sid * 1009 + step * 37
                is_polluter = (step == 0) or (rng.random() < self._cfg.polluter_rate)
                if is_polluter:
                    case = generate_polluter_case(step_seed)
                else:
                    case = generate_source_case(
                        step_seed,
                        registry=self._registry,
                        allowed_profiles=src_profiles,
                    )
                    if rng.random() < self._cfg.ast_transform_rate:
                        tx = rng.choice(AST_TRANSFORM_NAMES)
                        res_tx = apply_ast_transform(case.source, tx, rng)
                        if res_tx is not None:
                            new_src, tx_name = res_tx
                            case = FuzzCase(
                                case_id=f'stx_{case.profile}_{step_seed}',
                                seed=step_seed,
                                kind='source',
                                profile=case.profile,
                                origin=f'session_tx:{tx_name}',
                                source=new_src,
                                mutation_arm=f'asttx:{tx_name}',
                            )

                ref_res, _ref_err = ceval_w.run_case(
                    case,
                    timeout_s=self._cfg.case_timeout_s,
                    refcount_calls=self._cfg.refcount_calls,
                )
                if not ref_res.ok or ref_res.phases is None:
                    continue

                transcript.append(case)
                expected = ref_res.phases

                for mode in self._modes:
                    if self._should_stop():
                        break
                    w = mode_workers[mode.name]
                    got, stderr = w.run_case(
                        case,
                        expected=expected,
                        timeout_s=self._cfg.case_timeout_s,
                        refcount_calls=self._cfg.refcount_calls,
                        # Reuse deterministic mod names on half of vault cases to stress cross-step reload/overwrite!
                        deterministic_mod_name=(mode.vault and (step % 2 == 0)),
                    )
                    with self._lock:
                        self._coverage.observe(got.coverage)

                    if not got.ok:
                        # Check whether the failure reproduces standalone or is truly session-state-dependent!
                        c_res, c_err = run_standalone(
                            case,
                            mode,
                            expected=expected,
                            timeout_s=self._cfg.case_timeout_s,
                            refcount_calls=self._cfg.refcount_calls,
                            vault_dir=vault_dir if mode.vault else None,
                        )
                        standalone = not c_res.ok
                        finding = make_finding_from_result(
                            case,
                            got,
                            ceval_phases=expected,
                            stderr=(c_err or stderr) if standalone else stderr,
                            confirmed_standalone=standalone,
                        )
                        with self._lock:
                            is_new, fdir = self._store.record(finding, batch_history=tuple(transcript), mode=mode)
                            self._stats.unique_findings = self._store.unique_count
                            if is_new and not standalone:
                                self._stats.state_dependent_findings += 1
                        if is_new:
                            srepro = os.path.join(fdir, 'repro_session.py')
                            try:
                                with open(srepro, 'w') as f:
                                    f.write(render_session_repro_script(
                                        transcript,
                                        mode.name,
                                        summary=finding.summary,
                                        mode=mode,
                                    ))
                            except OSError:
                                pass
                            if not self._quiet:
                                tag = 'STANDALONE' if standalone else 'SESSION-STATE-DEP'
                                print(
                                    f'*** NEW SESSION FINDING [{finding.fingerprint}] ({mode.name}, '
                                    f'{finding.failure_kind}, {tag}, step={step}): {finding.summary}\n'
                                    f'    saved: {fdir}',
                                    flush=True,
                                )

                with self._lock:
                    self._stats.steps_executed += 1
                    if is_polluter:
                        self._stats.polluters_executed += 1
                    else:
                        self._stats.targets_executed += 1
                self._emit_status()
        finally:
            ceval_w.close()
            for w in mode_workers.values():
                w.close()

        with self._lock:
            self._stats.sessions_completed += 1
        self._emit_status()

    def _slot_loop(self, slot_idx: int, tmp_root: str) -> None:
        while not self._should_stop():
            sid = self._next_session_id()
            if sid is None:
                break
            self._run_one_session(slot_idx, sid, tmp_root)

    def run(self) -> SessionStats:
        self._stats.started_monotonic = time.monotonic()
        self._last_status = self._stats.started_monotonic
        n_slots = max(1, self._cfg.jobs)
        if not self._quiet:
            mode_s = ', '.join(m.name for m in self._modes)
            print(
                f'paal fuzz session: out={self._cfg.out_dir} modes=[{mode_s}] slots={n_slots} '
                f'steps/session={self._cfg.steps_per_session} polluter_rate={self._cfg.polluter_rate}',
                flush=True,
            )
        try:
            with tempfile.TemporaryDirectory(prefix='paal-fuzz-sess-') as tmp_root:
                threads = [
                    threading.Thread(
                        target=self._slot_loop,
                        args=(i, tmp_root),
                        name=f'fuzz-sess-{i}',
                        daemon=True,
                    )
                    for i in range(n_slots)
                ]
                for t in threads:
                    t.start()
                while any(t.is_alive() for t in threads):
                    for t in threads:
                        t.join(timeout=0.5)
                    if self._should_stop():
                        self._stop.set()
        finally:
            self._emit_status(force=True)
        return self._stats
