"""
Top-level dataclass pregen codegen orchestrator (`run_codegen`, `CodegenOptions`).

Partitions discovered packages into:
- disabled (`codegen=False`): courteously removes any stale generated `_dataclasses.py` without importing;
- in-process (`codegen_inproc=True` and not already loaded in `sys.modules`): runs together in ONE shared
  `processing_options_context` so cross-package transitive imports route cleanly by `ctx.pkg_cfg.pkg`;
- subprocess (`codegen_inproc=False`, the default, or already-loaded fallback): runs in isolated child interpreters
  with concurrency capped at `<= 8`.
"""
import concurrent.futures as cf
import dataclasses as dc
import sys
import typing as ta

from ..generation.keys import implementation_key
from ..processing.driving import ensure_concerns_loaded
from .discovery import DiscoveredPackage
from .discovery import find_configured_packages
from .dumping import DumperOutput
from .dumping import dump_package_subprocess
from .dumping import dump_packages_inproc
from .emitting import EmitResult
from .emitting import emit_dataclasses_file


##


MAX_CONCURRENCY = 8


@dc.dataclass(frozen=True, kw_only=True)
class CodegenOptions:
    dry_run: bool = False
    print_code: bool = False
    debug: bool = False
    force_inproc: bool | None = None
    concurrency: int = 4
    extra_sys_paths: tuple[str, ...] = ()


def _is_pkg_already_loaded(pkg_name: str) -> bool:
    prefix = f'{pkg_name}.'
    return any(m == pkg_name or m.startswith(prefix) for m in sys.modules)


def run_codegen(
        root_dirs: ta.Sequence[str],
        opts: CodegenOptions | None = None,
) -> list[EmitResult]:
    if opts is None:
        opts = CodegenOptions()

    cfg_pkgs = find_configured_packages(root_dirs)
    all_names = frozenset(p.pkg_name for p in cfg_pkgs)

    disabled_pkgs: list[DiscoveredPackage] = []
    inproc_pkgs: list[DiscoveredPackage] = []
    subproc_pkgs: list[DiscoveredPackage] = []

    for pkg in cfg_pkgs:
        if not pkg.codegen:
            disabled_pkgs.append(pkg)
            continue

        want_inproc = pkg.codegen_inproc if opts.force_inproc is None else opts.force_inproc
        if want_inproc and not _is_pkg_already_loaded(pkg.pkg_name):
            inproc_pkgs.append(pkg)
        else:
            subproc_pkgs.append(pkg)

    outputs: dict[str, DumperOutput] = {}

    if disabled_pkgs:
        ensure_concerns_loaded()
        impl_key = implementation_key()
        for pkg in disabled_pkgs:
            outputs[pkg.pkg_name] = DumperOutput(
                pkg_name=pkg.pkg_name,
                init_file_path=pkg.init_file,
                processed_modules=(),
                import_errors={},
                dumped=(),
                implementation_key=impl_key,
            )

    if inproc_pkgs:
        for pkg in inproc_pkgs:
            if pkg.root_dir not in sys.path:
                sys.path.insert(0, pkg.root_dir)
        inproc_out = dump_packages_inproc(
            inproc_pkgs,
            all_configured_pkg_names=all_names,
            debug=opts.debug,
        )
        outputs.update(inproc_out)

    if subproc_pkgs:
        workers = max(1, min(opts.concurrency, MAX_CONCURRENCY, len(subproc_pkgs)))
        if workers == 1:
            for pkg in subproc_pkgs:
                outputs[pkg.pkg_name] = dump_package_subprocess(
                    pkg,
                    all_configured_pkg_names=all_names,
                    extra_sys_paths=opts.extra_sys_paths,
                    debug=opts.debug,
                )

        else:
            with cf.ThreadPoolExecutor(max_workers=workers) as ex:
                fut_map = {
                    ex.submit(
                        dump_package_subprocess,
                        pkg,
                        all_configured_pkg_names=all_names,
                        extra_sys_paths=opts.extra_sys_paths,
                        debug=opts.debug,
                    ): pkg.pkg_name
                    for pkg in subproc_pkgs
                }
                for fut, pkg_name in fut_map.items():
                    outputs[pkg_name] = fut.result()

    results: list[EmitResult] = []
    for pkg in cfg_pkgs:
        results.append(emit_dataclasses_file(
            outputs[pkg.pkg_name],
            dry_run=opts.dry_run,
            print_code=opts.print_code,
        ))
    return results
