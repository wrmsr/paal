import dataclasses as dc
import typing as ta

from ....utils.manifests.globals import global_manifest_loader
from ..base import Precheck
from ..base import PrecheckContext


##


class ManifestsPrecheck(Precheck['ManifestsPrecheck.Config']):
    @dc.dataclass(frozen=True)
    class Config(Precheck.Config):
        pass

    def __init__(self, context: PrecheckContext, config: Config = Config()) -> None:
        super().__init__(config)

        self._context = context

    async def run(self) -> ta.AsyncGenerator[Precheck.Violation]:
        try:
            global_manifest_loader().load()
        except Exception as e:  # noqa
            yield Precheck.Violation(self, f'Error loading manifests: {e!r}')
