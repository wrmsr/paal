# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
`obj.__dict__['name']` (lifting.attributes.own_value, docs/87): the instance's own value of a name, whatever the
class has of it - the line a property that shadows its field is made of (a dataclass library's generated getters).
Read as an instance value is, three bytecode instructions as one of the graph's; held to the interpreter where the
instance has no such value, where its values are a dict of its own, where the class answers `__dict__` or attribute
reads itself - and seen to let the getter's body be spliced where the property is read.
"""
import pytest

from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


_SRC = """
class Shadowed:
    def __init__(self, parts, tag):
        self.__dict__['parts'] = parts
        self.__dict__['tag'] = tag

    @property
    def parts(self):
        return self.__dict__['parts']

    @property
    def tag(self):
        return self.__dict__['tag']


class Bare:
    def __init__(self, v):
        self.v = v


class Other:
    def __init__(self, v):
        self.w = 0
        self.v = v


class Answering:
    def __init__(self, v):
        self.v = v

    def __getattribute__(self, name):
        if name == '__dict__':
            return {'v': 'answered'}
        return object.__getattribute__(self, name)


class Lying:
    __slots__ = ('v',)

    def __init__(self, v):
        self.v = v

    @property
    def __dict__(self):
        return {'v': 'lied'}


def own(x):
    return x.__dict__['v']


def parts_of(x):
    return x.parts


def both(x):
    return x.parts, x.tag


def joined(xs):
    out = []
    for x in xs:
        out.append(x.tag)
    return out
"""


def _ns() -> dict:
    ns: dict = {'__name__': 'paal_hir_own_values'}
    exec(compile(_SRC, '<hir-own-values>', 'exec'), ns)  # noqa: S102
    return ns


def _without(x, name):
    del x.__dict__[name]
    return x


def _own_dict(x):
    x.__dict__[0] = 1  # (a key that is no str: the dict is its own, its values not inline)
    return x


def test_own_values_are_the_interpreters_on_every_way_out() -> None:
    ns = _ns()
    shadowed, bare, other, answering, lying = (ns[n] for n in ('Shadowed', 'Bare', 'Other', 'Answering', 'Lying'))
    cases: list[tuple[str, list, list]] = [
        ('own', [(bare(1),), (bare('s'),)], [
            (_without(bare(1), 'v'),), (_own_dict(bare(2)),), (other(3),), (answering(4),), (lying(5),), (3,),
            (None,), (shadowed(1, 2),)]),
        ('parts_of', [(shadowed([1], 't'),)], [
            (_without(shadowed([1], 't'), 'parts'),), (_own_dict(shadowed((2,), 'u')),), (bare(1),), (3,)]),
        ('both', [(shadowed([1], 't'),), (shadowed(None, 5),)], [
            (_without(shadowed([1], 't'), 'tag'),), (_own_dict(shadowed((2,), 'u')),), (None,)]),
        ('joined', [([shadowed(1, 'a'), shadowed(2, 'b')],)], [
            ([],), ([shadowed(1, 'a'), _without(shadowed(2, 'b'), 'tag')],), ([shadowed(1, 'a'), bare(1)],)]),
    ]
    for name, typical, others in cases:
        check(ns[name], typical, others)


def test_the_read_through_the_dict_is_one_load() -> None:
    ns = _ns()
    own, bare = ns['own'], ns['Bare']
    with hir_session():
        drive(own, [(bare(1),), (bare('s'),)])
        graph = graph_of(own)
        assert own(bare([3])) == [3]
    assert 'LoadField' in graph and 'LOAD_ATTR' not in graph and 'BINARY_OP' not in graph, graph


@pytest.mark.parametrize('cls', ['Answering', 'Lying'])
def test_a_class_that_answers_for_its_dict_is_asked(cls) -> None:
    ns = _ns()
    own, made = ns['own'], ns[cls](1)
    with hir_session():
        drive(own, [(made,)])
        graph = graph_of(own)
        assert own(made) == ('answered' if cls == 'Answering' else 'lied')
    assert 'LoadField' not in graph, graph


def test_a_getter_that_reads_its_field_so_is_spliced() -> None:
    ns = _ns()
    both, shadowed = ns['both'], ns['Shadowed']
    made = shadowed([1], 't')
    with hir_session():
        for _ in range(300):
            made.parts  # noqa: B018
            made.tag  # noqa: B018
        drive(both, [(made,), (shadowed(None, 5),)])
        graph = graph_of(both)
        for _ in range(30):
            if 'CallGetter' not in graph:
                break
            for _ in range(80):
                both(made)
            graph = graph_of(both)
        assert both(shadowed('p', 'q')) == ('p', 'q')
        gone = _without(shadowed('p', 'q'), 'tag')
        with pytest.raises(KeyError):
            both(gone)
    # the two properties, each its getter's one line, each a load: no call is left
    assert graph.count('LoadField') == 2 and 'CallGetter' not in graph and 'LOAD_ATTR' not in graph, graph
