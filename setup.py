import os.path
import sys
import concurrent.futures as cf
import sysconfig

import setuptools as st
import setuptools.command.build_ext


_DEBUG_ENV_VAR = 'PAAL_BUILD_DEBUG'
_WERROR_ENV_VAR = 'PAAL_BUILD_DEBUG'

_JOBS_ENV_VAR = 'PAAL_BUILD_JOBS'


_DEBUG = os.environ.get(_DEBUG_ENV_VAR) == '1'
_WERROR = os.environ.get(_WERROR_ENV_VAR, '1') == '1'


_IS_LINUX = getattr(sys, 'platform') == 'linux'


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


##


class ParallelBuildExt(st.command.build_ext.build_ext):
    def build_extensions(self):  # noqa
        parallel = self.parallel
        jobs = parallel or int(os.environ.get(_JOBS_ENV_VAR, '0'))
        if jobs is True or not jobs:
            jobs = os.cpu_count() or 1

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


st.setup(

    cmdclass={  # noqa
        'build_ext': ParallelBuildExt,
    },

    ext_modules=[
        st.Extension(
            'paal._rt',

            sources=sorted(
                os.path.join(dp, fn)
                for dp, dns, fns in os.walk('paal/_rt')
                for fn in fns
                if fn.endswith(('.cc', '*.hh'))
            ),

            include_dirs=[
                'paal/_rt',
            ],

            extra_compile_args=[
                '-std=c++20',

                '-fno-strict-aliasing',

                '-fno-omit-frame-pointer',
                '-mno-omit-leaf-frame-pointer',

                '-fvisibility=hidden',
                '-fvisibility-inlines-hidden',

                '-flto=auto',

                '-Wall',
                '-Wextra',
                '-Wno-unused-parameter',

                *(['-Werror'] if _WERROR else []),

                *([
                      '-fno-plt',
                      '-fno-semantic-interposition',
                ] if _IS_LINUX else []),

                *(['-fsanitize=thread'] if _TSAN else []),
                *([
                      '-fsanitize=address',
                      '-fno-omit-frame-pointer'
                ] if _ASAN else []),

                *([
                    '-Og',
                    '-g',
                    '-UNDEBUG',
                    '-fno-optimize-sibling-calls',
                ] if _DEBUG else [
                    '-O3',
                ]),
            ],

            extra_link_args=[
                '-flto=auto',

                *(['-fsanitize=thread'] if _TSAN else []),
                *(['-fsanitize=address'] if _ASAN else []),

                *([
                      '-Wl,-z,noexecstack',
                      '-Wl,-Bsymbolic-functions',
                ] if _IS_LINUX else []),
            ],

        ),
    ],

)
