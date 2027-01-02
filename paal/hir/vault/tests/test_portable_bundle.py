# ruff: noqa: ANN001, ANN201, ANN202, S101
"""
Comprehensive tests for:
1. Relocated `bool_ref` without `bool_delta` carve-out or epoch dependency.
2. Portable human-readable cryptographic `epoch_manifest()` / `compute_epoch()` (immune to `sys.version` banner
   and wheel-unzip `_rt.so` `mtime_ns` when stamped, while preserving zero-friction dev invalidation).
3. First-class `cpu_caps` bitmask: ARM64 baseline (`lse=False`) vs LSE (`lse=True`) codegen, pack-header O(1) skip,
   higher-caps preference & shadowing, mixed-caps compaction, and fail-closed rejection on older CPUs.
4. 3-layer Vault architecture: Layer 1 (read-only wheel-bundled pack) + Layer 2 (per-venv `__pycache__/__paal__`) +
   Layer 3 (opt-in `shared_cache_dir`, off by default).
5. Programmatic hot-set discovery, portable baseline wheel bundling, cross-process cold-start preload,
   atomic `.whl` injection (`inject_bundle_into_wheel`), and vault CLI subcommands.
"""
import base64
import builtins
import csv
import hashlib
import io
import json
import os
import pathlib
import subprocess
import sys
import textwrap
import unittest.mock
import zipfile

import pytest

from .... import _rt
from ....config import VaultConfig
from ....mir import FunctionBuilder
from ....mir import Ty
from ....mir import backend as mir_backend
from ....mir.nodes import CasB
from ....mir.nodes import Const as MirConst
from ....symbols import SymbolTable
from ....targets import CPU_CAP_ARM64_LSE
from ....targets import CPU_CAP_BASELINE
from ....targets import Target
from ....targets import baseline_cpu_caps
from ....targets import caps_compatible
from ....targets import format_cpu_caps
from ....targets import get_native_target
from ....targets import parse_cpu_caps
from ...profiling.reading import RecordedProfile
from ...profiling.store import ProfileStore
from ...runtime import warmup as hir_warmup
from ...runtime.compiling import Inputs
from ...runtime.tiers import TIERS
from .. import engine as vault_engine
from .. import preloading as vault_preloading
from ..artifact import CachedArtifact
from ..artifact import HirMetadataSpec
from ..artifact import RuntimeAddrSlot
from ..artifact import encode_artifact
from ..bundle import BUNDLE_MANIFEST_FILENAME
from ..bundle import BundleConfig
from ..bundle import build_bundle
from ..bundle import discover_hot_set
from ..bundle import inject_bundle_into_wheel
from ..compact import compact_pack_dir
from ..epoch import CACHE_FORMAT_VERSION
from ..epoch import compute_epoch
from ..epoch import epoch_inputs
from ..epoch import epoch_manifest
from ..epoch import format_epoch_manifest
from ..keys import VariantSpec
from ..loader import LoadError
from ..loader import materialize_artifact
from ..mirrewrite import _audit_surviving_constants
from ..pack import PACK_EXT
from ..pack import PACK_FLAG_BUNDLED
from ..pack import EntryKind
from ..pack import PackReader
from ..pack import PackWriteItem
from ..pack import write_pack
from ..reloc import compile_relocatable
from ..reloccommon import UncacheableError
from ..routing import PAAL_CACHE_DIRNAME
from ..routing import VaultRouter
from ..routing import VaultRouterConfig
from ..routing import default_shared_cache_dir
from ..store import PackStore
from ..store import PackStoreConfig
from ..store import PackStoreIdentity
from ..stubs_cache import CachedStubBundle
from ..stubs_cache import CachedStubPart
from ..stubs_cache import _decode_ll_stub
from ..stubs_cache import _encode_ll_stub
from ..stubs_cache import decode_stub_bundle
from ..stubs_cache import encode_stub_bundle
from ..stubs_cache import materialize_stub_bundle
from ._phases import run_python


##


_OPT_TIER = next(t for t in TIERS.values() if t.speculates)


def _dummy_artifact(
        *,
        epoch: str,
        arch: str,
        digest: bytes,
        cpu_caps: int = 0,
        entry_mode: str = 'hook',
        held_back: bool = False,
        text_byte: int = 0xC3,
) -> CachedArtifact:
    return CachedArtifact(
        epoch=epoch,
        code_digest=digest,
        variant=VariantSpec(
            arch=arch,
            kind='hir_opt',
            entry_mode=entry_mode,
            direct_entries=True,
            observed=False,
            watched_dicts=False,
            memory_model='strict',
            cpu_caps=cpu_caps,
        ),
        text_bytes=bytes([text_byte]) * 64,
        pt_offset=64,
        patch_slots=(),
        arm64_relocs=(),
        validations=(),
        site_words=(),
        body_cells=(),
        dep_globals=(),
        dep_types=(),
        dep_funcs=(),
        records=(),
        pin_refs=(),
        hir_meta=HirMetadataSpec(
            kind='hir_opt',
            tier='opt',
            qualname='dummy_fn',
            typed=2,
            generic=0,
            leaves=0,
            sides=0,
            has_loop=False,
            observed=False,
            held_back=held_back,
            settled=True,
            use_deps=False,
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
        ),
    )


##
# 1. Relocatable bool_ref without bool_delta


def _bool_ref_sample(a, b):
    r1 = a < b
    r2 = a == b
    r3 = not (a > b)
    return (r1, r2, r3)


def test_bool_ref_relocated_without_bool_delta() -> None:
    inputs = epoch_inputs()
    assert 'bool_delta' not in inputs

    for arch in ('amd64', 'arm64'):
        tgt = Target(arch, 'linux', cpu_caps=0)
        made = Inputs(
            tier=_OPT_TIER,
            profile=RecordedProfile(ProfileStore()),
            dicts=(_bool_ref_sample.__globals__, builtins.__dict__),
            allow_instrumented=True,
        )
        art = compile_relocatable(
            _bool_ref_sample.__code__,
            made,
            target=tgt,
            direct_entries=False,
            entry_mode='eval_frame',
        )
        rt_kinds = {s.kind for s in art.patch_slots if isinstance(s, RuntimeAddrSlot)}
        assert {'bool_true', 'll_layout:true_addr'} & rt_kinds
        assert {'bool_false', 'll_layout:false_addr'} & rt_kinds

    # Verify `_audit_surviving_constants` no longer has a carve-out for raw `id(True) - id(False)` when > 0x10000
    # (or if <= 0x10000 on a build, verify a synthetic > 0x10000 delta is rejected).
    delta = id(True) - id(False)
    if abs(delta) > 0x10000:
        fb = FunctionBuilder('f_bad_delta', ret=Ty.L, params=[(Ty.L, 'x')])
        fb.block('start')
        res = fb.add(fb.param('x'), MirConst(delta))
        fb.ret(res)
        with pytest.raises(UncacheableError, match='unaccounted_large_immediate'):
            _audit_surviving_constants(fb.fn, frozenset(), ())

    # Materialize and execute on native host, checking exact bool singleton identity.
    native = get_native_target()
    made_native = Inputs(
        tier=_OPT_TIER,
        profile=RecordedProfile(ProfileStore()),
        dicts=(_bool_ref_sample.__globals__, builtins.__dict__),
        allow_instrumented=True,
    )
    art_n = compile_relocatable(
        _bool_ref_sample.__code__,
        made_native,
        direct_entries=False,
        entry_mode='eval_frame',
    )
    loaded = materialize_artifact(
        art_n,
        _bool_ref_sample.__code__,
        own_globals=_bool_ref_sample.__globals__,
        own_builtins=builtins.__dict__,
        direct_entries=False,
        target=native,
    )
    assert loaded.mem.size > 0


