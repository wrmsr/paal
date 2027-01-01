"""
Command-line interface for the paal JIT fuzzer.

Usage:
    ./python -m paal.tests.fuzz run --out /tmp/fuzz --jobs 8
    ./python -m paal.tests.fuzz run --out /tmp/fuzz --jobs 8 --all-modes --seconds 3600
    ./python -m paal.tests.fuzz replay /tmp/fuzz/findings/<fp>/case.json --mode hir
    ./python -m paal.tests.fuzz shrink /tmp/fuzz/findings/<fp>
    ./python -m paal.tests.fuzz show --seed 42 --profile oop
    ./python -m paal.tests.fuzz stats /tmp/fuzz
    ./python -m paal.tests.fuzz list
"""
import argparse
import importlib
import json
import os
import os.path
import sys
import typing as ta

from .coordinator import FuzzCoordinator
from .corpus import render_repro_script
from .models import BUILTIN_MODES
from .models import CEVAL_MODE
from .models import FuzzCase
from .models import RunConfig
from .models import resolve_mode
from .session import SessionConfig
from .session import SessionFuzzer
from .sourcegen import DEFAULT_REGISTRY
from .sourcegen import generate_source_case
from .workers import run_standalone
from .workers import run_vault_roundtrip


##


def _all_profile_names() -> tuple[str, ...]:
    names = list(DEFAULT_REGISTRY.names())
    try:
        bc_mod = importlib.import_module('paal.tests.fuzz.bytecodegen')
        names.extend(bc_mod.BYTECODE_PROFILES)
    except ImportError:
        pass
    return tuple(sorted(names))


def _cmd_run(args: argparse.Namespace) -> int:
    modes: list[str] = []
    if args.all_modes:
        modes = [
            'hir',
            'rote',
            'hir-hookless',
            'hir-nodirect',
            'hir-selfaccel',
            'hir-reclaim',
            'hir-sync',
            'hir-gc',
            'hir-selfaccel-vault',
            'hir-hookless-selfaccel',
            'hir-hookless-vault',
            'hir-full-combo',
            'hir-reloc-worker',
            'hir-relaxed',
            'hir-reloc-relaxed',
            'hir-noprofit',
        ]
    else:
        for raw in args.modes.split(','):
            tok = raw.strip()
            if tok and tok not in modes:
                modes.append(tok)
        if args.hookless and 'hir-hookless' not in modes:
            modes.append('hir-hookless')
        if args.no_direct and 'hir-nodirect' not in modes:
            modes.append('hir-nodirect')
        if args.self_accel and 'hir-selfaccel' not in modes:
            modes.append('hir-selfaccel')
        if args.reclaim and 'hir-reclaim' not in modes:
            modes.append('hir-reclaim')
        if args.sync_debug and 'hir-sync' not in modes:
            modes.append('hir-sync')
        if args.concurrent_gc and 'hir-gc' not in modes:
            modes.append('hir-gc')
        if args.reclaim_vault and 'hir-reclaim-vault' not in modes:
            modes.append('hir-reclaim-vault')
        if args.self_accel_vault and 'hir-selfaccel-vault' not in modes:
            modes.append('hir-selfaccel-vault')
        if args.hookless_self_accel and 'hir-hookless-selfaccel' not in modes:
            modes.append('hir-hookless-selfaccel')
        if args.hookless_vault and 'hir-hookless-vault' not in modes:
            modes.append('hir-hookless-vault')
        if args.full_combo and 'hir-full-combo' not in modes:
            modes.append('hir-full-combo')
        if args.reloc_worker and 'hir-reloc-worker' not in modes:
            modes.append('hir-reloc-worker')
        if args.relaxed and 'hir-relaxed' not in modes:
            modes.append('hir-relaxed')
        if args.reloc_relaxed and 'hir-reloc-relaxed' not in modes:
            modes.append('hir-reloc-relaxed')
        if args.no_profit and 'hir-noprofit' not in modes:
            modes.append('hir-noprofit')

    profiles = tuple(p.strip() for p in args.profiles.split(',') if p.strip()) if args.profiles else ()
    cfg = RunConfig(
        out_dir=os.path.abspath(args.out),
        modes=tuple(modes),
        profiles=profiles,
        jobs=int(args.jobs),
        max_cases=args.cases,
        max_seconds=args.seconds,
        seed=int(args.seed),
        case_timeout_s=float(args.timeout),
        worker_recycle_cases=int(args.recycle_cases),
        worker_max_rss_mb=int(args.max_rss_mb),
        refcount_calls=int(args.refcount_calls),
        mutation_rate=float(args.mutation_rate),
        bytecode_rate=float(args.bytecode_rate),
        forcing_rate=float(args.forcing_rate),
        forcing_max_sites=int(args.forcing_max_sites),
        auto_shrink=not args.no_shrink,
        shrink_timeout_s=float(args.shrink_timeout),
        status_interval_s=float(args.status_interval),
        forcing=bool(args.forcing or args.all_modes),
        cross_arch=bool(args.cross_arch or args.all_modes),
        threads=bool(args.threads or args.all_modes),
        depth_sweep=bool(args.depth_sweep or args.all_modes),
        pass_oracle=bool(args.pass_oracle),
        malformed=bool(args.malformed or args.all_modes),
        vault=bool(args.vault or args.all_modes),
        adaptive=not args.no_adaptive,
        ast_transform_rate=float(args.ast_transform_rate),
    )

    coord = FuzzCoordinator(cfg, quiet=bool(args.quiet))
    stats = coord.run()
    return 1 if stats.unique_findings > 0 else 0


