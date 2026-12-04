from . import _rt
from .utils import dataclasses as dc


##


@dc.dataclass(frozen=True, slots=True)
class Target:
    arch: str
    platform: str


def get_native_target() -> Target:
    info = _rt.get_build_info()
    return Target(
        arch=info['machine'],
        platform=info['platform'],
    )
