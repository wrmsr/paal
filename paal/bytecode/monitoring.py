"""
Monitoring/instrumentation detection shared by `paal.runtime`, `paal.hookless`, and `paal.bytecode.decoding`.

Kept dependency-free (only `sys` and `types`) so `import paal` and hookless `paal.install()` never eagerly import
`paal.bytecode.decoding` or `paal.opinfo`.
"""
import sys
import types


##


# monitoring events that are paal's own, by tool id (paal.hookless): no reason to refuse a code object
OWN_MONITORING: dict[int, int] = {}


def is_instrumented(code: types.CodeType) -> bool:
    if sys.gettrace() is not None or sys.getprofile() is not None:
        return True
    mon = sys.monitoring
    try:
        for tool in range(6):  # the six reserved monitoring tool ids
            if (mon.get_events(tool) & ~OWN_MONITORING.get(tool, 0)) or mon.get_local_events(tool, code):
                return True
    except (ValueError, TypeError):  # be conservative if the API surprises us
        return True
    return False
