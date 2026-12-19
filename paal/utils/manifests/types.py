import dataclasses as dc
import typing as ta


##


@ta.final
@dc.dataclass(frozen=True, slots=True)
class RawManifest:
    """One serialized manifest record as stored in `.manifests.json`."""

    module: str  # Root-relative dotted module path ('' for root __init__, '.foo.bar' otherwise)
    line: int
    cls: str  # Root-relative ('.foo.Bar') or absolute ('pkg.foo.Bar') manifest class path
    value: ta.Mapping[str, ta.Any]  # Serialized dataclass fields (omitting 'module' and null-default fields)
