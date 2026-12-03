from omcore.sql import queries as sq
from omcore.sql.params import ParamStyle


Q = sq.Q


def one(k: int) -> tuple[str, int]:
    q = Q.select(
        [Q.i.id, Q.i.name, Q.i.total],
        Q.n.orders,
        Q.and_(Q.eq(Q.i.customer, f'bob{k}'), Q.gt(Q.i.total, 100 + k), Q.in_(Q.i.status, ['new', 'paid'])),
    )
    r = sq.render(q, param_style=ParamStyle.QMARK)
    if r.params is None:
        raise ValueError('expected bound SQL parameters')
    return r.s, len(r.params)


def work(n: int) -> list[tuple[str, int]]:
    return [one(k) for k in range(n)]
