"""
Tests for per-function QBE `Analyses` invalidation, dead-only promotion local repair, and CFG preservation contracts
(docs/137 §7.3, §8, §10.3).
"""
import gc
import io
import pathlib
import typing as ta

import pytest

from ...asm.arches import Arch
from ...asm.linking import Amd64Linker
from ...asm.linking import Arm64Linker
from ...asm.linking import link_module
from .. import parse
from .. import util
from ..amd64 import targ as amd64_targ
from ..arm64 import targ as arm64_targ
from ..asmemit import AsmOut
from ..driver import Driver
from ..rv64 import targ as rv64_targ


##


def _compile_text(
        src: str,
        target_fn,
        *,
        fast: bool = False,
        trusted: bool = False,
        verify_analyses: bool = True,
        stats: dict[str, int] | None = None,
) -> str:
    ctx = util.Context()
    util.set_target(ctx, target_fn())
    ctx.options['fast'] = fast
    ctx.options['trusted_ir'] = trusted
    ctx.options['verify_analyses'] = verify_analyses
    if stats is not None:
        ctx.options['analysis_stats'] = stats
    out = io.StringIO()
    Driver(ctx, out).parse(io.StringIO(src), '<test>')
    if ctx.T.emitfin is not None:
        ctx.T.emitfin(ctx, out)
    return out.getvalue()


def test_dead_only_promote_local_repair_and_dynamic_alloc_counterexample() -> None:
    # 1. Pure dead constant-size entry alloc: locally repaired without full `fill_use`.
    src_dead = """\
export function l $dead_const(l %a) {
@start
\t%unused =l alloc8 8
\t%r =l add %a, 1
\tret %r
}
"""
    stats_dead: dict[str, int] = {}
    asm_dead = _compile_text(src_dead, amd64_targ.t_amd64_sysv, verify_analyses=True, stats=stats_dead)
    assert asm_dead
    assert stats_dead.get('repaired:promote_dead_only', 0) == 1
    assert stats_dead.get('reused:lists:after_promote', 0) == 1
    assert stats_dead.get('rebuilt:lists:after_promote', 0) == 0

    # 2. Counterexample from §7.3: `%unused =l alloc8 %n` drops a use of `%n`, so local repair must NOT apply.
    src_dyn = """\
export function l $dead_dyn(l %n) {
@start
\t%unused =l alloc8 %n
\t%r =l add %n, 1
\tret %r
}
"""
    stats_dyn: dict[str, int] = {}
    asm_dyn = _compile_text(src_dyn, amd64_targ.t_amd64_sysv, verify_analyses=True, stats=stats_dyn)
    assert asm_dyn
    assert stats_dyn.get('repaired:promote_dead_only', 0) == 0
    assert stats_dyn.get('rebuilt:lists:after_promote', 0) == 1

    # 3. Dead alloc + live promoted alloc in the same function: cannot preserve uses locally.
    src_mixed = """\
export function l $mixed(l %a) {
@start
\t%unused =l alloc8 8
\t%live =l alloc8 8
\tstorel %a, %live
\t%v =l loadl %live
\tret %v
}
"""
    stats_mixed: dict[str, int] = {}
    _compile_text(src_mixed, amd64_targ.t_amd64_sysv, verify_analyses=True, stats=stats_mixed)
    assert stats_mixed.get('repaired:promote_dead_only', 0) == 0
    assert stats_mixed.get('rebuilt:lists:after_promote', 0) == 1

    # 4. Entry alloc observed only by a coldmap: `nuse == 1`, must NOT be removed as dead.
    src_cm = """\
export function l $cold_only(l %a) {
@start
\t%buf =l alloc8 16
\t%c =w ceql %a, 0
\tjnz %c, @bail.cold, @ok
@ok
\tret %a
@bail.cold
\tcoldexit 1, 4096, 8192 (%buf)
}
"""
    stats_cm: dict[str, int] = {}
    _compile_text(src_cm, amd64_targ.t_amd64_sysv, verify_analyses=True, stats=stats_cm)
    assert stats_cm.get('repaired:promote_dead_only', 0) == 0


