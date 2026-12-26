"""
PEP 829 `.start` entrypoint for `paal-autoload`.

Reads an optional JSON `Config` from `PAAL_CONFIG` (defaulting to `Config()` when unset or empty; `false`, `null`, or
`0` disables autoload) and installs the JIT before user code runs.
"""
import atexit
import json
import os
import sys
import typing as ta

from ..config import CONFIG_ENV_VAR
from ..config import Config
lazy from .. import api
lazy from ..utils import marshal as msh


##


_ROOT_PKG = __name__.partition('.')[0]

_SKIP_MODULES = frozenset({
    _ROOT_PKG,
    f'{_ROOT_PKG}.__main__',
    f'{_ROOT_PKG}.autoload',
    f'{_ROOT_PKG}.autoload.__main__',
    f'{_ROOT_PKG}.autoload.cli',
    f'{_ROOT_PKG}.cli',
    f'{_ROOT_PKG}.hir.vault',
    f'{_ROOT_PKG}.hir.vault.__main__',
    f'{_ROOT_PKG}.hir.vault.bundle',
    f'{_ROOT_PKG}.hir.vault.cli',
    f'{_ROOT_PKG}.hir.vault.worker',
    f'{_ROOT_PKG}.mir.worker',
})


def _invoked_module(orig_argv: ta.Sequence[str]) -> str | None:
    i = 1
    n = len(orig_argv)
    while i < n:
        arg = orig_argv[i]
        if arg in ('-', '--') or not arg.startswith('-'):
            return None
        if arg.startswith('--'):
            i += 2 if arg == '--check-hash-based-pycs' else 1
            continue
        j = 1
        consumed_next = False
        while j < len(arg):
            ch = arg[j]
            if ch == 'c':
                return None
            if ch == 'm':
                rest = arg[j + 1:]
                if rest:
                    return rest
                return orig_argv[i + 1] if i + 1 < n else None
            if ch in ('W', 'X'):
                if j + 1 == len(arg):
                    consumed_next = True
                break
            j += 1
        i += 2 if consumed_next else 1
    return None


def read_config(environ: ta.Mapping[str, str] | None = None) -> Config | None:
    env = os.environ if environ is None else environ
    raw = env.get(CONFIG_ENV_VAR)
    if raw is None or not raw.strip():
        return Config()
    data = json.loads(raw)
    if data is None or data is False or (type(data) is int and data == 0):
        return None
    if not isinstance(data, dict):
        raise TypeError(f'{CONFIG_ENV_VAR}: expected a JSON object, got {raw!r}')
    return msh.unmarshal(data, Config)


def _shutdown_at_exit() -> None:
    try:
        api.shutdown()
    except Exception:  # noqa: BLE001, S110
        pass


def _is_subinterpreter() -> bool:
    try:
        import _interpreters  # noqa: PLC0415

        return bool(_interpreters.get_current() != _interpreters.get_main())
    except Exception:  # noqa: BLE001
        return False


def do_autoload() -> None:
    if _is_subinterpreter():
        return
    if _invoked_module(sys.orig_argv) in _SKIP_MODULES:
        return
    cfg = read_config()
    if cfg is None:
        return
    api.install_from_config(cfg)
    atexit.register(_shutdown_at_exit)
