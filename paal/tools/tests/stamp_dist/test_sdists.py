import gzip
import os.path
import shutil
import subprocess
import tarfile

import pytest

from ...stamp_dist import AmbiguousModuleError
from ...stamp_dist import CorruptArchiveError
from ...stamp_dist import UnmatchedSpecError
from ...stamp_dist import UnsupportedArchiveError
from .building import ABOUT_SRC
from .building import SDIST_ABOUT
from .building import SDIST_NAME
from .building import SPEC
from .building import STAMPED_ABOUT_SRC
from .building import make_sdist_files
from .building import read_sdist_member
from .building import write_sdist
from .checking import TAR_BLOCK_SIZE
from .checking import TAR_RECORD_SIZE
from .checking import check_sdist_patch
from .utils import SUBPROCESS_TIMEOUT_S
from .utils import check_refuses
from .utils import read_file
from .utils import stamp_dir
from .utils import write_file


##


REVISION_SPEC_PREFIX = 'pkg.__about__:__revision__='

TAR_END_SIZE = 2 * TAR_BLOCK_SIZE


def find_members_end(tar):
    """Finds where the trailer starts in a tar stream whose last member's contents do not end in a NUL."""

    end = len(tar.rstrip(b'\0'))
    return end + -end % TAR_BLOCK_SIZE


def check_stamps(path, *, about=SDIST_ABOUT):
    old_blob = read_file(path)

    [stamped_dist] = stamp_dir(os.path.dirname(path), SPEC)

    assert stamped_dist.rewritten
    assert check_sdist_patch(old_blob, read_file(path)) == [about]
    assert read_sdist_member(path, about) == STAMPED_ABOUT_SRC


@pytest.mark.parametrize('tar_format', [tarfile.PAX_FORMAT, tarfile.GNU_FORMAT, tarfile.USTAR_FORMAT])
@pytest.mark.parametrize('compress_level', [1, 6, 9])
def test_keeps_the_tar_format_and_the_gzip_header(tmp_path, tar_format, compress_level):
    path = os.path.join(str(tmp_path), SDIST_NAME)
    write_sdist(path, make_sdist_files(), tar_format=tar_format, compress_level=compress_level)

    check_stamps(path)

    gzip_header = read_file(path)[:32]
    assert gzip_header[4:8] == (1234567890).to_bytes(4, 'little')
    assert gzip_header[10:].startswith(b'pkg-1.0.tar\0')


@pytest.mark.parametrize('tar_format', [tarfile.PAX_FORMAT, tarfile.GNU_FORMAT])
def test_patches_the_header_that_follows_extended_headers(tmp_path, tar_format):
    path = os.path.join(str(tmp_path), SDIST_NAME)
    about = 'pkg-1.0/src/' + 'deep/' * 30 + 'pkg/__about__.py'

    files = {
        'pkg-1.0/PKG-INFO': b'x',
        about: ABOUT_SRC,
        'pkg-1.0/src/pkg/ünï.txt': b'y' * 700,
    }
    write_sdist(
        path,
        files,
        tar_format=tar_format,
        amend_info=lambda info: info.pax_headers.update(comment='héllo'),  # type: ignore
    )

    check_stamps(path, about=about)


def test_keeps_a_pax_global_header(tmp_path):
    path = os.path.join(str(tmp_path), SDIST_NAME)
    write_sdist(path, make_sdist_files(), global_pax_headers={'comment': '0123456789abcdef'})

    with tarfile.open(path, 'r:gz') as tf:
        assert tf.pax_headers == {'comment': '0123456789abcdef'}
        assert tf.getmembers()[0].offset > 0

    check_stamps(path)

    with tarfile.open(path, 'r:gz') as tf:
        assert tf.pax_headers == {'comment': '0123456789abcdef'}


