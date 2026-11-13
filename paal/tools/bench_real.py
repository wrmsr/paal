"""
Real code (docs/48): programs paal does not shape, run as written. The first is x/http_server_ping_sync.py - a
synchronous HTTP server on omcore's pipeline I/O stack (a dev dependency, for these targets only: paal itself has none).
Its workload drives the server's own pipeline over in-process socket pairs: each request is written to one end, the
other end's driver decodes it, routes it, encodes the response and closes - the server's whole per-connection path,
without a listening socket or another thread.

    python -m paal.tools.bench real [workload ...]

Empty when omcore is not installed (the suite and its test skip).
"""
import importlib.util
import typing as ta


##


_HTTP_PING = """
import socket

from x import http_server_ping_sync as server

REQUESTS = (
    b'GET /ping HTTP/1.1\\r\\nHost: x\\r\\n\\r\\n',
    b'GET /nope HTTP/1.1\\r\\nHost: x\\r\\n\\r\\n',
    b'POST /ping HTTP/1.1\\r\\nHost: x\\r\\nContent-Length: 3\\r\\n\\r\\nabc',
)

def one(request):
    client, conn = socket.socketpair()
    try:
        client.sendall(request)
        client.shutdown(socket.SHUT_WR)
        server.SocketSyncIoPipelineDriver(server.build_http_ping_spec(), conn).loop_until_done()
        conn.close()
        out = []
        while chunk := client.recv(65536):
            out.append(chunk)
        return b''.join(out)
    finally:
        client.close()
        conn.close()

def work(n):
    responses = []
    for i in range(n):
        responses.append(one(REQUESTS[i % len(REQUESTS)]))
    return responses
"""


# Three more of omcore's subsystems (docs/61), each a different kind of code: marshaling is reflection-built object
# graphs walked by type (isinstance, dispatch on classes, dataclass construction); the JSON stream package is
# generator state machines - a lexer, a parser, a builder, a renderer, each a coroutine pipeline over the last; the
# SQL builder and renderer are small immutable node classes, method dispatch by node type, and string assembly.

_MARSHAL = """
import dataclasses as dc
import enum
import typing as ta

from omcore import marshal as msh

class Kind(enum.Enum):
    A = 'a'
    B = 'b'

@dc.dataclass(frozen=True)
class Item:
    sku: str
    qty: int
    price: float
    kind: Kind = Kind.A
    tags: ta.Sequence[str] = ()

@dc.dataclass(frozen=True)
class Order:
    id: int
    customer: str
    items: ta.Sequence[Item]
    notes: ta.Optional[str] = None
    meta: ta.Mapping[str, int] = dc.field(default_factory=dict)

ORDERS = [
    Order(
        i,
        'customer%d' % i,
        [Item('sku%d' % j, j, j * 1.5, Kind.B if j % 2 else Kind.A, ('t', 'u')) for j in range(5)],
        'note' if i % 2 else None,
        {'a': i},
    )
    for i in range(12)
]

def work(n):
    out = []
    for i in range(n):
        o = ORDERS[i % len(ORDERS)]
        m = msh.marshal(o)
        u = msh.unmarshal(m, Order)
        out.append((m['id'], len(m['items']), u.customer, u.items[-1].price, u.items[0].kind.name))
    return out
"""

_JSON_STREAM = """
import json

from omcore.formats.json import stream

DOCS = [
    json.dumps({'orders': [
        {
            'id': i + k,
            'customer': 'c%d' % i,
            'items': [{'sku': 'x%d' % j, 'qty': j, 'price': j * 1.5, 'tags': ['t', 'u']} for j in range(4)],
            'notes': None,
            'ok': True,
        }
        for i in range(6)
    ]})
    for k in range(3)
]

def work(n):
    out = []
    for i in range(n):
        v = stream.stream_parse_one_value(DOCS[i % len(DOCS)])
        out.append(stream.StreamJsonRenderer.render_str(stream.yield_events(v)))
    return out
"""

_SQL_RENDER = """
from omcore.sql import queries as sq
from omcore.sql.params import ParamStyle

Q = sq.Q

def one(k):
    q = Q.select(
        [Q.i.id, Q.i.name, Q.i.total],
        Q.n.orders,
        Q.and_(Q.eq(Q.i.customer, 'bob%d' % k), Q.gt(Q.i.total, 100 + k), Q.in_(Q.i.status, ['new', 'paid'])),
    )
    r = sq.render(q, param_style=ParamStyle.QMARK)
    return r.s, len(r.params)

def work(n):
    return [one(k) for k in range(n)]
"""


