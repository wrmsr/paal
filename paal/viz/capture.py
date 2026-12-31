"""
Multi-stage JIT pipeline snapshotter: lifts and lowers a Python function or live compiled code object into a
JSON-serializable `FunctionView` containing Python source, bytecode, HIR, QBE IL, native ASM (plus optional frameless
QBE IL / ASM), guard inventory, basic-block metadata, and live runtime deopt counters.
"""
import builtins as _builtins_mod
import dis
import inspect
import os
import re
import types
import typing as ta

from .. import _rt
from ..bytecode.naming import bytecode_notes
from ..bytecode.naming import sym_name
from ..cpy.pipeline import legalize
from ..hir.ir.graphs import Graph
from ..hir.ir.ops import Generic
from ..hir.ir.printing import format_graph
from ..hir.lowering.entries import stubs
from ..hir.lowering.entrymeta import CALL_BOUND
from ..hir.lowering.entrymeta import CALL_FOUND
from ..hir.lowering.entrymeta import CALL_KNOWN
from ..hir.lowering.entrymeta import CALL_VEC
from ..hir.lowering.entrymeta import FOR_ITER_STUB
from ..hir.lowering.entrymeta import SEND_STUB
from ..hir.lowering.entrymeta import layout as entry_layout
from ..hir.lowering.framelessplan import can_frameless
from ..hir.lowering.inputs import LowerOptions
from ..hir.lowering.inputs import LowerTarget
from ..hir.lowering.inputs import LowerVariant
from ..hir.lowering.mirlowering import Lowerer
from ..hir.runtime.compiling import Inputs
from ..hir.runtime.compiling import build_graph
from ..hir.runtime.compiling import inline_refcounts_for
from ..hir.runtime.compiling import made_from
from ..hir.runtime.tiers import BY_KIND
from ..hir.runtime.tiers import OPTIMIZING
from ..mir.backend import records_to_asm
from ..mir.backend import records_to_code
from ..mir.render import render_function
from ..mir.render import render_records
from ..runtime import _RUNTIME
from ..runtime import get_runtime_compiled_codes
from ..runtime import get_runtime_compiled_metadata
from ..symbols import SymbolTable
from ..targets import get_native_target
from ..utils import dataclasses as dc


##


_HIR_TAG_RE = re.compile(r'(?:#|//)\s*(hir\s+\S+(?:\s+\S+)?\s+#\d+)')
_BC_NOTE_RE = re.compile(r'(?:#|//)\s*(\d+)\s+[A-Z0-9_]+')
_QBE_BLOCK_RE = re.compile(r'^@([A-Za-z0-9_.$]+)\s*$')
_ASM_BLOCK_RE = re.compile(r'^(\.[A-Za-z0-9_.$]+):\s*$')


def _unwrap_code_and_dicts(
        target: object,
        dicts: tuple[dict, dict] | None = None,
) -> tuple[types.CodeType, tuple[dict, dict] | None, str]:
    obj = target
    if isinstance(obj, (staticmethod, classmethod)):
        obj = obj.__func__
    elif isinstance(obj, property):
        obj = obj.fget
    elif isinstance(obj, types.MethodType):
        obj = obj.__func__

    if isinstance(obj, types.FunctionType):
        code = obj.__code__
        if dicts is None:
            g = obj.__globals__
            b = g.get('__builtins__', _builtins_mod.__dict__)
            if isinstance(b, types.ModuleType):
                b = b.__dict__
            if isinstance(g, dict) and isinstance(b, dict):
                dicts = (g, b)
        mod = getattr(obj, '__module__', '') or _module_from_filename(code.co_filename)
        return code, dicts, str(mod)

    if isinstance(obj, types.CodeType):
        mod = _module_from_filename(obj.co_filename)
        return obj, dicts, mod

    raise TypeError(f'expected a Python function, method, or code object, got {type(target).__name__}')


def _module_from_filename(filename: str) -> str:
    if not filename or filename.startswith('<'):
        return '<dynamic>'
    stem = os.path.splitext(os.path.basename(filename))[0]
    parent = os.path.basename(os.path.dirname(filename))
    if stem == '__init__' and parent:
        return parent
    return f'{parent}.{stem}' if parent and parent not in ('.', '/', '') else stem


def _format_source(code: types.CodeType) -> tuple[str, int]:
    try:
        lines, start = inspect.getsourcelines(code)
    except (OSError, TypeError):
        return '', code.co_firstlineno
    return ''.join(lines), start


