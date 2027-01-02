import json
import os
import pathlib
import subprocess
import sys

import pytest

from .. import Config
from .. import VaultConfig
from .. import cli
from .. import install_from_config
from ..utils import dataclasses as dc
from ..utils import marshal as msh


##


def _run_cli(
        *args: str,
        cwd: pathlib.Path | None = None,
        env: dict[str, str] | None = None,
        timeout: int = 180,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, '-m', 'paal', *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
    )


def test_cli_help_and_validation() -> None:
    res = _run_cli('--help')
    assert res.returncode == 0, res.stderr
    assert '--hir' in res.stdout
    assert '--rote' in res.stdout
    assert '--hookless' in res.stdout
    assert '--self-packages' in res.stdout
    assert '--vault-preload-self' in res.stdout
    assert '--vault-adaptive-self' in res.stdout
    assert '--vault-preload-modules' in res.stdout
    assert '--vault-preload-workers' in res.stdout
    assert '--vault-shared-read-only' in res.stdout
    assert '--vault-reloc-worker' in res.stdout
    assert '--vault-worker-preload' in res.stdout
    assert '--vault-lazy-compiler' in res.stdout

    res_missing = _run_cli('--hir')
    assert res_missing.returncode == 2
    assert 'target is required' in res_missing.stderr

    res_bad = _run_cli('--rote', '--hookless', '-c', 'pass')
    assert res_bad.returncode == 2
    assert '--hookless' in res_bad.stderr

    res_conflict = _run_cli('--hir', '--rote', '-c', 'pass')
    assert res_conflict.returncode == 2

    res_vault_rote = _run_cli('--rote', '--vault', '-c', 'pass')
    assert res_vault_rote.returncode == 2
    assert '--vault' in res_vault_rote.stderr

    res_sp_rote = _run_cli('--rote', '--self-packages', 'qbe,hir.vault', '-c', 'pass')
    assert res_sp_rote.returncode == 2
    assert '--self-packages' in res_sp_rote.stderr

    res_sp_bad = _run_cli('--self-packages', '123bad', '-c', 'pass')
    assert res_sp_bad.returncode == 2

    res_vpw_bad = _run_cli('--vault-preload-workers', '0', '-c', 'pass')
    assert res_vpw_bad.returncode == 2
    assert '--vault-preload-workers' in res_vpw_bad.stderr

    res_mm_rote = _run_cli('--rote', '--memory-model', 'relaxed', '-c', 'pass')
    assert res_mm_rote.returncode == 2
    assert '--memory-model' in res_mm_rote.stderr

    res_mm_bad = _run_cli('--memory-model', 'bogus', '-c', 'pass')
    assert res_mm_bad.returncode == 2

    parsed_mm = cli.parse_args(['--memory-model', 'relaxed', '-c', 'pass'])
    assert parsed_mm.config.memory_model == 'relaxed'

    parsed_mm_s = cli.parse_args(['--memory-model', 'strict', '-c', 'pass'])
    assert parsed_mm_s.config.memory_model == 'strict'

    parsed_vault = cli.parse_args([
        '--vault-dir', 'var/paal_v', '--vault-read-only', '--vault-no-compact', '-c', 'pass',
    ])
    assert parsed_vault.config.vault is not None
    assert parsed_vault.config.vault.enabled is True
    assert parsed_vault.config.vault.cache_dir == 'var/paal_v'
    assert parsed_vault.config.vault.read_only is True
    assert parsed_vault.config.vault.auto_compact is False

    parsed_no_vault = cli.parse_args(['--no-vault', '-c', 'pass'])
    assert parsed_no_vault.config.vault is not None
    assert parsed_no_vault.config.vault.enabled is False

    parsed_sa_vault = cli.parse_args([
        '--self-accel',
        '--self-packages', 'paal.qbe, hir.vault, qbe',
        '--vault-dir', 'var/paal_v',
        '--vault-preload-self',
        '--vault-adaptive-self',
        '--vault-preload-modules', 'app, pkg.sub',
        '--vault-preload-workers', '4',
        '-c', 'pass',
    ])
    assert parsed_sa_vault.config.self_accel == 'dynamic'
    assert parsed_sa_vault.config.self_packages == ('qbe', 'hir.vault')
    assert parsed_sa_vault.config.vault is not None
    assert parsed_sa_vault.config.vault.enabled is True
    assert parsed_sa_vault.config.vault.cache_dir == 'var/paal_v'
    assert parsed_sa_vault.config.vault.preload_self is True
    assert parsed_sa_vault.config.vault.adaptive_self is True
    assert parsed_sa_vault.config.vault.preload_modules == ('app', 'pkg.sub')
    assert parsed_sa_vault.config.vault.preload_workers == 4

    parsed_preload_only = cli.parse_args(['--vault-preload-self', '-c', 'pass'])
    assert parsed_preload_only.config.vault is not None
    assert parsed_preload_only.config.vault.enabled is True
    assert parsed_preload_only.config.vault.preload_self is True
    assert parsed_preload_only.config.vault.adaptive_self is False
    assert parsed_preload_only.config.vault.shared_cache_dir is None
    assert parsed_preload_only.config.vault.use_bundled is True

    parsed_shared = cli.parse_args([
        '--vault-shared-dir', 'var/paal_shared', '--vault-shared-read-only', '--no-vault-bundled', '-c', 'pass',
    ])
    assert parsed_shared.config.vault is not None
    assert parsed_shared.config.vault.enabled is True
    assert parsed_shared.config.vault.shared_cache_dir == 'var/paal_shared'
    assert parsed_shared.config.vault.shared_cache_read_only is True
    assert parsed_shared.config.vault.use_bundled is False

    parsed_rw = cli.parse_args([
        '--vault-reloc-worker', '--vault-worker-preload', '--vault-preload-self', '-c', 'pass',
    ])
    assert parsed_rw.config.vault is not None
    assert parsed_rw.config.vault.enabled is True
    assert parsed_rw.config.vault.use_reloc_worker is True
    assert parsed_rw.config.vault.worker_preload_cache is True
    assert parsed_rw.config.vault.lazy_compiler is None
    assert parsed_rw.config.vault.effective_lazy_compiler is True

    parsed_rw_eager = cli.parse_args(['--vault-reloc-worker', '--no-vault-lazy-compiler', '-c', 'pass'])
    assert parsed_rw_eager.config.vault is not None
    assert parsed_rw_eager.config.vault.use_reloc_worker is True
    assert parsed_rw_eager.config.vault.lazy_compiler is False
    assert parsed_rw_eager.config.vault.effective_lazy_compiler is False

    parsed_lazy = cli.parse_args(['--vault-lazy-compiler', '-c', 'pass'])
    assert parsed_lazy.config.vault is not None
    assert parsed_lazy.config.vault.use_reloc_worker is False
    assert parsed_lazy.config.vault.lazy_compiler is True
    assert parsed_lazy.config.vault.effective_lazy_compiler is True

    res_rw_rote = _run_cli('--rote', '--vault-reloc-worker', '-c', 'pass')
    assert res_rw_rote.returncode == 2
    assert '--vault' in res_rw_rote.stderr

    parsed_sa_prepack = cli.parse_args(['--self-accel=prepack', 'app.py', '--arg'])
    assert parsed_sa_prepack.config.self_accel == 'prepack'
    assert parsed_sa_prepack.target == cli.Target(kind='script', value='app.py', args=('--arg',))

    parsed_sa_space = cli.parse_args(['--self-accel', 'prepack', 'app.py'])
    assert parsed_sa_space.config.self_accel == 'prepack'
    assert parsed_sa_space.target == cli.Target(kind='script', value='app.py')

    parsed_sa_bare_script = cli.parse_args(['--self-accel', 'app.py'])
    assert parsed_sa_bare_script.config.self_accel == 'dynamic'
    assert parsed_sa_bare_script.target == cli.Target(kind='script', value='app.py')

    parsed_sa_off = cli.parse_args(['--self-accel', 'off', '-c', 'pass'])
    assert parsed_sa_off.config.self_accel == 'off'

    parsed_ro_off = cli.parse_args(['--no-vault-read-only', '-c', 'pass'])
    assert parsed_ro_off.config.vault is not None
    assert parsed_ro_off.config.vault.enabled is True
    assert parsed_ro_off.config.vault.read_only is False

    res_prepack_no_vault = _run_cli('--self-accel=prepack', '--no-vault', '-c', 'pass')
    assert res_prepack_no_vault.returncode == 2
    assert 'prepack' in res_prepack_no_vault.stderr

    res_prepack_adapt = _run_cli('--self-accel=prepack', '--vault-adaptive-self', '-c', 'pass')
    assert res_prepack_adapt.returncode == 2
    assert 'adaptive' in res_prepack_adapt.stderr


