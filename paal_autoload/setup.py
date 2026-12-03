from setuptools import Distribution
from setuptools import setup
from setuptools.command.build_py import build_py


class StartFileDistribution(Distribution):
    def has_pure_modules(self) -> bool:
        # With no packages or modules `build` skips `build_py` and `install` skips `install_lib`, so nothing copied
        # into build_lib would be run or reach the wheel.
        return True


class build_py_with_start(build_py):  # noqa
    def run(self):
        super().run()

        self.mkpath(self.build_lib)  # noqa
        self.copy_file('paal_autoload.start', self.build_lib)


setup(
    distclass=StartFileDistribution,
    cmdclass={'build_py': build_py_with_start},  # noqa
)