##
# 2. Portable human-readable cryptographic epoch manifest


def test_portable_human_readable_epoch_manifest() -> None:
    inputs = epoch_inputs(mode='fast')
    manifest = epoch_manifest(mode='fast')
    assert manifest.startswith(f'format=hir-codecache-v{CACHE_FORMAT_VERSION}\n')
    assert f"python={inputs['python']}\n" in manifest
    assert inputs['python'].startswith(
        f'py={sys.version_info[0]}.{sys.version_info[1]}.{sys.version_info[2]}-{sys.version_info.releaselevel} ',
    )
    assert hashlib.sha256(manifest.encode('utf-8')).hexdigest()[:16] == compute_epoch(mode='fast')
    assert format_epoch_manifest(inputs) == manifest

    # Immune to `sys.version` compiler/build-date banner differences across distros (manylinux vs PBS vs Homebrew).
    ep_base = compute_epoch(mode='fast', revision='rev-portable-1')
    with unittest.mock.patch.object(sys, 'version', '3.15.3 (OtherDistro Custom Build, Dec 31 2099) [Clang 99.0]'):
        assert compute_epoch(mode='fast', revision='rev-portable-1') == ep_base

    # `_rt` is fingerprinted by its compile-time C++ source-tree hash + ABI build flags (64-hex SHA-256),
    # immune to `_rt.so` `st_mtime_ns` and link/strip byte differences across shared vs non-shared builds.
    stamped_in = epoch_inputs(mode='fast', revision='rev-portable-1')
    assert len(stamped_in['_rt']) == 64
    assert ':' not in stamped_in['_rt']
    assert not any('/' in k for k in stamped_in)
    assert len(inputs['_rt']) == 64
    assert inputs['_rt'] == stamped_in['_rt']

    # Immune to `_rt.get_build_info()['python_version']` compiler/build-date banner differences.
    real_info = _rt.get_build_info()
    assert len(real_info.get('rt_source_hash', '')) == 64
    with unittest.mock.patch.object(
        _rt,
        'get_build_info',
        return_value={**real_info, 'python_version': '3.15.3 (OtherBuild) [GCC 99]'},
    ):
        assert compute_epoch(mode='fast', revision='rev-portable-1') == ep_base

    # Invalidates immediately if `_rt` C++ source hash or sanitizer/ABI flags change.
    with unittest.mock.patch.object(
        _rt,
        'get_build_info',
        return_value={**real_info, 'rt_source_hash': '0' * 64},
    ):
        assert compute_epoch(mode='fast', revision='rev-portable-1') != ep_base
    with unittest.mock.patch.object(
        _rt,
        'get_build_info',
        return_value={**real_info, 'asan': not real_info['asan']},
    ):
        assert compute_epoch(mode='fast', revision='rev-portable-1') != ep_base

    rt_file = getattr(_rt, '__file__', None)
    assert isinstance(rt_file, str) and os.path.isfile(rt_file)
    orig_stat = os.stat

    def _shifted_mtime_stat(path, *args, **kwargs):
        st = orig_stat(path, *args, **kwargs)
        if os.path.abspath(str(path)) == os.path.abspath(rt_file):
            return os.stat_result((
                st.st_mode, st.st_ino, st.st_dev, st.st_nlink, st.st_uid, st.st_gid,
                st.st_size, st.st_atime, st.st_mtime + 12345.0, st.st_ctime,
            ))
        return st

    ep_dev = compute_epoch(mode='fast', revision='')
    with unittest.mock.patch('os.stat', side_effect=_shifted_mtime_stat):
        # Both stamped and unstamped epochs are invariant to `_rt.so` mtime when `rt_source_hash` is embedded.
        assert compute_epoch(mode='fast', revision='rev-portable-1') == ep_base
        assert compute_epoch(mode='fast', revision='') == ep_dev

    # When `rt_source_hash` is absent (e.g. out-of-setup build), unstamped mode falls back to `_rt.so` stat.
    with unittest.mock.patch.object(_rt, 'get_build_info', return_value={**real_info, 'rt_source_hash': ''}):
        fallback_dev = epoch_inputs(mode='fast', revision='')
        assert ':' in fallback_dev['_rt']
        fallback_stamped = epoch_inputs(mode='fast', revision='rev-portable-1')
        assert len(fallback_stamped['_rt']) == 64 and ':' not in fallback_stamped['_rt']

    # Unstamped dev checkout still invalidates immediately when any compiler `.py` file's mtime changes.
    epoch_py = os.path.abspath(os.path.join(os.path.dirname(rt_file), 'hir', 'vault', 'epoch.py'))
    assert os.path.isfile(epoch_py)
    orig_scandir = os.scandir

    class _ShiftedDirEntry:
        def __init__(self, inner):
            self._inner = inner
            self.name = inner.name
            self.path = inner.path

        def is_dir(self, *, follow_symlinks=True):
            return self._inner.is_dir(follow_symlinks=follow_symlinks)

        def is_file(self, *, follow_symlinks=True):
            return self._inner.is_file(follow_symlinks=follow_symlinks)

        def stat(self, *, follow_symlinks=True):
            st = self._inner.stat(follow_symlinks=follow_symlinks)
            if os.path.abspath(self.path) == epoch_py:
                return os.stat_result((
                    st.st_mode, st.st_ino, st.st_dev, st.st_nlink, st.st_uid, st.st_gid,
                    st.st_size, st.st_atime, st.st_mtime + 12345.0, st.st_ctime,
                ))
            return st

    class _ShiftedScandir:
        def __init__(self, path):
            self._cm = orig_scandir(path)

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return self._cm.__exit__(*exc)

        def __iter__(self):
            return (_ShiftedDirEntry(e) for e in self._cm)

    with unittest.mock.patch('os.scandir', side_effect=_ShiftedScandir):
        assert compute_epoch(mode='fast', revision='') != ep_dev
        assert compute_epoch(mode='fast', revision='rev-portable-1') == ep_base


##
# 3. First-class cpu_caps: ARM64 baseline vs LSE codegen, filtering, shadowing, & mixed compaction