def test_cli_command_c_with_args_and_jit() -> None:
    code = (
        'import json, sys, paal\n'
        'def hot(n):\n'
        '    s = 0\n'
        '    for i in range(n):\n'
        '        s += i\n'
        '    return s\n'
        'tot = sum(hot(50) for _ in range(30))\n'
        'print(json.dumps({"name": __name__, "argv": sys.argv, "installed": paal.is_installed(), "tot": tot}))\n'
    )
    res = _run_cli('--hir', '--threshold', '2', '-c', code, '--help', '-m', 'not_a_mod', 'val')
    assert res.returncode == 0, res.stderr
    out = json.loads(res.stdout.strip())
    assert out['name'] == '__main__'
    assert out['argv'] == ['-c', '--help', '-m', 'not_a_mod', 'val']
    assert out['installed'] is True
    assert out['tot'] == 30 * sum(range(50))


def test_cli_hookless_and_rote_engines() -> None:
    snippet = 'import paal, paal._rt as rt; print(paal.is_installed(), rt.entry_mode())'

    res_hl = _run_cli('--hir', '--hookless', '-c', snippet)
    assert res_hl.returncode == 0, res_hl.stderr
    assert res_hl.stdout.strip() == 'True vectorcall'

    res_rote = _run_cli('--rote', '-c', snippet)
    assert res_rote.returncode == 0, res_rote.stderr
    assert res_rote.stdout.strip() == 'True hook'


