"""
A function the JIT has not seen before, called while no memory can be allocated (docs/68).

The eval-frame hook keeps a small state per code object, made the first time a frame of it comes by, and queues a
compile request when its count is reached. Both are allocations, and when one failed the hook returned NULL: a
MemoryError out of a call the interpreter would simply have made - it needs no memory to run a frame that is
already pushed - with the frame left unrun and uncleared. Its arguments were never released, and a generator
resumed that way stayed "already executing" for good. A handler for MemoryError that calls a function it has never
called before is exactly the program this is for.

Now the JIT's wants are the JIT's: no state, or no room in the queue, and the interpreter runs the frame. What is
checked is that a process with paal installed does what one without does - the same script, run both ways - while
every allocation fails (`_testcapi.set_nomemory`).
"""
import subprocess
import sys
import textwrap

import pytest

from ..api import get_default_engine
from ..testing import native_backend


_SCRIPT = textwrap.dedent("""
    import os
    import sys

    import _testcapi

    from paal.testing import keep_allocation_hook_in

    # (the hook put in once, before there is a compile thread, and left in: swapped in and out beside one it is a
    # crash of its own, and CPython's - CAVEATS.md)
    assert keep_allocation_hook_in()
    on, off = _testcapi.set_nomemory, _testcapi.remove_mem_hooks
    marker = object()


    def fresh_functions(n):
        # (each with a code object of its own: the hook's state is per code object)
        out = []
        for i in range(n):
            ns = {}
            exec(f'def f{i}(x):\\n    return x\\n', ns)
            out.append(ns[f'f{i}'])
        return out


    def counting(x):
        try:
            yield x
            yield x
        except KeyError:
            yield 'caught'


    functions = fresh_functions(40)
    held = sys.getrefcount(marker)
    never_resumed, suspended = counting(marker), counting(marker)
    next(suspended)
    thrown = KeyError('thrown')

    mode = sys.argv[1]
    if mode != 'plain':
        import paal
        paal.install(threshold=1, **({'engine': mode} if mode != 'builtin' else {}))

    out = []
    for f in functions:  # a first call
        on(0)
        try:
            r = f(marker)
        except MemoryError:
            r = 'MemoryError'
        finally:
            off()
        out.append('value' if r is marker else r)
    on(0)
    try:  # a generator's first resume
        r = next(never_resumed)
    except MemoryError:
        r = 'MemoryError'
    finally:
        off()
    out.append('value' if r is marker else r)
    on(0)
    try:  # ... and one resumed with an exception
        r = suspended.throw(thrown)
    except MemoryError:
        r = 'MemoryError'
    except KeyError:
        r = 'KeyError'
    finally:
        off()
    out.append(r)
    del r, never_resumed, suspended
    out.append(f'references kept: {sys.getrefcount(marker) - held}')
    print(sorted(set(out[:40])), out[40:], flush=True)
    os._exit(0)
""")


def _run(mode: str) -> str:
    proc = subprocess.run(  # noqa: S603
        [sys.executable, '-c', _SCRIPT, mode], capture_output=True, text=True, timeout=300, check=False)
    assert proc.returncode == 0, (mode, proc.returncode, proc.stderr[-600:])
    return proc.stdout.strip()


def test_a_first_call_with_no_memory_does_what_the_interpreter_does() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    pytest.importorskip('_testcapi')
    plain = _run('plain')
    assert plain.startswith("['value'] ['value', "), plain  # (what the interpreter does: it runs them)
    assert plain.endswith("'references kept: 0']"), plain
    assert _run(get_default_engine() or 'builtin') == plain