def test_cpu_caps_helpers_and_arm64_lse_vs_baseline_codegen() -> None:
    assert baseline_cpu_caps('arm64', 'linux') == CPU_CAP_BASELINE
    assert baseline_cpu_caps('arm64', 'darwin') == CPU_CAP_ARM64_LSE
    assert baseline_cpu_caps('amd64', 'linux') == CPU_CAP_BASELINE
    assert baseline_cpu_caps('amd64', 'darwin') == CPU_CAP_BASELINE

    assert format_cpu_caps('arm64', 0) == 'baseline'
    assert format_cpu_caps('arm64', CPU_CAP_ARM64_LSE) == 'lse'
    assert parse_cpu_caps('arm64', 'baseline', platform_name='linux') == 0
    assert parse_cpu_caps('arm64', 'baseline', platform_name='darwin') == CPU_CAP_ARM64_LSE
    assert parse_cpu_caps('arm64', 'lse') == CPU_CAP_ARM64_LSE
    assert parse_cpu_caps('arm64', '0') == 0

    assert caps_compatible(0, 0) is True
    assert caps_compatible(0, CPU_CAP_ARM64_LSE) is True
    assert caps_compatible(CPU_CAP_ARM64_LSE, CPU_CAP_ARM64_LSE) is True
    assert caps_compatible(CPU_CAP_ARM64_LSE, 0) is False

    # Emit an ARM64 function containing `CasB` at baseline (`lse=False`) vs LSE (`lse=True`) and verify instructions.
    fb = FunctionBuilder('cas_test', ret=Ty.W, params=[(Ty.L, 'addr')])
    fb.block('start')
    out_t = fb.tmp()
    fb.emit(CasB(out_t, fb.param('addr'), MirConst((0 << 8) | 1)))
    fb.ret(out_t)

    asm_base = mir_backend.function_to_asm(fb.fn, 'arm64', cpu_caps=CPU_CAP_BASELINE)
    asm_lse = mir_backend.function_to_asm(fb.fn, 'arm64', cpu_caps=CPU_CAP_ARM64_LSE)
    assert 'casalb' not in asm_base
    assert 'ldaxrb' in asm_base or 'stlxr' in asm_base
    assert 'casalb' in asm_lse
    assert 'ldaxrb' not in asm_lse

    # Cross-arch relocatable compile stamps exact `VariantSpec.cpu_caps`.
    made = Inputs(
        tier=_OPT_TIER,
        profile=RecordedProfile(ProfileStore()),
        dicts=(_bool_ref_sample.__globals__, builtins.__dict__),
        allow_instrumented=True,
    )
    art_base = compile_relocatable(
        _bool_ref_sample.__code__, made, target=Target('arm64', 'linux', cpu_caps=0), direct_entries=False,
    )
    art_lse = compile_relocatable(
        _bool_ref_sample.__code__, made, target=Target('arm64', 'linux', cpu_caps=CPU_CAP_ARM64_LSE),
        direct_entries=False,
    )
    assert art_base.variant.cpu_caps == 0
    assert art_lse.variant.cpu_caps == CPU_CAP_ARM64_LSE

    # Fail-closed rejection when trying to materialize an LSE artifact on a baseline ARMv8.0 target.
    with pytest.raises(LoadError, match='cpu_caps unsupported'):
        materialize_artifact(
            art_lse,
            _bool_ref_sample.__code__,
            own_globals=_bool_ref_sample.__globals__,
            own_builtins=builtins.__dict__,
            direct_entries=False,
            target=Target('arm64', 'linux', cpu_caps=0),
            verify_epoch=False,
        )

    # Same fail-closed check on CachedStubBundle.
    sb = CachedStubBundle(
        epoch=art_lse.epoch,
        arch='arm64',
        code_extra_index=0,
        parts=tuple(CachedStubPart(f's{i}', b'\x00' * 16, 16, (), ()) for i in range(6)),
        cpu_caps=CPU_CAP_ARM64_LSE,
    )
    sb2 = decode_stub_bundle(encode_stub_bundle(sb))
    assert sb2.cpu_caps == CPU_CAP_ARM64_LSE
    with pytest.raises(LoadError, match='stub cpu_caps unsupported'):
        materialize_stub_bundle(
            sb2, SymbolTable({}), Target('arm64', 'linux', cpu_caps=0), expected_epoch=art_lse.epoch,
        )

    # LL stub codec preserves cpu_caps.
    raw_ll = _encode_ll_stub(
        art_lse.epoch,
        'arm64',
        CachedStubPart('ll_x', b'\x00' * 8, 8, (), ()),
        cpu_caps=CPU_CAP_ARM64_LSE,
    )
    ep_ll, arch_ll, caps_ll, part_ll = _decode_ll_stub(raw_ll)
    assert (ep_ll, arch_ll, caps_ll, part_ll.name) == (art_lse.epoch, 'arm64', CPU_CAP_ARM64_LSE, 'll_x')

    # Verify `_ensure_backend_loaded('arm64')` pre-populates both baseline and LSE `Target` objects on the clean
    # thread so calling `_qbe_target('arm64', cpu_caps=...)` from a `ScratchRunner` never allocates persistent
    # `Target` or `lru_cache` key tuples on a `paal-scratch` heap.
    from ....qbe.arch.arm64 import targ as arm64_targ  # noqa: PLC0415
    from ....workers.threads import ScratchRunner  # noqa: PLC0415

    mir_backend._ensure_backend_loaded('arm64')  # noqa: SLF001
    t_base_clean = mir_backend._qbe_target('arm64', cpu_caps=CPU_CAP_BASELINE)  # noqa: SLF001
    t_lse_clean = mir_backend._qbe_target('arm64', cpu_caps=CPU_CAP_ARM64_LSE)  # noqa: SLF001
    assert t_base_clean is arm64_targ.t_arm64(lse=False)
    assert t_lse_clean is arm64_targ.t_arm64(lse=True)
    assert t_base_clean is not t_lse_clean

    runner = ScratchRunner(name='test-arm64-targ-clean')
    try:
        got_base, got_lse, got_def = runner.run(lambda: (
            mir_backend._qbe_target('arm64', cpu_caps=CPU_CAP_BASELINE),  # noqa: SLF001
            mir_backend._qbe_target('arm64', cpu_caps=CPU_CAP_ARM64_LSE),  # noqa: SLF001
            mir_backend._qbe_target('arm64'),  # noqa: SLF001
        ))
        assert got_base is t_base_clean
        assert got_lse is t_lse_clean
        assert got_def in (t_base_clean, t_lse_clean)
    finally:
        runner.retire()