def test_cli_script_path_and_sys_path(tmp_path: pathlib.Path) -> None:
    helper = tmp_path / 'local_helper_mod.py'
    helper.write_text('VALUE = 42\n', encoding='utf-8')
    script = tmp_path / 'sample.py'
    script.write_text(
        'import json, sys, paal, local_helper_mod\n'
        'print(json.dumps({"name": __name__, "argv": sys.argv, "val": local_helper_mod.VALUE, '
        '"installed": paal.is_installed()}))\n',
        encoding='utf-8',
    )

    res = _run_cli('--hir', str(script), '--help', '-c', 'ignored', 'arg1')
    assert res.returncode == 0, res.stderr
    out = json.loads(res.stdout.strip())
    assert out['name'] == '__main__'
    assert out['argv'] == [str(script), '--help', '-c', 'ignored', 'arg1']
    assert out['val'] == 42
    assert out['installed'] is True


def test_cli_module_m_and_exit_code(tmp_path: pathlib.Path) -> None:
    mod = tmp_path / 'paal_cli_test_mod.py'
    mod.write_text(
        'import json, sys, paal\n'
        'print(json.dumps({"name": __name__, "argv": sys.argv, "installed": paal.is_installed()}))\n'
        'if "--exit" in sys.argv:\n'
        '    sys.exit(int(sys.argv[sys.argv.index("--exit") + 1]))\n',
        encoding='utf-8',
    )
    env = os.environ.copy()
    existing_pp = env.get('PYTHONPATH', '')
    repo_root = str(pathlib.Path(__file__).resolve().parents[2])
    env['PYTHONPATH'] = os.pathsep.join(p for p in (str(tmp_path), repo_root, existing_pp) if p)

    res = _run_cli('--hir', '-m', 'paal_cli_test_mod', '--help', '--exit', '7', env=env)
    assert res.returncode == 7, (res.returncode, res.stderr)
    out = json.loads(res.stdout.strip())
    assert out['name'] == '__main__'
    assert out['argv'][0].endswith('paal_cli_test_mod.py')
    assert out['argv'][1:] == ['--help', '--exit', '7']
    assert out['installed'] is True


