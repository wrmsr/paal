"""
The compiler does not resolve its builtins where the program can change them (paal.isolation, docs/75).

The crash this is for: CPython's test_dynamic swaps `builtins.len` for `lambda x: 4` for a few microseconds at a
time; the compiler - Python, on its own thread - asked for a stack's depth just then, got 4, and emitted a read of
the wrong frame slot. Once in two hundred runs.
"""
import builtins
import dataclasses as dc
import enum
import gc
import os
import sys
import threading
import types
import typing as ta

import pytest

from .. import diag
from .. import get_compiled_metadata
from .. import isolation
from ..baseline.codegen import sym_name
from ..testing import jit_session
from ..testing import wait_jit_idle
from ..tools.surface import THREAD_PREFIX
from ..tools.surface import Surface
from ..tools.surface import run_workload
from ..utils import own
from ..utils.stdlib import dis as private_dis


##


def test_every_module_of_the_package_has_the_private_builtins() -> None:
    # (whatever of the package this process has imported so far: the suite's other tests import most of it)
    import paal.baseline.opto  # noqa: F401, PLC0415
    import paal.hir.runtime.engine  # noqa: F401, PLC0415
    import paal.pyqbe.driver  # noqa: F401, PLC0415
    import paal.rote  # noqa: F401, PLC0415

    assert isolation.unisolated() == []
    assert isolation.BUILTINS is not builtins.__dict__
    assert isolation.BUILTINS['len'] is len


def test_functions_classes_and_generated_methods_are_bound_to_them() -> None:
    from ..baseline.frontend import decode  # noqa: PLC0415
    from ..runtime import JitRuntime  # noqa: PLC0415

    fns: list[ta.Any] = [decode, JitRuntime.start, isolation.unisolated]
    for fn in fns:
        assert fn.__builtins__ is isolation.BUILTINS, fn
    # a dataclass's generated methods are made in its module's globals
    records = [
        v
        for name, module in list(sys.modules.items())
        if name.startswith('paal.') and not isolation.is_test_module(name)
        for v in list(vars(module).values())
        if isinstance(v, type) and dc.is_dataclass(v) and v.__module__ == name and '__init__' in vars(v)
    ]
    assert len(records) > 100
    for cls in records:
        assert cls.__init__.__builtins__ is isolation.BUILTINS, cls  # type: ignore[attr-defined]


def test_the_private_copy_of_a_stdlib_module() -> None:
    import dis  # noqa: PLC0415

    assert private_dis is not dis
    assert private_dis is isolation.private('dis')
    assert private_dis.get_instructions.__builtins__ is isolation.BUILTINS  # type: ignore[attr-defined]
    ours = [(i.opname, i.arg, i.offset) for i in private_dis.get_instructions(sym_name.__code__)]
    theirs = [(i.opname, i.arg, i.offset) for i in dis.get_instructions(sym_name.__code__)]
    assert ours == theirs and len(ours) > 10
    with pytest.raises(ImportError):
        isolation.private('_thread')  # (no Python source: nothing to copy)


##


def _wrong_on_compile_threads(real: ta.Any, wrong: ta.Any) -> ta.Any:
    get_ident = threading.get_ident
    active: dict[int, threading.Thread] = threading._active  # type: ignore[attr-defined]  # noqa: SLF001
    names: dict[int, bool] = {}

    def fake(*args: ta.Any) -> ta.Any:
        ident = get_ident()
        on = names.get(ident)
        if on is None:
            # (not threading.current_thread(): for a thread not registered yet - one being started - that makes a
            # dummy thread object, with code that calls len, which is this function)
            thread = active.get(ident)
            if thread is None:
                return real(*args)
            on = names[ident] = thread.name.startswith(THREAD_PREFIX)
        return wrong if on else real(*args)

    return fake


def _functions(n: int) -> list[ta.Any]:
    ns: dict[str, ta.Any] = {}
    for k in range(n):
        exec(  # noqa: S102
            f'def f{k}(xs, n):\n'
            f'    t = 0\n'
            f'    for i in range(n):\n'
            f'        if i % 3 == {k % 3}:\n'
            f'            t += len(xs) + i\n'
            f'        else:\n'
            f'            t -= xs[i % 4]\n'
            f'    return t\n',
            ns,
        )
    return [ns[f'f{k}'] for k in range(n)]


