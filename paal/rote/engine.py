"""
The rote engine, as the runtime sees it (paal.engines): what a compile request means.

A function is compiled from its bytecode as the interpreter has specialized it so far (paal.rote.snapshot), and the
interpreter goes on specializing: every exit the compiled code takes to it (paal.rote.site) is the interpreter running
an adaptive instruction, and usually rewriting it. The compiled code follows what it can - it tests the opcode it
finds - but a form it has no fast path for runs generically. So the function is looked at again, and compiled again
if some instruction now has a specialized form with no fast path in the code there is.

Nothing here decides when: the compiled code asks for a look where it has reason to expect one will find something -
it has just handed an instruction to the interpreter, or it met a form it could have had a fast path for
(site._request_look) - and the runtime's count of exits asks for one every 64. A function that has settled is never
looked at, and counts nothing.

A site keeps the forms it was compiled with, behind the ones the bytecode has now: an instruction whose operands go
back and forth between two types is compiled with both once, not again each time they change. One whose operands go
round among more forms than a site has room for could still be compiled again every time its ration allows an exit,
for as long as the process lives - and the code a compile replaces is kept (another thread may be running it). So a
function is compiled again MAX_RECOMPILES times, and then stays as it is: its sites go on following the opcode they
find among the forms they have.
"""
import time
import typing as ta

from .. import _rt
from ..compiler import CompileFailure
from ..engines import CompileJob
from ..engines import CompileWorker
from ..runtime import JitRuntime
from . import dsl
from . import snapshot
from .compiler import KIND
from .compiler import compile_code
from .site import MAX_FORMS
from .site import SiteStats
from .site import supported


##


MAX_RECOMPILES = 16


def _wanted(seen: ta.Sequence[str]) -> tuple[str, ...]:
    """The forms a site seeing `seen` would get fast paths for."""

    forms = dsl.forms()
    return tuple(n for n in seen if supported(forms[n]))[:MAX_FORMS]


def _with_compiled(snap: snapshot.Snapshot, sites: ta.Mapping[int, SiteStats]) -> snapshot.Snapshot:
    """`snap`, each site's forms followed by the ones the code there is was compiled with."""

    out = dict(snap)
    for off, st in sites.items():
        seen = snap.get(off, ())
        out[off] = seen + tuple(f for f in st.forms if f not in seen)

    return out


def _stale(sites: ta.Mapping[int, SiteStats], snap: snapshot.Snapshot) -> bool:
    """Whether the bytecode has, at some site, a form the compiled code would have a fast path for and has none."""

    return any(
        f not in st.forms
        for off, st in sites.items()
        for f in _wanted(snap.get(off, ()))
    )


class RoteEngine:
    def __init__(self) -> None:
        super().__init__()

        self.looks = 0  # the requests that found nothing to compile (observability: tests, the bench)

    @property
    def name(self) -> str:
        return 'rote'

    def compile_one(
            self,
            runtime: JitRuntime,
            worker: CompileWorker,
            job: CompileJob,
    ) -> None:
        code = job.code
        prev = runtime.get_compiled_metadata(code)
        if prev is not None and prev.get('kind') != KIND:
            prev = None  # (another engine's, of an earlier session of this process)
        snap = snapshot.take(code)
        cells = None
        recompiles = 0
        looks = 0
        if prev is not None:
            snap = _with_compiled(snap, prev['sites'])
            if prev['recompiles'] >= MAX_RECOMPILES or not _stale(prev['sites'], snap):
                # a look: nothing the code there is lacks
                self.looks += 1
                ta.cast('dict[str, ta.Any]', prev)['looks'] = prev.get('looks', 0) + 1
                runtime.engine_compiled_nothing()
                return

            cells = prev['cells']
            recompiles = prev['recompiles'] + 1
            looks = prev.get('looks', 0)

        began = time.perf_counter()
        compiled = compile_code(
            code,
            snap,
            prev=cells,
            metadata={'recompiles': recompiles, 'looks': looks},
            allow_instrumented=runtime.compiles_under_monitoring(code),
            stage=worker.stage,
            diagnostics=runtime.diagnostics,
        )
        if isinstance(compiled, CompileFailure):
            runtime.engine_failed(code, compiled, keep_code=prev is not None, is_self=job.is_self)
            return

        ta.cast('dict[str, ta.Any]', compiled.metadata)['seconds'] = time.perf_counter() - began
        runtime.engine_compiled(code, compiled.metadata, is_self=job.is_self)
        # (the recompile counter not armed: the code arms it)
        _rt.attach_code(
            code,
            compiled.mem,
            0,
            compiled.metadata,
            0,
            runtime.runs_under_monitoring(code),
        )
