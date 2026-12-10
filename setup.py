import os.path
import sys
import sysconfig

import setuptools as st


##


def _is_tsan_python() -> bool:
    for var in (
            'CFLAGS',
            'BASECFLAGS',
            'LDFLAGS',
            'PY_CFLAGS',
            'PY_LDFLAGS',
    ):
        val = sysconfig.get_config_var(var)
        if isinstance(val, str) and '-fsanitize=thread' in val:
            return True
    return False


_TSAN = _is_tsan_python()


st.setup(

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
            ],
            extra_link_args=[
                '-fvisibility=hidden',
                *(['-fsanitize=thread'] if _TSAN else []),
                *([
                    '-bundle',
                    '-undefined',
                    'dynamic_lookup',
                ] if sys.platform == 'darwin' else []),
            ],
        ),
    ],

)
