"""Unit tests for epoch, keys, symbolic ObjRef resolution, artifact binary codec, disk store, and profiles."""
import ctypes as ct
import struct
import tempfile
import types
import typing as ta
import unittest.mock

import pytest

from .... import _rt
from ....utils import dataclasses as dc
from ...profiling.kinds.callees import Callees
from ...profiling.kinds.executions import Executions
from ...profiling.kinds.operand_types import OperandTypes
from ...profiling.kinds.receivers import _ITSELF
from ...profiling.kinds.receivers import Receivers
from ...profiling.store import ProfileStore
from ...profiling.tags import IMPURE_TUPLE
from ...profiling.tags import NUMBER
from ...profiling.tags import SEVERAL
from ..artifact import ArtifactFormatError
from ..artifact import CachedArtifact
from ..artifact import DeoptTableSlot
from ..artifact import DeoptTableSpec
from ..artifact import HelperSlot
from ..artifact import HirMetadataSpec
from ..artifact import RawU64Slot
from ..artifact import _from_tree
from ..artifact import _to_tree
from ..artifact import decode_artifact
from ..artifact import decode_variants
from ..artifact import encode_artifact
from ..artifact import encode_variants
from ..epoch import compute_epoch
from ..epoch import current_epoch
from ..epoch import epoch_inputs
from ..keys import VariantSpec
from ..keys import code_digest
from ..keys import code_key_hex
from ..profiles import deserialize_profile
from ..profiles import serialize_profile
from ..refs import ModuleAttrRef
from ..refs import ObjTypeRef
from ..refs import OwnBuiltinsDictRef
from ..refs import OwnGlobalAttrRef
from ..refs import OwnGlobalsDictRef
from ..refs import PrimitiveRef
from ..refs import QualnameRef
from ..refs import RefSymbolizer
from ..refs import ResolveContext
from ..refs import ResolveError
from ..refs import SingletonRef
from ..refs import SymbolizeError
from ..refs import TypeAttrRef
from ..refs import resolve_ref
from ..store import DiskCacheStore
from ..store import PackCompactionConfig
from ..store import PackStoreConfig
from ..store import PackStoreIdentity
from ..validation import ClassAttrCheck
from ..validation import GlobalValueCheck
from ..validation import ValidationError
from ..validation import ValueEqualCheck
from ..validation import validate_record
from . import _fixtures
from ._phases import EpochChangedError
from ._phases import EpochReport
from ._phases import Phases
from ._phases import current_report
from ._phases import describe_change


##


def test_epoch_deterministic_and_salted() -> None:
    e1 = current_epoch()
    assert len(e1) == 16
    assert compute_epoch(extra_salt='v2') != e1

    # The same in this process when taken again, and in another despite ASLR. What it is made from is compared, not
    # the two hashes: when they differ - a source saved while the suite runs is enough - the failure names the input.
    was = current_report()
    again = epoch_inputs()
    assert again == was.inputs, describe_change('this process', was, 'this process, again', EpochReport('?', again))

    phases = Phases()
    phases.hold('this process', was)
    p = phases.run('from paal.hir.vault import current_epoch; print(current_epoch())', label='another process')
    assert p.returncode == 0, p.stderr
    assert p.stdout.strip() == e1


def test_epoch_inputs_name_what_changed() -> None:
    inputs = epoch_inputs()
    assert {'python', '_rt', 'object_layout', 'paal/hir/vault/epoch.py', 'paal/__init__.py'} <= inputs.keys()
    assert not any('/tests/' in k for k in inputs)

    was = EpochReport('aaaa', {'_rt': '1', 'paal/hir/a.py': '2', 'paal/hir/b.py': '3'})
    now = EpochReport('bbbb', {'_rt': '1', 'paal/hir/a.py': '9', 'paal/hir/c.py': '4'})
    text = describe_change('train', was, 'reload', now)
    assert 'changed: paal/hir/a.py' in text
    assert 'added:   paal/hir/c.py' in text
    assert 'removed: paal/hir/b.py' in text

    phases = Phases()
    phases.hold('train', was)
    phases.hold('train again', was)
    with pytest.raises(EpochChangedError, match=r"'train' was made from epoch aaaa and 'reload' from bbbb"):
        phases.hold('reload', now)


