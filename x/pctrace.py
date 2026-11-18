"""pctrace.py WORKLOAD ENGINE OUTPREFIX UNITS : step the settled workload, keep the pc trace + maps + function table."""
import os
import pickle
import sys


sys.path.insert(0, os.getcwd())
import real  # noqa (same dir)

from paal.tools import footprint


name, engine, out, units = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
orig = footprint._report


def report(pcs, maps, file_starts, functions, code):
    with open(out + '.pcs', 'wb') as f:
        pcs.tofile(f)
    with open(out + '.meta', 'wb') as f:
        pickle.dump({'maps': maps, 'file_starts': file_starts, 'functions': functions, 'units': units}, f)
    return orig(pcs, maps, file_starts, functions, code)


footprint._report = report
real.run_step(name, engine, out + '.json', units)
