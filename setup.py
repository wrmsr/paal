import os.path
import sys

import setuptools as st


##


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
            ],
            extra_link_args=[
                '-fvisibility=hidden',
                *([
                    '-bundle',
                    '-undefined',
                    'dynamic_lookup',
                ] if sys.platform == 'darwin' else []),
            ],
        ),
    ],

)
