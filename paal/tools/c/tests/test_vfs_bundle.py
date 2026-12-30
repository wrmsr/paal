"""Tests for VFS layers and `paal.utils.marshal`-backed JSON / zip config & `PlatformBundle` persistence."""
import json
import os

import pytest

from ....utils import marshal as msh
from ..configs import CompileConfig
from ..configs import CrtMode
from ..configs import LinkConfig
from ..configs import OptimizeConfig
from ..configs import OutputKind
from ..configs import PlatformBundle
from ..configs import PreprocessConfig
from ..configs import load_platform_bundle
from ..configs import save_platform_bundle
from ..driver import CompilerDriver
from ..driver import SourceInput
from ..errors import ConfigError
from ..targets import TargetSpec
from ..targets import target_darwin_arm64
from ..targets import target_linux_amd64
from ..targets import target_linux_arm64
from ..vfs import DictFs
from ..vfs import OverlayFs


def test_marshal_roundtrip_all_configs():
    # TargetSpec marshals cleanly via its canonical target name.
    assert msh.marshal(target_linux_amd64(), TargetSpec) == 'amd64-linux'
    assert msh.unmarshal('arm64-darwin', TargetSpec) == target_darwin_arm64()
    with pytest.raises(ConfigError):
        msh.unmarshal('no-such-target', TargetSpec)

    # Enums marshal via their string values.
    assert msh.marshal(OutputKind.SHARED_LIB, OutputKind) == 'shared_lib'
    assert msh.unmarshal('shared_lib', OutputKind) is OutputKind.SHARED_LIB
    assert msh.marshal(CrtMode.BUILTIN_SYSCALL, CrtMode) == 'builtin_syscall'
    assert msh.unmarshal('builtin_syscall', CrtMode) is CrtMode.BUILTIN_SYSCALL

    # PreprocessConfig, OptimizeConfig, LinkConfig, CompileConfig round-trips + partial defaults.
    pp = PreprocessConfig(
        include_dirs=('/inc/a', '/inc/b'),
        defines=(('FOO', '1'), ('BAR', 'baz')),
        undefines=('OLD',),
        gnu_compat_shims=True,
    )
    raw_pp = msh.marshal(pp, PreprocessConfig)
    assert isinstance(raw_pp, dict)
    assert raw_pp['defines'] == [['FOO', '1'], ['BAR', 'baz']]
    assert msh.unmarshal(raw_pp, PreprocessConfig) == pp
    assert msh.unmarshal({'include_dirs': ['/x']}, PreprocessConfig) == PreprocessConfig(include_dirs=('/x',))

    opt = OptimizeConfig(level=2, inline=False, qbe_fast=True)
    assert msh.unmarshal(msh.marshal(opt, OptimizeConfig), OptimizeConfig) == opt
    assert msh.unmarshal({}, OptimizeConfig) == OptimizeConfig()

    link = LinkConfig(
        target=target_linux_arm64(),
        output_kind=OutputKind.SHARED_LIB,
        libraries=('c', 'm'),
        crt_mode=CrtMode.NONE,
        soname='libdemo.so',
        allow_undefined=True,
    )
    raw_link = msh.marshal(link, LinkConfig)
    assert isinstance(raw_link, dict)
    assert raw_link['target'] == 'arm64-linux'
    assert raw_link['output_kind'] == 'shared_lib'
    assert raw_link['crt_mode'] == 'none'
    assert msh.unmarshal(raw_link, LinkConfig) == link

    cc = CompileConfig(target=target_linux_amd64(), preprocess=pp, optimize=opt, debug_info=True)
    assert msh.unmarshal(msh.marshal(cc, CompileConfig), CompileConfig) == cc

    # PlatformBundle skips runtime-only overlay_fs and validates schema_version.
    pb = PlatformBundle(
        name='demo',
        target=target_linux_amd64(),
        preprocess=pp,
        link=link,
        overlay_fs=DictFs({'/a.h': 'int x;'}),
        use_host_fs=False,
    )
    raw_pb = msh.marshal(pb, PlatformBundle)
    assert isinstance(raw_pb, dict)
    assert 'overlay_fs' not in raw_pb
    assert raw_pb['schema_version'] == 1
    assert raw_pb['target'] == 'amd64-linux'
    restored = msh.unmarshal(raw_pb, PlatformBundle)
    assert restored == pb
    assert restored.overlay_fs is None

    with pytest.raises(ConfigError, match='schema_version'):
        msh.unmarshal({**raw_pb, 'schema_version': 99}, PlatformBundle)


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
    with open(json_path, encoding='utf-8') as f:
        raw_manifest = json.loads(f.read())
    assert raw_manifest['target'] == 'amd64-linux'
    assert raw_manifest['link']['crt_mode'] == 'builtin_syscall'
    assert 'overlay_fs' not in raw_manifest

    loaded_json = load_platform_bundle(json_path)
    assert loaded_json == bundle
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
