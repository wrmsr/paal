from . import _rt


##


def get_build_info() -> dict[str, object]:
    return _rt.get_build_info()


def install() -> None:
    _rt.install()


def uninstall() -> None:
    _rt.uninstall()


def is_installed() -> bool:
    return _rt.is_installed()