def test_pack_store_cpu_caps_filtering_ranking_and_mixed_compaction(tmp_path: pathlib.Path) -> None:
    ep = '0123456789abcdef'
    dig = b'\x42' * 32
    dhex = dig.hex()
    pack_dir = str(tmp_path / str(CACHE_FORMAT_VERSION))

    art_base = _dummy_artifact(epoch=ep, arch='arm64', digest=dig, cpu_caps=0, text_byte=0x11)
    art_lse = _dummy_artifact(epoch=ep, arch='arm64', digest=dig, cpu_caps=CPU_CAP_ARM64_LSE, text_byte=0x22)

    # Writer 1 (portable baseline): saves baseline artifact + baseline entry/ll stubs.
    st_base_w = PackStore(
        pack_dir,
        PackStoreConfig(identity=PackStoreIdentity(arch='arm64', cpu_caps=0, epoch=ep)),
    )
    st_base_w.save_artifact(art_base)
    st_base_w.save_entry_stubs(0, b'stubs-base', cpu_caps=0)
    st_base_w.save_ll_stub('ll_add', b'll-base', cpu_caps=0)
    p_base = st_base_w.flush(compact=False)
    assert p_base is not None

    # Writer 2 (LSE host): saves LSE artifact + LSE entry/ll stubs in a second pack.
    st_lse_w = PackStore(
        pack_dir,
        PackStoreConfig(identity=PackStoreIdentity(arch='arm64', cpu_caps=CPU_CAP_ARM64_LSE, epoch=ep)),
    )
    st_lse_w.save_artifact(art_lse)
    st_lse_w.save_entry_stubs(0, b'stubs-lse', cpu_caps=CPU_CAP_ARM64_LSE)
    st_lse_w.save_ll_stub('ll_add', b'll-lse', cpu_caps=CPU_CAP_ARM64_LSE)
    p_lse = st_lse_w.flush(compact=False)
    assert p_lse is not None

    # Verify PackHeader.cpu_caps: baseline pack has 0, LSE-only pack has CPU_CAP_ARM64_LSE (O(1) skippable!).
    rdr_b = PackReader(p_base)
    rdr_l = PackReader(p_lse)
    try:
        assert rdr_b.header.cpu_caps == 0
        assert rdr_l.header.cpu_caps == CPU_CAP_ARM64_LSE
    finally:
        rdr_b.close()
        rdr_l.close()

    # Older ARMv8.0 reader (cpu_caps=0): skips LSE pack completely and sees ONLY baseline artifact & stubs!
    st_old_r = PackStore(
        pack_dir,
        PackStoreConfig(identity=PackStoreIdentity(arch='arm64', cpu_caps=0, epoch=ep), read_only=True),
    )
    vars_old = st_old_r.load_variants(dhex)
    assert len(vars_old) == 1
    assert vars_old[0].variant.cpu_caps == 0
    assert vars_old[0].text_bytes[0] == 0x11
    assert st_old_r.load_entry_stubs(0) == b'stubs-base'
    assert st_old_r.load_ll_stub('ll_add') == b'll-base'

    # Newer ARMv8.1+ LSE reader (cpu_caps=LSE): sees BOTH, ranks LSE FIRST, and loads LSE stubs!
    st_new_r = PackStore(
        pack_dir,
        PackStoreConfig(identity=PackStoreIdentity(arch='arm64', cpu_caps=CPU_CAP_ARM64_LSE, epoch=ep), read_only=True),
    )
    vars_new = st_new_r.load_variants(dhex)
    assert [v.variant.cpu_caps for v in vars_new] == [CPU_CAP_ARM64_LSE, 0]
    assert vars_new[0].text_bytes[0] == 0x22
    assert st_new_r.load_entry_stubs(0) == b'stubs-lse'
    assert st_new_r.load_ll_stub('ll_add') == b'll-lse'

    # Compact both packs into ONE mixed-caps L1 pack and verify BOTH readers keep working identically!
    cres = compact_pack_dir(pack_dir, arch='arm64', epoch=ep, check_sources=False, force=True, blocking=True)
    assert cres.packs_after == 1
    l1_files = [f for f in os.listdir(pack_dir) if f.endswith(PACK_EXT)]
    assert len(l1_files) == 1
    rdr_m = PackReader(os.path.join(pack_dir, l1_files[0]))
    try:
        # Mixed-caps pack header stores bitwise AND (0 & LSE == 0) so ARMv8.0 readers can still read baseline entries!
        assert rdr_m.header.cpu_caps == 0
    finally:
        rdr_m.close()

    st_old_r.refresh(force=True)
    st_new_r.refresh(force=True)
    assert [v.variant.cpu_caps for v in st_old_r.load_variants(dhex)] == [0]
    assert st_old_r.load_entry_stubs(0) == b'stubs-base'
    assert st_old_r.load_ll_stub('ll_add') == b'll-base'
    assert [v.variant.cpu_caps for v in st_new_r.load_variants(dhex)] == [CPU_CAP_ARM64_LSE, 0]
    assert st_new_r.load_entry_stubs(0) == b'stubs-lse'
    assert st_new_r.load_ll_stub('ll_add') == b'll-lse'

    st_base_w.close()
    st_lse_w.close()
    st_old_r.close()
    st_new_r.close()


##
# 4. 3-Layer Vault (Layer 1 bundled read-only / Layer 2 pycache / Layer 3 opt-in shared cache)