def test_cli_double_dash_script_name(tmp_path: pathlib.Path) -> None:
    dash_script = tmp_path / '-weird.py'
    dash_script.write_text('import sys; print(sys.argv)\n', encoding='utf-8')
    res = _run_cli('--hir', '--', str(dash_script), 'a', 'b')
    assert res.returncode == 0, res.stderr
    assert str(dash_script) in res.stdout and "'a', 'b'" in res.stdout


def test_config_dataclass_and_marshaling() -> None:
    cfg = Config()
    assert cfg.engine is None
    assert cfg.hookless is None
    assert cfg.direct_entries is None
    assert cfg.threshold is None
    assert cfg.compile_workers is None
    assert callable(install_from_config)

    with pytest.raises(TypeError):
        Config('hir')  # type: ignore[call-arg]

    with pytest.raises(dc.FrozenInstanceError):
        cfg.threshold = 5  # type: ignore[misc]

    full = Config(
        engine='hir',
        hookless=True,
        direct_entries=False,
        threshold=5,
        compile_workers=2,
        self_accel=True,
        self_packages=('qbe', 'asm', 'hir.vault'),
        vault=VaultConfig(
            enabled=True,
            preload_self=True,
            preload_modules=('app',),
            preload_workers=2,
        ),
    )
    raw = msh.marshal(full)
    u_full: Config = msh.unmarshal(raw, Config)
    u_empty: Config = msh.unmarshal({}, Config)
    u_partial: Config = msh.unmarshal({'threshold': 7}, Config)
    u_prepack: Config = msh.unmarshal({'self_accel': 'prepack'}, Config)
    assert u_full == full
    assert u_empty == Config()
    assert u_partial == Config(threshold=7)
    assert u_prepack == Config(self_accel='prepack')


def test_cli_parse_config_and_args() -> None:
    assert cli.parse_config_args([]) == Config()
    parsed_cfg = cli.parse_config_args([
        '--hir', '--hookless', '--no-direct-entries', '--threshold', '3', '--compile-workers', '2',
    ])
    assert parsed_cfg == Config(
        engine='hir',
        hookless=True,
        direct_entries=False,
        threshold=3,
        compile_workers=2,
    )
    assert cli.parse_config_args(['--rote']) == Config(engine='rote')

    parsed = cli.parse_args(['--threshold', '4', '-c', 'print(1)', '--extra'])
    assert parsed.config == Config(threshold=4)
    assert parsed.target == cli.Target(kind='command', value='print(1)', args=('--extra',))

    with pytest.raises(SystemExit) as exc:
        cli.parse_config_args(['--rote', '--direct-entries'])
    assert exc.value.code == 2