def test_code_key_type_sensitivity() -> None:
    def f_int():
        return 1

    def f_bool():
        return True

    def f_float():
        return 1.0

    def f_neg_zero():
        return -0.0

    def f_pos_zero():
        return 0.0

    keys = {
        code_key_hex(f.__code__)
        for f in (f_int, f_bool, f_float, f_neg_zero, f_pos_zero)
    }
    assert len(keys) == 5

    # Distinct nested code objects produce distinct outer keys.
    def outer1():
        return lambda x: x + 1

    def outer2():
        return lambda x: x + 2

    assert code_digest(outer1.__code__) != code_digest(outer2.__code__)


class _ExplodingMeta(type):
    def __getattribute__(cls, name: str) -> ta.Any:
        if name == 'BOOM':
            raise AssertionError('must never trigger custom metaclass __getattribute__')
        return super().__getattribute__(name)


class _ExplodingObj(metaclass=_ExplodingMeta):
    def __repr__(self) -> str:
        raise AssertionError('must never call __repr__')

    def __eq__(self, other: object) -> bool:
        raise AssertionError('must never call __eq__')

    def __hash__(self) -> int:
        raise AssertionError('must never call __hash__')


def test_refs_roundtrip_and_side_effect_free() -> None:
    import builtins

    code = _fixtures.fn_attrs_and_slots.__code__
    gdict = _fixtures.__dict__
    bdict = builtins.__dict__
    sym = RefSymbolizer(code, own_globals=gdict, own_builtins=bdict)
    ctx = ResolveContext(code, own_globals=gdict, own_builtins=bdict)

    targets: list[object] = [
        None,
        True,
        False,
        (),
        int,
        str,
        list.append,
        object.__setattr__,
        object.__init__,
        slice.start,
        _fixtures.Point,
        _fixtures.Point.norm2,
        classmethod.__dict__['__func__'].__get__(_fixtures.Point.__dict__['origin']),
        _fixtures.Point.add_pair,
        property.fget.__get__(_fixtures.Point.__dict__['manhattan']),  # type: ignore[union-attr]
        _fixtures.Color.GREEN,
        ta.Mapping,
        _fixtures.SCALAR_TYPES,
        _fixtures.RE_WORD,
        _fixtures.MODULE_CLOSURE,
        _fixtures.FrozenDC,
        _fixtures.PairNT,
        _ExplodingObj,
        code,
        gdict,
        bdict,
    ]
    for obj in targets:
        ref = sym.symbolize(obj)
        assert resolve_ref(ref, ctx) is obj, f'round-trip failed for {obj!r} ({ref!r})'

    # Local ephemeral class must fail closed!
    def make_local() -> type:
        class LocalOnly:
            pass

        return LocalOnly

    local_cls = make_local()
    with pytest.raises(SymbolizeError):
        sym.symbolize(local_cls)


def _dummy_artifact(epoch: str = '0123456789abcdef', observed: bool = False) -> CachedArtifact:
    v = VariantSpec(
        arch='amd64',
        kind='hir_opt',
        entry_mode='eval_frame',
        direct_entries=True,
        observed=observed,
        watched_dicts=True,
    )
    hm = HirMetadataSpec(
        kind='hir_opt',
        tier='optimizing',
        qualname='dummy',
        typed=10,
        generic=1,
        leaves=2,
        sides=0,
        has_loop=True,
        observed=observed,
        held_back=False,
        settled=True,
        use_deps=True,
        direct_entry_eligible=True,
        frame_guards=(4,),
        site_leaves=(8, 12),
        int_binary_sites=(8,),
        inline_attr_sites=(),
        despecialized=(),
        spliced_sites=(),
        quiet_sites=(),
        big_int_sites=(),
        managed_dict_sites=(),
        reprofilable_sites=((8, 'operand_types'),),
    )
    return CachedArtifact(
        epoch=epoch,
        code_digest=b'\xaa' * 32,
        variant=v,
        text_bytes=b'\x90' * 64,
        pt_offset=64,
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
        watch_dicts_refs=None,
    )


def test_artifact_tree_decoder_checks_nested_tags_and_leaf_fields() -> None:
    leaf = QualnameRef('example', 'Box')
    mixed = (None, True, 7, b'text', 'str', (), OwnGlobalsDictRef(), (leaf, ObjTypeRef(leaf)))
    assert _from_tree(_to_tree(mixed)) == mixed
    assert _from_tree(_to_tree(leaf)) == leaf

    tag, *_ = _to_tree(leaf)
    bad: object
    for bad in ((), (True,), (-1,), (10**9,), (tag, 'short'), (tag, 'ok', 'Box', []), (0, 42, (0, {}))):
        with pytest.raises(ArtifactFormatError):
            _from_tree(bad)
        with pytest.raises(ArtifactFormatError):
            _from_tree((0, 'prefix', bad, b'end'))


