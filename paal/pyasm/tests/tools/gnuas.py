"""Test-only GNU as driver - the cross-check oracle (native and cross binutils)."""
import os.path
import subprocess
import tempfile

from .probes import require_tool


##


def assemble_object(as_tool: str, text: str) -> bytes:
    tool = require_tool(as_tool)
    with tempfile.TemporaryDirectory() as td:
        obj_path = os.path.join(td, 'out.o')
        proc = subprocess.run(  # noqa: S603
            [tool, '-o', obj_path],
            input=text.encode('utf-8'),
            capture_output=True,
            check=False,
            timeout=300,
        )
        if proc.returncode != 0:
            raise RuntimeError(f'{as_tool} failed:\n{proc.stderr.decode("utf-8", "replace")}')
        with open(obj_path, 'rb') as f:
            return f.read()