def _format_bytecode(code: types.CodeType) -> str:
    lines: list[str] = []
    last_line: int | None = None
    for ins in dis.get_instructions(code):
        lineno = ins.line_number
        if lineno is not None and lineno > 0 and lineno != last_line:
            last_line = lineno
            ln = f'{lineno:4d}'
        else:
            ln = '    '
        jt = '>>' if ins.is_jump_target else '  '
        arg = f'{ins.arg:4d}' if ins.arg is not None else '    '
        repr_s = f' ({ins.argrepr})' if ins.argrepr else ''
        lines.append(f'{ln} {jt} {ins.offset:4d} {ins.opname:<26s} {arg}{repr_s}'.rstrip())
    return '\n'.join(lines) + ('\n' if lines else '')


def _parse_qbe_blocks(il_text: str) -> list[dict[str, ta.Any]]:
    blocks: list[dict[str, ta.Any]] = []
    cur: dict[str, ta.Any] | None = None
    lines = il_text.splitlines()
    for idx, line in enumerate(lines):
        m = _QBE_BLOCK_RE.match(line.strip())
        if m is not None:
            if cur is not None:
                cur['end'] = idx - 1
            label = m.group(1)
            cur = {
                'label': label,
                'cold': label.endswith('.cold'),
                'start': idx,
                'end': idx,
                'hir_tags': [],
                'bc_offsets': [],
            }
            blocks.append(cur)
        elif cur is not None:
            tm = _HIR_TAG_RE.search(line)
            if tm is not None and tm.group(1) not in cur['hir_tags']:
                cur['hir_tags'].append(tm.group(1))
            bm = _BC_NOTE_RE.search(line)
            if bm is not None:
                off = int(bm.group(1))
                if off not in cur['bc_offsets']:
                    cur['bc_offsets'].append(off)
    if cur is not None:
        cur['end'] = len(lines) - 1
    return blocks


def _parse_asm_blocks(asm_text: str) -> list[dict[str, ta.Any]]:
    blocks: list[dict[str, ta.Any]] = []
    cur: dict[str, ta.Any] | None = None
    lines = asm_text.splitlines()
    for idx, line in enumerate(lines):
        s = line.strip()
        m = _ASM_BLOCK_RE.match(s)
        if m is not None:
            if cur is not None:
                cur['end'] = idx - 1
            cur = {
                'label': m.group(1),
                'start': idx,
                'end': idx,
                'hir_tags': [],
                'bc_offsets': [],
            }
            blocks.append(cur)
        elif s.endswith(':') and not s.startswith('.') and cur is None:
            cur = {
                'label': s[:-1],
                'start': idx,
                'end': idx,
                'hir_tags': [],
                'bc_offsets': [],
            }
            blocks.append(cur)
        elif cur is not None:
            tm = _HIR_TAG_RE.search(line)
            if tm is not None and tm.group(1) not in cur['hir_tags']:
                cur['hir_tags'].append(tm.group(1))
            bm = _BC_NOTE_RE.search(line)
            if bm is not None:
                off = int(bm.group(1))
                if off not in cur['bc_offsets']:
                    cur['bc_offsets'].append(off)
    if cur is not None:
        cur['end'] = len(lines) - 1
    return blocks


def _count_deps(deps: object) -> int:
    if deps is None:
        return 0
    return (
        len(getattr(deps, '_globals', None) or ()) +
        len(getattr(deps, '_types', None) or ()) +
        len(getattr(deps, '_funcs', None) or ())
    )


def _count_guards(graph: Graph) -> dict[str, int]:
    counts: dict[str, int] = {}
    for block in graph.reachable():
        for op in block.ops:
            name = type(op).__name__
            if name.startswith('Guard') or name == 'CheckVersion':
                counts[name] = counts.get(name, 0) + 1
    return dict(sorted(counts.items(), key=lambda kv: (-kv[1], kv[0])))