def test_artifact_codec_and_corruption() -> None:
    art = _dummy_artifact()
    for comp in (False, True):
        blob = encode_artifact(art, compress=comp)
        assert decode_artifact(blob) == art
        # Flip one payload byte -> CRC32 mismatch
        bad = bytearray(blob)
        bad[-1] ^= 0xFF
        with pytest.raises(ArtifactFormatError):
            decode_artifact(bytes(bad))
        # Truncate -> error
        with pytest.raises(ArtifactFormatError):
            decode_artifact(blob[:10])

    # Multi-variant container
    a2 = _dummy_artifact(observed=True)
    vblob = encode_variants((art, a2))
    assert decode_variants(vblob) == (art, a2)

    # DeoptTableSpec + DeoptTableSlot + RawU64Slot round-trip
    dts = DeoptTableSpec(
        const_slots=(HelperSlot('hir_deopt_vm'), RawU64Slot(0xDEADBEEFCAFEBABE)),
        n_sites=1,
        n_locs=2,
        sites_bytes=b'\x01' * 16,
        locs_bytes=b'\x02' * 32,
        code_bytes=b'\x07\x05\xc0',
    )
    a3 = dc.replace(art, patch_slots=(HelperSlot('hir_deopt_vm'), DeoptTableSlot()), deopt_table=dts)
    for comp in (False, True):
        assert decode_artifact(encode_artifact(a3, compress=comp)) == a3


def test_artifact_deep_nesting_and_malformed_fields_fail_closed() -> None:
    """Deeply nested trees and valid-CRC malformed `CachedArtifact` fields must fail closed cleanly."""

    import marshal
    import struct
    import zlib

    from ..artifact import _MAGIC
    from ..loader import LoadError
    from ..loader import materialize_artifact

    def _crc_blob(payload: bytes) -> bytes:
        return _MAGIC + struct.pack('<BBI', 1, 0, zlib.crc32(payload) & 0xFFFF_FFFF) + payload

    # Deeply nested valid-CRC tuple -> ArtifactFormatError (never RecursionError).
    deep: ta.Any = 1
    for _ in range(120):
        deep = (0, deep)
    with pytest.raises(ArtifactFormatError):
        decode_artifact(_crc_blob(marshal.dumps(deep, 4)))

    # Valid-CRC CachedArtifact with wrong field types -> ArtifactFormatError.
    art = _dummy_artifact()
    tree = list(_to_tree(art))
    for idx, bad_val in ((1, 123), (2, 'not_bytes'), (3, 'not_variant'), (4, 999), (5, -8)):
        mut = list(tree)
        mut[idx] = bad_val
        with pytest.raises(ArtifactFormatError):
            decode_artifact(_crc_blob(marshal.dumps(tuple(mut), 4)))

    # Directly calling materialize_artifact with a malformed CachedArtifact -> LoadError (never AttributeError).
    def _dummy(x: int) -> int:
        return x + 1

    bad_art = dc.replace(art, variant=ta.cast(ta.Any, 'bogus'))
    with pytest.raises(LoadError):
        materialize_artifact(bad_art, _dummy.__code__)


def test_disk_store_variants_and_resilience() -> None:
    import os

    with tempfile.TemporaryDirectory() as d:
        store = DiskCacheStore(
            d,
            PackStoreConfig(
                identity=PackStoreIdentity(epoch='epoch_a'),
                compaction=PackCompactionConfig(max_variants=2),
            ),
        )
        a1 = _dummy_artifact(epoch='epoch_a', observed=False)
        a2 = _dummy_artifact(epoch='epoch_a', observed=True)
        store.save_artifact(a1)
        store.save_artifact(a2)
        loaded = store.load_variants(a1.code_digest.hex())
        assert len(loaded) == 2
        assert {x.variant.observed for x in loaded} == {False, True}
        # Both variants flush into ONE single packfile!
        usage = store.disk_usage()
        assert usage['pack_files'] == 1
        assert usage['code_entries'] == 2

        # Different epoch sees empty cache.
        store_b = DiskCacheStore(d, PackStoreConfig(identity=PackStoreIdentity(epoch='epoch_b')))
        assert store_b.load_variants(a1.code_digest.hex()) == ()

        # Corrupt packfile on disk returns empty tuple cleanly (fail-closed).
        for fn in os.listdir(store.pack_dir):
            if fn.endswith('.pvpack'):
                with open(os.path.join(store.pack_dir, fn), 'wb') as f:
                    f.write(b'corrupt_garbage')
        store.refresh(force=True)
        assert store.load_variants(a1.code_digest.hex()) == ()


