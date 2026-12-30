"""
Comprehensive tests for the LSM packfile vault, root-package `__pycache__/__paal__/<ver>/` routing,
live `.py`/`.pyc` compaction GC, fast epoch fingerprinting, `VaultConfig` integration, and vault CLI.
"""
import concurrent.futures as cf
import fcntl
import importlib.util
import json
import os
import pathlib
import py_compile
import subprocess
import sys
import textwrap
import time
import types

import pytest

from .... import api
from ..artifact import CachedArtifact
from ..artifact import HelperSlot
from ..artifact import HirMetadataSpec
from ..compact import compact_pack_dir
from ..compact import live_code_digests_for_source
from ..epoch import CACHE_FORMAT_VERSION
from ..epoch import compute_epoch
from ..epoch import current_epoch
from ..epoch import epoch_inputs
from ..keys import VariantSpec
from ..keys import code_digest
from ..pack import ENTRY_FLAG_HELD_BACK
from ..pack import Codec
from ..pack import EntryKind
from ..pack import PackFormatError
from ..pack import PackReader
from ..pack import PackWriteItem
from ..pack import pack_filename
from ..pack import parse_pack_filename
from ..pack import write_pack
from ..routing import PAAL_CACHE_DIRNAME
from ..routing import VaultRouter
from ..routing import VaultRouterConfig
from ..routing import discover_vault_dirs
from ..routing import pycache_vault_dir
from ..routing import resolve_root_package_dir
from ..store import PackCompactionConfig
from ..store import PackStore
from ..store import PackStoreConfig
from ..store import PackStoreIdentity
from ._phases import Phases


##


def _make_art(
        *,
        epoch: str = '0123456789abcdef',
        digest: bytes = b'\x11' * 32,
        arch: str = 'amd64',
        entry_mode: str = 'eval_frame',
        observed: bool = False,
        held_back: bool = False,
        qualname: str = 'dummy',
        text_byte: int = 0x90,
        text_len: int = 64,
) -> CachedArtifact:
    v = VariantSpec(
        arch=arch,
        kind='hir',
        entry_mode=entry_mode,
        direct_entries=True,
        observed=observed,
        watched_dicts=True,
    )
    hm = HirMetadataSpec(
        kind='hir',
        tier='optimizing',
        qualname=qualname,
        typed=4,
        generic=0,
        leaves=1,
        sides=0,
        has_loop=False,
        observed=observed,
        held_back=held_back,
        settled=not held_back,
        use_deps=True,
        direct_entry_eligible=True,
        frame_guards=(),
        site_leaves=(),
        int_binary_sites=(),
        inline_attr_sites=(),
        despecialized=(),
        spliced_sites=(),
        quiet_sites=(),
        big_int_sites=(),
        managed_dict_sites=(),
        reprofilable_sites=(),
    )
    text = bytes([text_byte]) * text_len
    return CachedArtifact(
        epoch=epoch,
        code_digest=digest,
        variant=v,
        text_bytes=text,
        pt_offset=len(text),
        patch_slots=(HelperSlot('Py_IncRef'),),
        arm64_relocs=(),
        validations=(),
        site_words=(),
        body_cells=(),
        dep_globals=(),
        dep_types=(),
        dep_funcs=(),
        records=(),
        pin_refs=(),
        hir_meta=hm,
    )


##
# 1. Fast epoch fingerprinting & build stamp


def test_fast_epoch_modes_and_build_stamp() -> None:
    fast_in = epoch_inputs(mode='fast')
    content_in = epoch_inputs(mode='content')
    assert {'python', '_rt', 'object_layout', 'paal/hir/vault/epoch.py'} <= fast_in.keys()
    assert {'python', '_rt', 'object_layout', 'paal/hir/vault/epoch.py'} <= content_in.keys()
    # Fast mode uses `size:mtime_ns`; content mode uses 64-hex SHA-256.
    assert ':' in fast_in['paal/hir/vault/epoch.py']
    assert len(content_in['paal/hir/vault/epoch.py']) == 64

    # When a build revision stamp is present, fast mode skips walking `.py` files entirely.
    stamped = epoch_inputs(mode='fast', revision='abc123def')
    assert stamped['revision'] == 'abc123def'
    assert not any('/' in k for k in stamped)
    assert compute_epoch(mode='fast', revision='abc123def') != compute_epoch(mode='fast', revision='999999999')
    assert current_epoch(mode='fast') == compute_epoch(mode='fast')


##
# 2. Packfile binary format, corruption, & MT concurrent pread


