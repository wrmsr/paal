"""
Deep SIGPROF + HIR structural profiler for upstream pyperformance benchmarks.

Uses ``x/ipsampler.c`` (compiled on demand via ``cc -O2 -shared -fPIC``) for 2000 Hz ``ITIMER_PROF`` sampling of
settled benchmark runs, attributing samples across JIT entries (``opt`` / ``FL`` / ``UB`` / ``first``), direct-entry
stubs, ``llpy`` stubs, ``paal._rt``, CPython, TLS, and C extensions, and pairing hot JIT functions with HIR structural
diagnostics (frameless blockers, ``CallC(pure=False)`` targets, ``observed=True``, ``Generic``/``Leaf`` ops, surviving
allocations, and settled deopts).

    ./python x/pyperfprof.py profile --out-dir /tmp/profs richards btree
    ./python x/pyperfprof.py profile --out-dir /tmp/profs --jobs 8
    ./python x/pyperfprof.py analyze /tmp/profs --pyperf /tmp/pyperf.json
    ./python x/pyperfprof.py inspect scimark --filter SOR_execute --full-graph
"""
import argparse
import bisect
import collections
import concurrent.futures
import ctypes as ct
import gc
import glob
import hashlib
import importlib
import json
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import time
import types
import typing as ta


##
# Constants


_SKIP_BENCHMARKS: frozenset[str] = frozenset({
    'btree_gc_only',
    'gc_collect',
    'gc_traversal',
})

_CATEGORIES: tuple[str, ...] = (
    'JIT:opt',
    'JIT:FL',
    'JIT:UB',
    'JIT:first',
    'JIT:other',
    'entries',
    'llpy',
    'rt:deopt_vm',
    'rt:calls',
    'rt:frames',
    'rt:other',
    'py:ceval',
    'py:alloc_gc',
    'py:refcnt',
    'py:dict',
    'py:containers',
    'py:str_re',
    'py:attr_type',
    'py:call',
    'py:num',
    'py:gen_coro',
    'py:exc_lock',
    'py:other',
    'tls',
    'cext',
    'libc_libm',
    'unknown',
)


class _Sample(ct.Structure):
    _fields_ = [
        ('rip', ct.c_uint64),
        ('caller', ct.c_uint64),
    ]


##
# Shared helpers


def _repo_root() -> str:
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _sampler_source_path() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ipsampler.c')


def build_sampler(cc: str = 'cc') -> str:
    """Compile ``x/ipsampler.c`` into a content-hashed shared library in ``tempfile.gettempdir()``."""

    src = _sampler_source_path()
    with open(src, 'rb') as f:
        digest = hashlib.sha256(f.read()).hexdigest()[:12]

    ext = '.dylib' if sys.platform == 'darwin' else '.so'
    out = os.path.join(tempfile.gettempdir(), f'paal_ipsampler_{digest}{ext}')
    if os.path.isfile(out):
        return out

    tmp = f'{out}.{os.getpid()}.tmp'
    cmd = [cc, '-O2', '-shared', '-fPIC', '-o', tmp, src]
    if sys.platform != 'darwin':
        cmd.append('-lpthread')
    subprocess.run(cmd, check=True)
    os.replace(tmp, out)
    return out


def _ensure_repo_on_path() -> None:
    root = _repo_root()
    if root not in sys.path:
        sys.path.insert(0, root)


def _resolve_venv_python(venv: str | None) -> str:
    _ensure_repo_on_path()
    from paal.tools.bench import bench_pyperf  # noqa: PLC0415

    base = venv or bench_pyperf._DEFAULT_VENV  # noqa: SLF001
    if os.path.isfile(base):
        return base
    py = os.path.join(base, 'bin', 'python')
    if os.path.isfile(py):
        return py
    raise FileNotFoundError(
        f'pyperformance venv python not found at {py}; pass --venv or run x/pyperfbench.py --setup-venv',
    )


def _categorize_python_sym(sym: str) -> str:
    s = sym.lower()
    if any(k in s for k in ('_pyeval_', 'pyeval_', 'evalframe', 'pyeval')):
        return 'py:ceval'
    if any(k in s for k in (
        'mi_', 'mimalloc', 'pymem', 'pyobject_malloc', 'pyobject_free',
        'pyobject_gc', '_pyobject_gc', 'gc_', 'visit_decref', 'update_refs',
        '_pytype_alloc', 'type_alloc', 'allocnotrack', 'free_list', 'freelist',
    )):
        return 'py:alloc_gc'
    if any(k in s for k in ('dealloc', 'refcount', 'decref', 'incref', 'mergezero', 'qsbr')):
        return 'py:refcnt'
    if any(k in s for k in ('dict', 'lookdict', 'unicodekeys', 'ma_', 'dk_')):
        return 'py:dict'
    if any(k in s for k in ('list_', 'tuple_', 'set_', 'slice_', 'pylist', 'pytuple', 'pyset', 'deque')):
        return 'py:containers'
    if any(k in s for k in ('unicode', 'bytes_', 'bytearray', 'sre_', 'pattern_', 'match_', 'utf8', 'ascii', 'str_')):
        return 'py:str_re'
    if any(k in s for k in (
        'getattr', 'setattr', 'getattro', 'type_lookup', 'mro', 'descr', 'member_',
        'property', 'slot_', 'isinstance', 'issubclass', 'type_call', 'object_init',
    )):
        return 'py:attr_type'
    if any(k in s for k in ('vectorcall', 'call_', 'pyobject_call', 'cfunction', 'method_', 'function_', 'kw_')):
        return 'py:call'
    if any(k in s for k in ('long_', 'float_', 'pylong', 'pyfloat', 'number_', 'binary_op', 'compare', 'richcompare')):
        return 'py:num'
    if any(k in s for k in ('gen_', 'coro_', 'async_gen', 'future_', 'task_', 'asyncio')):
        return 'py:gen_coro'
    if any(k in s for k in ('err_', 'exception', 'traceback', 'mutex', 'criticalsection', 'parking', 'lock')):
        return 'py:exc_lock'
    return 'py:other'


##
# HIR structural analysis


