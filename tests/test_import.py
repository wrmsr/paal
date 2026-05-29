import sys

import paal
import paal._rt


##


def test_import() -> None:
    info = paal._rt.get_build_info()

    assert info['python_version'].startswith('3.14')
    assert info['py_gil_disabled'] == (sys._is_gil_enabled() is False)
    assert info['platform'] in {'darwin', 'linux', 'unknown'}
    assert info['machine'] in {'arm64', 'amd64', 'unknown'}
    assert info['internal_api'] == 'cpython-3.14'


def test_install_delegates() -> None:
    def f(a, b):
        return a + b

    assert not paal.is_installed()


def test_code_state_counter() -> None:
    def f(a, b):
        return a + b

    paal.install()
    try:
        for _ in range(5):
            assert f(1, 2) == 3

        state = paal.get_code_state(f)
        assert state['counter'] >= 5
        assert state['disabled'] is False
        assert state['state'] == 'COUNTING'
    finally:
        paal.uninstall()


def test_disable_code() -> None:
    def f(a, b):
        return a + b

    paal.disable_code(f)

    paal.install()
    try:
        assert f(1, 2) == 3
        state = paal.get_code_state(f)
        assert state['counter'] == 0
        assert state['disabled'] is True
        assert state['state'] == 'DISABLED'
    finally:
        paal.uninstall()
    paal.install()
    try:
        assert paal.is_installed()
        assert f(1, 2) == 3
        assert f('a', 'b') == 'ab'
    finally:
        paal.uninstall()

    assert not paal.is_installed()
