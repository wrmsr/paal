"""What a compiled code object is called in a dump, and what is written beside its machine code: for every engine."""
import os.path
import types

from .codeattrs import code_instructions


##


SYM_PREFIX = 'jit_'


def _ident(text: str) -> str:
    # text as an identifier fragment: alphanumerics kept, any run of anything else one underscore
    return '_'.join(part for part in ''.join(c if c.isalnum() else ' ' for c in text).split())


def sym_name(code: types.CodeType, tier: str) -> str:
    """
    The emitted function's symbol, for grepping a dump (docs/47): the tier, the qualname, the file's stem and the first
    line - `jit_opt_Vec_scale__ray_L17`. Not unique, not parsed back; it names the asm label and nothing else.
    """

    stem = os.path.splitext(os.path.basename(code.co_filename))[0]
    return f'{SYM_PREFIX}{tier}_{_ident(code.co_qualname) or "code"}__{_ident(stem) or "src"}_L{code.co_firstlineno}'


def bytecode_notes(code: types.CodeType) -> dict[int, str]:
    """
    {offset -> "24 LOAD_ATTR qty  (line 17)"} for each bytecode instruction of `code`: the comment the lowering writes
    ahead of its machine code when comments are on (docs/47).
    """

    out: dict[int, str] = {}
    for ins in code_instructions(code, positions=True):
        line = ins.positions.lineno if ins.positions is not None else None
        arg = ins.argrepr or (str(ins.arg) if ins.arg is not None else '')
        out[ins.offset] = f'{ins.offset} {ins.opname}' + (f' {arg}' if arg else '') + (
            f'  (line {line})' if line is not None else '')
    return out