def diagnose_frameless(graph: ta.Any, code: types.CodeType) -> list[str]:
    """Return human-readable reasons why ``graph`` was not eligible for a frameless entry."""

    from paal import _rt  # noqa: PLC0415
    from paal.bytecode.codeattrs import has_cellvars  # noqa: PLC0415
    from paal.hir.ir.graphs import Branch  # noqa: PLC0415
    from paal.hir.ir.graphs import Dispatch  # noqa: PLC0415
    from paal.hir.ir.graphs import ForIter  # noqa: PLC0415
    from paal.hir.ir.graphs import Jump  # noqa: PLC0415
    from paal.hir.ir.graphs import Leave  # noqa: PLC0415
    from paal.hir.ir.graphs import Raise  # noqa: PLC0415
    from paal.hir.ir.graphs import Return  # noqa: PLC0415
    from paal.hir.ir.ops import AllocInstance  # noqa: PLC0415
    from paal.hir.ir.ops import CallBound  # noqa: PLC0415
    from paal.hir.ir.ops import CallBuiltin  # noqa: PLC0415
    from paal.hir.ir.ops import CallC  # noqa: PLC0415
    from paal.hir.ir.ops import CallKnown  # noqa: PLC0415
    from paal.hir.ir.ops import Generic  # noqa: PLC0415
    from paal.hir.ir.ops import Leaf  # noqa: PLC0415
    from paal.hir.ir.ops import WeakrefNew  # noqa: PLC0415
    from paal.hir.ir.optraits import VIRTUAL_LOOP_ITER_SET  # noqa: PLC0415
    from paal.hir.lowering.framelessplan import _CO_GEN_FLAGS  # noqa: PLC0415
    from paal.hir.lowering.framelessplan import _CO_NEWLOCALS  # noqa: PLC0415
    from paal.hir.lowering.framelessplan import _CO_OPTIMIZED  # noqa: PLC0415
    from paal.hir.lowering.framelessplan import _CO_VARARGS  # noqa: PLC0415
    from paal.hir.lowering.framelessplan import _CO_VARKEYWORDS  # noqa: PLC0415
    from paal.hir.lowering.framelessplan import _NON_LEAF_ABORT_OPS  # noqa: PLC0415
    from paal.hir.lowering.framelessplan import DEFAULT_FRAMELESS_CONFIG  # noqa: PLC0415
    from paal.hir.lowering.framelessplan import can_frameless_coro  # noqa: PLC0415
    from paal.hir.lowering.framelessplan import frameless_active_plan  # noqa: PLC0415
    from paal.hir.lowering.framelessplan import frameless_reachable  # noqa: PLC0415
    from paal.hir.lowering.framelessplan import is_frameless_op_allowed  # noqa: PLC0415
    from paal.hir.lowering.framelessplan import op_never_leaves  # noqa: PLC0415

    cfg = DEFAULT_FRAMELESS_CONFIG
    if graph.observed:
        return ['observed']
    flags = code.co_flags
    if flags & _CO_GEN_FLAGS:
        if can_frameless_coro(graph, code, config=cfg) is not None:
            return []
        return ['generator_or_coro']
    if flags & _CO_VARARGS:
        return ['varargs']
    if flags & _CO_VARKEYWORDS:
        return ['varkwargs']
    if (flags & (_CO_OPTIMIZED | _CO_NEWLOCALS)) != (_CO_OPTIMIZED | _CO_NEWLOCALS):
        return ['not_optimized_or_newlocals']
    if has_cellvars(code):
        return ['has_cellvars']
    nparams = code.co_argcount + code.co_kwonlyargcount
    if not (0 <= nparams <= cfg.max_args):
        return [f'too_many_args({nparams})']
    if code.co_nlocals > cfg.max_locals:
        return [f'max_locals({code.co_nlocals})']
    root_term = graph.entry.term
    if isinstance(root_term, Dispatch) and (root_term.resumes or graph.entry.ops):
        return ['dispatch_resumes']
    raw_order = frameless_reachable(graph)
    if len(raw_order) > cfg.max_blocks:
        return [f'max_blocks({len(raw_order)})']

    blockers: collections.Counter[str] = collections.Counter()
    raw_rset = set(raw_order)
    self_code_addr = id(code)
    self_state_addr = _rt.code_state_addr(code)
    order, bailed_at = frameless_active_plan(graph, self_code_addr, self_state_addr)
    for blk in order:
        if blk.phis and any(p not in raw_rset for p in blk.preds):
            blockers['phi_unreachable_pred'] += 1
        term = blk.term
        bail_op = bailed_at.get(blk)
        if bail_op is None:
            if isinstance(term, Dispatch) and term.resumes:
                blockers['term:Dispatch(resumes)'] += 1
            elif isinstance(term, ForIter):
                if term.state.callee is not None:
                    blockers['term:ForIter(callee)'] += 1
                elif len(term.state.stack) < 2 or type(term.state.stack[-2].value) not in VIRTUAL_LOOP_ITER_SET:
                    blockers['term:ForIter(nonvirt)'] += 1
            elif not isinstance(term, (Jump, Branch, Return, Leave, Raise)):
                blockers[f'term:{type(term).__name__}'] += 1
        for op in blk.ops:
            if op is bail_op:
                break
            if not is_frameless_op_allowed(
                op,
                self_code_addr=self_code_addr,
                self_state_addr=self_state_addr,
                block=blk,
                despecialized=graph.despecialized,
            ):
                if isinstance(op, CallKnown):
                    if is_frameless_op_allowed(
                        op,
                        self_code_addr=0,
                        self_state_addr=0,
                        block=blk,
                        despecialized=graph.despecialized,
                    ):
                        blockers['CallKnown(callee_not_fl)'] += 1
                    else:
                        blockers[
                            f'CallKnown(exact={op.exact},gen={op.is_generator},kw={not op.self_known},'
                            f'await={op.await_coro},nargs={len(op.args)})'
                        ] += 1
                elif isinstance(op, CallBound):
                    if is_frameless_op_allowed(
                        op,
                        self_code_addr=0,
                        self_state_addr=0,
                        block=blk,
                        despecialized=graph.despecialized,
                    ):
                        blockers['CallBound(callee_not_fl)'] += 1
                    else:
                        blockers[f'CallBound(ctor={op.ctor},nargs={len(op.args)})'] += 1
                elif isinstance(op, Generic):
                    blockers[f'Generic:{op.instr.opinfo.name}'] += 1
                elif isinstance(op, Leaf):
                    blockers[f'Leaf:{op.instr.opinfo.name}'] += 1
                elif isinstance(op, CallC):
                    cnm = getattr(op.target, 'name', None) or op.ll_helper or 'callc'
                    blockers[f'CallC:{cnm}(pure={op.pure})'] += 1
                elif isinstance(op, CallBuiltin):
                    blockers[f'CallBuiltin:{op.kind}(sure={op.sure})'] += 1
                else:
                    blockers[type(op).__name__] += 1
            if op.state is not None and not op_never_leaves(op) and op.state.callee is not None:
                leaf_abort_only = (
                    not op.state.callee.done and
                    not isinstance(op, _NON_LEAF_ABORT_OPS)
                )
                throw_only = (
                    isinstance(op, (AllocInstance, WeakrefNew)) and
                    op.instr.handler is None and
                    all(cf.instr.handler is None for cf in op.state.callee.chain())
                )
                if not leaf_abort_only and not throw_only:
                    for cf in op.state.callee.chain():
                        if cf.ctor_inst is not None:
                            blockers['spliced_ctor_inst'] += 1
                            break
    return [f'{k}x{v}' if v > 1 else k for k, v in blockers.most_common(8)]


def analyze_graph_structure(
        code: types.CodeType,
        md: ta.Mapping[str, ta.Any],
        *,
        direct_entries: bool,
        strict_heap: bool,
) -> dict[str, ta.Any]:
    """Rebuild HIR for a compiled code object and summarize ops, blockers, and CallC targets."""

    from paal.hir.ir.ops import AllocInstance  # noqa: PLC0415
    from paal.hir.ir.ops import BuildDict  # noqa: PLC0415
    from paal.hir.ir.ops import BuildEmptyDict  # noqa: PLC0415
    from paal.hir.ir.ops import BuildList  # noqa: PLC0415
    from paal.hir.ir.ops import BuildTuple  # noqa: PLC0415
    from paal.hir.ir.ops import CallBuiltin  # noqa: PLC0415
    from paal.hir.ir.ops import CallC  # noqa: PLC0415
    from paal.hir.ir.ops import CallRecord  # noqa: PLC0415
    from paal.hir.ir.ops import Const  # noqa: PLC0415
    from paal.hir.ir.ops import Generic  # noqa: PLC0415
    from paal.hir.ir.ops import Leaf  # noqa: PLC0415
    from paal.hir.ir.ops import MaterializeLocal  # noqa: PLC0415
    from paal.hir.runtime.compiling import build_graph  # noqa: PLC0415
    from paal.hir.runtime.compiling import made_from  # noqa: PLC0415

    try:
        made = made_from(md)
        graph = build_graph(code, made, direct_entries=direct_entries, strict_heap=strict_heap)
    except Exception as exc:
        return {'error': f'{type(exc).__name__}: {exc}'}

    op_counts: collections.Counter[str] = collections.Counter()
    loop_op_counts: collections.Counter[str] = collections.Counter()
    generic_ops: collections.Counter[str] = collections.Counter()
    leaf_ops: collections.Counter[str] = collections.Counter()
    callc_ops: collections.Counter[str] = collections.Counter()
    callc_nonpure_ops: collections.Counter[str] = collections.Counter()
    builtin_ops: collections.Counter[str] = collections.Counter()
    alloc_ops: collections.Counter[str] = collections.Counter()
    n_blocks = 0
    n_loop_blocks = 0
    n_mat_locals = 0

    for blk in graph.reachable():
        n_blocks += 1
        in_loop = bool(blk.loop)
        if in_loop:
            n_loop_blocks += 1
        for op in blk.ops:
            nm = type(op).__name__
            op_counts[nm] += 1
            if in_loop:
                loop_op_counts[nm] += 1
            if isinstance(op, MaterializeLocal):
                n_mat_locals += 1
            elif isinstance(op, Generic):
                generic_ops[op.instr.opinfo.name] += 1
                if in_loop:
                    loop_op_counts[f'Generic:{op.instr.opinfo.name}'] += 1
            elif isinstance(op, Leaf):
                leaf_ops[op.instr.opinfo.name] += 1
                if in_loop:
                    loop_op_counts[f'Leaf:{op.instr.opinfo.name}'] += 1
            elif isinstance(op, CallC):
                callee = op.args[0].obj if op.args and isinstance(op.args[0], Const) else op.bound_descr
                if callee is not None:
                    cnm = f'{type(callee).__name__}:{callee!r}'
                else:
                    cnm = op.ll_helper or f'CTarget(flags={getattr(op.target, "flags", "?")})'
                callc_ops[str(cnm)] += 1
                if not op.pure:
                    callc_nonpure_ops[str(cnm)] += 1
            elif isinstance(op, CallBuiltin):
                builtin_ops[str(op.kind)] += 1
            elif isinstance(op, (AllocInstance, BuildList, BuildTuple, BuildDict, BuildEmptyDict, CallRecord)):
                alloc_ops[nm] += 1

    fl_blockers = [] if md.get('frameless_offset') is not None else diagnose_frameless(graph, code)

    return {
        'blocks': n_blocks,
        'loop_blocks': n_loop_blocks,
        'total_ops': sum(op_counts.values()),
        'materialize_locals': n_mat_locals,
        'top_ops': op_counts.most_common(15),
        'loop_top_ops': loop_op_counts.most_common(12),
        'generic_ops': dict(generic_ops.most_common(10)),
        'leaf_ops': dict(leaf_ops.most_common(10)),
        'callc_ops': dict(callc_ops.most_common(10)),
        'callc_nonpure_ops': dict(callc_nonpure_ops.most_common(10)),
        'builtin_ops': dict(builtin_ops.most_common(10)),
        'surviving_allocs': dict(alloc_ops),
        'fl_blockers': fl_blockers,
        'spliced_count': len(md.get('spliced_sites') or ()),
        'despecialized_count': len(md.get('despecialized') or ()),
        'big_ints_count': len(md.get('big_int_sites') or ()),
        'observed': bool(md.get('observed')),
    }


