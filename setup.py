import os.path
import concurrent.futures as cf
import sys
import sysconfig

import setuptools as st
import setuptools.command.build_ext


_BUILD_JOBS_ENV_VAR = 'PAAL_BUILD_JOBS'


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
        jobs = parallel or int(os.environ.get(_BUILD_JOBS_ENV_VAR, '0'))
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
            sources=[
                os.path.join(dp, fn)
                for dp, dns, fns in os.walk('paal/_rt')
                for fn in fns
                if fn.endswith('.cc')
            ],
            include_dirs=[
                'paal/_rt',
            ],
            extra_compile_args=[
                '-std=c++20',
                '-Wall',
                '-Wextra',
                '-Werror',
                '-Wno-unused-parameter',
                *(['-fsanitize=thread'] if _TSAN else []),
                *(['-fsanitize=address', '-fno-omit-frame-pointer'] if _ASAN else []),
            ],
            extra_link_args=[
                '-fvisibility=hidden',
                *(['-fsanitize=thread'] if _TSAN else []),
                *(['-fsanitize=address'] if _ASAN else []),
                *([
                    '-bundle',
                    '-undefined',
                    'dynamic_lookup',
                ] if sys.platform == 'darwin' else []),
            ],
        ),
    ],

)
