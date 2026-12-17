"""
Run upstream pyperformance benchmarks across ceval (PGO+LTO), rote, hir hookless, hir direct, cinderx, pypy, and
graalpy.

    ./python x/pyperfbench.py --setup-venv
    ./python x/pyperfbench.py --jobs 8
    ./python x/pyperfbench.py richards nbody deltablue
    ./python x/pyperfbench.py --group math --fast
    ./python x/pyperfbench.py --columns 'ceval,hir direct,cinderx,pypy,graalpy'
    ./python x/pyperfbench.py --compare baseline.json current.json
"""
from paal.tools.bench.bench_pyperf import main


if __name__ == '__main__':
    main()