@dc.dataclass(frozen=True, slots=True)
class FunctionView:
    """Complete multi-stage snapshot of one Python function's JIT compilation."""

    qualname: str
    module: str
    filename: str
    lineno: int
    arch: str
    tier: str
    engine_kind: str
    source: str = dc.field() | dc.field_options(repr_fn='short')
    source_lineno: int
    bytecode: str = dc.field() | dc.field_options(repr_fn='short')
    hir: str = dc.field() | dc.field_options(repr_fn='short')
    qbe_il: str = dc.field() | dc.field_options(repr_fn='short')
    asm: str = dc.field() | dc.field_options(repr_fn='short')
    frameless_qbe_il: str = dc.field(default='') | dc.field_options(repr_fn='short')
    frameless_asm: str = dc.field(default='') | dc.field_options(repr_fn='short')
    code_bytes: int = 0
    frameless_bytes: int = 0
    typed: int = 0
    generic: int = 0
    leaves: int = 0
    sides: int = 0
    compile_ms: float = 0.0
    deopts: int = 0
    native_calls: int = 0
    deopt_sites: dict[str, int] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    guards: dict[str, int] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    deps_count: int = 0
    spliced_sites: tuple[int, ...] = ()
    despecialized: tuple[int, ...] = ()
    big_int_sites: tuple[int, ...] = ()
    from_vault: bool = False
    has_loop: bool = False
    qbe_blocks: tuple[dict[str, ta.Any], ...] = dc.field(default=()) | dc.field_options(repr_fn='short')
    asm_blocks: tuple[dict[str, ta.Any], ...] = dc.field(default=()) | dc.field_options(repr_fn='short')
    error: str = ''

    def to_dict(self) -> dict[str, ta.Any]:
        return {
            'qualname': self.qualname,
            'module': self.module,
            'filename': self.filename,
            'lineno': self.lineno,
            'arch': self.arch,
            'tier': self.tier,
            'engine_kind': self.engine_kind,
            'source': self.source,
            'source_lineno': self.source_lineno,
            'bytecode': self.bytecode,
            'hir': self.hir,
            'qbe_il': self.qbe_il,
            'asm': self.asm,
            'frameless_qbe_il': self.frameless_qbe_il,
            'frameless_asm': self.frameless_asm,
            'code_bytes': self.code_bytes,
            'frameless_bytes': self.frameless_bytes,
            'typed': self.typed,
            'generic': self.generic,
            'leaves': self.leaves,
            'sides': self.sides,
            'compile_ms': self.compile_ms,
            'deopts': self.deopts,
            'native_calls': self.native_calls,
            'deopt_sites': dict(self.deopt_sites),
            'guards': dict(self.guards),
            'deps_count': self.deps_count,
            'spliced_sites': list(self.spliced_sites),
            'despecialized': list(self.despecialized),
            'big_int_sites': list(self.big_int_sites),
            'from_vault': self.from_vault,
            'has_loop': self.has_loop,
            'qbe_blocks': list(self.qbe_blocks),
            'asm_blocks': list(self.asm_blocks),
            'error': self.error,
        }

    @classmethod
    def from_dict(cls, data: ta.Mapping[str, ta.Any]) -> FunctionView:
        return cls(
            qualname=str(data['qualname']),
            module=str(data.get('module', '<unknown>')),
            filename=str(data.get('filename', '')),
            lineno=int(data.get('lineno', 0)),
            arch=str(data.get('arch', '')),
            tier=str(data.get('tier', '')),
            engine_kind=str(data.get('engine_kind', '')),
            source=str(data.get('source', '')),
            source_lineno=int(data.get('source_lineno', 0)),
            bytecode=str(data.get('bytecode', '')),
            hir=str(data.get('hir', '')),
            qbe_il=str(data.get('qbe_il', '')),
            asm=str(data.get('asm', '')),
            frameless_qbe_il=str(data.get('frameless_qbe_il', '')),
            frameless_asm=str(data.get('frameless_asm', '')),
            code_bytes=int(data.get('code_bytes', 0)),
            frameless_bytes=int(data.get('frameless_bytes', 0)),
            typed=int(data.get('typed', 0)),
            generic=int(data.get('generic', 0)),
            leaves=int(data.get('leaves', 0)),
            sides=int(data.get('sides', 0)),
            compile_ms=float(data.get('compile_ms', 0.0)),
            deopts=int(data.get('deopts', 0)),
            native_calls=int(data.get('native_calls', 0)),
            deopt_sites={str(k): int(v) for k, v in data.get('deopt_sites', {}).items()},
            guards={str(k): int(v) for k, v in data.get('guards', {}).items()},
            deps_count=int(data.get('deps_count', 0)),
            spliced_sites=tuple(int(x) for x in data.get('spliced_sites', ())),
            despecialized=tuple(int(x) for x in data.get('despecialized', ())),
            big_int_sites=tuple(int(x) for x in data.get('big_int_sites', ())),
            from_vault=bool(data.get('from_vault', False)),
            has_loop=bool(data.get('has_loop', False)),
            qbe_blocks=tuple(data.get('qbe_blocks', ())),
            asm_blocks=tuple(data.get('asm_blocks', ())),
            error=str(data.get('error', '')),
        )


