import os.path
import setuptools as st
import sys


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

    packages=st.find_packages(
        include=['paal', 'paal.*'],
    ),

    package_data={
        'paal': [
            '*.pyi',
        ],
    },
)
