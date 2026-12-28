"""
The bench suites (paal.tools.bench.bench), four ways: the interpreter, the hir engine behind the hook (without direct
entries), the same with direct entries (docs/80), and the hir engine with no hook (paal.hookless).

    ./python x/hirbench.py [glue|glue2|game|numeric|real] [workload ...]      (glue unless said)
    ./python x/hirbench.py real --columns 'ceval,hir,hir direct'              (some of the columns: ceval and others)

Steady-state time of one call of each workload, the least of several rounds - as paal.tools.bench.bench measures it,
whose helpers these are. Each JIT column also holds every workload to the interpreter's result. Run it on a quiet
machine.

`real`'s programs import a library and take minutes to compile (docs/59): each column then runs in a process of its
own, with the long wait.
"""
import json
import subprocess
import sys

from paal.tools.bench import bench
from paal.tools.interpreter import interpreter_build


COLUMNS: tuple[str, ...] = (
    'ceval',
    'hir',
    'hir direct',
    'hir no hook',
)


def _facts() -> dict:
    """
    What a JIT column's process ended with (docs/81) - so that a table of times from a machine nobody can step on
    says whether the program was compiled when it was timed, and by what: how long each workload took to settle
    and whether the JIT was still compiling when it was measured; the functions with compiled code, by kind; what
    the hir engine compiled, refused and failed on; the leaves to the interpreter.
    """

    import gc
    import types

    import paal
    from paal.engines import get_engine

    kinds: dict[str, int] = {}
    deopts = code_bytes = 0
    seen: set[int] = set()
    for o in gc.get_objects():
        if isinstance(o, types.FunctionType) and id(o.__code__) not in seen:
            seen.add(id(o.__code__))
            md = paal.get_compiled_metadata(o)
            if md:
                kinds[str(md.get('kind'))] = kinds.get(str(md.get('kind')), 0) + 1
                code_bytes += int(md.get('code_bytes') or 0)
                deopts += int((paal.get_code_state(o) or {}).get('deopts') or 0)
    facts: dict = dict(
        settled_s={k: round(v) for k, v in bench._SETTLED_S.items()},
        still_compiling=sorted(bench._STILL_COMPILING),
        kinds=kinds, code_kb=code_bytes // 1024, deopts=deopts)
    try:
        engine = get_engine('hir')
    except Exception:  # noqa: BLE001
        return facts
    facts.update(
        hir_compiled=getattr(engine, 'compiled', 0),
        hir_refused=dict(getattr(engine, 'refused', {})),
        hir_errors=[
            f'{err.qualname}: {err.traceback.strip().splitlines()[-1][:160]}'
            for err in getattr(engine, 'errors', [])[-3:]
        ])
    return facts


def column(name: str, workloads: dict, *, own_process: bool, wait_s: float | None = None) -> dict[str, float]:
    if name == 'ceval':
        return bench._bench_ceval(workloads)
    if own_process:
        for wname, (src, arg) in workloads.items():  # (the interpreter's results, for this process's check)
            fn, a = bench._make(src, arg)
            first, second = fn(a), fn(a)
            if first == second:
                bench._EXPECTED[wname] = first
    kw: dict = {}
    if own_process:
        kw = dict(wait_s=bench._OWN_PROCESS_WAIT_S if wait_s is None else wait_s, progress=True)
    elif wait_s is not None:
        kw = dict(wait_s=wait_s)
    if name == 'hir':
        return bench._bench_jit(workloads, kind='hir', engine='hir', direct_entries=False, **kw)
    if name == 'hir direct':  # (compiled functions entered directly: docs/80)
        return bench._bench_jit(workloads, kind='hir', engine='hir', direct_entries=True, **kw)
    return bench._bench_jit(workloads, kind='hir', engine='hir', hookless=True, **kw)


def main() -> None:
    args = sys.argv[1:]
    one = None
    if '--column' in args:
        at = args.index('--column')
        one = args[at + 1]
        del args[at:at + 2]
    wait_s: float | None = None
    if '--wait-s' in args:
        at = args.index('--wait-s')
        wait_s = float(args[at + 1])
        del args[at:at + 2]
    chosen = COLUMNS
    if '--columns' in args:
        at = args.index('--columns')
        chosen = tuple(c.strip() for c in args[at + 1].split(','))
        if 'ceval' not in chosen or not set(chosen) <= set(COLUMNS):
            raise SystemExit(f'--columns: ceval and any of {", ".join(COLUMNS[1:])}')
        del args[at:at + 2]
    suite = args[0] if args else 'glue'
    workloads = bench.SUITES[suite]
    if args[1:]:
        workloads = {name: w for name, w in workloads.items() if name in args[1:]}
    elif suite == 'real':
        workloads = {name: w for name, w in workloads.items() if name not in bench.DEFAULT_EXCLUDED_REAL_WORKLOADS}
    own_process = suite in bench._OWN_PROCESS
    if one is not None:
        ns = column(one, workloads, own_process=own_process, wait_s=wait_s)
        print(json.dumps({'ns': ns, 'facts': _facts() if one != 'ceval' else {}}), flush=True)
        return
    columns: dict[str, dict[str, float]] = {}
    facts: dict[str, dict] = {}
    for name in chosen:
        if own_process:
            extra = ['--wait-s', str(wait_s)] if wait_s is not None else []
            proc = subprocess.run(
                [sys.executable, __file__, suite, '--column', name, *extra, *args[1:]],
                stdout=subprocess.PIPE, check=False, text=True)
            if proc.returncode != 0:
                raise SystemExit(f'the {name!r} column failed (exit status {proc.returncode})')
            got = json.loads(proc.stdout.strip().splitlines()[-1])
            columns[name], facts[name] = got['ns'], got['facts']
        else:
            columns[name] = column(name, workloads, own_process=False, wait_s=wait_s)
    print(interpreter_build())
    print(
        f'{"workload":16}' +
        ''.join(f'{n + " ns":>14}' for n in chosen) +
        ''.join(f'{n + "/ceval":>18}' for n in chosen[1:])
    )
    for name in workloads:
        ns = [columns[n][name] for n in chosen]
        print(
            f'{name:16}' +
            ''.join(f'{v:14.0f}' for v in ns) +
            ''.join(f'{v / ns[0]:17.2f}x' for v in ns[1:])
        )
    print('\n(ratios < 1.00x mean faster than the interpreter)')
    for name, f in facts.items():
        if not f:
            continue
        print(f'\n{name}: settled after {f["settled_s"]} s' +
              (f'; STILL COMPILING when measured: {f["still_compiling"]}' if f['still_compiling'] else '') +
              f'; functions by kind {f["kinds"]}, {f["code_kb"]} KB of code, {f["deopts"]} leaves to the interpreter')
        if 'hir_compiled' in f:
            print(f'  the hir engine: {f["hir_compiled"]} compiles; refused {f["hir_refused"] or "none"}' +
                  ''.join(f'\n  failed: {e}' for e in f['hir_errors']))


if __name__ == '__main__':
    main()
