"""
End-to-end out-of-tree CPython 3.15 build driver powered by `paal.tools.c`.

Creates a fresh temporary build directory (left in place after exit unless `--build-dir` is given), probes the host
toolchain into a `PlatformBundle`, runs `ref/cpython/configure` (free-threaded `--disable-gil` by default), extracts
the exact build steps via `make -n`, and executes the entire CPython bootstrap (`Programs/_freeze_module` -> frozen
bootstrap headers -> `_bootstrap_python` -> remaining frozen headers -> final `python` / `python.exe`) using
`paal.tools.c` for compilation, assembly, and pure-Python ELF/Mach-O linking.

Examples:
    ./python -m x.compilecpy
    ./python -m x.compilecpy --workers 8 --opt-level 2
    ./python -m x.compilecpy --with-gil
    ./python -m x.compilecpy --build-dir /tmp/paal-cpy-xyz --skip-configure
    ./python -m x.compilecpy --linker cc
"""
import argparse
import collections
import concurrent.futures as cf
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import tempfile
import time
import traceback
import typing as ta


_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from paal.asm.arches import Arch  # noqa: E402
from paal.asm.dialects import AsmDialect  # noqa: E402
from paal.asm.objfmts.elf.writing import ElfWriter  # noqa: E402
from paal.asm.objfmts.macho.writing import MachoWriter  # noqa: E402
from paal.asm.text.parsing import assemble_text  # noqa: E402
from paal.tools.c.args import DriverAction  # noqa: E402
from paal.tools.c.args import GccArgParser  # noqa: E402
from paal.tools.c.configs import CompileConfig  # noqa: E402
from paal.tools.c.configs import CrtMode  # noqa: E402
from paal.tools.c.configs import LinkConfig  # noqa: E402
from paal.tools.c.configs import OptimizeConfig  # noqa: E402
from paal.tools.c.configs import OutputKind  # noqa: E402
from paal.tools.c.configs import PlatformBundle  # noqa: E402
from paal.tools.c.configs import PreprocessConfig  # noqa: E402
from paal.tools.c.configs import SymbolVisibility  # noqa: E402
from paal.tools.c.configs import load_platform_bundle  # noqa: E402
from paal.tools.c.configs import save_platform_bundle  # noqa: E402
from paal.tools.c.driver import CompilerDriver  # noqa: E402
from paal.tools.c.driver import SourceInput  # noqa: E402
from paal.tools.c.link import LinkInput  # noqa: E402
from paal.tools.c.preprocess import NativePreprocessor  # noqa: E402
from paal.tools.c.probe import HostToolchainProber  # noqa: E402
from paal.tools.c.targets import ObjFormat  # noqa: E402
from paal.tools.c.targets import TargetOs  # noqa: E402
from paal.tools.c.vfs import HostFs  # noqa: E402
from paal.utils import dataclasses as dc  # noqa: E402


##
# Per-worker bundle cache (safe under macOS `spawn` and Linux `fork`).

_WORKER_BUNDLE_CACHE: dict[str, PlatformBundle] = {}


def _get_worker_bundle(bundle_path: str) -> PlatformBundle:
    b = _WORKER_BUNDLE_CACHE.get(bundle_path)
    if b is None:
        b = load_platform_bundle(bundle_path)
        _WORKER_BUNDLE_CACHE[bundle_path] = b
    return b


##
# Plan step types.


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class CompileStep:
    src: str
    obj: str
    rel_obj: str
    include_dirs: tuple[str, ...]
    quote_include_dirs: tuple[str, ...]
    system_include_dirs: tuple[str, ...]
    prelude_includes: tuple[str, ...]
    defines: tuple[tuple[str, str], ...]
    undefines: tuple[str, ...]
    is_asm: bool


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class LinkStep:
    output: str
    rel_output: str
    objects: tuple[str, ...]
    archives: tuple[str, ...]
    libraries: tuple[str, ...]
    raw_tokens: tuple[str, ...]


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class ExecStep:
    argv: tuple[str, ...]
    label: str


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class WriteFileStep:
    path: str
    content: str


@dc.dataclass(frozen=True, kw_only=True, slots=True)
class MkdirStep:
    paths: tuple[str, ...]


type PlanStep = CompileStep | LinkStep | ExecStep | WriteFileStep | MkdirStep


##
# Makefile and `make -n` parsing helpers.


def _read_makefile_vars(build_dir: str) -> dict[str, str]:
    makefile = os.path.join(build_dir, 'Makefile')
    out: dict[str, str] = {}
    with open(makefile, encoding='utf-8', errors='replace') as f:
        for line in f:
            m = re.match(r'^([A-Za-z0-9_]+)\s*=\s*(.*)$', line)
            if m:
                out[m.group(1)] = m.group(2).strip()
    return out


