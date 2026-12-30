"""Tests for VFS layers and JSON / zip `PlatformBundle` persistence."""
import os

from ..configs import CrtMode
from ..configs import LinkConfig
from ..configs import PlatformBundle
from ..configs import PreprocessConfig
from ..configs import load_platform_bundle
from ..configs import save_platform_bundle
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..targets import target_linux_amd64
from ..vfs import DictFs
from ..vfs import OverlayFs


def test_json_and_zip_platform_bundle_roundtrip(tmp_path):
    bundle = PlatformBundle(
        name='hermetic-test',
        target=target_linux_amd64(),
        preprocess=PreprocessConfig(
            include_dirs=('/sysroot/include',),
            defines=(('ANSWER', '42'),),
        ),
        link=LinkConfig(
            target=target_linux_amd64(),
            libraries=(),
            crt_mode=CrtMode.BUILTIN_SYSCALL,
        ),
        use_host_fs=False,
    )

    json_path = os.path.join(str(tmp_path), 'platform.json')
    save_platform_bundle(bundle, json_path)
    loaded_json = load_platform_bundle(json_path)
    assert loaded_json.name == 'hermetic-test'
    assert loaded_json.target == target_linux_amd64()
    assert loaded_json.preprocess.defines == (('ANSWER', '42'),)
    assert loaded_json.use_host_fs is False

    zip_path = os.path.join(str(tmp_path), 'platform.zip')
    save_platform_bundle(
        bundle,
        zip_path,
        overlay_files={
            'sysroot/include/myhdr.h': '#define EXTRA 7\nstatic inline int add_extra(int x) { return x + EXTRA; }\n',
        },
    )
    loaded_zip = load_platform_bundle(zip_path)
    vfs = loaded_zip.build_vfs()
    assert vfs.is_file('/sysroot/include/myhdr.h')

    # Compile purely against the zip overlay VFS with host_fs disabled!
    drv = CompilerDriver()
    src = '#include <myhdr.h>\nint main(void) { return add_extra(ANSWER); }\n'
    results, linked = drv.build_with_bundle(
        [SourceInput('main.c', src)],
        bundle=loaded_zip,
    )
    assert len(results) == 1
    assert linked.data.startswith(b'\x7fELF')


def test_overlay_fs_precedence():
    top = DictFs({'/a/x.h': 'top'})
    bot = DictFs({'/a/x.h': 'bot', '/a/y.h': 'bot_y'})
    ov = OverlayFs([top, bot])
    assert ov.read_text('/a/x.h') == 'top'
    assert ov.read_text('/a/y.h') == 'bot_y'
    assert ov.is_dir('/a')
    assert not ov.exists('/a/missing.h')