##
# In-process pyperf hook (activated inside child benchmark processes)


def _run_profile_inprocess(manager: ta.Any, cfg: dict[str, ta.Any]) -> ta.Any:
    import atexit  # noqa: PLC0415

    from paal import _rt  # noqa: PLC0415
    from paal import api  # noqa: PLC0415
    from paal.engines import get_engine  # noqa: PLC0415
    from paal.hir.lowering import entries as hir_entries  # noqa: PLC0415
    from paal.llpy import stubs as llpy_stubs  # noqa: PLC0415
    from paal.tools import footprint  # noqa: PLC0415
    from paal.tools.bench import bench_pyperf  # noqa: PLC0415

    engine: str = cfg['engine']
    threshold: int = cfg['threshold']
    compile_workers: int = cfg['compile_workers']
    settle_timeout_s: float = cfg['settle_timeout_s']
    sample_seconds: float = cfg['sample_seconds']
    period_us: int = cfg['period_us']
    sampler_so: str = cfg['sampler_so']
    out_path: str = cfg['out_path']
    memory_model: str = cfg['memory_model']
    direct_entries = engine in ('hir direct', 'hir hookless')
    hookless = engine == 'hir hookless'
    strict_heap = memory_model == 'strict'

    worker_mod = importlib.import_module('pyperf._worker')

    _rt.set_thread_disabled(True)
    try:
        if not cfg['state']['installed']:
            if engine != 'ceval':
                api.install(
                    engine='hir',
                    hookless=hookless,
                    direct_entries=direct_entries,
                    threshold=threshold,
                    compile_workers=compile_workers,
                    memory_model=memory_model,
                )
                _rt.set_thread_disabled(True)
                atexit.register(api.shutdown)
            cfg['state']['installed'] = True

        task_name = str(getattr(manager, '_task_name'))
        orig_task_func = getattr(manager, '_task_func')
        func_meta = getattr(manager, '_func_metadata')
        dummy_task = worker_mod.WorkerProcessTask(manager.runner, task_name, orig_task_func, func_meta)

        if engine != 'ceval':
            bench_pyperf._settle_task(
                task_name,
                orig_task_func,
                dummy_task,
                settle_timeout_s=settle_timeout_s,
                threshold=threshold,
                engine=engine,
            )
        else:
            _rt.set_thread_disabled(False)
            try:
                orig_task_func(dummy_task, 1)
            finally:
                _rt.set_thread_disabled(True)

        # Calibrate batch so each loop call takes ~15-40ms
        _rt.set_thread_disabled(False)
        try:
            t0 = time.perf_counter()
            orig_task_func(dummy_task, 1)
            one_s = max(time.perf_counter() - t0, 1e-9)
        finally:
            _rt.set_thread_disabled(True)

        batch = max(1, min(65536, int(0.025 / one_s))) if one_s < 0.025 else 1

        # Snapshot pre-sample deopts per code object
        code_objs: dict[int, tuple[types.CodeType, dict[str, ta.Any], dict[str, ta.Any]]] = {}
        deopts_before: dict[int, int] = {}
        if engine != 'ceval':
            for o in gc.get_objects():
                if type(o) is types.CodeType:
                    cid = id(o)
                    if cid not in code_objs:
                        md = api.get_compiled_metadata(o)
                        st = _rt.get_code_state(o) or {}
                        if md and st.get('entry'):
                            code_objs[cid] = (o, md, st)
                            deopts_before[cid] = int(st.get('deopts') or 0)

        lib = ct.CDLL(sampler_so)
        lib.sampler_start.argtypes = [ct.c_int]
        lib.sampler_stop.argtypes = []
        lib.sampler_count.restype = ct.c_uint64
        lib.sampler_total.restype = ct.c_uint64
        lib.sampler_data.restype = ct.POINTER(_Sample)

        iters = 0
        t_start = time.perf_counter()
        _rt.set_thread_disabled(False)
        lib.sampler_start(period_us)
        try:
            while True:
                orig_task_func(dummy_task, batch)
                iters += batch
                if time.perf_counter() - t_start >= sample_seconds:
                    break
        finally:
            lib.sampler_stop()
            _rt.set_thread_disabled(True)
        elapsed_s = time.perf_counter() - t_start

        n_samples = int(lib.sampler_count())
        n_total = int(lib.sampler_total())
        data_ptr = lib.sampler_data()
        raw_samples = [(int(data_ptr[i].rip), int(data_ptr[i].caller)) for i in range(n_samples)]

        deopts_delta: dict[int, int] = {}
        if engine != 'ceval':
            for o in gc.get_objects():
                if type(o) is types.CodeType:
                    cid = id(o)
                    md = api.get_compiled_metadata(o)
                    st = _rt.get_code_state(o) or {}
                    if md and st.get('entry'):
                        code_objs[cid] = (o, md, st)
                        d_now = int(st.get('deopts') or 0)
                        d_prev = deopts_before.get(cid, 0)
                        if d_now > d_prev:
                            deopts_delta[cid] = d_now - d_prev

        # Build sorted address intervals: (lo, hi, cat, sym, cid_or_0)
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

        if hir_entries._STUBS:
            st_obj = hir_entries._STUBS[0]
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

        for key, mem in list(llpy_stubs.STUBS._compiled_mems.items()):
            stub_nm = key.split(':', 1)[0]
            intervals.append((mem.addr, mem.addr + mem.size, 'llpy', f'llpy:{stub_nm}', 0))

        intervals.sort(key=lambda x: x[0])
        iv_starts = [x[0] for x in intervals]

        maps, file_starts = footprint._read_maps(os.getpid())
        elf_cache: dict[str, tuple[int, list[tuple[int, int, str]], list[int]] | None] = {}
        for _, _, _, path in maps:
            if path and path not in elf_cache:
                parsed = footprint._elf_functions(path)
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
                    return cat, sym, cid
            mpos = bisect.bisect_right(map_starts, ip) - 1
            if mpos >= 0:
                lo, hi, rname, path = maps[mpos]
                if lo <= ip < hi:
                    sym_name = '?'
                    if path and elf_cache.get(path) is not None:
                        fv, syms, sstarts = ta.cast(
                            tuple[int, list[tuple[int, int, str]], list[int]],
                            elf_cache[path],
                        )
                        base = file_starts.get(path, lo)
                        rel = ip - base + fv
                        spos = bisect.bisect_right(sstarts, rel) - 1
                        if spos >= 0:
                            sv, ssz, snm = syms[spos]
                            if ssz == 0 or rel < sv + ssz:
                                sym_name = snm
                    if rname == 'paal _rt':
                        if 'deopt_vm' in sym_name or 'eval_val' in sym_name:
                            return 'rt:deopt_vm', f'rt:{sym_name}', 0
                        if any(k in sym_name for k in ('call_', 'ctor', 'gen_resume', 'invoke_')):
                            return 'rt:calls', f'rt:{sym_name}', 0
                        if 'hir_' in sym_name or 'frame' in sym_name or 'eval' in sym_name:
                            return 'rt:frames', f'rt:{sym_name}', 0
                        return 'rt:other', f'rt:{sym_name}', 0
                    if rname == 'python':
                        return _categorize_python_sym(sym_name), f'py:{sym_name}', 0
                    if rname == 'libc':
                        return 'libc_libm', f'libc:{sym_name}', 0
                    if rname == 'generated code':
                        return 'JIT:other', 'JIT:unknown_gen', 0
                    if 'ld-linux' in path or '__tls_get_addr' in sym_name:
                        return 'tls', f'tls:{sym_name}', 0
                    base_lib = os.path.basename(path) if path else rname
                    if base_lib.startswith(('libm.', 'libm-')):
                        return 'libc_libm', f'libm:{sym_name}', 0
                    return 'cext', f'{base_lib}:{sym_name}', 0
            return 'unknown', f'0x{ip:x}', 0

        cat_counts: collections.Counter[str] = collections.Counter()
        sym_counts: collections.Counter[tuple[str, str]] = collections.Counter()
        jit_fn_counts: collections.Counter[int] = collections.Counter()
        jit_fn_cats: dict[int, collections.Counter[str]] = collections.defaultdict(collections.Counter)
        nonjit_callers: dict[str, collections.Counter[str]] = collections.defaultdict(collections.Counter)
        llpy_counts: collections.Counter[str] = collections.Counter()
        entry_counts: collections.Counter[str] = collections.Counter()
        rt_counts: collections.Counter[str] = collections.Counter()
        py_counts: collections.Counter[str] = collections.Counter()
        cext_counts: collections.Counter[str] = collections.Counter()

        for rip, caller in raw_samples:
            cat, sym, cid = resolve_ip(rip)
            cat_counts[cat] += 1
            sym_counts[(cat, sym)] += 1
            if cid:
                jit_fn_counts[cid] += 1
                jit_fn_cats[cid][cat] += 1
            elif cat == 'llpy':
                llpy_counts[sym] += 1
            elif cat == 'entries':
                entry_counts[sym] += 1
            elif cat.startswith('rt:'):
                rt_counts[sym] += 1
            elif cat.startswith('py:'):
                py_counts[sym] += 1
            elif cat == 'cext':
                cext_counts[sym] += 1

            if not cid and caller:
                ccat, csym, _ = resolve_ip(caller)
                if ccat.startswith(('JIT:', 'entries', 'llpy', 'rt:')):
                    nonjit_callers[sym][f'{ccat}:{csym}'] += 1

        eng = get_engine('hir') if engine != 'ceval' else None
        hot_funcs_detail: list[dict[str, ta.Any]] = []
        if eng is not None:
            top_cids = [cid for cid, _ in jit_fn_counts.most_common(15)]
            for cid, _ in sorted(deopts_delta.items(), key=lambda kv: -kv[1])[:5]:
                if cid not in top_cids:
                    top_cids.append(cid)
            for cid in top_cids:
                co, md, st = code_objs[cid]
                cnt = jit_fn_counts.get(cid, 0)
                struct_info: dict[str, ta.Any] = {}
                if md.get('kind') == 'hir':
                    struct_info = analyze_graph_structure(
                        co,
                        md,
                        direct_entries=direct_entries,
                        strict_heap=strict_heap,
                    )
                hot_funcs_detail.append({
                    'qualname': co.co_qualname,
                    'file': os.path.basename(co.co_filename),
                    'line': co.co_firstlineno,
                    'samples': cnt,
                    'pct': round(100.0 * cnt / max(n_samples, 1), 2),
                    'by_entry': dict(jit_fn_cats[cid]),
                    'kind': md.get('kind'),
                    'code_bytes': int(md.get('code_bytes') or 0),
                    'fl_code_bytes': int(md.get('fl_code_bytes') or 0),
                    'ub_code_bytes': int(md.get('ub_code_bytes') or 0),
                    'deopts_total': int(st.get('deopts') or 0),
                    'deopts_during_sample': deopts_delta.get(cid, 0),
                    'deopt_sites': dict(st.get('deopt_sites') or {}),
                    'typed': int(md.get('typed') or 0),
                    'generic': int(md.get('generic') or 0),
                    'leaves': int(md.get('leaves') or 0),
                    'structure': struct_info,
                })

        kinds: collections.Counter[str] = collections.Counter()
        total_code_kb = 0
        fl_count = 0
        ub_count = 0
        for _, md, _ in code_objs.values():
            kinds[str(md.get('kind'))] += 1
            total_code_kb += int(md.get('code_bytes') or 0)
            if md.get('frameless_offset') is not None:
                fl_count += 1
            if md.get('unboxed_offset') is not None:
                ub_count += 1
        total_code_kb //= 1024

        task_report = {
            'task_name': task_name,
            'engine': engine,
            'memory_model': memory_model,
            'iters': iters,
            'elapsed_s': round(elapsed_s, 4),
            'ns_per_call': round(elapsed_s / max(iters, 1) * 1e9, 1),
            'samples': n_samples,
            'samples_total': n_total,
            'deopts_during_sample': sum(deopts_delta.values()),
            'still_compiling': list(bench_pyperf._WORKER_STATE.get('still_compiling') or ()),
            'settled_s': bench_pyperf._WORKER_STATE.get('settled_s', {}).get(task_name, 0.0),
            'kinds': dict(kinds),
            'fl_count': fl_count,
            'ub_count': ub_count,
            'total_code_kb': total_code_kb,
            'hir_refused': dict(getattr(eng, 'refused', {})) if eng is not None else {},
            'hir_errors': len(getattr(eng, 'errors', ())) if eng is not None else 0,
            'categories': dict(cat_counts.most_common()),
            'top_symbols': [
                {
                    'cat': cat,
                    'sym': sym,
                    'samples': cnt,
                    'pct': round(100.0 * cnt / max(n_samples, 1), 2),
                    'top_callers': nonjit_callers[sym].most_common(3) if sym in nonjit_callers else [],
                }
                for (cat, sym), cnt in sym_counts.most_common(40)
            ],
            'top_llpy': llpy_counts.most_common(20),
            'top_entries': entry_counts.most_common(10),
            'top_rt': rt_counts.most_common(15),
            'top_py': py_counts.most_common(25),
            'top_cext': cext_counts.most_common(15),
            'hot_funcs': hot_funcs_detail,
        }

        cfg['state']['tasks'].append(task_report)
        tmp_out = out_path + '.tmp'
        with open(tmp_out, 'w', encoding='utf-8') as f:
            json.dump({'tasks': cfg['state']['tasks']}, f, indent=2)
        os.replace(tmp_out, out_path)

        pyperf_mod = importlib.import_module('pyperf')
        run = pyperf_mod.Run(
            [elapsed_s / max(iters, 1)],
            warmups=[(1, elapsed_s / max(iters, 1))],
            metadata={'name': task_name, 'loops': batch},
        )
        return pyperf_mod.Benchmark([run])
    finally:
        _rt.set_thread_disabled(False)


