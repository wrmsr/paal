"""`python -m paal.mir.worker`: the text stage as a subprocess (docs/54) - see textstage.py."""
import sys

from .textstage import worker_main


##


if __name__ == '__main__':
    # stdout is the reply pipe: anything else printed would corrupt it, so the stage's own prints go to stderr
    out = sys.stdout.buffer
    sys.stdout = sys.stderr
    worker_main(sys.stdin.buffer, out)
