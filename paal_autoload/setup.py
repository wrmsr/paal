import setuptools as st
import setuptools.command.build_py


##


class StartFileDistribution(st.Distribution):
    def has_pure_modules(self):  # noqa
        # With no packages or modules `build` skips `build_py` and `install` skips `install_lib`, so nothing copied into
        # build_lib would be run or reach the wheel.
        return True


##


class BuildPyWithStart(st.command.build_py.build_py):  # noqa
    def run(self):
        super().run()

        self.mkpath(self.build_lib)  # noqa
        self.copy_file('paal_autoload.start', self.build_lib)


##


st.setup(
    distclass=StartFileDistribution,

    cmdclass={  # noqa
        'build_py': BuildPyWithStart,
    },
)
