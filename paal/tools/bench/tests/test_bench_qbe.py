import pytest

from ....mir.backend import records_to_code
from .. import bench_qbe


@pytest.mark.parametrize('fast', [False, True])
def test_code_size_includes_every_case_in_either_process_mode(fast, capsys):
    names = ['base_auto_init', 'base_module__init']
    cases = bench_qbe.cases(names)
    assert len(cases) == 2
    expected = sum(len(records_to_code(bench_qbe.read_records(c.path), 'amd64', fast=fast)) for c in cases)
    for mode in (['--one-process'], ['--jobs', '1']):
        bench_qbe._main([*mode, *(['--fast'] if fast else []), *names])
        output = capsys.readouterr().out.splitlines()
        assert any('code bytes' in line for line in output)
        assert ('fast' in output[-1]) == fast
        assert int(output[-1].split()[-3]) == expected
