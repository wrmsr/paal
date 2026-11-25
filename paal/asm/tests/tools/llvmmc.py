"""
Test-only llvm-mc driver - the canonical encoding oracle. llvm-mc is an all-targets build, so one binary covers
amd64/arm64/rv64 for both linux (ELF) and darwin (Mach-O) flavors, assembling (per-line encodings or whole objects)
and disassembling.
"""
import re
import subprocess

from .probes import require_tool


##


_ENCODING_PAT = re.compile(r'encoding:\s*\[([^\]]*)\]')


def run_llvm_mc(args: list[str], input_text: str) -> str:
    tool = require_tool('llvm-mc')
    proc = subprocess.run(  # noqa: S603
        [tool, *args],
        input=input_text.encode('utf-8'),
        capture_output=True,
        check=False,
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(f'llvm-mc failed:\n{proc.stderr.decode("utf-8", "replace")}')
    return proc.stdout.decode('utf-8')


def assemble_encodings(triple: str, lines: list[str], *, mattr: str | None = None) -> list[bytes]:
    """Assembles one instruction per line, returning each instruction's encoding bytes via -show-encoding."""

    args = ['-triple', triple, '-show-encoding']
    if mattr is not None:
        args.append(f'-mattr={mattr}')
    out = run_llvm_mc(args, '\n'.join(lines) + '\n')

    encs: list[bytes] = []
    for m in _ENCODING_PAT.finditer(out):
        bs = []
        for piece in m.group(1).split(','):
            piece = piece.strip()
            if not re.fullmatch(r'0x[0-9a-fA-F]{2}', piece):
                raise ValueError(f'non-literal encoding byte (fixup?): {piece!r}')
            bs.append(int(piece, 16))
        encs.append(bytes(bs))

    if len(encs) != len(lines):
        raise RuntimeError(f'expected {len(lines)} encodings, parsed {len(encs)}')
    return encs


def assemble_object(triple: str, text: str) -> bytes:
    tool = require_tool('llvm-mc')
    proc = subprocess.run(  # noqa: S603
        [tool, '-triple', triple, '-filetype=obj'],
        input=text.encode('utf-8'),
        capture_output=True,
        check=False,
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(f'llvm-mc -filetype=obj failed:\n{proc.stderr.decode("utf-8", "replace")}')
    return proc.stdout


def object_section_bytes(obj: bytes, section: str) -> bytes:
    """Extracts a section's contents from an object via llvm-objdump's hex dump."""

    tool = require_tool('llvm-objdump')
    proc = subprocess.run(  # noqa: S603
        [tool, '-s', '-j', section, '-'],
        input=obj,
        capture_output=True,
        check=False,
        timeout=300,
    )
    if proc.returncode != 0:
        raise RuntimeError(f'llvm-objdump failed:\n{proc.stderr.decode("utf-8", "replace")}')

    out = bytearray()
    in_section = False
    for line in proc.stdout.decode('utf-8').splitlines():
        if line.startswith('Contents of section'):
            in_section = line.rstrip(':').endswith(section)
            continue
        if in_section and line.startswith(' '):
            # ' 0000 20000  20000a8b ...  |....|' - offset then up to 4 hex words then ascii
            parts = line.split()
            for p in parts[1:5]:
                if re.fullmatch(r'[0-9a-fA-F]{2,8}', p):
                    out += bytes.fromhex(p)
                else:
                    break
    return bytes(out)


def disassemble(triple: str, data: bytes, *, extra_args: list[str] | None = None) -> list[str]:
    """Disassembles raw bytes, returning the instruction text lines."""

    hex_bytes = ' '.join(f'0x{b:02x}' for b in data)
    out = run_llvm_mc(['-triple', triple, '-disassemble', *(extra_args or [])], hex_bytes + '\n')

    lines = []
    for line in out.splitlines():
        s = line.strip()
        if not s or s.startswith('.'):
            continue
        lines.append(s.replace('\t', ' '))
    return lines
