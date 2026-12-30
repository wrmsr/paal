"""Abstract C preprocessor interface."""
import abc

from paal.utils import dataclasses as dc
from paal.utils.abstract import Abstract

from ..configs import PreprocessConfig
from ..targets import TargetSpec
from ..vfs import VirtualFs


##


@dc.dataclass(frozen=True, slots=True)
class PreprocessResult:
    source: str
    filename: str
    included_files: tuple[str, ...] = ()


class Preprocessor(Abstract):
    """Quarantined preprocessor interface turning C source + VFS into preprocessed C source."""

    @abc.abstractmethod
    def preprocess(
            self,
            source: str,
            *,
            filename: str,
            target: TargetSpec,
            config: PreprocessConfig,
            vfs: VirtualFs,
    ) -> PreprocessResult:
        raise NotImplementedError
