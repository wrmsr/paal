"""
Offline self-compilation harness for paal's own codebase (docs/91).

Compiles every code object in paal's compiler packages (default: paal/{hir,qbe,asm,mir}) through the full HIR -> MIR ->
qbe IL records -> asm pipeline WITHOUT installing the runtime, without eval-frame hooks, without profiling, and without
allocating or executing native code.

Reports:
  - compiled vs refused counts and refusal census (any unexpected compiler error fails loudly)
  - per-package totals (functions, bytecode bytes, machine code bytes, compile time)
  - per-stage wall-clock timing breakdown (decode, lift, hir_passes, lower, legalize, records, qbe+asm)
  - slowest functions, largest emitted code blobs, and largest QBE stack frames
  - static `Generic` and `Leaf` opcode histograms across paal's own code (pointing to self-acceleration targets)

Examples:
    .venv/bin/python x/selfcompile.py
    .venv/bin/python x/selfcompile.py --arch both --jobs 16
    .venv/bin/python x/selfcompile.py --pkg paal/qbe paal/asm --top 20
    .venv/bin/python x/selfcompile.py --filter isel --arch amd64
"""
import argparse
import collections
import concurrent.futures as cf
import dataclasses as dc
import os
import sys
import time
import types
import typing as ta

from paal import _rt
from paal.asm.arches import Arch
from paal.bytecode.decoding import UnsupportedError
from paal.bytecode.decoding import decode
from paal.bytecode.naming import sym_name
from paal.codeinfo import CodeInfo
from paal.cpy.pipeline import legalize
from paal.hir.ir.ops import Generic
from paal.hir.ir.ops import Leaf
from paal.hir.ir.verifying import verify
from paal.hir.lifting.errors import HirUnsupportedError
from paal.hir.lifting.lifter import LiftCallbacks
from paal.hir.lifting.lifter import LiftEnvironment
from paal.hir.lifting.lifter import LiftFeedback
from paal.hir.lifting.lifter import LiftTarget
from paal.hir.lifting.lifter import lift
from paal.hir.lowering import generic
from paal.hir.lowering.inputs import LowerTarget
from paal.hir.lowering.mirlowering import Lowerer
from paal.hir.passes.pipelines import default_passes
from paal.hir.profiling.profile import EmptyProfile
from paal.hir.runtime.compiling import INLINE_REFCOUNTS
from paal.mir.render import render_records
from paal.mir.stage import module_code
from paal.qbe import driver as qbe_driver
from paal.qbe.arch.amd64 import targ as amd64_targ
from paal.qbe.arch.arm64 import targ as arm64_targ
from paal.qbe.emit.asm import AsmOut
from paal.qbe.frontend import il as qbe_il
from paal.qbe.ir.options import CompileOptions
from paal.symbols import SymbolTable
from paal.utils import check


##


DEFAULT_PKGS: tuple[str, ...] = (
    'paal/hir',
    'paal/qbe',
    'paal/asm',
    'paal/mir',
)

_TARGETS = {
    'amd64': (amd64_targ.t_amd64_sysv, Arch.AMD64),
    'arm64': (arm64_targ.t_arm64, Arch.ARM64),
}


@dc.dataclass(frozen=True)
class ArchStats:
    seconds: float
    code_bytes: int
    qbe_slots: int
    qbe_nblk: int
    qbe_ntmp: int


@dc.dataclass(frozen=True)
class CodeResult:
    pkg: str
    relpath: str
    qualname: str
    lineno: int
    bytecode_bytes: int
    status: str  # 'ok' | 'refused' | 'error'
    reason: str = ''
    detail: str = ''
    t_decode: float = 0.0
    t_lift: float = 0.0
    t_passes: float = 0.0
    t_lower: float = 0.0
    t_legalize: float = 0.0
    t_records: float = 0.0
    hir_blocks: int = 0
    hir_ops: int = 0
    typed_ops: int = 0
    generic_ops: int = 0
    leaf_ops: int = 0
    mir_blocks: int = 0
    mir_insts: int = 0
    record_count: int = 0
    generic_counts: tuple[tuple[str, int], ...] = ()
    leaf_counts: tuple[tuple[str, int], ...] = ()
    arch_stats: tuple[tuple[str, ArchStats], ...] = ()

    @property
    def total_seconds(self) -> float:
        return (
            self.t_decode + self.t_lift + self.t_passes + self.t_lower + self.t_legalize + self.t_records +
            sum(st.seconds for _, st in self.arch_stats)
        )


