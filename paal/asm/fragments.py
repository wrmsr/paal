"""
A Fragment is the result of finishing a CodeBuffer: final bytes plus their unresolved edges (relocations) and the
offsets of every label bound inside it. Fragments are position-independent - placing one into a Module section rebases
its relocations and rewrites label-targeted ones into symbol-plus-addend form.
"""
import typing as ta

from ..utils import dataclasses as dc
from .errors import LabelError
from .labels import Label
from .relocations import Relocation


##


@dc.dataclass(frozen=True, slots=True)
@dc.class_options(no_gc=True, unboxed='auto')
class Fragment:
    data: bytes = dc.field(metadata=dc.field_options(repr_fn='short').metadata)
    relocations: ta.Sequence[Relocation] = dc.field(default=()) | dc.field_options(repr_fn='short')
    label_offsets: ta.Mapping[Label, int] = dc.field(default_factory=dict) | dc.field_options(repr_fn='short')
    alignment: int = 1

    def named_label_offsets(self) -> dict[str, int]:
        out: dict[str, int] = {}
        for l, o in self.label_offsets.items():
            if l.name is None:
                continue
            if l.name in out:
                raise LabelError(f'duplicate label name in fragment: {l.name!r}')
            out[l.name] = o
        return out
