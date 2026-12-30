import ast
import os.path

from .. import srccaches
from ..filecache import TextFileCache
from ..srccaches import AstCache
from ..srccaches import HeadersCache
from ..srccaches import TokensCache


##


def test_ast_tokens_headers_caches(tmp_path):
    fp = os.path.join(str(tmp_path), 'sample.py')
    with open(fp, 'w') as f:
        f.write('# header comment\n"""doc"""\nx = 1 + 2\n')

    tfc = TextFileCache()
    ac = AstCache(tfc)
    tc = TokensCache(tfc)
    hc = HeadersCache(tfc)

    unnorm = os.path.join(str(tmp_path), '.', 'sample.py')

    tree1 = ac.get_file_ast(fp)
    tree2 = ac.get_file_ast(unnorm)
    assert isinstance(tree1, ast.Module)
    assert tree1 is tree2

    toks1 = tc.get_file_tokens(fp)
    toks2 = tc.get_file_tokens(unnorm)
    assert not isinstance(toks1, Exception)
    assert toks1 is toks2

    hdrs1 = hc.get_file_headers(fp)
    hdrs2 = hc.get_file_headers(unnorm)
    assert not isinstance(hdrs1, Exception)
    assert hdrs1 is hdrs2
    assert [h.kind for h in hdrs1] == ['comment', 'string']


def test_caches_return_exceptions_on_errors(tmp_path):
    bad_fp = os.path.join(str(tmp_path), 'broken.py')
    with open(bad_fp, 'w') as f:
        f.write('def (:\n')

    missing_fp = os.path.join(str(tmp_path), 'missing.py')

    tfc = TextFileCache()
    ac = AstCache(tfc)
    tc = TokensCache(tfc)
    hc = HeadersCache(tfc)

    assert isinstance(ac.get_file_ast(bad_fp), SyntaxError)
    assert isinstance(ac.get_file_ast(missing_fp), FileNotFoundError)
    assert isinstance(tc.get_file_tokens(missing_fp), FileNotFoundError)
    assert isinstance(hc.get_file_headers(missing_fp), FileNotFoundError)


def test_srccaches_lazy_imports_ast():
    with open(srccaches.__file__) as f:
        tree = ast.parse(f.read(), srccaches.__file__)

    ast_imports = [
        node
        for node in tree.body
        if isinstance(node, ast.Import) and any(al.name == 'ast' for al in node.names)
    ]
    assert len(ast_imports) == 1
    assert getattr(ast_imports[0], 'is_lazy', 0) == 1