def _run_inspect_inprocess(manager: ta.Any, cfg: dict[str, ta.Any]) -> ta.Any:
    import atexit  # noqa: PLC0415

    from paal import _rt  # noqa: PLC0415
    from paal import api  # noqa: PLC0415
    from paal.hir.ir.ops import CallC  # noqa: PLC0415
    from paal.hir.ir.ops import Const  # noqa: PLC0415
    from paal.hir.ir.ops import Generic  # noqa: PLC0415
    from paal.hir.ir.ops import MaterializeLocal  # noqa: PLC0415
    from paal.hir.ir.printing import format_graph  # noqa: PLC0415
    from paal.hir.lowering.mirlowering import COMPACT_MAX_BLOCKS  # noqa: PLC0415
    from paal.hir.lowering.mirlowering import COMPACT_MAX_OPS  # noqa: PLC0415
    from paal.hir.runtime.compiling import build_graph  # noqa: PLC0415
    from paal.hir.runtime.compiling import made_from  # noqa: PLC0415
    from paal.tools.bench import bench_pyperf  # noqa: PLC0415

    engine: str = cfg['engine']
    threshold: int = cfg['threshold']
    compile_workers: int = cfg['compile_workers']
    settle_timeout_s: float = cfg['settle_timeout_s']
    memory_model: str = cfg['memory_model']
    fn_filter: str = cfg['filter']
    full_graph: bool = cfg['full_graph']
    top_n: int = cfg['top_n']
    direct_entries = engine in ('hir direct', 'hir hookless')
    hookless = engine == 'hir hookless'
    strict_heap = memory_model == 'strict'

    worker_mod = importlib.import_module('pyperf._worker')

    _rt.set_thread_disabled(True)
    try:
        if not cfg['state']['installed']:
            api.install(
                engine='hir',
                hookless=hookless,
                direct_entries=direct_entries,
                threshold=threshold,
                compile_workers=compile_workers,
                memory_model=memory_model,
            )
            _rt.set_thread_disabled(True)
            atexit.register(api.shutdown)
            cfg['state']['installed'] = True

        task_name = str(getattr(manager, '_task_name'))
        orig_task_func = getattr(manager, '_task_func')
        func_meta = getattr(manager, '_func_metadata')
        dummy_task = worker_mod.WorkerProcessTask(manager.runner, task_name, orig_task_func, func_meta)

        bench_pyperf._settle_task(
            task_name,
            orig_task_func,
            dummy_task,
            settle_timeout_s=settle_timeout_s,
            threshold=threshold,
            engine=engine,
        )

        # Run one extra pass after settle to record live native_calls / deopts
        _rt.set_thread_disabled(False)
        try:
            orig_task_func(dummy_task, 1)
        finally:
            _rt.set_thread_disabled(True)

        rows: list[tuple[int, types.CodeType, dict[str, ta.Any], dict[str, ta.Any]]] = []
        seen: set[int] = set()
        for o in gc.get_objects():
            if type(o) is types.CodeType and id(o) not in seen:
                seen.add(id(o))
                md = api.get_compiled_metadata(o)
                st = _rt.get_code_state(o) or {}
                if not md:
                    continue
                if fn_filter and fn_filter not in o.co_qualname:
                    continue
                score = int(st.get('native_calls') or 0) + int(st.get('counter') or 0)
                rows.append((score, o, md, st))

        rows.sort(key=lambda r: (-r[0], -int(r[2].get('code_bytes') or 0)))
        print(f'\n=== Inspect {task_name} ({engine}, mm={memory_model}, matched={len(rows)}) ===', flush=True)
        for _, co, md, st in rows[:top_n]:
            st_addr = _rt.code_state_addr(co)
            fl_st = _rt.state_frameless_status(st_addr) if st_addr else None
            c_bytes = int(md.get('code_bytes') or 0)
            fl_bytes = int(md.get('fl_code_bytes') or 0)
            deopts = int(st.get('deopts') or 0)
            if md.get('kind') != 'hir':
                print(
                    f'  {co.co_qualname}@{os.path.basename(co.co_filename)}:{co.co_firstlineno}'
                    f' kind={md.get("kind")} code={c_bytes}B deopts={deopts}',
                    flush=True,
                )
                continue
            graph = build_graph(co, made_from(md), direct_entries=direct_entries, strict_heap=strict_heap)
            order = graph.reachable()
            total_ops = sum(len(b.ops) for b in order)
            op_counts = collections.Counter(type(op).__name__ for b in order for op in b.ops)
            loop_ops = collections.Counter(type(op).__name__ for b in order if b.loop for op in b.ops)
            is_compact = len(order) <= COMPACT_MAX_BLOCKS and total_ops <= COMPACT_MAX_OPS
            fl_blockers = [] if md.get('frameless_offset') is not None else diagnose_frameless(graph, co)
            print(
                f'  {co.co_qualname}@{os.path.basename(co.co_filename)}:{co.co_firstlineno}'
                f' code={c_bytes}B fl={fl_bytes}B(st={fl_st}) blks={len(order)} ops={total_ops}'
                f' compact={is_compact} obs={bool(md.get("observed"))} deopts={deopts}'
                f' calls={st.get("native_calls", 0)}',
                flush=True,
            )
            print(f'    top_ops:  {op_counts.most_common(12)}', flush=True)
            if loop_ops:
                print(f'    loop_ops: {loop_ops.most_common(12)}', flush=True)
            if fl_blockers:
                print(f'    fl_blockers: {fl_blockers}', flush=True)
            mats = [
                (op.index, co.co_varnames[op.index] if op.index < len(co.co_varnames) else '?', bool(b.loop))
                for b in order for op in b.ops if isinstance(op, MaterializeLocal)
            ]
            if mats:
                print(f'    MaterializeLocal ({len(mats)}): {mats[:12]}', flush=True)
            gens = [
                (op.instr.opinfo.name, op.instr.offset)
                for b in order for op in b.ops if isinstance(op, Generic)
            ]
            if gens:
                print(f'    Generic ({len(gens)}): {gens[:12]}', flush=True)
            nonpure_c = [
                str(op.args[0].obj if op.args and isinstance(op.args[0], Const) else (op.bound_descr or op.ll_helper))
                for b in order for op in b.ops if isinstance(op, CallC) and not op.pure
            ]
            if nonpure_c:
                print(f'    CallC(pure=False) ({len(nonpure_c)}): {nonpure_c[:8]}', flush=True)
            if st.get('deopt_sites'):
                print(f'    deopt_sites: {dict(st["deopt_sites"])}', flush=True)
            if full_graph:
                print(format_graph(graph), flush=True)

        pyperf_mod = importlib.import_module('pyperf')
        run = pyperf_mod.Run([1e-6], warmups=[(1, 1e-6)], metadata={'name': task_name, 'loops': 1})
        return pyperf_mod.Benchmark([run])
    finally:
        _rt.set_thread_disabled(False)