def _eval_backticks(cmd: str, *, cwd: str) -> str:
    def _repl(m: re.Match[str]) -> str:
        return subprocess.check_output(m.group(1), shell=True, cwd=cwd, text=True).strip()  # noqa: S602

    return re.sub(r'`([^`]+)`', _repl, cmd)


def _is_compiler_prog(prog: str, extra_cc_names: ta.AbstractSet[str]) -> bool:
    base = os.path.basename(prog)
    if base in extra_cc_names:
        return True
    if base in ('cc', 'gcc', 'clang', 'zig'):
        return True
    return bool(re.match(r'^(?:[a-z0-9_]+-)+(?:gcc|clang|cc)(?:-[0-9.]+)?$', base))


def _parse_make_plan(
        plan_text: str,
        *,
        build_dir: str,
        bundle: PlatformBundle,
        cc_names: ta.AbstractSet[str],
) -> list[PlanStep]:
    raw = re.sub(r'\\\n\s*', ' ', plan_text)
    arg_parser = GccArgParser(base_bundle=bundle, cwd=build_dir)
    steps: list[PlanStep] = []

    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith(('#', 'make:')) or re.match(r'^make\[\d+\]:', s):
            continue

        # Handle `echo "none" > ./pybuilddir.txt`.
        m_echo = re.match(r'^echo\s+["\']?([^"\'>]+)["\']?\s*>\s*(\S+)$', s)
        if m_echo:
            val = m_echo.group(1).strip()
            rel_p = m_echo.group(2).strip()
            abs_p = rel_p if os.path.isabs(rel_p) else os.path.normpath(os.path.join(build_dir, rel_p))
            steps.append(WriteFileStep(path=abs_p, content=val + '\n'))
            continue

        if '`' in s:
            s = _eval_backticks(s, cwd=build_dir)

        try:
            toks = shlex.split(s)
        except ValueError:
            continue
        if not toks:
            continue

        prog = toks[0]

        # Handle `mkdir -p ...` or `install -d ...`.
        if os.path.basename(prog) == 'mkdir':
            dirs = tuple(
                d if os.path.isabs(d) else os.path.normpath(os.path.join(build_dir, d))
                for d in toks[1:]
                if not d.startswith('-')
            )
            if dirs:
                steps.append(MkdirStep(paths=dirs))
            continue

        # Handle bootstrap freeze commands (`./Programs/_freeze_module ...`, `./_bootstrap_python ...`).
        prog_base = os.path.basename(prog)
        if prog_base in ('_freeze_module', '_bootstrap_python'):
            steps.append(ExecStep(argv=tuple(toks), label=f'{prog_base} {" ".join(toks[1:3])}'))
            continue

        # Handle C / asm compilation & executable linking lines.
        if _is_compiler_prog(prog, cc_names):
            parsed = arg_parser.parse_args(toks[1:], program=prog)
            if parsed.action is DriverAction.COMPILE_OBJ:
                src = parsed.source_files[0] if parsed.source_files else (
                    parsed.asm_files[0] if parsed.asm_files else ''
                )
                is_asm = bool(parsed.asm_files) and not parsed.source_files
                if not src or not parsed.output_path:
                    continue
                pp = parsed.compile_config.preprocess
                rel_obj = os.path.relpath(parsed.output_path, build_dir)
                steps.append(CompileStep(
                    src=src,
                    obj=parsed.output_path,
                    rel_obj=rel_obj,
                    include_dirs=pp.include_dirs,
                    quote_include_dirs=pp.quote_include_dirs,
                    system_include_dirs=pp.system_include_dirs,
                    prelude_includes=pp.prelude_includes,
                    defines=pp.defines,
                    undefines=pp.undefines,
                    is_asm=is_asm,
                ))
            elif parsed.output_path and (parsed.object_files or parsed.archive_files):
                rel_out = os.path.relpath(parsed.output_path, build_dir)
                steps.append(LinkStep(
                    output=parsed.output_path,
                    rel_output=rel_out,
                    objects=parsed.object_files,
                    archives=parsed.archive_files,
                    libraries=parsed.link_config.libraries,
                    raw_tokens=tuple(toks),
                ))

    return steps


##
# Compilation & assembly worker (top-level picklable for macOS `spawn`).


def _make_optimize_config(opt_level: int) -> OptimizeConfig:
    if opt_level <= 0:
        return OptimizeConfig(
            level=1,
            inline=False,
            fold_constants=False,
            simplify_cfg=True,
            rotate_loops=False,
            unroll=False,
            dce=False,
            strip_dead_globals=True,
            expand_libc_builtins=False,
            qbe_fast=True,
        )
    return OptimizeConfig(
        level=opt_level,
        inline=True,
        fold_constants=True,
        simplify_cfg=True,
        rotate_loops=True,
        unroll=opt_level >= 2,
        dce=True,
        strip_dead_globals=True,
        expand_libc_builtins=True,
    )


