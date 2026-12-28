"""
Django 6.1.4 100x100 template rendering benchmark (`tmpl1`, pyperformance `bm_django_template` parity).
"""
import typing as ta

from ..types import WorkloadUnit


##


def build_workloads(
        *,
        server_mask: ta.Sequence[int] = (),
        restore_mask: ta.Sequence[int] = (),
) -> tuple[WorkloadUnit, ...]:
    import django  # type: ignore[import-not-found]  # noqa: PLC0415
    import django.conf  # type: ignore[import-not-found]  # noqa: PLC0415
    from benchmarks.bm_django_template import run_benchmark as bm  # type: ignore[import-not-found]  # noqa: PLC0415

    if not django.conf.settings.configured:
        django.conf.settings.configure(
            TEMPLATES=[{'BACKEND': 'django.template.backends.django.DjangoTemplates'}],
        )
    django.setup()

    captured: list[tuple[str, ta.Callable[[ta.Any], ta.Any], ta.Any]] = []

    class _Capture:
        def bench_func(self, label: str, fn: ta.Callable[[ta.Any], ta.Any], arg: ta.Any) -> None:
            captured.append((label, fn, arg))

    bm.bench_django_template(_Capture(), bm.DEFAULT_SIZE)
    if not captured:
        raise RuntimeError('bm_django_template did not register a benchmark function')
    label, fn, arg = captured[0]
    return (
        WorkloadUnit(
            label=label,
            fn=fn,
            arg=arg,
            units=1,
        ),
    )


def _main() -> None:
    units = build_workloads()
    unit = units[0]
    first = unit.fn(unit.arg)
    second = unit.fn(unit.arg)
    if first != second:
        raise RuntimeError('non-deterministic Django template render')
    print(f'django:template ok ({len(first)} chars)')


if __name__ == '__main__':
    _main()
