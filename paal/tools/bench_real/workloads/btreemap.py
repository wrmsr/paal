"""Build an out-of-order index, scan a key range and compare two persistent revisions."""
import itertools

from omcore.collections.btreemap.btreemap import new_btree_map


def _index(seed: int) -> tuple[list[tuple[int, int]], list[tuple[int, int]]]:
    index = new_btree_map((i * 97 % 509, i + seed) for i in range(509))
    old = index
    for i in range(0, 509, 3):
        index = index.with_(i, old[i] * 2)
    for i in range(0, 509, 4):
        index = index.without(i)
    return list(itertools.islice(old.items_from(240), 20)), list(index.items_desc())


def work(n: int) -> list[tuple[list[tuple[int, int]], list[tuple[int, int]]]]:
    return [_index(i) for i in range(n)]
