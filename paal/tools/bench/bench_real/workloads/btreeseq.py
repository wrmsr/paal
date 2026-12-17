"""Edit the middle of a persistent sequence and read slices from old and new revisions."""
from omcore.collections.btreeseq.btreeseq import new_btree_seq


def _edit(seed: int) -> tuple[list[int], list[int], list[int]]:
    original = new_btree_seq(range(1024))
    seq = original
    seen = []
    for i in range(48):
        pos = (i * 71 + seed) % (len(seq) - 12)
        seen.append(seq[pos])
        seq = seq.splice(pos, pos + 7, range(i, i + 11)).with_(pos + 1, -i)
        seq = seq.without(slice(pos + 5, pos + 8))
    return seen, list(original[120:145]), list(seq)


def work(n: int) -> list[tuple[list[int], list[int], list[int]]]:
    return [_edit(i) for i in range(n)]