def test_disk_store_gc_and_epoch_pruning() -> None:
    import os
    import time

    with tempfile.TemporaryDirectory() as d:
        s_old = DiskCacheStore(d, PackStoreConfig(identity=PackStoreIdentity(epoch='0000000000000001')))
        s_cur = DiskCacheStore(
            d,
            PackStoreConfig(
                identity=PackStoreIdentity(epoch='0000000000000002'),
                compaction=PackCompactionConfig(auto_compact=False),
            ),
        )
        # Unrelated user directory must NOT be touched by prune_stale_epochs!
        unrelated = os.path.join(d, 'keep_me')
        os.makedirs(unrelated, exist_ok=True)

        a_old = _dummy_artifact(epoch='0000000000000001')
        s_old.save_artifact(a_old)
        s_old.flush()

        keys = []
        for i in range(5):
            dig = bytes([i + 1]) * 32
            # Give each artifact incompressible random-looking text so each entry has distinct size.
            blob = bytes((i * 37 + j * 13) & 0xFF for j in range(512))
            art = dc.replace(
                _dummy_artifact(epoch='0000000000000002'),
                code_digest=dig,
                text_bytes=blob,
                pt_offset=len(blob),
            )
            s_cur.save_artifact(art)
            s_cur.flush(compact=False)
            time.sleep(0.002)
            keys.append(dig.hex())

        pruned = s_cur.prune_stale_epochs()
        assert pruned['removed_epochs'] == 1
        assert pruned['removed_bytes'] > 0
        assert s_old.list_code_keys() == []
        assert os.path.isdir(unrelated)
        assert len(s_cur.list_code_keys()) == 5

        usage_before = s_cur.disk_usage()['total_bytes']
        ev = s_cur.enforce_max_bytes(usage_before // 2)
        assert ev['removed_entries'] >= 2
        assert ev['remaining_bytes'] <= usage_before // 2
        rem = set(s_cur.list_code_keys())
        # Newest entry must survive; oldest entry must be evicted first!
        assert keys[-1] in rem
        assert keys[0] not in rem


def test_profile_symbolic_roundtrip() -> None:
    import builtins

    code = _fixtures.fn_attrs_and_slots.__code__
    gdict = _fixtures.__dict__
    bdict = builtins.__dict__

    store = ProfileStore()
    _rt.note_type(_fixtures.Point)
    _rt.note_type(_fixtures.SlottedVec)
    _rt.note_type(int)

    # OperandTypes: int, NUMBER, SEVERAL, IMPURE_TUPLE
    w_op = store.words(OperandTypes.name, 10, 4)
    ct.c_uint64.from_address(w_op).value = id(int)
    ct.c_uint64.from_address(w_op + 8).value = NUMBER
    ct.c_uint64.from_address(w_op + 16).value = SEVERAL
    ct.c_uint64.from_address(w_op + 24).value = IMPURE_TUPLE

    # Receivers: polymorphic [Point, SlottedVec] and class-itself [Point | _ITSELF]
    w_r1 = store.words(Receivers.name, 20, 6)
    ct.c_uint64.from_address(w_r1).value = id(_fixtures.Point)
    ct.c_uint64.from_address(w_r1 + 8).value = id(_fixtures.SlottedVec)

    w_r2 = store.words(Receivers.name, 30, 6)
    ct.c_uint64.from_address(w_r2).value = id(_fixtures.Point) | _ITSELF

    # Callees: plain function code + arg0 type (and second site with IMPURE_TUPLE sentinel in word_idx == 2)
    callee_code = _fixtures._helper_kw.__code__
    w_c1 = store.words(Callees.name, 40, 3)
    ct.c_uint64.from_address(w_c1).value = id(callee_code)
    ct.c_uint64.from_address(w_c1 + 8).value = 0
    ct.c_uint64.from_address(w_c1 + 16).value = id(int)

    w_c2 = store.words(Callees.name, 44, 3)
    ct.c_uint64.from_address(w_c2).value = id(callee_code)
    ct.c_uint64.from_address(w_c2 + 8).value = 0
    ct.c_uint64.from_address(w_c2 + 16).value = IMPURE_TUPLE

    # Executions
    w_ex = store.words(Executions.name, 50, 1)
    ct.c_uint64.from_address(w_ex).value = 42

    code_map = {id(callee_code): callee_code}
    blob = serialize_profile(
        store,
        code,
        own_globals=gdict,
        own_builtins=bdict,
        resolve_code=code_map.get,
    )
    assert blob is not None
    restored = deserialize_profile(blob, code, own_globals=gdict, own_builtins=bdict)
    assert restored is not None
    assert restored.read(OperandTypes.name, 10) == (id(int), NUMBER, SEVERAL, IMPURE_TUPLE)
    r20 = restored.read(Receivers.name, 20)
    r30 = restored.read(Receivers.name, 30)
    c40 = restored.read(Callees.name, 40)
    c44 = restored.read(Callees.name, 44)
    assert r20 is not None and r20[:2] == (id(_fixtures.Point), id(_fixtures.SlottedVec))
    assert r30 is not None and r30[0] == (id(_fixtures.Point) | _ITSELF)
    assert c40 is not None and c40[0] == id(callee_code)
    assert c40[2] == id(int)
    assert c44 is not None and c44[0] == id(callee_code)
    assert c44[2] == IMPURE_TUPLE
    assert restored.read(Executions.name, 50) == (42,)


def test_refs_canonical_primitives_and_fallback_priority() -> None:
    import builtins
    import sys

    code = _fixtures.fn_globals_and_module.__code__
    gdict = dict(_fixtures.__dict__)
    gdict['__name__'] = _fixtures.__name__
    # Simulate aliased mutable globals pointing at small ints, interned strs, functions, classes, and enums.
    mod_name = '_paal_vault_test_alias_mod'
    mod = types.ModuleType(mod_name)
    mod.__dict__.update({
        'G_SMALL': 7,
        'G_STR': 'alpha_tag',
        'G_BIG': 20_000,
        'G_FLT': 2.5,
        'G_FD': frozendict({'k': 1, 1: 'one'}),
        'ALIAS_CLS': _fixtures.Point,
        'ALIAS_FN': _fixtures.fn_attrs_and_slots,
        'ALIAS_ENUM': _fixtures.Color.BLUE,
        'G_OBJ': _fixtures.Point(1, 2),
    })
    sys.modules[mod_name] = mod
    try:
        bdict = builtins.__dict__
        sym = RefSymbolizer(code, own_globals=mod.__dict__, own_builtins=bdict)
        ctx = ResolveContext(code, own_globals=mod.__dict__, own_builtins=bdict)

        # Seed global lookup hints + function globals + callee co_consts containing small ints / strs.
        sym.hint_global_lookup(mod.__dict__, bdict, 'G_SMALL', mod.__dict__['G_SMALL'])
        sym.hint_global_lookup(mod.__dict__, bdict, 'G_STR', mod.__dict__['G_STR'])
        sym.hint_global_lookup(mod.__dict__, bdict, 'ALIAS_CLS', _fixtures.Point)
        sym.hint_global_lookup(mod.__dict__, bdict, 'ALIAS_FN', _fixtures.fn_attrs_and_slots)
        sym.hint_global_lookup(mod.__dict__, bdict, 'ALIAS_ENUM', _fixtures.Color.BLUE)
        assert isinstance(_fixtures.fn_attrs_and_slots, types.FunctionType)
        sym.hint_function(_fixtures.fn_attrs_and_slots)

        # Canonical small ints & immortal interned strings MUST serialize as PrimitiveRef, never global slots/co_consts.
        assert sym.symbolize(7) == PrimitiveRef('int', 7)
        assert sym.symbolize(1) == PrimitiveRef('int', 1)
        assert sym.symbolize(-5) == PrimitiveRef('int', -5)
        assert sym.symbolize('alpha_tag') == PrimitiveRef('str', 'alpha_tag')

        # Canonical class, function, and enum aliases MUST resolve to QualnameRef / TypeAttrRef, never ModuleAttrRef.
        assert sym.symbolize(_fixtures.Point) == QualnameRef(_fixtures.__name__, 'Point')
        assert sym.symbolize(_fixtures.fn_attrs_and_slots) == QualnameRef(_fixtures.__name__, 'fn_attrs_and_slots')
        assert sym.symbolize(_fixtures.Color.BLUE) == TypeAttrRef(QualnameRef(_fixtures.__name__, 'Color'), 'BLUE')

        # ValueEqualCheck: exact type & bit-pattern matching (int/bool/float/-0.0/frozendict/ObjTypeRef).
        validate_record(ValueEqualCheck(ModuleAttrRef(mod_name, 'G_BIG'), PrimitiveRef('int', 20_000)), ctx)
        with pytest.raises(ValidationError):
            validate_record(ValueEqualCheck(ModuleAttrRef(mod_name, 'G_BIG'), PrimitiveRef('int', 10_000)), ctx)
        with pytest.raises(ValidationError):
            validate_record(
                ValueEqualCheck(ModuleAttrRef(mod_name, 'G_BIG'), PrimitiveRef('float', struct.pack('<d', 20_000.0))),
                ctx,
            )

        validate_record(
            ValueEqualCheck(ModuleAttrRef(mod_name, 'G_FLT'), PrimitiveRef('float', struct.pack('<d', 2.5))),
            ctx,
        )
        with pytest.raises(ValidationError):
            validate_record(
                ValueEqualCheck(ModuleAttrRef(mod_name, 'G_FLT'), PrimitiveRef('float', struct.pack('<d', 1.5))),
                ctx,
            )

        mod.__dict__['G_ZERO'] = -0.0
        validate_record(
            ValueEqualCheck(ModuleAttrRef(mod_name, 'G_ZERO'), PrimitiveRef('float', struct.pack('<d', -0.0))),
            ctx,
        )
        with pytest.raises(ValidationError):
            validate_record(
                ValueEqualCheck(ModuleAttrRef(mod_name, 'G_ZERO'), PrimitiveRef('float', struct.pack('<d', 0.0))),
                ctx,
            )

        validate_record(
            ValueEqualCheck(
                ModuleAttrRef(mod_name, 'G_FD'),
                PrimitiveRef(
                    'frozendict',
                    (
                        (PrimitiveRef('int', 1), PrimitiveRef('str', 'one')),
                        (PrimitiveRef('str', 'k'), PrimitiveRef('int', 1)),
                    ),
                ),
            ),
            ctx,
        )
        # Exact key type: bool True != int 1 in frozendict ValueEqualCheck.
        with pytest.raises(ValidationError):
            validate_record(
                ValueEqualCheck(
                    ModuleAttrRef(mod_name, 'G_FD'),
                    PrimitiveRef(
                        'frozendict',
                        (
                            (SingletonRef('True'), PrimitiveRef('str', 'one')),
                            (PrimitiveRef('str', 'k'), PrimitiveRef('int', 1)),
                        ),
                    ),
                ),
                ctx,
            )

        validate_record(
            ValueEqualCheck(ObjTypeRef(ModuleAttrRef(mod_name, 'G_OBJ')), QualnameRef(_fixtures.__name__, 'Point')),
            ctx,
        )
        with pytest.raises(ValidationError):
            validate_record(
                ValueEqualCheck(
                    ObjTypeRef(ModuleAttrRef(mod_name, 'G_OBJ')),
                    QualnameRef(_fixtures.__name__, 'SlottedVec'),
                ),
                ctx,
            )
    finally:
        sys.modules.pop(mod_name, None)


def test_seed_hints_and_symbolizer_tolerate_concurrent_dict_mutations() -> None:
    """
    Regression test for free-threaded dict-resize races in Vault seeding / symbolization and lifter super-owner lookup
    (caught by Fuzz Campaign G `hir-vault --threads` at `analyzeseed.py:_seed_class_and_global_hints`).
    """

    import builtins
    import sys
    import threading

    from ...lifting.plans import _super_owner
    from ..analyzeseed import _seed_class_and_global_hints

    mod_name = '_paal_vault_test_mt_dict_race'
    mod = types.ModuleType(mod_name)
    mod.__file__ = '<paal_vault_test_mt_dict_race>'

    class DynCls:
        def keep(self) -> int:
            return 1

    DynCls.__module__ = mod_name
    mod.__dict__['DynCls'] = DynCls
    mod.__dict__['keep_fn'] = DynCls.keep
    sys.modules[mod_name] = mod

    stop = threading.Event()
    errors: list[BaseException] = []

    def mutator() -> None:
        i = 0
        try:
            while not stop.is_set():
                mod.__dict__[f'g_{i % 64}'] = i
                mod.__dict__.pop(f'g_{(i - 16) % 64}', None)
                setattr(DynCls, f'a_{i % 64}', i)
                if hasattr(DynCls, f'a_{(i - 16) % 64}'):
                    delattr(DynCls, f'a_{(i - 16) % 64}')
                i += 1
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)

    t = threading.Thread(target=mutator)
    t.start()
    try:
        bdict = builtins.__dict__
        code = DynCls.keep.__code__
        cls_ref = ModuleAttrRef(mod_name, 'DynCls')
        for idx in range(150):
            sym = RefSymbolizer(code, own_globals=mod.__dict__, own_builtins=bdict)
            _seed_class_and_global_hints((DynCls,), mod.__dict__, (code,), sym)
            sym._find_in_dict(mod.__dict__, DynCls.keep)  # noqa: SLF001
            sym._symbolize_code(code)  # noqa: SLF001
            assert _super_owner(DynCls, code, None) is DynCls

            ctx = ResolveContext(code=code, own_globals=mod.__dict__, own_builtins=bdict)
            k = idx % 64
            for ref in (
                    TypeAttrRef(cls_ref, f'a_{k}'),
                    ModuleAttrRef(mod_name, f'g_{k}'),
                    OwnGlobalAttrRef(f'g_{k}', False),
                    QualnameRef(mod_name, f'DynCls.a_{k}'),
            ):
                try:
                    resolve_ref(ref, ctx)
                except ResolveError:
                    pass

            try:
                validate_record(
                    GlobalValueCheck(
                        globals_dict=OwnGlobalsDictRef(),
                        builtins_dict=OwnBuiltinsDictRef(),
                        name=f'g_{k}',
                        expected=PrimitiveRef('int', k),
                    ),
                    ctx,
                )
            except ValidationError:
                pass
    finally:
        stop.set()
        t.join(timeout=10.0)
        sys.modules.pop(mod_name, None)

    assert not errors, errors


