import io
import os.path
import struct
import zipfile
import zlib

import pytest

from ...stamp_dist import AmbiguousModuleError
from ...stamp_dist import AttrNotFoundError
from ...stamp_dist import CorruptArchiveError
from ...stamp_dist import UnmatchedSpecError
from ...stamp_dist import UnsupportedArchiveError
from .building import ABOUT_SRC
from .building import SPEC
from .building import STAMPED_ABOUT_SRC
from .building import WHEEL_ABOUT
from .building import WHEEL_NAME
from .building import WHEEL_RECORD
from .building import make_record
from .building import make_wheel_files
from .building import read_wheel_member
from .building import write_wheel
from .checking import ZIP_DATA_DESCRIPTOR_FLAG
from .checking import check_wheel_patch
from .utils import check_refuses
from .utils import read_file
from .utils import stamp_dir
from .utils import write_file


##


class UnseekableWriter(io.RawIOBase):
    """Has zipfile write as it does to a stream, with each member's sizes in a data descriptor after its data."""

    def __init__(self, f):
        super().__init__()

        self._f = f

    def writable(self):
        return True

    def write(self, b):
        return self._f.write(b)


def check_stamps(path, *, about=WHEEL_ABOUT):
    old_blob = read_file(path)

    [stamped_dist] = stamp_dir(os.path.dirname(path), SPEC)

    assert stamped_dist.rewritten
    assert set(check_wheel_patch(old_blob, read_file(path))) == {about, WHEEL_RECORD}
    assert read_wheel_member(path, about) == STAMPED_ABOUT_SRC


def test_stamps_the_module_and_its_record_line(tmp_path):
    path = os.path.join(str(tmp_path), WHEEL_NAME)
    write_wheel(path, make_wheel_files())
    old_record = read_wheel_member(path, WHEEL_RECORD)

    check_stamps(path)

    old_lines = old_record.splitlines(keepends=True)
    new_lines = read_wheel_member(path, WHEEL_RECORD).splitlines(keepends=True)
    assert [new != old for old, new in zip(old_lines, new_lines, strict=True)] == [
        old.startswith(WHEEL_ABOUT.encode() + b',') for old in old_lines
    ]


def test_keeps_member_metadata(tmp_path):
    path = os.path.join(str(tmp_path), WHEEL_NAME)

    with zipfile.ZipFile(path, 'w') as zf:
        zf.comment = b'an archive comment'
        zf.writestr(zipfile.ZipInfo('pkg/'), b'')

        for i, (name, data) in enumerate(make_wheel_files().items()):
            info = zipfile.ZipInfo(name, date_time=(1999 + i, 1, 2, 3, 4, 6))
            info.compress_type = zipfile.ZIP_STORED if i % 2 else zipfile.ZIP_DEFLATED
            info.external_attr = (0o100640 + i) << 16
            info.create_system = 3
            info.comment = b'c%d' % i
            info.extra = struct.pack('<HH4s', 0xCAFE, 4, b'abcd')
            zf.writestr(info, data)

    with zipfile.ZipFile(path) as zf:
        assert zf.getinfo(WHEEL_ABOUT).compress_type == zipfile.ZIP_STORED
        assert zf.getinfo(WHEEL_RECORD).compress_type == zipfile.ZIP_DEFLATED

    check_stamps(path)


def test_keeps_the_data_descriptors_of_untouched_members(tmp_path):
    path = os.path.join(str(tmp_path), WHEEL_NAME)

    with open(path, 'wb') as f, zipfile.ZipFile(UnseekableWriter(f), 'w', zipfile.ZIP_DEFLATED) as zf:
        for name, data in make_wheel_files().items():
            zf.writestr(name, data)

    with zipfile.ZipFile(path) as zf:
        assert all(info.flag_bits & ZIP_DATA_DESCRIPTOR_FLAG for info in zf.infolist())

    check_stamps(path)

    with zipfile.ZipFile(path) as zf:
        assert [info.filename for info in zf.infolist() if not info.flag_bits & ZIP_DATA_DESCRIPTOR_FLAG] == [
            WHEEL_ABOUT,
            WHEEL_RECORD,
        ]


def test_keeps_a_central_directory_order_that_differs_from_the_physical_one(tmp_path):
    path = os.path.join(str(tmp_path), WHEEL_NAME)
    files = make_wheel_files()
    names = list(files)

    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED) as zf:
        for name in reversed(names):
            zf.writestr(name, files[name])
        zf.filelist.sort(key=lambda info: names.index(info.filename))

    with zipfile.ZipFile(path) as zf:
        infos = zf.infolist()
        assert [info.filename for info in infos] == names
        assert infos[0].header_offset > infos[-1].header_offset

    check_stamps(path)


@pytest.mark.parametrize('lib', ['purelib', 'platlib'])
def test_finds_modules_under_data_dirs_and_keeps_the_record_layout(tmp_path, lib):
    path = os.path.join(str(tmp_path), WHEEL_NAME)
    about = f'pkg-1.0.data/{lib}/pkg/__about__.py'

    files = {
        about: ABOUT_SRC,
        'pkg/we,ird.txt': b'x',
        'pkg-1.0.dist-info/WHEEL': b'w',
    }
    files[WHEEL_RECORD] = make_record(files, algorithm='sha512', line_terminator='\r\n')
    write_wheel(path, files)

    check_stamps(path, about=about)

    record_lines = read_wheel_member(path, WHEEL_RECORD).splitlines(keepends=True)
    assert len(record_lines) == len(files)
    assert all(line.endswith(b'\r\n') for line in record_lines)
    assert record_lines[0].startswith(about.encode() + b',sha512=')
    assert record_lines[1].startswith(b'"pkg/we,ird.txt",sha512=')


