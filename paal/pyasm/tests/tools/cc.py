"""Test-only C compiler/linker driver: link a pyasm object against a C driver and run it (native amd64)."""
import os.path
import subprocess
import tempfile

from .probes import require_tool


##


def link_and_run(
        compiler: str,
        obj: bytes,
        driver_c: str,
        *,
        argv: tuple[str, ...] = (),
) -> subprocess.CompletedProcess:
    cc = require_tool(compiler)
    with tempfile.TemporaryDirectory() as td:
        obj_path = os.path.join(td, 'pyasm.o')
        with open(obj_path, 'wb') as f:
            f.write(obj)
        drv_path = os.path.join(td, 'driver.c')
        with open(drv_path, 'w') as f:
            f.write(driver_c)
        exe_path = os.path.join(td, 'a.out')

        link = subprocess.run(  # noqa: S603
            [cc, drv_path, obj_path, '-o', exe_path],
            capture_output=True,
            check=False,
            timeout=300,
        )
        if link.returncode != 0:
            raise RuntimeError(f'{compiler} link failed:\n{link.stderr.decode("utf-8", "replace")}')

        return subprocess.run(  # noqa: S603
            [exe_path, *argv],
            capture_output=True,
            check=False,
            timeout=300,
        )
