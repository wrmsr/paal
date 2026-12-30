import os.path

import pytest

from .. import gen


##


def test_scan_source_ignores_comments_and_extracts_registrations():
    src = """
    // RT_METHOD(ignored_line, fn, METH_NOARGS, NULL)
    /* RT_HELPER("ignored_block", fn) */
    static PyObject *py_foo(PyObject *m, PyObject *a) { return NULL; }
    RT_METHOD(foo, py_foo, METH_NOARGS, PyDoc_STR("doc"));

    static void h_bar(void) {}
    RT_HELPER("rt_bar", h_bar);
    """
    methods, helpers = gen.scan_source(src, source='sample.c')
    assert methods == [gen.MethodEntry(py_name='foo', source='sample.c')]
    assert helpers == [gen.HelperEntry(name='rt_bar', sym='h_bar', source='sample.c')]


def test_scan_rt_dir_rejects_duplicates(tmp_path):
    (tmp_path / 'a.c').write_text('RT_METHOD(dup, f1, METH_NOARGS, NULL);\n', encoding='utf-8')
    (tmp_path / 'b.c').write_text('RT_METHOD(dup, f2, METH_NOARGS, NULL);\n', encoding='utf-8')
    with pytest.raises(ValueError, match='duplicate RT_METHOD'):
        gen.scan_rt_dir(str(tmp_path))

    (tmp_path / 'b.c').write_text(
        'RT_HELPER("h", s1);\nRT_HELPER("h", s2);\n',
        encoding='utf-8',
    )
    with pytest.raises(ValueError, match='duplicate RT_HELPER name'):
        gen.scan_rt_dir(str(tmp_path))


def test_generate_registry_is_idempotent(tmp_path):
    (tmp_path / 'z.c').write_text(
        'RT_METHOD(zeta, py_z, METH_NOARGS, NULL);\n'
        'RT_HELPER("rt_z", h_z);\n',
        encoding='utf-8',
    )
    (tmp_path / 'a.c').write_text(
        'RT_METHOD(alpha, py_a, METH_O, NULL);\n'
        'RT_HELPER("rt_a", h_a);\n',
        encoding='utf-8',
    )

    st1, nm1, nh1 = gen.generate_registry(str(tmp_path))
    assert (st1, nm1, nh1) == ('created', 2, 2)

    content = (tmp_path / '_registry.c').read_text(encoding='utf-8')
    assert content.startswith('// @paal-generated\n')
    assert content.index('rt_method_reg_alpha') < content.index('rt_method_reg_zeta')
    assert content.index('rt_helper_reg_h_a') < content.index('rt_helper_reg_h_z')

    st2, nm2, nh2 = gen.generate_registry(str(tmp_path))
    assert (st2, nm2, nh2) == ('unchanged', 2, 2)


def test_repo_registry_is_up_to_date():
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..', '..'))
    rt_dir = os.path.join(repo_root, 'paal', '_rt')
    if not os.path.isfile(os.path.join(rt_dir, '_registry.c')):
        pytest.skip('not a source checkout with paal/_rt/_registry.c')
    status, n_methods, n_helpers = gen.generate_registry(rt_dir, dry_run=True)
    assert status == 'unchanged'
    assert n_methods > 0
    assert n_helpers <= 30
