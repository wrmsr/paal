"""
Native SIGPROF instruction-pointer sampling for settled application runs.

Reuses `x/ipsampler.c` (via `x.pyperfprof.build_sampler`) and builds an exact address-interval resolver across JIT
bodies (`JIT:opt`, `JIT:FL`, `JIT:UB`, `JIT:first`), direct-entry stubs, `llpy` stubs, `paal._rt`, CPython (mapping
tail-call `_TAIL_CALL_*` opcode handlers to `py:opcode`), TLS, C extensions, and `libc`/`libm`.
"""
import bisect
import collections
import ctypes as ct
import os
import time
import types
import typing as ta

import paal
from paal import _rt
from paal.runtime import _RUNTIME as _PAAL_RT

from .types import WorkloadUnit


##


class _Sample(ct.Structure):
    _fields_ = [
        ('rip', ct.c_uint64),
        ('caller', ct.c_uint64),
    ]


def collect_compiled_code_objects() -> dict[int, tuple[types.CodeType, ta.Mapping[str, ta.Any], dict[str, ta.Any]]]:
    """Snapshot all live code objects currently carrying a native entry point."""

    objs: dict[int, tuple[types.CodeType, ta.Mapping[str, ta.Any], dict[str, ta.Any]]] = {}
    for ref, md in list(_PAAL_RT._compiled_metadata._entries.values()):  # noqa: SLF001
        co = ref()
        if co is None or not md:
            continue
        st = paal.get_code_state(co)
        if not st or not st.get('entry'):
            continue
        objs[id(co)] = (co, md, st)
    return objs


def make_ip_resolver(
        code_objs: ta.Mapping[int, tuple[types.CodeType, ta.Mapping[str, ta.Any], dict[str, ta.Any]]],
) -> ta.Callable[[int], tuple[str, str, int]]:
    """Build a fast bisect-backed IP classifier matching `x.pyperfprof` plus `_TAIL_CALL_* -> py:opcode`."""

    from paal.hir.lowering import entries as hir_entries  # noqa: PLC0415
    from paal.llpy import stubs as llpy_stubs  # noqa: PLC0415
    from paal.tools import footprint  # noqa: PLC0415
    from x import pyperfprof  # noqa: PLC0415

    intervals: list[tuple[int, int, str, str, int]] = []
    for cid, (co, md, st) in code_objs.items():
        entry = int(st['entry'])
        total_sz = int(md.get('code_bytes') or 0)
        if not entry or not total_sz:
            continue
        kind = str(md.get('kind') or '')
        qn = f'{co.co_qualname}@{os.path.basename(co.co_filename)}:{co.co_firstlineno}'
        fl_off = md.get('frameless_offset')
        fl_sz = int(md.get('fl_code_bytes') or 0)
        ub_off = md.get('unboxed_offset')
        ub_sz = int(md.get('ub_code_bytes') or 0)
        base_end = total_sz
        if fl_off is not None and fl_off < base_end:
            base_end = fl_off
        if ub_off is not None and ub_off < base_end:
            base_end = ub_off
        base_cat = 'JIT:first' if kind == 'hir_first' else 'JIT:opt'
        intervals.append((entry, entry + base_end, base_cat, qn, cid))
        if fl_off is not None and fl_sz > 0:
            intervals.append((entry + fl_off, entry + fl_off + fl_sz, 'JIT:FL', qn, cid))
        if ub_off is not None and ub_sz > 0:
            intervals.append((entry + ub_off, entry + ub_off + ub_sz, 'JIT:UB', qn, cid))

    if hir_entries._STUBS:  # noqa: SLF001
        st_obj = hir_entries._STUBS[0]  # noqa: SLF001
        mem_end = st_obj.mem.addr + st_obj.mem.size
        pts = sorted([
            (st_obj.known, 'entries:known'),
            (st_obj.found, 'entries:found'),
            (st_obj.bound, 'entries:bound'),
            (st_obj.vec, 'entries:vec'),
            (st_obj.for_iter, 'entries:for_iter'),
            (st_obj.send, 'entries:send'),
        ])
        for idx, (lo, nm) in enumerate(pts):
            hi = pts[idx + 1][0] if idx + 1 < len(pts) else mem_end
            intervals.append((lo, hi, 'entries', nm, 0))

    for key, mem in list(llpy_stubs.STUBS._compiled_mems.items()):  # noqa: SLF001
        stub_nm = key.split(':', 1)[0]
        intervals.append((mem.addr, mem.addr + mem.size, 'llpy', f'llpy:{stub_nm}', 0))

    intervals.sort(key=lambda x: x[0])
    iv_starts = [x[0] for x in intervals]

    maps, file_starts = footprint._read_maps(os.getpid())  # noqa: SLF001
    elf_cache: dict[str, tuple[int, list[tuple[int, int, str]], list[int]] | None] = {}
    for _, _, _, path in maps:
        if path and path not in elf_cache:
            parsed = footprint._elf_functions(path)  # noqa: SLF001
            if parsed is None:
                elf_cache[path] = None
            else:
                fv, syms = parsed
                elf_cache[path] = (fv, syms, [s[0] for s in syms])
    map_starts = [m[0] for m in maps]

    def resolve_ip(ip: int) -> tuple[str, str, int]:
        pos = bisect.bisect_right(iv_starts, ip) - 1
        if pos >= 0:
            lo, hi, cat, sym, cid = intervals[pos]
            if lo <= ip < hi:
                return (cat, sym, cid)

        mpos = bisect.bisect_right(map_starts, ip) - 1
        if mpos >= 0:
            mlo, mhi, rname, mpath = maps[mpos]
            if mlo <= ip < mhi:
                sym_name = '?'
                cached = elf_cache.get(mpath) if mpath else None
                if cached is not None:
                    fv, syms, sstarts = cached
                    fbase = file_starts.get(mpath, mlo)
                    rel = ip - fbase + fv
                    spos = bisect.bisect_right(sstarts, rel) - 1
                    if spos >= 0:
                        sv, ssz, snm = syms[spos]
                        if ssz == 0 or rel < sv + ssz:
                            sym_name = snm
                if rname == 'paal _rt':
                    if 'deopt_vm' in sym_name or 'eval_val' in sym_name:
                        return ('rt:deopt_vm', f'rt:{sym_name}', 0)
                    if any(k in sym_name for k in ('call_', 'ctor', 'gen_resume', 'invoke_')):
                        return ('rt:calls', f'rt:{sym_name}', 0)
                    if 'hir_' in sym_name or 'frame' in sym_name or 'eval' in sym_name:
                        return ('rt:frames', f'rt:{sym_name}', 0)
                    return ('rt:other', f'rt:{sym_name}', 0)
                if rname == 'python':
                    if sym_name.startswith('_TAIL_CALL_'):
                        return ('py:opcode', f'py:{sym_name}', 0)
                    return (pyperfprof._categorize_python_sym(sym_name), f'py:{sym_name}', 0)  # noqa: SLF001
                if rname == 'libc':
                    return ('libc_libm', f'libc:{sym_name}', 0)
                if rname == 'generated code':
                    return ('JIT:other', 'JIT:unknown_gen', 0)
                if 'ld-linux' in mpath or '__tls_get_addr' in sym_name:
                    return ('tls', f'tls:{sym_name}', 0)
                base_lib = os.path.basename(mpath) if mpath else rname
                if base_lib.startswith(('libm.', 'libm-')):
                    return ('libc_libm', f'libm:{sym_name}', 0)
                return ('cext', f'{base_lib}:{sym_name}', 0)
        return ('unknown', f'0x{ip:x}', 0)

    return resolve_ip


