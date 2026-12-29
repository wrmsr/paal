# flake8: noqa: E402
"""This subpackage is for things used unavoidably by the user process - it must be kept as light as possible."""
from ...utils import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)