def _available() -> bool:
    try:
        return importlib.util.find_spec('omcore') is not None and importlib.util.find_spec('x') is not None
    except (ImportError, ValueError):
        return False


REAL_WORKLOADS: dict[str, tuple[str, ta.Any]] = {
    'http_ping': (_HTTP_PING, 30),
    'marshal': (_MARSHAL, 60),
    'json_stream': (_JSON_STREAM, 3),
    'sql_render': (_SQL_RENDER, 20),
} if _available() else {}


##


def picture(name: str = 'http_ping', *, rounds: int = 20, warm_s: float = 60.0, top: int = 20) -> None:
    """
    Where a real program's time goes (docs/49): its hottest functions by self time in the interpreter (a cProfile),
    then the tier each one reached after `warm_s` seconds under the JIT.

        python -m paal.tools.bench_real picture [workload]
    """

    import cProfile  # noqa: PLC0415
    import pstats  # noqa: PLC0415
    import time  # noqa: PLC0415

    from .. import diag  # noqa: PLC0415
    from ..api import get_code_state  # noqa: PLC0415
    from ..runtime import _RUNTIME  # noqa: PLC0415
    from ..testing import jit_session  # noqa: PLC0415
    from ..testing import wait_jit_idle  # noqa: PLC0415
    from .bench import _make  # noqa: PLC0415

    src, arg = REAL_WORKLOADS[name]
    fn, a = _make(src, arg)
    for _ in range(3):
        fn(a)
    pr = cProfile.Profile()
    pr.enable()
    for _ in range(rounds):
        fn(a)
    pr.disable()
    rows = []
    total = 0.0
    stats = pstats.Stats(pr).stats  # type: ignore[attr-defined]
    for (file, line, func), (_cc, nc, tt, _ct, _callers) in stats.items():
        total += tt
        rows.append((tt, nc, file.rsplit('/', 1)[-1], line, func))
    rows.sort(reverse=True)
    rows = rows[:top]
    print(f'{name}: {total * 1e6 / rounds / a:.0f} us self time per unit in the interpreter (cProfile-inflated)')
    print(f'{"self":>6} {"calls/unit":>10}  function')
    for tt, nc, file, line, func in rows:
        print(f'{tt / total * 100:5.1f}% {nc / rounds / a:10.1f}  {file}:{line} {func}')

    with jit_session(threshold=20, specialize=True):
        end = time.monotonic() + warm_s
        while time.monotonic() < end:
            fn(a)
        idle = wait_jit_idle(timeout=30.0)
        tiers: dict[tuple[str, int], tuple[str | None, int]] = {}
        for ref, md in list(_RUNTIME._compiled_metadata._entries.values()):  # noqa: SLF001
            code = ref()
            if code is not None:
                key = (code.co_filename.rsplit('/', 1)[-1], code.co_firstlineno)
                tiers[key] = ((md or {}).get('kind'), get_code_state(code)['deopts'])
        print(f'\nafter {warm_s:.0f} s under the JIT (queue {"idle" if idle else "still busy"}), the tier of each:')
        print(f'{"self":>6} {"tier":10} {"deopts":>7}  function')
        for tt, _nc, file, line, func in rows:
            kind, deopts = tiers.get((file, line), (None, 0))
            print(f'{tt / total * 100:5.1f}% {kind or "-":10} {deopts:7}  {func}')
        if diag.get().attr_misses:
            # the LOAD_ATTR sites that took the generic path during the warm-up (PAAL_DIAG=attr_misses, docs/50)
            misses = diag.attr_misses()
            total_misses = sum(m.misses for m in misses)
            print(f'\nLOAD_ATTR generic-path sites: {total_misses} misses at {len(misses)} sites; top:')
            for m in misses[:15]:
                how = 'cache missed' if m.cached else 'uncached'
                print(f'{m.misses:8}  {how:13} {m.qualname} ({m.filename.rsplit("/", 1)[-1]}:{m.line}) .{m.name}')


