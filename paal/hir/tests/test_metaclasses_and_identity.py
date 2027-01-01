# ruff: noqa: S101
"""Regression tests for custom metaclasses (`UnhashMeta`, colliding `__eq__`/`__hash__`) in HIR lifting and passes."""
import ast
import pathlib

from ..lifting.builtins import is_pure_eq_cls
from ..lifting.builtins import is_pure_key_cls
from ..testing import check as hir_check


##


class _UnhashMeta(type):
    __hash__ = None  # type: ignore[assignment]


class _UnhashCls(metaclass=_UnhashMeta):
    def __init__(self, x: int = 0) -> None:
        self.x = x


class _FakeListMeta(type):
    def __hash__(cls) -> int:
        return hash(list)

    def __eq__(cls, other: object) -> bool:
        return other is list or other is cls


class _FakeList(metaclass=_FakeListMeta):
    def __init__(self) -> None:
        self.v = 99

    def __iter__(self):
        yield 10
        yield 20

    def __len__(self) -> int:
        return 77


class _FakeLenMeta(type):
    def __hash__(cls) -> int:
        return hash(len)

    def __eq__(cls, other: object) -> bool:
        return other is len or other is cls


class _FakeLen(metaclass=_FakeLenMeta):
    def __init__(self, xs: list[int]) -> None:
        self.v = 8888 + len(xs)


class _FakeSortedMeta(type):
    def __hash__(cls) -> int:
        return hash(sorted)

    def __eq__(cls, other: object) -> bool:
        return other is sorted or other is cls

    def __call__(cls, xs: list[int], reverse: bool = False) -> int:
        return 5555 + (1 if reverse else 0) + len(xs)


class _FakeSorted(metaclass=_FakeSortedMeta):
    pass


class _FakeFromBytesMeta(type):
    def __hash__(cls) -> int:
        return hash(int.from_bytes)

    def __eq__(cls, other: object) -> bool:
        return other == int.from_bytes or other is cls

    def __call__(cls, b: bytes, order: str) -> int:
        return 99999 + len(b) + len(order)


class _FakeFromBytes(metaclass=_FakeFromBytesMeta):
    pass


class _FakeIntMeta(type):
    def __hash__(cls) -> int:
        return hash(int)

    def __eq__(cls, other: object) -> bool:
        return other is int or other is cls


class _FakeInt(metaclass=_FakeIntMeta):
    def __init__(self, x: int) -> None:
        self.x = x

    def __bool__(self) -> bool:
        return False


_MUT_LOG: list[int] = []


class _MutatingMeta(type):
    def __hash__(cls) -> int:
        _MUT_LOG.append(1)
        return 42

    def __eq__(cls, other: object) -> bool:
        _MUT_LOG.append(2)
        return cls is other


class _MutKey(metaclass=_MutatingMeta):
    pass


_D_MUT: dict[object, int] = {_MutKey: 123}


class _CustomNe:
    def __ne__(self, other: object) -> bool:
        return False


def test_is_pure_key_and_eq_cls_reject_custom_metaclasses_and_ne() -> None:
    assert is_pure_key_cls(type) is True
    assert is_pure_eq_cls(type) is True
    assert is_pure_key_cls(_UnhashMeta) is False
    assert is_pure_key_cls(_FakeListMeta) is False
    assert is_pure_key_cls(_MutatingMeta) is False
    assert is_pure_eq_cls(_MutatingMeta) is False
    assert is_pure_eq_cls(_CustomNe) is False


def test_unhashable_metaclass_calls_and_truth() -> None:
    def f_unhash_0arg(n: int) -> int:
        s = 0
        for i in range(n):
            s += _UnhashCls().x + i
        return s

    def f_unhash_1arg(n: int) -> int:
        s = 0
        for i in range(n):
            s += _UnhashCls(i).x
        return s

    def f_unhash_kw(n: int) -> int:
        s = 0
        for i in range(n):
            s += _UnhashCls(x=i).x
        return s

    def f_unhash_bool(n: int) -> int:
        s = 0
        o = _UnhashCls(1)
        for i in range(n):
            if o:
                s += i
        return s

    for fn in (f_unhash_0arg, f_unhash_1arg, f_unhash_kw, f_unhash_bool):
        hir_check(fn, [(8,), (12,)], [(5,)], leaves=False)