def activate_site_hook() -> None:
    """Called from a temporary ``sitecustomize.py`` inside child pyperformance worker processes."""

    mode = os.environ.pop('PAAL_PROF_MODE', '')
    if not mode:
        return

    inproc_mod = importlib.import_module('pyperf._inprocess_manager')
    inproc_cls = inproc_mod.InProcessManager

    if mode == 'profile':
        cfg: dict[str, ta.Any] = {
            'out_path': os.environ.pop('PAAL_PROF_OUT'),
            'engine': os.environ.pop('PAAL_PROF_ENGINE', 'hir direct'),
            'memory_model': os.environ.pop('PAAL_PROF_MEMORY_MODEL', 'strict'),
            'threshold': int(os.environ.pop('PAAL_PROF_THRESHOLD', '2')),
            'compile_workers': int(os.environ.pop('PAAL_PROF_WORKERS', '3')),
            'settle_timeout_s': float(os.environ.pop('PAAL_PROF_SETTLE_TIMEOUT', '90.0')),
            'sample_seconds': float(os.environ.pop('PAAL_PROF_SECONDS', '2.5')),
            'period_us': int(os.environ.pop('PAAL_PROF_PERIOD_US', '500')),
            'sampler_so': os.environ.pop('PAAL_PROF_SAMPLER'),
            'state': {'installed': False, 'tasks': []},
        }

        def patched_prof(self: ta.Any) -> ta.Any:
            return _run_profile_inprocess(self, cfg)

        inproc_cls.create_bench = patched_prof
    elif mode == 'inspect':
        cfg = {
            'engine': os.environ.pop('PAAL_PROF_ENGINE', 'hir direct'),
            'memory_model': os.environ.pop('PAAL_PROF_MEMORY_MODEL', 'strict'),
            'threshold': int(os.environ.pop('PAAL_PROF_THRESHOLD', '2')),
            'compile_workers': int(os.environ.pop('PAAL_PROF_WORKERS', '3')),
            'settle_timeout_s': float(os.environ.pop('PAAL_PROF_SETTLE_TIMEOUT', '60.0')),
            'filter': os.environ.pop('PAAL_PROF_FILTER', ''),
            'full_graph': os.environ.pop('PAAL_PROF_FULL_GRAPH', '') == '1',
            'top_n': int(os.environ.pop('PAAL_PROF_TOP_N', '10')),
            'state': {'installed': False},
        }

        def patched_inspect(self: ta.Any) -> ta.Any:
            return _run_inspect_inprocess(self, cfg)

        inproc_cls.create_bench = patched_inspect