def warmup(
        name: str = 'http_ping',
        *,
        threshold: int = 1,
        workers: int = 0,
        window_s: float = 10.0,
        limit_s: float = 900.0,
        ballast_objects: int = 0,
        ballast_classes: int = 0,
) -> None:
    """
    A real program from `install` to its steady state (docs/61): the time of a call of the workload, window by
    window, against the interpreter's - with how far behind the interpreter the run is in work done so far, and when
    it draws even. Stops once the JIT has been idle for two windows.

    And the pauses a running thread sees meanwhile (docs/63): a second thread does nothing but read the clock, and
    every gap of more than a millisecond between two readings is a pause - a stop-the-world, whoever asked for it.
    The collector's own are counted beside them (its start and stop callbacks), so what is left is the compiler's.
    `--ballast-objects N` and `--ballast-classes N` make the process larger first - N small lists, N classes, held
    for the run and frozen out of the collector's work - which is what a pause that walks the heap, or every class,
    grows with.

        python -m paal.tools.bench_real warmup [workload] [--threshold N] [--workers N]
            [--ballast-objects N] [--ballast-classes N]
    """

    import gc  # noqa: PLC0415
    import threading  # noqa: PLC0415
    import time  # noqa: PLC0415

    from ..api import disable_code  # noqa: PLC0415
    from ..api import install  # noqa: PLC0415
    from ..api import shutdown  # noqa: PLC0415
    from ..runtime import _RUNTIME  # noqa: PLC0415
    from ..runtime import is_runtime_idle  # noqa: PLC0415
    from .bench import _make  # noqa: PLC0415
    from .bench import _settle  # noqa: PLC0415
    from .bench import _time_call  # noqa: PLC0415

    ballast: list[object] = []
    if ballast_objects or ballast_classes:
        ballast.append([[i] for i in range(ballast_objects)])
        ballast.append([type(f'Ballast{i}', (), {}) for i in range(ballast_classes)])
        gc.collect()
        gc.freeze()

    src, arg = REAL_WORKLOADS[name]
    fn, a = _make(src, arg)
    fn(a)
    _settle(fn, a)
    ceval = _time_call(fn, a) / 1e9  # seconds a call
    print(f'{name}: {ceval * 1e3:.2f} ms a call in the interpreter'
          + (f', with {ballast_objects} objects and {ballast_classes} classes of ballast' if ballast else ''))

    # the pauses: gaps in a thread that only reads the clock, and the collector's own time
    pause_s = 0.001
    gaps: list[float] = []
    collections: list[float] = []
    collecting = [0.0]
    stop = threading.Event()

    def probe() -> None:
        clock = time.perf_counter
        last = clock()
        while not stop.is_set():
            now = clock()
            if now - last > pause_s:
                gaps.append(now - last)
            last = now

    def collected(phase: str, info: dict) -> None:
        if phase == 'start':
            collecting[0] = time.perf_counter()
        elif collecting[0]:
            collections.append(time.perf_counter() - collecting[0])

    disable_code(probe)  # (interpreted throughout: the probe is no part of what warms up)
    disable_code(collected)
    print(f'{"after":>8} {"ms a call":>10} {"/ceval":>7} {"compiles":>9} {"jit":>5} {"calls behind":>13} '
          f'{"pauses":>7} {"paused ms":>10} {"worst ms":>9}')
    install(threshold=threshold, specialize=True, compile_workers=workers)
    prober = threading.Thread(target=probe, daemon=True)
    try:
        gc.callbacks.append(collected)
        prober.start()
        start = time.monotonic()
        calls = 0
        even_at: float | None = None
        idle_windows = 0
        seen = 0
        while True:
            w0 = time.monotonic()
            n = 0
            while time.monotonic() - w0 < window_s:
                fn(a)
                n += 1
            now = time.monotonic()
            calls += n
            per_call = (now - w0) / n
            behind = (now - start) / ceval - calls  # (calls the interpreter would have made by now, less those made)
            if even_at is None and behind <= 0:
                even_at = now - start
            idle = is_runtime_idle()
            window, seen = gaps[seen:], len(gaps)
            print(f'{now - start:6.0f} s {per_call * 1e3:10.2f} {per_call / ceval:6.2f}x {_RUNTIME.compiles:9d} '
                  f'{"idle" if idle else "busy":>5} {behind:13.0f} '
                  f'{len(window):7d} {sum(window) * 1e3:10.1f} {max(window, default=0.0) * 1e3:9.1f}', flush=True)
            idle_windows = idle_windows + 1 if idle else 0
            if idle_windows >= 2 or now - start > limit_s:
                break
        ran = time.monotonic() - start
        print('even with the interpreter in work done: '
              + (f'{even_at:.0f} s after install' if even_at is not None else 'not yet'))
        print(f'pauses of over {pause_s * 1e3:.0f} ms seen by a second thread: {len(gaps)}, {sum(gaps) * 1e3:.0f} ms '
              f'in all ({sum(gaps) / ran * 100:.1f}% of the run), the longest {max(gaps, default=0.0) * 1e3:.1f} ms; '
              f'the collector ran {len(collections)} times, {sum(collections) * 1e3:.0f} ms in all')
    finally:
        stop.set()
        if collected in gc.callbacks:
            gc.callbacks.remove(collected)
        shutdown()
        del ballast


