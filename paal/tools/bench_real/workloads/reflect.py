"""Compare composed service signatures, projected generic bases, unions and tuple alternatives."""
import types
import typing as ta

from omcore import reflect as rfl
from omcore.reflect.core.constraints import ConstraintOp
from omcore.reflect.core.constraints import infer_constraints
from omcore.reflect.core.join import join_types
from omcore.reflect.core.meet import meet_types
from omcore.reflect.core.solve import solve_constraints


T = ta.TypeVar('T')


class Page(ta.Generic[T]):
    def select(self, predicate: ta.Callable[[T], bool], *, limit: int = 10) -> list[T]:
        raise NotImplementedError


class IndexedPage(Page[tuple[int, T]], ta.Generic[T]):
    pass


def _selection_type(page: object, mirror: rfl.Mirror) -> str:
    member = rfl.inspect_members(page, mirror=mirror).members_by_name['select']
    signature = member.get_call_signature()
    if signature is None:
        raise ValueError(page)
    return rfl.type_str(signature.return_type)


Result: ta.TypeAlias = tuple[list[tuple[bool, bool, bool, bool]], list[tuple[str | None, str]]]


def make_work() -> ta.Callable[[int], Result]:
    pairs = (
        (IndexedPage[str], Page[tuple[int, str]]),
        (list[tuple[int, str]], ta.Sequence[tuple[int, object]]),
        (dict[str, list[int]], ta.Mapping[str, ta.Sequence[int]]),
        (tuple[int, str | bytes], tuple[float, bytes | None]),
        (ta.Callable[[object], list[str]], ta.Callable[[str], ta.Sequence[str]]),
        (list[str] | dict[str, int] | tuple[str, ...], ta.Sequence[str] | ta.Mapping[str, int]),
    )
    mirror = rfl.global_mirror()

    template = mirror.reflect_type(types.get_original_bases(IndexedPage)[0])
    variable = mirror.reflect_type(T)
    if not isinstance(variable, rfl.TypeVarType):
        raise TypeError(variable)
    actuals = (IndexedPage[str], IndexedPage[list[int]], IndexedPage[tuple[bytes, float]])

    def work(n: int) -> Result:
        comparisons = []
        inferred = []
        for _ in range(n):
            for lhs, rhs in pairs:
                left, right = mirror.reflect_type(lhs), mirror.reflect_type(rhs)
                comparisons.append((
                    rfl.is_subtype(left, right),
                    rfl.is_subtype(right, left),
                    rfl.is_same_type(join_types(left, right), right),
                    rfl.is_same_type(meet_types(left, right), left),
                ))
            for actual in actuals:
                constraints = infer_constraints(template, mirror.reflect_type(actual), ConstraintOp.SUPERTYPE_OF)
                solution, = solve_constraints([variable], constraints)
                element = rfl.type_str(solution) if solution is not None else None
                inferred.append((element, _selection_type(actual, mirror)))
        return comparisons, inferred

    return work
