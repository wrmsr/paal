import inspect
import threading
import typing as ta
import weakref

from ... import check
from ... import dataclasses as dc
from ... import reflect as rfl
from ...injectinspect import injection_inspect
from ..errors import ConflictingKeyError
from ..inspect import Kwarg
from ..inspect import Kwargs
from ..inspect import KwargsTarget
from ..keys import Key
from ..keys import as_key
from ..types import Tag


T = ta.TypeVar('T')
P = ta.ParamSpec('P')
R = ta.TypeVar('R')


##


_TAGS_LOCK = threading.RLock()
_TAGS: ta.MutableMapping[ta.Any, dict[str, ta.Any]] = weakref.WeakKeyDictionary()


def tag(obj: T, **kwargs: ta.Any) -> T:
    for v in kwargs.values():
        if isinstance(v, Tag):
            raise TypeError(v)
    with _TAGS_LOCK:
        _TAGS.setdefault(obj, {}).update(kwargs)
    return obj


def tags(**kwargs: ta.Any) -> ta.Callable[[ta.Callable[P, R]], ta.Callable[P, R]]:
    for v in kwargs.values():
        if isinstance(v, Tag):
            raise TypeError(v)

    def inner(obj: ta.Callable[P, R]) -> ta.Callable[P, R]:
        with _TAGS_LOCK:
            _TAGS[obj] = dict(kwargs)
        return obj

    return inner


def _get_tags(obj: ta.Any) -> dict[str, ta.Any] | None:
    with _TAGS_LOCK:
        try:
            d = _TAGS.get(obj)
        except TypeError:
            return None
        return dict(d) if d is not None else None


##


def build_kwargs_target(
        obj: ta.Any,
        *,
        skip_args: int = 0,
        skip_kwargs: ta.Iterable[str] | None = None,
        raw_optional: bool = False,
        non_strict: bool = False,
) -> KwargsTarget:
    if isinstance(obj, KwargsTarget):
        return obj

    tgt = obj
    generic_entry: rfl.MroEntry | None = None

    if rfl.is_simple_generic_alias_type(type(tgt)):
        alias_rty = rfl.reflect_type(tgt)
        tgt = ta.get_origin(tgt)
        if isinstance(alias_rty, rfl.Instance) and isinstance(tgt, type):
            generic_entry = alias_rty.mro.by_info.get(rfl.get_type_info(tgt))

    insp = injection_inspect(tgt)
    obj_tags = _get_tags(tgt)
    if obj_tags is None and insp.unwrapped is not tgt:
        obj_tags = _get_tags(insp.unwrapped)

    skip_names: set[str] = set()
    if skip_kwargs is not None:
        skip_names.update(check.not_isinstance(skip_kwargs, str))

    seen: set[Key] = set()
    kws: list[Kwarg] = []
    params = list(insp.signature.parameters.values())[insp.args_offset + skip_args:]
    for p in params:
        if p.name in skip_names:
            continue

        ann = insp.type_hints.get(p.name, p.annotation)

        if ann is inspect.Signature.empty:
            if non_strict:
                continue
            if p.default is not inspect.Parameter.empty:
                raise KeyError(f'{obj}, {p.name}')
            continue

        if p.kind not in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY):
            if non_strict:
                continue
            raise TypeError(insp.signature)

        rty = rfl.reflect_type(ann)
        if generic_entry is not None:
            rty = generic_entry.substitute_type(rty)

        if (
                not raw_optional and
                isinstance(rty, rfl.UnionType) and
                rty.is_optional
        ):
            rty = rty.strip_optional()

        tag_val: ta.Any = None
        if isinstance(rty, rfl.AnnotatedType):
            if (tag_obj := check.opt_single(e for e in rty.metadata if isinstance(e, Tag))) is not None:
                tag_val = tag_obj.tag
            rty = rty.item

        k: Key = as_key(rty, tag=tag_val)
        if obj_tags is not None and (pt := obj_tags.get(p.name)) is not None:
            k = dc.replace(k, tag=pt)

        if k in seen:
            if not non_strict:
                raise ConflictingKeyError(k)
        seen.add(k)

        kws.append(Kwarg(
            p.name,
            k,
            has_default=p.default is not inspect.Parameter.empty,
        ))

    return KwargsTarget(
        obj,
        Kwargs.of(*kws),
    )
