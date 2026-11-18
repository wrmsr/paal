"""
The standard library modules the compiler calls Python code of, as the package's own copies (paal.isolation): what
a compile thread runs must not resolve its builtins where the program can change them.

    from ..utils.stdlib import dis
"""
import typing as ta

from ..isolation import private


##


if ta.TYPE_CHECKING:
    import dis
else:
    dis = private('dis')