def test_keeps_whole_record_padding_as_the_module_grows_and_shrinks_across_blocks(tmp_path):
    block_count_changes = set()

    for pad_size in range(0, 600, 7):
        dist_dir = os.path.join(str(tmp_path), str(pad_size))
        os.mkdir(dist_dir)
        path = os.path.join(dist_dir, SDIST_NAME)
        write_sdist(path, make_sdist_files(ABOUT_SRC + b'#' * pad_size))

        original_blob = read_file(path)
        assert len(gzip.decompress(original_blob)) % TAR_RECORD_SIZE == 0

        stamp_dir(dist_dir, REVISION_SPEC_PREFIX + 'r' * 40)
        grown_blob = read_file(path)
        grown_size = len(read_sdist_member(path, SDIST_ABOUT))
        assert check_sdist_patch(original_blob, grown_blob) == [SDIST_ABOUT]

        stamp_dir(dist_dir, REVISION_SPEC_PREFIX, override=True)
        shrunk_blob = read_file(path)
        shrunk_size = len(read_sdist_member(path, SDIST_ABOUT))
        assert check_sdist_patch(grown_blob, shrunk_blob) == [SDIST_ABOUT]

        assert grown_size - shrunk_size == 40
        block_count_changes.add(-(-grown_size // TAR_BLOCK_SIZE) != -(-shrunk_size // TAR_BLOCK_SIZE))

    assert block_count_changes == {False, True}


def test_pads_to_the_fewest_whole_records_that_hold_the_end_blocks(tmp_path):
    record_count_changes = set()

    for filler_size in range(11000, 13000, 37):
        dist_dir = os.path.join(str(tmp_path), str(filler_size))
        os.mkdir(dist_dir)
        path = os.path.join(dist_dir, SDIST_NAME)

        files = make_sdist_files()
        files['pkg-1.0/filler'] = b'f' * filler_size
        write_sdist(path, files)

        old_blob = read_file(path)
        stamp_dir(dist_dir, REVISION_SPEC_PREFIX + 'r' * 500)
        new_blob = read_file(path)
        assert check_sdist_patch(old_blob, new_blob) == [SDIST_ABOUT]

        new_tar = gzip.decompress(new_blob)
        assert len(new_tar) % TAR_RECORD_SIZE == 0
        assert TAR_END_SIZE <= len(new_tar) - find_members_end(new_tar) < TAR_END_SIZE + TAR_RECORD_SIZE

        record_count_changes.add(len(new_tar) != len(gzip.decompress(old_blob)))

    assert record_count_changes == {False, True}


def test_keeps_an_unpadded_trailer_unpadded(tmp_path):
    path = os.path.join(str(tmp_path), SDIST_NAME)

    # The module goes last, sized so that stamping it takes one more block.
    files = make_sdist_files()
    files[SDIST_ABOUT] = files.pop(SDIST_ABOUT) + b'#' * 440
    write_sdist(path, files)

    tar = gzip.decompress(read_file(path))
    members_end = find_members_end(tar)
    assert (members_end + TAR_END_SIZE) % TAR_RECORD_SIZE != 0
    write_file(path, gzip.compress(tar[:members_end + TAR_END_SIZE], mtime=0))

    old_blob = read_file(path)
    stamp_dir(str(tmp_path), REVISION_SPEC_PREFIX + 'r' * 100)
    new_blob = read_file(path)
    assert check_sdist_patch(old_blob, new_blob) == [SDIST_ABOUT]

    new_tar = gzip.decompress(new_blob)
    assert len(new_tar) == members_end + TAR_BLOCK_SIZE + TAR_END_SIZE
    assert new_blob[4:8] == bytes(4)


@pytest.mark.parametrize('tar_format', ['gnu', 'posix', 'ustar', 'v7'])
def test_patches_archives_written_by_gnu_tar(tmp_path, tar_format):
    tar_exe = shutil.which('tar')
    if tar_exe is None:
        pytest.skip('needs GNU tar')

    version = subprocess.run(
        [tar_exe, '--version'],
        capture_output=True,
        timeout=SUBPROCESS_TIMEOUT_S,
        check=False,
    )
    if b'GNU tar' not in version.stdout:
        pytest.skip('needs GNU tar')

    tree_dir = os.path.join(str(tmp_path), 'tree')
    pkg_dir = os.path.join(tree_dir, 'pkg-1.0', 'src', 'pkg')
    os.makedirs(pkg_dir)
    write_file(os.path.join(tree_dir, 'pkg-1.0', 'PKG-INFO'), b'x')
    write_file(os.path.join(pkg_dir, '__init__.py'), b'')
    write_file(os.path.join(pkg_dir, '__about__.py'), ABOUT_SRC)
    os.symlink('__about__.py', os.path.join(pkg_dir, 'link.py'))

    tar_path = os.path.join(str(tmp_path), 'pkg-1.0.tar')
    subprocess.run(
        [tar_exe, f'--format={tar_format}', '-cf', tar_path, '-C', tree_dir, 'pkg-1.0'],
        timeout=SUBPROCESS_TIMEOUT_S,
        check=True,
    )

    dist_dir = os.path.join(str(tmp_path), 'dist')
    os.mkdir(dist_dir)
    path = os.path.join(dist_dir, SDIST_NAME)
    write_file(path, gzip.compress(read_file(tar_path), mtime=0))

    check_stamps(path)

    subprocess.run(
        [tar_exe, '-tzf', path],
        capture_output=True,
        timeout=SUBPROCESS_TIMEOUT_S,
        check=True,
    )


def test_finds_a_single_file_module_at_the_top_level(tmp_path):
    path = os.path.join(str(tmp_path), SDIST_NAME)
    write_sdist(path, {'pkg-1.0/PKG-INFO': b'x', 'pkg-1.0/pkg.py': ABOUT_SRC})
    old_blob = read_file(path)

    stamp_dir(str(tmp_path), 'pkg:__revision__=deadbeef')

    assert check_sdist_patch(old_blob, read_file(path)) == ['pkg-1.0/pkg.py']
    assert read_sdist_member(path, 'pkg-1.0/pkg.py') == STAMPED_ABOUT_SRC


def test_does_not_take_a_package_for_an_import_root(tmp_path):
    write_sdist(os.path.join(str(tmp_path), SDIST_NAME), make_sdist_files())

    check_refuses(str(tmp_path), UnmatchedSpecError, '__about__:__revision__=x')


def test_refuses_a_module_found_under_two_roots(tmp_path):
    files = make_sdist_files()
    files['pkg-1.0/build/lib/pkg/__about__.py'] = ABOUT_SRC
    write_sdist(os.path.join(str(tmp_path), SDIST_NAME), files)

    check_refuses(str(tmp_path), AmbiguousModuleError, SPEC)


def test_refuses_a_corrupt_gzip_stream(tmp_path):
    path = os.path.join(str(tmp_path), SDIST_NAME)
    write_sdist(path, make_sdist_files())

    blob = bytearray(read_file(path))
    blob[-6] ^= 0xFF
    write_file(path, bytes(blob))

    check_refuses(str(tmp_path), CorruptArchiveError, SPEC, match='bad gzip file')


def test_refuses_a_gzip_file_with_more_than_one_member(tmp_path):
    path = os.path.join(str(tmp_path), SDIST_NAME)
    write_sdist(path, make_sdist_files())
    write_file(path, read_file(path) + gzip.compress(b'more'))

    check_refuses(str(tmp_path), CorruptArchiveError, SPEC, match='bad gzip file')


def test_refuses_a_file_that_is_not_gzip(tmp_path):
    write_file(os.path.join(str(tmp_path), SDIST_NAME), b'hello world, definitely not gzip')

    check_refuses(str(tmp_path), CorruptArchiveError, SPEC, match='bad gzip file')


def test_refuses_data_after_the_last_member(tmp_path):
    path = os.path.join(str(tmp_path), SDIST_NAME)
    write_sdist(path, make_sdist_files())

    tar = gzip.decompress(read_file(path))
    write_file(path, gzip.compress(tar + b'junk' + bytes(TAR_BLOCK_SIZE - 4)))

    check_refuses(str(tmp_path), UnsupportedArchiveError, SPEC, match='data after the last member')


def test_refuses_a_pax_size_record(tmp_path):
    write_sdist(
        os.path.join(str(tmp_path), SDIST_NAME),
        make_sdist_files(),
        amend_info=lambda info: info.pax_headers.update(size=str(info.size)),  # type: ignore
    )

    error = check_refuses(str(tmp_path), UnsupportedArchiveError, SPEC, match='unsupported tar header layout')

    assert error.__notes__ == [SDIST_ABOUT, os.path.join(str(tmp_path), SDIST_NAME)]


def test_finds_nothing_in_an_empty_archive(tmp_path):
    write_file(os.path.join(str(tmp_path), SDIST_NAME), gzip.compress(bytes(TAR_RECORD_SIZE)))

    check_refuses(str(tmp_path), UnmatchedSpecError, SPEC)