def _walk_codes(
        root: types.CodeType,
        *,
        include_modules: bool,
) -> list[types.CodeType]:
    out: list[types.CodeType] = []
    stack = [root]
    while stack:
        co = stack.pop()
        if include_modules or co.co_name != '<module>':
            out.append(co)
        # Preserve source order by reversing children onto the stack.
        children = [c for c in co.co_consts if isinstance(c, types.CodeType)]
        stack.extend(reversed(children))
    return out


def discover_files(
        repo_root: str,
        pkgs: ta.Sequence[str],
        *,
        include_tests: bool = False,
) -> list[tuple[str, str]]:
    """Return sorted ``(pkg_label, relpath)`` pairs for every ``.py`` file under ``pkgs``."""

    found: list[tuple[str, str]] = []
    for pkg in pkgs:
        pkg_clean = pkg.rstrip('/')
        pkg_label = pkg_clean.split('/')[-1]
        base = os.path.join(repo_root, pkg_clean)
        if not os.path.isdir(base):
            raise SystemExit(f'package directory not found: {base}')
        for dp, dns, fns in os.walk(base):
            dns[:] = sorted(d for d in dns if d != '__pycache__' and (include_tests or d != 'tests'))
            for fn in sorted(fns):
                if not fn.endswith('.py'):
                    continue
                if not include_tests and fn.startswith('test_'):
                    continue
                full = os.path.join(dp, fn)
                found.append((pkg_label, os.path.relpath(full, repo_root)))
    found.sort()
    return found


def _compile_backend(records: list[qbe_il.Record], arch: str) -> ArchStats:
    targ_fn, asm_arch = _TARGETS[arch]
    targ = targ_fn()

    captured = [0, 0, 0]  # [slot, nblk, ntmp]
    orig_emit = check.not_none(targ.asmemitfn)

    def wrapped_emit(
            fn: ta.Any,
            t_: ta.Any,
            strings: ta.Any,
            emit_state: ta.Any,
            out: AsmOut,
            options: CompileOptions,
            stackmap_sink: ta.Any,
            check_abort: ta.Any,
    ) -> None:
        captured[0] = fn.slot
        captured[1] = fn.nblk
        captured[2] = len(fn.tmp)
        orig_emit(fn, t_, strings, emit_state, out, options, stackmap_sink, check_abort)

    wrapped_targ = dc.replace(targ, asmemitfn=wrapped_emit)
    opts = CompileOptions(ssa_input=True, comments=False, textonly=True)
    t0 = time.perf_counter()
    out = AsmOut(asm_arch)
    drv = qbe_driver.Driver(wrapped_targ, None, asm=out, options=opts)
    drv.build(records, '<selfcompile>')
    code_bytes = len(module_code(out.finish(wrapped_targ, drv.emit_state, options=opts)))
    elapsed = time.perf_counter() - t0
    return ArchStats(
        seconds=elapsed,
        code_bytes=code_bytes,
        qbe_slots=captured[0],
        qbe_nblk=captured[1],
        qbe_ntmp=captured[2],
    )


