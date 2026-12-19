import subprocess
import sys

from .. import __name__ as _plugins_mod
from ..memory import _format_bytes
from ..memory import _get_rss_bytes


##


def test_format_bytes():
    assert _format_bytes(0) == '0 B'
    assert _format_bytes(0, signed=True) == '+0 B'
    assert _format_bytes(512, signed=True) == '+512 B'
    assert _format_bytes(-512, signed=True) == '-512 B'
    assert _format_bytes(2048, signed=True) == '+2.00 KiB'
    assert _format_bytes(10 * 1024 * 1024, signed=True) == '+10.00 MiB'
    assert _format_bytes(2 * 1024 * 1024 * 1024) == '2.00 GiB'


def test_get_rss_bytes():
    rss = _get_rss_bytes()
    assert rss is not None and rss > 0


def test_memory_plugin_reports_highest_increases(tmp_path):
    (tmp_path / 'conftest.py').write_text(
        'import importlib\n'
        f'_ptp = importlib.import_module({_plugins_mod!r})\n'
        '\n'
        'def pytest_addhooks(pluginmanager):\n'
        '    _ptp.add_hooks(pluginmanager)\n',
        encoding='utf-8',
    )

    test_file = tmp_path / 'test_mem_sample.py'
    test_file.write_text(
        '_HOLD = []\n'
        '\n'
        'def test_tiny():\n'
        '    assert 1 + 1 == 2\n'
        '\n'
        'def test_alloc_big():\n'
        '    _HOLD.append(bytearray(b"x") * (16 * 1024 * 1024))\n'
        '    assert len(_HOLD[-1]) == 16 * 1024 * 1024\n',
        encoding='utf-8',
    )

    for extra_args in ([], ['-n', '2']):
        proc = subprocess.run(
            [
                sys.executable,
                '-m',
                'pytest',
                '-o',
                'addopts=',
                '--memory=5',
                '--memory-min=1',
                *extra_args,
                str(test_file),
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        assert proc.returncode == 0, proc.stdout + proc.stderr
        assert 'highest 5 memory increases' in proc.stdout, proc.stdout
        assert 'test_mem_sample.py::test_alloc_big' in proc.stdout, proc.stdout
        assert 'MiB (rss' in proc.stdout, proc.stdout
        if extra_args:
            assert '[gw' in proc.stdout, proc.stdout

    # Disabled when --memory=-1
    proc_off = subprocess.run(
        [
            sys.executable,
            '-m',
            'pytest',
            '-o',
            'addopts=',
            '--memory=-1',
            str(test_file),
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc_off.returncode == 0, proc_off.stdout + proc_off.stderr
    assert 'memory increases' not in proc_off.stdout, proc_off.stdout


def test_memory_plugin_large_negative_delta_execnet_safe():
    execnet = __import__('execnet')
    payload = {
        'memory_before': float(4 * 1024 * 1024 * 1024),
        'memory_after': float(512 * 1024 * 1024),
        'memory_delta': float(-3 * 1024 * 1024 * 1024),
    }
    raw = execnet.dumps(payload)
    assert execnet.loads(raw) == payload
