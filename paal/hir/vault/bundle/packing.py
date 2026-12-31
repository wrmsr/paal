"""Budgeted single-`L1` pack emission, bundle orchestration (`build_bundle`), and atomic wheel injection."""
import base64
import csv
import hashlib
import io
import json
import os
import posixpath
import shutil
import tempfile
import time
import typing as ta
import uuid
import zipfile

from .... import _rt
from ....__about__ import __revision__ as _paal_revision
from ....targets import Target
from ....targets import baseline_cpu_caps
from ....targets import caps_compatible
from ....targets import format_cpu_caps
from ....targets import get_native_target
from ..artifact import CachedArtifact
from ..artifact import decode_artifact
from ..artifact import encode_artifact
from ..artifact import variant_subkey
from ..epoch import CACHE_FORMAT_VERSION
from ..epoch import compute_epoch
from ..keys import VariantSpec
from ..pack import ENTRY_FLAG_HELD_BACK
from ..pack import PACK_EXT
from ..pack import PACK_FLAG_BUNDLED
from ..pack import EntryKind
from ..pack import PackFormatError
from ..pack import PackReader
from ..pack import PackWriteItem
from ..pack import parse_pack_filename
from ..pack import sort_packs_newest_first
from ..pack import write_pack
from ..refs import ObjRef
from ..routing import BUNDLED_VAULT_DIRNAME
from ..routing import bundled_vault_dir
from .config import _EXCLUDED_VAULT_MODULES
from .config import _ROOT_PKG
from .config import BUNDLE_MANIFEST_FILENAME
from .config import BundleConfig
from .config import BundleResult
from .config import DiscoveryResult
from .config import ProgressCallback
from .config import _Progress
from .discovery import _build_code_lookup
from .discovery import _collect_corpus_codes
from .discovery import _norm_pkg_prefix
from .discovery import discover_hot_set
from .training import _effective_build_workers
from .training import _train_one_mode


##


def _artifact_text_bytes(art: CachedArtifact) -> int:
    total = len(art.text_bytes)
    if art.frameless is not None:
        total += len(art.frameless.text_bytes)
    if art.unboxed is not None:
        total += len(art.unboxed.text_bytes)
    return total


