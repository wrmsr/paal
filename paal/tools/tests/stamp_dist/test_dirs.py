import os.path
import stat

import pytest

from ...stamp_dist import AttrAlreadySetError
from ...stamp_dist import AttrNotFoundError
from ...stamp_dist import AttrStamp
from ...stamp_dist import NoDistsError
from ...stamp_dist import StampedDist
from ...stamp_dist import StampSpec
from ...stamp_dist import UnmatchedSpecError
from .building import ABOUT_SRC
from .building import SDIST_ABOUT
from .building import SDIST_NAME
from .building import SPEC
from .building import STAMPED_ABOUT_SRC
from .building import WHEEL_ABOUT
from .building import WHEEL_NAME
from .building import WHEEL_RECORD
from .building import make_sdist_files
from .building import make_wheel_files
from .building import read_sdist_member
from .building import read_wheel_member
from .building import write_dists
from .building import write_sdist
from .building import write_wheel
from .checking import check_sdist_patch
from .checking import check_wheel_patch
from .utils import check_refuses
from .utils import read_file
from .utils import snapshot_dir
from .utils import stamp_dir
from .utils import write_file


##


REVISION_SPEC = StampSpec(module='pkg.__about__', attr='__revision__', value='deadbeef')

OTHER_ABOUT_SRC = b"__revision__ = 'other'\n"


def test_stamps_every_dist_that_has_the_module(tmp_path):
    dist_dir = str(tmp_path)
    wheel_path, sdist_path = write_dists(dist_dir)
    before = snapshot_dir(dist_dir)

    stamped_dists = stamp_dir(dist_dir, SPEC)

    assert stamped_dists == [
        StampedDist(
            path=wheel_path,
            attr_stamps=[AttrStamp(spec=REVISION_SPEC, member=WHEEL_ABOUT, old_value=None)],
            rewritten=True,
        ),
        StampedDist(
            path=sdist_path,
            attr_stamps=[AttrStamp(spec=REVISION_SPEC, member=SDIST_ABOUT, old_value=None)],
            rewritten=True,
        ),
    ]

    assert sorted(os.listdir(dist_dir)) == [WHEEL_NAME, SDIST_NAME]
    assert set(check_wheel_patch(before[WHEEL_NAME], read_file(wheel_path))) == {WHEEL_ABOUT, WHEEL_RECORD}  # type: ignore  # noqa
    assert check_sdist_patch(before[SDIST_NAME], read_file(sdist_path)) == [SDIST_ABOUT]  # type: ignore
    assert read_wheel_member(wheel_path, WHEEL_ABOUT) == STAMPED_ABOUT_SRC
    assert read_sdist_member(sdist_path, SDIST_ABOUT) == STAMPED_ABOUT_SRC


def test_skips_dists_without_the_module(tmp_path):
    dist_dir = str(tmp_path)
    wheel_path, _ = write_dists(dist_dir)

    other_path = os.path.join(dist_dir, 'other-2.0.tar.gz')
    write_sdist(other_path, {'other-2.0/PKG-INFO': b'x', 'other-2.0/src/other/__about__.py': ABOUT_SRC})
    other_blob = read_file(other_path)
    other_ino = os.stat(other_path).st_ino

    stamped_dists = stamp_dir(dist_dir, SPEC)

    assert [(os.path.basename(sd.path), sd.rewritten, len(sd.attr_stamps)) for sd in stamped_dists] == [
        ('other-2.0.tar.gz', False, 0),
        (WHEEL_NAME, True, 1),
        (SDIST_NAME, True, 1),
    ]
    assert read_file(other_path) == other_blob
    assert os.stat(other_path).st_ino == other_ino
    assert read_wheel_member(wheel_path, WHEEL_ABOUT) == STAMPED_ABOUT_SRC


def test_stamps_several_attrs_of_a_module_in_one_rewrite(tmp_path):
    dist_dir = str(tmp_path)
    wheel_path, sdist_path = write_dists(dist_dir)

    stamped_dists = stamp_dir(dist_dir, SPEC, 'pkg.__about__:__flavor__=spicy = hot')

    expected_src = b"# about\n__revision__: str | None = 'deadbeef'  # c\n__flavor__ = 'spicy = hot'\n"
    assert [len(sd.attr_stamps) for sd in stamped_dists] == [2, 2]
    assert read_wheel_member(wheel_path, WHEEL_ABOUT) == expected_src
    assert read_sdist_member(sdist_path, SDIST_ABOUT) == expected_src


def test_does_not_rewrite_dists_that_are_already_stamped(tmp_path):
    dist_dir = str(tmp_path)
    wheel_path, sdist_path = write_dists(dist_dir)

    stamp_dir(dist_dir, SPEC)
    before = snapshot_dir(dist_dir)
    inos = [os.stat(path).st_ino for path in (wheel_path, sdist_path)]

    for override in (False, True):
        stamped_dists = stamp_dir(dist_dir, SPEC, override=override)

        assert [sd.rewritten for sd in stamped_dists] == [False, False]
        assert [attr_stamp.old_value for sd in stamped_dists for attr_stamp in sd.attr_stamps] == ['deadbeef'] * 2
        assert snapshot_dir(dist_dir) == before
        assert [os.stat(path).st_ino for path in (wheel_path, sdist_path)] == inos


