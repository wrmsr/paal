"""
Dataclass pregen dumper supporting both shared in-process batching (`codegen_inproc=True`) and isolated subprocesses.

Invoked directly as `python -m paal.utils.dataclasses.codegen.dumping` for subprocess isolation.
"""
import dataclasses as dc
import json
import os
import os.path
import subprocess
import sys
import tempfile
import traceback
import typing as ta

from ...pygen import GlobalRef
from ..configs import PACKAGE_CONFIG_CACHE
from ..generation.compiler import CompiledInstaller
from ..generation.keys import implementation_key
from ..generation.ops import OpRef
from ..generation.processor import Codegen
from ..generation.processor import PreparedGeneration
from ..generation.processor import Verbosity
from ..processing.base import ProcessingContext
from ..processing.base import ProcessingOption
from ..processing.driving import ensure_concerns_loaded
from ..processing.driving import processing_options_context
from .discovery import DiscoveredPackage
from .discovery import discover_package_modules


##


@dc.dataclass(frozen=True, kw_only=True)
class DumpedRef:
    kind: ta.Literal['op', 'global']
    ident: str


@dc.dataclass(frozen=True, kw_only=True)
class DumpedDataclass:
    cls_module: str
    cls_qualname: str

    spec_key: str | None

    pre_fn_name: str
    post_fn_name: str | None
    fn_lines: tuple[str, ...]
    refs: tuple[DumpedRef, ...]


@dc.dataclass(frozen=True, kw_only=True)
class DumperOutput:
    pkg_name: str
    init_file_path: str

    processed_modules: tuple[str, ...]
    import_errors: ta.Mapping[str, str]

    dumped: tuple[DumpedDataclass, ...]
    implementation_key: str


##


def dumper_output_to_dict(out: DumperOutput) -> dict[str, ta.Any]:
    return {
        'pkg_name': out.pkg_name,
        'init_file_path': out.init_file_path,
        'processed_modules': list(out.processed_modules),
        'import_errors': dict(out.import_errors),
        'implementation_key': out.implementation_key,
        'dumped': [
            {
                'cls_module': d.cls_module,
                'cls_qualname': d.cls_qualname,
                'spec_key': d.spec_key,
                'pre_fn_name': d.pre_fn_name,
                'post_fn_name': d.post_fn_name,
                'fn_lines': list(d.fn_lines),
                'refs': [{'kind': r.kind, 'ident': r.ident} for r in d.refs],
            }
            for d in out.dumped
        ],
    }


def dumper_output_from_dict(raw: ta.Mapping[str, ta.Any]) -> DumperOutput:
    return DumperOutput(
        pkg_name=str(raw['pkg_name']),
        init_file_path=str(raw['init_file_path']),
        processed_modules=tuple(raw['processed_modules']),
        import_errors=dict(raw['import_errors']),
        implementation_key=str(raw['implementation_key']),
        dumped=tuple(
            DumpedDataclass(
                cls_module=str(d['cls_module']),
                cls_qualname=str(d['cls_qualname']),
                spec_key=d['spec_key'],
                pre_fn_name=str(d['pre_fn_name']),
                post_fn_name=d['post_fn_name'],
                fn_lines=tuple(d['fn_lines']),
                refs=tuple(DumpedRef(kind=r['kind'], ident=r['ident']) for r in d['refs']),
            )
            for d in raw['dumped']
        ),
    )


##


def _capture_dataclass(
        ctx: ProcessingContext,
        prepared: PreparedGeneration,
        comp: CompiledInstaller,
) -> DumpedDataclass:
    d_refs: list[DumpedRef] = []
    for ref in comp.refs:
        if isinstance(ref, OpRef):
            d_refs.append(DumpedRef(kind='op', ident=ref.ident()))
        elif isinstance(ref, GlobalRef):
            d_refs.append(DumpedRef(kind='global', ident=ref.ident))
        else:
            raise TypeError(ref)
    d_refs.sort(key=lambda r: (r.kind, r.ident))

    return DumpedDataclass(
        cls_module=ctx.cls.__module__,
        cls_qualname=ctx.cls.__qualname__,
        spec_key=prepared.spec_key,
        pre_fn_name=comp.pre_fn_name,
        post_fn_name=comp.post_fn_name,
        fn_lines=comp.fn_lines,
        refs=tuple(d_refs),
    )


