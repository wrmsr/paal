"""
An exception raised in compiled code, inside a `try`, while no memory can be allocated (docs/68).

Before the handler runs, the frame enters the exception's traceback, which takes a frame object - and that
allocation can fail. CPython then drops the exception it was raising and goes on with the allocation's MemoryError
(_PyFrame_MakeAndSetFrameObject); the runtime's helper for it reached the frame object through
PyThreadState_GetFrame, which clears that MemoryError as well. The landing pad took "the raised exception", got
NULL, and pushed it for the handler: a segmentation fault in PUSH_EXC_INFO.

CPython's own tests do exactly this - test_bytes' test_resize_error and test_str's test_replace_oom raise in a
`with` block while `_testcapi.set_nomemory` fails every allocation - and the soak met it whenever those two
functions had been compiled by the round that ran them (docs/65 had it reproduced and open; a faster interpreter
compiles them sooner, and both engines' full soaks died of it on the first run on one).

In a process of its own: the hook fails allocations for every thread. (It is put in once and left in -
paal.testing.keep_allocation_hook_in - because swapped in and out beside a compile thread it is a crash of its
own, and CPython's: CAVEATS.md.)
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

    import paal
    from paal.testing import keep_allocation_hook_in
    from paal.testing import wait_compiled
    from paal.testing import wait_jit_idle


    def victim(ba, on, off):
        try:
            on(0)  # from here every allocation in the process fails
            try:
                ba.resize(1 << 20)
            finally:
                off()
        except MemoryError:
            return 'caught'
        return 'not raised'


    assert keep_allocation_hook_in()
    args = (bytearray(b'0123456789'), _testcapi.set_nomemory, _testcapi.remove_mem_hooks)
    assert victim(*args) == 'caught'  # the interpreter's answer
    engine = sys.argv[1]
    paal.install(threshold=10 ** 9, **({'engine': engine} if engine else {}))  # (nothing is compiled until asked for)
    paal.enqueue_compile_request(victim)
    assert wait_compiled(victim) == 'READY'
    assert wait_jit_idle()
    # (many times: an engine may hand its first calls to the interpreter part-way)
    answers = {victim(*args) for _ in range(200)}
    print('answers', sorted(answers), flush=True)
    os._exit(0)
""")


def test_an_exception_raised_with_no_memory_reaches_its_handler() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    pytest.importorskip('_testcapi')
    engine = get_default_engine() or ''
    proc = subprocess.run(  # noqa: S603
        [sys.executable, '-c', _SCRIPT, engine], capture_output=True, text=True, timeout=300, check=False)
    assert proc.returncode == 0 and "answers ['caught']" in proc.stdout, (proc.returncode, proc.stderr[-600:])