def test_does_not_take_data_dirs_other_than_the_libs_for_import_roots(tmp_path):
    files = make_wheel_files(extra_files={'pkg-1.0.data/scripts/pkg/__about__.py': ABOUT_SRC})
    write_wheel(os.path.join(str(tmp_path), WHEEL_NAME), files)

    check_stamps(os.path.join(str(tmp_path), WHEEL_NAME))


def test_does_not_take_a_crc_of_all_ones_for_zip64(tmp_path):
    path = os.path.join(str(tmp_path), WHEEL_NAME)
    all_ones_crc_data = bytes.fromhex('ffffffff')
    assert zlib.crc32(all_ones_crc_data) == 0xFFFFFFFF

    write_wheel(path, make_wheel_files(extra_files={'pkg/ffff.bin': all_ones_crc_data}))

    check_stamps(path)


def test_refuses_zip64_entries(tmp_path):
    with zipfile.ZipFile(os.path.join(str(tmp_path), WHEEL_NAME), 'w', zipfile.ZIP_DEFLATED) as zf:
        for name, data in make_wheel_files().items():
            with zf.open(name, 'w', force_zip64=True) as f:
                f.write(data)

    check_refuses(str(tmp_path), UnsupportedArchiveError, SPEC, match='zip64')


def test_refuses_entries_with_a_zip64_extra_record(tmp_path):
    with zipfile.ZipFile(os.path.join(str(tmp_path), WHEEL_NAME), 'w', zipfile.ZIP_DEFLATED) as zf:
        for name, data in make_wheel_files().items():
            info = zipfile.ZipInfo(name)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.extra = struct.pack('<HH2sHHQQ', 0xCAFE, 2, b'ab', 1, 16, len(data), len(data))
            zf.writestr(info, data)

    check_refuses(str(tmp_path), UnsupportedArchiveError, SPEC, match='zip64')


def test_refuses_compression_methods_it_cannot_write(tmp_path):
    pytest.importorskip('bz2')
    write_wheel(os.path.join(str(tmp_path), WHEEL_NAME), make_wheel_files(), compression=zipfile.ZIP_BZIP2)

    check_refuses(str(tmp_path), UnsupportedArchiveError, SPEC, match='compression method 12')


def test_refuses_data_before_the_archive(tmp_path):
    path = os.path.join(str(tmp_path), WHEEL_NAME)
    write_wheel(path, make_wheel_files())
    write_file(path, b'#!/bin/sh\n' + read_file(path))

    check_refuses(str(tmp_path), UnsupportedArchiveError, SPEC, match='unsupported zip layout')


def test_refuses_a_truncated_file(tmp_path):
    path = os.path.join(str(tmp_path), WHEEL_NAME)
    write_wheel(path, make_wheel_files())
    write_file(path, read_file(path)[:-30])

    check_refuses(str(tmp_path), CorruptArchiveError, SPEC, match='bad zip file')


def test_refuses_signed_wheels(tmp_path):
    files = make_wheel_files(extra_files={WHEEL_RECORD + '.jws': b'{}'})
    write_wheel(os.path.join(str(tmp_path), WHEEL_NAME), files)

    check_refuses(str(tmp_path), UnsupportedArchiveError, SPEC, match='signed')


@pytest.mark.parametrize(('record', 'match'), [
    (WHEEL_RECORD.encode() + b',,\n', 'not listed in RECORD'),
    (WHEEL_ABOUT.encode() + b',,\n', 'cannot update the entry'),
    (WHEEL_ABOUT.encode() + b',nope=abc,3\n', 'cannot update the entry'),
])
def test_refuses_a_record_it_cannot_update(tmp_path, record, match):
    write_wheel(os.path.join(str(tmp_path), WHEEL_NAME), make_wheel_files(record=record))

    check_refuses(str(tmp_path), UnsupportedArchiveError, SPEC, match=match)


def test_refuses_a_wheel_without_one_record(tmp_path):
    files = make_wheel_files()
    del files[WHEEL_RECORD]
    write_wheel(os.path.join(str(tmp_path), WHEEL_NAME), files)

    check_refuses(str(tmp_path), UnsupportedArchiveError, SPEC, match='RECORD')


def test_refuses_a_module_that_is_also_a_package(tmp_path):
    files = make_wheel_files(extra_files={'pkg/__about__/__init__.py': ABOUT_SRC})
    write_wheel(os.path.join(str(tmp_path), WHEEL_NAME), files)

    check_refuses(str(tmp_path), AmbiguousModuleError, SPEC)


def test_refuses_specs_that_name_nothing_in_the_wheel(tmp_path):
    write_wheel(os.path.join(str(tmp_path), WHEEL_NAME), make_wheel_files())

    check_refuses(str(tmp_path), UnmatchedSpecError, 'pkgg.__about__:__revision__=x')
    check_refuses(str(tmp_path), UnmatchedSpecError, '__about__:__revision__=x')
    check_refuses(str(tmp_path), AttrNotFoundError, 'pkg.__about__:__revison__=x')
