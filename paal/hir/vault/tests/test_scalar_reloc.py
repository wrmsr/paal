"""A CPython executable mapping may overlap the block-count bound and Py_TPFLAGS_LONG_SUBCLASS."""
import types
import unittest.mock

import pytest

from ....mir import FunctionBuilder
from ....mir import Ty
from ....mir.nodes import Const
from ....mir.nodes import ScalarConst
from ...ir.ops import ConstInt
from ...lowering.corerules import _lower_const_int
from ...lowering.deoptvirtuals import DeoptVirtualEmitter
from ...lowering.deoptvm import V_NULL
from ...lowering.deoptvm import DeoptTableBuilder
from .. import mirrewrite
from ..artifact import RawU64Slot
from ..artifact import RuntimeAddrSlot
from ..reloccommon import UncacheableError


##


_BOUND = 1 << 24


@pytest.mark.parametrize('compare', [True, False])
def test_scalar_mapping_collision(compare: bool) -> None:
    # Model both rega's nblk < 2**24 and an inlined tp_flags & (1 << 24). Force a collision on PIE builds too.
    lo = unittest.mock.Mock()
    lo.mir = types.SimpleNamespace(relocating=True)
    literal = _lower_const_int(lo, ConstInt(value=_BOUND))
    assert isinstance(literal, ScalarConst)
    raw = Const(_BOUND)
    fb = FunctionBuilder('test_scalar', ret=Ty.L, params=[(Ty.L, 'x')])
    fb.block('start')
    x = fb.param('x')
    a = fb.cmp('csltl', x, literal) if compare else fb.and_(x, literal)
    b = fb.cmp('csltl', x, raw) if compare else fb.and_(x, raw)
    fb.ret(fb.add(a, b))
    slot = RuntimeAddrSlot('bool_true')
    with unittest.mock.patch.object(mirrewrite, '_read_proc_maps', return_value=((_BOUND, _BOUND + 4096),)):
        # Even a known immediate with an extra numeric exemption cannot excuse the untagged operand.
        with pytest.raises(UncacheableError, match='leaked_process_address'):
            mirrewrite._rewrite_mir_with_patch_table(fb.fn, {}, {_BOUND})

        # When an address with identical bits is registered, relocate just that operand.
        fn, slots = mirrewrite._rewrite_mir_with_patch_table(fb.fn, {_BOUND: slot}, {_BOUND})
        assert slots == (slot,)
        assert any(getattr(inst, 'rhs', None) is literal for inst in fn.blocks[0].insts)
        assert all(getattr(inst, 'rhs', None) is not raw for inst in fn.blocks[0].insts)


@pytest.mark.parametrize('is_ptr', [False, True])
def test_deopt_scalar_mapping_collision(is_ptr: bool) -> None:
    table = DeoptTableBuilder()
    prog = table.new_site()
    emit = unittest.mock.Mock()
    emit._mir = types.SimpleNamespace(relocating=True)
    literal = DeoptVirtualEmitter.hir_val(emit, prog, ConstInt(value=_BOUND))
    assert literal == prog.val(ScalarConst(_BOUND))
    assert prog.val(ScalarConst(0)) == V_NULL

    # Even an explicitly pointer-valued use of a tagged constant must go through address resolution.
    if is_ptr:
        other = prog.val(ScalarConst(_BOUND), is_ptr=True)
        error = 'deopt_table_unknown_ptr'
    else:
        other = prog.val(Const(_BOUND))
        assert other == prog.const_u64(_BOUND)
        error = 'deopt_table_leaked_ptr'
    assert literal != other
    prog.ret(literal)
    table.finish_site(prog)

    slot = RuntimeAddrSlot('bool_true')
    # `_build_deopt_table_spec` must never consult `/proc/self/maps` (relocation & fail-closed checks are OS-agnostic).
    with unittest.mock.patch.object(
        mirrewrite, '_read_proc_maps', side_effect=AssertionError('must not read /proc/self/maps'),
    ):
        with pytest.raises(UncacheableError, match=error):
            mirrewrite._build_deopt_table_spec(table, {}, {})

        spec = mirrewrite._build_deopt_table_spec(table, {_BOUND: slot}, {})
        assert spec is not None
        assert spec.const_slots == (RawU64Slot(_BOUND), slot)


