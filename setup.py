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
            'paal._rt',
            sources=[
                'paal/_rt/_rt.cc',
            ],
            extra_compile_args=[
                '-std=c++20',
                '-Wall',
                '-Wextra',
                '-Werror',
                '-Wno-unused-parameter',
            ],
            extra_link_args=_extra_link_args(),
        ),
    ],
    packages=setuptools.find_packages(),
    package_data={
        'paal': [
            '*.pyi',
        ],
    },
)