def _cmd_session(args: argparse.Namespace) -> int:
    modes = tuple(tok.strip() for tok in args.modes.split(',') if tok.strip())
    profiles = tuple(p.strip() for p in args.profiles.split(',') if p.strip()) if args.profiles else ()
    cfg = SessionConfig(
        out_dir=os.path.abspath(args.out),
        modes=modes,
        profiles=profiles,
        jobs=int(args.jobs),
        sessions=args.sessions,
        max_seconds=args.seconds,
        steps_per_session=int(args.steps),
        polluter_rate=float(args.polluter_rate),
        ast_transform_rate=float(args.ast_transform_rate),
        seed=int(args.seed),
        case_timeout_s=float(args.timeout),
        refcount_calls=int(args.refcount_calls),
        threads=bool(args.threads),
        forcing=bool(args.forcing),
        status_interval_s=float(args.status_interval),
    )
    fuzzer = SessionFuzzer(cfg, quiet=bool(args.quiet))
    stats = fuzzer.run()
    return 1 if stats.unique_findings > 0 else 0


def _load_case_and_mode(path: str, mode_override: str | None) -> tuple[FuzzCase, str]:
    if os.path.isdir(path):
        case_path = os.path.join(path, 'case.json')
        meta_path = os.path.join(path, 'meta.json')
    else:
        case_path = path
        meta_path = os.path.join(os.path.dirname(path), 'meta.json')

    with open(case_path) as f:
        case = FuzzCase.from_dict(json.load(f))

    mode_name = mode_override
    if mode_name is None and os.path.isfile(meta_path):
        with open(meta_path) as f:
            mode_name = str(json.load(f).get('mode', 'hir'))
    return case, mode_name or 'hir'


def _cmd_oom(args: argparse.Namespace) -> int:
    from .oom import run_oom_campaign

    scenarios = tuple(s.strip() for s in args.scenarios.split(',') if s.strip()) if args.scenarios else ()
    results = run_oom_campaign(
        out_dir=os.path.abspath(args.out) if args.out else None,
        scenarios=scenarios,
        max_k=args.max_k,
        jobs=int(args.jobs),
        timeout_s=float(args.timeout),
        watchdog_s=float(args.watchdog),
        quiet=bool(args.quiet),
    )
    return 1 if any(not r.ok for r in results) else 0


