"""
paal.testing.keep_allocation_hook_in: CPython's allocation-failure hook switched on and off beside an allocating
thread without the allocator table being swapped under it (docs/68).

As `_testcapi` does it - set_nomemory installs the hook, remove_mem_hooks takes it out - the same loop kills the
process in most runs, with no JIT anywhere: a thread that allocates or frees while PyMem_SetAllocator is copying
calls the new function with the old context. With paal installed there is always such a thread.
"""
import subprocess
import sys
import textwrap

import pytest


_SCRIPT = textwrap.dedent("""
    import os
    import threading

    import _testcapi

    from paal.testing import keep_allocation_hook_in

    assert keep_allocation_hook_in()
    done = False


    def churn():
        while not done:
            try:
                xs = [[i] for i in range(200)]
                del xs
            except MemoryError:
                pass  # (its allocations fail too, while the hook is on)


    t = threading.Thread(target=churn, daemon=True)
    t.start()
    raised = [False] * 20000
    for i in range(len(raised)):
        _testcapi.set_nomemory(0)
        try:
            bytearray(b'x').resize(1 << 20)
        except MemoryError:
            # (nothing between the two calls may allocate - a count kept here made an int now and then, failed to,
            # and left the loop with the other thread still running)
            raised[i] = True
        finally:
            _testcapi.remove_mem_hooks()
    done = True
    t.join()
    grown = bytearray(b'x')
    grown.resize(1 << 20)  # ... and allocations work again
    print('raised', sum(raised), flush=True)
    os._exit(0)
""")


def test_the_kept_hook_is_switched_beside_an_allocating_thread() -> None:
    pytest.importorskip('_testcapi')
    proc = subprocess.run([sys.executable, '-c', _SCRIPT], capture_output=True, text=True, timeout=300, check=False)
    assert proc.returncode == 0, (proc.returncode, proc.stderr[-600:])
    assert proc.stdout.strip() == 'raised 20000', proc.stdout
