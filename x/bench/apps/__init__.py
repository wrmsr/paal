"""
Application-level JIT benchmark harness and isolated framework workloads (Django, FastAPI, mixed).

Reproduces and extends the application benchmark setup (warmup/CPU trajectories, alternating paired steady-state
windows, call-event audits, and native SIGPROF sampling) in a structure designed for later integration into
`paal.tools.bench`.
"""
from .registry import APP_SPECS
from .registry import AppSpec
from .registry import get_app_spec
from .registry import list_app_specs
from .types import EngineOptions
from .types import PairedConfig
from .types import WarmupConfig
from .types import WorkloadUnit
