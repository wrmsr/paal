"""Six-library `omcore` application mix (`mix1`) running all six components in one VM."""
import typing as ta

from paal.tools.bench import bench

from .types import WorkloadUnit


##


MIXED_NAMES: tuple[str, ...] = (
    'http_ping',
    'sql_render',
    'marshal',
    'dataclasses',
    'json_stream',
    'cbor',
)


def build_workloads(
        *,
        server_mask: ta.Sequence[int] = (),
        restore_mask: ta.Sequence[int] = (),
) -> tuple[WorkloadUnit, ...]:
    real_suite = bench.SUITES['real']
    out: list[WorkloadUnit] = []
    for name in MIXED_NAMES:
        if name not in real_suite:
            raise RuntimeError(f'missing real workload {name!r} (is omcore installed in this venv?)')
        fn, arg = bench._make(*real_suite[name])  # noqa: SLF001
        out.append(
            WorkloadUnit(
                label=name,
                fn=fn,
                arg=arg,
                units=arg if type(arg) is int else 1,
            ),
        )
    return tuple(out)


def _main() -> None:
    units = build_workloads()
    for unit in units:
        first = unit.fn(unit.arg)
        second = unit.fn(unit.arg)
        if first != second:
            raise RuntimeError(f'non-deterministic mixed component: {unit.label}')
    print(f'mixed ok ({len(units)} components)')


if __name__ == '__main__':
    _main()