def test_class_attr_check_unit_validation_and_codec() -> None:
    """Unit test `ClassAttrCheck` binary codec round-trip and rejection of mutated class defaults/methods."""

    import sys

    from ..artifact import _from_tree
    from ..artifact import _to_tree

    mod_name = '_paal_vault_test_class_attr_unit'
    mod = types.ModuleType(mod_name)
    mod.__file__ = '<paal_vault_test_class_attr_unit>'

    class Box:
        shared_def = 42
        big_def = 10_000

        def __init__(self, a: int) -> None:
            self.a = a

        def calc(self, x: int) -> int:
            return self.a + x

    Box.__module__ = mod_name
    Box.calc.__module__ = mod_name
    mod.__dict__['Box'] = Box
    sys.modules[mod_name] = mod

    try:
        _ = Box(1)  # seed split inline keys (`a`, not `shared_def`)
        cls_ref = QualnameRef(mod_name, 'Box')
        fn_ref = QualnameRef(mod_name, 'Box.calc')
        ctx = ResolveContext(Box.calc.__code__, own_globals=mod.__dict__)

        rec_cv = ClassAttrCheck('class_value', cls_ref, 'shared_def', PrimitiveRef('int', 42), by_value=True)
        rec_ca = ClassAttrCheck('class_attr', cls_ref, 'big_def', PrimitiveRef('int', 10_000), by_value=True)
        rec_m = ClassAttrCheck(
            'method',
            cls_ref,
            'calc',
            fn_ref,
            by_value=False,
            expected_code_digest=code_digest(Box.calc.__code__),
        )
        for rec in (rec_cv, rec_ca, rec_m):
            assert _from_tree(_to_tree(rec)) == rec
            validate_record(rec, ctx)

        Box.shared_def = 100
        Box.big_def = 20_000

        def alt_calc(self: Box, x: int) -> int:
            return self.a + x + 99

        Box.calc = alt_calc  # type: ignore[method-assign]
        ctx2 = ResolveContext(Box.calc.__code__, own_globals=mod.__dict__)
        for rec in (rec_cv, rec_ca, rec_m):
            with pytest.raises(ValidationError):
                validate_record(rec, ctx2)
    finally:
        sys.modules.pop(mod_name, None)


