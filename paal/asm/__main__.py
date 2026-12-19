"""
The asm CLI: disassemble an object file or a flat code blob to an annotated listing - the in-house disassembler,
so debugging never has to shell out to an external tool.

  python -m paal.asm dump <file.o>             # disassemble an ELF/Mach-O object's code section
  python -m paal.asm disasm <arch> <file.bin>  # disassemble a flat code blob (arch: amd64|arm64)
"""
import argparse
import sys

from .arches import Arch
from .disasm.listings import disassemble_listing
from .disasm.objects import disassemble_object


##


_ARCHES = frozendict({'amd64': Arch.AMD64, 'arm64': Arch.ARM64, 'rv64': Arch.RV64})


def _read(path: str) -> bytes:
    with open(path, 'rb') as f:
        return f.read()


def _cmd_dump(args: argparse.Namespace) -> int:
    sys.stdout.write(disassemble_object(_read(args.file), forensic=args.forensic))
    return 0


def _cmd_disasm(args: argparse.Namespace) -> int:
    arch = _ARCHES[args.arch]
    sys.stdout.write(disassemble_listing(
        arch, _read(args.file), base_address=int(args.base, 0), forensic=args.forensic,
    ))
    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog='asm', description='pure-python assembler toolbox')
    sub = parser.add_subparsers(dest='command', required=True)

    p_dump = sub.add_parser('dump', help='disassemble an ELF/Mach-O object file')
    p_dump.add_argument('file')
    p_dump.add_argument('--forensic', action='store_true', help='render undecodable bytes as data instead of failing')
    p_dump.set_defaults(func=_cmd_dump)

    p_disasm = sub.add_parser('disasm', help='disassemble a flat code blob')
    p_disasm.add_argument('arch', choices=sorted(_ARCHES))
    p_disasm.add_argument('file')
    p_disasm.add_argument('--base', default='0', help='base address (default 0)')
    p_disasm.add_argument('--forensic', action='store_true')
    p_disasm.set_defaults(func=_cmd_disasm)

    return parser


def _main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    return args.func(args)


if __name__ == '__main__':
    sys.exit(_main())