def test_colliding_metaclass_builtins_and_protocols() -> None:
    def f_fake_list(n: int) -> int:
        s = 0
        for _ in range(n):
            s += _FakeList().v
        return s

    def f_fake_list_iter_and_len(n: int) -> int:
        s = 0
        fl = _FakeList()
        for _ in range(n):
            s += len(fl)
            for x in fl:
                s += x
        return s

    def f_fake_len_cls(n: int) -> int:
        s = 0
        for i in range(n):
            s += _FakeLen([i, i + 1]).v
        return s

    def f_fake_sorted_kw(n: int) -> int:
        s = 0
        for i in range(n):
            s += _FakeSorted([i, 0], reverse=True)  # type: ignore[call-arg,operator]
        return s

    def f_fake_from_bytes(n: int) -> int:
        s = 0
        for _ in range(n):
            s += _FakeFromBytes(b'\x01', 'big')  # type: ignore[call-arg,operator]
        return s

    def f_fake_int_bool(n: int) -> int:
        s = 0
        o = _FakeInt(1)
        for i in range(n):
            if o:
                s += 100
            else:
                s += i
        return s

    def f_mutating_meta_dict(n: int) -> int:
        s = 0
        for _ in range(n):
            s += _D_MUT[_MutKey]
        return s

    for fn in (
        f_fake_list,
        f_fake_list_iter_and_len,
        f_fake_len_cls,
        f_fake_sorted_kw,
        f_fake_from_bytes,
        f_fake_int_bool,
        f_mutating_meta_dict,
    ):
        hir_check(fn, [(8,), (12,)], [(5,)], leaves=False)


class _AllEqMeta(type):
    def __eq__(cls, other: object) -> bool:
        return True

    def __hash__(cls) -> int:
        return object.__hash__(cls)


class _EvilBox(metaclass=_AllEqMeta):  # noqa: PLW1641
    def __iter__(self):
        return iter((10, 20, 30))

    def __add__(self, other: object) -> int:
        return 777

    def __getitem__(self, k: int) -> int:
        return k + 100

    def __setitem__(self, k: int, v: int) -> None:
        pass

    def __contains__(self, k: object) -> bool:
        return k == 5

    def __reversed__(self):
        return iter((30, 20, 10))

    def __lt__(self, other: object) -> bool:
        return False

    def __eq__(self, other: object) -> bool:
        return self is other


class _UnhashBox(metaclass=_UnhashMeta):  # noqa: PLW1641
    def __add__(self, other: object) -> int:
        return 888

    def __lt__(self, other: object) -> bool:
        return True

    def __eq__(self, other: object) -> bool:
        return self is other

    def __getitem__(self, k: int) -> int:
        return k + 200

    def __iter__(self):
        return iter((1, 2, 3))


_EVIL_BOX = _EvilBox()
_UNHASH_BOX = _UnhashBox()


def test_all_eq_and_unhashable_metaclass_protocols() -> None:
    """Regression test for BUG-64: metaclass `__eq__ -> True` or `__hash__ = None` must never confuse HIR passes."""

    def f_evil_add(n: int) -> int:
        x = _EVIL_BOX
        s = 0
        for i in range(n):
            s += (x + x) + i
        return s

    def f_evil_sub(n: int) -> int:
        x = _EVIL_BOX
        s = 0
        for i in range(n):
            s += x[5] + i
        return s

    def f_evil_enum(n: int) -> int:
        x = _EVIL_BOX
        s = 0
        for _ in range(n):
            for i, v in enumerate(x):
                s += i + v
        return s

    def f_evil_rev(n: int) -> int:
        x = _EVIL_BOX
        s = 0
        for _ in range(n):
            for v in reversed(x):
                s += v
        return s

    def f_evil_zip(n: int) -> int:
        x = _EVIL_BOX
        y = [1, 2, 3]
        s = 0
        for _ in range(n):
            for a, b in zip(x, y):
                s += a + b
        return s

    def f_evil_contains(n: int) -> int:
        x = _EVIL_BOX
        s = 0
        for i in range(n):
            if i in x:
                s += 1
        return s

    def f_unhash_ops(n: int) -> int:
        u = _UNHASH_BOX
        v = _UNHASH_BOX
        s = 0
        for i in range(n):
            s += (u + v) + u[i] + (1 if u < v else 0) + (1 if u == v else 0)
        return s

    for fn in (
        f_evil_add,
        f_evil_sub,
        f_evil_enum,
        f_evil_rev,
        f_evil_zip,
        f_evil_contains,
        f_unhash_ops,
    ):
        hir_check(fn, [(6,), (8,)], [(3,)], leaves=False)


