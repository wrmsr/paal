"""
A code object to native code, the rote way: the function's bytecode unrolled - every instruction lowered where it
stands, in order. An instruction of an adaptive family is a site (paal.rote.site): the forms the interpreter has
specialized it to, guards and fast paths, then the instruction unspecialized. Every other instruction, and the
unspecialized form of those, is the baseline's lowering of it (paal.baseline.lowering) - this engine is first in line at
each instruction through that lowering's `site_hook`.
"""
import types
import typing as ta

from .. import _rt
from ..baseline.codegen import _plan_feedback
from ..baseline.codegen import sym_name
from ..baseline.frontend import DecodedInstr
from ..baseline.frontend import UnsupportedError
from ..baseline.frontend import decode
from ..baseline.lowering import Env
from ..baseline.lowering import _Lowering
from ..baseline.lowering import bytecode_notes
from ..baseline.lowering import lower
from ..codeinfo import CodeInfo
from ..compiler import CompiledCode
from ..compiler import CompileFailure
from ..compiler import CompileResult
from ..compiler import format_instructions
from ..cpy.pipeline import legalize
from ..mir.backend import assemble
from ..mir.backend import comments_enabled
from ..symbols import SymbolTable
from ..targets import Target
from ..targets import get_native_target
from . import dsl
from . import stubs as _stubs
from . import uops  # noqa: F401  (the emitters register themselves)
from .host import Host
from .plain import PLAIN
from .site import Cells
from .site import SiteStats
from .site import lower_site
from .snapshot import Snapshot


##


KIND = 'rote'

# EXPERIMENT (docs/70): the refcount policy of this engine's code, to be varied by a measurement
INLINE_REFCOUNTS: ta.Any = 'hot'

# EXPERIMENT (docs/70): rote as a recording stage. When set, a compile carries the baseline tier's feedback buffer
# (paal.feedback) and every instruction that goes through the baseline's own lowering records into it as the baseline
# tier's code does - which in this engine's code is where the interpreter's specialized form was not compiled in or
# did not apply, and every call of a Python function. The fast paths record nothing: what they know is in the
# interpreter's cache already.
RECORD: bool = False


class _Hook:
    """This engine's lowering of an instruction, ahead of the baseline's (its `site_hook`), for one compile."""

    def __init__(self, snapshot: Snapshot, cells: Cells, stubs: _stubs.Stubs) -> None:
        super().__init__()

        self._snapshot = snapshot
        self._cells = cells
        self._stubs = stubs
        self._families = dsl.families()
        self.sites: list[SiteStats] = []

    def __call__(self, lo: _Lowering, instr: DecodedInstr) -> Env | None:
        oi = instr.opinfo
        if (plain := PLAIN.get(oi.name)) is not None:
            return plain(Host(lo), instr)
        if oi.control != 'next' or oi.name not in self._families:
            return None
        env, stats = lower_site(Host(lo), instr, self._snapshot.get(instr.offset, ()), self._cells, self._stubs)
        self.sites.append(stats)
        return env


class Generated(ta.NamedTuple):
    """A code object's machine code for a target, and what went into it."""

    machine: bytes
    opcodes: tuple[str, ...]
    sites: ta.Mapping[int, SiteStats]
    cells: Cells
    feedback: ta.Any = None  # (RECORD)


def generate(
        code: types.CodeType,
        snapshot: Snapshot,
        *,
        target: Target | None = None,
        prev: Cells | None = None,
) -> Generated:
    """
    The machine code for `code` on `target` (the native one unless said - the code only runs there). `snapshot`: the
    specialized forms to compile fast paths for, per instruction. `prev`: the cells of the compile this one replaces,
    whose sites' counts carry over. Raises UnsupportedError for what the lowering refuses.
    """

    tgt = target if target is not None else get_native_target()
    comments = comments_enabled()  # (diagnostics only: annotations, never different code - docs/47)
    ci = CodeInfo.from_raw(_rt.get_code_info(code))
    decoded = decode(code, refuse_instrumented=True)
    helpers = SymbolTable(_rt.get_helper_addrs())
    cells = Cells(len(decoded.instrs), prev)
    # (code for another machine is generated to be looked at: its sites' calls of the shared stubs lead nowhere)
    hook = _Hook(snapshot, cells, _stubs.native() if tgt == get_native_target() else _stubs.NOWHERE)
    fb = _plan_feedback(decoded) if RECORD else None
    ir = lower(
        decoded,
        feedback=fb,
        nlocalsplus=ci.nlocalsplus,
        helpers=helpers,
        name=sym_name(code, KIND),
        notes=bytecode_notes(code) if comments else None,
        header=(
            f'paal {KIND} {code.co_qualname}  {code.co_filename}:{code.co_firstlineno}  ({tgt.arch})'
        ) if comments else None,
        consts=code.co_consts,
        names=code.co_names,
        direct_calls=True,
        site_hook=hook,
    )
    # reference counts inline on the fast paths, calls behind them: a site's unspecialized form is the larger half of
    # its code, and cold wherever the interpreter specialized (cpy.expand)
    mir = legalize(ir, helpers, inline_refcounts=INLINE_REFCOUNTS)
    if comments:
        mir.meta['symbols'] = {addr: name for name, addr in helpers.items()}
    return Generated(
        assemble(mir, tgt.arch),
        tuple(instr.opinfo.name for instr in decoded.instrs),
        {st.offset: st for st in hook.sites},
        cells,
        fb,
    )


def compile_code(
        code: types.CodeType,
        snapshot: Snapshot,
        *,
        prev: Cells | None = None,
        metadata: ta.Mapping[str, ta.Any] | None = None,
) -> CompileResult:
    """`generate` for the native target, as executable memory and the metadata the runtime keeps with it."""

    try:
        gen = generate(code, snapshot, prev=prev)
    except UnsupportedError as e:
        return CompileFailure(reason=e.reason, detail=e.detail, instructions=format_instructions(code))

    mem = _rt.CodeMemory(len(gen.machine))
    mem.write(0, gen.machine)
    mem.make_executable()
    return CompiledCode(mem, {
        'kind': KIND,
        'qualname': code.co_qualname,
        'opcodes': gen.opcodes,
        'code_bytes': len(gen.machine),
        # each site: the forms compiled in, of those the snapshot saw
        'sites': gen.sites,
        # what the code counts in, alive as long as it
        'cells': gen.cells,
        **({'feedback': gen.feedback} if gen.feedback is not None else {}),
        **(metadata or {}),
    })