def capture_function(
        fn_or_code: object,
        *,
        arch: str | None = None,
        metadata: ta.Mapping[str, ta.Any] | None = None,
        dicts: tuple[dict, dict] | None = None,
        include_frameless: bool = True,
) -> FunctionView:
    """
    Capture a full multi-stage `FunctionView` (source, bytecode, HIR, QBE IL, native ASM, guards, blocks, and live
    runtime counters) for either a live JIT-compiled function or an uncompiled Python function.

    Passing `arch='amd64'` or `arch='arm64'` renders QBE IL and ASM for that target architecture (cross-arch works!).
    """

    code, resolved_dicts, mod_name = _unwrap_code_and_dicts(fn_or_code, dicts)
    native = get_native_target()
    tgt_arch = arch if arch is not None else native.arch
    is_native = tgt_arch == native.arch

    md = metadata if metadata is not None else get_runtime_compiled_metadata(code)
    state = _rt.get_code_state(code)
    source, source_lineno = _format_source(code)
    bc_text = _format_bytecode(code)

    if md is not None and md.get('kind') in BY_KIND and md.get('profile') is not None:
        made = made_from(md, dicts=resolved_dicts, resolve_code=_RUNTIME.resolve_code)
    else:
        made = Inputs(tier=OPTIMIZING, dicts=resolved_dicts)

    tier = made.tier
    direct_entries = is_native and tier.speculates and entry_layout().code_extra_index < (1 << 63)
    use_deps = is_native and made.use_deps
    fast = not tier.speculates

    try:
        graph = build_graph(code, made)
    except Exception as exc:  # noqa: BLE001
        return FunctionView(
            qualname=code.co_qualname,
            module=mod_name,
            filename=code.co_filename,
            lineno=code.co_firstlineno,
            arch=tgt_arch,
            tier=str(md.get('tier', tier.name)) if md else tier.name,
            engine_kind=str(md.get('kind', tier.kind)) if md else tier.kind,
            source=source,
            source_lineno=source_lineno,
            bytecode=bc_text,
            hir='',
            qbe_il='',
            asm='',
            deopts=int(state.get('deopts', 0)),
            native_calls=int(state.get('native_calls', 0)),
            deopt_sites={str(k): int(v) for k, v in state.get('deopt_sites', {}).items()},
            from_vault=bool(md.get('from_cache', False)) if md else False,
            error=f'{type(exc).__name__}: {exc}',
        )

    helpers = SymbolTable(_rt.get_helper_addrs())
    if direct_entries:
        entries = stubs(SymbolTable(_rt.get_helper_addrs()), native)
        helpers[CALL_KNOWN] = entries.known
        helpers[CALL_FOUND] = entries.found
        helpers[CALL_BOUND] = entries.bound
        helpers[CALL_VEC] = entries.vec
        helpers[FOR_ITER_STUB] = entries.for_iter
        helpers[SEND_STUB] = entries.send

    header = f'paal {tier.kind} {code.co_qualname}  {code.co_filename}:{code.co_firstlineno}  ({tgt_arch})'
    notes = bytecode_notes(code)
    lowerer = Lowerer(
        LowerTarget(graph=graph, code=code, helpers=helpers, name=sym_name(code, tier.kind)),
        LowerOptions(
            notes=notes,
            header=header,
            site_plans=made.site_plans,
            direct_entries=direct_entries,
            use_deps=use_deps,
            arch=tgt_arch,
            fast=fast,
        ),
    )
    ir = lowerer.lower()
    leaves = lowerer.leaves
    sides = lowerer.sides
    deps_count = _count_deps(lowerer.dep_set) if lowerer.dep_set.has_deps else 0

    inline_rc = inline_refcounts_for(ir, tier.speculates)
    mir = legalize(ir, helpers, inline_refcounts=inline_rc)
    mir.meta['symbols'] = {addr: name for name, addr in helpers.items()}
    recs = render_records(mir)
    qbe_il = render_function(mir)
    asm_text = records_to_asm(recs, tgt_arch, comments=True, fast=fast)
    code_bytes = int(md['code_bytes']) if (md and 'code_bytes' in md and is_native) else len(
        records_to_code(recs, tgt_arch, fast=fast),
    )

    fl_qbe_il = ''
    fl_asm = ''
    fl_bytes = 0
    if (
            include_frameless and
            tier.speculates and
            (made.recording is None or not made.recording.only) and
            can_frameless(graph, code)
    ):
        fl_lowerer = Lowerer(
            LowerTarget(graph=graph, code=code, helpers=helpers, name=sym_name(code, tier.kind) + '_fl'),
            LowerOptions(
                notes=notes,
                header=f'{header}  [frameless]',
                site_plans=made.site_plans,
                direct_entries=direct_entries,
                use_deps=use_deps,
                arch=tgt_arch,
            ),
            LowerVariant(frameless=True),
        )
        try:
            fl_ir: ta.Any = fl_lowerer.lower()
        except Exception:  # noqa: BLE001
            fl_ir = None
        if fl_ir is not None:
            fl_mir = legalize(fl_ir, helpers, inline_refcounts=inline_rc)
            fl_mir.meta['symbols'] = {addr: name for name, addr in helpers.items()}
            fl_recs = render_records(fl_mir)
            fl_qbe_il = render_function(fl_mir)
            fl_asm = records_to_asm(fl_recs, tgt_arch, comments=True)
            fl_bytes = len(records_to_code(fl_recs, tgt_arch))

    ops = [op for b in graph.reachable() for op in b.ops if op.rep is not None or isinstance(op, Generic)]
    generic_count = sum(1 for op in ops if isinstance(op, Generic))
    typed_count = len(ops) - generic_count
    hir_text = format_graph(graph)
    guards = _count_guards(graph)
    has_loop = any(b.loop for b in graph.blocks)
    graph_spliced = tuple(sorted(graph.spliced))
    graph_despecialized = tuple(sorted(graph.despecialized))
    graph.dispose()

    if md is not None and md.get('deps') is not None:
        deps_count = _count_deps(md['deps'])

    return FunctionView(
        qualname=code.co_qualname,
        module=mod_name,
        filename=code.co_filename,
        lineno=code.co_firstlineno,
        arch=tgt_arch,
        tier=str(md.get('tier', tier.name)) if md else tier.name,
        engine_kind=str(md.get('kind', tier.kind)) if md else tier.kind,
        source=source,
        source_lineno=source_lineno,
        bytecode=bc_text,
        hir=hir_text,
        qbe_il=qbe_il,
        asm=asm_text,
        frameless_qbe_il=fl_qbe_il,
        frameless_asm=fl_asm,
        code_bytes=code_bytes,
        frameless_bytes=fl_bytes,
        typed=int(md.get('typed', typed_count)) if md else typed_count,
        generic=int(md.get('generic', generic_count)) if md else generic_count,
        leaves=int(md.get('leaves', leaves)) if md else leaves,
        sides=int(md.get('sides', sides)) if md else sides,
        compile_ms=round(float(md.get('compile_seconds', 0.0)) * 1000.0, 3) if md else 0.0,
        deopts=int(state.get('deopts', 0)),
        native_calls=int(state.get('native_calls', 0)),
        deopt_sites={str(k): int(v) for k, v in state.get('deopt_sites', {}).items()},
        guards=guards,
        deps_count=deps_count,
        spliced_sites=tuple(int(x) for x in md.get('spliced_sites', ())) if md else graph_spliced,
        despecialized=tuple(int(x) for x in md.get('despecialized', ())) if md else graph_despecialized,
        big_int_sites=tuple(int(x) for x in md.get('big_int_sites', ())) if md else tuple(sorted(made.big_ints)),
        from_vault=bool(md.get('from_cache', False)) if md else False,
        has_loop=has_loop,
        qbe_blocks=tuple(_parse_qbe_blocks(qbe_il)),
        asm_blocks=tuple(_parse_asm_blocks(asm_text)),
    )


def capture_session(
        *,
        codes: ta.Sequence[types.CodeType] | None = None,
        arch: str | None = None,
        limit: int = 64,
        include_frameless: bool = True,
) -> list[FunctionView]:
    """
    Snapshot compiled functions currently resident in the live JIT runtime, prioritized by optimizing tier, deopt
    activity, and native code size.
    """

    target_codes = list(codes) if codes is not None else get_runtime_compiled_codes()

    def _sort_key(code: types.CodeType) -> tuple[int, int, int, str]:
        md = get_runtime_compiled_metadata(code) or {}
        st = _rt.get_code_state(code)
        is_opt = 1 if md.get('tier') == 'optimizing' else 0
        return (-is_opt, -int(st.get('deopts', 0)), -int(md.get('code_bytes', 0)), code.co_qualname)

    target_codes.sort(key=_sort_key)
    out: list[FunctionView] = []
    for code in target_codes[:max(0, limit)]:
        out.append(capture_function(code, arch=arch, include_frameless=include_frameless))
    return out
