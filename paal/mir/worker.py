"""`python -m paal.mir.worker`: the backend compile stage as a subprocess (docs/54) - see stage.py."""
import _signal  # type: ignore[import-not-found]
import sys

from .stage import worker_main


##


if __name__ == '__main__':
    # (started by a compile thread, which blocks every signal - runtime._take_no_signals - and a child inherits the
    # mask of the thread that starts it: a process of its own takes its signals)
    if hasattr(_signal, 'pthread_sigmask'):
        _signal.pthread_sigmask(_signal.SIG_SETMASK, ())
    # stdout is the reply pipe: anything else printed would corrupt it, so the stage's own prints go to stderr
    out = sys.stdout.buffer
    sys.stdout = sys.stderr
    worker_main(sys.stdin.buffer, out)
