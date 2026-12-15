import dataclasses as dc
import typing as ta

from .codegen import _GenClass
from .codegen import _GenFunc
from .context import _ClassProcessingContext


##


class _AspectProcessor:
    def __init__(self, ctx: _ClassProcessingContext) -> None:
        super().__init__()

        self._ctx = ctx

    @dc.dataclass(frozen=True, kw_only=True)
    class _ProcessResult:
        funcs: ta.Sequence[_GenFunc] | None = None
        classes: ta.Sequence[_GenClass] | None = None
        extra_slots: ta.Sequence[dc.Field] | None = None
        use_struct_cache_hash: bool = False
        post_rebuild: ta.Callable[[type], None] | None = None

    def process(self) -> _ProcessResult | None:
        raise NotImplementedError