def test_rewrites_only_the_dists_that_need_it(tmp_path):
    dist_dir = str(tmp_path)
    wheel_path = os.path.join(dist_dir, WHEEL_NAME)
    write_wheel(wheel_path, make_wheel_files(STAMPED_ABOUT_SRC))
    sdist_path = os.path.join(dist_dir, SDIST_NAME)
    write_sdist(sdist_path, make_sdist_files())

    wheel_blob = read_file(wheel_path)
    wheel_ino = os.stat(wheel_path).st_ino
    sdist_ino = os.stat(sdist_path).st_ino

    stamped_dists = stamp_dir(dist_dir, SPEC)

    assert [sd.rewritten for sd in stamped_dists] == [False, True]
    assert read_file(wheel_path) == wheel_blob
    assert os.stat(wheel_path).st_ino == wheel_ino
    assert os.stat(sdist_path).st_ino != sdist_ino
    assert read_sdist_member(sdist_path, SDIST_ABOUT) == STAMPED_ABOUT_SRC


def test_refuses_another_value_unless_overriding(tmp_path):
    dist_dir = str(tmp_path)
    wheel_path, sdist_path = write_dists(dist_dir, OTHER_ABOUT_SRC)

    error = check_refuses(dist_dir, AttrAlreadySetError, SPEC)

    assert str(error) == "__revision__ is 'other', not None"
    assert error.__notes__ == [WHEEL_ABOUT, wheel_path]

    stamped_dists = stamp_dir(dist_dir, SPEC, override=True)

    assert [sd.rewritten for sd in stamped_dists] == [True, True]
    assert [attr_stamp.old_value for sd in stamped_dists for attr_stamp in sd.attr_stamps] == ['other'] * 2
    assert read_wheel_member(wheel_path, WHEEL_ABOUT) == b"__revision__ = 'deadbeef'\n"
    assert read_sdist_member(sdist_path, SDIST_ABOUT) == b"__revision__ = 'deadbeef'\n"


def test_replaces_no_dist_when_a_later_one_refuses(tmp_path):
    dist_dir = str(tmp_path)

    # The wheel sorts first and can be stamped, so it has been staged by the time the sdist refuses.
    write_wheel(os.path.join(dist_dir, WHEEL_NAME), make_wheel_files())
    sdist_path = os.path.join(dist_dir, SDIST_NAME)
    write_sdist(sdist_path, make_sdist_files(OTHER_ABOUT_SRC))

    error = check_refuses(dist_dir, AttrAlreadySetError, SPEC)

    assert error.__notes__ == [SDIST_ABOUT, sdist_path]


def test_replaces_no_dist_when_a_spec_matches_none_of_them(tmp_path):
    dist_dir = str(tmp_path)
    write_dists(dist_dir)

    error = check_refuses(dist_dir, UnmatchedSpecError, SPEC, 'nope:attr=x', 'pkg.nope:attr=x')

    assert 'nope:attr, pkg.nope:attr' in str(error)


def test_replaces_no_dist_when_an_attr_is_missing(tmp_path):
    dist_dir = str(tmp_path)
    wheel_path, _ = write_dists(dist_dir)

    error = check_refuses(dist_dir, AttrNotFoundError, SPEC, 'pkg.__about__:__revison__=x')

    assert error.__notes__ == [WHEEL_ABOUT, wheel_path]


def test_dry_run_reports_but_writes_nothing(tmp_path):
    dist_dir = str(tmp_path)
    write_dists(dist_dir)
    before = snapshot_dir(dist_dir)

    stamped_dists = stamp_dir(dist_dir, SPEC, dry_run=True)

    assert [(sd.rewritten, len(sd.attr_stamps)) for sd in stamped_dists] == [(False, 1), (False, 1)]
    assert snapshot_dir(dist_dir) == before


@pytest.mark.parametrize('mode', [0o600, 0o644, 0o664])
def test_keeps_file_modes(tmp_path, mode):
    dist_dir = str(tmp_path)
    paths = write_dists(dist_dir)
    for path in paths:
        os.chmod(path, mode)

    stamp_dir(dist_dir, SPEC)

    assert [stat.S_IMODE(os.stat(path).st_mode) for path in paths] == [mode, mode]


def test_ignores_everything_but_dist_files(tmp_path):
    dist_dir = str(tmp_path)
    write_dists(dist_dir)
    write_file(os.path.join(dist_dir, 'notes.txt'), b'hi')
    write_file(os.path.join(dist_dir, 'pkg-1.0.zip'), b'not looked at')
    os.mkdir(os.path.join(dist_dir, 'dir.whl'))
    os.mkdir(os.path.join(dist_dir, 'dir.tar.gz'))

    stamped_dists = stamp_dir(dist_dir, SPEC)

    assert [os.path.basename(sd.path) for sd in stamped_dists] == [WHEEL_NAME, SDIST_NAME]
    assert sorted(os.listdir(dist_dir)) == sorted([
        WHEEL_NAME,
        SDIST_NAME,
        'notes.txt',
        'pkg-1.0.zip',
        'dir.whl',
        'dir.tar.gz',
    ])
    assert read_file(os.path.join(dist_dir, 'notes.txt')) == b'hi'


def test_does_nothing_without_specs(tmp_path):
    dist_dir = str(tmp_path)
    write_dists(dist_dir)
    before = snapshot_dir(dist_dir)

    stamped_dists = stamp_dir(dist_dir)

    assert [(sd.rewritten, len(sd.attr_stamps)) for sd in stamped_dists] == [(False, 0), (False, 0)]
    assert snapshot_dir(dist_dir) == before


def test_refuses_a_dir_without_dists(tmp_path):
    dist_dir = str(tmp_path)
    write_file(os.path.join(dist_dir, 'notes.txt'), b'hi')

    check_refuses(dist_dir, NoDistsError, SPEC)


def test_raises_the_os_error_for_a_missing_dir(tmp_path):
    with pytest.raises(FileNotFoundError):
        stamp_dir(os.path.join(str(tmp_path), 'missing'), SPEC)
