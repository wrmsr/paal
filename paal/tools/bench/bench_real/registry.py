"""Real programs are loaded individually so listing suites never imports their optional dependencies."""
import dataclasses as dc
import importlib
import importlib.util
import typing as ta


##


@dc.dataclass(frozen=True, slots=True)
class WorkloadModule:
    name: str

    def load(self) -> ta.Callable[[int], ta.Any]:
        module = importlib.import_module(f'.workloads.{self.name}', __package__)
        # Build inputs before install and timing. Stateless workloads expose work directly.
        if hasattr(module, 'make_work'):
            return module.make_work()
        return module.work


def _available(package: str) -> bool:
    try:
        return importlib.util.find_spec(package) is not None
    except (ImportError, ValueError):
        return False


def _workloads() -> ta.Mapping[str, tuple[WorkloadModule, int]]:
    if not _available('omcore'):
        return frozendict()
    sizes = {
        'marshal': 60,
        'json_stream': 3,
        'sql_render': 20,
        'http_sha1': 1,
        'dataclasses': 12,
        'docwrap': 12,
        'abnf': 4,
        'jmespath': 8,
        'jq': 4,
        'btreeseq': 2,
        'btreemap': 2,
        'cbor': 6,
        'goyaml': 4,
        'reflect': 1,
    }
    if _available('x'):
        sizes = {'http_ping': 30, **sizes}
    if _available('omdev'):
        sizes.update(minitui_pdcmark=1, minitui=2, qr=3)
    if _available('omxtra'):
        sizes.update(astvm=1)
    return frozendict({name: (WorkloadModule(name), units) for name, units in sizes.items()})


REAL_WORKLOADS = _workloads()

# Excluded from default `bench real` runs (still runnable explicitly via `bench real <name>`):
# `astvm` executes 462 unique functions including 13 KB AST dispatchers (up to ~460 KB machine code / ~18s per
# single-threaded un-jitted QBE compile), taking ~18-19 min to settle on 1 compile worker.
DEFAULT_EXCLUDED_REAL_WORKLOADS: frozenset[str] = frozenset({'astvm'})
