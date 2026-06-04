"""
Test-only no-libc runner: write a flat blob as an ELF executable with a fixed entry, link it with the cross linker,
and run it under qemu-user. Used to prove the arm64 assembler/linker pipeline end-to-end without a cross libc - the
assembled program issues raw syscalls and its exit status is the assertion.
"""
import os.path
import subprocess
import tempfile

from .probes import find_tool
from .probes import require_tool


##


def have_arm64_runner() -> bool:
    return find_tool('aarch64-linux-gnu-ld') is not None and find_tool('qemu-aarch64') is not None


def run_arm64_blob(text_bytes: bytes, *, entry: str = '_start', argv: tuple[str, ...] = ()) -> int:
    """Links a single .text blob (already assembled) at a fixed address and runs it under qemu, returning exit code."""

    ld = require_tool('aarch64-linux-gnu-ld')
    qemu = require_tool('qemu-aarch64')

    with tempfile.TemporaryDirectory() as td:
        # wrap the raw bytes in an object via the assembler's .incbin is overkill; instead emit an ELF with ld script
        blob_path = os.path.join(td, 'text.bin')
        with open(blob_path, 'wb') as f:
            f.write(text_bytes)

        # a tiny object that incbin's the blob into an executable .text with _start at its head
        s_path = os.path.join(td, 'wrap.s')
        with open(s_path, 'w') as f:
            f.write(f'.text\n.globl {entry}\n{entry}:\n.incbin "{blob_path}"\n')
        obj_path = os.path.join(td, 'wrap.o')
        as_tool = require_tool('aarch64-linux-gnu-as')
        _run([as_tool, s_path, '-o', obj_path])

        elf_path = os.path.join(td, 'a.out')
        _run([ld, obj_path, '-o', elf_path, '-e', entry])

        proc = subprocess.run(  # noqa: S603
            [qemu, elf_path, *argv],
            capture_output=True,
            check=False,
            timeout=300,
        )
        return proc.returncode


def link_elf_and_run_arm64(obj: bytes, *, entry: str = '_start', argv: tuple[str, ...] = ()) -> int:
    """Links a relocatable arm64 ELF object into an executable with the cross linker and runs it under qemu."""

    ld = require_tool('aarch64-linux-gnu-ld')
    qemu = require_tool('qemu-aarch64')

    with tempfile.TemporaryDirectory() as td:
        obj_path = os.path.join(td, 'pyasm.o')
        with open(obj_path, 'wb') as f:
            f.write(obj)
        elf_path = os.path.join(td, 'a.out')
        _run([ld, obj_path, '-o', elf_path, '-e', entry])
        proc = subprocess.run(  # noqa: S603
            [qemu, elf_path, *argv],
            capture_output=True,
            check=False,
            timeout=300,
        )
        return proc.returncode


def _run(cmd: list[str]) -> None:
    proc = subprocess.run(cmd, capture_output=True, check=False, timeout=300)  # noqa: S603
    if proc.returncode != 0:
        raise RuntimeError(f'{cmd[0]} failed:\n{proc.stderr.decode("utf-8", "replace")}')