##
# Subcommand: profile


def _write_temp_sitecustomize(site_dir: str) -> None:
    root = _repo_root()
    body = (
        'import sys\n'
        f'if {root!r} not in sys.path:\n'
        f'    sys.path.insert(0, {root!r})\n'
        'from x import pyperfprof\n'
        'pyperfprof.activate_site_hook()\n'
    )
    with open(os.path.join(site_dir, 'sitecustomize.py'), 'w', encoding='utf-8') as f:
        f.write(body)


def _run_one_profile(
        entry: ta.Any,
        *,
        venv_py: str,
        site_dir: str,
        sampler_so: str,
        engine: str,
        out_dir: str,
        seconds: float,
        period_us: int,
        settle_timeout: float,
        timeout: float,
        workers: int,
        memory_model: str,
        cpus: ta.Sequence[int],
) -> tuple[str, str, float, str]:
    out_json = os.path.join(out_dir, f'{entry.name}.json')
    env = dict(os.environ)
    env['PYTHONPATH'] = os.pathsep.join([site_dir, _repo_root()])
    env['PYTHONHASHSEED'] = '0'
    env['PAAL_PROF_MODE'] = 'profile'
    env['PAAL_PROF_OUT'] = out_json
    env['PAAL_PROF_ENGINE'] = engine
    env['PAAL_PROF_MEMORY_MODEL'] = memory_model
    env['PAAL_PROF_THRESHOLD'] = '2'
    env['PAAL_PROF_WORKERS'] = str(workers)
    env['PAAL_PROF_SETTLE_TIMEOUT'] = str(settle_timeout)
    env['PAAL_PROF_SECONDS'] = str(seconds)
    env['PAAL_PROF_PERIOD_US'] = str(period_us)
    env['PAAL_PROF_SAMPLER'] = sampler_so

    with tempfile.TemporaryDirectory(prefix=f'paal_prof_{entry.name}_') as tmp:
        pyperf_out = os.path.join(tmp, 'pyperf.json')
        cmd = [
            venv_py,
            entry.runscript,
            *entry.extra_opts,
            '--in-process',
            '--quiet',
            '--processes', '1',
            '--values', '1',
            '--warmups', '0',
            '--output', pyperf_out,
        ]
        if cpus and (ts := shutil.which('taskset')):
            cmd = [ts, '-c', ','.join(str(c) for c in cpus), *cmd]
        t0 = time.monotonic()
        try:
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout, check=False)
        except subprocess.TimeoutExpired:
            return entry.name, 'timeout', time.monotonic() - t0, f'timeout after {timeout}s'
        dt = time.monotonic() - t0
        if os.path.isfile(out_json):
            return entry.name, 'ok', dt, ''
        tail = (proc.stderr or proc.stdout or '').strip().splitlines()[-4:]
        return entry.name, 'fail', dt, f'rc={proc.returncode}: ' + ' | '.join(tail)


def _cmd_profile(args: argparse.Namespace) -> None:
    _ensure_repo_on_path()
    from paal.tools.bench import bench_pyperf  # noqa: PLC0415

    venv_py = _resolve_venv_python(args.venv)
    sampler_so = build_sampler(cc=args.cc)
    os.makedirs(args.out_dir, exist_ok=True)

    entries = bench_pyperf.load_manifest()
    if args.benchmarks:
        entries = bench_pyperf.filter_benchmarks(entries, names=args.benchmarks)
    else:
        entries = [
            e for e in entries
            if not e.is_command and e.name not in _SKIP_BENCHMARKS and 'startup' not in e.tags
        ]

    units = bench_pyperf._group_work_units(entries)
    cpu_slots = bench_pyperf._build_cpu_slots(min(args.jobs, max(len(units), 1)))
    slot_q: queue.SimpleQueue[ta.Sequence[int]] = queue.SimpleQueue()
    for slot in cpu_slots:
        slot_q.put(slot)

    print(
        f'Profiling {len(entries)} benchmarks ({args.engine}, mm={args.memory_model}, '
        f'jobs={len(cpu_slots)}, sampler={os.path.basename(sampler_so)})...',
        flush=True,
    )

    with tempfile.TemporaryDirectory(prefix='paal_prof_site_') as site_dir:
        _write_temp_sitecustomize(site_dir)
        done = 0
        fails: list[tuple[str, str, str]] = []

        def worker(unit: ta.Sequence[ta.Any]) -> list[tuple[str, str, float, str]]:
            cpus = slot_q.get()
            res: list[tuple[str, str, float, str]] = []
            try:
                for entry in unit:
                    res.append(_run_one_profile(
                        entry,
                        venv_py=venv_py,
                        site_dir=site_dir,
                        sampler_so=sampler_so,
                        engine=args.engine,
                        out_dir=args.out_dir,
                        seconds=args.seconds,
                        period_us=args.period_us,
                        settle_timeout=args.settle_timeout,
                        timeout=args.timeout,
                        workers=args.compile_workers,
                        memory_model=args.memory_model,
                        cpus=cpus,
                    ))
            finally:
                slot_q.put(cpus)
            return res

        with concurrent.futures.ThreadPoolExecutor(max_workers=len(cpu_slots)) as pool:
            futs = [pool.submit(worker, u) for u in units]
            for fut in concurrent.futures.as_completed(futs):
                for name, status, dt, err in fut.result():
                    done += 1
                    if status != 'ok':
                        fails.append((name, status, err))
                    print(f'[{done}/{len(entries)}] {name}: {status} ({dt:.1f}s) {err[:120]}', flush=True)

    print(f'Finished: {len(entries) - len(fails)}/{len(entries)} ok -> {args.out_dir}', flush=True)
    for name, status, err in fails:
        print(f'  FAIL {name} ({status}): {err}', flush=True)


##
# Subcommand: analyze


def _load_pyperf_ratios(pyperf_json: str, prev_json: str | None = None) -> dict[str, dict[str, ta.Any]]:
    with open(pyperf_json, encoding='utf-8') as f:
        doc = json.load(f)
    prev = None
    if prev_json and os.path.isfile(prev_json):
        with open(prev_json, encoding='utf-8') as f:
            prev = json.load(f)

    ratios: dict[str, dict[str, ta.Any]] = {}
    for mname, cmap in doc['runs'].items():
        ce = cmap.get('ceval', {})
        hd = cmap.get('hir direct', {})
        hh = cmap.get('hir hookless', {})
        ce_sub = {s['name']: s for s in ce.get('sub_results', [])}
        hd_sub = {s['name']: s for s in hd.get('sub_results', [])}
        hh_sub = {s['name']: s for s in hh.get('sub_results', [])}
        for sname, sc in ce_sub.items():
            b = sc['mean']
            r_hd = hd_sub[sname]['mean'] / b if sname in hd_sub and b > 0 else None
            r_hh = hh_sub[sname]['mean'] / b if sname in hh_sub and b > 0 else None
            ratios[sname] = {
                'manifest': mname,
                'tags': sc.get('tags', []),
                'ceval_ms': b * 1000.0,
                'direct_ms': hd_sub[sname]['mean'] * 1000.0 if sname in hd_sub else None,
                'hookless_ms': hh_sub[sname]['mean'] * 1000.0 if sname in hh_sub else None,
                'direct_ratio': r_hd,
                'hookless_ratio': r_hh,
            }

    if prev:
        for cmap in prev['runs'].values():
            ce_sub = {s['name']: s for s in cmap.get('ceval', {}).get('sub_results', [])}
            for ext in ('hir direct', 'cinderx', 'pypy', 'graalpy'):
                ex_sub = {s['name']: s for s in cmap.get(ext, {}).get('sub_results', [])}
                for sname, sc in ce_sub.items():
                    if sname in ratios and sname in ex_sub and sc['mean'] > 0:
                        ratios[sname][f'prev_{ext}_ratio'] = ex_sub[sname]['mean'] / sc['mean']
    return ratios


