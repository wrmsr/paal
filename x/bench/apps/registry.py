"""Lazy registry of isolated application benchmarks (imports zero optional framework dependencies eagerly)."""
import importlib
import typing as ta

from .types import AppSpec
from .types import WorkloadUnit


##


APP_SPECS: ta.Mapping[str, AppSpec] = frozendict({
    'django:portal': AppSpec(
        name='django:portal',
        group='django',
        module='.django.portal',
        description='24-request Django 6.1.4 order portal (middleware, CBVs, templates, forms, JSON, 400/403/404)',
        aliases=('django', 'dj1'),
        requirements_package='.django',
        default_pair_window_s=0.7,
        default_limit_s=220.0,
        default_workers=3,
    ),
    'django:template': AppSpec(
        name='django:template',
        group='django',
        module='.django.template',
        description='Django 6.1.4 100x100 template rendering (pyperformance bm_django_template parity)',
        aliases=('template', 'tmpl1'),
        requirements_package='.django',
        default_pair_window_s=0.7,
        default_limit_s=120.0,
        default_workers=3,
    ),
    'fastapi:asgi': AppSpec(
        name='fastapi:asgi',
        group='fastapi',
        module='.fastapi.asgi',
        description='24-request FastAPI 0.170.1 direct-ASGI order API (async deps, Pydantic v2, 401/404/422)',
        aliases=('fastapi', 'fa1'),
        requirements_package='.fastapi',
        default_pair_window_s=0.7,
        default_limit_s=220.0,
        default_workers=3,
    ),
    'fastapi:http': AppSpec(
        name='fastapi:http',
        group='fastapi',
        module='.fastapi.http',
        description='FastAPI + Uvicorn + HTTPX loopback (2x150 concurrent GETs, separate client/server vCPUs)',
        aliases=('http', 'web1'),
        requirements_package='.fastapi',
        uses_server_vcpu=True,
        supports_single_thread_profile=False,
        default_pair_window_s=1.2,
        default_limit_s=280.0,
        default_workers=2,
        default_no_proxy=True,
    ),
    'mixed': AppSpec(
        name='mixed',
        group='mixed',
        module='.mixed',
        description='Six-library omcore mix in one VM (http_ping, sql_render, marshal, dataclasses, json_stream, cbor)',
        aliases=('mix1',),
        requirements_package=None,
        default_pair_window_s=0.7,
        default_limit_s=220.0,
        default_workers=3,
    ),
})


def _build_alias_map() -> ta.Mapping[str, str]:
    aliases: dict[str, str] = {}
    for canonical, spec in APP_SPECS.items():
        aliases[canonical] = canonical
        for alias in spec.aliases:
            aliases[alias] = canonical
    return frozendict(aliases)


_ALIASES: ta.Mapping[str, str] = _build_alias_map()


def list_app_specs() -> tuple[AppSpec, ...]:
    """Return all registered `AppSpec` descriptors in canonical order."""

    return tuple(APP_SPECS.values())


def get_app_spec(name: str) -> AppSpec:
    """Resolve a canonical app name or short alias (e.g. `'django'` -> `'django:portal'`)."""

    canonical = _ALIASES.get(name)
    if canonical is None:
        valid = ', '.join(sorted(APP_SPECS))
        raise KeyError(f'unknown app benchmark {name!r}; available: {valid}')
    return APP_SPECS[canonical]


def load_app_workloads(
        spec: AppSpec,
        *,
        server_mask: ta.Sequence[int] = (),
        restore_mask: ta.Sequence[int] = (),
) -> tuple[WorkloadUnit, ...]:
    """Lazily import `spec.module` and build its `WorkloadUnit` tuple."""

    mod = importlib.import_module(spec.module, __package__)
    units = mod.build_workloads(server_mask=server_mask, restore_mask=restore_mask)
    return tuple(units)
