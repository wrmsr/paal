import dataclasses as dc
import typing as ta

from .codegen import GenClass
from .codegen import GenFunc
from .context import ProcessingContext


##


class ProcessingAspect:
    def __init__(self, ctx: ProcessingContext) -> None:
        super().__init__()

        self._ctx = ctx

    @dc.dataclass(frozen=True, kw_only=True)
    class _ProcessResult:
        funcs: ta.Sequence[GenFunc] | None = None
        classes: ta.Sequence[GenClass] | None = None
        extra_slots: ta.Sequence[dc.Field] | None = None
        use_struct_cache_hash: bool = False
        post_rebuild: ta.Callable[[type], None] | None = None

    def process(self) -> _ProcessResult | None:
        raise NotImplementedError
