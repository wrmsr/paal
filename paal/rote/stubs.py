"""
What every site does the same way, compiled once: the two cold paths of a site that are about the engine and not
about the instruction (paal.rote.site, `lower_site`) - what to do when the adaptive counter has run out, and asking
for a look at a form met without a fast path. A site calls them, with the addresses of its own counter and cells.

Emitted at every site they were six hundred bytes of each one's seventeen hundred, in a dozen blocks the back end
walked for every site of every function; here they are a few hundred bytes for the process, made from the same IR by
the same back end the first time a function is compiled, and never freed.

They are leaf functions of the C ABI that touch only what they are handed: no frame, no thread state, no Python
object. Which is what lets one copy serve every site of every function on every thread.
"""
import threading
import typing as ta

from .. import _rt
from ..mir.backend import assemble
from ..mir.builder import FunctionBuilder
from ..mir.nodes import Ty
from ..mir.nodes import Value
from ..targets import get_native_target


##
# the interpreter's adaptive counter, and this engine's rationing of what it asks for


_LAYOUT = _rt.get_rote_layout()

BACKOFF_BITS: int = _LAYOUT['backoff_bits']
UNREACHABLE_BACKOFF: int = _LAYOUT['unreachable_backoff']
MAX_BACKOFF: int = _LAYOUT['max_backoff']

# an adaptive counter that has run out: no value left over its backoff. One that has never been restarted - the
# instruction as a copy of the bytecode starts out, untried - still has the backoff it warmed up with.
UNTRIED: int = _LAYOUT['adaptive_warmup_backoff']
# ... and one restarted as after the last of many specializations that failed (restart_backoff_counter at MAX_BACKOFF)
LONGEST_BACKOFF: int = _LAYOUT['longest_backoff']

EXIT_BUDGET = 2  # the exits a site has, beyond each thread's first
PATIENCE = 255   # the times a site's counter runs out at the longest backoff before it is given one exit more
ASKS = 8         # the looks one compile's sites may ask for on meeting a form they have no fast path for
LOOK_AFTER = 32  # native entries from an exit to the engine's look (the interpreter rewrites long before)


def _request_look(b: FunctionBuilder, code_state: Value) -> None:
    """
    Ask the engine to look at the function again, LOOK_AFTER native entries from now: arm the runtime's recompile
    counter, if it is not armed already (while it is, every entry of the function counts itself - a store to the code
    state all its threads share; so it is armed only where there is something to look for). Falls through.
    """

    armed_at = b.add(code_state, _LAYOUT['code_state_tier_up_at_offset'])
    b.jnz(b.cmp('ceql', b.load(armed_at, ty=Ty.L, atomic='relaxed'), 0, ty=Ty.W), 'arm', 'armed')
    b.block('arm')
    entries = b.load(b.add(code_state, _LAYOUT['code_state_native_calls_offset']), ty=Ty.L, atomic='relaxed')
    b.store(b.add(entries, LOOK_AFTER), armed_at, ty=Ty.L, atomic='relaxed')
    b.jmp('armed')
    b.block('armed')


def _ran_out() -> FunctionBuilder:
    """
    w ran_out(l counter, l exits, l patience, l code_state): a site's adaptive counter has run out - where ceval
    would call its specializer. 1: exit to the interpreter, which will (a look has been asked for). 0: not this
    time - the instruction runs unspecialized.

        the counter is as an untried instruction's      exit: this thread's copy of the bytecode has never had the
                                                        chance
        the site has an exit left (*exits)              exit, one fewer left
        neither                                         the counter restarted at its longest backoff - as after a
                                                        specialization that failed - and one fewer of the site's
                                                        patience; with none of that left, patience again and one
                                                        exit, for the next time the counter runs out
    """

    b = FunctionBuilder(
        'rote_ran_out',
        ret=Ty.W,
        params=[(Ty.L, 'counter'), (Ty.L, 'exits'), (Ty.L, 'patience'), (Ty.L, 'cs')],
    )
    counter, exits, patience, cs = b.param('counter'), b.param('exits'), b.param('patience'), b.param('cs')
    b.block('start')
    value = b.load(counter, ty=Ty.W, op='loaduh')
    b.jnz(b.cmp('ceqw', value, UNTRIED, ty=Ty.W), 'leave', 'rationed')

    b.block('rationed')
    left = b.load(exits, ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(left, 'spend', 'wait')
    b.block('spend')
    b.store(b.sub(left, 1, ty=Ty.W), exits, ty=Ty.W, op='storeb', atomic='relaxed')
    b.jmp('leave')

    b.block('wait')
    b.store(LONGEST_BACKOFF, counter, ty=Ty.W, op='storeh')
    patient = b.load(patience, ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(patient, 'still', 'again')
    b.block('still')
    b.store(b.sub(patient, 1, ty=Ty.W), patience, ty=Ty.W, op='storeb', atomic='relaxed')
    b.ret(0)
    b.block('again')
    b.store(PATIENCE, patience, ty=Ty.W, op='storeb', atomic='relaxed')
    b.store(1, exits, ty=Ty.W, op='storeb', atomic='relaxed')
    b.ret(0)

    b.block('leave')
    _request_look(b, cs)
    b.ret(1)
    return b


def _ask() -> FunctionBuilder:
    """
    ask(l asks, l code_state): a site met a specialized form it could have a fast path for, has room for, and was
    compiled without - ask for a look, while the compile has asks left (a look that does not bring the fast path
    must not be asked for forever) and none is on its way.
    """

    b = FunctionBuilder('rote_ask', ret=None, params=[(Ty.L, 'asks'), (Ty.L, 'cs')])
    asks, cs = b.param('asks'), b.param('cs')
    b.block('start')
    left = b.load(asks, ty=Ty.W, op='loadub', atomic='relaxed')
    b.jnz(left, 'unarmed', 'done')
    b.block('unarmed')
    armed_at = b.load(b.add(cs, _LAYOUT['code_state_tier_up_at_offset']), ty=Ty.L, atomic='relaxed')
    b.jnz(b.cmp('ceql', armed_at, 0, ty=Ty.W), 'ask', 'done')
    b.block('ask')
    b.store(b.sub(left, 1, ty=Ty.W), asks, ty=Ty.W, op='storeb', atomic='relaxed')
    _request_look(b, cs)
    b.jmp('done')
    b.block('done')
    b.ret()
    return b


##


class Stubs(ta.NamedTuple):
    """The stubs' addresses in this process."""

    ran_out: int
    ask: int


# for a target that is not this machine's: code generated to be looked at, not run
NOWHERE = Stubs(ran_out=0, ask=0)

_lock = threading.Lock()
_made: Stubs | None = None
_keep: list[ta.Any] = []  # their code memory: for the life of the process


def machine_code(arch: str) -> dict[str, bytes]:
    """The stubs as machine code for `arch` (any: the tests assemble both)."""

    return {
        'ran_out': assemble(_ran_out().fn, arch),
        'ask': assemble(_ask().fn, arch),
    }


def native() -> Stubs:
    """The stubs, made executable the first time they are asked for."""

    global _made
    made = _made
    if made is not None:
        return made

    with _lock:
        if _made is None:
            addrs = {}
            for name, code in machine_code(get_native_target().arch).items():
                mem = _rt.CodeMemory(len(code))
                mem.write(0, code)
                mem.make_executable()
                _keep.append(mem)
                addrs[name] = mem.addr

            _made = Stubs(**addrs)

        return _made
