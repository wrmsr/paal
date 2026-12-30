from .cached import cached_nullary


##


@cached_nullary
def is_rt_available() -> bool:
    try:
        from .. import _rt  # noqa: PLC0415
    except ImportError:
        return False

    try:
        _rt.make_struct_type  # noqa
    except AttributeError:
        return False

    return True
