import setuptools
import sys


##


def _extra_link_args() -> list[str]:
    if sys.platform == 'darwin':
        return [
            '-bundle',
            '-undefined',
            'dynamic_lookup',
        ]

    return []


##


setuptools.setup(
    ext_modules=[
        setuptools.Extension(
            'paal._rt._rt',
            sources=[
                'paal/_rt/_rt.c',
            ],
            extra_compile_args=[
                '-std=c11',
                '-Wall',
                '-Wextra',
                '-Werror',
                '-Wno-unused-parameter',
            ],
            extra_link_args=_extra_link_args(),
        ),
    ],
    packages=setuptools.find_packages(),
)