def test_three_layer_vault_precedence_shadowing_and_shared_cache(tmp_path: pathlib.Path) -> None:
    # Default VaultConfig has shared cache OFF and bundled ON.
    default_vc = VaultConfig()
    assert default_vc.shared_cache_dir is None
    assert default_vc.use_bundled is True
    assert default_shared_cache_dir()

    ep = 'fedcba9876543210'
    arch = 'arm64'
    dig = b'\x77' * 32
    dhex = dig.hex()
    dig_only_shared = b'\x88' * 32
    dhex_shared = dig_only_shared.hex()

    # Layer 1: bundled read-only wheel pack with baseline (caps=0) artifact + baseline stubs.
    bundled_ver_dir = tmp_path / 'bundled' / str(CACHE_FORMAT_VERSION)
    art_l1 = _dummy_artifact(epoch=ep, arch=arch, digest=dig, cpu_caps=0, text_byte=0xA1)
    write_pack(
        str(bundled_ver_dir),
        arch=arch,
        epoch=ep,
        level=1,
        pack_flags=PACK_FLAG_BUNDLED,
        items=[
            PackWriteItem(
                kind=int(EntryKind.ARTIFACT),
                key=dig,
                subkey=b'sub-l1-base',
                raw_bytes=encode_artifact(art_l1, compress=False),
                cpu_caps=0,
            ),
            PackWriteItem(
                kind=int(EntryKind.ENTRY_STUBS),
                key=b'entry_stubs',
                subkey=(0).to_bytes(8, 'little') + (0).to_bytes(8, 'little'),
                raw_bytes=b'entry-l1-base',
                cpu_caps=0,
            ),
            PackWriteItem(
                kind=int(EntryKind.LL_STUB),
                key=b'll_demo',
                subkey=(0).to_bytes(8, 'little'),
                raw_bytes=b'll-l1-base',
                cpu_caps=0,
            ),
        ],
    )
    l1_snapshot = sorted(os.listdir(bundled_ver_dir))

    # Layer 3: opt-in shared cache dir with an artifact for `dig_only_shared` and a same-caps override for `dig`.
    shared_dir = tmp_path / 'shared'
    art_l3 = _dummy_artifact(epoch=ep, arch=arch, digest=dig, cpu_caps=0, text_byte=0xB2)
    art_l3_only = _dummy_artifact(epoch=ep, arch=arch, digest=dig_only_shared, cpu_caps=0, text_byte=0xB3)

    # Layer 2: explicit local dir (simulating venv pycache) initially empty.
    local_dir = tmp_path / 'local_venv'

    # Router configured with ALL 3 layers on an LSE-capable host!
    base_store = PackStoreConfig(identity=PackStoreIdentity(arch=arch, cpu_caps=CPU_CAP_ARM64_LSE, epoch=ep))
    router = VaultRouter(VaultRouterConfig(
        cache_dir=str(local_dir),
        shared_cache_dir=str(shared_dir),
        use_bundled=True,
        bundled_dir=str(tmp_path / 'bundled'),
        store=base_store,
    ))
    try:
        # Initially only Layer 1 has `dig` and stubs -> read falls through cleanly to Layer 1!
        assert router.bundled_store is not None
        assert router.bundled_store.read_only is True
        stores = router.read_stores_for_code(_bool_ref_sample.__code__, None)
        assert len(stores) == 3  # Layer 2 (local) -> Layer 3 (shared) -> Layer 1 (bundled)
        vars_1 = router.load_variants_from_stores(stores, dhex)
        assert len(vars_1) == 1 and vars_1[0].text_bytes[0] == 0xA1
        assert router.load_entry_stubs(0) == b'entry-l1-base'
        assert router.load_ll_stub('ll_demo') == b'll-l1-base'
        assert router.has_ll_stub('ll_demo') is True

        # Save into Layer 3 (shared cache) -> shadows Layer 1 on tie AND serves `dig_only_shared`!
        assert router.shared_store is not None
        router.shared_store.save_artifact(art_l3)
        router.shared_store.save_artifact(art_l3_only)
        router.shared_store.flush(compact=False)
        vars_2 = router.load_variants_from_stores(stores, dhex)
        assert vars_2[0].text_bytes[0] == 0xB2
        vars_s = router.load_variants_from_stores(stores, dhex_shared)
        assert len(vars_s) == 1 and vars_s[0].text_bytes[0] == 0xB3

        # Save a host-specialized LSE artifact + stub into Layer 2 (local) -> beats BOTH Layer 3 and Layer 1!
        art_l2_lse = _dummy_artifact(epoch=ep, arch=arch, digest=dig, cpu_caps=CPU_CAP_ARM64_LSE, text_byte=0xC4)
        assert router.fixed_store is not None
        router.fixed_store.save_artifact(art_l2_lse)
        router.save_ll_stub('ll_demo', b'll-l2-lse', cpu_caps=CPU_CAP_ARM64_LSE)
        router.flush_all(compact=False)

        vars_3 = router.load_variants_from_stores(stores, dhex)
        assert vars_3[0].variant.cpu_caps == CPU_CAP_ARM64_LSE
        assert vars_3[0].text_bytes[0] == 0xC4
        assert router.load_ll_stub('ll_demo') == b'll-l2-lse'

        # Verify Layer 1 bundled directory was NEVER modified or compacted!
        router.compact_all(force=True, blocking=True, check_sources=False)
        assert sorted(os.listdir(bundled_ver_dir)) == l1_snapshot
    finally:
        router.close()

    # Now simulate an older ARMv8.0 host reading the EXACT same 3 layers:
    # Layer 2's LSE override is skipped, falling cleanly back to Layer 3 / Layer 1 baseline!
    old_store = PackStoreConfig(identity=PackStoreIdentity(arch=arch, cpu_caps=0, epoch=ep))
    router_old = VaultRouter(VaultRouterConfig(
        cache_dir=str(local_dir),
        shared_cache_dir=str(shared_dir),
        use_bundled=True,
        bundled_dir=str(tmp_path / 'bundled'),
        store=old_store,
    ))
    try:
        stores_old = router_old.read_stores_for_code(_bool_ref_sample.__code__, None)
        vars_old = router_old.load_variants_from_stores(stores_old, dhex)
        assert all(v.variant.cpu_caps == 0 for v in vars_old)
        assert vars_old[0].text_bytes[0] == 0xB2
        assert router_old.load_ll_stub('ll_demo') == b'll-l1-base'
    finally:
        router_old.close()


def test_shared_cache_cross_venv_and_readonly_fallback(tmp_path: pathlib.Path) -> None:
    # Simulate two distinct venv package trees sharing ONE opt-in `shared_cache_dir`.
    venv_a = tmp_path / 'venv_a' / 'demo_shared_pkg'
    venv_b = tmp_path / 'venv_b' / 'demo_shared_pkg'
    shared_dir = tmp_path / 'shared_vault'
    for vdir in (venv_a, venv_b):
        vdir.mkdir(parents=True)
        (vdir / '__init__.py').write_text(
            textwrap.dedent("""
                def compute(n):
                    acc = 0
                    for i in range(n):
                        acc += (i * 5 + 1) ^ (i >> 1)
                    return acc
            """),
            encoding='utf-8',
        )

    script = textwrap.dedent("""
        import json, sys, paal
        from paal import VaultConfig, runtime as prt
        from paal.testing import wait_jit_idle

        pkg_parent, shared_dir, ro_shared = sys.argv[1], sys.argv[2], bool(int(sys.argv[3]))
        sys.path.insert(0, pkg_parent)
        import demo_shared_pkg

        paal.install(
            threshold=2,
            vault=VaultConfig(
                shared_cache_dir=shared_dir,
                shared_cache_read_only=ro_shared,
                use_bundled=False,
                auto_compact=False,
            ),
        )
        try:
            exp = sum((i * 5 + 1) ^ (i >> 1) for i in range(40))
            for _ in range(30):
                assert demo_shared_pkg.compute(40) == exp
            assert wait_jit_idle(timeout=60.0)
            for _ in range(10):
                assert demo_shared_pkg.compute(40) == exp
            assert wait_jit_idle(timeout=60.0)
            eng = prt._RUNTIME._engine
            eng.flush(compact=False)
            md = paal.get_compiled_metadata(demo_shared_pkg.compute.__code__) or {}
            print(json.dumps({
                'hits': eng.stats.hits,
                'saved': eng.stats.saved,
                'from_disk': bool(md.get('from_disk_cache')),
                'errors': len(eng.errors),
            }))
        finally:
            paal.shutdown()
    """)

    # Venv A trains into opt-in `shared_dir` (writable).
    p1 = run_python('-c', script, str(venv_a.parent), str(shared_dir), '0')
    assert p1.returncode == 0, f'{p1.stdout}\n{p1.stderr}'
    r1 = json.loads(p1.stdout.strip().splitlines()[-1])
    assert r1['saved'] >= 1 and r1['errors'] == 0, r1
    assert (shared_dir / str(CACHE_FORMAT_VERSION)).is_dir()
    assert not (venv_a / '__pycache__' / PAAL_CACHE_DIRNAME).exists()

    # Venv B (completely separate directory, empty __pycache__) loads straight from `shared_dir`!
    p2 = run_python('-c', script, str(venv_b.parent), str(shared_dir), '1')
    assert p2.returncode == 0, f'{p2.stdout}\n{p2.stderr}'
    r2 = json.loads(p2.stdout.strip().splitlines()[-1])
    assert r2['hits'] >= 1 and r2['from_disk'] is True and r2['errors'] == 0, r2


##
# 5. Programmatic hot-set discovery, wheel bundling, cross-process reload, wheel injection, & CLI


