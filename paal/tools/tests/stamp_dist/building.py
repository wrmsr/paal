"""Builds small but real wheels and sdists, using only the standard library, for the tests to stamp."""
import base64
import csv
import gzip
import hashlib
import io
import os.path
import random
import tarfile
import typing as ta
import zipfile


##


SPEC = 'pkg.__about__:__revision__=deadbeef'

ABOUT_SRC = b'# about\n__revision__: str | None = None  # c\n__flavor__ = None\n'
STAMPED_ABOUT_SRC = b"# about\n__revision__: str | None = 'deadbeef'  # c\n__flavor__ = None\n"

WHEEL_NAME = 'pkg-1.0-py3-none-any.whl'
WHEEL_ABOUT = 'pkg/__about__.py'
WHEEL_RECORD = 'pkg-1.0.dist-info/RECORD'

SDIST_NAME = 'pkg-1.0.tar.gz'
SDIST_ABOUT = 'pkg-1.0/src/pkg/__about__.py'


def hash_for_record(data: bytes, *, algorithm: str = 'sha256') -> str:
    digest = hashlib.new(algorithm, data).digest()
    return algorithm + '=' + base64.urlsafe_b64encode(digest).rstrip(b'=').decode('ascii')


def make_record(
        files: ta.Mapping[str, bytes],
        *,
        algorithm: str = 'sha256',
        line_terminator: str = '\n',
) -> bytes:
    out = io.StringIO()
    writer = csv.writer(out, lineterminator=line_terminator)

    for name, data in files.items():
        writer.writerow([name, hash_for_record(data, algorithm=algorithm), len(data)])
    writer.writerow([WHEEL_RECORD, '', ''])

    return out.getvalue().encode('utf-8')


def make_wheel_files(
        src: bytes = ABOUT_SRC,
        *,
        extra_files: ta.Mapping[str, bytes] | None = None,
        record: bytes | None = None,
) -> dict[str, bytes]:
    files = {
        'pkg/__init__.py': b'',
        WHEEL_ABOUT: src,
        'pkg/noise.bin': random.Random(0).randbytes(3000),
        'pkg/zeros.bin': bytes(5000),
        'pkg-1.0.dist-info/METADATA': b'Metadata-Version: 2.1\nName: pkg\nVersion: 1.0\n',
        'pkg-1.0.dist-info/WHEEL': b'Wheel-Version: 1.0\nRoot-Is-Purelib: true\nTag: py3-none-any\n',
        **(extra_files or {}),
    }

    files[WHEEL_RECORD] = record if record is not None else make_record(files)

    return files


def write_wheel(
        path: str,
        files: ta.Mapping[str, bytes],
        *,
        compression: int = zipfile.ZIP_DEFLATED,
) -> None:
    with zipfile.ZipFile(path, 'w', compression) as zf:
        for name, data in files.items():
            zf.writestr(name, data)


def read_wheel_member(path: str, name: str) -> bytes:
    with zipfile.ZipFile(path) as zf:
        return zf.read(name)


def make_sdist_files(src: bytes = ABOUT_SRC) -> dict[str, bytes]:
    return {
        'pkg-1.0/PKG-INFO': b'Metadata-Version: 2.1\nName: pkg\nVersion: 1.0\n',
        'pkg-1.0/src/pkg/__init__.py': b'',
        SDIST_ABOUT: src,
        'pkg-1.0/src/pkg/zeros.bin': bytes(2048),
        'pkg-1.0/tests/test_x.py': b'pass\n',
    }


def write_sdist(
        path: str,
        files: ta.Mapping[str, bytes],
        *,
        tar_format: int = tarfile.PAX_FORMAT,
        compress_level: int = 9,
        global_pax_headers: ta.Mapping[str, str] | None = None,
        amend_info: ta.Callable[[tarfile.TarInfo], None] | None = None,
) -> None:
    with (
        open(path, 'wb') as f,
        gzip.GzipFile(
            filename='pkg-1.0.tar',
            mode='wb',
            compresslevel=compress_level,
            fileobj=f,
            mtime=1234567890,
        ) as gzip_file,
        tarfile.open(
            fileobj=gzip_file,
            mode='w',
            format=tar_format,
            pax_headers=dict(global_pax_headers or {}),
        ) as tf,
    ):
        dir_info = tarfile.TarInfo('pkg-1.0')
        dir_info.type = tarfile.DIRTYPE
        dir_info.mode = 0o755
        dir_info.mtime = 1000000000
        tf.addfile(dir_info)

        for i, (name, data) in enumerate(files.items()):
            info = tarfile.TarInfo(name)
            info.size = len(data)
            info.mtime = 1000000000 + i
            info.mode = 0o640 + i
            info.uid = 500 + i
            info.gid = 20
            info.uname = 'bob'
            info.gname = 'staff'
            if amend_info is not None:
                amend_info(info)

            tf.addfile(info, io.BytesIO(data))


def read_sdist_member(path: str, name: str) -> bytes:
    with tarfile.open(path, 'r:gz') as tf:
        f = tf.extractfile(name)
        assert f is not None
        return f.read()


def write_dists(dist_dir: str, src: bytes = ABOUT_SRC) -> tuple[str, str]:
    wheel_path = os.path.join(dist_dir, WHEEL_NAME)
    write_wheel(wheel_path, make_wheel_files(src))

    sdist_path = os.path.join(dist_dir, SDIST_NAME)
    write_sdist(sdist_path, make_sdist_files(src))

    return (wheel_path, sdist_path)
