# ruff: noqa: S101, SLF001
"""Read-side profiling for the bundled vault bootstrap."""
import builtins
import contextlib
import pathlib
import types
import unittest.mock

from .... import _rt
from .. import bundle
from ..pack import PackReader
from ..store import DiskCacheStore
from ..store import PackStore


##


def _sample(x: int, y: int) -> int:
    return x + 3 * y


def test_vault_profile_measures_hits_without_attaching_to_corpus() -> None:
    bundle.warm_compiler(direct_entries=False)
    bundle.warm_vault()
    code = _sample.__code__
    before = _rt.get_code_state(code)['state']
    prof = bundle._profile_vault_loads(
        [(code, (globals(), vars(builtins)))],
        bundle.BundleConfig(memory_model='relaxed', compress=False),
    )

    calls = {e.code.co_qualname: e.callcount for e in prof.getstats() if isinstance(e.code, types.CodeType)}
    # One hit, excluding the initial warmup. Reaching _finish_load verifies the mode and digest checks passed.
    assert calls['CachingHirEngine.try_load_code'] == 1
    assert calls['CachingHirEngine.try_load_code.<locals>._finish_load'] == 1
    assert calls['PackReader.read_payload'] >= 1
    assert calls['decode_artifact'] == 1
    assert calls['materialize_artifact'] == 1
    assert not {'compile_relocatable', 'PackStore.save_artifact', 'encode_artifact', 'write_pack'} & calls.keys()
    assert _rt.get_code_state(code)['state'] == before


def test_vault_discovery_selects_loader_functions() -> None:
    disc = bundle.discover_hot_set(bundle.BundleConfig(
        corpus_modules=('json.decoder',),
        corpus_max_functions=3,
        max_functions=1,
    ))
    names = {e.qualname for e in disc.vault_entries}
    assert {'_from_tree', 'materialize_artifact', 'CachingHirEngine.try_load_code'} <= names
    assert not {'compile_relocatable', '_to_tree', '_render_reloc_records'} & names


def test_replay_reads_missing_local_and_staged_bundle_without_replacing_code(tmp_path: pathlib.Path) -> None:
    bundle.warm_compiler(direct_entries=False)
    bundle.warm_vault()
    code = _sample.__code__
    dicts = (globals(), vars(builtins))
    art = bundle.compile_relocatable(
        code,
        bundle.Inputs(
            tier=bundle._DEFAULT_OPT_TIER,
            profile=bundle.RecordedProfile(bundle.ProfileStore()),
            dicts=dicts,
        ),
        direct_entries=False,
        use_deps=False,
    )
    seen = set()
    refresh = PackStore.refresh

    def record(store: PackStore, *, force: bool = False) -> tuple[PackReader, ...]:
        if store.read_only:
            seen.add((type(store), pathlib.Path(store.pack_dir).is_dir()))
        return refresh(store, force=force)

    before = _rt.get_code_state(code)['state']
    with contextlib.closing(bundle.CachingHirEngine(bundle.VaultConfig(cache_dir=str(tmp_path)))) as writer:
        store = writer.router.fixed_store
        assert store is not None
        store.save_artifact(art)
        with (
                unittest.mock.patch.object(PackStore, 'refresh', record),
                unittest.mock.patch.object(_rt, 'attach_code', wraps=_rt.attach_code) as attach,
        ):
            bundle._replay_vault_loads(
                writer,
                [(code, dicts)],
                target=bundle.get_native_target(),
                config=bundle.BundleConfig(direct_entries=False),
            )
    assert seen == {(DiskCacheStore, False), (PackStore, True)}
    # A successful hit should attach to a disposable code object and leave the training profile alone.
    attach.assert_called_once()
    assert attach.call_args.args[0] is not code
    assert _rt.get_code_state(code)['state'] == before


def test_nonrelocatable_corpus_does_not_profile_misses() -> None:
    with unittest.mock.patch.object(bundle, 'compile_relocatable', side_effect=ValueError):
        prof = bundle._profile_vault_loads(
            [(_sample.__code__, (globals(), vars(builtins)))],
            bundle.BundleConfig(),
        )
    assert not prof.getstats()
    assert bundle._rank_profile_stats(prof, {}, max_bytecode=12288, role='vault') == ([], 0.0)


def test_warm_vault_resolves_inlined_relocation_dependency() -> None:
    from ....utils import dataclasses as dc  # noqa: PLC0415

    bundle.warm_vault()
    # Reading the attribute would resolve the lazy import and hide a miss during preload.
    assert type(vars(dc)['replace_']) is types.FunctionType


def test_call_coverage_preserves_primary_order_and_limits() -> None:
    def entry(name: str, seconds: float, calls: int) -> bundle.HotFuncEntry:
        return bundle.HotFuncEntry('compiler', name, name, seconds, seconds, calls, 40)

    heavy = entry('pass', 8., 2)
    other = entry('other', 1., 3)
    first = entry('first', .6, 10)
    second = entry('second', .4, 10)
    ranked = [heavy, other, first, second]

    def select(share: float, limit: int = 4) -> list[bundle.HotFuncEntry]:
        cfg = bundle.BundleConfig(target_share=.8, target_call_share=share, max_functions=limit)
        return bundle._select_compiler_entries(ranked, 10., cfg)

    assert select(0.) == [heavy]
    assert select(.08) == [heavy]
    assert select(.48) == [heavy, first]
    assert select(.88) == [heavy, first, second]
    assert select(1.) == [heavy, first, second, other]
    assert select(1., 2) == [heavy, first]
    assert select(1., 0) == []
    assert bundle._select_compiler_entries([], 0., bundle.BundleConfig()) == []
