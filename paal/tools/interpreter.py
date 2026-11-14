"""
Which interpreter a measurement was taken on (docs/68).

Every table of timings or instruction counts here is against, or under, the interpreter that printed it - and how that
interpreter was built moves the numbers more than most changes to the JIT do. On the 28 workloads of paal.rote.bench a
CPython built with plain `./configure` (-O3, no profile, no LTO: what pyenv builds unless told otherwise) runs ceval
1.55x slower than the same source built with `--enable-optimizations --with-lto`, which is what a distribution ships.
A ratio against the first flatters a JIT by about that much. So the tables say.
"""
import sys
import sysconfig


##


def interpreter_build() -> str:
    """One line for the head of a table: the interpreter's version, and whether it was built with PGO and LTO."""

    args = sysconfig.get_config_var('CONFIG_ARGS') or ''
    pgo, lto = '--enable-optimizations' in args, '--with-lto' in args
    version = sys.version.split()[0] + ('t' if sysconfig.get_config_var('Py_GIL_DISABLED') else '')
    how = ' and '.join(name for name, on in (('PGO', pgo), ('LTO', lto)) if on)
    line = f'interpreter: CPython {version}, built {"with " + how if how else "with neither PGO nor LTO"}'
    if not pgo:
        line += (
            '\n  NOT a release build (--enable-optimizations --with-lto): this ceval is the slower one, and a '
            'ratio against it flatters the JIT (docs/68)'
        )
    return line
