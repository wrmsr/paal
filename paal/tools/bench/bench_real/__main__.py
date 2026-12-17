import sys

from .profiling import calls
from .profiling import picture
from .profiling import sites
from .profiling import warmup
from .registry import REAL_WORKLOADS


def _main(argv: list[str]) -> None:
    usage = ('usage: python -m paal.tools.bench_real picture [workload]\n'
             '       python -m paal.tools.bench_real warmup [workload] [--threshold N] [--workers N]\n'
             '           [--ballast-objects N] [--ballast-classes N]\n'
             '       python -m paal.tools.bench_real calls [workload]\n'
             '       python -m paal.tools.bench_real sites <workload> <callee qualname>')
    if len(argv) >= 1 and argv[0] == 'picture':
        picture(*argv[1:2])
    elif len(argv) >= 1 and argv[0] == 'calls':
        calls(*argv[1:2])
    elif len(argv) == 3 and argv[0] == 'sites' and argv[1] in REAL_WORKLOADS:
        sites(argv[1], argv[2])
    elif len(argv) >= 1 and argv[0] == 'warmup':
        rest = argv[1:]
        opts = {'--threshold': 1, '--workers': 0, '--ballast-objects': 0, '--ballast-classes': 0}
        for flag in opts:
            if flag in rest:
                at = rest.index(flag)
                opts[flag] = int(rest[at + 1])
                del rest[at:at + 2]
        if len(rest) > 1 or (rest and rest[0] not in REAL_WORKLOADS):
            raise SystemExit(usage)
        warmup(
            *rest, threshold=opts['--threshold'], workers=opts['--workers'],
            ballast_objects=opts['--ballast-objects'], ballast_classes=opts['--ballast-classes'])
    else:
        raise SystemExit(usage)


if __name__ == '__main__':
    _main(sys.argv[1:])