def dump_packages_inproc(
        pkgs: ta.Sequence[DiscoveredPackage],
        *,
        all_configured_pkg_names: ta.AbstractSet[str],
        debug: bool = False,
) -> dict[str, DumperOutput]:
    """
    Dump one or more packages inside a single shared `processing_options_context`.

    Sharing one context across all in-process packages ensures that if package A transitively imports package B,
    package B's dataclasses are still captured and routed to package B's bucket via `ctx.pkg_cfg.pkg`.
    """

    ensure_concerns_loaded()

    target_by_name = {p.pkg_name: p for p in pkgs}
    dumped_by_pkg: dict[str, list[DumpedDataclass]] = {p.pkg_name: [] for p in pkgs}
    processed_by_pkg: dict[str, list[str]] = {p.pkg_name: [] for p in pkgs}
    errors_by_pkg: dict[str, dict[str, str]] = {p.pkg_name: {} for p in pkgs}

    def callback(
            ctx: ProcessingContext,
            prepared: PreparedGeneration,
            comp: CompiledInstaller,
    ) -> None:
        owner = ctx.pkg_cfg.pkg
        if owner is None or owner not in dumped_by_pkg:
            return
        dumped_by_pkg[owner].append(_capture_dataclass(ctx, prepared, comp))

    proc_opts: list[ProcessingOption] = [
        Codegen(force=True, callback=callback),
    ]
    if debug:
        proc_opts.append(Verbosity(debug=True))

    preloaded_modules = frozenset(sys.modules)
    pkg_modules: dict[str, list[str]] = {}
    for pkg in pkgs:
        exclude = {n for n in all_configured_pkg_names if n != pkg.pkg_name}
        mod_names = discover_package_modules(pkg.pkg_dir, pkg.pkg_name, exclude_subpkgs=exclude)
        already = [m for m in mod_names if m in preloaded_modules]
        if already:
            raise RuntimeError(
                f'Dataclass codegen target {pkg.pkg_name!r} has modules already imported before '
                f'codegen capture started: {already!r}.',
            )
        pkg_modules[pkg.pkg_name] = mod_names

    with processing_options_context(*proc_opts):
        for pkg in pkgs:
            mod_names = pkg_modules[pkg.pkg_name]

            # Import the package root first so `init_package` registers runtime config.
            for mod_name in mod_names:
                processed_by_pkg[pkg.pkg_name].append(mod_name)
                try:
                    __import__(mod_name)
                except Exception:  # noqa: BLE001
                    errors_by_pkg[pkg.pkg_name][mod_name] = traceback.format_exc()

                if mod_name == pkg.pkg_name:
                    rt_cfg = PACKAGE_CONFIG_CACHE.get(pkg.pkg_name)
                    if rt_cfg is not None and not rt_cfg.cfg.codegen:
                        dumped_by_pkg[pkg.pkg_name].clear()
                        break

    impl_key = implementation_key()
    return {
        pkg_name: DumperOutput(
            pkg_name=pkg_name,
            init_file_path=target_by_name[pkg_name].init_file,
            processed_modules=tuple(processed_by_pkg[pkg_name]),
            import_errors=errors_by_pkg[pkg_name],
            dumped=tuple(dumped_by_pkg[pkg_name]),
            implementation_key=impl_key,
        )
        for pkg_name in target_by_name
    }


def dump_package_subprocess(
        pkg: DiscoveredPackage,
        *,
        all_configured_pkg_names: ta.AbstractSet[str],
        extra_sys_paths: ta.Sequence[str] = (),
        debug: bool = False,
) -> DumperOutput:
    """Dump a single package in an isolated child interpreter process."""

    with tempfile.TemporaryDirectory(prefix='dc_codegen_') as tmp_dir:
        out_path = os.path.join(tmp_dir, 'output.json')
        dump_mod = f'{__name__.rpartition(".")[0]}.dumping'
        cmd = [
            sys.executable,
            '-m',
            dump_mod,
            '--pkg-name',
            pkg.pkg_name,
            '--pkg-dir',
            pkg.pkg_dir,
            '--init-file',
            pkg.init_file,
            '--root-dir',
            pkg.root_dir,
            '--out-file',
            out_path,
        ]
        for ex in sorted(all_configured_pkg_names):
            if ex != pkg.pkg_name:
                cmd.extend(['--exclude-subpkg', ex])
        if debug:
            cmd.append('--debug')

        env = dict(os.environ)
        py_paths: list[str] = []
        for p in (pkg.root_dir, *extra_sys_paths):
            ap = os.path.abspath(p)
            if ap not in py_paths:
                py_paths.append(ap)
        if existing := env.get('PYTHONPATH'):
            py_paths.append(existing)
        env['PYTHONPATH'] = os.pathsep.join(py_paths)

        proc = subprocess.run(cmd, env=env, capture_output=True, text=True, check=False)
        if proc.returncode != 0:
            raise RuntimeError(
                f'Dataclass codegen subprocess failed for {pkg.pkg_name!r} (rc={proc.returncode}):\n'
                f'{proc.stderr or proc.stdout}',
            )

        with open(out_path, encoding='utf-8') as f:
            raw = json.load(f)
        return dumper_output_from_dict(raw)


##


def _subproc_main(argv: ta.Sequence[str] | None = None) -> int:
    import argparse  # noqa: PLC0415

    parser = argparse.ArgumentParser(description='Internal dataclass pregen dumper subprocess entrypoint.')
    parser.add_argument('--pkg-name', required=True)
    parser.add_argument('--pkg-dir', required=True)
    parser.add_argument('--init-file', required=True)
    parser.add_argument('--root-dir', required=True)
    parser.add_argument('--out-file', required=True)
    parser.add_argument('--exclude-subpkg', action='append', default=[])
    parser.add_argument('--debug', action='store_true')
    ns = parser.parse_args(argv)

    root_abs = os.path.abspath(ns.root_dir)
    if root_abs not in sys.path:
        sys.path.insert(0, root_abs)

    pkg = DiscoveredPackage(
        pkg_name=ns.pkg_name,
        pkg_dir=os.path.abspath(ns.pkg_dir),
        init_file=os.path.abspath(ns.init_file),
        root_dir=root_abs,
        codegen=True,
    )
    all_names = {pkg.pkg_name, *ns.exclude_subpkg}
    outputs = dump_packages_inproc([pkg], all_configured_pkg_names=all_names, debug=ns.debug)
    out = outputs[pkg.pkg_name]

    with open(ns.out_file, 'w', encoding='utf-8') as f:
        json.dump(dumper_output_to_dict(out), f, indent=2)
    return 0


if __name__ == '__main__':
    raise SystemExit(_subproc_main())