def _compile_one_code(
        pkg: str,
        relpath: str,
        code: types.CodeType,
        *,
        helpers: SymbolTable,
        arches: tuple[str, ...],
        inline_refcounts: ta.Any,
        speculates: bool,
) -> CodeResult:
    qualname = code.co_qualname
    lineno = code.co_firstlineno
    bc_len = len(code.co_code)

    try:
        ci = CodeInfo.from_raw(_rt.get_code_info(code))

        t0 = time.perf_counter()
        decoded = decode(code, refuse_instrumented=True)
        t_decode = time.perf_counter() - t0

        t0 = time.perf_counter()
        graph = lift(
            LiftTarget(code=code, decoded=decoded, nlocalsplus=ci.nlocalsplus),
            LiftFeedback(profile=EmptyProfile()),
            LiftEnvironment(speculates=speculates),
            LiftCallbacks(runnable=generic.supported, calls_python=generic.runs_a_call),
        )
        t_lift = time.perf_counter() - t0

        t0 = time.perf_counter()
        verify(graph)
        for p in default_passes():
            if p.run(graph):
                verify(graph)
        t_passes = time.perf_counter() - t0

        blocks = list(graph.reachable())
        gen_c: collections.Counter[str] = collections.Counter()
        leaf_c: collections.Counter[str] = collections.Counter()
        hir_ops = 0
        typed_ops = 0
        for blk in blocks:
            for op in blk.ops:
                hir_ops += 1
                if isinstance(op, Generic):
                    gen_c[op.instr.opinfo.name] += 1
                elif isinstance(op, Leaf):
                    leaf_c[op.instr.opinfo.name] += 1
                    typed_ops += 1
                elif op.rep is not None:
                    typed_ops += 1

        t0 = time.perf_counter()
        lowerer = Lowerer(LowerTarget(graph=graph, code=code, helpers=helpers, name=sym_name(code, 'self')))
        ir = lowerer.lower()
        t_lower = time.perf_counter() - t0

        t0 = time.perf_counter()
        mir = legalize(ir, helpers, inline_refcounts=inline_refcounts)
        t_legalize = time.perf_counter() - t0

        mir_blocks = len(mir.blocks)
        mir_insts = sum(len(b.insts) for b in mir.blocks)

        t0 = time.perf_counter()
        records = render_records(mir)
        t_records = time.perf_counter() - t0

        arch_out: list[tuple[str, ArchStats]] = []
        for arch in arches:
            arch_out.append((arch, _compile_backend(records, arch)))

        return CodeResult(
            pkg=pkg,
            relpath=relpath,
            qualname=qualname,
            lineno=lineno,
            bytecode_bytes=bc_len,
            status='ok',
            t_decode=t_decode,
            t_lift=t_lift,
            t_passes=t_passes,
            t_lower=t_lower,
            t_legalize=t_legalize,
            t_records=t_records,
            hir_blocks=len(blocks),
            hir_ops=hir_ops,
            typed_ops=typed_ops,
            generic_ops=sum(gen_c.values()),
            leaf_ops=sum(leaf_c.values()),
            mir_blocks=mir_blocks,
            mir_insts=mir_insts,
            record_count=len(records),
            generic_counts=tuple(gen_c.items()),
            leaf_counts=tuple(leaf_c.items()),
            arch_stats=tuple(arch_out),
        )
    except (UnsupportedError, HirUnsupportedError) as e:
        return CodeResult(
            pkg=pkg,
            relpath=relpath,
            qualname=qualname,
            lineno=lineno,
            bytecode_bytes=bc_len,
            status='refused',
            reason=e.reason,
            detail=e.detail,
        )
    except Exception as e:  # noqa: BLE001
        return CodeResult(
            pkg=pkg,
            relpath=relpath,
            qualname=qualname,
            lineno=lineno,
            bytecode_bytes=bc_len,
            status='error',
            reason=type(e).__name__,
            detail=str(e),
        )


def _compile_file_task(
        task: tuple[str, str, str, tuple[str, ...], bool, str | None, ta.Any, bool],
) -> list[CodeResult]:
    repo_root, pkg, relpath, arches, include_modules, name_filter, inline_refcounts, speculates = task
    sys.setrecursionlimit(100000)
    full = os.path.join(repo_root, relpath)
    with open(full, encoding='utf-8') as f:
        src = f.read()
    mod_code = compile(src, relpath, 'exec')
    codes = _walk_codes(mod_code, include_modules=include_modules)
    if name_filter:
        codes = [c for c in codes if name_filter in c.co_qualname or name_filter in relpath]
    helpers = SymbolTable(_rt.get_helper_addrs())
    out = [
        _compile_one_code(
            pkg,
            relpath,
            co,
            helpers=helpers,
            arches=arches,
            inline_refcounts=inline_refcounts,
            speculates=speculates,
        )
        for co in codes
    ]
    check.state('paal.qbe.parse' not in sys.modules, 'qbe.parse unexpectedly imported during offline selfcompile')
    check.state('paal.asm.text.parsing' not in sys.modules, 'asm.text.parsing unexpectedly imported')
    return out


