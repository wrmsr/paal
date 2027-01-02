import json
import os
import pathlib
import subprocess
import sys

import pytest

from ... import autoload
from ...config import CONFIG_ENV_VAR
from ...config import Config
from ...config import VaultConfig
from .. import _autoload
from .. import cli


##


def _make_autoload_env(
        tmp_path: pathlib.Path,
        *,
        paal_config: str | None = None,
) -> dict[str, str]:
    start_dir = tmp_path / 'autoload_site'
    start_dir.mkdir(exist_ok=True)
    (start_dir / cli.START_DST_FILE_NAME).write_bytes(cli.read_start_bytes())
    (start_dir / 'sitecustomize.py').write_text(
        'import os, site\n'
        'site.addsitedir(os.path.dirname(__file__))\n',
        encoding='utf-8',
    )
    env = os.environ.copy()
    repo_root = str(pathlib.Path(__file__).resolve().parents[3])
    existing_pp = env.get('PYTHONPATH', '')
    env['PYTHONPATH'] = os.pathsep.join(p for p in (str(start_dir), repo_root, existing_pp) if p)
    if paal_config is None:
        env.pop(CONFIG_ENV_VAR, None)
    else:
        env[CONFIG_ENV_VAR] = paal_config
    return env


def test_read_config_defaults_and_json() -> None:
    assert autoload.read_config({}) == Config()
    assert autoload.read_config({CONFIG_ENV_VAR: ''}) == Config()
    assert autoload.read_config({CONFIG_ENV_VAR: '   '}) == Config()
    assert autoload.read_config({CONFIG_ENV_VAR: '{}'}) == Config()

    cfg = autoload.read_config({
        CONFIG_ENV_VAR: json.dumps({
            'engine': 'hir',
            'hookless': True,
            'direct_entries': False,
            'threshold': 4,
            'compile_workers': 2,
            'memory_model': 'relaxed',
            'self_accel': True,
            'self_packages': ['qbe', 'asm', 'cpy', 'mir', 'hir.vault'],
            'vault': {
                'enabled': True,
                'read_only': True,
                'compact_threshold': 8,
                'preload_self': True,
                'preload_modules': ['myapp', 'mylib.sub'],
                'preload_workers': 2,
            },
        }),
    })
    assert cfg == Config(
        engine='hir',
        hookless=True,
        direct_entries=False,
        threshold=4,
        compile_workers=2,
        memory_model='relaxed',
        self_accel=True,
        self_packages=('qbe', 'asm', 'cpy', 'mir', 'hir.vault'),
        vault=VaultConfig(
            enabled=True,
            read_only=True,
            compact_threshold=8,
            preload_self=True,
            preload_modules=('myapp', 'mylib.sub'),
            preload_workers=2,
        ),
    )

    assert autoload.read_config({CONFIG_ENV_VAR: json.dumps({'self_accel': 'prepack'})}) == Config(
        self_accel='prepack',
    )

    assert autoload.read_config({CONFIG_ENV_VAR: 'false'}) is None
    assert autoload.read_config({CONFIG_ENV_VAR: 'null'}) is None
    assert autoload.read_config({CONFIG_ENV_VAR: '0'}) is None

    with pytest.raises(KeyError):
        autoload.read_config({CONFIG_ENV_VAR: '{"unknown": 1}'})

    with pytest.raises(TypeError, match='expected a JSON object'):
        autoload.read_config({CONFIG_ENV_VAR: '[1, 2]'})

    with pytest.raises(json.JSONDecodeError):
        autoload.read_config({CONFIG_ENV_VAR: '{not-json'})


def test_invoked_module_parsing() -> None:
    invoked = _autoload._invoked_module
    assert invoked(['python', '-m', 'paal', 'script.py']) == 'paal'
    assert invoked(['python', '-mpaal', 'script.py']) == 'paal'
    assert invoked(['python', '-um', 'paal', 'script.py']) == 'paal'
    assert invoked(['python', '-u', '-X', 'dev', '-m', 'paal.mir.worker']) == 'paal.mir.worker'
    assert invoked(['python', '-Xdev', '-W', 'ignore', '-m', 'paal.cli']) == 'paal.cli'
    assert invoked(['python', '-m', 'paal.autoload', 'install']) == 'paal.autoload'
    assert invoked(['python', '-m', 'paal.autoload.cli', 'uninstall']) == 'paal.autoload.cli'
    assert invoked(['python', '-W', 'ignore', '-c', 'pass', '-m', 'paal']) is None
    assert invoked(['python', 'script.py', '-m', 'paal']) is None
    assert invoked(['python', '--', '-m', 'paal']) is None
    assert invoked(['python']) is None


