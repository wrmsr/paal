"""
Maintenance CLI for `paal/hir/vault` (`python -m paal.hir.vault <command>`).

Commands:
    info    [PATH ...]   Inspect `__pycache__/__paal__/<ver>/`, bundled packs, or `--cache-dir`.
    compact [PATH ...]   Compact `.pvpack` files, run live `.py`/`.pyc` dead-code GC, and prune stale epochs.
    clean   [PATH ...]   Remove cached packfiles (`--stale-only`, `--all-versions`).
    bundle  [OPTIONS]    Programmatically discover the hot compiler set and build a portable baseline L1 `.pvpack`.
"""
import argparse
import json
import os
import shutil
import sys
import tempfile
import time
import typing as ta

from ...targets import baseline_cpu_caps
from ...targets import format_cpu_caps
from ...targets import get_native_target
from ...targets import parse_cpu_caps
from .bundle import BundleConfig
from .bundle import build_bundle
from .bundle import discover_hot_set
from .bundle import inject_bundle_into_wheel
from .compact import CompactResult
from .compact import compact_pack_dir
from .epoch import CACHE_FORMAT_VERSION
from .epoch import EpochMode
from .epoch import current_epoch
from .epoch import epoch_manifest
from .pack import PACK_EXT
from .pack import PACK_FLAG_BUNDLED
from .pack import EntryKind
from .pack import PackFormatError
from .pack import PackReader
from .pack import parse_pack_filename
from .routing import PAAL_CACHE_DIRNAME
from .routing import bundled_vault_dir
from .routing import discover_vault_dirs


##


_ROOT_PKG = __name__.partition('.')[0]

_KIND_NAMES: ta.Mapping[int, str] = frozendict({
    int(EntryKind.ARTIFACT): 'artifact',
    int(EntryKind.PROFILE): 'profile',
    int(EntryKind.ENTRY_STUBS): 'entry_stubs',
    int(EntryKind.LL_STUB): 'll_stub',
})


def _resolve_targets(
        paths: ta.Sequence[str],
        *,
        cache_dir: str | None,
        all_versions: bool = False,
) -> list[tuple[str | None, str]]:
    if cache_dir is not None:
        base = os.path.abspath(cache_dir)
        ver_dir = os.path.join(base, str(CACHE_FORMAT_VERSION))
        if all_versions:
            out: list[tuple[str | None, str]] = []
            if os.path.isdir(base):
                for entry in sorted(os.scandir(base), key=lambda e: e.name):
                    if entry.is_dir(follow_symlinks=False) and entry.name.isdigit():
                        out.append((None, entry.path))
            return out
        return [(None, ver_dir)] if os.path.isdir(ver_dir) else []

    roots = list(paths) if paths else ['.']
    return discover_vault_dirs(roots, version=None if all_versions else CACHE_FORMAT_VERSION)


def _inspect_pack_dir(
        pack_dir: str,
        pkg_root: str | None,
        *,
        arch: str,
        epoch: str,
        include_entries: bool = False,
) -> dict[str, ta.Any]:
    l0 = l1 = stale_packs = foreign_arch_packs = corrupt_packs = bundled_packs = 0
    active_bytes = stale_bytes = foreign_bytes = 0
    counts: dict[str, int] = {'artifact': 0, 'profile': 0, 'entry_stubs': 0, 'll_stub': 0}
    entry_rows: list[dict[str, ta.Any]] = []
    seen: set[tuple[int, bytes, bytes]] = set()
    caps_seen: set[str] = set()

    if os.path.isdir(pack_dir):
        for entry in sorted(os.scandir(pack_dir), key=lambda e: e.name):
            name = entry.name
            if not name.endswith(PACK_EXT) or name.startswith('.tmp.'):
                continue
            parsed = parse_pack_filename(name)
            if parsed is None:
                continue
            try:
                fsize = entry.stat(follow_symlinks=False).st_size
            except OSError:
                continue
            if parsed.arch != arch:
                foreign_arch_packs += 1
                foreign_bytes += fsize
                continue
            if parsed.epoch != epoch:
                stale_packs += 1
                stale_bytes += fsize
                continue

            try:
                rdr = PackReader(entry.path, parsed=parsed)
            except (OSError, PackFormatError):
                corrupt_packs += 1
                continue

            try:
                active_bytes += fsize
                if rdr.header.pack_flags & PACK_FLAG_BUNDLED:
                    bundled_packs += 1
                caps_seen.add(format_cpu_caps(arch, rdr.header.cpu_caps))
                if parsed.level == 0:
                    l0 += 1
                else:
                    l1 += 1
                for meta in rdr.entries:
                    ck = (meta.kind, meta.key, meta.subkey)
                    if ck in seen:
                        continue
                    seen.add(ck)
                    kname = _KIND_NAMES.get(meta.kind, str(meta.kind))
                    counts[kname] = counts.get(kname, 0) + 1
                    if include_entries:
                        entry_rows.append({
                            'kind': kname,
                            'qualname': meta.qualname,
                            'source': meta.source_relpath,
                            'cpu_caps': format_cpu_caps(arch, meta.cpu_caps),
                            'payload_len': meta.payload_len,
                            'raw_len': meta.raw_len,
                        })
            finally:
                rdr.close()

    res: dict[str, ta.Any] = {
        'pack_dir': pack_dir,
        'pkg_root': pkg_root,
        'arch': arch,
        'epoch': epoch,
        'l0_packs': l0,
        'l1_packs': l1,
        'bundled_packs': bundled_packs,
        'cpu_caps': sorted(caps_seen),
        'stale_packs': stale_packs,
        'foreign_arch_packs': foreign_arch_packs,
        'corrupt_packs': corrupt_packs,
        'active_bytes': active_bytes,
        'stale_bytes': stale_bytes,
        'foreign_bytes': foreign_bytes,
        'entries': counts,
    }
    if include_entries:
        res['entry_list'] = entry_rows
    return res