def test_packfile_roundtrip_filenames_corruption_and_mt_pread(tmp_path: pathlib.Path) -> None:
    # Filename parsing handles epochs containing underscores or hyphens.
    for ep in ('0123456789abcdef', 'epoch_a', 'dev-epoch-1'):
        fn = pack_filename('amd64', ep, 0)
        parsed = parse_pack_filename(fn)
        assert parsed is not None
        assert parsed.arch == 'amd64'
        assert parsed.epoch == ep
        assert parsed.level == 0
    assert parse_pack_filename('unrelated.pvpack') is None
    assert parse_pack_filename('.tmp.123.pvpack') is None

    items = [
        PackWriteItem(
            kind=int(EntryKind.ARTIFACT),
            key=bytes([i]) * 32,
            subkey=b'v' + bytes([i]),
            raw_bytes=(f'payload-{i}-' * 80).encode('utf-8'),
            flags=ENTRY_FLAG_HELD_BACK if (i % 2) else 0,
            source_relpath=f'sub/m{i % 3}.py',
            source_mtime_ns=123456789 + i,
            source_size=1000 + i,
            qualname=f'fn_{i}',
        )
        for i in range(12)
    ]
    items.append(PackWriteItem(
        kind=int(EntryKind.LL_STUB),
        key=b'll_int_arith',
        subkey=b'',
        raw_bytes=b'stub-bytes-' * 40,
        qualname='ll_int_arith',
    ))

    p = write_pack(str(tmp_path), arch='amd64', epoch='0123456789abcdef', level=0, items=items, compress=True)
    rdr = PackReader(p)
    try:
        assert rdr.header.format_ver == CACHE_FORMAT_VERSION
        assert rdr.header.arch == 'amd64'
        assert rdr.header.epoch == '0123456789abcdef'
        assert rdr.header.entry_count == len(items)
        # Compressible entries should have been stored with ZSTD.
        assert any(m.codec == Codec.ZSTD for m in rdr.entries)

        # Concurrent multi-threaded stateless `os.pread` reads across 8 threads.
        def _verify_all(round_idx: int) -> bool:
            for it in items:
                metas = rdr.lookup(it.kind, it.key)
                matched = [m for m in metas if m.subkey == it.subkey]
                assert len(matched) == 1
                m = matched[0]
                assert m.source_relpath == it.source_relpath
                assert m.source_mtime_ns == it.source_mtime_ns
                assert m.source_size == it.source_size
                assert m.qualname == it.qualname
                assert rdr.read_payload(m) == it.raw_bytes
            return round_idx >= 0

        with cf.ThreadPoolExecutor(max_workers=8) as pool:
            assert all(pool.map(_verify_all, range(16)))
    finally:
        rdr.close()

    # Corruption checks: truncated, bad footer, flipped payload byte.
    raw = pathlib.Path(p).read_bytes()
    bad_trunc = tmp_path / 'p-amd64-0123456789abcdef-L0-0000000000000001.pvpack'
    bad_trunc.write_bytes(raw[:20])
    with pytest.raises(PackFormatError):
        PackReader(str(bad_trunc))

    bad_ftr = bytearray(raw)
    bad_ftr[-10] ^= 0xFF
    bad_ftr_p = tmp_path / 'p-amd64-0123456789abcdef-L0-0000000000000002.pvpack'
    bad_ftr_p.write_bytes(bytes(bad_ftr))
    with pytest.raises(PackFormatError):
        PackReader(str(bad_ftr_p))

    bad_pay = bytearray(raw)
    bad_pay[60] ^= 0xFF
    bad_pay_p = tmp_path / 'p-amd64-0123456789abcdef-L0-0000000000000003.pvpack'
    bad_pay_p.write_bytes(bytes(bad_pay))
    r_bad = PackReader(str(bad_pay_p))
    try:
        with pytest.raises(PackFormatError):
            _ = [r_bad.read_payload(m) for m in r_bad.entries]
    finally:
        r_bad.close()


##
# 3. LSM PackStore layering, multi-variant coexistence, HELD_BACK, ENOENT retry, & flock


