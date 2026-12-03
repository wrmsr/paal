import os.path
import subprocess
import sys

import pytest

from ....utils import check
from ....utils.debug import maybe_shell_wrap_exec
from ...stamp_dist import DistDirStamper
from ...stamp_dist import DistStamper
from ...stamp_dist import SourceAttrSetter
from ...stamp_dist import StampedDist
from ...stamp_dist import StampError
from ...stamp_dist import parse_stamp_specs


##


SUBPROCESS_TIMEOUT_S = 5 * 60


def read_file(path: str) -> bytes:
    with open(path, 'rb') as f:
        return f.read()


def write_file(path: str, data: bytes) -> None:
    with open(path, 'wb') as f:
        f.write(data)


def snapshot_dir(dir_path: str) -> dict[str, bytes | None]:
    """Returns the contents of every file in the directory, and None for anything else in it."""

    snapshot: dict[str, bytes | None] = {}
    for name in sorted(os.listdir(dir_path)):
        path = os.path.join(dir_path, name)
        snapshot[name] = read_file(path) if os.path.isfile(path) else None

    return snapshot


def stamp_dir(
        dist_dir: str,
        *spec_strs: str,
        override: bool = False,
        dry_run: bool = False,
) -> list[StampedDist]:
    dist_dir_stamper = DistDirStamper(
        dist_stamper=DistStamper(
            attr_setter=SourceAttrSetter(override=override),
        ),
        dry_run=dry_run,
    )

    return dist_dir_stamper.stamp(dist_dir, parse_stamp_specs(spec_strs))


def check_refuses(
        dist_dir: str,
        error_type: type[StampError],
        *spec_strs: str,
        match: str | None = None,
        override: bool = False,
) -> StampError:
    """Checks that stamping raises exactly the given type of error, and leaves the directory exactly as it was."""

    before = snapshot_dir(dist_dir)

    with pytest.raises(error_type, match=match) as exc_info:
        stamp_dir(dist_dir, *spec_strs, override=override)

    assert type(exc_info.value) is error_type
    assert snapshot_dir(dist_dir) == before

    return exc_info.value


def run_cli(*args: str, cwd: str | None = None) -> subprocess.CompletedProcess[str]:
    module_name = DistDirStamper.__module__

    root_module = __import__(__name__.partition('.')[0])
    root_dir = os.path.dirname(os.path.abspath(check.not_none(root_module.__file__)))

    python_path = os.environ.get('PYTHONPATH')

    return subprocess.run(
        maybe_shell_wrap_exec(sys.executable, '-m', module_name, *args),
        cwd=cwd,
        env={
            **os.environ,
            'PYTHONPATH': os.pathsep.join([root_dir, python_path] if python_path else [root_dir]),
        },
        capture_output=True,
        text=True,
        timeout=SUBPROCESS_TIMEOUT_S,
        check=False,
    )