def _cmd_info(args: argparse.Namespace) -> int:
    tgt = get_native_target()
    arch = tgt.arch
    ep_mode: EpochMode = args.epoch_mode
    epoch = args.epoch or current_epoch(mode=ep_mode)
    if args.epoch_manifest:
        manifest_text = epoch_manifest(mode=ep_mode)
        if args.json:
            print(json.dumps({
                'epoch': epoch,
                'arch': arch,
                'host_cpu_caps': format_cpu_caps(arch, tgt.effective_cpu_caps),
                'baseline_cpu_caps': format_cpu_caps(arch, baseline_cpu_caps(arch, tgt.platform)),
                'manifest': manifest_text,
            }, indent=2))
        else:
            print(f'# epoch={epoch} arch={arch} host_caps={format_cpu_caps(arch, tgt.effective_cpu_caps)}')
            print(manifest_text, end='')
        return 0

    targets = _resolve_targets(args.paths, cache_dir=args.cache_dir, all_versions=False)
    if args.bundled:
        bdir = bundled_vault_dir()
        if os.path.isdir(bdir) and all(pdir != bdir for _, pdir in targets):
            targets.append((None, bdir))
    reports = [
        _inspect_pack_dir(pdir, pkg_root, arch=arch, epoch=epoch, include_entries=bool(args.list))
        for pkg_root, pdir in targets
    ]
    if args.json:
        print(json.dumps(reports, indent=2))
        return 0

    if not reports:
        print(
            f'No vault directories found (format v{CACHE_FORMAT_VERSION}, arch={arch}, '
            f'host_caps={format_cpu_caps(arch, tgt.effective_cpu_caps)}, epoch={epoch}).',
        )
        return 0

    for rep in reports:
        ent = rep['entries']
        caps_s = ','.join(rep['cpu_caps']) if rep['cpu_caps'] else '-'
        b_s = f" bundled={rep['bundled_packs']}" if rep['bundled_packs'] else ''
        print(
            f"{rep['pack_dir']}: "
            f"L0={rep['l0_packs']} L1={rep['l1_packs']}{b_s} caps=[{caps_s}] stale={rep['stale_packs']} "
            f"bytes={rep['active_bytes']} (stale={rep['stale_bytes']}) "
            f"artifacts={ent['artifact']} profiles={ent['profile']} "
            f"entry_stubs={ent['entry_stubs']} ll_stubs={ent['ll_stub']}",
        )
        if args.list:
            for row in rep.get('entry_list', ()):
                src = f" [{row['source']}]" if row['source'] else ''
                print(
                    f"  {row['kind']:11s} {row['qualname'] or '<unnamed>'}{src} "
                    f"(caps={row['cpu_caps']} {row['payload_len']}/{row['raw_len']} B)",
                )
    return 0


