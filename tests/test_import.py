import sys

import paal._rt


##


def test_import() -> None:
    info = paal._rt.get_build_info()

    assert info['python_version'].startswith('3.14')
    assert info['py_gil_disabled'] == (sys._is_gil_enabled() is False)
    assert info['platform'] in {'darwin', 'linux', 'unknown'}
    assert info['machine'] in {'arm64', 'amd64', 'unknown'}
    assert info['internal_api'] == 'cpython-3.14'