def calls(name: str = 'http_ping', *, warm_s: float = 150.0, top: int = 30) -> None:
    """
    The calls a settled real program still makes (docs/62): the functions entered natively most often per call of
    the workload - each a call that was not inlined, at some 365 instructions against the interpreter's 130 - with
    why the body cannot be spliced into its callers, or that it could be (then it is the call sites that refuse:
    a callee not recorded as the only one, an impure body, a missing guard).

        python -m paal.tools.bench_real calls [workload]
    """

    import gc  # noqa: PLC0415
    import time  # noqa: PLC0415
    import types  # noqa: PLC0415

    from ..api import get_code_state  # noqa: PLC0415
    from ..baseline.inline import why_not_inlinable  # noqa: PLC0415
    from ..testing import jit_session  # noqa: PLC0415
    from ..testing import wait_jit_idle  # noqa: PLC0415
    from .bench import _make  # noqa: PLC0415

    src, arg = REAL_WORKLOADS[name]
    fn, a = _make(src, arg)
    with jit_session(threshold=1, specialize=True, call_stats=True):
        end = time.monotonic() + warm_s
        while time.monotonic() < end:
            fn(a)
        wait_jit_idle(timeout=120.0)
        for _ in range(30):
            fn(a)
        wait_jit_idle(timeout=60.0)
        codes = [o for o in gc.get_objects() if isinstance(o, types.CodeType)]

        def entries() -> dict[int, int]:
            return {id(c): get_code_state(c)['native_calls'] for c in codes}

        before = entries()
        rounds = 20
        for _ in range(rounds):
            fn(a)
        after = entries()
    rows = sorted(
        (((after[id(c)] - before[id(c)]) / rounds, c) for c in codes if after[id(c)] - before[id(c)] > 0),
        key=lambda row: -row[0])
    total = sum(n for n, _ in rows)
    by_why: dict[str, float] = {}
    for n, c in rows:
        why = why_not_inlinable(c) or '(its body could be: the sites decide)'
        why = why.split(':')[0] if why.startswith('not compiled') else why
        by_why[why] = by_why.get(why, 0.0) + n
    print(f'{name}: {total:.0f} native entries a call of the workload, {len(rows)} functions; by why not inlined:')
    for why, n in sorted(by_why.items(), key=lambda kv: -kv[1]):
        print(f'{n:9.1f} {n / total:6.1%}  {why}')
    print(f'\nthe {top} entered most:')
    for n, c in rows[:top]:
        where = f'{c.co_filename.rsplit("/", 1)[-1]}:{c.co_firstlineno}'
        print(f'{n:9.1f}  {c.co_qualname} ({where}): {why_not_inlinable(c) or "could be"}')


