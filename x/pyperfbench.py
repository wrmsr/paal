"""
Run upstream pyperformance benchmarks across ceval (PGO+LTO), rote, hir hookless, and hir direct.

    ./python x/pyperfbench.py --setup-venv
    ./python x/pyperfbench.py
    ./python x/pyperfbench.py richards nbody deltablue
    ./python x/pyperfbench.py --group math --fast
    ./python x/pyperfbench.py --columns 'ceval,hir direct'
    ./python x/pyperfbench.py --compare baseline.json current.json
"""
from paal.tools.bench_pyperf import main


if __name__ == '__main__':
    main()