def _emit_bundled_l1_pack(
        stage_dirs: ta.Sequence[str],
        out_dir: str,
        *,
        discovery: DiscoveryResult,
        config: BundleConfig,
        target: Target,
        epoch: str,
) -> tuple[str, int, int, int, int, frozenset[str]]:
    """
    Filter staged packs strictly to the discovered hot set + stubs, enforce `config.max_code_bytes` in discovery
    order, strip build-machine source metadata, and emit one compacted `L1` bundled `.pvpack`.
    Returns `(pack_path, n_artifacts, n_entry_stubs, n_ll_stubs, total_text_bytes, bundled_digests)`.
    """

    eff_caps = target.effective_cpu_caps
    arch = target.arch

    # Preserve deterministic priority: vault bootstrap entries first (small, speeds up preload), then compiler hot set
    # in discovery order (self-time leaders before the supplementary call-count selection).
    priority_digests: list[bytes] = []
    seen_prio: set[bytes] = set()
    for ent in (*discovery.vault_entries, *discovery.compiler_entries):
        d = bytes.fromhex(ent.digest_hex)
        if d not in seen_prio:
            seen_prio.add(d)
            priority_digests.append(d)

    # Read all staged packs newest-first across every staged mode directory.
    stub_items: dict[tuple[int, bytes, bytes], PackWriteItem] = {}
    artifacts_by_digest: dict[bytes, dict[tuple[VariantSpec, tuple[ObjRef, ObjRef] | None], CachedArtifact]] = {}

    for sroot in stage_dirs:
        pdir = os.path.join(sroot, str(CACHE_FORMAT_VERSION))
        if not os.path.isdir(pdir):
            continue
        parsed_list = []
        for entry in os.scandir(pdir):
            if not entry.name.endswith(PACK_EXT) or entry.name.startswith('.tmp.'):
                continue
            p = parse_pack_filename(entry.name)
            if p is not None and p.arch == arch and p.epoch == epoch:
                parsed_list.append(p)

        for p in sort_packs_newest_first(parsed_list):
            ppath = os.path.join(pdir, p.filename)
            try:
                rdr = PackReader(ppath, parsed=p)
            except (OSError, PackFormatError):
                continue
            try:
                for meta in rdr.entries:
                    if not caps_compatible(meta.cpu_caps, eff_caps):
                        continue
                    if meta.kind in (EntryKind.ENTRY_STUBS, EntryKind.LL_STUB):
                        ck = (meta.kind, meta.key, meta.subkey)
                        if ck in stub_items:
                            continue
                        try:
                            raw = rdr.read_payload(meta)
                        except (OSError, PackFormatError):
                            continue
                        stub_items[ck] = PackWriteItem(
                            kind=meta.kind,
                            key=meta.key,
                            subkey=meta.subkey,
                            raw_bytes=raw,
                            flags=0,
                            source_relpath='',
                            source_mtime_ns=0,
                            source_size=0,
                            qualname=meta.qualname,
                            cpu_caps=meta.cpu_caps,
                        )
                    elif meta.kind == EntryKind.ARTIFACT:
                        if meta.key not in seen_prio:
                            continue
                        try:
                            art = decode_artifact(rdr.read_payload(meta))
                        except Exception:  # noqa: BLE001, S112
                            continue
                        if art.epoch != epoch or art.variant.arch != arch:
                            continue
                        if not caps_compatible(art.variant.cpu_caps, eff_caps):
                            continue
                        if art.variant.entry_mode not in config.entry_modes:
                            continue
                        # As in VaultRouter, compare semantic keys. Marshal can encode identical strings
                        # differently depending on interning. Keeping both can resurrect a pre-settle version.
                        sub = (art.variant, art.watch_dicts_refs)
                        grp = artifacts_by_digest.setdefault(meta.key, {})
                        prev = grp.get(sub)
                        if prev is None or (prev.hir_meta.held_back and not art.hir_meta.held_back):
                            grp[sub] = art
            finally:
                rdr.close()

    write_items: list[PackWriteItem] = list(stub_items.values())
    n_entry_stubs = sum(1 for it in write_items if it.kind == EntryKind.ENTRY_STUBS)
    n_ll_stubs = sum(1 for it in write_items if it.kind == EntryKind.LL_STUB)

    total_text_bytes = 0
    n_artifacts = 0
    budget = config.max_code_bytes

    for dig in priority_digests:
        grp_opt = artifacts_by_digest.get(dig)
        if not grp_opt:
            continue
        arts = sorted(
            grp_opt.values(),
            key=lambda a: (a.hir_meta.held_back, a.variant.entry_mode, a.variant.observed),
        )
        group_bytes = sum(_artifact_text_bytes(a) for a in arts)
        if budget > 0 and n_artifacts > 0 and (total_text_bytes + group_bytes) > budget:
            continue
        for art in arts:
            raw = encode_artifact(art, compress=False)
            write_items.append(PackWriteItem(
                kind=int(EntryKind.ARTIFACT),
                key=art.code_digest,
                subkey=variant_subkey(art),
                raw_bytes=raw,
                flags=ENTRY_FLAG_HELD_BACK if art.hir_meta.held_back else 0,
                source_relpath='',
                source_mtime_ns=0,
                source_size=0,
                qualname=art.hir_meta.qualname,
                cpu_caps=art.variant.cpu_caps,
            ))
            total_text_bytes += _artifact_text_bytes(art)
            n_artifacts += 1

    os.makedirs(out_dir, exist_ok=True)
    # Remove any older bundled packfiles for this arch so only one clean L1 bundled pack ships per arch.
    for entry in list(os.scandir(out_dir)):
        if entry.name.endswith(PACK_EXT):
            parsed = parse_pack_filename(entry.name)
            if parsed is not None and parsed.arch == arch:
                try:
                    os.unlink(entry.path)
                except OSError:
                    pass

    pack_path = write_pack(
        out_dir,
        arch=arch,
        epoch=epoch,
        level=1,
        items=write_items,
        compress=config.compress,
        pack_id=config.pack_id or uuid.uuid7().hex,
        pack_flags=PACK_FLAG_BUNDLED,
    )
    bundled_digests = frozenset(it.key.hex() for it in write_items if it.kind == EntryKind.ARTIFACT)
    return pack_path, n_artifacts, n_entry_stubs, n_ll_stubs, total_text_bytes, bundled_digests