def sites(name: str, callee: str, *, warm_s: float = 150.0, top: int = 30) -> None:
    """
    Where a function is still called from (docs/62): each call site of `callee` (a qualname) by caller and line -
    how often it calls per call of the workload, counted in the interpreter by a profile hook - and whether the
    settled JIT has a splice on that line, against the native entries the callee still gets. `calls` says which
    functions are entered; this says from where. Entries beyond what the sites with no splice account for are a
    splice whose guard misses, call after call, with no deopt to show for it.

        python -m paal.tools.bench_real sites <workload> <callee qualname>
    """

    import collections  # noqa: PLC0415
    import dis  # noqa: PLC0415
    import sys  # noqa: PLC0415
    import time  # noqa: PLC0415
    import types  # noqa: PLC0415

    from ..api import get_code_state  # noqa: PLC0415
    from ..api import get_compiled_metadata  # noqa: PLC0415
    from ..testing import jit_session  # noqa: PLC0415
    from ..testing import wait_jit_idle  # noqa: PLC0415
    from .bench import _make  # noqa: PLC0415

    src, arg = REAL_WORKLOADS[name]
    fn, a = _make(src, arg)
    fn(a)
    seen: collections.Counter[tuple[types.CodeType, int]] = collections.Counter()
    targets: list[types.CodeType] = []

    def profile(frame: types.FrameType, event: str, _arg: object) -> None:
        if event == 'call' and frame.f_code.co_qualname == callee and frame.f_back is not None:
            seen[(frame.f_back.f_code, frame.f_back.f_lineno)] += 1
            if frame.f_code not in targets:
                targets.append(frame.f_code)

    sys.setprofile(profile)
    try:
        fn(a)
    finally:
        sys.setprofile(None)
    if not targets:
        print(f'{name}: nothing calls {callee}')
        return

    with jit_session(threshold=1, specialize=True, call_stats=True):
        end = time.monotonic() + warm_s
        while time.monotonic() < end:
            fn(a)
        wait_jit_idle(timeout=300.0)
        for _ in range(10):
            fn(a)
        wait_jit_idle(timeout=60.0)
        before = sum(get_code_state(c)['native_calls'] for c in targets)
        rounds = 10
        for _ in range(rounds):
            fn(a)
        entered = (sum(get_code_state(c)['native_calls'] for c in targets) - before) / rounds
        rows = []
        for (code, line), n in seen.most_common():
            md = get_compiled_metadata(code) or {}
            on_line = {i.offset for i in dis.get_instructions(code) if i.positions and i.positions.lineno == line}
            spliced = sorted((set(md.get('inlined') or ()) | set(md.get('properties') or ())) & on_line)
            rows.append((n, code, line, md, spliced))
    unspliced = sum(n for n, _, _, _, spliced in rows if not spliced)
    print(f'{name}: {callee} is called {sum(seen.values())} times a call of the workload interpreted, and entered '
          f'{entered:.0f} times under the JIT; {unspliced} of the calls are from lines with no splice')
    for n, code, line, md, spliced in rows[:top]:
        where = f'{code.co_qualname} ({code.co_filename.rsplit("/", 1)[-1]}:{line})'
        state = f'spliced at {spliced}' if spliced else f'a call ({md.get("kind") or "not compiled"})'
        storms = f', {md["storms"]} storms, dropped {md.get("despecialized")}' if md.get('storms') else ''
        print(f'{n:7d}  {where}: {state}{storms}')


if __name__ == '__main__':
    import sys  # noqa: PLC0415

    def _main(argv: list[str]) -> None:
        usage = ('usage: python -m paal.tools.bench_real picture [workload]\n'
                 '       python -m paal.tools.bench_real warmup [workload] [--threshold N] [--workers N]\n'
                 '           [--ballast-objects N] [--ballast-classes N]\n'
                 '       python -m paal.tools.bench_real calls [workload]\n'
                 '       python -m paal.tools.bench_real sites <workload> <callee qualname>')
        if len(argv) >= 1 and argv[0] == 'picture':
            picture(*argv[1:2])
        elif len(argv) >= 1 and argv[0] == 'calls':
            calls(*argv[1:2])
        elif len(argv) == 3 and argv[0] == 'sites' and argv[1] in REAL_WORKLOADS:
            sites(argv[1], argv[2])
        elif len(argv) >= 1 and argv[0] == 'warmup':
            rest = argv[1:]
            opts = {'--threshold': 1, '--workers': 0, '--ballast-objects': 0, '--ballast-classes': 0}
            for flag in opts:
                if flag in rest:
                    at = rest.index(flag)
                    opts[flag] = int(rest[at + 1])
                    del rest[at:at + 2]
            if len(rest) > 1 or (rest and rest[0] not in REAL_WORKLOADS):
                raise SystemExit(usage)
            warmup(
                *rest, threshold=opts['--threshold'], workers=opts['--workers'],
                ballast_objects=opts['--ballast-objects'], ballast_classes=opts['--ballast-classes'])
        else:
            raise SystemExit(usage)

    _main(sys.argv[1:])
