"""
Interleaved same-process A/B/C micro-benchmark comparing stock HIR vs `$__pt` relocatable HIR (`hoist=0` vs
`hoist=4` loop-invariant hoisting) on 6 worst-case tight loops!

Running 3 identical cloned functions (`_stk`, `_p0`, `_p4`) interleaved back-to-back inside the SAME process
cancels CPU frequency / neighbor drift and isolates the true steady-state cost of `$__pt` indirection to sub-1%
precision, alongside exact `amd64` and `arm64` `.text` size and relocation counts.

Example:
    ./python -m x.codecache.bench.bench_micro_pt
"""
import dataclasses as dc
import math
import statistics
import sys
import time
import types
import typing as ta

import paal
import paal.runtime
from paal import _rt
from paal.hir.lowering.entries import has_direct_entry
from paal.hir.lowering.entries import stubs as entry_stubs
from paal.hir.runtime.compiling import compile_code
from paal.hir.runtime.compiling import made_from
from paal.symbols import SymbolTable
from paal.targets import Target
from paal.targets import get_native_target
from paal.tools.interpreter import interpreter_build

from .. import reloc as reloc_mod
from ..loader import materialize_artifact


##
# Tight-loop workload functions


GLOBAL_SCALE = 7


class Pt:
    def __init__(self, x: int, y: int) -> None:
        self.x = x
        self.y = y


class Poly1:
    def __init__(self, v: int) -> None:
        self.v = v

    def calc(self) -> int:
        return self.v + 1


class Poly2:
    def __init__(self, v: int) -> None:
        self.v = v

    def calc(self) -> int:
        return self.v * 2


class Poly3:
    def __init__(self, v: int) -> None:
        self.v = v

    def calc(self) -> int:
        return self.v - 3


@dc.dataclass(slots=True)
class Rec:
    a: int
    b: int


def _non_spliced_helper(x: int) -> int:
    s = 0
    for i in range(3):
        s += x + i
    return s


def loop_int_arith(n: int) -> int:
    acc = 0
    for i in range(n):
        acc += (i * 3 + 7) ^ (i >> 1)
    return acc


def loop_attr_load(pts: list[Pt]) -> int:
    acc = 0
    for p in pts:
        acc += p.x * 3 + p.y
    return acc


def loop_poly_dispatch(objs: list[ta.Any]) -> int:
    acc = 0
    for o in objs:
        acc += o.v + o.calc()
    return acc


def loop_global_and_c(xs: list[float]) -> int:
    acc = 0
    for x in xs:
        acc += math.floor(x) * GLOBAL_SCALE
    return acc


def loop_alloc_record(n: int) -> int:
    acc = 0
    for i in range(n):
        r = Rec(i, i + 1)
        acc += r.a + r.b
    return acc


def loop_known_call(n: int) -> int:
    acc = 0
    for i in range(n):
        acc += _non_spliced_helper(i)
    return acc


def _make_inputs() -> dict[str, tuple[ta.Callable[..., ta.Any], tuple[ta.Any, ...], int]]:
    n = 2000
    pts = [Pt(i, i + 1) for i in range(n)]
    polys = [Poly1(i) if i % 3 == 0 else (Poly2(i) if i % 3 == 1 else Poly3(i)) for i in range(n)]
    floats = [float(i) * 1.25 for i in range(n)]
    return {
        'loop_int_arith': (loop_int_arith, (n,), n),
        'loop_attr_load': (loop_attr_load, (pts,), n),
        'loop_poly_dispatch': (loop_poly_dispatch, (polys,), n),
        'loop_global_and_c': (loop_global_and_c, (floats,), n),
        'loop_alloc_record': (loop_alloc_record, (n,), n),
        'loop_known_call': (loop_known_call, (n,), n),
    }