def test_all_entry_and_llpy_stubs_relocate_under_low_mapped_memory() -> None:
    """
    Simulate a worst-case non-PIE / low-heap address space where the entire `[64 KiB .. 4 GiB)` range is mapped.
    Every entry stub and every registered `paal/llpy` stub must still relocate cleanly with zero scalar collisions.
    """

    from .... import _rt  # noqa: PLC0415
    from .... import api  # noqa: PLC0415
    from ....llpy.stubs import ensure_loaded  # noqa: PLC0415
    from ....symbols import SymbolTable  # noqa: PLC0415
    from ....targets import get_native_target  # noqa: PLC0415
    from ..stubs_cache import _build_ll_stub_part  # noqa: PLC0415
    from ..stubs_cache import build_relocatable_stubs  # noqa: PLC0415

    reg = ensure_loaded()
    tgt = get_native_target()
    wide_low_map = ((0x0001_0000, 0x1_0000_0000),)

    api.install(engine='hir', threshold=10**9, compile_workers=0)
    try:
        helpers = SymbolTable(_rt.get_helper_addrs())

        def _stub_res(sub_fn: object) -> int:
            for k, (f, _) in reg._defs.items():  # noqa: SLF001
                if f is sub_fn:
                    return helpers[k]
            sub_name = getattr(sub_fn, '__name__', None)
            if isinstance(sub_name, str) and callable(sub_fn):
                reg.register(sub_name, sub_fn)
                return helpers[sub_name]
            raise KeyError(sub_fn)

        with unittest.mock.patch.object(mirrewrite, '_read_proc_maps', return_value=wide_low_map):
            bundle = build_relocatable_stubs(helpers, tgt)
            assert len(bundle.parts) == 6

            failures: list[tuple[str, str]] = []
            for name in sorted(reg._defs):  # noqa: SLF001
                fn, spec = reg._defs[name]  # noqa: SLF001
                try:
                    _build_ll_stub_part(name, fn, spec, helpers, tgt.arch, stub_resolver=_stub_res)
                except Exception as exc:  # noqa: BLE001
                    failures.append((name, f'{type(exc).__name__}: {exc}'))
            assert not failures, f'{len(failures)} llpy stubs failed relocation under low maps: {failures[:10]}'
    finally:
        api.shutdown()


def test_showcase_functions_relocate_under_low_mapped_memory() -> None:
    """
    Exercise real profiled optimizing HIR compiles (including `compact_value_limit`, deopt tables, frameless/unboxed
    entries, wide ints, struct ops, dataclasses, generators, closures, exceptions) under `[64 KiB .. 4 GiB)` mapped.
    """

    import builtins  # noqa: PLC0415

    from ...profiling.reading import RecordedProfile  # noqa: PLC0415
    from ...profiling.store import ProfileStore  # noqa: PLC0415
    from ...runtime.compiling import Inputs  # noqa: PLC0415
    from ...runtime.compiling import plan_sites  # noqa: PLC0415
    from ...runtime.tiers import OPTIMIZING as _OPT_TIER  # noqa: PLC0415
    from ..bundle.showcase import _build_feature_showcase  # noqa: PLC0415
    from ..reloc import compile_relocatable  # noqa: PLC0415

    wide_low_map = ((0x0001_0000, 0x1_0000_0000),)
    showcase = _build_feature_showcase()
    with unittest.mock.patch.object(mirrewrite, '_read_proc_maps', return_value=wide_low_map):
        for fn, _args in showcase:
            code = fn.__code__
            dicts = (fn.__globals__, builtins.__dict__)
            rprof = RecordedProfile(ProfileStore())
            sp = plan_sites(code, rprof, global_dicts=(id(dicts[0]), id(dicts[1])))
            art = compile_relocatable(
                code,
                Inputs(tier=_OPT_TIER, profile=rprof, dicts=dicts, site_plans=sp, allow_instrumented=True),
                direct_entries=True,
                entry_mode='hook',
            )
            assert len(art.text_bytes) > 0
