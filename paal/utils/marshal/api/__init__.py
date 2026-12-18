# ruff: noqa: I001
# flake8: noqa: E402
from ... import dataclasses as _dc


_dc.init_package(
    globals(),
    codegen=True,
    codegen_inproc=True,
)