def main() -> int:
    print(f'=== Interleaved Same-Process Tight-Loop $__pt Benchmark ({interpreter_build()}) ===\n')
    inputs = _make_inputs()

    # Measure CPython baseline first (before paal.install).
    cpy_ns: dict[str, float] = {}
    cpy_res: dict[str, ta.Any] = {}
    for name, (fn, args, n) in inputs.items():
        cpy_res[name] = fn(*args)
        for _ in range(3):
            fn(*args)
        s = []
        for _ in range(15):
            t0 = time.perf_counter_ns()
            for _ in range(4):
                fn(*args)
            s.append((time.perf_counter_ns() - t0) / (4 * n))
        cpy_ns[name] = statistics.median(s)

    paal.install(engine='hir', threshold=2, compile_workers=0, direct_entries=True)
    try:
        # Warm every benchmark to settled optimizing tier so we capture its real ProfileStore.
        warm_mds: dict[str, ta.Mapping[str, ta.Any]] = {}
        for name, (fn, args, _n) in inputs.items():
            for _ in range(8):
                for _ in range(12):
                    fn(*args)
                while not paal.runtime.is_runtime_idle():
                    time.sleep(0.01)
                md = paal.get_compiled_metadata(fn.__code__) or {}
                if md.get('tier') == 'optimizing' and not md.get('held_back'):
                    break
            warm_mds[name] = paal.get_compiled_metadata(fn.__code__) or {}

        _rt.set_thread_disabled(True)
        try:
            tgt = get_native_target()
            arm_tgt = Target('arm64', 'linux')
            helpers = SymbolTable(_rt.get_helper_addrs())
            known_stub = entry_stubs(helpers, tgt).known
            import builtins  # noqa: PLC0415

            gdict = globals()
            bdict = builtins.__dict__

            clones: dict[str, tuple[ta.Any, ...]] = {}
            for name, (fn, _args, _n) in inputs.items():
                md = warm_mds[name]
                res_code = paal.runtime._RUNTIME.resolve_code  # noqa: SLF001
                made = made_from(md, dicts=(gdict, bdict), resolve_code=res_code)

                # Clone 1: stock HIR
                c_stk = fn.__code__.replace(co_name=fn.__name__ + '_stk')
                f_stk = types.FunctionType(c_stk, fn.__globals__, c_stk.co_name, fn.__defaults__, fn.__closure__)
                comp = compile_code(c_stk, made, direct_entries=True)
                _rt.attach_code(c_stk, comp.mem, 0, comp.metadata, 0, False)
                if has_direct_entry(c_stk):
                    _rt.set_direct_entry(c_stk, known_stub)

                # Clone 2: $__pt hoist=0 (per-block CSE)
                reloc_mod.HOIST_LOOP_PT_LIMIT = 0
                c_p0 = fn.__code__.replace(co_name=fn.__name__ + '_p0')
                f_p0 = types.FunctionType(c_p0, fn.__globals__, c_p0.co_name, fn.__defaults__, fn.__closure__)
                art0 = reloc_mod.compile_relocatable(c_p0, made, direct_entries=True)
                ld0 = materialize_artifact(art0, c_p0, own_globals=gdict, own_builtins=bdict, direct_entries=True)
                _rt.attach_code(c_p0, ld0.mem, 0, ld0.metadata, 0, False)
                if has_direct_entry(c_p0):
                    _rt.set_direct_entry(c_p0, known_stub)

                # Clone 3: $__pt hoist=4 (loop-invariant hoisted)
                reloc_mod.HOIST_LOOP_PT_LIMIT = 4
                c_p4 = fn.__code__.replace(co_name=fn.__name__ + '_p4')
                f_p4 = types.FunctionType(c_p4, fn.__globals__, c_p4.co_name, fn.__defaults__, fn.__closure__)
                art4 = reloc_mod.compile_relocatable(c_p4, made, direct_entries=True)
                ld4 = materialize_artifact(art4, c_p4, own_globals=gdict, own_builtins=bdict, direct_entries=True)
                _rt.attach_code(c_p4, ld4.mem, 0, ld4.metadata, 0, False)
                if has_direct_entry(c_p4):
                    _rt.set_direct_entry(c_p4, known_stub)

                # Cross-arch arm64 code size & relocation count
                reloc_mod.HOIST_LOOP_PT_LIMIT = 0
                art_a64 = reloc_mod.compile_relocatable(c_p0, made, target=arm_tgt, direct_entries=True)
                clones[name] = (
                    f_stk, f_p0, f_p4,
                    int(comp.mem.size), len(art0.text_bytes), len(art4.text_bytes),
                    len(art0.patch_slots), len(art_a64.text_bytes), len(art_a64.arm64_relocs),
                )
        finally:
            _rt.set_thread_disabled(False)
            reloc_mod.HOIST_LOOP_PT_LIMIT = 0

        print(
            f'{"Benchmark":<20} {"cpy ns":>7} {"stk ns":>7} {"pt0 ns":>7} {"pt0/stk":>8} '
            f'{"pt4 ns":>7} {"pt4/stk":>8} {"stkB":>6} {"pt0B":>6} {"slots":>5} {"a64B":>6} {"a64rel":>6}',
        )
        print('-' * 107)
        p0_deltas: list[float] = []
        p4_deltas: list[float] = []
        for name, (_fn, args, n) in inputs.items():
            f_stk, f_p0, f_p4, sz_s, sz_0, _sz_4, nsl, a64_b, a64_r = clones[name]
            r_s, r_0, r_4 = f_stk(*args), f_p0(*args), f_p4(*args)
            if not (r_s == r_0 == r_4 == cpy_res[name]):
                raise RuntimeError(f'mismatch on {name}!')
            t_s: list[float] = []
            t_0: list[float] = []
            t_4: list[float] = []
            for rnd in range(45):
                order = [(f_stk, t_s), (f_p0, t_0), (f_p4, t_4)]
                if rnd % 2:
                    order.reverse()
                for f, acc in order:
                    t0 = time.perf_counter_ns()
                    for _ in range(5):
                        f(*args)
                    acc.append((time.perf_counter_ns() - t0) / (5 * n))
            ms = statistics.median(t_s)
            m0 = statistics.median(t_0)
            m4 = statistics.median(t_4)
            d0 = 100.0 * (m0 - ms) / ms
            d4 = 100.0 * (m4 - ms) / ms
            p0_deltas.append(d0)
            p4_deltas.append(d4)
            print(
                f'{name:<20} {cpy_ns[name]:7.1f} {ms:7.2f} {m0:7.2f} {d0:+7.2f}% '
                f'{m4:7.2f} {d4:+7.2f}% {sz_s:6d} {sz_0:6d} {nsl:5d} {a64_b:6d} {a64_r:6d}',
            )
        print('-' * 107)
        print(
            f'Mean steady-state delta across 6 tight loops: '
            f'pt0 (per-block CSE) = {statistics.mean(p0_deltas):+.2f}% | '
            f'pt4 (entry-hoisted) = {statistics.mean(p4_deltas):+.2f}%',
        )
    finally:
        paal.uninstall()
    return 0


if __name__ == '__main__':
    sys.exit(main())
