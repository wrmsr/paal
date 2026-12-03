import os.path

import pytest

from .building import SDIST_ABOUT
from .building import SDIST_NAME
from .building import SPEC
from .building import STAMPED_ABOUT_SRC
from .building import WHEEL_ABOUT
from .building import WHEEL_NAME
from .building import read_sdist_member
from .building import read_wheel_member
from .building import write_dists
from .utils import run_cli
from .utils import snapshot_dir


##


OTHER_ABOUT_SRC = b"__revision__ = 'other'\n"

NOT_MODIFIED_LINE = 'no dist was modified\n'


def test_stamps_the_default_dist_dir(tmp_path):
    dist_dir = os.path.join(str(tmp_path), 'dist')
    os.mkdir(dist_dir)
    wheel_path, sdist_path = write_dists(dist_dir)

    proc = run_cli(SPEC, cwd=str(tmp_path))

    rel_wheel_path = os.path.join('dist', WHEEL_NAME)
    rel_sdist_path = os.path.join('dist', SDIST_NAME)
    assert proc.returncode == 0
    assert proc.stderr == ''
    assert proc.stdout.splitlines() == [
        f"{rel_wheel_path}: {WHEEL_ABOUT}: __revision__ = 'deadbeef' (was None)",
        f"{rel_sdist_path}: {SDIST_ABOUT}: __revision__ = 'deadbeef' (was None)",
        f'rewrote {rel_wheel_path}',
        f'rewrote {rel_sdist_path}',
    ]
    assert read_wheel_member(wheel_path, WHEEL_ABOUT) == STAMPED_ABOUT_SRC
    assert read_sdist_member(sdist_path, SDIST_ABOUT) == STAMPED_ABOUT_SRC


@pytest.mark.parametrize('dist_dir_flag', ['-d', '--dist-dir'])
def test_says_what_is_already_stamped(tmp_path, dist_dir_flag):
    dist_dir = str(tmp_path)
    wheel_path, sdist_path = write_dists(dist_dir, STAMPED_ABOUT_SRC)
    before = snapshot_dir(dist_dir)

    proc = run_cli(dist_dir_flag, dist_dir, SPEC)

    assert proc.returncode == 0
    assert proc.stderr == ''
    assert proc.stdout.splitlines() == [
        f"{wheel_path}: {WHEEL_ABOUT}: __revision__ is already 'deadbeef'",
        f"{sdist_path}: {SDIST_ABOUT}: __revision__ is already 'deadbeef'",
    ]
    assert snapshot_dir(dist_dir) == before


def test_refuses_another_value_and_points_at_override(tmp_path):
    dist_dir = str(tmp_path)
    wheel_path, sdist_path = write_dists(dist_dir, OTHER_ABOUT_SRC)
    before = snapshot_dir(dist_dir)

    proc = run_cli('-d', dist_dir, SPEC)

    assert proc.returncode == 1
    assert proc.stdout == ''
    assert proc.stderr == (
        f"error: {wheel_path}: {WHEEL_ABOUT}: __revision__ is 'other', not None (use --override to replace it)\n" +
        NOT_MODIFIED_LINE
    )
    assert snapshot_dir(dist_dir) == before

    proc = run_cli('-d', dist_dir, '--override', SPEC)

    assert proc.returncode == 0
    assert proc.stderr == ''
    assert proc.stdout.splitlines() == [
        f"{wheel_path}: {WHEEL_ABOUT}: __revision__ = 'deadbeef' (was 'other')",
        f"{sdist_path}: {SDIST_ABOUT}: __revision__ = 'deadbeef' (was 'other')",
        f'rewrote {wheel_path}',
        f'rewrote {sdist_path}',
    ]
    assert read_wheel_member(wheel_path, WHEEL_ABOUT) == b"__revision__ = 'deadbeef'\n"
    assert read_sdist_member(sdist_path, SDIST_ABOUT) == b"__revision__ = 'deadbeef'\n"


@pytest.mark.parametrize('dry_run_flag', ['-n', '--dry-run'])
def test_dry_run_writes_nothing(tmp_path, dry_run_flag):
    dist_dir = str(tmp_path)
    wheel_path, sdist_path = write_dists(dist_dir)
    before = snapshot_dir(dist_dir)

    proc = run_cli('-d', dist_dir, dry_run_flag, SPEC)

    assert proc.returncode == 0
    assert proc.stderr == ''
    assert proc.stdout.splitlines() == [
        f"{wheel_path}: {WHEEL_ABOUT}: __revision__ = 'deadbeef' (was None)",
        f"{sdist_path}: {SDIST_ABOUT}: __revision__ = 'deadbeef' (was None)",
        'dry run: no dist was modified',
    ]
    assert snapshot_dir(dist_dir) == before


def test_takes_the_value_verbatim(tmp_path):
    dist_dir = str(tmp_path)
    wheel_path, _ = write_dists(dist_dir)

    proc = run_cli('-d', dist_dir, 'pkg.__about__:__revision__= "quoted" = \'it\' \\n ')

    assert proc.returncode == 0
    assert read_wheel_member(wheel_path, WHEEL_ABOUT).splitlines()[1] == (
        b'__revision__: str | None = \' "quoted" = \\\'it\\\' \\\\n \'  # c'
    )


def test_reports_a_spec_that_matches_nothing(tmp_path):
    dist_dir = str(tmp_path)
    write_dists(dist_dir)
    before = snapshot_dir(dist_dir)

    proc = run_cli('-d', dist_dir, SPEC, 'nope:attr=x')

    assert proc.returncode == 1
    assert proc.stdout == ''
    assert proc.stderr == f'error: no dist in {dist_dir} contains the module for: nope:attr\n' + NOT_MODIFIED_LINE
    assert snapshot_dir(dist_dir) == before


def test_reports_a_dir_without_dists(tmp_path):
    dist_dir = str(tmp_path)

    proc = run_cli('-d', dist_dir, SPEC)

    assert proc.returncode == 1
    assert proc.stdout == ''
    assert proc.stderr == f'error: no *.whl or *.tar.gz files in {dist_dir}\n' + NOT_MODIFIED_LINE


def test_reports_a_missing_dir(tmp_path):
    proc = run_cli(SPEC, cwd=str(tmp_path))

    assert proc.returncode == 1
    assert proc.stdout == ''
    assert proc.stderr.startswith('error: ')
    assert 'dist' in proc.stderr
    assert 'Traceback' not in proc.stderr


@pytest.mark.parametrize('args', [
    ['pkg.__about__:__revision__'],
    ['pkg.__about__=x'],
    [':attr=x'],
    ['pkg.:attr=x'],
    ['pkg:1attr=x'],
    ['pkg:attr =x'],
    [SPEC, 'pkg.__about__:__revision__=other'],
    ['--no-such-flag', SPEC],
])
def test_exits_with_a_usage_error_for_bad_arguments(tmp_path, args):
    dist_dir = str(tmp_path)
    write_dists(dist_dir)
    before = snapshot_dir(dist_dir)

    proc = run_cli('-d', dist_dir, *args)

    assert proc.returncode == 2
    assert proc.stdout == ''
    assert proc.stderr.startswith('usage: ')
    assert snapshot_dir(dist_dir) == before


def test_help_shows_the_module_docstring():
    proc = run_cli('--help')

    assert proc.returncode == 0
    assert 'Stamps string constants into modules inside already-built sdists and wheels.' in proc.stdout
    assert '--override' in proc.stdout