def test_install_from_config_subprocess() -> None:
    code = (
        'import json, paal, paal._rt as rt\n'
        'paal.install_from_config(paal.Config())\n'
        'default_state = (paal.is_installed(), rt.entry_mode())\n'
        'paal.shutdown()\n'
        'paal.install_from_config(paal.Config(engine="hir", hookless=True, direct_entries=False, threshold=3))\n'
        'hl_state = (paal.is_installed(), rt.entry_mode())\n'
        'paal.shutdown()\n'
        'paal.install_from_config(paal.Config(engine="rote"))\n'
        'rote_state = (paal.is_installed(), rt.entry_mode())\n'
        'paal.shutdown()\n'
        'bad = False\n'
        'try:\n'
        '    paal.install_from_config(paal.Config(engine="rote", hookless=True))\n'
        'except ValueError:\n'
        '    bad = True\n'
        'print(json.dumps({"default": default_state, "hl": hl_state, "rote": rote_state, "bad": bad}))\n'
    )
    res = subprocess.run(
        [sys.executable, '-c', code],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res.returncode == 0, res.stderr
    out = json.loads(res.stdout.strip())
    assert out['default'] == [True, 'hook']
    assert out['hl'] == [True, 'vectorcall']
    assert out['rote'] == [True, 'hook']
    assert out['bad'] is True


def test_cli_vault_dir_train_and_reload(tmp_path: pathlib.Path) -> None:
    vdir = tmp_path / 'vcache'
    script = tmp_path / 'vwork.py'
    script.write_text(
        'import json, paal\n'
        'from paal.testing import wait_jit_idle\n'
        'def hot(n):\n'
        '    s = 0\n'
        '    for i in range(n):\n'
        '        s += i * 2 + 1\n'
        '    return s\n'
        'for _ in range(5):\n'
        '    for _ in range(15):\n'
        '        val = hot(30)\n'
        '    wait_jit_idle(timeout=90.0)\n'
        'md = paal.get_compiled_metadata(hot.__code__) or {}\n'
        'print(json.dumps({"val": val, "from_cache": bool(md.get("from_disk_cache"))}))\n',
        encoding='utf-8',
    )

    r1 = _run_cli('--threshold', '2', '--vault-dir', str(vdir), str(script))
    assert r1.returncode == 0, r1.stderr
    o1 = json.loads(r1.stdout.strip())
    assert o1['val'] == sum(i * 2 + 1 for i in range(30))
    assert o1['from_cache'] is False

    r2 = _run_cli('--threshold', '2', '--vault-dir', str(vdir), '--vault-read-only', str(script))
    assert r2.returncode == 0, r2.stderr
    o2 = json.loads(r2.stdout.strip())
    assert o2['val'] == o1['val']
    assert o2['from_cache'] is True

    r3 = _run_cli(
        '--threshold', '2',
        '--vault-dir', str(vdir),
        '--vault-read-only',
        '--vault-reloc-worker',
        '--vault-worker-preload',
        '--no-vault-bundled',
        str(script),
    )
    assert r3.returncode == 0, r3.stderr
    o3 = json.loads(r3.stdout.strip())
    assert o3['val'] == o1['val']
    assert o3['from_cache'] is True


def test_cli_memory_model_flag() -> None:
    snippet = (
        'import json, paal\n'
        'from paal.engines import get_engine\n'
        'from paal.runtime import _RUNTIME\n'
        'print(json.dumps({\n'
        '    "installed": paal.is_installed(),\n'
        '    "session_mm": _RUNTIME.last_session_memory_model,\n'
        '    "eng_mm": getattr(get_engine("hir"), "memory_model", None),\n'
        '}))\n'
    )
    res_def = _run_cli('-c', snippet)
    assert res_def.returncode == 0, res_def.stderr
    assert json.loads(res_def.stdout.strip()) == {'installed': True, 'session_mm': 'strict', 'eng_mm': 'strict'}

    res_rel = _run_cli('--memory-model', 'relaxed', '-c', snippet)
    assert res_rel.returncode == 0, res_rel.stderr
    assert json.loads(res_rel.stdout.strip()) == {'installed': True, 'session_mm': 'relaxed', 'eng_mm': 'relaxed'}

    res_str = _run_cli('--memory-model', 'strict', '-c', snippet)
    assert res_str.returncode == 0, res_str.stderr
    assert json.loads(res_str.stdout.strip()) == {'installed': True, 'session_mm': 'strict', 'eng_mm': 'strict'}