def sample_workloads(
        units: ta.Sequence[WorkloadUnit],
        expected: ta.Sequence[ta.Any],
        *,
        is_jit: bool,
        duration_s: float = 4.0,
        period_us: int = 701,
        top_symbols: int = 50,
) -> dict[str, ta.Any]:
    """Run SIGPROF sampling over `units` for `duration_s` and return categorized sample counts."""

    if duration_s <= 0:
        return {}

    from x import pyperfprof  # noqa: PLC0415

    lib = ct.CDLL(pyperfprof.build_sampler())
    lib.sampler_start.argtypes = [ct.c_int]
    lib.sampler_stop.argtypes = []
    lib.sampler_count.restype = ct.c_uint64
    lib.sampler_data.restype = ct.POINTER(_Sample)

    before_compiles = _PAAL_RT._compiles  # noqa: SLF001
    rounds = 0
    got: list[ta.Any] = []
    t0 = time.perf_counter()
    if is_jit:
        _rt.set_thread_disabled(False)
    lib.sampler_start(period_us)
    try:
        while time.perf_counter() - t0 < duration_s:
            got = [unit.fn(unit.arg) for unit in units]
            rounds += 1
    finally:
        lib.sampler_stop()
        if is_jit:
            _rt.set_thread_disabled(True)
    dur = time.perf_counter() - t0

    if got != list(expected):
        raise RuntimeError('workload output mismatch during SIGPROF sampling')

    objs = collect_compiled_code_objects() if is_jit else {}
    resolver = make_ip_resolver(objs)
    n_samples = int(lib.sampler_count())
    data = lib.sampler_data()
    categories: collections.Counter[str] = collections.Counter()
    symbols: collections.Counter[str] = collections.Counter()
    for i in range(n_samples):
        cat, sym, _ = resolver(int(data[i].rip))
        categories[cat] += 1
        if cat != 'unknown':
            symbols[sym] += 1

    return {
        'categories': dict(categories),
        'symbols': symbols.most_common(top_symbols),
        'samples': n_samples,
        'rounds': rounds,
        'duration': dur,
        'extra_compiles': _PAAL_RT._compiles - before_compiles,  # noqa: SLF001
    }
