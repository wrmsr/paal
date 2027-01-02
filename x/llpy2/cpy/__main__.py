"""
CPython ABI snapshot CLI (`python -m x.llpy2.cpy`) emitting fingerprinted `.abi.json` snapshots and `.pyi` stubs
for `glue`, `rt`, and `middle` profiles, plus fast runtime fingerprint verification.
"""
import argparse
import typing as ta
from pathlib import Path

from ..cimport import CHeaderModule
from .glue import CPYTHON_GLUE_FUNCTIONS
from .glue import CPYTHON_GLUE_MACROS
from .glue import CPYTHON_GLUE_STRUCTS
from .glue import probe_cpython_header
from .middle import MIDDLE_CPYTHON_FUNCTIONS
from .middle import MIDDLE_CPYTHON_MACROS
from .middle import MIDDLE_CPYTHON_STRUCTS
from .middle import probe_middle_cpython_header


##


RT_EXTRA_STRUCTS: tuple[str, ...] = (
    'PyVarObject',
    'PyListObject',
    'PyTupleObject',
    'PyDictObject',
    'PyFloatObject',
    'PyASCIIObject',
    'PyBytesObject',
    'PyMutex',
)

RT_EXTRA_MACROS: tuple[str, ...] = (
    'Py_TPFLAGS_BASETYPE',
    'Py_TPFLAGS_LONG_SUBCLASS',
    'Py_TPFLAGS_LIST_SUBCLASS',
    'Py_TPFLAGS_TUPLE_SUBCLASS',
    'Py_TPFLAGS_BYTES_SUBCLASS',
    'Py_TPFLAGS_UNICODE_SUBCLASS',
    'Py_TPFLAGS_DICT_SUBCLASS',
)

RT_EXTRA_FUNCTIONS: tuple[str, ...] = (
    'PyErr_NoMemory',
    'PyMutex_Lock',
    'PyMutex_Unlock',
    'PyCallable_Check',
    'PyInterpreterState_Get',
)


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog='python -m x.llpy2.cpy',
        description='Generate and verify fingerprinted CPython 3.15t .abi.json snapshots and .pyi stubs.',
    )
    p.add_argument('--verify', type=Path, help='Verify an existing CPython .abi.json snapshot against this runtime.')
    p.add_argument(
        '--profile',
        choices=('glue', 'rt', 'middle'),
        default='glue',
        help='Curated CPython ABI profile to snapshot (default: glue).',
    )
    p.add_argument('--python-include-dir', type=str, default=None, help='Override CPython include directory.')
    p.add_argument('--out-json', type=Path, help='Write fingerprinted .abi.json snapshot to this path.')
    p.add_argument('--out-pyi', type=Path, help='Write generated .pyi stub to this path.')
    p.add_argument('--indent', type=int, default=0, help='JSON indentation (default: 0 for compact).')
    return p


def main(argv: ta.Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.verify is not None:
        CHeaderModule.from_json(args.verify.read_text(), verify_fingerprint=True)
        print(f'OK: verified {args.verify}')
        return 0

    if args.profile == 'middle':
        hdr = probe_middle_cpython_header(python_include_dir=args.python_include_dir)
        structs = MIDDLE_CPYTHON_STRUCTS
        funcs = MIDDLE_CPYTHON_FUNCTIONS
        macros = MIDDLE_CPYTHON_MACROS
    elif args.profile == 'rt':
        hdr = probe_cpython_header(
            python_include_dir=args.python_include_dir,
            extra_macros=RT_EXTRA_MACROS,
        )
        structs = tuple(dict.fromkeys((*CPYTHON_GLUE_STRUCTS, *RT_EXTRA_STRUCTS)))
        funcs = tuple(dict.fromkeys((*CPYTHON_GLUE_FUNCTIONS, *RT_EXTRA_FUNCTIONS)))
        macros = tuple(dict.fromkeys((*CPYTHON_GLUE_MACROS, *RT_EXTRA_MACROS)))
    else:
        hdr = probe_cpython_header(python_include_dir=args.python_include_dir)
        structs = CPYTHON_GLUE_STRUCTS
        funcs = CPYTHON_GLUE_FUNCTIONS
        macros = CPYTHON_GLUE_MACROS

    present_structs = tuple(s for s in structs if s in hdr.typedefs or s in hdr.struct_tags)
    present_funcs = tuple(f for f in funcs if f in hdr.functions)
    present_macros = tuple(m for m in macros if m in hdr.constants)

    fp = hdr.build_fingerprint(include_python=True, check_structs=('PyObject', 'PyTypeObject'))

    if args.out_json is not None:
        args.out_json.write_text(hdr.to_json(
            structs=present_structs,
            functions=present_funcs,
            constants=present_macros,
            fingerprint=fp,
            indent=args.indent if args.indent > 0 else None,
        ))

    if args.out_pyi is not None:
        args.out_pyi.write_text(hdr.emit_pyi(
            structs=present_structs,
            functions=present_funcs,
            constants=present_macros,
        ))

    return 0


if __name__ == '__main__':
    raise SystemExit(main())