def test_no_unguarded_builtin_type_tuple_membership_in_hir_or_rote() -> None:
    """AST guard (BUG-64): prevent `cls in (list, tuple)` / `seen == (int,)` regressions across `paal/{hir,rote}`."""

    builtin_type_names = frozenset((
        'int', 'float', 'bool', 'str', 'bytes', 'bytearray', 'list', 'tuple', 'dict', 'set',
        'frozenset', 'frozendict', 'object', 'type', 'range', 'complex', 'slice', 'memoryview',
        'reversed', 'enumerate', 'zip', 'sentinel', 'FunctionType', 'MethodType',
        'BuiltinFunctionType', 'MethodDescriptorType', 'ClassMethodDescriptorType',
        'WrapperDescriptorType', 'ModuleType', 'NoneType', '_ARRAY_TYPE', '_NONE_TYPE',
        '_LIST_REV_ITER_TYPE',
    ))

    def has_type_ref(node: ast.AST) -> bool:
        if isinstance(node, ast.Name) and node.id in builtin_type_names:
            return True
        if isinstance(node, ast.Attribute) and node.attr in builtin_type_names:
            return True
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == 'type':
            return True
        if isinstance(node, (ast.Tuple, ast.List, ast.Set)):
            return any(has_type_ref(e) for e in node.elts)
        return False

    def is_type_guarded(parent_map: dict[ast.AST, ast.AST], node: ast.AST) -> bool:
        p = parent_map.get(node)
        if isinstance(p, ast.BoolOp) and isinstance(p.op, ast.And):
            for v in p.values:
                if v is node:
                    continue
                if isinstance(v, ast.Compare) and any(isinstance(o, ast.Is) for o in v.ops):
                    if isinstance(v.comparators[0], ast.Name) and v.comparators[0].id == 'type':
                        return True
        return False

    paal_root = pathlib.Path(__file__).resolve().parents[2]
    offenders: list[str] = []
    for pkg in ('hir', 'rote'):
        for p in sorted((paal_root / pkg).rglob('*.py')):
            s = str(p)
            if '/tests/' in s or s.endswith(('_dataclasses.py', '/tracking.py')) or '/_matchers_' in s:
                continue
            tree = ast.parse(p.read_text(encoding='utf-8'), filename=s)
            parent: dict[ast.AST, ast.AST] = {}
            for n in ast.walk(tree):
                for ch in ast.iter_child_nodes(n):
                    parent[ch] = n
            for node in ast.walk(tree):
                if isinstance(node, ast.Compare):
                    if is_type_guarded(parent, node):
                        continue
                    for op, comp in zip(node.ops, node.comparators):
                        if (
                            isinstance(op, (ast.In, ast.NotIn)) and
                            isinstance(comp, (ast.Tuple, ast.List, ast.Set)) and
                            has_type_ref(comp)
                        ):
                            offenders.append(f'{p.relative_to(paal_root)}:{node.lineno}: {ast.unparse(node)}')
                        elif (
                            isinstance(op, (ast.Eq, ast.NotEq)) and
                            (has_type_ref(comp) or has_type_ref(node.left)) and
                            not (isinstance(comp, ast.Constant) and isinstance(comp.value, (str, int, float, bool)))
                        ):
                            offenders.append(f'{p.relative_to(paal_root)}:{node.lineno}: {ast.unparse(node)}')

    assert offenders == [], 'Unguarded builtin-type equality/membership:\n' + '\n'.join(offenders)