def _cmd_analyze(args: argparse.Namespace) -> None:
    ratios = (
        _load_pyperf_ratios(args.pyperf, args.prev)
        if args.pyperf and os.path.isfile(args.pyperf)
        else {}
    )

    tasks: list[dict[str, ta.Any]] = []
    for path in sorted(glob.glob(os.path.join(args.prof_dir, '*.json'))):
        with open(path, encoding='utf-8') as f:
            doc = json.load(f)
        tasks.extend(doc.get('tasks', []))

    if not tasks:
        print(f'No profile JSON tasks found in {args.prof_dir}')
        return

    print(f'Loaded {len(tasks)} profiled sub-benchmarks from {args.prof_dir}\n')

    cat_sum: collections.Counter[str] = collections.Counter()
    slow_cat_sum: collections.Counter[str] = collections.Counter()
    n_slow = 0
    sym_pts: collections.Counter[tuple[str, str]] = collections.Counter()
    llpy_pts: collections.Counter[str] = collections.Counter()
    entry_pts: collections.Counter[str] = collections.Counter()
    rt_pts: collections.Counter[str] = collections.Counter()
    py_pts: collections.Counter[str] = collections.Counter()
    cext_pts: collections.Counter[str] = collections.Counter()

    fl_blocker_pts: collections.Counter[str] = collections.Counter()
    fl_blocker_fns: collections.Counter[str] = collections.Counter()
    generic_op_pts: collections.Counter[str] = collections.Counter()
    leaf_op_pts: collections.Counter[str] = collections.Counter()
    callc_op_pts: collections.Counter[str] = collections.Counter()
    callc_nonpure_pts: collections.Counter[str] = collections.Counter()
    builtin_op_pts: collections.Counter[str] = collections.Counter()
    alloc_op_pts: collections.Counter[str] = collections.Counter()
    observed_rows: list[tuple[float, str, str, int, int]] = []
    refused_tot: collections.Counter[str] = collections.Counter()
    deopt_tasks: list[tuple[int, str, float | None]] = []

    for task in tasks:
        n = max(int(task['samples']), 1)
        tn = task['task_name']
        r_info = ratios.get(tn, {})
        r_hd = r_info.get('direct_ratio')
        is_slow = r_hd is not None and r_hd >= args.slow_threshold
        if is_slow:
            n_slow += 1

        for c, v in task['categories'].items():
            pct = 100.0 * v / n
            cat_sum[c] += pct
            if is_slow:
                slow_cat_sum[c] += pct

        for item in task['top_symbols']:
            sym_pts[(item['cat'], item['sym'])] += item['pct']
        for sym, v in task['top_llpy']:
            llpy_pts[sym] += 100.0 * v / n
        for sym, v in task['top_entries']:
            entry_pts[sym] += 100.0 * v / n
        for sym, v in task['top_rt']:
            rt_pts[sym] += 100.0 * v / n
        for sym, v in task['top_py']:
            py_pts[sym] += 100.0 * v / n
        for sym, v in task['top_cext']:
            cext_pts[sym] += 100.0 * v / n
        for k, v in (task.get('hir_refused') or {}).items():
            refused_tot[k] += v
        if task.get('deopts_during_sample', 0) > 0:
            deopt_tasks.append((int(task['deopts_during_sample']), tn, r_hd))

        for hf in task.get('hot_funcs', []):
            w = float(hf['pct'])
            st = hf.get('structure') or {}
            if not st or 'error' in st:
                continue
            if st.get('observed'):
                observed_rows.append((
                    w,
                    tn,
                    hf['qualname'],
                    int(hf.get('deopts_total', 0)),
                    int(hf.get('code_bytes', 0)),
                ))
            for bl in st.get('fl_blockers', []):
                bname = bl.split('x')[0] if 'x' in bl and bl.split('x')[-1].isdigit() else bl
                fl_blocker_pts[bname] += w
                fl_blocker_fns[bname] += 1
            for op in (st.get('generic_ops') or {}):
                generic_op_pts[op] += w
            for op in (st.get('leaf_ops') or {}):
                leaf_op_pts[op] += w
            for op in (st.get('callc_ops') or {}):
                callc_op_pts[op] += w
            for op in (st.get('callc_nonpure_ops') or {}):
                callc_nonpure_pts[op] += w
            for op in (st.get('builtin_ops') or {}):
                builtin_op_pts[op] += w
            for op in (st.get('surviving_allocs') or {}):
                alloc_op_pts[op] += w

    nt = max(len(tasks), 1)
    print('=== 1. MEAN CPU% BY CATEGORY ===')
    hdr_all = f'All ({len(tasks)})'
    hdr_slow = f'Slow>={args.slow_threshold:.2f}x ({n_slow})'
    print(f'{"Category":<18} {hdr_all:>12} {hdr_slow:>20}')
    for c in _CATEGORIES:
        a = cat_sum[c] / nt
        s = slow_cat_sum[c] / max(n_slow, 1)
        if a >= 0.05 or s >= 0.05:
            print(f'{c:<18} {a:11.2f}% {s:19.2f}%')

    print('\n=== 2. TOP GLOBAL SYMBOLS (sum of CPU% points across suite) ===')
    for (cat, sym), pts in sym_pts.most_common(30):
        print(f'  {pts:7.1f} pts ({pts / nt:5.2f}% avg)  [{cat:<13}] {sym}')

    print('\n=== 3. TOP LLPY STUBS ===')
    for sym, pts in llpy_pts.most_common(20):
        print(f'  {pts:7.1f} pts ({pts / nt:5.2f}% avg)  {sym}')

    print('\n=== 4. TOP ENTRY STUBS & _RT SYMBOLS ===')
    for sym, pts in entry_pts.most_common(10):
        print(f'  {pts:7.1f} pts ({pts / nt:5.2f}% avg)  {sym}')
    for sym, pts in rt_pts.most_common(15):
        print(f'  {pts:7.1f} pts ({pts / nt:5.2f}% avg)  {sym}')

    print('\n=== 5. TOP LIBPYTHON & CEXT SYMBOLS ===')
    for sym, pts in py_pts.most_common(25):
        print(f'  {pts:7.1f} pts ({pts / nt:5.2f}% avg)  {sym}')
    if cext_pts:
        print('  -- C extensions --')
        for sym, pts in cext_pts.most_common(12):
            print(f'  {pts:7.1f} pts ({pts / nt:5.2f}% avg)  {sym}')

    print('\n=== 6. TOP FRAMELESS BLOCKERS (weighted by hot-fn JIT CPU%) ===')
    for b, pts in fl_blocker_pts.most_common(20):
        print(f'  {pts:7.1f} jit-pts ({fl_blocker_fns[b]:3d} hot fns)  {b}')

    if callc_nonpure_pts:
        print('\n=== 7. TOP CallC(pure=False) TARGETS ===')
        for nm, pts in callc_nonpure_pts.most_common(15):
            print(f'  {pts:7.1f} jit-pts  {nm}')

    if observed_rows:
        observed_rows.sort(reverse=True)
        tot_obs = sum(r[0] for r in observed_rows)
        print(f'\n=== 8. TOP observed=True HOT JIT FUNCTIONS ({len(observed_rows)} fns, {tot_obs:.1f} jit-pts) ===')
        for w, tn, qn, deo, cb in observed_rows[:15]:
            print(f'  {w:5.1f}%  {tn:<24}  {qn:<40} deopts={deo:<5} {cb}B')

    print('\n=== 9. TOP GENERIC / LEAF / BUILTIN / SURVIVING ALLOC OPS ===')
    print('  Generic:', ', '.join(f'{k}={v:.0f}' for k, v in generic_op_pts.most_common(15)))
    print('  Leaf:   ', ', '.join(f'{k}={v:.0f}' for k, v in leaf_op_pts.most_common(15)))
    print('  Builtin:', ', '.join(f'{k}={v:.0f}' for k, v in builtin_op_pts.most_common(15)))
    print('  Allocs: ', ', '.join(f'{k}={v:.0f}' for k, v in alloc_op_pts.most_common(10)))

    print('\n=== 10. HIR REFUSALS & SETTLED DEOPTS ===')
    print('  Refused:', dict(refused_tot.most_common(12)))
    if deopt_tasks:
        print('  Settled deopts during sample:')
        for d, tn, r in sorted(deopt_tasks, reverse=True)[:15]:
            rstr = f'{r:.2f}x' if r is not None else '-'
            print(f'    {tn:<30} deopts={d:<8} hir/ce={rstr}')

    print('\n=== 11. PER-BENCHMARK SUMMARY ===')
    rows: list[tuple[ta.Any, ...]] = []
    for task in tasks:
        tn = task['task_name']
        r_info = ratios.get(tn, {})
        r_hd = r_info.get('direct_ratio')
        r_hh = r_info.get('hookless_ratio')
        r_pp = r_info.get('prev_pypy_ratio')
        n = max(int(task['samples']), 1)
        c = task['categories']
        jit_pct = 100.0 * (c.get('JIT:opt', 0) + c.get('JIT:FL', 0) + c.get('JIT:UB', 0) + c.get('JIT:first', 0)) / n
        fl_pct = 100.0 * (c.get('JIT:FL', 0) + c.get('JIT:UB', 0)) / n
        llpy_pct = 100.0 * c.get('llpy', 0) / n
        ent_pct = 100.0 * c.get('entries', 0) / n
        rt_pct = 100.0 * sum(c.get(k, 0) for k in ('rt:deopt_vm', 'rt:calls', 'rt:frames', 'rt:other')) / n
        ceval_pct = 100.0 * c.get('py:ceval', 0) / n
        alloc_rc = 100.0 * (c.get('py:alloc_gc', 0) + c.get('py:refcnt', 0)) / n
        py_rest = 100.0 * sum(
            c.get(k, 0)
            for k in (
                'py:dict', 'py:containers', 'py:str_re', 'py:attr_type',
                'py:call', 'py:num', 'py:gen_coro', 'py:exc_lock', 'py:other',
            )
        ) / n
        cext_pct = 100.0 * (c.get('cext', 0) + c.get('libc_libm', 0)) / n
        tls_pct = 100.0 * c.get('tls', 0) / n
        top_nonjit = next(
            (f"{x['sym']}({x['pct']:.0f}%)" for x in task['top_symbols'] if not x['cat'].startswith('JIT:')),
            '-',
        )
        rows.append((
            r_hd if r_hd is not None else -1.0,
            tn, r_hd, r_hh, r_pp,
            jit_pct, fl_pct, llpy_pct, ent_pct, rt_pct, ceval_pct, alloc_rc, py_rest, cext_pct, tls_pct,
            int(task['deopts_during_sample']), top_nonjit,
        ))

    rows.sort(reverse=True)
    print(
        f'{"bench":<28} {"dir":>5} {"hkls":>5} {"pypy":>5} | '
        f'{"JIT":>4} {"FL":>4} {"llpy":>4} {"ent":>4} {"rt":>4} {"cev":>4} '
        f'{"al/r":>4} {"pyop":>4} {"cext":>4} {"tls":>3} {"deo":>5}  top_nonjit',
    )
    for (
        _, tn, r_hd, r_hh, r_pp,
        jit_p, fl_p, ll_p, en_p, rt_p, cv_p, al_p, py_p, cx_p, tl_p, deo, tnj,
    ) in rows:
        fmt_r = lambda v: f'{v:4.2f}' if v is not None else '   -'
        print(
            f'{tn:<28} {fmt_r(r_hd):>5} {fmt_r(r_hh):>5} {fmt_r(r_pp):>5} | '
            f'{jit_p:4.0f} {fl_p:4.0f} {ll_p:4.0f} {en_p:4.0f} {rt_p:4.0f} {cv_p:4.0f} '
            f'{al_p:4.0f} {py_p:4.0f} {cx_p:4.0f} {tl_p:3.0f} {deo:5d}  {tnj}',
        )


