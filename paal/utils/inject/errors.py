import typing as ta

from .. import dataclasses as dc
from .keychain import KeyChain
from .keys import Key


##


@dc.dataclass()
class BaseKeyError(Exception):
    key: Key

    source: ta.Any = None
    name: str | None = None


@dc.dataclass()
class UnboundKeyError(BaseKeyError):
    chain: KeyChain | None = None

    def __str__(self) -> str:
        parts = [f'Unbound key: {self.key!r}']
        if self.chain:
            parts.append(f'Provision path:\n{self.chain.render()}')
        return '\n'.join(parts)


@dc.dataclass()
class ConflictingKeyError(BaseKeyError):
    pass


@dc.dataclass()
class DuplicateMapKeyError(BaseKeyError):
    map_key: ta.Any = None


@dc.dataclass()
class CyclicDependencyError(BaseKeyError):
    chain: KeyChain | None = None
    wait_chain: KeyChain | None = None

    def __str__(self) -> str:
        parts = [f'Cyclic dependency: {self.key!r}']
        if self.chain:
            parts.append(f'Provision path:\n{self.chain.render()}')
        if self.wait_chain:
            if len(self.wait_chain) == 1:
                parts.append(f'Waiting for own in-progress provision: {self.wait_chain[0]!r}')
            else:
                parts.append(f'Provision wait cycle:\n{self.wait_chain.render(tail=[self.wait_chain[0]])}')
        return '\n'.join(parts)


##


@dc.dataclass()
class DeadInjectorError(Exception):
    pass
