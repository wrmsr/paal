"""Isolated per-app virtualenv setup and subprocess environment construction."""
import hashlib
import importlib.resources
import os
import shutil
import subprocess
import sys
import typing as ta

from .types import AppSpec


##


_DEFAULT_VENV_ROOT_NAME = '.venv-bench-apps'
_STAMP_FILENAME = '.paal-bench-apps-stamp'


def find_repo_root(start_dir: str | None = None) -> str:
    """Locate the repository root containing `paal/` and `pyproject.toml`."""

    cur = os.path.abspath(start_dir or os.getcwd())
    while True:
        if os.path.isfile(os.path.join(cur, 'pyproject.toml')) and os.path.isdir(os.path.join(cur, 'paal')):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return os.path.abspath(start_dir or os.getcwd())
        cur = parent


def default_venv_root(repo_root: str | None = None) -> str:
    """Default gitignored root directory for isolated app benchmark virtualenvs."""

    root = repo_root or find_repo_root()
    return os.path.join(root, _DEFAULT_VENV_ROOT_NAME)


def read_requirements_text(requirements_package: str) -> str:
    """Load `requirements.txt` for a relative subpackage (e.g. `'.django'`) via `importlib.resources`."""

    pkg_name = f'{__package__}{requirements_package}' if requirements_package.startswith('.') else requirements_package
    return importlib.resources.files(pkg_name).joinpath('requirements.txt').read_text(encoding='utf-8')


def requirements_stamp(base_python: str, req_text: str) -> str:
    """Compute a content+interpreter stamp for an isolated app venv."""

    h = hashlib.sha256()
    h.update(os.path.realpath(base_python).encode('utf-8'))
    h.update(b'\0')
    h.update(sys.version.encode('utf-8'))
    h.update(b'\0')
    h.update(req_text.encode('utf-8'))
    return h.hexdigest()[:24]


def venv_dir_for_spec(spec: AppSpec, *, venv_root: str | None = None) -> str | None:
    """Return the isolated venv path for `spec`, or `None` if it uses the current repo venv."""

    if spec.requirements_package is None:
        return None
    root = venv_root or default_venv_root()
    return os.path.join(root, spec.group)


def venv_python_path(venv_dir: str) -> str:
    return os.path.join(venv_dir, 'bin', 'python')


def is_venv_ready(
        spec: AppSpec,
        *,
        venv_root: str | None = None,
        base_python: str | None = None,
) -> bool:
    """Return True if the app's isolated venv exists and matches its `requirements.txt` + interpreter."""

    vdir = venv_dir_for_spec(spec, venv_root=venv_root)
    if vdir is None:
        return True
    py = venv_python_path(vdir)
    stamp_path = os.path.join(vdir, _STAMP_FILENAME)
    if not (os.path.isfile(py) and os.path.isfile(stamp_path)):
        return False
    req_pkg = spec.requirements_package
    if req_pkg is None:
        return True
    expected = requirements_stamp(base_python or sys.executable, read_requirements_text(req_pkg))
    try:
        with open(stamp_path, encoding='utf-8') as f:
            return f.read().strip() == expected
    except OSError:
        return False


def ensure_app_venv(
        spec: AppSpec,
        *,
        venv_root: str | None = None,
        base_python: str | None = None,
        force: bool = False,
        only_binary: bool = True,
        timeout_s: float = 300.0,
) -> str:
    """Create (or verify) the isolated virtualenv for `spec` and return its Python executable path."""

    base = os.path.realpath(base_python or sys.executable)
    vdir = venv_dir_for_spec(spec, venv_root=venv_root)
    if vdir is None or spec.requirements_package is None:
        return sys.executable

    req_text = read_requirements_text(spec.requirements_package)
    stamp = requirements_stamp(base, req_text)
    py = venv_python_path(vdir)
    stamp_path = os.path.join(vdir, _STAMP_FILENAME)

    if not force and os.path.isfile(py) and os.path.isfile(stamp_path):
        try:
            with open(stamp_path, encoding='utf-8') as f:
                if f.read().strip() == stamp:
                    return py
        except OSError:
            pass

    if force and os.path.isdir(vdir):
        shutil.rmtree(vdir)

    os.makedirs(os.path.dirname(vdir), exist_ok=True)
    uv = shutil.which('uv')

    print(f'[setup] preparing {spec.group} venv at {vdir} ({base})', file=sys.stderr, flush=True)
    if not os.path.isfile(py):
        if uv is not None:
            subprocess.run(
                [uv, 'venv', '--python', base, '--seed', vdir],
                check=True,
                timeout=timeout_s,
            )
        else:
            subprocess.run(
                [base, '-m', 'venv', vdir],
                check=True,
                timeout=timeout_s,
            )

    req_lines = [line.strip() for line in req_text.splitlines() if line.strip() and not line.strip().startswith('#')]
    if req_lines:
        if uv is not None:
            cmd = [uv, 'pip', 'install', '--python', py]
            if only_binary:
                cmd.append('--only-binary=:all:')
            cmd.extend(req_lines)
        else:
            cmd = [py, '-m', 'pip', 'install']
            if only_binary:
                cmd.append('--only-binary=:all:')
            cmd.extend(req_lines)
        subprocess.run(cmd, check=True, timeout=timeout_s)

    with open(stamp_path, 'w', encoding='utf-8') as f:
        f.write(stamp + '\n')
    return py


def build_subprocess_env(
        *,
        repo_root: str | None = None,
        hash_seed: str = '0',
        no_proxy: bool = False,
        extra: ta.Mapping[str, str] | None = None,
) -> dict[str, str]:
    """Build a clean subprocess environment ensuring `repo_root` leads `PYTHONPATH`."""

    root = repo_root or find_repo_root()
    env = dict(os.environ)
    existing = env.get('PYTHONPATH', '')
    parts = [p for p in existing.split(os.pathsep) if p and os.path.abspath(p) != root]
    env['PYTHONPATH'] = os.pathsep.join([root, *parts])
    if hash_seed:
        env['PYTHONHASHSEED'] = hash_seed
    if no_proxy:
        for key in ('HTTP_PROXY', 'HTTPS_PROXY', 'ALL_PROXY', 'http_proxy', 'https_proxy', 'all_proxy'):
            env.pop(key, None)
        env['NO_PROXY'] = 'localhost,127.0.0.1'
    if extra:
        env.update(extra)
    return env