def build_bundle(
        out_dir: str | None = None,
        *,
        config: BundleConfig = BundleConfig(),
        discovery: DiscoveryResult | None = None,
        progress: ProgressCallback | None = None,
) -> BundleResult:
    """
    Discover the Pareto compiler hot set (unless `discovery` is passed), compile it at portable baseline CPU
    capabilities, and emit one compacted `L1` `.pvpack` (+ optional JSON manifest) into `out_dir` (defaulting to
    `paal/hir/vault/bundled/<CACHE_FORMAT_VERSION>/`).
    """

    if _rt.is_installed():
        raise RuntimeError('build_bundle() must be called while paal is uninstalled')

    rep = _Progress(progress)
    t0 = time.perf_counter()
    native = get_native_target()
    target_caps = (
        int(config.cpu_caps)
        if config.cpu_caps is not None
        else baseline_cpu_caps(native.arch, native.platform)
    )
    if not caps_compatible(target_caps, native.effective_cpu_caps):
        raise ValueError(
            f'requested cpu_caps ({format_cpu_caps(native.arch, target_caps)}) is not supported on this host '
            f'({format_cpu_caps(native.arch, native.effective_cpu_caps)})',
        )

    target = Target(arch=native.arch, platform=native.platform, cpu_caps=target_caps)
    eff_revision = config.revision if config.revision is not None else _paal_revision
    epoch = config.epoch if config.epoch is not None else compute_epoch(mode='fast', revision=eff_revision)
    dest_dir = os.path.abspath(out_dir) if out_dir is not None else bundled_vault_dir()
    caps_name = format_cpu_caps(target.arch, target_caps)
    workers = _effective_build_workers(config.workers)
    rep.log(
        f'bundle: target={target.platform}/{target.arch} caps={caps_name} epoch={epoch} '
        f'modes={",".join(config.entry_modes)} workers={workers}',
    )

    disc = discovery if discovery is not None else discover_hot_set(config, progress=progress)
    rep.log(
        f'bundle: resolving hot-set code objects '
        f'({len(disc.compiler_entries)} compiler + {len(disc.vault_entries)} vault)...',
    )
    corpus = _collect_corpus_codes(
        config.corpus_modules,
        max_functions=config.corpus_max_functions,
        max_bytecode=config.corpus_max_bytecode,
    )

    comp_prefixes = tuple(_norm_pkg_prefix(p) for p in config.compiler_packages)
    vault_prefix = f'{_ROOT_PKG}.hir.vault'
    _, comp_by_dig = _build_code_lookup(comp_prefixes, exclude_prefixes=(vault_prefix,))
    _, vault_by_dig = _build_code_lookup((vault_prefix,), exclude_modules=_EXCLUDED_VAULT_MODULES)
    code_by_dig = {**comp_by_dig, **vault_by_dig}

    stage_dirs: list[str] = []
    build_failures: dict[str, tuple[str, str]] = {}
    with tempfile.TemporaryDirectory(prefix='paal-bundle-stage-') as tmp_root:
        for mode in config.entry_modes:
            if mode not in ('hook', 'vectorcall'):
                raise ValueError(f'unsupported bundle entry_mode: {mode!r} (expected "hook" or "vectorcall")')
            sdir = os.path.join(tmp_root, mode)
            os.makedirs(sdir, exist_ok=True)
            stage_dirs.append(sdir)
            mode_failures = _train_one_mode(
                mode,
                config=config,
                discovery=disc,
                corpus=corpus,
                code_by_dig=code_by_dig,
                target=target,
                epoch=epoch,
                stage_dir=sdir,
                rep=rep,
            )
            for dig_hex, pair in mode_failures.items():
                build_failures.setdefault(dig_hex, pair)

        t_pack = time.perf_counter()
        rep.log(f'bundle: filtering & writing L1 pack to {dest_dir}...')
        pack_path, n_arts, n_estubs, n_llstubs, total_text_bytes, bundled = _emit_bundled_l1_pack(
            stage_dirs,
            dest_dir,
            discovery=disc,
            config=config,
            target=target,
            epoch=epoch,
        )

    # Discovery coverage is an upper bound. Count each function once, after relocation, filtering and budgeting.
    bundled_seconds = sum(e.self_seconds for e in disc.compiler_entries if e.digest_hex in bundled)
    total_seconds = disc.total_compiler_self_seconds
    bundled_share = bundled_seconds / total_seconds if total_seconds else 0.0
    pack_bytes = os.path.getsize(pack_path)
    elapsed = time.perf_counter() - t0
    rep.log(
        f'bundle: wrote L1 pack ({n_arts} artifacts + {n_estubs} entry_stubs + {n_llstubs} ll_stubs, '
        f'{pack_bytes / (1024 * 1024):.2f} MiB zstd in {time.perf_counter() - t_pack:.1f}s)',
    )

    manifest_path: str | None = None
    if config.write_manifest:
        failure_reasons: dict[str, int] = {}
        missing_details: dict[str, str] = {}
        seen_missing: set[str] = set()
        for e in (*disc.vault_entries, *disc.compiler_entries):
            if e.digest_hex in bundled or e.digest_hex in seen_missing:
                continue
            seen_missing.add(e.digest_hex)
            label = f'{e.module}:{e.qualname}'
            if e.digest_hex in build_failures:
                bucket, detail = build_failures[e.digest_hex]
            elif e.digest_hex not in code_by_dig:
                bucket, detail = 'LookupError:code_not_found', 'discovered code object missing from lookup'
            else:
                bucket, detail = 'BudgetExceeded', 'excluded by max_code_bytes budget'
            failure_reasons[bucket] = failure_reasons.get(bucket, 0) + 1
            missing_details[label] = detail

        manifest_path = os.path.join(dest_dir, BUNDLE_MANIFEST_FILENAME)
        manifest = {
            'format_version': CACHE_FORMAT_VERSION,
            'arch': target.arch,
            'platform': target.platform,
            'cpu_caps': target_caps,
            'cpu_caps_name': caps_name,
            'epoch': epoch,
            'revision': eff_revision,
            'entry_modes': list(config.entry_modes),
            'memory_model': config.memory_model,
            'direct_entries': config.direct_entries,
            'discovered_compiler': len(disc.compiler_entries),
            'discovered_vault': len(disc.vault_entries),
            'bundled_artifacts': n_arts,
            'bundled_entry_stubs': n_estubs,
            'bundled_ll_stubs': n_llstubs,
            'captured_share': round(disc.captured_share, 4),
            'bundled_share': round(bundled_share, 4),
            'missing_compiler': [
                f'{e.module}:{e.qualname}' for e in disc.compiler_entries if e.digest_hex not in bundled
            ],
            'build_failure_reasons': dict(sorted(failure_reasons.items())),
            'missing_details': missing_details,
            'vault_functions': [
                {
                    'module': e.module,
                    'qualname': e.qualname,
                    'self_seconds': round(e.self_seconds, 4),
                    'bundled': e.digest_hex in bundled,
                }
                for e in disc.vault_entries
            ],
            'total_text_bytes': total_text_bytes,
            'pack_bytes': pack_bytes,
            'pack_filename': os.path.basename(pack_path),
            'build_seconds': round(elapsed, 3),
            'top_functions': [
                {
                    'module': e.module,
                    'qualname': e.qualname,
                    'self_seconds': round(e.self_seconds, 4),
                    'bytecode_bytes': e.bytecode_bytes,
                    'bundled': e.digest_hex in bundled,
                }
                for e in disc.compiler_entries[:25]
            ],
        }
        tmp_m = manifest_path + f'.tmp.{os.getpid()}'
        with open(tmp_m, 'w', encoding='utf-8') as f:
            json.dump(manifest, f, indent=2)
            f.write('\n')
        os.replace(tmp_m, manifest_path)

    return BundleResult(
        pack_path=pack_path,
        manifest_path=manifest_path,
        arch=target.arch,
        platform=target.platform,
        cpu_caps=target_caps,
        cpu_caps_name=caps_name,
        epoch=epoch,
        revision=eff_revision,
        entry_modes=config.entry_modes,
        discovered_compiler=len(disc.compiler_entries),
        discovered_vault=len(disc.vault_entries),
        bundled_artifacts=n_arts,
        bundled_entry_stubs=n_estubs,
        bundled_ll_stubs=n_llstubs,
        captured_share=disc.captured_share,
        bundled_share=bundled_share,
        total_text_bytes=total_text_bytes,
        pack_bytes=pack_bytes,
        build_seconds=elapsed,
    )