def _cmd_emi(args: argparse.Namespace) -> int:
    from .emi import run_emi_check

    mode = resolve_mode(args.mode)
    failures = 0
    for i in range(int(args.cases)):
        seed = int(args.seed) + i
        case = generate_source_case(seed, profile=args.profile or None)
        res = run_emi_check(case.source, seed * 31 + 7, mode=mode)
        if not res.ok:
            failures += 1
            print(f'EMI FAIL seed={seed} profile={case.profile}: {res.detail}')
    if not args.quiet:
        print(f'EMI DONE: cases={args.cases} mode={args.mode} failures={failures}')
    return 1 if failures else 0


def _cmd_dumpling(args: argparse.Namespace) -> int:
    from .dumpling import run_dumpling_campaign

    mode = resolve_mode(args.mode)
    scenarios = tuple(s.strip() for s in args.scenarios.split(',') if s.strip()) if args.scenarios else ()
    results = run_dumpling_campaign(scenarios=scenarios, steps=int(args.steps), mode=mode)
    failures = [r for r in results if not r.ok]
    for f in failures:
        print(f'DUMPLING FAIL {f.scenario}[step={f.trigger_step}]: {f.detail}')
    if not args.quiet:
        print(f'DUMPLING DONE: checks={len(results)} mode={args.mode} failures={len(failures)}')
    return 1 if failures else 0


def _cmd_stateful(args: argparse.Namespace) -> int:
    from .stateful import BUILTIN_STATEFUL_MACHINES
    from .stateful import run_stateful_machine

    names = (
        tuple(s.strip() for s in args.machines.split(',') if s.strip())
        if args.machines else
        tuple(BUILTIN_STATEFUL_MACHINES)
    )
    failures = 0
    for name in names:
        summary = run_stateful_machine(
            BUILTIN_STATEFUL_MACHINES[name],
            examples=int(args.examples),
            steps_per_example=int(args.steps),
            seed=int(args.seed),
            shrink=not args.no_shrink,
        )
        if not summary.ok:
            failures += len(summary.failures)
            for fail in summary.failures:
                print(
                    f'STATEFUL FAIL {fail.machine} seed={fail.seed}: {fail.error} '
                    f'(shrunk {len(fail.original_trace)} -> {len(fail.shrunk_trace)} steps: {fail.shrunk_trace})',
                )
        elif not args.quiet:
            print(f'STATEFUL PASS {summary.machine}: examples={summary.examples_run} steps={summary.total_steps}')
    return 1 if failures else 0


def _cmd_replay(args: argparse.Namespace) -> int:
    case, mode_name = _load_case_and_mode(args.target, args.mode)
    mode = resolve_mode(
        mode_name,
        forcing=bool(args.forcing),
        cross_arch=bool(args.cross_arch),
        threads=bool(args.threads),
        depth_sweep=bool(args.depth_sweep),
        pass_oracle=bool(args.pass_oracle),
    )
    if case.kind == 'malformed':
        res, err = run_standalone(case, mode, timeout_s=float(args.timeout))
        if not res.ok:
            print(f'REPRODUCED [{res.failure_kind}]: {res.failure_detail}')
            if err:
                print(err)
            return 1
        print('OK (clean fail-closed refusal)')
        return 0

    ref, ref_err = run_standalone(
        case,
        CEVAL_MODE,
        timeout_s=float(args.timeout),
        refcount_calls=int(args.refcount_calls),
        depth_sweep=mode.depth_sweep,
    )
    if not ref.ok or ref.phases is None:
        print(f'CEVAL FAILED [{ref.failure_kind}]: {ref.failure_detail}')
        if ref_err:
            print(ref_err)
        return 2

    if mode.vault:
        got, got_err = run_vault_roundtrip(
            case,
            mode,
            expected=ref.phases,
            timeout_s=float(args.timeout),
            refcount_calls=int(args.refcount_calls),
        )
    else:
        got, got_err = run_standalone(
            case,
            mode,
            expected=ref.phases,
            timeout_s=float(args.timeout),
            refcount_calls=int(args.refcount_calls),
        )

    if not got.ok:
        print(f'REPRODUCED [{got.mode} / {got.failure_kind}]:')
        print(got.failure_detail)
        if got_err:
            print('--- stderr ---')
            print(got_err)
        return 1
    print(f'DID NOT REPRODUCE ({mode.name} matched ceval in {got.elapsed_ms:.1f}ms)')
    return 0


