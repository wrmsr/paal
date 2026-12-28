import concurrent.futures as cf
import hashlib
import os.path
import sys
import sysconfig

import setuptools as st
import setuptools.command.build_ext


##


_DEBUG_ENV_VAR = 'PAAL_BUILD_DEBUG'
_WERROR_ENV_VAR = 'PAAL_BUILD_WERROR'

_DUMP_CONFIG_ENV_VAR = 'PAAL_BUILD_DUMP_CONFIG'

_JOBS_ENV_VAR = 'PAAL_BUILD_JOBS'


_IS_LINUX = getattr(sys, 'platform') == 'linux'


##


def _get_bool_env(name: str, default: bool = False) -> bool:
    try:
        return os.environ[name] == '1'
    except KeyError:
        return default


_DEBUG = _get_bool_env(_DEBUG_ENV_VAR)
_WERROR = _get_bool_env(_WERROR_ENV_VAR, True)


##


def _has_sanitizer(name: str) -> bool:
    for var in (
            'CFLAGS',
            'BASECFLAGS',
            'LDFLAGS',
            'PY_CFLAGS',
            'PY_LDFLAGS',
    ):
        val = sysconfig.get_config_var(var)
        if isinstance(val, str):
            for tok in val.split():
                if tok.startswith('-fsanitize=') and name in tok[len('-fsanitize='):].split(','):
                    return True
    return False


_TSAN = _has_sanitizer('thread')
_ASAN = _has_sanitizer('address')
_UBSAN = _has_sanitizer('undefined')


##


def _compute_rt_source_hash(files: list[str]) -> str:
    h = hashlib.sha256()
    for fp in sorted(files):
        rel = fp.replace(os.sep, '/')
        with open(fp, 'rb') as f:
            data = f.read()
        h.update(rel.encode('utf-8'))
        h.update(b'\0')
        h.update(str(len(data)).encode('ascii'))
        h.update(b'\0')
        h.update(data)
    return h.hexdigest()


class ParallelBuildExt(st.command.build_ext.build_ext):
    def build_extensions(self):  # noqa
        parallel = self.parallel
        jobs = parallel or int(os.environ.get(_JOBS_ENV_VAR, '0'))
        if jobs is True or not jobs:
            jobs = os.cpu_count() or 1

        # setuptools/distutils only checks file mtimes (ext.depends vs .o), not content or #include dependencies.
        #
        # When you normally edit a file forward in time, BuildConfig.DEPENDS (which already contains *EXT_FILES) makes
        # setuptools recompile layout.cc anyway.
        #
        # Where setuptools fails is if a .cc/.hh file is deleted, or reverted to an older mtime (e.g. git checkout / git
        # stash), or when upgrading from a pre-existing build/ tree where paal_rt_source_hash.hh didn't exist yet — in
        # those cases layout.o can look "newer" than all inputs and silently keep a stale PAAL_RT_SOURCE_HASH. Unlinking
        # layout.o whenever hdr_changed is true forces layout.cc to recompile with the new hash.
        #
        # CMakeLists.txt (PAAL_BUILD_DUMP_CONFIG=1): Because this runs inside ParallelBuildExt.build_extensions(),
        # CMakeLists.txt doesn't see paal_rt_source_hash.hh and compiles with the "" fallback (which makes
        # paal/hir/vault/epoch.py fall back to _rt.so stat/file-hash for CMake builds).
        #
        # Vs. putting a -D flag in BuildConfig.COMPILE_ARGS (or define_macros): Simpler in setup.py (no generated header
        # or os.walk unlink), and CMakeLists.txt would see it on configure — except CMake only re-runs
        # PAAL_BUILD_DUMP_CONFIG=1 when setup.py or the file list changes (not on in-place .cc edits), and setuptools
        # ignores changed COMPILE_ARGS during incremental mtime checks unless layout.o is invalidated anyway.
        #
        # Vs. checking ext.depends / adding hdr_path to ext.depends: Adding hdr_path to ext.depends would avoid the
        # os.walk unlink for layout.o, at the cost of making every .cc recompile when hdr_path is rewritten (though
        # ext.depends already includes all EXT_FILES so setuptools already rebuilds all .cc files on any .cc/.hh edit).
        os.makedirs(self.build_temp, exist_ok=True)
        src_hash = _compute_rt_source_hash(BuildConfig.EXT_FILES)
        hdr_path = os.path.join(self.build_temp, 'paal_rt_source_hash.hh')
        hdr_content = f'#pragma once\n#define PAAL_RT_SOURCE_HASH "{src_hash}"\n'
        hdr_changed = True
        if os.path.isfile(hdr_path):
            with open(hdr_path, encoding='utf-8') as f:
                hdr_changed = f.read() != hdr_content
        if hdr_changed:
            with open(hdr_path, 'w', encoding='utf-8') as f:
                f.write(hdr_content)
            for dp, _, fns in os.walk(self.build_temp):
                for fn in fns:
                    if fn in ('layout.o', 'layout.obj'):
                        try:
                            os.unlink(os.path.join(dp, fn))
                        except OSError:
                            pass
        for ext in self.extensions:
            if self.build_temp not in ext.include_dirs:
                ext.include_dirs.append(self.build_temp)

        original_compile = self.compiler.compile

        def parallel_compile(sources, *args, **kwargs):
            def compile_one(source):
                return original_compile([source], *args, **kwargs)

            with cf.ThreadPoolExecutor(max_workers=jobs) as pool:
                return [
                    obj
                    for objects in pool.map(compile_one, sources)
                    for obj in objects
                ]

        self.parallel = None  # noqa
        self.compiler.compile = parallel_compile
        try:
            super().build_extensions()
        finally:
            self.compiler.compile = original_compile
            self.parallel = parallel  # noqa


