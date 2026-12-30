from .. import bumpversion


##


def test_bump_python_about() -> None:
    src = "__version__ = '0.0.2'\n\n__python_version__ = (3, 15, 3)\n"
    assert bumpversion.bump_source(src, path='paal/__about__.py') == (
        "__version__ = '0.0.3'\n\n__python_version__ = (3, 15, 3)\n"
    )


def test_bump_pyproject_and_autoload_deps() -> None:
    root_toml = (
        "[project]\n"
        "name = 'paal'\n"
        "version = '0.0.2'\n"
        "[project.optional-dependencies]\n"
        'autoload = ["paal-autoload==0.0.2"]\n'
    )
    assert bumpversion.bump_source(root_toml, path='pyproject.toml') == (
        "[project]\n"
        "name = 'paal'\n"
        "version = '0.0.3'\n"
        "[project.optional-dependencies]\n"
        'autoload = ["paal-autoload==0.0.3"]\n'
    )

    auto_toml = (
        "[project]\n"
        "name = 'paal-autoload'\n"
        "version = '0.0.2'\n"
        "dependencies = ['paal==0.0.2']\n"
    )
    assert bumpversion.bump_source(auto_toml, path='paal_autoload/pyproject.toml') == (
        "[project]\n"
        "name = 'paal-autoload'\n"
        "version = '0.0.3'\n"
        "dependencies = ['paal==0.0.3']\n"
    )
