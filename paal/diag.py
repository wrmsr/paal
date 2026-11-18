"""
Diagnostics switches (docs/50). This module is the one place in paal that reads them from the environment, and it reads
them into one frozen record; nothing else looks at `os.environ`. They change what paal prints or counts, never what it
compiles: the comments switch is checked byte-for-byte (test_comments), and the attribute-miss counter lives in the C
fallback that the compiled code calls either way.

    PAAL_DIAG='{"dump": "il,asm", "comments": true, "attr_misses": true}'   a JSON object
    PAAL_DIAG='comments,attr_misses,dump=asm'                               or a comma list of flags

The older PAAL_DUMP (1 IL, 2 asm, 3 both) and PAAL_COMMENTS=1 still work and mean the same. The record is re-read when
asked (per compile, per install): the test suite flips switches per test, and that is the one mutability kept.

Not a final design - a structured configuration object should carry these (and anything like them) rather than an
environment variable; this is its shape, behind the one variable, for now.
"""
import dataclasses as dc
import json
import os
import types
import typing as ta

from .utils.own import replace


##


@dc.dataclass(frozen=True)
class Diagnostics:
    dump_il: bool = False       # print each compiled function's IL to stderr
    dump_asm: bool = False      # ... and its asm
    comments: bool = False      # annotate the IL and asm (docs/47)
    attr_misses: bool = False   # count LOAD_ATTR sites that take the generic path, per (code, offset) (docs/50)
    generic_ops: bool = False   # compile a count into every generic lowering: which sites run generic (docs/54)
    il_text: bool = False       # hand pyqbe the IL as text, through its parser, not as records: the same code (docs/56)
    asm_text: bool = False      # hand pyasm the asm as text, through its text frontend: the same code (docs/57)

    @property
    def any(self) -> bool:
        return any(dc.astuple(self))


_FLAGS = frozenset(f.name for f in dc.fields(Diagnostics))


def parse(value: str) -> Diagnostics:
    """PAAL_DIAG's value: a JSON object, or a comma list of flags (`dump` takes `il`, `asm`, `il,asm` or a number)."""

    value = value.strip()
    if not value:
        return Diagnostics()
    raw: dict[str, ta.Any]
    if value.startswith('{'):
        loaded = json.loads(value)
        if not isinstance(loaded, dict):
            raise ValueError(f'PAAL_DIAG: expected a JSON object, got {value!r}')
        raw = loaded
    else:
        raw = {}
        for part in value.split(','):
            part = part.strip()
            if not part:
                continue
            key, _, val = part.partition('=')
            raw[key.strip()] = val.strip() if val else True
    out: dict[str, bool] = {}
    for key, val in raw.items():
        if key == 'dump':
            il, asm = _dump_bits(val)
            out['dump_il'] = il
            out['dump_asm'] = asm
        elif key in _FLAGS:
            out[key] = _truthy(val)
        else:
            raise ValueError(f'PAAL_DIAG: unknown switch {key!r} (known: dump, {", ".join(sorted(_FLAGS))})')
    return Diagnostics(**out)


def _truthy(val: ta.Any) -> bool:
    if isinstance(val, str):
        return val.lower() not in ('', '0', 'false', 'no', 'off')
    return bool(val)


def _dump_bits(val: ta.Any) -> tuple[bool, bool]:
    # 'il', 'asm', 'il,asm' / 'both' / 'all', or PAAL_DUMP's number (1 IL, 2 asm, 3 both)
    if isinstance(val, bool):
        return val, val
    if isinstance(val, int):
        return bool(val & 1), bool(val & 2)
    text = str(val).strip().lower()
    if text.isdigit():
        n = int(text)
        return bool(n & 1), bool(n & 2)
    parts = {p.strip() for p in text.replace('+', ',').split(',') if p.strip()}
    if parts <= {'il', 'asm', 'both', 'all'}:
        return bool(parts & {'il', 'both', 'all'}), bool(parts & {'asm', 'both', 'all'})
    raise ValueError(f'PAAL_DIAG: dump takes il, asm, both or a number, not {val!r}')