def test_lsm_packstore_layering_variants_held_back_and_concurrent_compaction(tmp_path: pathlib.Path) -> None:
    pack_dir = str(tmp_path / '10')
    ep = 'aaaabbbbccccdddd'
    dig = b'\x22' * 32

    ident = PackStoreIdentity(arch='amd64', epoch=ep)
    ro_cfg = PackStoreConfig(identity=ident, read_only=True)
    rw_cfg = PackStoreConfig(identity=ident, compaction=PackCompactionConfig(auto_compact=False))

    # Never creates directory on read-only miss.
    ro_store = PackStore(pack_dir, ro_cfg)
    assert ro_store.load_variants(dig.hex()) == ()
    assert not os.path.exists(pack_dir)

    # Two independent writers flush hooked & hookless variants into separate L0 packs.
    s1 = PackStore(pack_dir, rw_cfg)
    s2 = PackStore(pack_dir, rw_cfg)
    art_hooked = _make_art(epoch=ep, digest=dig, entry_mode='eval_frame', held_back=False, text_byte=0xA1)
    art_hookless = _make_art(epoch=ep, digest=dig, entry_mode='vectorcall', held_back=False, text_byte=0xB2)
    s1.save_artifact(art_hooked)
    s1.flush()
    s2.save_artifact(art_hookless)
    s2.flush()

    # A newer L0 pack with HELD_BACK for the same hooked variant must NOT shadow the settled hooked variant!
    s3 = PackStore(pack_dir, rw_cfg)
    art_held = _make_art(epoch=ep, digest=dig, entry_mode='eval_frame', held_back=True, text_byte=0xC3)
    s3.save_artifact(art_held)
    s3.flush()

    reader = PackStore(pack_dir, ro_cfg)
    loaded = reader.load_variants(dig.hex())
    assert len(loaded) == 2
    by_mode = {a.variant.entry_mode: a for a in loaded}
    assert by_mode['eval_frame'].hir_meta.held_back is False
    assert by_mode['eval_frame'].text_bytes[0] == 0xA1
    assert by_mode['vectorcall'].text_bytes[0] == 0xB2

    # Non-blocking flock skips cleanly while another holder holds `.compact.lock`.
    lock_fd = os.open(os.path.join(pack_dir, '.compact.lock'), os.O_CREAT | os.O_RDWR, 0o666)
    try:
        fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        skipped = s1.compact(force=True, blocking=False)
        assert skipped.skipped_locked is True
    finally:
        fcntl.flock(lock_fd, fcntl.LOCK_UN)
        os.close(lock_fd)

    # Compact all 3 L0 packs -> 1 L1 pack while `reader` still holds its pre-compaction readers open.
    # Also verify a foreign-arch (`arm64`) pack is NOT deleted when compacting `amd64`.
    arm_pack = write_pack(
        pack_dir,
        arch='arm64',
        epoch='stale_other_ep00',
        level=0,
        items=[PackWriteItem(kind=int(EntryKind.LL_STUB), key=b's', subkey=b'', raw_bytes=b'arm')],
    )
    stale_amd_pack = write_pack(
        pack_dir,
        arch='amd64',
        epoch='stale_amd_ep0000',
        level=0,
        items=[PackWriteItem(kind=int(EntryKind.LL_STUB), key=b's', subkey=b'', raw_bytes=b'old')],
    )
    res = s1.compact(force=True, blocking=True)
    assert res.packs_before == 3
    assert res.packs_after == 1
    assert res.entries_kept == 2
    assert res.entries_deduped == 1
    assert res.stale_packs_removed == 1
    assert os.path.isfile(arm_pack)
    assert not os.path.exists(stale_amd_pack)

    # `reader` seamlessly refreshes and reads both variants from the new L1 pack after old L0s were unlinked!
    reloaded = reader.load_variants(dig.hex())
    assert len(reloaded) == 2
    assert {a.variant.entry_mode for a in reloaded} == {'eval_frame', 'vectorcall'}

    for st in (ro_store, s1, s2, s3, reader):
        st.close()


##
# 4. Compaction with live `.py` / `.pyc` dead-code GC


def _compile_file_code_map(path: pathlib.Path) -> dict[str, bytes]:
    mod_code = compile(path.read_text(encoding='utf-8'), str(path), 'exec', dont_inherit=True)
    out: dict[str, bytes] = {}
    stack = [mod_code]
    while stack:
        c = stack.pop()
        out[c.co_qualname] = code_digest(c)
        for k in c.co_consts:
            if type(k) is types.CodeType:
                stack.append(k)
    return out


