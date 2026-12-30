import abc
import dataclasses as dc
import typing as ta

from ...utils.abstract import Abstract
from ...utils.configs import Configurable


PrecheckConfigT = ta.TypeVar('PrecheckConfigT', bound='Precheck.Config')


##


@dc.dataclass(frozen=True, kw_only=True)
class PrecheckContext:
    src_roots: ta.Sequence[str]


##


class Precheck(Configurable[PrecheckConfigT], Abstract):
    @dc.dataclass(frozen=True)
    class Config(Configurable.Config):
        pass

    @dc.dataclass(frozen=True)
    class Violation:
        pc: Precheck
        msg: str

    @abc.abstractmethod
    def run(self) -> ta.AsyncIterator[Violation]:
        raise NotImplementedError
