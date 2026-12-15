import abc
import typing as ta

import pytest

from ..abstract import Abstract
from ..abstract import is_abstract


T = ta.TypeVar('T')


##


def test_abstract():
    class C(Abstract):
        pass

    class D(C):
        pass

    class E(D, Abstract):
        pass

    class F(E):
        pass

    with pytest.raises(TypeError):
        C()

    D()

    with pytest.raises(TypeError):
        E()

    F()


def test_abstract2():
    class O(Abstract):
        pass

    assert is_abstract(O)

    with pytest.raises(TypeError):
        O()

    class A(Abstract):
        @abc.abstractmethod
        def f(self):
            pass

    assert is_abstract(A)

    with pytest.raises(TypeError):
        A()  # type: ignore

    class B(A, Abstract):
        pass

    with pytest.raises(TypeError):
        B()  # type: ignore

    class B2(A, abc.ABC):
        pass

    with pytest.raises(TypeError):
        B2()  # type: ignore

    class C(B):
        f = 0  # type: ignore

    assert C()

    with pytest.raises(TypeError):
        class D(A):
            pass


def test_abstract_mro_check():
    class C1(Abstract, abc.ABC):
        pass

    # class C2(Abstract, ta.Generic[T]):
    #     pass

    # class C3(Abstract, abc.ABC, ta.Generic[T]):
    #     pass

    with pytest.raises(TypeError) as te:
        class C4(abc.ABC, Abstract):
            pass
    assert str(te.value).endswith('(ABC, Abstract)')

    # with pytest.raises(TypeError) as te:
    #     class C5(ta.Generic[T], Abstract):
    #         pass
    # assert str(te.value).endswith('(Generic, Abstract)')

    # with pytest.raises(TypeError) as te:
    #     class C6(Abstract, ta.Generic[T], abc.ABC):
    #         pass
    # assert str(te.value).endswith('(Abstract, Generic, ABC)')


def test_abstract_yaml_bug():
    class Node(Abstract):
        @abc.abstractmethod
        def get_path(self) -> str:
            raise NotImplementedError

    class BaseNode(Node, Abstract):
        def get_path(self) -> str:
            return 'a real path'

    class MapKeyNode(Node, Abstract):
        pass

    class ScalarNode(MapKeyNode, Abstract):
        pass

    class NullNode(ScalarNode, BaseNode):
        pass

    assert NullNode()
