"""
ABI snapshot fingerprinting (`AbiFingerprint`) and host runtime probe for `x.llpy2.cimport`.

Allows `.abi.json` snapshots to pin target triple, Python version (`PY_VERSION_HEX`), `Py_GIL_DISABLED`,
`sizeof(PyObject)`, and arbitrary struct-size assertions so build-time snapshots fail closed on ABI drift.
"""
import sys
import sysconfig
import typing as ta

from paal.tools.c.targets import TargetSpec
from paal.tools.c.targets import host_target
from paal.utils import dataclasses as dc

from ..errors import CImportError


##


@dc.dataclass(frozen=True, slots=True)
class AbiFingerprint:
    """Target + runtime ABI identity stamp embedded in `.abi.json` snapshots."""

    target: str
    python_version: str | None = None
    py_version_hex: int | None = None
    py_gil_disabled: bool | None = None
    sizeof_pyobject: int | None = None
    struct_sizes: tuple[tuple[str, int], ...] = ()

    def to_dict(self) -> dict[str, ta.Any]:
        out: dict[str, ta.Any] = {'target': self.target}

        if self.python_version is not None:
            out['python_version'] = self.python_version

        if self.py_version_hex is not None:
            out['py_version_hex'] = self.py_version_hex

        if self.py_gil_disabled is not None:
            out['py_gil_disabled'] = self.py_gil_disabled

        if self.sizeof_pyobject is not None:
            out['sizeof_pyobject'] = self.sizeof_pyobject

        if self.struct_sizes:
            out['struct_sizes'] = dict(sorted(self.struct_sizes))

        return out

    @classmethod
    def from_dict(cls, data: ta.Mapping[str, ta.Any]) -> AbiFingerprint:
        raw_sizes = data.get('struct_sizes') or {}
        sizes = tuple(sorted((str(k), int(v)) for k, v in raw_sizes.items()))

        return cls(
            target=str(data['target']),
            python_version=str(data['python_version']) if data.get('python_version') is not None else None,
            py_version_hex=int(data['py_version_hex']) if data.get('py_version_hex') is not None else None,
            py_gil_disabled=bool(data['py_gil_disabled']) if data.get('py_gil_disabled') is not None else None,
            sizeof_pyobject=int(data['sizeof_pyobject']) if data.get('sizeof_pyobject') is not None else None,
            struct_sizes=sizes,
        )

    def verify_against(self, expected: AbiFingerprint) -> None:
        """Raise `CImportError` if any stamped ABI field mismatches `expected`."""

        mismatches: list[str] = []

        if self.target != expected.target:
            mismatches.append(f'target {self.target!r} != {expected.target!r}')

        if (
            self.python_version is not None and
            expected.python_version is not None and
            self.python_version != expected.python_version
        ):
            mismatches.append(f'python_version {self.python_version!r} != {expected.python_version!r}')

        if (
            self.py_version_hex is not None and
            expected.py_version_hex is not None and
            self.py_version_hex != expected.py_version_hex
        ):
            mismatches.append(f'py_version_hex {self.py_version_hex:#x} != {expected.py_version_hex:#x}')

        if (
            self.py_gil_disabled is not None and
            expected.py_gil_disabled is not None and
            self.py_gil_disabled != expected.py_gil_disabled
        ):
            mismatches.append(f'py_gil_disabled {self.py_gil_disabled!r} != {expected.py_gil_disabled!r}')

        if (
            self.sizeof_pyobject is not None and
            expected.sizeof_pyobject is not None and
            self.sizeof_pyobject != expected.sizeof_pyobject
        ):
            mismatches.append(f'sizeof_pyobject {self.sizeof_pyobject} != {expected.sizeof_pyobject}')

        if self.struct_sizes and expected.struct_sizes:
            exp_map = dict(expected.struct_sizes)
            for sname, sz in self.struct_sizes:
                if sname in exp_map and exp_map[sname] != sz:
                    mismatches.append(f'sizeof({sname}) {sz} != {exp_map[sname]}')

        if mismatches:
            raise CImportError('ABI fingerprint mismatch: ' + '; '.join(mismatches))


def host_runtime_fingerprint(
        *,
        target: TargetSpec | None = None,
        include_python: bool = True,
        struct_sizes: ta.Mapping[str, int] | None = None,
) -> AbiFingerprint:
    """Capture an `AbiFingerprint` describing the current host target and running Python interpreter."""

    eff_target = target if target is not None else host_target()
    sizes = tuple(sorted((str(k), int(v)) for k, v in struct_sizes.items())) if struct_sizes else ()

    if not include_python:
        return AbiFingerprint(target=eff_target.name, struct_sizes=sizes)

    vi = sys.version_info
    py_ver = f'{vi.major}.{vi.minor}.{vi.micro}'
    gil_disabled = bool(sysconfig.get_config_var('Py_GIL_DISABLED'))

    return AbiFingerprint(
        target=eff_target.name,
        python_version=py_ver,
        py_version_hex=int(sys.hexversion),
        py_gil_disabled=gil_disabled,
        sizeof_pyobject=int(object.__basicsize__),
        struct_sizes=sizes,
    )