def test_vault_io_does_not_call_builtins_open(tmp_path) -> None:
    """
    Background vault saves, `/proc/self/maps` audits, packfile writes, compaction source/pyc scans, and epoch hashing
    must use raw `os.open` so they never observe or pollute user code patching `builtins.open` (e.g.
    `unittest.mock.patch('builtins.open')` in CPython's `test_argparse.TestFileTypeOpenArgs.test_open_args`).
    """

    from ..compact import live_code_digests_for_source
    from ..epoch import _digest_file
    from ..pack import EntryKind
    from ..pack import PackWriteItem
    from ..pack import write_pack
    from ..reloccommon import _read_proc_maps

    src_file = tmp_path / 'sample_mod.py'
    src_file.write_text('def f(x):\n    return x + 1\n', encoding='utf-8')
    pack_dir = tmp_path / 'packs'
    pack_dir.mkdir()

    def _forbid_open(*args: ta.Any, **kwargs: ta.Any) -> ta.Any:
        raise AssertionError(f'vault background I/O unexpectedly called builtins.open({args!r}, {kwargs!r})')

    with unittest.mock.patch('builtins.open', side_effect=_forbid_open):
        _read_proc_maps()
        digest = _digest_file(str(src_file))
        assert len(digest) == 64
        status, live, _mtime, _size = live_code_digests_for_source(str(src_file))
        assert status == 'live' and live is not None and len(live) >= 2
        pack_path = write_pack(
            str(pack_dir),
            arch='amd64',
            epoch='0' * 32,
            level=0,
            items=(
                PackWriteItem(
                    kind=EntryKind.ARTIFACT,
                    key=b'\x01' * 16,
                    subkey=b'sub',
                    raw_bytes=b'hello',
                    source_relpath=str(src_file),
                    flags=0,
                ),
            ),
        )
        assert pack_path.endswith('.pvpack')


