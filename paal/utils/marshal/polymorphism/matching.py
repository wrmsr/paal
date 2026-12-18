import typing as ta

from ... import reflect as rfl
from ...abstract import is_abstract
from .api import DisjointPolymorphism
from .api import Polymorphism
from .api import SubtypeInfo
from .api import SubtypeInfos


##


def _root_matches(rty: rfl.Type, key: ta.Any) -> bool:
    if isinstance(key, rfl.Type):
        return rfl.is_same_type(rty, key)
    return rfl.get_runtime_object_or_none(rty) is key


def _covered_subtypes(p: Polymorphism, cls: type) -> list[SubtypeInfo] | None:
    if not (isinstance(p.root, type) and is_abstract(cls) and issubclass(cls, p.root)):
        return None
    if not (covered := [i for i in p.subtypes if issubclass(i.ty, cls)]):
        return None
    return covered


def _member_subtypes(p: Polymorphism, t: type) -> list[SubtypeInfo] | None:
    if t is p.root:
        return list(p.subtypes)
    if (i := p.subtypes.by_ty.get(t)) is not None:
        return [i]
    return _covered_subtypes(p, t)


def get_polymorphism_union_subtypes(
        rty: rfl.UnionType,
        p: Polymorphism,
) -> SubtypeInfos | None:
    tys = [rfl.get_runtime_type_or_none(it) for it in rty.items]
    if any(t is None for t in tys):
        return None

    out: dict[type, SubtypeInfo] = {}
    for t in ta.cast('list[type]', tys):
        if (ms := _member_subtypes(p, t)) is None:
            return None
        for i in ms:
            out[i.ty] = i

    return SubtypeInfos(tuple(out.values()))


def get_polymorphism_subtypes(
        rty: rfl.Type,
        p: Polymorphism,
) -> SubtypeInfos | None:
    if _root_matches(rty, p.root):
        return p.subtypes

    if (
            (cls := rfl.get_runtime_type_or_none(rty)) is not None and
            (covered := _covered_subtypes(p, cls)) is not None
    ):
        return SubtypeInfos(tuple(covered))

    if (
            isinstance(rty, rfl.UnionType) and
            (u_is := get_polymorphism_union_subtypes(rty, p)) is not None
    ):
        return u_is

    return None


def get_disjoint_polymorphism_subtypes(
        rty: rfl.Type,
        dp: DisjointPolymorphism,
) -> SubtypeInfos | None:
    if not isinstance(rty, rfl.UnionType):
        for p in dp.polymorphisms:
            if (sts := get_polymorphism_subtypes(rty, p)) is not None:
                return sts
        return None

    tys = [rfl.get_runtime_type_or_none(it) for it in rty.items]
    if any(t is None for t in tys):
        return None

    out: dict[type, SubtypeInfo] = {}
    for t in ta.cast('list[type]', tys):
        for p in dp.polymorphisms:
            if (m_sts := _member_subtypes(p, t)) is not None:
                for i in m_sts:
                    out[i.ty] = i
                break
        else:
            return None

    return SubtypeInfos(tuple(out.values()))