def _assemble_dot_s(bundle: PlatformBundle, step: CompileStep) -> bytes:
    vfs = HostFs()
    src_text = vfs.read_text(step.src)
    pp_cfg = PreprocessConfig(
        include_dirs=step.include_dirs,
        quote_include_dirs=step.quote_include_dirs,
        system_include_dirs=step.system_include_dirs,
        prelude_includes=step.prelude_includes,
        defines=step.defines,
        undefines=step.undefines,
        include_builtin_headers=True,
        gnu_compat_shims=False,
    )
    pp_res = NativePreprocessor().preprocess(
        src_text,
        filename=step.src,
        target=bundle.target,
        config=pp_cfg,
        vfs=vfs,
    )
    arch = bundle.target.arch
    asm_lines: list[str] = []
    for ln in pp_res.source.splitlines():
        s = ln.strip()
        if not s or s.startswith(('#', '//')) or '.note.GNU-stack' in s:
            continue
        if arch is Arch.AMD64:
            # Normalize unsuffixed GAS 64-bit mnemonics to explicit AT&T suffixes expected by `paal.asm`.
            s = re.sub(r'^(push|pop|mov|call)(\s+.*%r)', r'\1q\2', s)
        asm_lines.append(s)
    asm_src = '\n'.join(asm_lines) + '\n'
    is_elf = bundle.target.obj_format is ObjFormat.ELF
    mod = assemble_text(asm_src, arch, dialect=AsmDialect.ELF if is_elf else AsmDialect.MACHO)
    return ElfWriter(arch).write(mod) if is_elf else MachoWriter(arch).write(mod)


def _compile_unit_worker(payload: dict[str, ta.Any]) -> dict[str, ta.Any]:
    step = CompileStep(**payload['step'])
    bundle_path: str = payload['bundle_path']
    opt_level: int = payload['opt_level']
    force: bool = payload['force']
    debug_info: bool = payload['debug_info']
    pic: bool = payload['pic']

    t0 = time.perf_counter()
    try:
        if not force and os.path.exists(step.obj):
            return {'rel': step.rel_obj, 'ok': True, 'cached': True, 'dt': 0.0, 'size': os.path.getsize(step.obj)}

        bundle = _get_worker_bundle(bundle_path)
        if step.is_asm:
            obj_bytes = _assemble_dot_s(bundle, step)
        else:
            vfs = HostFs()
            src_text = vfs.read_text(step.src)
            pp_cfg = PreprocessConfig(
                include_dirs=step.include_dirs,
                quote_include_dirs=step.quote_include_dirs,
                system_include_dirs=step.system_include_dirs,
                prelude_includes=step.prelude_includes,
                defines=step.defines,
                undefines=step.undefines,
                include_builtin_headers=True,
                gnu_compat_shims=False,
            )
            cfg = CompileConfig(
                target=bundle.target,
                preprocess=pp_cfg,
                optimize=_make_optimize_config(opt_level),
                default_visibility=SymbolVisibility.DEFAULT,
                debug_info=debug_info,
                pic=pic,
            )
            res = CompilerDriver().compile_unit(
                SourceInput(filename=step.src, source=src_text),
                config=cfg,
                vfs=vfs,
            )
            obj_bytes = res.object_bytes

        os.makedirs(os.path.dirname(step.obj), exist_ok=True)
        with open(step.obj, 'wb') as f:
            f.write(obj_bytes)
        return {
            'rel': step.rel_obj,
            'ok': True,
            'cached': False,
            'dt': time.perf_counter() - t0,
            'size': len(obj_bytes),
        }
    except Exception as exc:  # noqa: BLE001
        return {
            'rel': step.rel_obj,
            'src': step.src,
            'ok': False,
            'dt': time.perf_counter() - t0,
            'err_type': type(exc).__name__,
            'err': str(exc),
            'tb': traceback.format_exc(),
        }


def _step_to_dict(step: CompileStep) -> dict[str, ta.Any]:
    return {
        'src': step.src,
        'obj': step.obj,
        'rel_obj': step.rel_obj,
        'include_dirs': step.include_dirs,
        'quote_include_dirs': step.quote_include_dirs,
        'system_include_dirs': step.system_include_dirs,
        'prelude_includes': step.prelude_includes,
        'defines': step.defines,
        'undefines': step.undefines,
        'is_asm': step.is_asm,
    }


