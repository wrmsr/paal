"""`Generator` interface and `Generation` result record supporting two-stage (`pre_slots` / `post_slots`) pregen."""
import abc
import dataclasses as dc
import typing as ta

from ...abstract import Abstract
from ..processing.base import ProcessingContext
from .ops import Op
from .values import Bindings


##


GenerationStage: ta.TypeAlias = ta.Literal['pre_slots', 'post_slots']


@dc.dataclass(frozen=True)
class Generation:
    ops: ta.Sequence[Op]
    bindings: Bindings | None = dc.field(default=None, kw_only=True)
    stage: GenerationStage = dc.field(default='pre_slots', kw_only=True)


class Generator(Abstract):
    """
    Declarative code generator for one dataclass concern.

    `check(ctx)` and `cache_key(ctx)` run before pregen lookup and must never build source strings or inspect opaque
    runtime values. `generate(ctx)` runs ONLY on pregen cache miss (or during `make gen`).
    """

    stage: ta.ClassVar[GenerationStage] = 'pre_slots'
    cache_version: ta.ClassVar[int | None] = None
    cache_schema: ta.ClassVar[tuple[type, ...]] = ()

    def check(self, ctx: ProcessingContext) -> None:
        pass

    def cache_key(self, ctx: ProcessingContext) -> ta.Any:
        return ()

    @abc.abstractmethod
    def generate(self, ctx: ProcessingContext) -> Generation | None:
        raise NotImplementedError