@pytest.mark.parametrize('engine', [None, 'hir'])
def test_a_len_that_is_wrong_on_the_compile_thread_changes_nothing(engine: str | None) -> None:
    # The program only ever asks for the len of four-element lists, and the replacement answers 4 on a compile
    # thread whatever it is asked: the program cannot tell, and a compiler that called it would compile nothing
    # right (before the isolation: no function here got compiled at all).
    fns = _functions(6)
    xs = [1, 2, 3, 4]
    want = [f(xs, 50) for f in fns]
    kwargs: dict[str, ta.Any] = dict(threshold=1)
    if engine is None:
        kwargs['specialize'] = True
    else:
        kwargs['engine'] = engine
    real = builtins.len
    with jit_session(**kwargs):
        builtins.len = _wrong_on_compile_threads(real, 4)
        kinds: set[str | None] = set()
        try:
            for _ in range(40):  # (as many rounds as the tiers take: on a busy machine, more than a few)
                for f, w in zip(fns, want):
                    for _ in range(40):
                        assert f(xs, 50) == w
                wait_jit_idle(timeout=120)
                kinds = {(get_compiled_metadata(f.__code__) or {}).get('kind') for f in fns}
                if kinds <= {'optimized', 'hir'}:
                    break
        finally:
            builtins.len = real
        assert kinds <= {'optimized', 'hir'}, kinds
        assert [f(xs, 50) for f in fns] == want


@pytest.mark.parametrize('engine', [None, 'hir'])
def test_the_compile_threads_call_no_shared_builtin(engine: str | None) -> None:
    # `./python -m paal.tools.surface` as a test: a little of everything compiled through every tier, with each
    # builtin function of the shared module noting who calls it from a compile thread. The standard library
    # function the compiler starts to call again shows up here by name, with its caller in the package.
    # (no collection meanwhile: one that happens to run on a compile thread runs the program's finalizers there,
    # and those call what they like)
    gc.collect()
    gc.disable()
    try:
        with Surface() as surface:
            run_workload(engine, rounds=4)
    finally:
        gc.enable()
    # (a thread's own start-up, in threading.py, before any of the package's code runs on it)
    calls = {k: n for k, n in surface.calls.items() if not (k.via == '' and k.filename.endswith('threading.py'))}
    assert not calls, surface.report()


##


def test_the_enum_hashes_in_c_and_is_an_enum() -> None:
    class Kind(own.Enum):
        A = 1
        B = 2

    assert isinstance(Kind.A, enum.Enum)
    hasher: ta.Any = Kind.__hash__
    assert hasher is object.__hash__
    assert {Kind.A: 'a', Kind.B: 'b'}[Kind.B] == 'b'
    assert Kind(1) is Kind.A and Kind['B'] is Kind.B and list(Kind) == [Kind.A, Kind.B]
    assert Kind.A == Kind.A and Kind.A != Kind.B


@dc.dataclass(frozen=True)
class _Rec:
    a: int
    b: str = 'x'
    c: int = dc.field(default=7, init=False)
    k: ta.ClassVar[int] = 3


def test_replace_is_dataclasses_replace() -> None:
    r = _Rec(1)
    assert own.replace(r) == dc.replace(r) == r and own.replace(r) is not r
    assert own.replace(r, b='y') == dc.replace(r, b='y') == _Rec(1, 'y')
    assert own.replace(r, a=2, b='z') == _Rec(2, 'z')
    assert own.field_names(_Rec) == ('a', 'b', 'c') == tuple(f.name for f in dc.fields(_Rec))
    with pytest.raises(TypeError):
        own.replace(r, c=1)  # (init=False: dataclasses.replace refuses it too)
    with pytest.raises(TypeError):
        own.replace(r, nope=1)

    @dc.dataclass
    class WithInitVar:
        a: int
        scale: dc.InitVar[int] = 1

    with pytest.raises(TypeError):
        own.replace(WithInitVar(1))


##


def test_the_diagnostics_read_the_environment_os_environ_holds(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ('PAAL_DIAG', 'PAAL_DUMP', 'PAAL_COMMENTS'):
        monkeypatch.delenv(name, raising=False)
    assert diag.read() == diag.Diagnostics()
    monkeypatch.setenv('PAAL_DIAG', 'comments')
    assert diag.read().comments and not diag.read().dump_il
    monkeypatch.setenv('PAAL_DUMP', '3')
    assert diag.read().dump_il and diag.read().dump_asm
    monkeypatch.delenv('PAAL_DIAG')
    monkeypatch.delenv('PAAL_DUMP')
    os.environ['PAAL_COMMENTS'] = '1'
    try:
        assert diag.read().comments
    finally:
        del os.environ['PAAL_COMMENTS']
    assert diag.read() == diag.Diagnostics()
    assert diag.read({'PAAL_COMMENTS': '1'}).comments


def _code_named(filename: str) -> types.CodeType:
    return compile('def f():\n    pass\n', filename, 'exec').co_consts[0]


@pytest.mark.parametrize('filename', [
    '/a/b/ray.py',
    'ray.py',
    '/a.b/c.d/ray.tar.py',
    '/a/b/noext',
    '/a/.hidden',
    '<stdin>',
    '<frozen posixpath>',
    '',
])
def test_a_symbol_is_named_after_the_file_as_os_path_would_split_it(filename: str) -> None:
    code = _code_named(filename)
    stem = os.path.splitext(os.path.basename(filename))[0]
    want = '_'.join(''.join(c if c.isalnum() else ' ' for c in stem).split()) or 'src'
    assert sym_name(code, 'opt') == f'paal_opt_f__{want}_L1'
