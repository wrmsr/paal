"""
Shared helpers for the qbe test suite: target setup, parse drivers, and extraction of the embedded driver/output
sections from .ssa test files (mirroring tools/test.sh's awk extraction).
"""
import functools
import io
import os.path
import re
import shutil
import typing as ta

from ..arch.amd64.types import NFPR
from ..arch.amd64.types import NGPR
from ..arch.amd64.types import RAX
from ..arch.amd64.types import RBP
from ..arch.amd64.types import RSP
from ..arch.amd64.types import XMM0
from ..frontend import parse
from ..ir import dump
from ..ir.bits import bit
from ..ir.strings import StringTable
from ..ir.types import Dat
from ..ir.types import Fn
from ..ir.types import Target
from ..ir.types import Typ
from ..main import default_target


ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))


##


def make_parse_target() -> Target:
    """A target with just the register geometry parsing needs (amd64-shaped); swapped for the real one later."""

    return Target(
        name='amd64_sysv',
        gpr0=RAX,
        ngpr=NGPR,
        fpr0=XMM0,
        nfpr=NFPR,
        rglob=bit(RBP) | bit(RSP),
        nrglob=2,
    )


def parse_text(
        text: str,
        path: str = '-',
        on_data: ta.Callable[[Dat], None] | None = None,
        on_func: ta.Callable[[Fn], None] | None = None,
        on_dbgfile: ta.Callable[[str], None] | None = None,
        *,
        strings: StringTable | None = None,
        types: list[Typ] | None = None,
) -> tuple[StringTable, list[Typ]]:
    st = strings if strings is not None else StringTable()
    ts = types if types is not None else []
    parse.parse(
        make_parse_target(),
        st,
        ts,
        io.StringIO(text),
        path,
        on_dbgfile if on_dbgfile is not None else lambda s: None,
        on_data if on_data is not None else lambda d: None,
        on_func if on_func is not None else lambda fn: None,
    )
    return st, ts


def print_all_fns(text: str, path: str = '-') -> str:
    """Parse text and return the print_fn dump of every function, in order."""

    out = io.StringIO()
    st = StringTable()
    ts: list[Typ] = []
    parse_text(
        text,
        path,
        on_func=lambda fn: dump.print_fn(fn, out, strings=st, types=ts),
        strings=st,
        types=ts,
    )
    return out.getvalue()


def extract_section(what: str, text: str) -> str:
    """
    Extract a `# >>> what ... # <<<` section (driver/output) exactly like tools/test.sh:
    awk between the markers, then `sed 's/# //'` (first occurrence) and `sed 's/#$//'` (trailing hash).
    """

    lines = []
    on = False
    for line in text.splitlines(keepends=True):
        if line.startswith(f'# >>> {what}'):
            on = True
            continue
        if line.startswith('# <<<'):
            on = False
            continue
        if on:
            line = line.replace('# ', '', 1)
            body = line.rstrip('\n')
            nl = line[len(body):]
            if body.endswith('#'):
                line = body[:-1] + nl
            lines.append(line)
    return ''.join(lines)


def setup_target() -> None:
    pass


##


ALL_TARGETS = (
    'amd64_sysv',
    'amd64_apple',
    'amd64_win',
    'arm64',
    'arm64_apple',
    'rv64',
)


def target_skipped(text: str, target: str) -> bool:
    """tools/test.sh: `head -1 | grep "skip.* $TARGET\\( .*\\)\\?$"`."""

    first = text.splitlines()[0] if text else ''
    return re.search(rf'skip.* {target}( .*)?$', first) is not None


@functools.cache
def native_target() -> str:
    """The qbe target name for the host running the tests (from qbe.main.default_target)."""

    return default_target().name


@functools.cache
def find_cross(target: str) -> tuple[list[str], list[str]] | None:
    """
    Locate a cross compiler and qemu for the target, like tools/test.sh's find_cc_and_qemu (sans sysroot probing -
    we only use static linking). Returns (cc argv prefix, qemu argv prefix), or None when the toolchain is missing.
    """

    if target == 'arm64':
        prefixes, qemu = ('aarch64-linux-musl', 'aarch64-linux-gnu'), 'qemu-aarch64'
    elif target == 'rv64':
        prefixes, qemu = ('riscv64-linux-musl', 'riscv64-linux-gnu'), 'qemu-riscv64'
    else:
        return None
    if shutil.which(qemu) is None:
        return None
    for p in prefixes:
        if shutil.which(f'{p}-gcc') is not None:
            return [f'{p}-gcc', '-no-pie', '-static'], [qemu]
    return None