def _cmd_shrink(args: argparse.Namespace) -> int:
    try:
        shrink_mod = importlib.import_module('paal.tests.fuzz.shrinker')
    except ImportError:
        print('shrinker module is not available yet', file=sys.stderr)
        return 2

    case, mode_name = _load_case_and_mode(args.target, args.mode)
    mode = resolve_mode(
        mode_name,
        forcing=bool(args.forcing),
        cross_arch=bool(args.cross_arch),
        depth_sweep=bool(args.depth_sweep),
        pass_oracle=bool(args.pass_oracle),
    )
    minimized = shrink_mod.shrink_case(
        case,
        mode,
        timeout_s=float(args.timeout),
        case_timeout_s=float(args.case_timeout),
        refcount_calls=int(args.refcount_calls),
    )
    if minimized is None:
        print('case did not reproduce under target mode; nothing to shrink', file=sys.stderr)
        return 1

    out_path = args.out
    if out_path is None and os.path.isdir(args.target):
        out_path = os.path.join(args.target, 'minimized.py')
        with open(os.path.join(args.target, 'minimized_case.json'), 'w') as f:
            json.dump(minimized.to_dict(), f, indent=2)
    repro = render_repro_script(minimized, mode.name, mode=mode)
    if out_path is not None:
        with open(out_path, 'w') as f:
            f.write(repro)
        print(f'wrote minimized reproducer to {out_path}')
    else:
        sys.stdout.write(repro)
    return 0


def _cmd_show(args: argparse.Namespace) -> int:
    profile = args.profile
    if profile and profile.startswith('bc_'):
        bc_mod = importlib.import_module('paal.tests.fuzz.bytecodegen')
        if profile == 'bc_malformed':
            case = bc_mod.generate_malformed_case(int(args.seed))
        else:
            case = bc_mod.generate_bytecode_case(int(args.seed), allowed_profiles=[profile])
        print(json.dumps(case.to_dict(), indent=2))
        return 0
    case = generate_source_case(int(args.seed), profile=profile)
    sys.stdout.write(case.source)
    return 0


def _cmd_stats(args: argparse.Namespace) -> int:
    out_dir = os.path.abspath(args.out_dir)
    stats_path = os.path.join(out_dir, 'stats.json')
    if os.path.isfile(stats_path):
        with open(stats_path) as f:
            snap = json.load(f)
        print(json.dumps(snap, indent=2))
    else:
        print(f'no stats.json found in {out_dir}')

    fdir = os.path.join(out_dir, 'findings')
    if os.path.isdir(fdir):
        entries = sorted(os.listdir(fdir))
        print(f'\nFindings ({len(entries)} unique):')
        for name in entries:
            mpath = os.path.join(fdir, name, 'meta.json')
            if not os.path.isfile(mpath):
                continue
            with open(mpath) as f:
                meta = json.load(f)
            print(
                f'  - {name}: mode={meta.get("mode")} kind={meta.get("failure_kind")} '
                f'standalone={meta.get("confirmed_standalone")} count={meta.get("occurrences")} '
                f'| {meta.get("summary")}',
            )
    return 0


