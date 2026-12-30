"""
gc.collect() while another thread's collection is in progress (CAVEATS.md, docs/66): CPython's returns at once and
collects nothing; the soak tool's children are given one that waits for the other and asks again
(paal.tools.soak._collect_when_asked). Each in a process of its own: the second replaces gc.collect.
"""
import os.path
import subprocess
import sys


_SCRIPT = """
import gc
import sys
import threading
import weakref

if sys.argv[1] == 'soak':
    from paal.tools import soak
    soak._collect_when_asked()


class C:
    pass


hold = threading.Event()
entered = threading.Event()


def on_gc(phase, info):
    # another thread's collection, held open for as long as a large heap would hold it
    if phase == 'start' and threading.current_thread().name == 'other':
        entered.set()
        hold.wait()


gc.callbacks.append(on_gc)
other = threading.Thread(target=gc.collect, name='other')
other.start()
entered.wait()

a = C()
a.me = a
w = weakref.ref(a)
del a
threading.Timer(0.3, hold.set).start()
gc.collect()
gc.collect()
gc.collect()
print('freed' if w() is None else 'alive')
other.join()
"""


def _run(mode: str) -> str:
    import paal  # noqa

    root = os.path.dirname(os.path.dirname(os.path.abspath(paal.__file__)))
    proc = subprocess.run(
        [sys.executable, '-c', _SCRIPT, mode],
        capture_output=True, text=True, timeout=120, check=False,
        env={**os.environ, 'PYTHONPATH': root},
    )
    assert proc.returncode == 0, proc.stderr[-2000:]
    return proc.stdout.strip()


def test_cpython_collects_nothing_while_another_thread_collects() -> None:
    # (no JIT anywhere in this: the interpreter's own behaviour, which the caveat and the soak tool's wrapper rest
    # on - should a CPython collect after all, this fails, and both can go)
    assert _run('plain') == 'alive'


def test_the_soak_tools_collect_waits_and_collects() -> None:
    assert _run('soak') == 'freed'
