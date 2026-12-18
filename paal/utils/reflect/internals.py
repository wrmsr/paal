"""Centralized access to typing internals."""
import types
import typing as ta


##


def is_simple_generic_alias_type(oty: type) -> bool:
    return (
        oty is ta._GenericAlias or  # type: ignore[attr-defined]  # noqa: SLF001
        oty is types.GenericAlias
    )


##


def get_orig_bases(obj: ta.Any) -> ta.Any:
    return obj.__orig_bases__


def get_orig_class(obj: ta.Any) -> ta.Any:
    return obj.__orig_class__