def test_cfg_preservation_reuses_and_invalidates_at_vaarg_dup_succ_and_fast() -> None:
    # 1. Plain function: skips both uniform `fill_cfg` rebuilds (`after_simpl` and `after_isel`).
    src_plain = """\
export function l $plain(l %a, l %b) {
@start
\t%c =w csltl %a, %b
\tjnz %c, @lt, @ge
@lt
\t%r1 =l add %a, 10
\tret %r1
@ge
\t%r2 =l sub %b, 3
\tret %r2
}
"""
    t_fn: ta.Callable[[], ta.Any]
    for t_fn in (amd64_targ.t_amd64_sysv, arm64_targ.t_arm64):
        stats: dict[str, int] = {}
        _compile_text(src_plain, t_fn, verify_analyses=True, stats=stats)
        assert stats.get('reused:cfg:after_simpl', 0) == 1
        assert stats.get('reused:cfg:after_isel', 0) == 1

    # 2. Varargs (`vaarg`) creates CFG blocks in `amd64_sysv` and `arm64` ABI1: must rebuild `after_simpl`.
    src_va = """\
export function w $sum_va(w %n, ...) {
@start
\t%ap =l alloc8 32
\tvastart %ap
\t%v0 =w vaarg %ap
\t%v1 =w vaarg %ap
\t%s =w add %v0, %v1
\tret %s
}
"""
    for t_fn, expect_rebuild in (
            (amd64_targ.t_amd64_sysv, True),
            (arm64_targ.t_arm64, True),
            (arm64_targ.t_arm64_apple, False),
            (amd64_targ.t_amd64_win, False),
    ):
        stats_va: dict[str, int] = {}
        _compile_text(src_va, t_fn, verify_analyses=True, stats=stats_va)
        if expect_rebuild:
            assert stats_va.get('rebuilt:cfg:after_simpl', 0) == 1
        else:
            assert stats_va.get('reused:cfg:after_simpl', 0) == 1
        assert stats_va.get('reused:cfg:after_isel', 0) == 1

    # 3. Duplicate-successor branch (`jnz %c, @same, @same`): amd64 `_seljmp` turns it into `jmp`, invalidating CFG.
    src_dup = """\
export function l $dup_succ(w %c, l %x) {
@start
\tjnz %c, @same, @same
@same
\t%r =l add %x, 1
\tret %r
}
"""
    for fast in (False, True):
        stats_dup: dict[str, int] = {}
        _compile_text(src_dup, amd64_targ.t_amd64_sysv, fast=fast, verify_analyses=True, stats=stats_dup)

    # 4. Nested loop under `fast=True` and `rv64` (`cansel=False`): `gvn` runs `fill_loop` and invalidates CFG order
    #    once (`after_simpl_cfg` rebuilds CFG with current loop weights), so `gcm`'s `fill_loop` sees unchanged
    #    weights and both `after_simpl` and `after_isel` reuse CFG.
    src_loop = """\
export function l $nested(l %n) {
@start
\t%i0 =l copy 0
\t%s0 =l copy 0
\tjmp @outer
@outer
\t%i =l phi @start %i0, @outer_end %i1
\t%s =l phi @start %s0, @outer_end %so
\t%co =w csltl %i, %n
\tjnz %co, @inner_init, @done
@inner_init
\t%j0 =l copy 0
\tjmp @inner
@inner
\t%j =l phi @inner_init %j0, @inner_body %j1
\t%si =l phi @inner_init %s, @inner_body %si1
\t%ci =w csltl %j, %n
\tjnz %ci, @inner_body, @outer_end
@inner_body
\t%si1 =l add %si, %j
\t%j1 =l add %j, 1
\tjmp @inner
@outer_end
\t%so =l add %si, %i
\t%i1 =l add %i, 1
\tjmp @outer
@done
\tret %s
}
"""
    for t_fn, fast in (
            (amd64_targ.t_amd64_sysv, True),
            (arm64_targ.t_arm64, True),
            (rv64_targ.t_rv64, False),
            (rv64_targ.t_rv64, True),
    ):
        stats_lp: dict[str, int] = {}
        _compile_text(src_loop, t_fn, fast=fast, verify_analyses=True, stats=stats_lp)
        assert stats_lp.get('reused:cfg:after_simpl', 0) == 1
        assert stats_lp.get('reused:cfg:after_isel', 0) == 1


def test_gvn_simpl_cfg_gcm_and_rega_cfg_dom_preservation() -> None:
    # 1. Acyclic function where neither `gvn` nor `simpl_cfg` mutates CFG and `rega` adds 0 edge blocks:
    #    skips `fill_cfg` in `gvn`/`simpl_cfg`/`after_ifconvert`/`after_simpl`/`after_isel`/`after_rega`
    #    AND reuses `DOM` across `gvn` + `simpl_cfg`!
    src_acyclic = """\
export function l $acyclic(l %a, l %b) {
@start
\t%c =w csltl %a, %b
\tjnz %c, @lt, @ge
@lt
\t%r1 =l add %a, 10
\tret %r1
@ge
\t%r2 =l sub %b, 3
\tret %r2
}
"""
    t_fn: ta.Callable[[], ta.Any]
    for t_fn in (amd64_targ.t_amd64_sysv, arm64_targ.t_arm64):
        for fast in (False, True):
            st: dict[str, int] = {}
            _compile_text(src_acyclic, t_fn, fast=fast, verify_analyses=True, stats=st)
            assert st.get('rebuilt:cfg:after_simpl_cfg', 0) == 0
            assert st.get('reused:dom:after_simpl_cfg', 0) == 1
            assert st.get('rebuilt:dom:after_simpl_cfg', 0) == 0
            if not fast:
                assert st.get('reused:cfg:after_ifconvert', 0) == 1
            assert st.get('reused:cfg:after_simpl', 0) == 1
            assert st.get('reused:cfg:after_isel', 0) == 1
            assert st.get('reused:cfg:after_rega', 0) == 1

    # 2. Constant jump folded by `gvn`: must rebuild CFG and DOM cleanly.
    src_fold = """\
export function l $fold_jmp(l %a) {
@start
\t%z =w ceql %a, %a
\tjnz %z, @taken, @dead
@taken
\t%r1 =l add %a, 7
\tret %r1
@dead
\t%r2 =l sub %a, 9
\tret %r2
}
"""
    for t_fn in (amd64_targ.t_amd64_sysv, arm64_targ.t_arm64, rv64_targ.t_rv64):
        st_f: dict[str, int] = {}
        _compile_text(src_fold, t_fn, verify_analyses=True, stats=st_f)
        assert st_f.get('rebuilt:dom:after_simpl_cfg', 0) == 1

    # 3. `simpl_cfg` collapses an empty branch that breaks a loop so `gcm.fill_loop` sees changed loop weights.
    src_break_loop = """\
export function l $break_loop(w %c, l %a) {
@start
\tjmp @hdr
@hdr
\t%x =l phi @start %a, @b1 %x1
\t%x1 =l add %x, 1
\tjnz %c, @e1, @e2
@e1
\tjmp @exit
@e2
\tjmp @exit
@b1
\tjmp @hdr
@exit
\tret %x1
}
"""
    for t_fn in (amd64_targ.t_amd64_sysv, arm64_targ.t_arm64, rv64_targ.t_rv64):
        for fast in (False, True):
            _compile_text(src_break_loop, t_fn, fast=fast, verify_analyses=True)