def _cmd_list(_args: argparse.Namespace) -> int:
    from .oom import BUILTIN_OOM_SCENARIO_MAP

    print('Engine modes:', ', '.join(sorted(BUILTIN_MODES)))
    print('Profiles:', ', '.join(_all_profile_names()))
    print('OOM scenarios:', ', '.join(sorted(BUILTIN_OOM_SCENARIO_MAP)))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog='python -m paal.tests.fuzz', description='paal multi-engine JIT fuzzer')
    sub = p.add_subparsers(dest='command', required=True)

    r = sub.add_parser('run', help='run a bounded or indefinite differential fuzzing campaign')
    r.add_argument('--out', required=True, help='output directory for findings, corpus, and stats')
    r.add_argument('--modes', default='hir,rote', help='comma-separated engine modes (default: hir,rote)')
    r.add_argument('--all-modes', action='store_true', help='enable all engine modes and stress checks')
    r.add_argument('--hookless', action='store_true', help='add hir-hookless mode')
    r.add_argument('--no-direct', action='store_true', help='add hir-nodirect mode')
    r.add_argument('--self-accel', action='store_true', help='add hir-selfaccel mode')
    r.add_argument('--reclaim', action='store_true', help='add hir-reclaim mode (reclamation + tight eviction budget)')
    r.add_argument('--sync-debug', action='store_true', help='add hir-sync mode (DebugConfig(sync=True))')
    r.add_argument('--concurrent-gc', action='store_true', help='add hir-gc mode (interleaved paal.gc.collect)')
    r.add_argument('--reclaim-vault', action='store_true', help='add hir-reclaim-vault 2-process mode')
    r.add_argument('--self-accel-vault', action='store_true', help='add hir-selfaccel-vault 2-process mode')
    r.add_argument('--hookless-self-accel', action='store_true', help='add hir-hookless-selfaccel mode')
    r.add_argument('--hookless-vault', action='store_true', help='add hir-hookless-vault 2-process mode')
    r.add_argument('--full-combo', action='store_true', help='add hir-full-combo (reclaim+gc+selfaccel) mode')
    r.add_argument('--reloc-worker', action='store_true', help='add hir-reloc-worker (lazy Vault + worker MirStage)')
    r.add_argument('--relaxed', action='store_true', help='add hir-relaxed (memory_model=relaxed) mode')
    r.add_argument(
        '--reloc-relaxed',
        action='store_true',
        help='add hir-reloc-relaxed (Vault + reloc worker + memory_model=relaxed) mode',
    )
    r.add_argument(
        '--no-profit',
        action='store_true',
        help='add hir-noprofit (profitability gating disabled, forcing full Tier-2) mode',
    )
    r.add_argument('--vault', action='store_true', help='add 2-process hir-vault cross-ASLR reload mode')
    r.add_argument('--no-adaptive', action='store_true', help='disable decaying-score adaptive mutation learning')
    r.add_argument('--ast-transform-rate', type=float, default=0.50, help='AST transform share on fallback mutations')
    r.add_argument('--forcing', action='store_true', help='run Forcing(leave/side) + observed sweep on all HIR cases')
    r.add_argument('--cross-arch', action='store_true', help='also assemble HIR targets for arm64')
    r.add_argument('--threads', action='store_true', help='run multi-threaded chaos stress after parity checks')
    r.add_argument(
        '--depth-sweep',
        action='store_true',
        help='sweep recursion depths across datastack chunk boundaries',
    )
    r.add_argument('--pass-oracle', action='store_true', help='run white-box 0-pass vs full HIR pass-bisection oracle')
    r.add_argument('--malformed', action='store_true', help='include compile-only malformed bytecode decode lane')
    r.add_argument('--profiles', default='', help='comma-separated source/bytecode profile filter (default: all)')
    r.add_argument('--jobs', type=int, default=4, help='number of parallel worker slots (default: 4)')
    r.add_argument('--cases', type=int, default=None, help='stop after N cases (default: indefinite)')
    r.add_argument('--seconds', type=float, default=None, help='stop after S seconds (default: indefinite)')
    r.add_argument('--seed', type=int, default=0, help='base RNG seed (default: 0)')
    r.add_argument('--timeout', type=float, default=45.0, help='per-case timeout in seconds (default: 45)')
    r.add_argument('--recycle-cases', type=int, default=150, help='recycle persistent workers after N cases')
    r.add_argument('--max-rss-mb', type=int, default=1536, help='recycle worker if RSS exceeds MB')
    r.add_argument('--refcount-calls', type=int, default=8, help='refcount probe repeat calls (0 to disable)')
    r.add_argument('--mutation-rate', type=float, default=0.35, help='fraction of cases mutated from corpus')
    r.add_argument(
        '--bytecode-rate',
        type=float,
        default=0.25,
        help='fraction of generated cases using bizarre bytecode',
    )
    r.add_argument('--forcing-rate', type=float, default=0.15, help='sampled forcing rate on HIR cases')
    r.add_argument('--forcing-max-sites', type=int, default=4, help='max forced sites sampled per case')
    r.add_argument('--no-shrink', action='store_true', help='disable automatic shrinking of new findings')
    r.add_argument('--shrink-timeout', type=float, default=90.0, help='per-finding shrink timeout in seconds')
    r.add_argument('--status-interval', type=float, default=5.0, help='status print interval in seconds')
    r.add_argument('--quiet', action='store_true', help='suppress periodic status output')
    r.set_defaults(func=_cmd_run)

    ss = sub.add_parser('session', help='run long-lived shared-process session fuzzing with polluters')
    ss.add_argument('--out', required=True, help='output directory for findings and session transcripts')
    ss.add_argument('--modes', default='hir,hir-reclaim', help='comma-separated modes (default: hir,hir-reclaim)')
    ss.add_argument('--profiles', default='', help='comma-separated source profile filter')
    ss.add_argument('--jobs', type=int, default=2, help='parallel session worker slots (default: 2)')
    ss.add_argument('--sessions', type=int, default=None, help='stop after N sessions')
    ss.add_argument('--seconds', type=float, default=None, help='stop after S seconds')
    ss.add_argument('--steps', type=int, default=24, help='interleaved polluter+target steps per session')
    ss.add_argument('--polluter-rate', type=float, default=0.35, help='fraction of steps running polluter scripts')
    ss.add_argument('--ast-transform-rate', type=float, default=0.40, help='AST transform probability on targets')
    ss.add_argument('--seed', type=int, default=0, help='base RNG seed')
    ss.add_argument('--timeout', type=float, default=60.0, help='per-step timeout in seconds')
    ss.add_argument('--refcount-calls', type=int, default=4, help='refcount probe repeat calls')
    ss.add_argument('--threads', action='store_true', help='enable MT chaos inside session steps')
    ss.add_argument('--forcing', action='store_true', help='enable forced-deopt checks inside session steps')
    ss.add_argument('--status-interval', type=float, default=5.0)
    ss.add_argument('--quiet', action='store_true')
    ss.set_defaults(func=_cmd_session)

    om = sub.add_parser('oom', help='run _testcapi.set_nomemory allocation-failure fault-injection scenarios')
    om.add_argument('--out', default=None, help='optional output directory for OOM findings')
    om.add_argument('--scenarios', default='', help='comma-separated OOM scenario names (default: all)')
    om.add_argument('--max-k', type=int, default=None, help='override max allocation index k per scenario')
    om.add_argument('--jobs', type=int, default=4, help='parallel subprocesses (default: 4)')
    om.add_argument('--timeout', type=float, default=25.0, help='per-probe subprocess timeout in seconds')
    om.add_argument('--watchdog', type=float, default=8.0, help='in-process faulthandler watchdog seconds')
    om.add_argument('--quiet', action='store_true')
    om.set_defaults(func=_cmd_oom)

    em = sub.add_parser('emi', help='run zero-dep Equivalence Modulo Inputs (EMI) metamorphic fuzzing')
    em.add_argument('--cases', type=int, default=10, help='number of EMI seed cases (default: 10)')
    em.add_argument('--seed', type=int, default=0, help='base RNG seed (default: 0)')
    em.add_argument('--profile', default='', help='optional source profile filter')
    em.add_argument('--mode', default='hir', help='engine mode (default: hir)')
    em.add_argument('--quiet', action='store_true')
    em.set_defaults(func=_cmd_emi)

    dm = sub.add_parser('dumpling', help='run DUMPLING-style mid-flight forced-deopt frame-state verification')
    dm.add_argument('--scenarios', default='', help='comma-separated scenario names (default: all)')
    dm.add_argument('--steps', type=int, default=8, help='loop steps per scenario (default: 8)')
    dm.add_argument('--mode', default='hir', help='engine mode (default: hir)')
    dm.add_argument('--quiet', action='store_true')
    dm.set_defaults(func=_cmd_dumpling)

    sf = sub.add_parser('stateful', help='run zero-dep rule-based stateful property machines with delta shrinking')
    sf.add_argument('--machines', default='', help='comma-separated machine names (default: all)')
    sf.add_argument('--examples', type=int, default=10, help='examples per machine (default: 10)')
    sf.add_argument('--steps', type=int, default=20, help='steps per example (default: 20)')
    sf.add_argument('--seed', type=int, default=1, help='base RNG seed (default: 1)')
    sf.add_argument('--no-shrink', action='store_true', help='disable ddmin trace shrinking')
    sf.add_argument('--quiet', action='store_true')
    sf.set_defaults(func=_cmd_stateful)

    rp = sub.add_parser('replay', help='replay a saved case.json or finding directory')
    rp.add_argument('target', help='path to finding directory or case.json')
    rp.add_argument('--mode', default=None, help='override engine mode (default: from meta.json or hir)')
    rp.add_argument('--forcing', action='store_true')
    rp.add_argument('--cross-arch', action='store_true')
    rp.add_argument('--threads', action='store_true')
    rp.add_argument('--depth-sweep', action='store_true')
    rp.add_argument('--pass-oracle', action='store_true')
    rp.add_argument('--timeout', type=float, default=45.0)
    rp.add_argument('--refcount-calls', type=int, default=8)
    rp.set_defaults(func=_cmd_replay)

    sk = sub.add_parser('shrink', help='minimize a saved finding or case.json')
    sk.add_argument('target', help='path to finding directory or case.json')
    sk.add_argument('--mode', default=None, help='override engine mode')
    sk.add_argument('--forcing', action='store_true')
    sk.add_argument('--cross-arch', action='store_true')
    sk.add_argument('--depth-sweep', action='store_true')
    sk.add_argument('--pass-oracle', action='store_true')
    sk.add_argument('--out', default=None, help='output path for minimized.py')
    sk.add_argument('--timeout', type=float, default=120.0, help='total shrink budget in seconds')
    sk.add_argument('--case-timeout', type=float, default=30.0)
    sk.add_argument('--refcount-calls', type=int, default=8)
    sk.set_defaults(func=_cmd_shrink)

    sh = sub.add_parser('show', help='print a generated case for a seed/profile')
    sh.add_argument('--seed', type=int, default=0)
    sh.add_argument('--profile', default=None)
    sh.set_defaults(func=_cmd_show)

    st = sub.add_parser('stats', help='inspect campaign stats and findings summary')
    st.add_argument('out_dir', help='campaign output directory')
    st.set_defaults(func=_cmd_stats)

    ls = sub.add_parser('list', help='list available engine modes and profiles')
    ls.set_defaults(func=_cmd_list)

    return p


def main(argv: ta.Sequence[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(list(argv) if argv is not None else None)
    return int(args.func(args))


if __name__ == '__main__':
    raise SystemExit(main())