def test_autoload_start_file_default_and_configured(tmp_path: pathlib.Path) -> None:
    snippet = (
        'import json, paal, paal._rt as rt\n'
        'from paal.runtime import _RUNTIME\n'
        'def hot(n):\n'
        '    s = 0\n'
        '    for i in range(n):\n'
        '        s += i\n'
        '    return s\n'
        'tot = sum(hot(30) for _ in range(25))\n'
        'eng = _RUNTIME.engine_name\n'
        'print(json.dumps({"installed": paal.is_installed(), "mode": rt.entry_mode(), "engine": eng, "tot": tot}))\n'
    )

    res_default = subprocess.run(
        [sys.executable, '-c', snippet],
        env=_make_autoload_env(tmp_path),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res_default.returncode == 0, res_default.stderr
    out_default = json.loads(res_default.stdout.strip())
    assert out_default == {'installed': True, 'mode': 'hook', 'engine': 'hir', 'tot': 25 * sum(range(30))}

    res_hl = subprocess.run(
        [sys.executable, '-c', snippet],
        env=_make_autoload_env(tmp_path, paal_config=json.dumps({'hookless': True, 'threshold': 2})),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res_hl.returncode == 0, res_hl.stderr
    out_hl = json.loads(res_hl.stdout.strip())
    assert out_hl == {'installed': True, 'mode': 'vectorcall', 'engine': 'hir', 'tot': 25 * sum(range(30))}

    mm_snippet = (
        'import json, paal\n'
        'from paal.engines import get_engine\n'
        'from paal.runtime import _RUNTIME\n'
        'print(json.dumps({\n'
        '    "installed": paal.is_installed(),\n'
        '    "session_mm": _RUNTIME.last_session_memory_model,\n'
        '    "eng_mm": getattr(get_engine("hir"), "memory_model", None),\n'
        '}))\n'
    )
    res_mm = subprocess.run(
        [sys.executable, '-c', mm_snippet],
        env=_make_autoload_env(tmp_path, paal_config=json.dumps({'memory_model': 'relaxed', 'threshold': 2})),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res_mm.returncode == 0, res_mm.stderr
    assert json.loads(res_mm.stdout.strip()) == {'installed': True, 'session_mm': 'relaxed', 'eng_mm': 'relaxed'}

    res_rote = subprocess.run(
        [sys.executable, '-c', snippet],
        env=_make_autoload_env(tmp_path, paal_config=json.dumps({'engine': 'rote', 'threshold': 2})),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res_rote.returncode == 0, res_rote.stderr
    out_rote = json.loads(res_rote.stdout.strip())
    assert out_rote == {'installed': True, 'mode': 'hook', 'engine': 'rote', 'tot': 25 * sum(range(30))}

    res_disabled = subprocess.run(
        [sys.executable, '-c', 'import json, paal; print(json.dumps({"installed": paal.is_installed()}))'],
        env=_make_autoload_env(tmp_path, paal_config='false'),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res_disabled.returncode == 0, res_disabled.stderr
    assert json.loads(res_disabled.stdout.strip()) == {'installed': False}


def test_autoload_with_compile_workers_and_cli_override(tmp_path: pathlib.Path) -> None:
    worker_snippet = (
        'import json, paal\n'
        'from paal.testing import wait_jit_idle\n'
        'def hot(n):\n'
        '    s = 0\n'
        '    for i in range(n):\n'
        '        s += i\n'
        '    return s\n'
        'tot = sum(hot(20) for _ in range(15))\n'
        'wait_jit_idle(timeout=90.0)\n'
        'print(json.dumps({"installed": paal.is_installed(), "tot": tot}))\n'
    )
    res_workers = subprocess.run(
        [sys.executable, '-c', worker_snippet],
        env=_make_autoload_env(tmp_path, paal_config=json.dumps({'compile_workers': 1, 'threshold': 2})),
        capture_output=True,
        text=True,
        check=False,
        timeout=180,
    )
    assert res_workers.returncode == 0, res_workers.stderr
    assert json.loads(res_workers.stdout.strip()) == {'installed': True, 'tot': 15 * sum(range(20))}

    res_cli = subprocess.run(
        [
            sys.executable,
            '-m',
            'paal',
            '--hookless',
            '-c',
            'import json, paal, paal._rt as rt; print(json.dumps({"installed": paal.is_installed(), "mode": rt.entry_mode()}))',  # noqa: E501
        ],
        env=_make_autoload_env(tmp_path),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res_cli.returncode == 0, res_cli.stderr
    assert json.loads(res_cli.stdout.strip()) == {'installed': True, 'mode': 'vectorcall'}


def test_autoload_does_not_import_cli(tmp_path: pathlib.Path) -> None:
    snippet = (
        'import json, sys\n'
        'print(json.dumps({\n'
        '    "autoload": "paal.autoload" in sys.modules,\n'
        '    "impl": "paal.autoload._autoload" in sys.modules,\n'
        '    "cli": "paal.autoload.cli" in sys.modules,\n'
        '    "argparse": "argparse" in sys.modules,\n'
        '}))\n'
    )
    for paal_config in (None, 'false'):
        res = subprocess.run(
            [sys.executable, '-c', snippet],
            env=_make_autoload_env(tmp_path, paal_config=paal_config),
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )
        assert res.returncode == 0, res.stderr
        assert json.loads(res.stdout.strip()) == {
            'autoload': True,
            'impl': True,
            'cli': False,
            'argparse': False,
        }


def test_autoload_skips_subinterpreters_cleanly(tmp_path: pathlib.Path) -> None:
    snippet = (
        'import concurrent.interpreters as ci, json, paal\n'
        'interp = ci.create()\n'
        'try:\n'
        '    sub_ok = interp.call(\n'
        '        lambda: (\n'
        '            "paal._rt" not in __import__("sys").modules,\n'
        '            sum(i * i for i in range(10)),\n'
        '        )\n'
        '    )\n'
        'finally:\n'
        '    interp.close()\n'
        'print(json.dumps({"main_installed": paal.is_installed(), "sub_no_rt": sub_ok[0], "sub_sum": sub_ok[1]}))\n'
    )
    res = subprocess.run(
        [sys.executable, '-c', snippet],
        env=_make_autoload_env(tmp_path),
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res.returncode == 0, res.stderr
    assert res.stderr == '', res.stderr
    assert json.loads(res.stdout.strip()) == {
        'main_installed': True,
        'sub_no_rt': True,
        'sub_sum': sum(i * i for i in range(10)),
    }
