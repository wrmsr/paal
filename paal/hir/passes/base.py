import abc

from ...utils.abstract import Abstract
from ..ir.graphs import Graph


##


class Pass(Abstract):
    """A transformation of a graph, in place. Whether it changed anything is its answer."""

    @property
    @abc.abstractmethod
    def name(self) -> str:
        raise NotImplementedError

    @abc.abstractmethod
    def run(self, graph: Graph) -> bool:
        raise NotImplementedError