def test_pack_reader_invalid_utf8_header_raises_pack_format_error(tmp_path) -> None:
    import struct
    import zlib

    from ..epoch import CACHE_FORMAT_VERSION
    from ..pack import _FTR_PREFIX
    from ..pack import _HDR_PREFIX
    from ..pack import PACK_MAGIC
    from ..pack import PackFormatError
    from ..pack import PackReader

    for arch_b, epoch_b in ((b'\xff\xfe', b'e1'), (b'amd64', b'\x80\x81')):
        hdr_p = _HDR_PREFIX.pack(PACK_MAGIC, CACHE_FORMAT_VERSION, 0, len(arch_b), len(epoch_b), 0, 1, 0)
        hdr_crc = zlib.crc32(hdr_p + arch_b + epoch_b) & 0xFFFF_FFFF
        hdr = hdr_p + struct.pack('<I', hdr_crc) + arch_b + epoch_b
        idx_raw = struct.pack('<I', 0)
        idx_crc = zlib.crc32(idx_raw) & 0xFFFF_FFFF
        ftr_p = _FTR_PREFIX.pack(len(hdr), len(idx_raw), len(idx_raw), idx_crc, 0, 0, CACHE_FORMAT_VERSION)
        ftr_crc = zlib.crc32(ftr_p) & 0xFFFF_FFFF
        blob = hdr + idx_raw + ftr_p + struct.pack('<I8s', ftr_crc, PACK_MAGIC)
        p = tmp_path / 'bad_utf8.pvpack'
        p.write_bytes(blob)
        with pytest.raises(PackFormatError):
            PackReader(str(p))


def test_decode_stub_bundle_malformed_schema_raises_load_error() -> None:
    import json
    import struct
    import zlib

    from ..loader import LoadError
    from ..stubs_cache import _MAGIC
    from ..stubs_cache import decode_stub_bundle

    bad_metas: tuple[ta.Any, ...] = ([], {'parts': 'bad'}, {'parts': [{'text_len': -1}]}, {'parts': []})
    for meta_obj in bad_metas:
        mb = json.dumps(meta_obj).encode('utf-8')
        body = struct.pack('<I', len(mb)) + mb
        payload = zlib.compress(body, level=1)
        crc = zlib.crc32(payload) & 0xFFFF_FFFF
        raw = _MAGIC + struct.pack('<II', len(payload), crc) + payload
        with pytest.raises(LoadError):
            decode_stub_bundle(raw)
