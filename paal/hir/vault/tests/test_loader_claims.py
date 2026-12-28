"""Stable helper cache keys and LL stub claim ownership during preload."""
import contextlib
import pathlib
import threading
import unittest.mock

from ....llpy.compiler import StubRegistry
from ....symbols import SymbolTable
from .. import routing
from .. import store
from .. import stubs_cache
from ..loader import LoadError
from ..routing import VaultRouter
from ..routing import VaultRouterConfig
from ..store import PackStore
from ..stubs_cache import CachedStubPart
from ..stubs_cache import _encode_ll_stub
from ..stubs_cache import ensure_cached_ll_stub


##


def test_cache_key_reuses_fixed_store_with_bundle(tmp_path: pathlib.Path) -> None:
    cfg = VaultRouterConfig(
        cache_dir=str(tmp_path / 'local'),
        shared_cache_dir=str(tmp_path / 'shared'),
        bundled_dir=str(tmp_path),
    )
    with contextlib.closing(VaultRouter(cfg)) as router:
        assert router.fixed_store and router.shared_store and router.bundled_store
        key = router.cache_key
        assert key == '|'.join((
            f'router:{router.arch}:{router.cpu_caps:x}:{router.epoch}',
            router.fixed_store.pack_dir,
            router.shared_store.pack_dir,
            router.bundled_store.pack_dir,
        ))
        assert router.cache_key is key


def test_cache_key_handles_read_only_transition_and_scratch_fallback(tmp_path: pathlib.Path) -> None:
    cfg = VaultRouterConfig(shared_cache_dir=str(tmp_path / 'shared'), use_bundled=False)
    with (
            contextlib.closing(VaultRouter(cfg)) as router,
            unittest.mock.patch.object(routing, '_module_root_dir', return_value=str(tmp_path)),
    ):
        shared = router.shared_store
        assert shared and router.stubs_store() is shared
        provisional = router.cache_key
        shared.save_ll_stub('test', b'test')
        with unittest.mock.patch.object(store, 'write_pack', side_effect=PermissionError):
            shared.flush()
        assert shared.read_only
        with unittest.mock.patch.object(routing, 'is_scratch_thread', return_value=True):
            assert router.cache_key == provisional
        final = router.cache_key
        assert final != provisional
        assert final.split('|')[1:] == [routing.pycache_vault_dir(str(tmp_path)), shared.pack_dir]
        assert router.cache_key is final


def test_disk_hit_releases_stub_claim_and_wakes_waiters(tmp_path: pathlib.Path) -> None:
    reg = StubRegistry()
    with (
            contextlib.closing(PackStore(str(tmp_path))) as ps,
            unittest.mock.patch.object(stubs_cache, 'ensure_ll_loaded', return_value=reg),
    ):
        key = f'test:{ps.arch}'
        code = b'\xc0\x03\x5f\xd6' if ps.arch == 'arm64' else b'\xc3'
        part = CachedStubPart(name='test', text=code, pt_offset=8, patch_slots=(), arm64_relocs=())
        ps.save_ll_stub('test', _encode_ll_stub(ps.epoch, ps.arch, part))
        ps.flush()
        events: list[threading.Event] = []
        load = ps.load_ll_stub

        def observe(name: str, *, cpu_caps: int) -> bytes | None:
            events.append(reg._in_flight[key][1])
            return load(name, cpu_caps=cpu_caps)

        with unittest.mock.patch.object(ps, 'load_ll_stub', side_effect=observe):
            addr = ensure_cached_ll_stub(ps, 'test', SymbolTable())
            assert addr is not None and addr == reg.get_compiled_addr(key)
            assert ensure_cached_ll_stub(ps, 'test', SymbolTable()) == addr
        assert len(events) == 1 and events[0].is_set()
        assert key not in reg._in_flight


def test_stub_fallback_leaves_successor_claim_intact(tmp_path: pathlib.Path) -> None:
    reg = StubRegistry()
    reg.register('test', lambda: 1)
    with (
            contextlib.closing(PackStore(str(tmp_path))) as ps,
            unittest.mock.patch.object(stubs_cache, 'ensure_ll_loaded', return_value=reg),
            unittest.mock.patch.object(stubs_cache, '_build_ll_stub_part', side_effect=LoadError),
    ):
        key = f'test:{ps.arch}'
        successor = (-1, threading.Event())

        def take_over(name: str, syms: SymbolTable, *, arch: str) -> None:
            with reg._lock:
                assert key not in reg._in_flight
                reg._in_flight[key] = successor

        with unittest.mock.patch.object(reg, 'resolve_addr', side_effect=take_over):
            assert ensure_cached_ll_stub(ps, 'test', SymbolTable()) is None
        assert reg._in_flight[key] is successor
        assert not successor[1].is_set()