def read(environ: ta.Mapping[str, str] | None = None) -> Diagnostics:
    """The switches as set: PAAL_DIAG, plus the older PAAL_DUMP and PAAL_COMMENTS folded in."""

    env = _process_env if environ is None else environ.get
    out = parse(env('PAAL_DIAG', ''))
    legacy: dict[str, bool] = {}
    if (dump := env('PAAL_DUMP', '').strip()).isdigit():
        n = int(dump)
        if n & 1:
            legacy['dump_il'] = True
        if n & 2:
            legacy['dump_asm'] = True
    if env('PAAL_COMMENTS', '') not in ('', '0'):
        legacy['comments'] = True
    return replace(out, **legacy) if legacy else out


def _process_env(name: str, default: str = '') -> str:
    # The process's environment as os.environ has it, read from the dict os.environ keeps it in: os.environ's own
    # reads are Python code of the standard library, and this is read at every compile, on a compile thread, which
    # calls none (paal.isolation).
    data: ta.Any = os.environ._data  # type: ignore[attr-defined]  # noqa: SLF001
    key: ta.Any = name.encode() if _ENV_IS_BYTES else name.upper()
    value = data.get(key)
    if value is None:
        return default
    return value.decode(errors='replace') if _ENV_IS_BYTES else value


_ENV_IS_BYTES = os.name != 'nt'


def get() -> Diagnostics:
    return read()


##


class AttrMiss(ta.NamedTuple):
    """
    One LOAD_ATTR site that took the generic path (docs/50): where, which name, how often, and whether the site had
    an inline cache that missed (else it was never cached - the baseline tier, or a shape nothing specializes).
    """

    qualname: str
    filename: str
    line: int
    offset: int
    name: str
    misses: int
    cached: bool


def attr_misses(*, reset: bool = False) -> list[AttrMiss]:
    """The sites counted so far (needs `attr_misses` on at install), most frequent first."""

    from . import _rt  # noqa: PLC0415
    from .api import get_compiled_metadata  # noqa: PLC0415

    counts: dict[tuple[types.CodeType, int], int] = _rt.get_attr_misses(reset)
    out: list[AttrMiss] = []
    for (code, offset), count in counts.items():
        md = get_compiled_metadata(code) or {}
        cached = any(offset in (md.get(k) or {}) for k in ('attr_cache', 'method_cache', 'poly_method_cache'))
        try:
            name = code.co_names[_oparg_at(code, offset) >> 1]
        except (IndexError, ValueError):
            name = '?'
        line = next((pos[0] for off, _end, pos in _positions(code) if off == offset), None) or code.co_firstlineno
        out.append(AttrMiss(code.co_qualname, code.co_filename, line, offset, name, count, cached))
    out.sort(key=lambda m: -m.misses)
    return out


class GenericOp(ta.NamedTuple):
    """One site of optimized code whose generic lowering ran (docs/54): where, which opcode, how often."""

    qualname: str
    filename: str
    line: int
    offset: int
    opname: str
    runs: int  # (not `count`: a NamedTuple's tuple.count)


def generic_ops(*, reset: bool = False) -> list[GenericOp]:
    """The generic-op census so far (code compiled under `generic_ops`), most frequent first."""

    import dis  # noqa: PLC0415

    from . import _rt  # noqa: PLC0415

    counts: dict[tuple[types.CodeType, int], int] = _rt.get_generic_ops(reset)
    out: list[GenericOp] = []
    for (code, offset), count in counts.items():
        opname = next((i.opname for i in dis.get_instructions(code) if i.offset == offset), '?')
        line = next((pos[0] for off, _end, pos in _positions(code) if off == offset), None) or code.co_firstlineno
        out.append(GenericOp(code.co_qualname, code.co_filename, line, offset, opname, count))
    out.sort(key=lambda g: -g.runs)
    return out


def _oparg_at(code: types.CodeType, offset: int) -> int:
    import dis  # noqa: PLC0415

    for ins in dis.get_instructions(code):
        if ins.offset == offset:
            return ins.arg if ins.arg is not None else 0
    raise ValueError(offset)


def _positions(code: types.CodeType) -> ta.Iterator[tuple[int, int, tuple[int | None, ...]]]:
    import dis  # noqa: PLC0415

    for ins in dis.get_instructions(code):
        if ins.positions is not None:
            yield ins.offset, ins.offset + 2, (ins.positions.lineno,)