def _print_report(
        results: list[CodeResult],
        arches: tuple[str, ...],
        wall_s: float,
        top_n: int,
) -> int:
    ok = [r for r in results if r.status == 'ok']
    refused = [r for r in results if r.status == 'refused']
    errors = [r for r in results if r.status == 'error']

    print(
        f'Self-compile offline census ({", ".join(arches)}): '
        f'{len(results)} code objects | {len(ok)} compiled ({100 * len(ok) / max(1, len(results)):.1f}%) | '
        f'{len(refused)} refused | {len(errors)} errors | wall {wall_s:.2f}s',
    )
    print()

    # 1. Per-package summary
    pkgs_seen = list(dict.fromkeys(r.pkg for r in results))
    arch_hdr = ''.join(f' {a + " KB":>10}' for a in arches)
    print('=== Per-package summary ===')
    print(f'{"pkg":<10} {"total":>6} {"ok":>6} {"ref":>5} {"err":>4} {"bc KB":>8}{arch_hdr} {"cpu s":>8}')
    for pkg in pkgs_seen:
        pr = [r for r in results if r.pkg == pkg]
        pok = [r for r in pr if r.status == 'ok']
        pref = [r for r in pr if r.status == 'refused']
        perr = [r for r in pr if r.status == 'error']
        bc_kb = sum(r.bytecode_bytes for r in pok) / 1024
        arch_cols = ''
        for a in arches:
            kb = sum(dict(r.arch_stats)[a].code_bytes for r in pok) / 1024
            arch_cols += f' {kb:10.1f}'
        cpu_s = sum(r.total_seconds for r in pok)
        print(
            f'{pkg:<10} {len(pr):6d} {len(pok):6d} {len(pref):5d} {len(perr):4d} {bc_kb:8.1f}{arch_cols} {cpu_s:8.2f}',
        )
    tot_bc = sum(r.bytecode_bytes for r in ok) / 1024
    tot_arch_cols = ''.join(
        f' {sum(dict(r.arch_stats)[a].code_bytes for r in ok) / 1024:10.1f}' for a in arches
    )
    tot_cpu = sum(r.total_seconds for r in ok)
    print('-' * (44 + 11 * len(arches) + 9))
    print(
        f'{"TOTAL":<10} {len(results):6d} {len(ok):6d} {len(refused):5d} {len(errors):4d} '
        f'{tot_bc:8.1f}{tot_arch_cols} {tot_cpu:8.2f}',
    )
    print()

    # 2. Refusal census
    if refused:
        print('=== Refusal census ===')
        by_reason: dict[str, list[CodeResult]] = collections.defaultdict(list)
        for r in refused:
            key = f'{r.reason}: {r.detail}' if r.detail else r.reason
            by_reason[key].append(r)
        for reason, items in sorted(by_reason.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:top_n]:
            ex = f'{items[0].relpath}:{items[0].lineno} {items[0].qualname}'
            print(f'  {len(items):4d}  {reason:<42}  (e.g. {ex})')
        print()

    # 3. Errors (if any!)
    if errors:
        print('=== UNEXPECTED ERRORS ===')
        for r in errors[:top_n]:
            print(f'  {r.relpath}:{r.lineno} {r.qualname}: {r.reason}: {r.detail}')
        print()

    if not ok:
        return 1 if errors else 0

    # 4. Per-stage timings
    stages: list[tuple[str, float]] = [
        ('decode', sum(r.t_decode for r in ok)),
        ('lift', sum(r.t_lift for r in ok)),
        ('hir_passes', sum(r.t_passes for r in ok)),
        ('lower', sum(r.t_lower for r in ok)),
        ('legalize', sum(r.t_legalize for r in ok)),
        ('records', sum(r.t_records for r in ok)),
    ]
    for a in arches:
        stages.append((f'qbe+asm[{a}]', sum(dict(r.arch_stats)[a].seconds for r in ok)))
    print('=== Per-stage CPU time ===')
    print(f'{"stage":<18} {"seconds":>9} {"share":>7} {"ms/fn":>8}')
    for name, sec in stages:
        print(f'{name:<18} {sec:9.3f} {100 * sec / max(1e-9, tot_cpu):6.1f}% {1000 * sec / len(ok):8.3f}')
    print()

    # 5. Top slowest functions
    prim = arches[0]
    print(f'=== Top {top_n} slowest functions (total CPU s across {", ".join(arches)}) ===')
    print(
        f'{"tot s":>7} {"front":>6} {"qbe":>6} {"bc":>5} {"hir":>5} {"mir":>6} '
        f'{"rec":>6} {prim + " B":>7} {"slotB":>6}  function',
    )
    for r in sorted(ok, key=lambda x: -x.total_seconds)[:top_n]:
        front = r.t_decode + r.t_lift + r.t_passes + r.t_lower + r.t_legalize + r.t_records
        qbe_s = sum(st.seconds for _, st in r.arch_stats)
        pst = dict(r.arch_stats)[prim]
        print(
            f'{r.total_seconds:7.3f} {front:6.3f} {qbe_s:6.3f} {r.bytecode_bytes:5d} {r.hir_ops:5d} '
            f'{r.mir_insts:6d} {r.record_count:6d} {pst.code_bytes:7d} {pst.qbe_slots * 4:6d}  '
            f'{r.relpath}:{r.lineno} {r.qualname}',
        )
    print()

    # 6. Top largest code & stack frame outliers (for primary arch)
    print(f'=== Top {top_n} largest stack frames ({prim}) ===')
    print(f'{"slotB":>7} {"codeB":>7} {"qbe_tmp":>8} {"qbe_blk":>8} {"hir":>6}  function')
    for r in sorted(ok, key=lambda x: -dict(x.arch_stats)[prim].qbe_slots)[:top_n]:
        pst = dict(r.arch_stats)[prim]
        print(
            f'{pst.qbe_slots * 4:7d} {pst.code_bytes:7d} {pst.qbe_ntmp:8d} {pst.qbe_nblk:8d} '
            f'{r.hir_ops:6d}  {r.relpath}:{r.lineno} {r.qualname}',
        )
    print()

    # 7. Static Generic & Leaf histograms
    gen_tot: collections.Counter[str] = collections.Counter()
    gen_fns: collections.Counter[str] = collections.Counter()
    leaf_tot: collections.Counter[str] = collections.Counter()
    leaf_fns: collections.Counter[str] = collections.Counter()
    for r in ok:
        for k, v in r.generic_counts:
            gen_tot[k] += v
            gen_fns[k] += 1
        for k, v in r.leaf_counts:
            leaf_tot[k] += v
            leaf_fns[k] += 1

    tot_typed = sum(r.typed_ops for r in ok)
    tot_gen = sum(r.generic_ops for r in ok)
    tot_leaf = sum(r.leaf_ops for r in ok)
    print(
        f'=== HIR op mix across {len(ok)} compiled functions: '
        f'{tot_typed} typed ({tot_leaf} Leaf), {tot_gen} Generic ===',
    )
    print(f'--- Top {top_n} Generic opcodes ---')
    print(f'  {"opcode":<30} {"sites":>7} {"funcs":>6}')
    for k, v in gen_tot.most_common(top_n):
        print(f'  {k:<30} {v:7d} {gen_fns[k]:6d}')
    print(f'--- Top {top_n} Leaf opcodes ---')
    print(f'  {"opcode":<30} {"sites":>7} {"funcs":>6}')
    for k, v in leaf_tot.most_common(top_n):
        print(f'  {k:<30} {v:7d} {leaf_fns[k]:6d}')

    return 1 if errors else 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description='Offline self-compilation harness for paal')
    ap.add_argument('--pkg', nargs='+', default=list(DEFAULT_PKGS), help='package directories relative to repo root')
    ap.add_argument('--arch', choices=('amd64', 'arm64', 'both'), default='both', help='target architecture(s)')
    ap.add_argument('--jobs', type=int, default=min(16, os.cpu_count() or 4), help='worker processes (1 = in-process)')
    ap.add_argument('--top', type=int, default=15, help='rows in outlier and histogram tables')
    ap.add_argument('--filter', default=None, help='only compile code objects matching this substring')
    ap.add_argument('--include-tests', action='store_true', help='include test files')
    ap.add_argument('--include-modules', action='store_true', help='include top-level <module> bodies')
    ap.add_argument('--entry-tier', action='store_true', help='compile without speculation (ENTRY-style)')
    ap.add_argument(
        '--inline-refcounts', default=INLINE_REFCOUNTS,
        help="refcount policy: 'hot' (default), 'loops', 'true', 'false'",
    )
    ns = ap.parse_args(argv)

    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
    arches = ('amd64', 'arm64') if ns.arch == 'both' else (ns.arch,)
    rc_policy: ta.Any = ns.inline_refcounts
    if rc_policy == 'true':
        rc_policy = True
    elif rc_policy == 'false':
        rc_policy = False

    files = discover_files(repo_root, ns.pkg, include_tests=ns.include_tests)
    tasks = [
        (repo_root, pkg, relpath, arches, ns.include_modules, ns.filter, rc_policy, not ns.entry_tier)
        for pkg, relpath in files
    ]

    t0 = time.perf_counter()
    results: list[CodeResult] = []
    if ns.jobs <= 1:
        for t in tasks:
            results.extend(_compile_file_task(t))
    else:
        with cf.ProcessPoolExecutor(max_workers=ns.jobs) as pool:
            for chunk in pool.map(_compile_file_task, tasks):
                results.extend(chunk)
    wall_s = time.perf_counter() - t0
    return _print_report(results, arches, wall_s, ns.top)


if __name__ == '__main__':
    sys.exit(main())
