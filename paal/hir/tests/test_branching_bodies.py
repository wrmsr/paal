# ruff: noqa: ANN001, ANN201, ANN202, ANN204, S101
"""
Spliced bodies that branch (docs/74): a method whose ways through it never meet again - a guard clause, a conditional
return, a cold path that raises - is spliced with its branches; the ways that return come together after the call,
and a way that can only raise is the interpreter's, which makes the call itself and raises as the call does.
"""
import sys

import pytest

from ...testing import wait_jit_idle
from ..testing import check
from ..testing import drive
from ..testing import graph_of
from ..testing import hir_session


##


class Account:
    def __init__(self, balance, limit, frozen, owner):
        self.balance = balance
        self.limit = limit
        self.frozen = frozen
        self.owner = owner

    def headroom(self):
        if self.frozen:
            return 0
        return self.limit - self.balance

    def bigger(self):
        return self.balance if self.balance > self.limit else self.limit

    def owner_or(self, default):
        if self.owner is None:
            return default
        return self.owner

    def checked(self):
        if self.balance < 0:
            raise ValueError('overdrawn')
        return self.balance + 1

    def tiered(self):
        if self.balance > 1000:
            if self.frozen:
                return 3
            return 2
        return self.headroom() + 1

    def ratio(self):
        if self.limit > 0:
            return self.balance / self.limit
        return 0.0


def use_headroom(a):
    return a.headroom() * 2


def use_bigger(a):
    return a.bigger() + 1


def use_owner(a, d):
    return a.owner_or(d)


def use_checked(a):
    return a.checked() - 1


def use_tiered(a):
    return a.tiered() * 10


def use_ratio(a):
    return a.ratio() + 0.5


def total_headroom(accounts):
    total = 0
    for a in accounts:
        total = total + a.headroom()
    return total


_OWNER = ['someone']
_A = Account(100, 500, False, _OWNER)
_FROZEN = Account(100, 500, True, None)
_RICH = Account(5000, 500, False, _OWNER)
_RICH_FROZEN = Account(5000, 500, True, _OWNER)
_BROKE = Account(-5, 500, False, None)
_ODD = Account(2.5, 'x', None, 7)


def _prewarm() -> None:
    for _ in range(40):
        for a in (_A, _FROZEN, _RICH, _RICH_FROZEN):
            a.headroom()
            a.bigger()
            a.owner_or(1)
            a.checked()
            a.tiered()
            a.ratio()


@pytest.mark.parametrize(('fn', 'typical', 'others'), [
    (use_headroom, [(_A,), (_FROZEN,)], [(_RICH,), (_ODD,), (Account(1, 2.5, False, None),), (None,)]),
    (use_bigger, [(_A,), (_RICH,)], [(_ODD,), (Account(1.5, 1, False, None),), (Account(2 ** 40, 1, False, None),)]),
    (use_owner, [(_A, 'd'), (_FROZEN, 'd')], [(_ODD, None), (_FROZEN, None), (Account(1, 2, 3, 0), 'd')]),
    (use_checked, [(_A,), (_RICH,)], [(_BROKE,), (_ODD,), (Account(2 ** 29, 1, False, None),)]),
    (use_tiered, [(_A,), (_RICH,), (_RICH_FROZEN,), (_FROZEN,)], [(_ODD,), (_BROKE,)]),
    (use_ratio, [(_A,), (_RICH,)], [(Account(1, 0, False, None),), (Account(1.5, 2, False, None),), (_ODD,)]),
    (total_headroom, [([_A, _FROZEN, _RICH] * 6,)], [([],), ([_A, _ODD],), ([_A, None],)]),
], ids=lambda v: getattr(v, '__name__', None))
def test_matches_the_interpreter(fn, typical, others) -> None:
    with hir_session():
        _prewarm()
    md = check(fn, typical, others)
    assert md['kind'] == 'hir', md


def _graph(fn) -> str:
    return graph_of(fn)


def _spliced(fn, argsets) -> str:
    """`fn`'s graph once its calls are bodies: a compile made before a callee had a profile is made again."""

    drive(fn, argsets)
    text = _graph(fn)
    for _ in range(30):
        if ' CALL ' not in text:
            break
        # (on a busy machine the first compile can come before the callee's profile: it asks to be compiled again)
        for _ in range(80):
            for args in argsets:
                fn(*args)
        assert wait_jit_idle()
        text = _graph(fn)
    return text


_FRESH = """
class Account:
    def __init__(self, balance, limit, frozen):
        self.balance = balance
        self.limit = limit
        self.frozen = frozen

    def headroom(self):
        if self.frozen:
            return 0
        return self.limit - self.balance

    def checked(self):
        if self.balance < 0:
            raise ValueError('overdrawn')
        return self.balance + 1


def total_headroom(accounts):
    t = 0
    for a in accounts:
        t += a.headroom()
    return t


def use_checked(a):
    return a.checked() * 2
"""


def test_a_body_that_branches_is_spliced_with_its_branches() -> None:
    # (code of this test's own: the module's `Account` is handed odd objects by the tests above, in whatever order
    # and process the runner puts them, and a method whose profile has seen those is - rightly - not spliced)
    ns: dict = {'__name__': 'paal_hir_branching_fresh'}
    exec(compile(_FRESH, '<hir-branching-fresh>', 'exec'), ns)  # noqa: S102
    total_headroom, use_checked = ns['total_headroom'], ns['use_checked']
    _A, _FROZEN, _RICH = ns['Account'](10, 100, False), ns['Account'](10, 100, True), ns['Account'](5000, 9000, False)  # noqa
    with hir_session():
        for _ in range(300):
            for a in (_A, _FROZEN, _RICH):
                a.headroom()
                a.checked()
        text = _spliced(total_headroom, [([_A, _FROZEN, _RICH] * 6,)])
        assert ' CALL ' not in text and 'GuardFunction' in text, text
        assert '; spliced' in text and '; after call' in text, text
        text = _spliced(use_checked, [(_A,), (_RICH,)])
        # the way that raises is a way out to the interpreter, at the call
        assert ' CALL ' not in text and 'leave' in text, text


class _Token:
    def __init__(self, weight):
        self.weight = weight


class Holder:
    def __init__(self, token, spare):
        self.token = token
        self.spare = spare

    def pick(self):
        t = self.token
        if t is None:
            return self.spare
        return t


def picked(h):
    return h.pick().weight + 1


def test_references_are_what_they_were_whichever_way_the_body_went() -> None:
    token, spare = _Token(5), _Token(7)
    odd = _Token('heavy')
    holders = [Holder(token, spare), Holder(None, spare), Holder(odd, spare), Holder(None, None)]
    with hir_session():
        for _ in range(60):
            holders[0].pick()
            holders[1].pick()
    before = [sys.getrefcount(o) for o in (token, spare, odd)]
    md = check(picked, [(holders[0],), (holders[1],)], [(holders[2],), (holders[3],)])
    assert md['kind'] == 'hir' and md['callee_feedback'], md
    assert [sys.getrefcount(o) for o in (token, spare, odd)] == before