##
# Subcommand: inspect


def _cmd_inspect(args: argparse.Namespace) -> None:
    _ensure_repo_on_path()
    from paal.tools.bench import bench_pyperf  # noqa: PLC0415

    venv_py = _resolve_venv_python(args.venv)
    entries = bench_pyperf.filter_benchmarks(bench_pyperf.load_manifest(), names=[args.benchmark])
    if not entries:
        raise SystemExit(f'Unknown benchmark: {args.benchmark}')
    entry = entries[0]

    with tempfile.TemporaryDirectory(prefix=f'paal_inspect_{entry.name}_') as tmp:
        _write_temp_sitecustomize(tmp)
        pyperf_out = os.path.join(tmp, 'pyperf.json')
        env = dict(os.environ)
        env['PYTHONPATH'] = os.pathsep.join([tmp, _repo_root()])
        env['PYTHONHASHSEED'] = '0'
        env['PAAL_PROF_MODE'] = 'inspect'
        env['PAAL_PROF_ENGINE'] = args.engine
        env['PAAL_PROF_MEMORY_MODEL'] = args.memory_model
        env['PAAL_PROF_THRESHOLD'] = '2'
        env['PAAL_PROF_WORKERS'] = str(args.compile_workers)
        env['PAAL_PROF_SETTLE_TIMEOUT'] = str(args.settle_timeout)
        env['PAAL_PROF_FILTER'] = args.filter
        env['PAAL_PROF_FULL_GRAPH'] = '1' if args.full_graph else '0'
        env['PAAL_PROF_TOP_N'] = str(args.top)

        cmd = [
            venv_py,
            entry.runscript,
            *entry.extra_opts,
            '--in-process',
            '--quiet',
            '--processes', '1',
            '--values', '1',
            '--warmups', '0',
            '--output', pyperf_out,
        ]
        subprocess.run(cmd, env=env, check=True)


##
# CLI


def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description='SIGPROF + HIR structural profiler for pyperformance.')
    sub = p.add_subparsers(dest='cmd', required=True)

    sp = sub.add_parser('profile', help='Run parallel SIGPROF + HIR profiling across pyperformance benchmarks.')
    sp.add_argument('benchmarks', nargs='*', help='Benchmark names (default: all non-gc, non-startup).')
    sp.add_argument('--venv', default=None, help='Path to pyperformance venv (or its python binary).')
    sp.add_argument('--engine', default='hir direct', choices=('ceval', 'hir direct', 'hir hookless', 'hir'))
    sp.add_argument('--memory-model', default='strict', choices=('strict', 'relaxed'))
    sp.add_argument('--out-dir', required=True, help='Output directory for per-benchmark JSON profiles.')
    sp.add_argument('--seconds', type=float, default=2.5, help='Sampling duration per sub-benchmark.')
    sp.add_argument('--period-us', type=int, default=500, help='ITIMER_PROF sampling period in microseconds.')
    sp.add_argument('--settle-timeout', type=float, default=90.0, help='Compile settle timeout in seconds.')
    sp.add_argument('--timeout', type=float, default=240.0, help='Per-benchmark subprocess timeout in seconds.')
    sp.add_argument('--jobs', type=int, default=8, help='Parallel benchmark workers.')
    sp.add_argument('--compile-workers', type=int, default=3, help='HIR compile threads per worker.')
    sp.add_argument('--cc', default='cc', help='C compiler for x/ipsampler.c.')

    sa = sub.add_parser('analyze', help='Aggregate JSON profiles into a suite-wide report.')
    sa.add_argument('prof_dir', help='Directory containing profile JSON files.')
    sa.add_argument('--pyperf', default=None, help='Optional bench_pyperf.py results JSON for speedup ratios.')
    sa.add_argument('--prev', default=None, help='Optional reference bench_pyperf.py JSON (e.g. pypy ratios).')
    sa.add_argument('--slow-threshold', type=float, default=0.45, help='Ratio cutoff for the "slow" bucket.')

    si = sub.add_parser('inspect', help='Settle one benchmark and inspect its live HIR functions.')
    si.add_argument('benchmark', help='Manifest benchmark name (e.g. scimark, richards, btree).')
    si.add_argument('--venv', default=None, help='Path to pyperformance venv (or its python binary).')
    si.add_argument('--engine', default='hir direct', choices=('hir direct', 'hir hookless', 'hir'))
    si.add_argument('--memory-model', default='strict', choices=('strict', 'relaxed'))
    si.add_argument('--filter', default='', help='Substring filter on co_qualname.')
    si.add_argument('--full-graph', action='store_true', help='Print full formatted HIR graph for matched functions.')
    si.add_argument('--top', type=int, default=10, help='Max matched functions to print.')
    si.add_argument('--settle-timeout', type=float, default=60.0)
    si.add_argument('--compile-workers', type=int, default=3)

    return p


def _main() -> None:
    args = _build_parser().parse_args()
    if args.cmd == 'profile':
        _cmd_profile(args)
    elif args.cmd == 'analyze':
        _cmd_analyze(args)
    elif args.cmd == 'inspect':
        _cmd_inspect(args)


if __name__ == '__main__':
    _main()
