"""Compares a dist from before and after stamping, using only the standard library's own archive readers."""
import csv
import gzip
import io
import tarfile
import typing as ta
import zipfile

from .building import hash_for_record


##


ZIP_DATA_DESCRIPTOR_FLAG = 0x08

ZIP_INFO_ATTRS: ta.Sequence[str] = (
    'filename',
    'date_time',
    'compress_type',
    'comment',
    'extra',
    'create_system',
    'create_version',
    'extract_version',
    'reserved',
    'flag_bits',
    'volume',
    'internal_attr',
    'external_attr',
)

GZIP_FIXED_HEADER_SIZE = 10
GZIP_FNAME_FLAG = 0x08

TAR_BLOCK_SIZE = 512
TAR_RECORD_SIZE = 20 * TAR_BLOCK_SIZE


def get_zip_metadata(info: zipfile.ZipInfo) -> dict[str, ta.Any]:
    return {attr: getattr(info, attr) for attr in ZIP_INFO_ATTRS}


def slice_zip_local_record(blob: bytes, zf: zipfile.ZipFile, info: zipfile.ZipInfo) -> bytes:
    offsets = [*sorted(i.header_offset for i in zf.infolist()), zf.start_dir]
    return blob[info.header_offset:offsets[offsets.index(info.header_offset) + 1]]


def read_record_rows(zf: zipfile.ZipFile) -> list[list[str]]:
    [record_name] = [name for name in zf.namelist() if name.endswith('.dist-info/RECORD')]
    return list(csv.reader(io.StringIO(zf.read(record_name).decode('utf-8'), newline='')))


def check_wheel_record(zf: zipfile.ZipFile) -> None:
    rows = read_record_rows(zf)
    assert sorted(row[0] for row in rows) == sorted(name for name in zf.namelist() if not name.endswith('/'))

    for path, hashed, size in rows:
        if path.endswith('.dist-info/RECORD'):
            assert (hashed, size) == ('', '')
            continue

        data = zf.read(path)
        assert hashed == hash_for_record(data, algorithm=hashed.partition('=')[0])
        assert int(size) == len(data)


def check_wheel_patch(old_blob: bytes, new_blob: bytes) -> list[str]:
    """
    Checks that the new wheel is the old one except for the contents of some members, with a RECORD that verifies, and
    returns the names of those members.
    """

    with zipfile.ZipFile(io.BytesIO(old_blob)) as old_zf, zipfile.ZipFile(io.BytesIO(new_blob)) as new_zf:
        assert new_zf.testzip() is None
        assert new_zf.comment == old_zf.comment

        old_infos = old_zf.infolist()
        new_infos = new_zf.infolist()
        assert [info.filename for info in new_infos] == [info.filename for info in old_infos]
        assert (
            [info.filename for info in sorted(new_infos, key=lambda info: info.header_offset)] ==
            [info.filename for info in sorted(old_infos, key=lambda info: info.header_offset)]
        )

        changed: list[str] = []
        for old_info, new_info in zip(old_infos, new_infos):
            if new_zf.read(new_info) != old_zf.read(old_info):
                changed.append(old_info.filename)

                # A changed member's sizes are written into its header, so it no longer has a data descriptor.
                assert get_zip_metadata(new_info) == {
                    **get_zip_metadata(old_info),
                    'flag_bits': old_info.flag_bits & ~ZIP_DATA_DESCRIPTOR_FLAG,
                }

            else:
                assert get_zip_metadata(new_info) == get_zip_metadata(old_info)
                assert (
                    slice_zip_local_record(new_blob, new_zf, new_info) ==
                    slice_zip_local_record(old_blob, old_zf, old_info)
                )

        assert [row[0] for row in read_record_rows(new_zf)] == [row[0] for row in read_record_rows(old_zf)]
        check_wheel_record(new_zf)

    return changed


def slice_gzip_header(blob: bytes) -> bytes:
    size = GZIP_FIXED_HEADER_SIZE
    if blob[3] & GZIP_FNAME_FLAG:
        size = blob.index(b'\0', size) + 1

    return blob[:size]


def get_tar_metadata(member: tarfile.TarInfo) -> dict[str, ta.Any]:
    metadata = dict(member.get_info())
    del metadata['size']
    del metadata['chksum']

    return {
        **metadata,
        'pax_headers': dict(member.pax_headers),
    }


def read_tar_member(tf: tarfile.TarFile, member: tarfile.TarInfo) -> bytes:
    if not member.isreg():
        return b''

    f = tf.extractfile(member)
    assert f is not None
    return f.read()


def check_sdist_patch(old_blob: bytes, new_blob: bytes) -> list[str]:
    """
    Checks that the new sdist is the old one except for the contents of some members, down to the gzip header and the
    raw tar headers of every other member, and returns the names of those members.
    """

    assert slice_gzip_header(new_blob) == slice_gzip_header(old_blob)

    old_tar = gzip.decompress(old_blob)
    new_tar = gzip.decompress(new_blob)

    assert len(new_tar) % TAR_BLOCK_SIZE == 0
    assert (len(new_tar) % TAR_RECORD_SIZE == 0) == (len(old_tar) % TAR_RECORD_SIZE == 0)
    assert new_tar.endswith(bytes(2 * TAR_BLOCK_SIZE))

    with (
        tarfile.open(fileobj=io.BytesIO(old_tar), mode='r:') as old_tf,
        tarfile.open(fileobj=io.BytesIO(new_tar), mode='r:') as new_tf,
    ):
        old_members = old_tf.getmembers()
        new_members = new_tf.getmembers()
        assert [get_tar_metadata(member) for member in new_members] == [
            get_tar_metadata(member) for member in old_members
        ]

        changed: list[str] = []
        for old_member, new_member in zip(old_members, new_members):
            if read_tar_member(new_tf, new_member) != read_tar_member(old_tf, old_member):
                changed.append(old_member.name)

            else:
                assert (
                    new_tar[new_member.offset:new_member.offset_data] ==
                    old_tar[old_member.offset:old_member.offset_data]
                )

    return changed
