import json
import os
import pathlib
import subprocess
import sys


##


def _run_cli(
        *args: str,
        cwd: pathlib.Path | None = None,
        env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, '-m', 'paal', *args],
        cwd=cwd,
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )


def test_cli_help_and_validation() -> None:
    res = _run_cli('--help')
    assert res.returncode == 0, res.stderr
    assert '--hir' in res.stdout
    assert '--rote' in res.stdout
    assert '--hookless' in res.stdout

    res_missing = _run_cli('--hir')
    assert res_missing.returncode == 2
    assert 'target is required' in res_missing.stderr

    res_bad = _run_cli('--rote', '--hookless', '-c', 'pass')
    assert res_bad.returncode == 2
    assert '--hookless' in res_bad.stderr

    res_conflict = _run_cli('--hir', '--rote', '-c', 'pass')
    assert res_conflict.returncode == 2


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