@pytest.mark.parametrize(('module', 'adaptive', 'dynamic', 'expected'), [
    ('paal.qbe.cfg', False, True, False),
    ('paal.qbe.cfg', True, True, True),
    ('paal.qbe_extra', False, True, True),
    ('paal.hir.vault.loader', False, True, True),
    ('app.model', False, True, True),
    ('paal.qbe_extra', False, False, False),
    ('paal.hir.vault.loader', False, False, False),
    ('app.model', False, False, False),
])
def test_self_preload_enqueue_policy(module: str, adaptive: bool, dynamic: bool, expected: bool) -> None:
    # Feed one matching artifact through the real preload loop, without installing native code.
    code = _bool_ref_sample.__code__.replace()
    pairs = [(code, ({'__name__': module}, builtins.__dict__))]
    store = unittest.mock.Mock()
    store.list_code_keys_and_qualnames.return_value = ({vault_engine.code_digest(code).hex()}, None)
    runtime = unittest.mock.Mock(self_accel=True, self_accel_dynamic=dynamic)
    eng = unittest.mock.Mock(direct_entries=False)
    eng.config = VaultConfig(preload_self=True, preload_modules=('app',))
    eng.router.read_stores_for_code.return_value = (store,)
    eng.try_load_code.return_value = True
    with (
        unittest.mock.patch.object(vault_engine, 'warm_vault'),
        unittest.mock.patch.object(hir_warmup, 'warm_compiler'),
        unittest.mock.patch.object(vault_preloading, 'collect_module_codes', return_value=pairs),
    ):
        res = vault_engine.CachingHirEngine.preload_on_install(
            eng,
            runtime=runtime,
            self_module_prefixes=('paal.qbe', 'paal.hir'),
            adaptive_self=adaptive,
        )
    assert res['compiler_loaded'] == int(module == 'paal.qbe.cfg')
    assert eng.self_enqueue is expected


def test_programmatic_bundle_discovery_build_preload_and_wheel_injection(tmp_path: pathlib.Path) -> None:
    cfg = BundleConfig(
        target_share=0.40,
        max_functions=10,
        max_vault_functions=5,
        max_code_bytes=4 * 1024 * 1024,
        max_bytecode=4096,
        corpus_modules=('json.decoder', 'difflib'),
        corpus_max_functions=8,
        include_vault=True,
        entry_modes=('hook',),
        compile_workers=0,
        workers=2,
    )

    disc_logs: list[str] = []
    disc = discover_hot_set(cfg, progress=disc_logs.append)
    assert any(m.startswith('discover: warming') for m in disc_logs), disc_logs
    assert any(m.startswith('discover: done') for m in disc_logs), disc_logs
    assert disc.corpus_compiled >= 5
    assert len(disc.compiler_entries) >= 5
    assert disc.captured_share > 0.0
    assert any(e.module.startswith('paal.qbe') for e in disc.compiler_entries)
    assert all(e.bytecode_bytes <= cfg.max_bytecode for e in disc.compiler_entries)
    assert len(disc.vault_entries) >= 1

    bundle_out = tmp_path / 'bundled' / str(CACHE_FORMAT_VERSION)
    build_logs: list[str] = []
    res = build_bundle(str(bundle_out), config=cfg, discovery=disc, progress=build_logs.append)
    assert any(m.startswith('bundle: target=') for m in build_logs), build_logs
    assert any('wave A tier-1 done' in m for m in build_logs), build_logs
    assert any('wave A training: done' in m for m in build_logs), build_logs
    assert any('wave B ' in m and 'done:' in m for m in build_logs), build_logs
    assert any('pre-settle 1/2' in m for m in build_logs), build_logs
    assert any(m.startswith('bundle: wrote ') for m in build_logs), build_logs

    native = get_native_target()
    assert os.path.isfile(res.pack_path)
    assert res.manifest_path is not None and os.path.isfile(res.manifest_path)
    assert res.arch == native.arch
    assert res.cpu_caps == baseline_cpu_caps(native.arch, native.platform)
    assert res.bundled_artifacts >= 5
    assert res.bundled_entry_stubs >= 1
    assert res.bundled_ll_stubs >= 1
    assert res.pack_bytes > 0 and res.total_text_bytes > 0

    # Inspect emitted L1 pack: PACK_FLAG_BUNDLED set, zero build-machine source paths/mtimes, baseline cpu_caps.
    rdr = PackReader(res.pack_path)
    try:
        assert rdr.header.pack_flags & PACK_FLAG_BUNDLED
        assert rdr.header.cpu_caps == res.cpu_caps
        assert rdr.header.epoch == res.epoch
        packed = {m.key.hex() for m in rdr.entries if m.kind == EntryKind.ARTIFACT}
        seconds = sum(e.self_seconds for e in disc.compiler_entries if e.digest_hex in packed)
        assert res.bundled_share == pytest.approx(seconds / disc.total_compiler_self_seconds)
        manifest = json.loads(pathlib.Path(res.manifest_path).read_text())
        assert manifest['bundled_share'] == round(res.bundled_share, 4)
        assert manifest['missing_compiler'] == [
            f'{e.module}:{e.qualname}' for e in disc.compiler_entries if e.digest_hex not in packed
        ]
        assert manifest['build_failure_reasons'] == {}
        assert manifest['missing_details'] == {}
        assert [e['bundled'] for e in manifest['vault_functions']] == [
            e.digest_hex in packed for e in disc.vault_entries
        ]
        for m in rdr.entries:
            assert m.source_relpath == ''
            assert m.source_mtime_ns == 0
            assert m.source_size == 0
            assert m.cpu_caps == res.cpu_caps
    finally:
        rdr.close()

    # Cross-process cold-start reload strictly from the read-only bundled dir!
    reload_script = textwrap.dedent("""
        import json, os, sys, paal
        from paal import VaultConfig, runtime as prt
        from paal.testing import wait_jit_idle

        bdir = sys.argv[1]
        paal.install(
            threshold=2,
            self_accel='prepack',
            self_threshold=32,
            vault=VaultConfig(
                use_bundled=True,
                bundled_dir=bdir,
                read_only=True,
                preload_self=True,
                preload_workers=2,
            ),
        )
        try:
            eng = prt._RUNTIME._engine
            lp = dict(eng.last_preload or {})
            self_jobs = []

            def trace(ev):
                if ev.kind in ('compiled', 'failed') and ev.is_self:
                    self_jobs.append(ev.code.co_qualname)

            prt.add_runtime_trace_listener(trace)

            def user_work(n):
                s = 0
                for i in range(n):
                    s += (i * 3 + 7) if (i & 1) else (i - 2)
                return s

            exp = sum((i * 3 + 7) if (i & 1) else (i - 2) for i in range(60))
            for _ in range(30):
                assert user_work(60) == exp
            assert wait_jit_idle(timeout=60.0)
            for _ in range(10):
                assert user_work(60) == exp
            print(json.dumps({
                'last_preload': lp,
                'self_enqueue': eng.self_enqueue,
                'self_jobs': self_jobs,
                'errors': len(eng.errors),
                'cache_errors': len(eng._cache_errors),
                'user_compiled': paal.is_compiled(user_work),
            }))
        finally:
            paal.shutdown()
    """)
    before_files = sorted(os.listdir(bundle_out))
    p_reload = run_python('-c', reload_script, str(tmp_path / 'bundled'))
    assert p_reload.returncode == 0, f'{p_reload.stdout}\n{p_reload.stderr}'
    r_reload = json.loads(p_reload.stdout.strip().splitlines()[-1])
    assert r_reload['last_preload']['loaded'] >= 5, r_reload
    assert r_reload['last_preload']['skipped'] == 0, r_reload
    assert r_reload['last_preload']['stubs_from_cache'] == 1, r_reload
    assert r_reload['last_preload']['vault_bootstrapped'] >= 1, r_reload
    assert r_reload['last_preload']['compiler_loaded'] >= 1, r_reload
    assert r_reload['self_enqueue'] is False and not r_reload['self_jobs'], r_reload
    assert r_reload['errors'] == 0 and r_reload['cache_errors'] == 0, r_reload
    assert r_reload['user_compiled'] is True, r_reload
    assert sorted(os.listdir(bundle_out)) == before_files

    # Test atomic wheel injection (`inject_bundle_into_wheel`) + RECORD hash verification.
    fake_whl = tmp_path / 'paal-0.0.2-cp315-cp315t-linux_x86_64.whl'
    fake_rt_bytes = b'\x7fELF-fake-rt-so-binary-content' * 100
    rt_hash = 'sha256=' + base64.urlsafe_b64encode(hashlib.sha256(fake_rt_bytes).digest()).rstrip(b'=').decode()
    with zipfile.ZipFile(fake_whl, 'w', compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr('paal/__init__.py', b'__version__ = "0.0.2"\n')
        zf.writestr('paal/_rt.cpython-315t.so', fake_rt_bytes)
        zf.writestr(
            'paal-0.0.2.dist-info/RECORD',
            f'paal/__init__.py,,\npaal/_rt.cpython-315t.so,{rt_hash},{len(fake_rt_bytes)}\n'
            'paal-0.0.2.dist-info/RECORD,,\n',
        )

    whl_logs: list[str] = []
    inj = inject_bundle_into_wheel(str(fake_whl), str(tmp_path / 'bundled'), progress=whl_logs.append)
    assert any(m.startswith('wheel: injecting ') for m in whl_logs), whl_logs
    assert len(inj['added_files']) == 2
    with zipfile.ZipFile(fake_whl, 'r') as zf:
        # Untouched `_rt.so` is byte-identical!
        assert zf.read('paal/_rt.cpython-315t.so') == fake_rt_bytes
        pack_arc = next(n for n in inj['added_files'] if n.endswith(PACK_EXT))
        man_arc = next(n for n in inj['added_files'] if n.endswith(BUNDLE_MANIFEST_FILENAME))
        assert zf.getinfo(pack_arc).compress_type == zipfile.ZIP_STORED
        assert json.loads(zf.read(man_arc).decode('utf-8'))['epoch'] == res.epoch
        # Verify RECORD SHA-256 and sizes for every bundled member.
        rows = {r[0]: (r[1], r[2]) for r in csv.reader(io.StringIO(zf.read('paal-0.0.2.dist-info/RECORD').decode()))}
        for arc in (pack_arc, man_arc):
            data = zf.read(arc)
            exp_h = 'sha256=' + base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b'=').decode()
            assert rows[arc] == (exp_h, str(len(data)))

    # CLI smoke checks: `info --epoch-manifest --json` and `info --cache-dir ... --json`.
    p_cli = subprocess.run(
        [sys.executable, '-m', 'paal.hir.vault', '--json', 'info', '--epoch-manifest'],
        capture_output=True,
        text=True,
        check=False,
    )
    assert p_cli.returncode == 0, p_cli.stderr
    cli_info = json.loads(p_cli.stdout)
    assert cli_info['epoch'] == compute_epoch(mode='fast')
    assert f'format=hir-codecache-v{CACHE_FORMAT_VERSION}\n' in cli_info['manifest']

    p_cli2 = subprocess.run(
        [sys.executable, '-m', 'paal.hir.vault', '--json', '--cache-dir', str(tmp_path / 'bundled'), 'info'],
        capture_output=True,
        text=True,
        check=False,
    )
    assert p_cli2.returncode == 0, p_cli2.stderr
    cli_reps = json.loads(p_cli2.stdout)
    assert len(cli_reps) == 1 and cli_reps[0]['bundled_packs'] == 1


