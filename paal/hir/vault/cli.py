"""
Maintenance CLI for `paal/hir/vault` (`python -m paal.hir.vault <command>`).

Commands:
    info    [PATH ...]   Inspect `__pycache__/__paal__/<ver>/` (or `--cache-dir`) pack counts, entries, and bytes.
    compact [PATH ...]   Compact `.pvpack` files, run live `.py`/`.pyc` dead-code GC, and prune stale epochs.
    clean   [PATH ...]   Remove cached packfiles (`--stale-only`, `--all-versions`).
"""
import argparse
import json
import os
import shutil
import sys
import typing as ta

from ...targets import get_native_target
from .compact import CompactResult
from .compact import compact_pack_dir
from .epoch import CACHE_FORMAT_VERSION
from .epoch import EpochMode
from .epoch import current_epoch
from .pack import PACK_EXT
from .pack import EntryKind
from .pack import PackFormatError
from .pack import PackReader
from .pack import parse_pack_filename
from .routing import PAAL_CACHE_DIRNAME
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
    l0 = l1 = stale_packs = foreign_arch_packs = corrupt_packs = 0
    active_bytes = stale_bytes = foreign_bytes = 0
    counts: dict[str, int] = {'artifact': 0, 'profile': 0, 'entry_stubs': 0, 'll_stub': 0}
    entry_rows: list[dict[str, ta.Any]] = []
    seen: set[tuple[int, bytes, bytes]] = set()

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
    arch = get_native_target().arch
    ep_mode: EpochMode = args.epoch_mode
    epoch = args.epoch or current_epoch(mode=ep_mode)
    targets = _resolve_targets(args.paths, cache_dir=args.cache_dir, all_versions=False)
    reports = [
        _inspect_pack_dir(pdir, pkg_root, arch=arch, epoch=epoch, include_entries=bool(args.list))
        for pkg_root, pdir in targets
    ]
    if args.json:
        print(json.dumps(reports, indent=2))
        return 0

    if not reports:
        print(f'No vault directories found (format v{CACHE_FORMAT_VERSION}, arch={arch}, epoch={epoch}).')
        return 0

    for rep in reports:
        ent = rep['entries']
        print(
            f"{rep['pack_dir']}: "
            f"L0={rep['l0_packs']} L1={rep['l1_packs']} stale={rep['stale_packs']} "
            f"bytes={rep['active_bytes']} (stale={rep['stale_bytes']}) "
            f"artifacts={ent['artifact']} profiles={ent['profile']} "
            f"entry_stubs={ent['entry_stubs']} ll_stubs={ent['ll_stub']}",
        )
        if args.list:
            for row in rep.get('entry_list', ()):
                src = f" [{row['source']}]" if row['source'] else ''
                print(
                    f"  {row['kind']:11s} {row['qualname'] or '<unnamed>'}{src} "
                    f"({row['payload_len']}/{row['raw_len']} B)",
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


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog=f'python -m {_ROOT_PKG}.hir.vault',
        description='Inspect, compact, or clean paal HIR vault packfile caches.',
    )
    parser.add_argument('--cache-dir', default=None, help='operate on an explicit cache_dir instead of __pycache__')
    parser.add_argument('--epoch', default=None, help='override epoch fingerprint')
    parser.add_argument('--epoch-mode', choices=('fast', 'content'), default='fast', help='epoch fingerprint mode')
    parser.add_argument('--json', action='store_true', help='emit JSON output')

    sub = parser.add_subparsers(dest='command', required=True)

    p_info = sub.add_parser('info', help='inspect vault packfiles and entries')
    p_info.add_argument('paths', nargs='*', help='root paths to search for __pycache__/__paal__')
    p_info.add_argument('--list', action='store_true', help='list individual cached entries')

    p_cmp = sub.add_parser('compact', help='compact packfiles and GC dead entries against live .py/.pyc files')
    p_cmp.add_argument('paths', nargs='*', help='root paths to search for __pycache__/__paal__')
    p_cmp.add_argument('--force', action='store_true', help='compact even when only one L1 pack exists')
    p_cmp.add_argument('--no-check-sources', action='store_true', help='skip live .py/.pyc dead-code GC')
    p_cmp.add_argument('--max-bytes', type=int, default=0, help='max bytes per vault dir (0 = unlimited)')

    p_cln = sub.add_parser('clean', help='delete vault packfiles')
    p_cln.add_argument('paths', nargs='*', help='root paths to search for __pycache__/__paal__')
    p_cln.add_argument('--stale-only', action='store_true', help='remove only stale-epoch packs')
    p_cln.add_argument('--all-versions', action='store_true', help='include older numeric cache version subdirs')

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
    raise ValueError(f'unknown command: {args.command!r}')


def _main() -> None:
    raise SystemExit(main())


if __name__ == '__main__':
    _main()