def _cmd_compact(args: argparse.Namespace) -> int:
    arch = get_native_target().arch
    ep_mode: EpochMode = args.epoch_mode
    epoch = args.epoch or current_epoch(mode=ep_mode)
    targets = _resolve_targets(args.paths, cache_dir=args.cache_dir, all_versions=False)
    results: list[dict[str, ta.Any]] = []

    for pkg_root, pdir in targets:
        res: CompactResult = compact_pack_dir(
            pdir,
            arch=arch,
            epoch=epoch,
            pkg_root_dir=pkg_root,
            max_bytes=int(args.max_bytes),
            check_sources=not bool(args.no_check_sources),
            force=bool(args.force),
            blocking=True,
        )
        results.append({
            'pack_dir': pdir,
            'pkg_root': pkg_root,
            'packs_before': res.packs_before,
            'packs_after': res.packs_after,
            'entries_kept': res.entries_kept,
            'entries_deduped': res.entries_deduped,
            'entries_gc_dropped': res.entries_gc_dropped,
            'entries_evicted': res.entries_evicted,
            'stale_packs_removed': res.stale_packs_removed,
            'bytes_before': res.bytes_before,
            'bytes_after': res.bytes_after,
            'skipped_locked': res.skipped_locked,
        })

    if args.json:
        print(json.dumps(results, indent=2))
        return 0

    if not results:
        print(f'No vault directories found (format v{CACHE_FORMAT_VERSION}).')
        return 0

    for row in results:
        print(
            f"{row['pack_dir']}: "
            f"packs {row['packs_before']}->{row['packs_after']}, "
            f"kept={row['entries_kept']} dedup={row['entries_deduped']} "
            f"gc={row['entries_gc_dropped']} evicted={row['entries_evicted']} "
            f"stale_rm={row['stale_packs_removed']} "
            f"bytes {row['bytes_before']}->{row['bytes_after']}",
        )
    return 0


def _cmd_clean(args: argparse.Namespace) -> int:
    arch = get_native_target().arch
    ep_mode: EpochMode = args.epoch_mode
    epoch = args.epoch or current_epoch(mode=ep_mode)
    targets = _resolve_targets(args.paths, cache_dir=args.cache_dir, all_versions=bool(args.all_versions))
    removed_dirs = 0
    removed_files = 0
    removed_bytes = 0

    for _pkg_root, pdir in targets:
        if not os.path.isdir(pdir):
            continue
        if args.stale_only:
            for entry in list(os.scandir(pdir)):
                if not entry.name.endswith(PACK_EXT):
                    continue
                parsed = parse_pack_filename(entry.name)
                if parsed is None or (parsed.arch == arch and parsed.epoch == epoch):
                    continue
                try:
                    removed_bytes += entry.stat(follow_symlinks=False).st_size
                    os.unlink(entry.path)
                    removed_files += 1
                except OSError:
                    pass
            continue

        for dp, _, fns in os.walk(pdir):
            for fn in fns:
                try:
                    removed_bytes += os.path.getsize(os.path.join(dp, fn))
                    removed_files += 1
                except OSError:
                    pass
        shutil.rmtree(pdir, ignore_errors=True)
        removed_dirs += 1
        # Remove empty parent `__paal__` dir if nothing remains inside it.
        parent = os.path.dirname(pdir)
        if os.path.basename(parent) == PAAL_CACHE_DIRNAME:
            try:
                os.rmdir(parent)
            except OSError:
                pass

    out = {
        'removed_dirs': removed_dirs,
        'removed_files': removed_files,
        'removed_bytes': removed_bytes,
    }
    if args.json:
        print(json.dumps(out, indent=2))
    else:
        print(f'Removed {removed_dirs} vault dirs, {removed_files} files ({removed_bytes} bytes).')
    return 0


