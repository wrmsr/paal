from setuptools import setup
from setuptools.command.build_py import build_py


class build_py_with_start(build_py):  # noqa
    def run(self):
        super().run()

        self.mkpath(self.build_lib)  # noqa
        self.copy_file('paal_autoload.start', self.build_lib)


setup(cmdclass={'build_py': build_py_with_start})  # noqa
