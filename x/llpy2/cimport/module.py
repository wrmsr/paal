"""
Introspected C header ABI module (`CHeaderModule`) with `.pyi` stub emission, JSON snapshots, and fingerprint checks.
"""
import json
import typing as ta

from paal.tools.c.targets import TargetSpec
from paal.tools.c.types import ArrayType
from paal.tools.c.types import CType
from paal.tools.c.types import EnumType
from paal.tools.c.types import FloatKind
from paal.tools.c.types import FloatType
from paal.tools.c.types import FuncType
from paal.tools.c.types import IntType
from paal.tools.c.types import LayoutCalculator
from paal.tools.c.types import PtrType
from paal.tools.c.types import RecordLayout
from paal.tools.c.types import RecordRefType
from paal.tools.c.types import RecordRegistry
from paal.tools.c.types import VoidType
from paal.tools.c.types import strip_atomic
from paal.utils import dataclasses as dc

from ..errors import CImportError
from .fingerprint import AbiFingerprint
from .fingerprint import host_runtime_fingerprint
from .snapshot import decode_header_snapshot
from .snapshot import encode_header_snapshot


##


def _ctype_to_pyi(ty: CType, layout: LayoutCalculator, known_structs: set[str]) -> str:
    if isinstance(ty, VoidType):
        return 'void'

    raw = strip_atomic(ty)
    is_atom = raw is not ty
    inner = _ctype_to_pyi_inner(raw, layout, known_structs)
    return f'Atomic[{inner}]' if is_atom else inner


def _ctype_to_pyi_inner(ty: CType, layout: LayoutCalculator, known_structs: set[str]) -> str:
    if isinstance(ty, VoidType):
        return 'void'

    if isinstance(ty, IntType):
        if ty.is_bool:
            return 'bool_'
        bits = layout.size_of(ty) * 8
        return f'{"i" if ty.signed else "u"}{bits}'

    if isinstance(ty, EnumType):
        return 'i32'

    if isinstance(ty, FloatType):
        return 'f32' if ty.kind is FloatKind.FLOAT else 'f64'

    if isinstance(ty, PtrType):
        return f'Ptr[{_ctype_to_pyi(ty.pointee, layout, known_structs)}]'

    if isinstance(ty, ArrayType):
        n = ty.length if ty.length is not None else 0
        return f'Array[{_ctype_to_pyi(ty.elem, layout, known_structs)}, ta.Literal[{n}]]'

    if isinstance(ty, RecordRefType):
        if ty.tag and ty.tag in known_structs:
            return ty.tag
        return 'ta.Any'

    return 'ta.Any'


