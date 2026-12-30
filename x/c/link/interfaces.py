"""Abstract pure-Python linker interface and link input/output records."""
import abc
import typing as ta

from paal.asm.modules import Module
from paal.utils import dataclasses as dc
from paal.utils.abstract import Abstract

from ..configs import LinkConfig
from ..vfs import VirtualFs


##


@dc.dataclass(frozen=True, slots=True)
class LinkInput:
    name: str
    asm_module: Module | None = None
    raw_bytes: bytes | None = None


@dc.dataclass(frozen=True, slots=True)
class LinkOutput:
    data: bytes
    entry_addr: int
    needed_libraries: tuple[str, ...] = ()
    defined_symbols: ta.Mapping[str, int] = dc.field(default_factory=dict)


class ObjectLinker(Abstract):
    """Links compiled modules, object files, and libraries into a native executable or relocatable object."""

    @abc.abstractmethod
    def link(
            self,
            inputs: ta.Sequence[LinkInput],
            *,
            config: LinkConfig,
            vfs: VirtualFs,
    ) -> LinkOutput:
        raise NotImplementedError