def _normalize_err(err_type: str, msg: str) -> str:
    s = re.sub(r'/[^\s:]+:\d+(?::\d+)?:?', '<loc>:', msg)
    s = re.sub(r'line \d+, col \d+', 'line N, col N', s)
    s = re.sub(r"'[^']{1,60}'", "'X'", s)
    if len(s) > 140:
        s = s[:140] + '...'
    return f'{err_type}: {s}'


def _compile_batch(
        steps: ta.Sequence[CompileStep],
        *,
        bundle_path: str,
        build_dir: str,
        workers: int,
        opt_level: int,
        force: bool,
        debug_info: bool,
        pic: bool = False,
        label: str = 'compile',
) -> None:
    # Deduplicate by output object path (preserving last definition).
    dedup: dict[str, CompileStep] = {}
    for st in steps:
        dedup[st.obj] = st
    unique = list(dedup.values())
    if not unique:
        return

    print(f'[{label}] compiling {len(unique)} unit(s) with {workers} worker(s) (opt={opt_level})...', flush=True)
    t0 = time.perf_counter()
    payloads = [
        {
            'step': _step_to_dict(st),
            'bundle_path': bundle_path,
            'opt_level': opt_level,
            'force': force,
            'debug_info': debug_info,
            'pic': pic,
        }
        for st in unique
    ]

    results: list[dict[str, ta.Any]] = []
    if workers <= 1 or len(payloads) == 1:
        for p in payloads:
            r = _compile_unit_worker(p)
            results.append(r)
            if not r['ok']:
                print(f'  FAIL {r["rel"]}: {r["err_type"]}: {r["err"][:200]}', flush=True)
    else:
        # Ensure spawned child workers (macOS default) can import `paal` cleanly.
        py_path = os.environ.get('PYTHONPATH', '')
        if _REPO_ROOT not in py_path.split(os.pathsep):
            os.environ['PYTHONPATH'] = _REPO_ROOT + (os.pathsep + py_path if py_path else '')
        done_count = 0
        fail_count = 0
        step_interval = max(1, len(payloads) // 10)
        with cf.ProcessPoolExecutor(max_workers=workers) as ex:
            futs = [ex.submit(_compile_unit_worker, p) for p in payloads]
            for fut in cf.as_completed(futs):
                r = fut.result()
                results.append(r)
                done_count += 1
                if not r['ok']:
                    fail_count += 1
                    print(f'  FAIL {r["rel"]}: {r["err_type"]}: {r["err"][:200]}', flush=True)
                elif done_count % step_interval == 0 or done_count == len(payloads):
                    print(
                        f'  [{done_count:3d}/{len(payloads)}] {time.perf_counter() - t0:6.1f}s '
                        f'(last: {r["rel"]}, fails={fail_count})',
                        flush=True,
                    )

    ok = [r for r in results if r['ok']]
    bad = [r for r in results if not r['ok']]
    dt = time.perf_counter() - t0
    cached = sum(1 for r in ok if r.get('cached'))
    print(f'[{label}] done in {dt:.1f}s: {len(ok)}/{len(results)} OK ({cached} cached), {len(bad)} FAILED', flush=True)
    slowest = sorted((r for r in ok if not r.get('cached')), key=lambda r: -r['dt'])[:5]
    for s in slowest:
        print(f'  slowest: {s["rel"]:42s} {s["dt"]:6.2f}s ({s.get("size", 0):,} B)', flush=True)

    if bad:
        clusters: dict[str, list[dict[str, ta.Any]]] = collections.defaultdict(list)
        for r in bad:
            clusters[_normalize_err(r['err_type'], r['err'])].append(r)
        print('Failure summary:', flush=True)
        for k, items in sorted(clusters.items(), key=lambda kv: -len(kv[1]))[:20]:
            sample = items[0]
            print(f'  [{len(items):3d}] {k}', flush=True)
            print(f'        e.g. {sample["rel"]}: {sample["err"][:240]}', flush=True)
        report_path = os.path.join(build_dir, f'compile_failures_{label}.json')
        with open(report_path, 'w', encoding='utf-8') as f:
            json.dump({'ok': len(ok), 'failed': len(bad), 'failures': bad}, f, indent=2)
        raise RuntimeError(f'{len(bad)} unit(s) failed during {label}; details written to {report_path}')


def _link_executable(
        step: LinkStep,
        *,
        bundle: PlatformBundle,
        build_dir: str,
        linker_mode: str,
        cc: str,
        export_dynamic: bool,
) -> None:
    t0 = time.perf_counter()
    os.makedirs(os.path.dirname(step.output), exist_ok=True)

    if linker_mode == 'cc':
        cmd = [cc, *step.raw_tokens[1:]]
        subprocess.run(cmd, cwd=build_dir, check=True)
        sz = os.path.getsize(step.output)
        print(f'[link/cc] {step.rel_output} ({sz:,} B) in {time.perf_counter() - t0:.2f}s', flush=True)
        return

    all_inputs: list[LinkInput] = []
    for obj_p in (*step.objects, *step.archives):
        if not os.path.exists(obj_p):
            raise RuntimeError(f'missing link input object for {step.rel_output}: {obj_p}')
        with open(obj_p, 'rb') as f:
            all_inputs.append(LinkInput(name=os.path.basename(obj_p), raw_bytes=f.read()))

    base_link = bundle.effective_link
    if bundle.target.obj_format is ObjFormat.ELF:
        libs = tuple(dict.fromkeys(['c', 'm', 'dl', *(l for l in step.libraries if l not in ('c', 'm', 'dl'))]))
        link_cfg = dc.replace(
            base_link,
            output_kind=OutputKind.EXECUTABLE,
            libraries=libs,
            entry_symbol='_start',
            export_dynamic=export_dynamic,
        )
    else:
        link_cfg = dc.replace(
            base_link,
            output_kind=OutputKind.EXECUTABLE,
            libraries=('System',),
            export_dynamic=export_dynamic,
        )

    out = CompilerDriver().link_units(all_inputs, config=link_cfg, vfs=HostFs())
    with open(step.output, 'wb') as f:
        f.write(out.data)
    os.chmod(step.output, os.stat(step.output).st_mode | stat.S_IXUSR)
    print(
        f'[link/native] {step.rel_output} ({len(out.data):,} B, {len(all_inputs)} objs) '
        f'in {time.perf_counter() - t0:.2f}s',
        flush=True,
    )


##
# Optional shared stdlib extension build.

_DEFAULT_SHAREDMODS: frozenset[str] = frozenset({
    'array', '_bisect', '_csv', '_heapq', '_json', '_math_integer', '_pickle', '_random', '_struct',
    'binascii', 'zlib', 'unicodedata', 'fcntl', 'grp', 'mmap', '_posixsubprocess', 'resource',
    'select', '_socket', 'termios', 'math', 'cmath',
})


def _build_sharedmods(
        *,
        build_dir: str,
        bundle: PlatformBundle,
        bundle_path: str,
        cc: str,
        cc_names: ta.AbstractSet[str],
        workers: int,
        opt_level: int,
        force: bool,
        debug_info: bool,
        linker_mode: str,
) -> None:
    print('\n=== Stage 3: shared extension modules ===', flush=True)
    plan_proc = subprocess.run(
        ['make', '-n', 'sharedmods'],
        cwd=build_dir,
        capture_output=True,
        text=True,
        check=True,
    )
    plan_path = os.path.join(build_dir, 'sharedmods_plan.txt')
    with open(plan_path, 'w', encoding='utf-8') as f:
        f.write(plan_proc.stdout)

    raw = re.sub(r'\\\n\s*', ' ', plan_proc.stdout)
    arg_parser = GccArgParser(base_bundle=bundle, cwd=build_dir)
    compile_by_obj: dict[str, CompileStep] = {}
    mod_links: list[tuple[str, str, tuple[str, ...], tuple[str, ...], tuple[str, ...]]] = []

    for line in raw.splitlines():
        s = line.strip()
        if not s or s.startswith('#'):
            continue
        try:
            toks = shlex.split(s)
        except ValueError:
            continue
        if not toks or not _is_compiler_prog(toks[0], cc_names):
            continue
        parsed = arg_parser.parse_args(toks[1:], program=toks[0])
        if parsed.action is DriverAction.COMPILE_OBJ and parsed.source_files and parsed.output_path:
            pp = parsed.compile_config.preprocess
            compile_by_obj[parsed.output_path] = CompileStep(
                src=parsed.source_files[0],
                obj=parsed.output_path,
                rel_obj=os.path.relpath(parsed.output_path, build_dir),
                include_dirs=pp.include_dirs,
                quote_include_dirs=pp.quote_include_dirs,
                system_include_dirs=pp.system_include_dirs,
                prelude_includes=pp.prelude_includes,
                defines=pp.defines,
                undefines=pp.undefines,
                is_asm=False,
            )
        elif parsed.link_config.output_kind is OutputKind.SHARED_LIB and parsed.output_path and parsed.object_files:
            mod_name = os.path.basename(parsed.output_path).split('.', 1)[0]
            if mod_name in _DEFAULT_SHAREDMODS:
                mod_links.append((
                    mod_name,
                    parsed.output_path,
                    parsed.object_files,
                    parsed.link_config.libraries,
                    tuple(toks),
                ))

    if not mod_links:
        print('[sharedmods] no matching shared modules found in make -n sharedmods', flush=True)
        return

    needed_steps = [compile_by_obj[o] for _, _, objs, _, _ in mod_links for o in objs if o in compile_by_obj]
    # Compile individually tolerant of single-module failures (e.g. long double in math/cmath on Linux).
    print(f'[sharedmods] compiling {len(needed_steps)} extension TU(s) across {len(mod_links)} modules...', flush=True)
    py_path = os.environ.get('PYTHONPATH', '')
    if _REPO_ROOT not in py_path.split(os.pathsep):
        os.environ['PYTHONPATH'] = _REPO_ROOT + (os.pathsep + py_path if py_path else '')
    payloads = [
        {
            'step': _step_to_dict(st),
            'bundle_path': bundle_path,
            'opt_level': opt_level,
            'force': force,
            'debug_info': debug_info,
            'pic': True,
        }
        for st in needed_steps
    ]
    failed_objs: dict[str, str] = {}
    with cf.ProcessPoolExecutor(max_workers=workers) as ex:
        for r in ex.map(_compile_unit_worker, payloads):
            if not r['ok']:
                failed_objs[os.path.normpath(os.path.join(build_dir, r['rel']))] = f'{r["err_type"]}: {r["err"]}'

    use_cc_for_so = (linker_mode == 'cc') or (bundle.target.os is TargetOs.DARWIN)
    if bundle.target.os is TargetOs.DARWIN and linker_mode == 'native':
        print(
            '[sharedmods] note: Darwin extension .so linking uses host cc (-undefined dynamic_lookup); '
            'all .o files are still compiled by paal.tools.c',
            flush=True,
        )

    ok_mods = 0
    for mod_name, out_so, objs, libs, raw_toks in mod_links:
        bad = [failed_objs[o] for o in objs if o in failed_objs]
        if bad:
            print(f'  [SKIP] {mod_name:18s} {bad[0][:100]}', flush=True)
            continue
        os.makedirs(os.path.dirname(out_so), exist_ok=True)
        try:
            if use_cc_for_so:
                subprocess.run([cc, *raw_toks[1:]], cwd=build_dir, check=True)
            else:
                link_inputs: list[LinkInput] = []
                for o in objs:
                    with open(o, 'rb') as f:
                        link_inputs.append(LinkInput(name=os.path.basename(o), raw_bytes=f.read()))
                base_link = bundle.effective_link
                link_cfg = LinkConfig(
                    target=bundle.target,
                    output_kind=OutputKind.SHARED_LIB,
                    library_dirs=base_link.library_dirs,
                    libraries=tuple(dict.fromkeys(['c', *libs])),
                    crt_mode=CrtMode.NONE,
                    soname=os.path.basename(out_so),
                    allow_undefined=True,
                )
                linked = CompilerDriver().link_units(link_inputs, config=link_cfg, vfs=HostFs())
                with open(out_so, 'wb') as f:
                    f.write(linked.data)
            ok_mods += 1
            print(f'  [OK  ] {mod_name:18s} {os.path.getsize(out_so):,} B', flush=True)
        except Exception as exc:  # noqa: BLE001
            print(f'  [FAIL] {mod_name:18s} {type(exc).__name__}: {exc}', flush=True)
    print(f'[sharedmods] built {ok_mods}/{len(mod_links)} extension modules', flush=True)


##
# Main driver.


def _parse_define_arg(raw: str) -> tuple[str, str]:
    if '=' in raw:
        k, v = raw.split('=', 1)
        return k, v
    return raw, '1'


def _run_configure(
        *,
        src_dir: str,
        build_dir: str,
        cc: str,
        with_gil: bool,
        extra_args: ta.Sequence[str],
) -> None:
    configure_sh = os.path.join(src_dir, 'configure')
    if not os.path.isfile(configure_sh):
        raise RuntimeError(f'CPython configure script not found at {configure_sh!r}')

    cmd = [
        configure_sh,
        '--disable-test-modules',
        '--with-ensurepip=no',
        '--without-computed-gotos',
        '--without-tail-call-interp',
        # Disable GCC/Clang-specific extensions probed against host `cc` that `paal.tools.c` does not expose.
        'ac_cv_type___uint128_t=no',
        'ac_cv_efficient_builtin_shufflevector=no',
        'ac_cv_have_libgcc_eh_frame_registration=no',
        'ac_cv_gcc_asm_for_x87=no',
        'ac_cv_gcc_asm_for_x64=no',
    ]
    if not with_gil:
        cmd.append('--disable-gil')
    cmd.extend(extra_args)

    env = dict(os.environ)
    env.setdefault('CC', cc)
    log_path = os.path.join(build_dir, 'configure.log')
    print(f'[configure] running {" ".join(cmd)} (log: {log_path})', flush=True)
    t0 = time.perf_counter()
    with open(log_path, 'w', encoding='utf-8') as logf:
        proc = subprocess.run(cmd, cwd=build_dir, env=env, stdout=logf, stderr=subprocess.STDOUT, check=False)
    if proc.returncode != 0:
        with open(log_path, encoding='utf-8', errors='replace') as logf:
            tail = ''.join(logf.readlines()[-40:])
        raise RuntimeError(f'configure failed (rc={proc.returncode}); tail of {log_path}:\n{tail}')
    print(f'[configure] done in {time.perf_counter() - t0:.1f}s', flush=True)


def _execute_plan_in_order(
        steps: ta.Sequence[PlanStep],
        *,
        bundle: PlatformBundle,
        bundle_path: str,
        build_dir: str,
        workers: int,
        opt_level: int,
        force: bool,
        debug_info: bool,
        linker_mode: str,
        cc: str,
        final_bin_name: str,
        label_prefix: str,
) -> None:
    pending_compiles: list[CompileStep] = []
    batch_idx = 0

    def flush_compiles() -> None:
        nonlocal batch_idx
        if not pending_compiles:
            return
        batch_idx += 1
        _compile_batch(
            pending_compiles,
            bundle_path=bundle_path,
            build_dir=build_dir,
            workers=workers,
            opt_level=opt_level,
            force=force,
            debug_info=debug_info,
            label=f'{label_prefix}_{batch_idx}',
        )
        pending_compiles.clear()

    for st in steps:
        if isinstance(st, CompileStep):
            pending_compiles.append(st)
            continue

        flush_compiles()

        if isinstance(st, MkdirStep):
            for p in st.paths:
                os.makedirs(p, exist_ok=True)
        elif isinstance(st, WriteFileStep):
            os.makedirs(os.path.dirname(st.path), exist_ok=True)
            with open(st.path, 'w', encoding='utf-8') as f:
                f.write(st.content)
        elif isinstance(st, LinkStep):
            is_final = os.path.basename(st.output) == final_bin_name
            _link_executable(
                st,
                bundle=bundle,
                build_dir=build_dir,
                linker_mode=linker_mode,
                cc=cc,
                export_dynamic=is_final,
            )
        elif isinstance(st, ExecStep):
            print(f'[exec] {st.label}', flush=True)
            subprocess.run(list(st.argv), cwd=build_dir, check=True)

    flush_compiles()


def main(argv: ta.Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog='python -m x.compilecpy',
        description='Compile & link CPython 3.15 (free-threaded by default) in a fresh temp dir using paal.tools.c',
    )
    ap.add_argument('--src-dir', default=os.path.join(_REPO_ROOT, 'ref', 'cpython'), help='CPython source tree')
    ap.add_argument('--build-dir', default='', help='Explicit build directory (default: new mkdtemp left in place)')
    ap.add_argument('--bundle', default='', help='Existing PlatformBundle JSON/zip (default: probe host cc)')
    ap.add_argument('--cc', default='cc', help='Host C compiler for probing/configure (default: cc)')
    ap.add_argument('--with-gil', action='store_true', help='Build standard GIL CPython instead of --disable-gil')
    ap.add_argument('--opt-level', type=int, default=2, choices=[0, 1, 2], help='Optimization level (default: 2)')
    ap.add_argument('--workers', type=int, default=min(8, os.cpu_count() or 1), help='Parallel compile workers')
    ap.add_argument('--linker', choices=['native', 'cc'], default='native', help='Executable linker (default: native)')
    ap.add_argument('--define', action='append', default=[], help='Extra preprocessor define NAME or NAME=VALUE')
    ap.add_argument('--configure-arg', action='append', default=[], help='Extra argument forwarded to ./configure')
    ap.add_argument('--sharedmods', action='store_true', help='Also build stdlib shared extension modules')
    ap.add_argument('--skip-configure', action='store_true', help='Reuse existing configure/Makefile in --build-dir')
    ap.add_argument('--force', action='store_true', help='Recompile existing .o files')
    ap.add_argument('-g', '--debug', action='store_true', help='Emit DWARF v4 .debug_line info')
    args = ap.parse_args(argv)

    t_total = time.perf_counter()
    src_dir = os.path.abspath(args.src_dir)
    if args.build_dir:
        build_dir = os.path.abspath(args.build_dir)
        os.makedirs(build_dir, exist_ok=True)
    else:
        build_dir = tempfile.mkdtemp(prefix='paal-cpy-')

    print(f'=== paal.tools.c CPython build ===', flush=True)
    print(f'Source dir : {src_dir}', flush=True)
    print(f'Build dir  : {build_dir} (left in place)', flush=True)

    # 1. Probe or load PlatformBundle.
    bundle_path = os.path.join(build_dir, 'host_bundle.json')
    if args.bundle:
        bundle = load_platform_bundle(args.bundle)
    elif os.path.isfile(bundle_path) and args.skip_configure:
        bundle = load_platform_bundle(bundle_path)
    else:
        bundle = HostToolchainProber(cc=args.cc).probe()

    if args.define:
        extra_defs = tuple(_parse_define_arg(d) for d in args.define)
        bundle = dc.replace(
            bundle,
            preprocess=dc.replace(bundle.preprocess, defines=(*bundle.preprocess.defines, *extra_defs)),
        )
    save_platform_bundle(bundle, bundle_path)
    print(
        f'Target     : {bundle.target.name} (linker={args.linker}, opt={args.opt_level}, workers={args.workers})',
        flush=True,
    )

    # 2. Configure CPython out-of-tree.
    if not args.skip_configure or not os.path.isfile(os.path.join(build_dir, 'Makefile')):
        _run_configure(
            src_dir=src_dir,
            build_dir=build_dir,
            cc=args.cc,
            with_gil=args.with_gil,
            extra_args=args.configure_arg,
        )

    os.makedirs(os.path.join(build_dir, 'Python', 'frozen_modules'), exist_ok=True)
    mk_vars = _read_makefile_vars(build_dir)
    build_exe = mk_vars.get('BUILDEXE', '')
    build_python = f'python{build_exe}'
    cc_names = {os.path.basename(args.cc)}
    if mk_cc := mk_vars.get('CC'):
        cc_names.add(os.path.basename(shlex.split(mk_cc)[0]))

    # 3. Stage 1: Programs/_freeze_module.
    print('\n=== Stage 1: Programs/_freeze_module ===', flush=True)
    freeze_plan = subprocess.run(
        ['make', '-n', 'Programs/_freeze_module'],
        cwd=build_dir,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    with open(os.path.join(build_dir, 'freeze_plan.txt'), 'w', encoding='utf-8') as f:
        f.write(freeze_plan)
    freeze_steps = _parse_make_plan(freeze_plan, build_dir=build_dir, bundle=bundle, cc_names=cc_names)
    _execute_plan_in_order(
        freeze_steps,
        bundle=bundle,
        bundle_path=bundle_path,
        build_dir=build_dir,
        workers=args.workers,
        opt_level=args.opt_level,
        force=args.force,
        debug_info=args.debug,
        linker_mode=args.linker,
        cc=args.cc,
        final_bin_name=build_python,
        label_prefix='stage1',
    )

    # 4. Stage 2: freeze bootstrap headers -> _bootstrap_python -> frozen headers -> final python(.exe).
    print(f'\n=== Stage 2: {build_python} ===', flush=True)
    python_plan = subprocess.run(
        ['make', '-n', build_python],
        cwd=build_dir,
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    with open(os.path.join(build_dir, 'python_plan.txt'), 'w', encoding='utf-8') as f:
        f.write(python_plan)
    python_steps = _parse_make_plan(python_plan, build_dir=build_dir, bundle=bundle, cc_names=cc_names)
    _execute_plan_in_order(
        python_steps,
        bundle=bundle,
        bundle_path=bundle_path,
        build_dir=build_dir,
        workers=args.workers,
        opt_level=args.opt_level,
        force=args.force,
        debug_info=args.debug,
        linker_mode=args.linker,
        cc=args.cc,
        final_bin_name=build_python,
        label_prefix='stage2',
    )

    python_bin = os.path.join(build_dir, build_python)
    if not os.path.isfile(python_bin):
        raise RuntimeError(f'expected built interpreter not found at {python_bin!r}')

    # 5. Optional shared stdlib extension modules.
    if args.sharedmods:
        _build_sharedmods(
            build_dir=build_dir,
            bundle=bundle,
            bundle_path=bundle_path,
            cc=args.cc,
            cc_names=cc_names,
            workers=args.workers,
            opt_level=args.opt_level,
            force=args.force,
            debug_info=args.debug,
            linker_mode=args.linker,
        )

    # 6. Smoke test the built interpreter!
    print('\n=== Smoke test ===', flush=True)
    smoke_code = (
        'import sys, os, re, collections, threading; '
        'print("version:", sys.version.splitlines()[0]); '
        'print("gil_enabled:", getattr(sys, "_is_gil_enabled", lambda: True)()); '
        'print("fib(20):", (f := lambda n: n if n < 2 else f(n-1) + f(n-2))(20))'
    )
    subprocess.run([python_bin, '-c', smoke_code], cwd=build_dir, check=True)

    print(f'\nSUCCESS in {time.perf_counter() - t_total:.1f}s', flush=True)
    print(f'Build dir  : {build_dir}', flush=True)
    print(f'Python bin : {python_bin}', flush=True)
    return 0


if __name__ == '__main__':
    sys.exit(main())