def _cmd_bundle(args: argparse.Namespace) -> int:
    tgt = get_native_target()
    cpu_caps: int | None = None
    if args.cpu_caps is not None:
        cpu_caps = parse_cpu_caps(tgt.arch, args.cpu_caps, platform_name=tgt.platform)
    entry_modes = tuple(m.strip() for m in args.entry_modes.split(',') if m.strip())
    cfg = BundleConfig(
        target_share=float(args.target_share),
        target_call_share=float(args.target_call_share),
        max_functions=int(args.max_functions),
        max_code_bytes=int(float(args.max_code_mb) * 1024 * 1024),
        max_bytecode=int(args.max_bytecode),
        entry_modes=entry_modes,
        include_vault=not bool(args.no_vault),
        cpu_caps=cpu_caps,
        revision=args.revision,
        epoch=args.epoch,
        corpus_max_functions=int(args.corpus_max_functions),
        compile_workers=int(args.compile_workers),
        workers=int(args.workers),
    )

    t0 = time.monotonic()

    def _emit_progress(msg: str) -> None:
        print(f'[vault-bundle {time.monotonic() - t0:6.1f}s] {msg}', file=sys.stderr, flush=True)

    progress: ta.Callable[[str], None] | None = None if args.quiet else _emit_progress

    if args.discover_only:
        disc = discover_hot_set(cfg, progress=progress)
        payload = {
            'corpus_compiled': disc.corpus_compiled,
            'profile_seconds': round(disc.profile_seconds, 3),
            'total_compiler_self_seconds': round(disc.total_compiler_self_seconds, 4),
            'captured_compiler_self_seconds': round(disc.captured_compiler_self_seconds, 4),
            'captured_share': round(disc.captured_share, 4),
            'compiler_count': len(disc.compiler_entries),
            'vault_count': len(disc.vault_entries),
            'top_compiler': [
                {
                    'module': e.module,
                    'qualname': e.qualname,
                    'self_seconds': round(e.self_seconds, 4),
                    'bytecode_bytes': e.bytecode_bytes,
                }
                for e in disc.compiler_entries[:30]
            ],
        }
        if args.json:
            print(json.dumps(payload, indent=2), flush=True)
        else:
            print(
                f'Discovered {len(disc.compiler_entries)} compiler + {len(disc.vault_entries)} vault hot functions '
                f'({disc.captured_share * 100:.1f}% of compiler self-time in {disc.profile_seconds:.2f}s).',
                flush=True,
            )
            for idx, e in enumerate(disc.compiler_entries[:20], 1):
                print(
                    f'  {idx:2d}. {e.module}:{e.qualname} ({e.self_seconds:.3f}s, {e.bytecode_bytes}B bc)',
                    flush=True,
                )
        return 0

    if args.into_wheel:
        with tempfile.TemporaryDirectory(prefix='paal-whl-bundle-') as tmp_bdir:
            res = build_bundle(tmp_bdir, config=cfg, progress=progress)
            inj = inject_bundle_into_wheel(args.into_wheel, tmp_bdir, progress=progress)
        out_data: dict[str, ta.Any] = {
            'wheel': inj['wheel'],
            'added_files': inj['added_files'],
            'added_bytes': inj['added_bytes'],
            'arch': res.arch,
            'platform': res.platform,
            'cpu_caps': res.cpu_caps_name,
            'epoch': res.epoch,
            'bundled_artifacts': res.bundled_artifacts,
            'bundled_entry_stubs': res.bundled_entry_stubs,
            'bundled_ll_stubs': res.bundled_ll_stubs,
            'captured_share': round(res.captured_share, 4),
            'bundled_share': round(res.bundled_share, 4),
            'total_text_bytes': res.total_text_bytes,
            'pack_bytes': res.pack_bytes,
            'build_seconds': round(res.build_seconds, 3),
        }
        if args.json:
            print(json.dumps(out_data, indent=2), flush=True)
        else:
            print(
                f"Injected {res.bundled_artifacts} artifacts + {res.bundled_ll_stubs} ll_stubs "
                f"({res.bundled_share:.1%} compiler self-time bundled, {res.captured_share:.1%} selected, "
                f"caps={res.cpu_caps_name}, "
                f"{res.pack_bytes / (1024 * 1024):.2f} MiB zstd / {res.total_text_bytes / (1024 * 1024):.2f} MiB text) "
                f"into {inj['wheel']} in {res.build_seconds:.1f}s.",
                flush=True,
            )
        return 0

    res = build_bundle(args.out_dir, config=cfg, progress=progress)
    out_data = {
        'pack_path': res.pack_path,
        'manifest_path': res.manifest_path,
        'arch': res.arch,
        'platform': res.platform,
        'cpu_caps': res.cpu_caps_name,
        'epoch': res.epoch,
        'revision': res.revision,
        'entry_modes': list(res.entry_modes),
        'discovered_compiler': res.discovered_compiler,
        'discovered_vault': res.discovered_vault,
        'bundled_artifacts': res.bundled_artifacts,
        'bundled_entry_stubs': res.bundled_entry_stubs,
        'bundled_ll_stubs': res.bundled_ll_stubs,
        'captured_share': round(res.captured_share, 4),
        'bundled_share': round(res.bundled_share, 4),
        'total_text_bytes': res.total_text_bytes,
        'pack_bytes': res.pack_bytes,
        'build_seconds': round(res.build_seconds, 3),
    }
    if args.json:
        print(json.dumps(out_data, indent=2), flush=True)
    else:
        print(
            f'Bundled {res.bundled_artifacts} artifacts + {res.bundled_entry_stubs} entry_stubs + '
            f'{res.bundled_ll_stubs} ll_stubs ({res.bundled_share:.1%} compiler self-time bundled, '
            f'{res.captured_share:.1%} selected, '
            f'caps={res.cpu_caps_name}, {res.pack_bytes / (1024 * 1024):.2f} MiB zstd / '
            f'{res.total_text_bytes / (1024 * 1024):.2f} MiB text) -> {res.pack_path} in {res.build_seconds:.1f}s.',
            flush=True,
        )
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=f'python -m {_ROOT_PKG}.hir.vault',
        description='Inspect, compact, clean, or bundle paal HIR vault packfile caches.',
    )
    parser.add_argument('--cache-dir', default=None, help='operate on an explicit cache_dir instead of __pycache__')
    parser.add_argument('--epoch', default=None, help='override epoch fingerprint')
    parser.add_argument('--epoch-mode', choices=('fast', 'content'), default='fast', help='epoch fingerprint mode')
    parser.add_argument('--json', action='store_true', help='emit JSON output')

    sub = parser.add_subparsers(dest='command', required=True)

    p_info = sub.add_parser('info', help='inspect vault packfiles and entries')
    p_info.add_argument('paths', nargs='*', help='root paths to search for __pycache__/__paal__')
    p_info.add_argument('--list', action='store_true', help='list individual cached entries')
    p_info.add_argument('--bundled', action='store_true', help='also inspect the wheel-bundled vault directory')
    p_info.add_argument('--epoch-manifest', action='store_true', help='print the human-readable epoch manifest')

    p_cmp = sub.add_parser('compact', help='compact packfiles and GC dead entries against live .py/.pyc files')
    p_cmp.add_argument('paths', nargs='*', help='root paths to search for __pycache__/__paal__')
    p_cmp.add_argument('--force', action='store_true', help='compact even when only one L1 pack exists')
    p_cmp.add_argument('--no-check-sources', action='store_true', help='skip live .py/.pyc dead-code GC')
    p_cmp.add_argument('--max-bytes', type=int, default=0, help='max bytes per vault dir (0 = unlimited)')

    p_cln = sub.add_parser('clean', help='delete vault packfiles')
    p_cln.add_argument('paths', nargs='*', help='root paths to search for __pycache__/__paal__')
    p_cln.add_argument('--stale-only', action='store_true', help='remove only stale-epoch packs')
    p_cln.add_argument('--all-versions', action='store_true', help='include older numeric cache version subdirs')

    p_bnd = sub.add_parser('bundle', help='discover compiler hot set and build a portable baseline wheel bundle')
    p_bnd.add_argument('--out-dir', default=None, help='output directory (default: paal/hir/vault/bundled/<ver>/)')
    p_bnd.add_argument('--into-wheel', default=None, help='inject built bundle directly into an existing .whl file')
    p_bnd.add_argument('--discover-only', action='store_true', help='only profile and print the discovered hot set')
    p_bnd.add_argument('--target-share', type=float, default=0.88, help='target share of compiler self-time (0..1)')
    p_bnd.add_argument(
        '--target-call-share', type=float, default=BundleConfig().target_call_share,
        help='supplement the self-time selection up to this fraction of compiler calls (0 disables)',
    )
    p_bnd.add_argument('--max-functions', type=int, default=400, help='max compiler functions to bundle')
    p_bnd.add_argument('--max-code-mb', type=float, default=10.0, help='max uncompressed native text budget in MiB')
    p_bnd.add_argument('--max-bytecode', type=int, default=12288, help='max bytecode length per compiler function')
    p_bnd.add_argument('--entry-modes', default='hook', help='comma-separated entry modes (hook,vectorcall)')
    p_bnd.add_argument(
        '--cpu-caps',
        default=None,
        help='target cpu_caps (default: portable baseline; e.g. baseline, host, lse)',
    )
    p_bnd.add_argument('--revision', default=None, help='explicit __revision__ stamp to match wheel build epoch')
    p_bnd.add_argument('--no-vault', action='store_true', help='exclude paal.hir.vault bootstrap functions')
    p_bnd.add_argument('--corpus-max-functions', type=int, default=100, help='max training corpus functions')
    p_bnd.add_argument('--compile-workers', type=int, default=0, help='background JIT compile workers (default: 0)')
    p_bnd.add_argument('--workers', type=int, default=0, help='parallel bundle compile threads (0 = auto)')
    p_bnd.add_argument('-q', '--quiet', action='store_true', help='suppress progress output on stderr')

    return parser


def main(argv: ta.Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(list(sys.argv[1:] if argv is None else argv))
    if args.command == 'info':
        return _cmd_info(args)
    if args.command == 'compact':
        return _cmd_compact(args)
    if args.command == 'clean':
        return _cmd_clean(args)
    if args.command == 'bundle':
        return _cmd_bundle(args)
    raise ValueError(f'unknown command: {args.command!r}')


def _main() -> None:
    raise SystemExit(main())


if __name__ == '__main__':
    _main()