def test_compaction_live_py_and_pyc_gc(tmp_path: pathlib.Path) -> None:
    pkg_dir = tmp_path / 'mypkg'
    pkg_dir.mkdir()
    (pkg_dir / '__init__.py').write_text('', encoding='utf-8')

    file_a = pkg_dir / 'a.py'
    file_a.write_text('def f_keep(x):\n    return x + 1\n\ndef f_edit(x):\n    return x + 2\n', encoding='utf-8')
    file_b = pkg_dir / 'b.py'
    file_b.write_text('def g_del(x):\n    return x * 3\n', encoding='utf-8')
    file_c = pkg_dir / 'c.py'
    file_c.write_text('def h_sourceless(x):\n    return x * 5\n', encoding='utf-8')
    file_d = pkg_dir / 'd.py'
    file_d.write_text('def k_syntax(x):\n    return x + 7\n', encoding='utf-8')
    file_u = pkg_dir / 'untouched.py'
    file_u.write_text('def u_fn(x):\n    return x\n', encoding='utf-8')

    dig_a = _compile_file_code_map(file_a)
    dig_b = _compile_file_code_map(file_b)
    dig_c = _compile_file_code_map(file_c)
    dig_d = _compile_file_code_map(file_d)

    pack_dir = pycache_vault_dir(str(pkg_dir))
    ep = '1122334455667788'
    store = PackStore(
        pack_dir,
        PackStoreConfig(
            identity=PackStoreIdentity(arch='amd64', epoch=ep, pkg_root_dir=str(pkg_dir)),
            compaction=PackCompactionConfig(auto_compact=False),
        ),
    )

    def _save(rel: str, fpath: pathlib.Path | None, dig: bytes, qual: str) -> None:
        st = os.stat(fpath) if fpath is not None else None
        store.save_artifact(
            _make_art(epoch=ep, digest=dig, qualname=qual),
            source_relpath=rel,
            source_mtime_ns=st.st_mtime_ns if st is not None else 0,
            source_size=st.st_size if st is not None else 0,
        )

    _save('a.py', file_a, dig_a['f_keep'], 'f_keep')
    _save('a.py', file_a, dig_a['f_edit'], 'f_edit')
    _save('b.py', file_b, dig_b['g_del'], 'g_del')
    _save('c.py', file_c, dig_c['h_sourceless'], 'h_sourceless')
    _save('c.py', file_c, b'\xee' * 32, 'h_stale_in_c')
    _save('d.py', file_d, dig_d['k_syntax'], 'k_syntax')
    # Untouched file with a decorator-modified digest (e.g. `@compile_under_instrumentation`): fast stat keeps it!
    _save('untouched.py', file_u, b'\xdd' * 32, 'u_decorated')
    # Synthetic `<string>` code (`source_relpath == ''`): always kept!
    _save('', None, b'\xcc' * 32, 'dyn_exec')
    store.flush(compact=False)

    # 1. Edit `a.py` (changing ONLY `f_edit`) and compile fresh `.pyc` for `a.py`.
    time.sleep(0.01)
    file_a.write_text(
        'def f_keep(x):\n    return x + 1\n\ndef f_edit(x):\n    return x + 999\n',
        encoding='utf-8',
    )
    py_compile.compile(str(file_a), doraise=True)
    status_a, live_a, _, _ = live_code_digests_for_source(str(file_a))
    assert status_a == 'live' and live_a is not None
    assert dig_a['f_keep'] in live_a and dig_a['f_edit'] not in live_a

    # 2. Delete `b.py` completely (no `.pyc`).
    file_b.unlink()

    # 3. Make `c.py` sourceless `.pyc`-only.
    py_compile.compile(str(file_c), doraise=True)
    file_c.unlink()
    assert os.path.isfile(importlib.util.cache_from_source(str(file_c)))

    # 4. Break `d.py` with mid-save `SyntaxError` (must keep conservatively!).
    time.sleep(0.01)
    file_d.write_text('def k_syntax(:\n', encoding='utf-8')

    # Run compaction with live `.py`/`.pyc` GC!
    res = compact_pack_dir(
        pack_dir,
        arch='amd64',
        epoch=ep,
        pkg_root_dir=str(pkg_dir),
        check_sources=True,
        force=True,
        blocking=True,
    )
    assert res.packs_after == 1
    # Dropped: `f_edit` (edited in a.py), `g_del` (b.py deleted), `h_stale_in_c` (not in sourceless c.pyc) = 3!
    assert res.entries_gc_dropped == 3

    store.refresh(force=True)
    surviving = set(store.list_code_keys())
    assert dig_a['f_keep'].hex() in surviving
    assert dig_a['f_edit'].hex() not in surviving
    assert dig_b['g_del'].hex() not in surviving
    assert dig_c['h_sourceless'].hex() in surviving
    assert (b'\xee' * 32).hex() not in surviving
    assert dig_d['k_syntax'].hex() in surviving
    assert (b'\xdd' * 32).hex() in surviving
    assert (b'\xcc' * 32).hex() in surviving

    # Verify `f_keep`'s stat stamp was refreshed to `a.py`'s new stat!
    new_a_st = os.stat(file_a)
    a_metas = [m for m in store.list_entries() if m.source_relpath == 'a.py']
    assert len(a_metas) == 1
    assert a_metas[0].source_mtime_ns == new_a_st.st_mtime_ns
    assert a_metas[0].source_size == new_a_st.st_size

    # Also test `compile()` fallback when `.pyc` is missing/deleted and `a.py` is edited again!
    pyc_a = importlib.util.cache_from_source(str(file_a))
    if os.path.isfile(pyc_a):
        os.unlink(pyc_a)
    time.sleep(0.01)
    file_a.write_text('def f_keep(x):\n    return x + 12345\n', encoding='utf-8')
    res2 = compact_pack_dir(
        pack_dir,
        arch='amd64',
        epoch=ep,
        pkg_root_dir=str(pkg_dir),
        check_sources=True,
        force=True,
        blocking=True,
    )
    assert res2.entries_gc_dropped == 1
    store.refresh(force=True)
    assert dig_a['f_keep'].hex() not in set(store.list_code_keys())
    store.close()


##
# 5. Root-package `__pycache__/__paal__/<ver>/` routing & `.pyc` semantics


