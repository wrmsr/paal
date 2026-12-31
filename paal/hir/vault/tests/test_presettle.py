# ruff: noqa: S101, SLF001
"""Regression tests for successive compiler generations in a portable bundle."""
import pathlib
import unittest.mock

from ....targets import get_native_target
from ..artifact import CachedArtifact
from ..artifact import decode_artifact
from ..artifact import encode_artifact
from ..bundle import packing as bundle_packing
from ..bundle import training as bundle_training
from ..bundle.config import BundleConfig
from ..bundle.config import DiscoveryResult
from ..bundle.config import HotFuncEntry
from ..epoch import CACHE_FORMAT_VERSION
from ..pack import EntryKind
from ..pack import PackReader
from ..pack import PackWriteItem
from ..pack import write_pack
from .test_portable_bundle import _dummy_artifact


##


def test_settle_uses_only_new_sites_and_keeps_previous_ones() -> None:
    # Treat the accumulated counts as one set and only remove sites fixed by the builder itself.
    initial = bundle_training._new_despecializations(frozenset(), {4: 32, 6: 0})
    assert initial == frozenset({4})
    assert bundle_training._new_despecializations(initial, {4: 42}) is None
    assert bundle_training._new_despecializations(initial, {4: 42, 6: 11, 12: 3}) == frozenset({4, 6, 12})
    assert bundle_training._new_despecializations(frozenset(), {4: 0, 6: 1}) == frozenset({6})


def test_pack_prefers_latest_equivalent_variant(tmp_path: pathlib.Path) -> None:
    target = get_native_target()
    key = b'k' * 32
    epoch = '0' * 16
    stage = tmp_path / 'stage'
    disc = DiscoveryResult(
        compiler_entries=(HotFuncEntry(
            module='paal.qbe', qualname='dummy_fn', digest_hex=key.hex(), self_seconds=1., cum_seconds=1.,
            calls=1, bytecode_bytes=128,
        ),),
        vault_entries=(),
        total_compiler_self_seconds=1.,
        captured_compiler_self_seconds=1.,
        captured_share=1.,
        corpus_compiled=1,
        profile_seconds=0.,
    )

    # Simulate unequal serialized subkeys for equal metadata (e.g. different string interning).
    def subkey(art: CachedArtifact) -> bytes:
        return art.text_bytes[:16]

    for generation in (1, 2):
        art = _dummy_artifact(epoch=epoch, arch=target.arch, digest=key, text_byte=generation)
        write_pack(
            str(stage / str(CACHE_FORMAT_VERSION)),
            arch=target.arch,
            epoch=epoch,
            level=0,
            pack_id=f'{generation:032x}',
            items=[PackWriteItem(
                kind=EntryKind.ARTIFACT, key=key, subkey=subkey(art), raw_bytes=encode_artifact(art),
            )],
        )

    with unittest.mock.patch.object(bundle_packing, 'variant_subkey', subkey):
        path, num, *_ = bundle_packing._emit_bundled_l1_pack(
            [str(stage)], str(tmp_path / 'dest'), discovery=disc, config=BundleConfig(),
            target=target, epoch=epoch,
        )
    assert num == 1
    reader = PackReader(path)
    try:
        entry, = reader.entries
        assert decode_artifact(reader.read_payload(entry)).text_bytes == b'\x02' * 64
    finally:
        reader.close()
