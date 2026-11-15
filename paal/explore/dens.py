"""dens.py MODE WORKLOAD POLICY OUT [UNITS]: rote with another refcount policy (hot | none | all); MODE time|step."""
import os, sys
sys.path.insert(0, os.getcwd())
import real  # noqa
from paal.rote import compiler
mode, name, policy, out = sys.argv[1:5]
compiler.INLINE_REFCOUNTS = {'hot': 'hot', 'none': False, 'all': True, 'loops': 'loops'}[policy]
if mode == 'time':
    real.run_time(name, 'rote', out)
else:
    real.run_step(name, 'rote', out, int(sys.argv[5]))
