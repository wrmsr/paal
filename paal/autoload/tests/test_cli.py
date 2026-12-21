import json
import os
import pathlib
import subprocess
import sys

import pytest

from .. import cli


##


def _repo_root() -> pathlib.Path:
    return pathlib.Path(__file__).resolve().parents[3]


def test_start_file_and_root_package_symlink() -> None:
    root = _repo_root()
    tree_start = root / 'paal' / 'autoload' / 'autoload.start'
    pkg_start = root / 'paal_autoload' / 'paal_autoload.start'

    assert tree_start.is_file()
    assert pkg_start.is_symlink()
    assert pkg_start.resolve() == tree_start.resolve()
    assert cli.read_start_bytes() == tree_start.read_bytes()
    assert cli.read_start_bytes().strip() == b'paal.autoload:do_autoload'


def test_install_and_uninstall_start_file(tmp_path: pathlib.Path) -> None:
    site_dir = tmp_path / 'site-packages'
    site_dir.mkdir()
    expected = cli.read_start_bytes()

    dst, changed = cli.install_start_file(str(site_dir))
    dst_path = pathlib.Path(dst)
    assert dst_path == site_dir / 'paal_autoload.start'
    assert changed is True
    assert dst_path.read_bytes() == expected

    # Idempotent re-install when already up to date.
    dst2, changed2 = cli.install_start_file(str(site_dir))
    assert dst2 == dst
    assert changed2 is False

    # Stale contents get overwritten.
    dst_path.write_text('stale:entry\n', encoding='utf-8')
    _, changed3 = cli.install_start_file(str(site_dir))
    assert changed3 is True
    assert dst_path.read_bytes() == expected

    # Symlink at destination is replaced without modifying its target.
    other = tmp_path / 'other.start'
    other.write_text('keep:me\n', encoding='utf-8')
    dst_path.unlink()
    dst_path.symlink_to(other)
    _, changed4 = cli.install_start_file(str(site_dir))
    assert changed4 is True
    assert not dst_path.is_symlink()
    assert dst_path.read_bytes() == expected
    assert other.read_text(encoding='utf-8') == 'keep:me\n'

    # Uninstall removes installed file and is idempotent.
    rm_dst, removed = cli.uninstall_start_file(str(site_dir))
    assert rm_dst == dst
    assert removed is True
    assert not dst_path.exists()

    rm_dst2, removed2 = cli.uninstall_start_file(str(site_dir))
    assert rm_dst2 == dst
    assert removed2 is False

    # Uninstall removes a broken symlink cleanly.
    dst_path.symlink_to(tmp_path / 'does_not_exist.start')
    _, removed3 = cli.uninstall_start_file(str(site_dir))
    assert removed3 is True
    assert not os.path.lexists(dst)

    # Missing target directory fails cleanly.
    with pytest.raises(FileNotFoundError):
        cli.install_start_file(str(tmp_path / 'missing-site-packages'))


def test_cli_subcommands_via_module(tmp_path: pathlib.Path) -> None:
    site_dir = tmp_path / 'autoload_site'
    site_dir.mkdir()
    (site_dir / 'sitecustomize.py').write_text(
        'import os, site\n'
        'site.addsitedir(os.path.dirname(__file__))\n',
        encoding='utf-8',
    )

    env = os.environ.copy()
    env.pop('PAAL_CONFIG', None)
    existing_pp = env.get('PYTHONPATH', '')
    env['PYTHONPATH'] = os.pathsep.join(p for p in (str(site_dir), str(_repo_root()), existing_pp) if p)

    # Install via `python -m paal.autoload install --site-dir ...`.
    res_install = subprocess.run(
        [sys.executable, '-m', 'paal.autoload', 'install', '--site-dir', str(site_dir)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res_install.returncode == 0, res_install.stderr
    assert 'installed' in res_install.stdout
    start_path = site_dir / 'paal_autoload.start'
    assert start_path.read_bytes() == cli.read_start_bytes()

    # Running python with this site_dir now auto-installs paal.
    res_check = subprocess.run(
        [sys.executable, '-c', 'import json, paal; print(json.dumps({"installed": paal.is_installed()}))'],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res_check.returncode == 0, res_check.stderr
    assert json.loads(res_check.stdout.strip()) == {'installed': True}

    # Uninstall via `python -m paal.autoload uninstall --site-dir ...` (even while autoload is active).
    res_uninstall = subprocess.run(
        [sys.executable, '-m', 'paal.autoload', 'uninstall', '--site-dir', str(site_dir)],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res_uninstall.returncode == 0, res_uninstall.stderr
    assert 'uninstalled' in res_uninstall.stdout
    assert not start_path.exists()

    # Running python now does not auto-install paal.
    res_after = subprocess.run(
        [sys.executable, '-c', 'import json, paal; print(json.dumps({"installed": paal.is_installed()}))'],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res_after.returncode == 0, res_after.stderr
    assert json.loads(res_after.stdout.strip()) == {'installed': False}


def test_cli_default_site_dir_in_fresh_venv(tmp_path: pathlib.Path) -> None:
    venv_dir = tmp_path / 'venv'
    res_venv = subprocess.run(
        [sys.executable, '-m', 'venv', '--without-pip', str(venv_dir)],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res_venv.returncode == 0, res_venv.stderr

    venv_py = venv_dir / 'bin' / 'python'
    res_site = subprocess.run(
        [str(venv_py), '-c', 'import sysconfig; print(sysconfig.get_path("purelib"))'],
        capture_output=True,
        text=True,
        check=False,
        timeout=30,
    )
    assert res_site.returncode == 0, res_site.stderr
    venv_site = pathlib.Path(res_site.stdout.strip())
    assert venv_site.is_dir()

    # Expose this checkout to the fresh venv via a `.pth` file (editable-install equivalent).
    (venv_site / 'paal_dev.pth').write_text(f'{_repo_root()}\n', encoding='utf-8')

    env = os.environ.copy()
    env.pop('PYTHONPATH', None)
    env.pop('PAAL_CONFIG', None)

    res_inst = subprocess.run(
        [str(venv_py), '-m', 'paal.autoload', 'install'],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res_inst.returncode == 0, res_inst.stderr
    start_file = venv_site / 'paal_autoload.start'
    assert start_file.is_file()
    assert start_file.read_bytes() == cli.read_start_bytes()

    res_on = subprocess.run(
        [str(venv_py), '-c', 'import json, paal; print(json.dumps({"installed": paal.is_installed()}))'],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res_on.returncode == 0, res_on.stderr
    assert json.loads(res_on.stdout.strip()) == {'installed': True}

    res_uninst = subprocess.run(
        [str(venv_py), '-m', 'paal.autoload', 'uninstall'],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res_uninst.returncode == 0, res_uninst.stderr
    assert not start_file.exists()

    res_off = subprocess.run(
        [str(venv_py), '-c', 'import json, paal; print(json.dumps({"installed": paal.is_installed()}))'],
        env=env,
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert res_off.returncode == 0, res_off.stderr
    assert json.loads(res_off.stdout.strip()) == {'installed': False}