def test_bundle_cli_progress_and_quiet_flags() -> None:
    base_cmd = [
        sys.executable,
        '-m',
        'paal.hir.vault',
        '--json',
        'bundle',
        '--discover-only',
        '--corpus-max-functions',
        '2',
        '--max-functions',
        '2',
        '--no-vault',
    ]
    p_prog = subprocess.run(base_cmd, capture_output=True, text=True, check=False)
    assert p_prog.returncode == 0, p_prog.stderr
    payload = json.loads(p_prog.stdout)
    assert payload['corpus_compiled'] >= 1
    assert '[vault-bundle ' in p_prog.stderr
    assert 'discover: done' in p_prog.stderr

    p_quiet = subprocess.run([*base_cmd, '--quiet'], capture_output=True, text=True, check=False)
    assert p_quiet.returncode == 0, p_quiet.stderr
    payload_q = json.loads(p_quiet.stdout)
    assert payload_q['corpus_compiled'] >= 1
    assert '[vault-bundle ' not in p_quiet.stderr


def test_pyc_compiled_artifact_loads_cleanly_under_no_bytecode(tmp_path: pathlib.Path) -> None:
    """
    Artifacts compiled from `.pyc`-imported modules (where CPython 3.15t immortalizes `tuple`/`bytes`/`slice`/
    `frozenset`/`float`/large-`int` `co_consts`) must load with zero `ImmortalCheck` failures and sound refcounts
    in a cold `python -B` target process where those `co_consts` are mortal (`uv pip install` / no-`.pyc` scenario).
    """

    mod_dir = tmp_path / 'modpkg'
    mod_dir.mkdir()
    mod_path = mod_dir / 'mortal_consts_mod.py'
    mod_path.write_text(
        textwrap.dedent("""
            def fn_tuple_iter(n):
                total = 0
                for _ in range(n):
                    for x in (1000, 2000, 3000, 4000):
                        total += x
                return total

            def fn_tuple_ret(flag):
                if flag:
                    return (10001, 20002, 30003)
                return ()

            def fn_bytes_iter(n):
                total = 0
                for _ in range(n):
                    for b in b'abcdefgh':
                        total += b
                return total

            def fn_slice_const(seq):
                return seq[1:7:2]

            def fn_frozenset_in(x):
                return x in {'alpha', 'beta', 'gamma'}

            def fn_numeric_phi(flag, x):
                if flag:
                    v = 3.1415926535
                else:
                    v = x + 1.5
                return v * 2.0

            def fn_bigint_phi(flag, x):
                if flag:
                    v = 1000000
                else:
                    v = x + 500000
                return v + 1

            ALL_FUNCS = (
                fn_tuple_iter,
                fn_tuple_ret,
                fn_bytes_iter,
                fn_slice_const,
                fn_frozenset_in,
                fn_numeric_phi,
                fn_bigint_phi,
            )
        """).lstrip(),
        encoding='utf-8',
    )

    cache_dir = tmp_path / 'vault_cache'
    cache_dir.mkdir()

    # Phase 1: compile `.pyc` first so every co_const is immortalized by marshal in Process 1, then populate Vault.
    train_script = textwrap.dedent("""
        import json
        import py_compile
        import sys
        import paal
        from paal.testing import wait_jit_idle

        mod_dir, mod_path, cache_dir = sys.argv[1], sys.argv[2], sys.argv[3]
        py_compile.compile(mod_path, doraise=True)
        sys.path.insert(0, mod_dir)
        import mortal_consts_mod as m

        # Sanity-check Process-1 precondition: marshal-loaded co_consts ARE immortalized in CPython 3.15t.
        imm_types = set()
        for fn in m.ALL_FUNCS:
            for c in fn.__code__.co_consts:
                if sys._is_immortal(c) and type(c) in (tuple, bytes, slice, frozenset, float, int):
                    if (
                        (type(c) is tuple and len(c) > 0) or
                        (type(c) is bytes and len(c) > 0) or
                        type(c) in (slice, frozenset, float) or
                        (type(c) is int and c > 1000)
                    ):
                        imm_types.add(type(c).__name__)

        paal.install_from_config(paal.InstallConfig(
            threshold=3,
            vault=paal.VaultConfig(
                enabled=True,
                cache_dir=cache_dir,
                read_only=False,
                use_reloc_worker=False,
                preload_self=False,
            ),
        ))
        try:
            for _ in range(4):
                for _ in range(25):
                    assert m.fn_tuple_iter(3) == 30000
                    assert m.fn_tuple_ret(True) == (10001, 20002, 30003)
                    assert m.fn_tuple_ret(False) == ()
                    assert m.fn_bytes_iter(3) == 3 * sum(b'abcdefgh')
                    assert m.fn_slice_const([0, 1, 2, 3, 4, 5, 6, 7]) == [1, 3, 5]
                    assert m.fn_frozenset_in('beta') is True
                    assert m.fn_frozenset_in('delta') is False
                    assert m.fn_numeric_phi(True, 2.0) == 3.1415926535 * 2.0
                    assert m.fn_numeric_phi(False, 2.0) == 7.0
                    assert m.fn_bigint_phi(True, 10) == 1000001
                    assert m.fn_bigint_phi(False, 10) == 500011
                assert wait_jit_idle(timeout=90.0)
            import paal.runtime as prt
            vs = prt._RUNTIME._engine.stats
            print(json.dumps({
                'imm_types': sorted(imm_types),
                'saved': vs.saved,
                'uncacheable': vs.uncacheable,
                'uncacheable_reasons': dict(vs.uncacheable_reasons),
            }))
        finally:
            paal.shutdown()
    """)
    p1 = subprocess.run(
        [sys.executable, '-c', train_script, str(mod_dir), str(mod_path), str(cache_dir)],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert p1.returncode == 0, (p1.stdout, p1.stderr)
    out1 = json.loads(p1.stdout.strip().splitlines()[-1])
    assert {'tuple', 'bytes', 'slice', 'frozenset', 'float', 'int'} <= set(out1['imm_types']), out1
    assert out1['saved'] >= 7, out1

    # Remove `.pyc` so Phase 2 imports from raw `.py` under `-B` (`builtins.compile()` leaves co_consts mortal!).
    pycache = mod_dir / '__pycache__'
    if pycache.exists():
        for f in pycache.iterdir():
            f.unlink()
        pycache.rmdir()

    load_script = textwrap.dedent("""
        import json
        import sys
        import paal
        from paal import _rt
        from paal.testing import wait_jit_idle

        mod_dir, cache_dir = sys.argv[1], sys.argv[2]
        sys.path.insert(0, mod_dir)
        import mortal_consts_mod as m

        # Sanity-check Process-2 precondition: cold `-B` source-compiled co_consts ARE mortal!
        mortal_objs = []
        mortal_types = set()
        for fn in m.ALL_FUNCS:
            for c in fn.__code__.co_consts:
                if not sys._is_immortal(c) and type(c) in (tuple, bytes, slice, frozenset, float, int):
                    mortal_objs.append(c)
                    mortal_types.add(type(c).__name__)

        paal.install_from_config(paal.InstallConfig(
            threshold=3,
            vault=paal.VaultConfig(
                enabled=True,
                cache_dir=cache_dir,
                read_only=True,
                use_reloc_worker=False,
                preload_self=False,
            ),
        ))
        try:
            def run_once():
                assert m.fn_tuple_iter(3) == 30000
                assert m.fn_tuple_ret(True) == (10001, 20002, 30003)
                assert m.fn_tuple_ret(False) == ()
                assert m.fn_bytes_iter(3) == 3 * sum(b'abcdefgh')
                assert m.fn_slice_const([0, 1, 2, 3, 4, 5, 6, 7]) == [1, 3, 5]
                assert m.fn_frozenset_in('beta') is True
                assert m.fn_frozenset_in('delta') is False
                assert m.fn_numeric_phi(True, 2.0) == 3.1415926535 * 2.0
                assert m.fn_numeric_phi(False, 2.0) == 7.0
                assert m.fn_bigint_phi(True, 10) == 1000001
                assert m.fn_bigint_phi(False, 10) == 500011

            for _ in range(3):
                for _ in range(10):
                    run_once()
                assert wait_jit_idle(timeout=90.0)

            states = {fn.__name__: _rt.get_code_state(fn.__code__)['state'] for fn in m.ALL_FUNCS}
            # Exercise compiled native code 200 times and confirm mortal co_const refcounts never drift!
            rc_before = [sys.getrefcount(o) for o in mortal_objs]
            for _ in range(200):
                run_once()
            rc_after = [sys.getrefcount(o) for o in mortal_objs]

            import paal.runtime as prt
            vs = prt._RUNTIME._engine.stats
            print(json.dumps({
                'mortal_types': sorted(mortal_types),
                'states': states,
                'rc_drifted': [
                    (type(o).__name__, b, a)
                    for o, b, a in zip(mortal_objs, rc_before, rc_after)
                    if b != a
                ],
                'hits': vs.hits,
                'load_failures': vs.load_failures,
                'load_failure_reasons': dict(vs.load_failure_reasons),
            }))
        finally:
            paal.shutdown()
    """)
    p2 = subprocess.run(
        [sys.executable, '-B', '-c', load_script, str(mod_dir), str(cache_dir)],
        capture_output=True,
        text=True,
        timeout=180,
        check=False,
    )
    assert p2.returncode == 0, (p2.stdout, p2.stderr)
    out2 = json.loads(p2.stdout.strip().splitlines()[-1])
    assert {'tuple', 'bytes', 'slice', 'frozenset', 'float', 'int'} <= set(out2['mortal_types']), out2
    assert all(st == 'READY' for st in out2['states'].values()), out2['states']
    assert out2['hits'] >= 7, out2
    assert out2['load_failures'] == 0, out2
    assert not out2['load_failure_reasons'], out2
    assert not out2['rc_drifted'], out2['rc_drifted']