##
# Wheel injection helper (atomic `.whl` update with exact `RECORD` hashes)


def _record_hash(data: bytes) -> str:
    digest = hashlib.sha256(data).digest()
    return 'sha256=' + base64.urlsafe_b64encode(digest).rstrip(b'=').decode('ascii')


def inject_bundle_into_wheel(
        wheel_path: str,
        bundle_dir: str,
        *,
        version: int = CACHE_FORMAT_VERSION,
        progress: ProgressCallback | None = None,
) -> dict[str, ta.Any]:
    """
    Insert bundled `.pvpack` (and `bundle-manifest.json`) files from `bundle_dir` into an existing `.whl` under
    `<pkg>/hir/vault/bundled/<version>/`, updating `<dist>.dist-info/RECORD` atomically without touching `_rt.so`
    or any other existing archive member.
    """

    rep = _Progress(progress)
    abs_whl = os.path.abspath(wheel_path)
    abs_bdir = os.path.abspath(bundle_dir)
    if not os.path.isfile(abs_whl):
        raise FileNotFoundError(f'wheel not found: {abs_whl}')
    if not os.path.isdir(abs_bdir):
        raise FileNotFoundError(f'bundle dir not found: {abs_bdir}')

    # Accept either `<dir>/<ver>` or `<dir>` directly.
    ver_sub = os.path.join(abs_bdir, str(version))
    src_dir = ver_sub if os.path.isdir(ver_sub) else abs_bdir

    prefix_in_whl = posixpath.join(_ROOT_PKG, 'hir', 'vault', BUNDLED_VAULT_DIRNAME, str(version))
    to_add: dict[str, bytes] = {}
    for entry in sorted(os.scandir(src_dir), key=lambda e: e.name):
        if not entry.is_file(follow_symlinks=True):
            continue
        if not (entry.name.endswith(PACK_EXT) or entry.name == BUNDLE_MANIFEST_FILENAME):
            continue
        with open(entry.path, 'rb') as f:
            to_add[posixpath.join(prefix_in_whl, entry.name)] = f.read()

    if not to_add:
        raise ValueError(f'no bundled {PACK_EXT} files found in {src_dir}')

    total_add_bytes = sum(len(v) for v in to_add.values())
    rep.log(
        f'wheel: injecting {len(to_add)} files ({total_add_bytes / (1024 * 1024):.2f} MiB) into {abs_whl}...',
    )

    fd, tmp_whl = tempfile.mkstemp(prefix='.tmp-bundle-', suffix='.whl', dir=os.path.dirname(abs_whl))
    os.close(fd)
    try:
        with zipfile.ZipFile(abs_whl, 'r') as zin:
            record_name: str | None = None
            for info in zin.infolist():
                if info.filename.endswith('.dist-info/RECORD'):
                    record_name = info.filename
                    break
            if record_name is None:
                raise ValueError(f'wheel has no .dist-info/RECORD: {abs_whl}')

            old_record_text = zin.read(record_name).decode('utf-8')
            old_rows = list(csv.reader(io.StringIO(old_record_text)))
            old_prefix = prefix_in_whl + '/'

            with zipfile.ZipFile(tmp_whl, 'w', compression=zipfile.ZIP_DEFLATED) as zout:
                for info in zin.infolist():
                    if info.filename == record_name or info.filename.startswith(old_prefix):
                        continue
                    # Preserve member bytes & metadata verbatim.
                    zout.writestr(info, zin.read(info.filename))

                for arcname, payload in sorted(to_add.items()):
                    # `.pvpack` is already zstd-compressed, so store uncompressed (`ZIP_STORED`) for zero double-deflate
                    # overhead and instant wheel extraction!
                    comp = zipfile.ZIP_STORED if arcname.endswith(PACK_EXT) else zipfile.ZIP_DEFLATED
                    zinfo = zipfile.ZipInfo(arcname, date_time=(2026, 1, 1, 0, 0, 0))
                    zinfo.compress_type = comp
                    zinfo.external_attr = 0o644 << 16
                    zout.writestr(zinfo, payload)

                # Rebuild RECORD keeping untouched rows + fresh SHA-256 rows for added bundle files.
                new_rows: list[list[str]] = []
                record_row: list[str] | None = None
                for row in old_rows:
                    if not row:
                        continue
                    if row[0] == record_name:
                        record_row = row
                        continue
                    if row[0].startswith(old_prefix):
                        continue
                    new_rows.append(row)

                for arcname, payload in sorted(to_add.items()):
                    new_rows.append([arcname, _record_hash(payload), str(len(payload))])
                new_rows.append(record_row if record_row is not None else [record_name, '', ''])

                rec_buf = io.StringIO()
                writer = csv.writer(rec_buf, lineterminator='\n')
                writer.writerows(new_rows)
                rec_info = zipfile.ZipInfo(record_name, date_time=(2026, 1, 1, 0, 0, 0))
                rec_info.compress_type = zipfile.ZIP_DEFLATED
                rec_info.external_attr = 0o644 << 16
                zout.writestr(rec_info, rec_buf.getvalue().encode('utf-8'))

        shutil.copymode(abs_whl, tmp_whl)
        os.replace(tmp_whl, abs_whl)
    except BaseException:
        try:
            os.unlink(tmp_whl)
        except OSError:
            pass
        raise

    return {
        'wheel': abs_whl,
        'added_files': sorted(to_add),
        'added_bytes': sum(len(v) for v in to_add.values()),
    }
