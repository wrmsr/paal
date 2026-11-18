"""The architecture discriminator shared by the object-file writers/readers and the in-memory linker."""

from ..utils.enum import Enum


##


class Arch(Enum):
    AMD64 = 'amd64'
    ARM64 = 'arm64'
    RV64 = 'rv64'