def test_root_package_routing_and_pyc_semantics(tmp_path: pathlib.Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import builtins

    # Create a nested package `vroute_pkg/sub/leaf.py` and a multi-dir PEP 420 namespace package `vroute_ns`.
    pkg_root = tmp_path / 'vroute_pkg'
    (pkg_root / 'sub').mkdir(parents=True)
    (pkg_root / '__init__.py').write_text('', encoding='utf-8')
    (pkg_root / 'sub' / '__init__.py').write_text('', encoding='utf-8')
    (pkg_root / 'sub' / 'leaf.py').write_text('def f(x):\n    return x + 1\n', encoding='utf-8')

    ns_a = tmp_path / 'ns_part_a' / 'vroute_ns'
    ns_b = tmp_path / 'ns_part_b' / 'vroute_ns'
    ns_a.mkdir(parents=True)
    ns_b.mkdir(parents=True)
    (ns_a / 'mod_a.py').write_text('def fa(x):\n    return x + 1\n', encoding='utf-8')
    (ns_b / 'mod_b.py').write_text('def fb(x):\n    return x + 2\n', encoding='utf-8')

    sys.path.insert(0, str(tmp_path))
    sys.path.insert(0, str(tmp_path / 'ns_part_a'))
    sys.path.insert(0, str(tmp_path / 'ns_part_b'))
    try:
        import vroute_ns.mod_a as ns_mod_a  # type: ignore[import-not-found]
        import vroute_ns.mod_b as ns_mod_b  # type: ignore[import-not-found]
        import vroute_pkg.sub.leaf as leaf_mod  # type: ignore[import-not-found]

        # Submodule `vroute_pkg.sub.leaf` routes to ROOT package `vroute_pkg/__pycache__/__paal__/<ver>/`!
        resolved = resolve_root_package_dir(leaf_mod.f.__code__, (leaf_mod.__dict__, builtins.__dict__))
        assert resolved == str(pkg_root)

        base_store_cfg = PackStoreConfig(
            identity=PackStoreIdentity(epoch='0123456789abcdef'),
            compaction=PackCompactionConfig(auto_compact=False),
        )
        router = VaultRouter(VaultRouterConfig(store=base_store_cfg))
        st, prov = router.store_for_code(leaf_mod.f.__code__, (leaf_mod.__dict__, builtins.__dict__), for_write=True)
        assert st is not None
        assert st.pack_dir == os.path.join(str(pkg_root), '__pycache__', PAAL_CACHE_DIRNAME, str(CACHE_FORMAT_VERSION))
        assert prov.relpath == 'sub/leaf.py'
        assert prov.mtime_ns > 0 and prov.size > 0

        # Multi-dir PEP 420 namespace package routes each submodule to its own namespace directory!
        ra = resolve_root_package_dir(ns_mod_a.fa.__code__, (ns_mod_a.__dict__, builtins.__dict__))
        rb = resolve_root_package_dir(ns_mod_b.fb.__code__, (ns_mod_b.__dict__, builtins.__dict__))
        assert ra == str(ns_a)
        assert rb == str(ns_b)

        # `sys.pycache_prefix` mirrors pycache vault paths under the configured prefix (CPython `.pyc` semantics).
        custom_prefix = str(tmp_path / 'custom_pycache')
        monkeypatch.setattr(sys, 'pycache_prefix', custom_prefix)
        prefixed_dir = pycache_vault_dir(str(pkg_root))
        assert prefixed_dir.startswith(custom_prefix + os.sep)
        assert prefixed_dir.endswith(os.path.join(PAAL_CACHE_DIRNAME, str(CACHE_FORMAT_VERSION)))
        monkeypatch.setattr(sys, 'pycache_prefix', None)

        # `sys.dont_write_bytecode = True` disables writes in pycache mode (read-only), matching `.pyc`.
        monkeypatch.setattr(sys, 'dont_write_bytecode', True)
        router_ro = VaultRouter(VaultRouterConfig(store=base_store_cfg))
        st_ro, _ = router_ro.store_for_code(leaf_mod.f.__code__, (leaf_mod.__dict__, builtins.__dict__), for_write=True)
        assert st_ro is not None and st_ro.read_only is True
        st_ro.save_artifact(_make_art(epoch='0123456789abcdef', digest=code_digest(leaf_mod.f.__code__)))
        assert st_ro.flush() is None
        assert not os.path.exists(st_ro.pack_dir)
        monkeypatch.setattr(sys, 'dont_write_bytecode', False)

        # Read-only `__pycache__` silently degrades to read-only (no crash), and uses `fallback_dir` if set.
        ro_pkg = tmp_path / 'ro_pkg'
        ro_pkg.mkdir()
        (ro_pkg / '__init__.py').write_text('def r(x):\n    return x\n', encoding='utf-8')
        ro_pycache = ro_pkg / '__pycache__'
        ro_pycache.mkdir()
        import ro_pkg as ro_mod  # type: ignore[import-not-found]

        os.chmod(ro_pycache, 0o500)
        try:
            fb_dir = str(tmp_path / 'fallback')
            router_fb = VaultRouter(VaultRouterConfig(fallback_dir=fb_dir, store=base_store_cfg))
            st_fb, _ = router_fb.store_for_code(ro_mod.r.__code__, (ro_mod.__dict__, builtins.__dict__), for_write=True)
            assert st_fb is not None
            dig_r = code_digest(ro_mod.r.__code__)
            st_fb.save_artifact(_make_art(epoch='0123456789abcdef', digest=dig_r))
            # If running as non-root, chmod 0o500 causes flush() to degrade silently to read-only.
            if os.geteuid() != 0:
                assert st_fb.flush() is None
                assert st_fb.read_only is True
                # Subsequent write routes cleanly to `fallback_dir`!
                st_fb2, _ = router_fb.store_for_code(
                    ro_mod.r.__code__,
                    (ro_mod.__dict__, builtins.__dict__),
                    for_write=True,
                )
                assert st_fb2 is not None and st_fb2.pack_dir == os.path.join(fb_dir, str(CACHE_FORMAT_VERSION))
                st_fb2.save_artifact(_make_art(epoch='0123456789abcdef', digest=dig_r))
                assert st_fb2.flush() is not None
            router_fb.close()
        finally:
            os.chmod(ro_pycache, 0o700)

        router.close()
        router_ro.close()
    finally:
        for p in (str(tmp_path), str(tmp_path / 'ns_part_a'), str(tmp_path / 'ns_part_b')):
            if p in sys.path:
                sys.path.remove(p)
        for m in list(sys.modules):
            if m.startswith(('vroute_pkg', 'vroute_ns', 'ro_pkg')):
                sys.modules.pop(m, None)


##
# 6. End-to-end `VaultConfig` + `__pycache__/__paal__/<ver>/` + `python -m paal.hir.vault` CLI


def test_end_to_end_vault_config_pycache_and_cli(tmp_path: pathlib.Path) -> None:
    # Verify `vault` is OFF by default and `engine='rote'` rejects `vault=True`.
    with pytest.raises(ValueError, match='vault is only supported'):
        api.install(engine='rote', vault=True)

    # Create a real temporary package `vdemo/sub/work.py`.
    pkg_dir = tmp_path / 'vdemo'
    (pkg_dir / 'sub').mkdir(parents=True)
    (pkg_dir / '__init__.py').write_text('', encoding='utf-8')
    (pkg_dir / 'sub' / '__init__.py').write_text('', encoding='utf-8')
    work_py = pkg_dir / 'sub' / 'work.py'
    work_py.write_text(
        textwrap.dedent("""
            def compute_keep(n: int) -> int:
                s = 0
                for i in range(n):
                    s += i * 3 + 1
                return s

            def compute_edit(n: int) -> int:
                s = 0
                for i in range(n):
                    s += i * 5 + 2
                return s
        """),
        encoding='utf-8',
    )

    # Use a temp fallback_dir ONLY to avoid creating packs in `/work/git/paal/__pycache__/__paal__`, while
    # `vdemo` writes directly into `<tmp_path>/vdemo/__pycache__/__paal__/<CACHE_FORMAT_VERSION>/`!
    runner = textwrap.dedent("""
        import json, os, sys, time
        import paal
        from paal import VaultConfig
        from paal.testing import wait_jit_idle

        pkg_parent, phase, stub_fallback = sys.argv[1], sys.argv[2], sys.argv[3]
        sys.path.insert(0, pkg_parent)
        import vdemo.sub.work as work

        vcfg = VaultConfig(
            enabled=True,
            read_only=(phase == 'reload'),
            include_modules=('vdemo',),
        )
        paal.install(threshold=2, compile_workers=0, direct_entries=True, vault=vcfg)
        try:
            # Point stubs store to stub_fallback (with hook disabled) so tests never write into repo `paal/__pycache__`.
            paal._rt.set_thread_disabled(True)
            try:
                eng = paal.runtime._RUNTIME._engine
                eng.router._stubs_store = eng.router._store_for_base_dir(stub_fallback)
            finally:
                paal._rt.set_thread_disabled(False)
            idle_timeout = 120.0 * float(os.environ.get('A64_PATIENCE', '1.0'))
            for rnd in range(6 if phase == 'train' else 2):
                for _ in range(15):
                    r1 = work.compute_keep(25)
                    r2 = work.compute_edit(25)
                assert wait_jit_idle(timeout=idle_timeout), f'wait_jit_idle timed out at round={rnd} ({idle_timeout}s)'
            md1 = paal.get_compiled_metadata(work.compute_keep.__code__) or {}
            md2 = paal.get_compiled_metadata(work.compute_edit.__code__) or {}
            print('JSON_RESULT:' + json.dumps({
                'r1': r1,
                'r2': r2,
                'from_cache_1': bool(md1.get('from_disk_cache')),
                'from_cache_2': bool(md2.get('from_disk_cache')),
                'hits': eng.stats.hits,
                'saved': eng.stats.saved,
                'errors': eng._cache_errors,
            }))
        finally:
            paal.shutdown()
    """)

    stub_fb = tmp_path / 'stub_box'
    stub_fb.mkdir()
    phases = Phases()

    def _run_phase(phase: str) -> dict:
        p = phases.run(runner, str(tmp_path), phase, str(stub_fb), label=phase)
        assert p.returncode == 0, f'[{phase}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
        for ln in p.stdout.splitlines():
            if ln.startswith('JSON_RESULT:'):
                return json.loads(ln[len('JSON_RESULT:'):])
        raise AssertionError(p.stdout + p.stderr)

    tr = _run_phase('train')
    assert not tr['errors']
    assert tr['saved'] >= 2

    # Packs must live directly in `vdemo/__pycache__/__paal__/<CACHE_FORMAT_VERSION>/` (NOT under `vdemo/sub/`)!
    expected_pack_dir = pkg_dir / '__pycache__' / PAAL_CACHE_DIRNAME / str(CACHE_FORMAT_VERSION)
    assert expected_pack_dir.is_dir()
    assert not (pkg_dir / 'sub' / '__pycache__' / PAAL_CACHE_DIRNAME).exists()
    pvpacks = [f for f in os.listdir(expected_pack_dir) if f.endswith('.pvpack')]
    assert len(pvpacks) >= 1

    # Reload phase hits disk cache straight from `vdemo/__pycache__/__paal__/<ver>/`!
    rl = _run_phase('reload')
    assert not rl['errors']
    assert rl['r1'] == tr['r1'] and rl['r2'] == tr['r2']
    assert rl['from_cache_1'] is True
    assert rl['from_cache_2'] is True
    assert rl['hits'] >= 2

    # Test `discover_vault_dirs` and `python -m paal.hir.vault info/compact/clean` CLI!
    discovered = discover_vault_dirs([str(pkg_dir)])
    assert discovered == [(str(pkg_dir), str(expected_pack_dir))]

    p_info = subprocess.run(
        [sys.executable, '-m', 'paal.hir.vault', '--json', 'info', '--list', str(pkg_dir)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert p_info.returncode == 0, p_info.stderr
    info_data = json.loads(p_info.stdout)
    assert len(info_data) == 1
    assert info_data[0]['entries']['artifact'] >= 2
    quals = {e['qualname'] for e in info_data[0]['entry_list']}
    assert {'compute_keep', 'compute_edit'} <= quals

    # Edit ONLY `compute_edit` in `vdemo/sub/work.py`, then compact via CLI -> GC drops dead `compute_edit`!
    time.sleep(0.01)
    work_py.write_text(
        textwrap.dedent("""
            def compute_keep(n: int) -> int:
                s = 0
                for i in range(n):
                    s += i * 3 + 1
                return s

            def compute_edit(n: int) -> int:
                s = 0
                for i in range(n):
                    s += i * 99 + 2
                return s
        """),
        encoding='utf-8',
    )
    p_cmp = subprocess.run(
        [sys.executable, '-m', 'paal.hir.vault', '--json', 'compact', '--force', str(pkg_dir)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert p_cmp.returncode == 0, p_cmp.stderr
    cmp_data = json.loads(p_cmp.stdout)
    assert cmp_data[0]['packs_after'] == 1
    assert cmp_data[0]['entries_gc_dropped'] >= 1

    p_info2 = subprocess.run(
        [sys.executable, '-m', 'paal.hir.vault', '--json', 'info', '--list', str(pkg_dir)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert p_info2.returncode == 0, p_info2.stderr
    quals_after = {e['qualname'] for e in json.loads(p_info2.stdout)[0]['entry_list']}
    assert 'compute_keep' in quals_after
    assert 'compute_edit' not in quals_after

    # Clean via CLI removes the version dir and empty `__paal__` dir cleanly.
    p_clean = subprocess.run(
        [sys.executable, '-m', 'paal.hir.vault', '--json', 'clean', str(pkg_dir)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert p_clean.returncode == 0, p_clean.stderr
    clean_data = json.loads(p_clean.stdout)
    assert clean_data['removed_dirs'] == 1
    assert not expected_pack_dir.exists()
    assert not (pkg_dir / '__pycache__' / PAAL_CACHE_DIRNAME).exists()


def test_install_without_vault_does_not_import_vault() -> None:
    script = (
        'import json, sys, paal\n'
        'from paal import VaultConfig\n'
        'paal.install()\n'
        'paal.shutdown()\n'
        'paal.install(vault=False)\n'
        'paal.shutdown()\n'
        'paal.install(vault=VaultConfig(enabled=False))\n'
        'paal.shutdown()\n'
        'vault_mods = sorted(m for m in sys.modules if "vault" in m)\n'
        'print(json.dumps(vault_mods))\n'
    )
    res = subprocess.run(
        [sys.executable, '-W', 'ignore', '-c', script],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res.returncode == 0, res.stderr
    assert json.loads(res.stdout.strip()) == []


def test_vault_isolates_strict_and_relaxed_memory_model_variants(tmp_path: pathlib.Path) -> None:
    """
    `VariantSpec.memory_model` MUST isolate `'strict'` and `'relaxed'` disk-cached variants:
    - training `'strict'` then loading `'relaxed'` MUST NOT cross-load the strict artifact,
    - training `'relaxed'` saves a separate variant into the same vault,
    - reloading BOTH `'strict'` and `'relaxed'` with `read_only=True` hits each mode's own cached artifact.
    """

    from ..keys import VariantSpec  # noqa: PLC0415

    vs_strict = VariantSpec(
        arch='amd64',
        kind='hir',
        entry_mode='hook',
        direct_entries=True,
        observed=False,
        watched_dicts=True,
        memory_model='strict',
    )
    vs_relaxed = VariantSpec(
        arch='amd64',
        kind='hir',
        entry_mode='hook',
        direct_entries=True,
        observed=False,
        watched_dicts=True,
        memory_model='relaxed',
    )
    assert vs_strict.tag() != vs_relaxed.tag()
    assert ':mm=strict' in vs_strict.tag()
    assert ':mm=relaxed' in vs_relaxed.tag()

    pkg_dir = tmp_path / 'mmv'
    pkg_dir.mkdir()
    (pkg_dir / '__init__.py').write_text('', encoding='utf-8')
    (pkg_dir / 'work.py').write_text(
        textwrap.dedent("""
            class Flag:
                __slots__ = ('flag',)

                def __init__(self, flag: int) -> None:
                    self.flag = flag

            def scan(s: Flag, box: list[int], n: int) -> int:
                bad = 0
                for _ in range(n):
                    bad += box[0] * (1 - s.flag)
                return bad
        """),
        encoding='utf-8',
    )

    runner = textwrap.dedent("""
        import json, os, sys
        import paal
        from paal import VaultConfig
        from paal.testing import wait_jit_idle

        pkg_parent, mm, read_only_s, cache_dir = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4]
        sys.path.insert(0, pkg_parent)
        import mmv.work as work

        vcfg = VaultConfig(
            enabled=True,
            cache_dir=cache_dir,
            read_only=(read_only_s == '1'),
            include_modules=('mmv',),
        )
        paal.install(
            threshold=2,
            compile_workers=0,
            direct_entries=True,
            memory_model=mm,
            vault=vcfg,
        )
        try:
            eng = paal.runtime._RUNTIME._engine
            f0 = work.Flag(0)
            f1 = work.Flag(1)
            idle_timeout = 120.0 * float(os.environ.get('A64_PATIENCE', '1.0'))
            for rnd in range(4):
                for _ in range(10):
                    r0 = work.scan(f0, [1], 8)
                    r1 = work.scan(f1, [1], 8)
                assert wait_jit_idle(timeout=idle_timeout), f'wait_jit_idle timed out at round={rnd} ({idle_timeout}s)'
            md = paal.get_compiled_metadata(work.scan.__code__) or {}
            print('JSON_RESULT:' + json.dumps({
                'r0': r0,
                'r1': r1,
                'from_cache': bool(md.get('from_disk_cache')),
                'hits': eng.stats.hits,
                'saved': eng.stats.saved,
                'errors': eng._cache_errors,
            }))
        finally:
            paal.shutdown()
    """)

    vdir = tmp_path / 'vault_mm'
    phases = Phases()

    def _run(mm: str, ro: bool, label: str) -> dict:
        p = phases.run(runner, str(tmp_path), mm, '1' if ro else '0', str(vdir), label=label)
        assert p.returncode == 0, f'[{label}] rc={p.returncode}\n{p.stdout}\n{p.stderr}'
        for ln in p.stdout.splitlines():
            if ln.startswith('JSON_RESULT:'):
                return json.loads(ln[len('JSON_RESULT:'):])
        raise AssertionError(p.stdout + p.stderr)

    # 1. Train strict.
    t_s = _run('strict', False, 'train_strict')
    assert not t_s['errors']
    assert t_s['r0'] == 8 and t_s['r1'] == 0
    assert t_s['from_cache'] is False
    assert t_s['saved'] >= 1

    # 2. Reload relaxed with read_only=True MUST MISS (never cross-load strict variant!).
    m_r = _run('relaxed', True, 'miss_relaxed')
    assert not m_r['errors']
    assert m_r['r0'] == 8 and m_r['r1'] == 0
    assert m_r['from_cache'] is False

    # 3. Train relaxed (saves its own variant alongside strict).
    t_r = _run('relaxed', False, 'train_relaxed')
    assert not t_r['errors']
    assert t_r['from_cache'] is False
    assert t_r['saved'] >= 1

    # 4. Read-only reload in BOTH strict and relaxed MUST HIT!
    h_s = _run('strict', True, 'hit_strict')
    assert not h_s['errors']
    assert h_s['from_cache'] is True
    assert h_s['r0'] == 8 and h_s['r1'] == 0

    h_r = _run('relaxed', True, 'hit_relaxed')
    assert not h_r['errors']
    assert h_r['from_cache'] is True
    assert h_r['r0'] == 8 and h_r['r1'] == 0
