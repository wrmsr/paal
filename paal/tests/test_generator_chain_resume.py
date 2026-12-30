"""
A chain of generators suspended in `yield from`, built while its function ran in the interpreter and resumed after
the function's native code has landed (docs/66, the soak).

Found by CPython's test_json (test_highly_nested_objects_encoding) dying of a segmentation fault in one soak run in
several, under the built-in engine - on trees from before the rote engine too. Every level of such a chain is a
generator's frame on the C stack while the chain is resumed, and a frame run by native code takes more of it than
one run by the interpreter (the JSON encoder's: 2.8 KB of native frame a level). A chain that fitted the stack when
the interpreter built it no longer does once the native code is attached: the resume runs out part of the way
down, the frame it could not enter is cleared - as ceval clears it - and with it goes the rest of the chain, closed
generator by generator in CPython's gen_close, which recurses a level per generator and checks nothing. From the
bottom of the stack that is a crash.

It takes a recursion limit raised well past the default (the test's own 5,000; here it is out of the way
altogether): at 1,000 levels the chain fits either way on an 8 MB stack.

It stopped dying when qbe began to share stack slots between spilled values (docs/67, "QBE code quality"): the
encoder's native frames are a fraction of what they were, and a chain of any depth the interpreter can build on an
8 MB stack - some 10,000 levels - now fits when resumed natively too. Nothing was fixed: a function whose native
frame is large still costs more stack to resume than it did to build, and a chain of it would die the same way.
What this test holds on to is that this one does not.
"""
import subprocess
import sys
import textwrap

import pytest

from ..testing import native_backend


_SCRIPT = textwrap.dedent("""
    import gc
    import os
    import sys
    from test.test_json import pyjson

    import paal
    from paal import _rt
    from paal.testing import wait_compiled

    # Under ASan, instrumented C frames are ~3x larger, so 5000 levels overflows CPython's C stack while building the
    # chain in the interpreter before native code is even attached; 1500 still exceeds the default recursion limit.
    depth = 1500 if _rt.get_build_info().get('asan') else 5000
    sys.setrecursionlimit(1_000_000)
    nested = {}
    for _ in range(depth):
        nested = {'k': nested}
    paal.install(threshold=10 ** 9)  # (nothing is compiled until asked for)
    chunks = pyjson.JSONEncoder().iterencode(nested)
    for n, _ in enumerate(chunks):  # down the chain in the interpreter: three chunks a level
        if n >= 3 * depth - 4:
            break
    encoders = [
        o for o in gc.get_objects()
        if isinstance(o, type(wait_compiled)) and o.__qualname__ in (
            '_make_iterencode.<locals>._iterencode',
            '_make_iterencode.<locals>._iterencode_dict',
            '_make_iterencode.<locals>._iterencode_list',
        )
    ]
    for f in encoders:
        paal.enqueue_compile_request(f)
    assert all(wait_compiled(f) == 'READY' for f in encoders)
    try:
        next(chunks)  # ... and resumed with the native code attached
    except RecursionError:
        pass  # (what running out of stack should be)
    print('alive', flush=True)
    os._exit(0)
""")


def test_a_deep_generator_chain_survives_its_functions_being_compiled() -> None:
    if not native_backend():
        pytest.skip('no native backend for this arch')
    proc = subprocess.run([sys.executable, '-c', _SCRIPT], capture_output=True, text=True, timeout=300, check=False)
    assert proc.returncode == 0 and 'alive' in proc.stdout, (proc.returncode, proc.stderr[-400:])