##


class BuildConfig:
    EXT_NAME = 'paal._rt'

    EXT_DIR = 'paal/_rt'

    EXT_FILES = sorted(
        os.path.join(dp, fn)
        for dp, dns, fns in os.walk(EXT_DIR)
        for fn in fns
        if fn.endswith(('.cc', '.hh'))
    )


    SOURCES = [
        *[fp for fp in EXT_FILES if fp.endswith('.cc')],
    ]

    INCLUDE_DIRS = [
        EXT_DIR,
    ]

    DEPENDS = [
        'setup.py',
        *EXT_FILES,
    ]

    #

    COMPILE_ARGS = [
        '-std=c++20',

        '-fno-strict-aliasing',

        '-fno-omit-frame-pointer',
        '-mno-omit-leaf-frame-pointer',

        '-fvisibility=hidden',
        '-fvisibility-inlines-hidden',

        *(['-flto=auto'] if not _DEBUG else []),

        '-Wall',
        '-Wextra',
        '-Wno-unused-parameter',

        *(['-Werror'] if _WERROR else []),

        *(
            [
                '-fno-plt',
                '-fno-semantic-interposition',
            ]
            if _IS_LINUX else []
        ),

        *(['-fsanitize=thread'] if _TSAN else []),
        *(['-fsanitize=address'] if _ASAN else []),
        *(['-fsanitize=undefined', '-DPAAL_UBSAN=1'] if _UBSAN else []),

        *(
            [
                '-Og',
                '-g',

                '-UNDEBUG',

                '-fno-optimize-sibling-calls',
            ]
            if _DEBUG else
            [
                '-O3',
            ]
        ),
    ]

    LINK_ARGS = [
        *(['-flto=auto'] if not _DEBUG else []),

        *(['-fsanitize=thread'] if _TSAN else []),
        *(['-fsanitize=address'] if _ASAN else []),
        *(['-fsanitize=undefined'] if _UBSAN else []),

        *(['-Wl,-z,noexecstack'] if _IS_LINUX else []),
    ]


##


if _get_bool_env(_DUMP_CONFIG_ENV_VAR):
    import json

    print(json.dumps(
        {a: v for a, v in BuildConfig.__dict__.items() if not a.startswith('_')},
        indent=None,
        separators=(',', ':'),
    ))

    raise SystemExit(0)


##


st.setup(
    cmdclass={  # noqa
        'build_ext': ParallelBuildExt,
    },

    ext_modules=[
        st.Extension(
            BuildConfig.EXT_NAME,

            language='c++',

            sources=BuildConfig.SOURCES,
            include_dirs=BuildConfig.INCLUDE_DIRS,
            depends=BuildConfig.DEPENDS,

            extra_compile_args=BuildConfig.COMPILE_ARGS,
            extra_link_args=BuildConfig.LINK_ARGS,
        ),
    ],
)