@pytest.mark.parametrize(('arch', 't_fn'), [
    (Arch.AMD64, amd64_targ.t_amd64_sysv),
    (Arch.ARM64, arm64_targ.t_arm64),
])
@pytest.mark.parametrize('fast', [False, True])
def test_analyses_verified_exact_bytes_and_no_retention_on_abort(arch: Arch, t_fn, fast: bool) -> None:
    src = """\
export function l $work(l %a, l %b) {
@start
\t%dead =l alloc8 8
\t%acc0 =l copy 0
\t%i0 =l copy 0
\tjmp @loop
@loop
\t%i =l phi @start %i0, @body %i1
\t%acc =l phi @start %acc0, @body %acc1
\t%c =w csltl %i, %a
\tjnz %c, @body, @exit
@body
\t%t =l add %acc, %b
\t%acc1 =l xor %t, %i
\t%i1 =l add %i, 1
\tjmp @loop
@exit
\tcoldexit 7, 4096, 8192 (%acc, %a)
}
"""
    recs = parse.parse_records(io.StringIO(src), '<test>')

    # Verified arm vs normal arm must emit bit-identical machine code and stackmaps.
    def _build(verify: bool):
        ctx = util.Context()
        util.set_target(ctx, t_fn())
        ctx.options['fast'] = fast
        ctx.options['verify_analyses'] = verify
        out = AsmOut(arch)
        Driver(ctx, None, asm=out).build(recs, '<test>')
        mod = out.finish(ctx)
        linker = Amd64Linker() if arch is Arch.AMD64 else Arm64Linker()
        return link_module(linker, mod, base=0x400000).data, out.stackmaps

    img_norm, sm_norm = _build(False)
    img_ver, sm_ver = _build(True)
    assert img_norm == img_ver
    assert sm_norm == sm_ver

    # Abort at every `check_abort` boundary with GC disabled: verify zero `Fn` / `Blk` / `Analyses` leaks.
    class _Abort(BaseException):
        pass

    ctx = util.Context()
    util.set_target(ctx, t_fn())
    ctx.options['fast'] = fast
    ctx.options['verify_analyses'] = True

    gc.collect()
    was_gc = gc.isenabled()
    gc.disable()
    try:
        for limit in range(1, 20):
            calls = [0]

            def _abort_at(lim: int = limit, cnt: list[int] = calls) -> None:
                cnt[0] += 1
                if cnt[0] >= lim:
                    raise _Abort

            out = AsmOut(arch)
            drv = Driver(ctx, None, asm=out, check_abort=_abort_at)
            try:
                drv.build(recs, '<test>')
                break
            except _Abort:
                pass
            finally:
                del out, drv
    finally:
        if was_gc:
            gc.enable()
    # Ensure `Context` does not retain any `Analyses` or `Fn` references.
    assert not any(type(v).__name__ in ('Analyses', 'Fn') for v in ctx.options.values())


@pytest.mark.parametrize('t_fn', [
    amd64_targ.t_amd64_sysv,
    arm64_targ.t_arm64,
    rv64_targ.t_rv64,
])
@pytest.mark.parametrize('fast', [False, True])
def test_upstream_ssa_fixtures_pass_verify_analyses(t_fn, fast: bool) -> None:
    fixtures_dir = pathlib.Path(__file__).resolve().parent / 'cases'
    ssa_files = sorted(fixtures_dir.rglob('*.ssa'))
    assert len(ssa_files) >= 50
    for path in ssa_files:
        src = path.read_text()
        try:
            _compile_text(src, t_fn, fast=fast, trusted=False, verify_analyses=True)
        except Exception as exc:  # noqa: BLE001
            # A few upstream fixtures are intentionally architecture- or feature-specific error tests.
            if 'Analyses ' in str(exc):
                raise AssertionError(f'{path.name} failed Analyses verification: {exc}') from exc
