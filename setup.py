import setuptools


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
            ],
        ),
    ],
    packages=setuptools.find_packages(),
)