@dc.dataclass(frozen=True, slots=True)
class CHeaderModule:
    """Introspected ABI facts extracted from C headers for a specific `TargetSpec`."""

    target: TargetSpec
    records: RecordRegistry
    layout: LayoutCalculator
    typedefs: ta.Mapping[str, CType]
    struct_tags: ta.Mapping[str, RecordRefType]
    functions: ta.Mapping[str, FuncType]
    constants: ta.Mapping[str, int]
    fingerprint: AbiFingerprint | None = None

    def resolve_record(self, name: str) -> RecordRefType:
        td = self.typedefs.get(name)
        if isinstance(td, RecordRefType):
            return td

        ref = self.struct_tags.get(name)
        if ref is not None:
            return ref

        raise CImportError(f'C struct/union {name!r} not found in imported headers')

    def record_layout(self, name: str) -> RecordLayout:
        return self.layout.record_layout(self.resolve_record(name).record_id)

    def sizeof(self, name: str) -> int:
        if name in self.typedefs:
            return self.layout.size_of(self.typedefs[name])
        return self.layout.size_of(self.resolve_record(name))

    def alignof(self, name: str) -> int:
        if name in self.typedefs:
            return self.layout.align_of(self.typedefs[name])
        return self.layout.align_of(self.resolve_record(name))

    def offsetof(self, struct_name: str, field_name: str) -> int:
        rl = self.record_layout(struct_name)
        fl = rl.by_name.get(field_name)
        if fl is None:
            raise CImportError(f'C struct {struct_name!r} has no field {field_name!r}')
        return fl.offset

    def field_type(self, struct_name: str, field_name: str) -> CType:
        rl = self.record_layout(struct_name)
        fl = rl.by_name.get(field_name)
        if fl is None:
            raise CImportError(f'C struct {struct_name!r} has no field {field_name!r}')
        return fl.ty

    def func_sig(self, name: str) -> FuncType:
        fn = self.functions.get(name)
        if fn is None:
            raise CImportError(f'C function {name!r} not found in imported headers')
        return fn

    def const(self, name: str) -> int:
        if name not in self.constants:
            raise CImportError(f'C constant {name!r} not found in imported headers')
        return self.constants[name]

    def build_fingerprint(
            self,
            *,
            include_python: bool = True,
            check_structs: ta.Sequence[str] = (),
    ) -> AbiFingerprint:
        """Build an `AbiFingerprint` stamped from this header's target, constants, and struct sizes."""

        sizes = {sname: self.sizeof(sname) for sname in check_structs}

        if not include_python:
            return AbiFingerprint(
                target=self.target.name,
                struct_sizes=tuple(sorted(sizes.items())),
            )

        host_fp = host_runtime_fingerprint(target=self.target, include_python=True)
        py_ver_hex = self.constants.get('PY_VERSION_HEX', host_fp.py_version_hex)
        py_gil_disabled = (
            bool(self.constants['Py_GIL_DISABLED'])
            if 'Py_GIL_DISABLED' in self.constants
            else host_fp.py_gil_disabled
        )
        sizeof_pyobj = (
            self.sizeof('PyObject')
            if ('PyObject' in self.typedefs or 'PyObject' in self.struct_tags)
            else host_fp.sizeof_pyobject
        )

        return AbiFingerprint(
            target=self.target.name,
            python_version=host_fp.python_version,
            py_version_hex=py_ver_hex,
            py_gil_disabled=py_gil_disabled,
            sizeof_pyobject=sizeof_pyobj,
            struct_sizes=tuple(sorted(sizes.items())),
        )

    def verify_fingerprint(self, expected: AbiFingerprint | None = None) -> None:
        """Verify this module's embedded `fingerprint` against `expected` (default: current host runtime)."""

        if self.fingerprint is None:
            raise CImportError('CHeaderModule snapshot does not carry an ABI fingerprint')

        eff_expected = (
            expected
            if expected is not None
            else host_runtime_fingerprint(
                include_python=(
                    self.fingerprint.python_version is not None or
                    self.fingerprint.py_version_hex is not None or
                    self.fingerprint.py_gil_disabled is not None or
                    self.fingerprint.sizeof_pyobject is not None
                ),
            )
        )
        self.fingerprint.verify_against(eff_expected)

    def emit_pyi(
            self,
            *,
            structs: ta.Sequence[str] = (),
            functions: ta.Sequence[str] = (),
            constants: ta.Sequence[str] = (),
    ) -> str:
        """Emit a mypy/PyCharm-friendly `.pyi` stub module for selected C structs, functions, and constants."""

        lines = [
            '"""Auto-generated by `x.llpy2.cimport` from C headers."""',
            'import typing as ta',
            '',
            'from x.llpy2.types import Array',
            'from x.llpy2.types import Atomic',
            'from x.llpy2.types import Ptr',
            'from x.llpy2.types import bool_',
            'from x.llpy2.types import f32',
            'from x.llpy2.types import f64',
            'from x.llpy2.types import i8',
            'from x.llpy2.types import i16',
            'from x.llpy2.types import i32',
            'from x.llpy2.types import i64',
            'from x.llpy2.types import u8',
            'from x.llpy2.types import u16',
            'from x.llpy2.types import u32',
            'from x.llpy2.types import u64',
            'from x.llpy2.types import void',
            '',
        ]

        if constants:
            for cname in constants:
                if cname in self.constants:
                    lines.append(f'{cname}: ta.Final[int] = {self.const(cname)}')
            lines.append('')

        emitted_structs = set(structs)
        for sname in structs:
            rl = self.record_layout(sname)
            lines.append(f'class {sname}:')
            if not rl.fields:
                lines.append('    pass')
            else:
                for fl in rl.fields:
                    if not fl.name:
                        continue
                    py_ty = _ctype_to_pyi(fl.ty, self.layout, emitted_structs)
                    lines.append(f'    {fl.name}: {py_ty}  # offset={fl.offset}')
            lines.append('')

        for fname in functions:
            fsig = self.func_sig(fname)
            p_strs = [
                f'{p.name or f"arg{i}"}: {_ctype_to_pyi(p.ty, self.layout, emitted_structs)}'
                for i, p in enumerate(fsig.params)
            ]
            if fsig.vararg:
                p_strs.append('*args: ta.Any')
            ret_s = _ctype_to_pyi(fsig.ret, self.layout, emitted_structs)
            lines.append(f'def {fname}({", ".join(p_strs)}) -> {ret_s}: ...')

        return '\n'.join(lines) + '\n'

    def to_snapshot(
            self,
            *,
            structs: ta.Sequence[str] | None = None,
            functions: ta.Sequence[str] | None = None,
            constants: ta.Sequence[str] | None = None,
            fingerprint: AbiFingerprint | None = None,
    ) -> dict[str, ta.Any]:
        """Export a portable build-time ABI snapshot dict with transitive record-closure pruning."""

        sel_typedefs: dict[str, CType] = {}
        sel_tags: dict[str, RecordRefType] = {}

        if structs is None:
            sel_typedefs = dict(self.typedefs)
            sel_tags = dict(self.struct_tags)
        else:
            for sname in structs:
                if sname in self.typedefs:
                    sel_typedefs[sname] = self.typedefs[sname]
                if sname in self.struct_tags:
                    sel_tags[sname] = self.struct_tags[sname]
                elif sname not in sel_typedefs:
                    sel_tags[sname] = self.resolve_record(sname)

        sel_funcs: dict[str, FuncType] = (
            dict(self.functions)
            if functions is None
            else {fname: self.func_sig(fname) for fname in functions}
        )
        sel_consts: dict[str, int] = (
            dict(self.constants)
            if constants is None
            else {cname: self.const(cname) for cname in constants if cname in self.constants}
        )

        eff_fp = fingerprint if fingerprint is not None else self.fingerprint
        return encode_header_snapshot(
            target=self.target,
            records=self.records,
            sel_typedefs=sel_typedefs,
            sel_tags=sel_tags,
            sel_funcs=sel_funcs,
            sel_consts=sel_consts,
            fingerprint=eff_fp,
        )

    def to_json(
            self,
            *,
            structs: ta.Sequence[str] | None = None,
            functions: ta.Sequence[str] | None = None,
            constants: ta.Sequence[str] | None = None,
            fingerprint: AbiFingerprint | None = None,
            indent: int | None = None,
    ) -> str:
        return json.dumps(
            self.to_snapshot(
                structs=structs,
                functions=functions,
                constants=constants,
                fingerprint=fingerprint,
            ),
            indent=indent,
            sort_keys=True,
        )

    @classmethod
    def from_snapshot(
            cls,
            data: ta.Mapping[str, ta.Any],
            *,
            verify_fingerprint: AbiFingerprint | bool = False,
    ) -> CHeaderModule:
        """Reconstruct a `CHeaderModule` in sub-millisecond time without invoking the C preprocessor or parser."""

        target, records, layout, typedefs, struct_tags, functions, constants, fp = decode_header_snapshot(data)
        mod = cls(
            target=target,
            records=records,
            layout=layout,
            typedefs=typedefs,
            struct_tags=struct_tags,
            functions=functions,
            constants=constants,
            fingerprint=fp,
        )

        if verify_fingerprint is True:
            mod.verify_fingerprint()
        elif isinstance(verify_fingerprint, AbiFingerprint):
            mod.verify_fingerprint(verify_fingerprint)

        return mod

    @classmethod
    def from_json(
            cls,
            text: str,
            *,
            verify_fingerprint: AbiFingerprint | bool = False,
    ) -> CHeaderModule:
        return cls.from_snapshot(json.loads(text), verify_fingerprint=verify_fingerprint)
