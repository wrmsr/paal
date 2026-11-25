"""Test-only tool discovery: find external oracle binaries, skipping tests cleanly when they are absent."""
import functools
import shutil

import pytest


##


@functools.cache
def find_tool(name: str) -> str | None:
    return shutil.which(name)


def require_tool(name: str) -> str:
    path = find_tool(name)
    if path is None:
        pytest.skip(f'required tool not available: {name}')
    return path
