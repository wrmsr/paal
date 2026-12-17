"""hirowners.py PROGRAM [hir|direct] : whose the objects are, after a real program has warmed up (docs/80).

A reference count is cheap while the object is its owning thread's (a plain add) and slow from any other thread, or
once its counts have been merged (ob_tid 0): an atomic add, in a call. After the warm-up - and, as x/hirdiff.py does
before it steps, with the compile threads stopped and a collection made - every object the collector tracks is
counted by type and by owner: this thread's, merged, or another thread's (immortals aside).

What it shows (docs/80): a collection merges the counts of everything a thread that has ended allocated - and a
compile thread imports the compiler, so that is the compiler's own functions, classes and tables.

    ./python x/hirowners.py http_ping hir
    ./python x/hirowners.py http_ping direct
"""
import collections
import ctypes
import gc
import sys
import types


def main() -> None:
    name, mode = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else 'hir')

    import paal
    from paal.cpy.layout import object_layout
    from paal.runtime import shutdown_runtime
    from paal.testing import wait_jit_idle
    from paal.tools.bench import bench

    lay = object_layout()

    def owner(o: object) -> int | None:
        """The thread that owns `o`'s count: 0 once it is merged. None for an immortal (which has no owner either)."""

        if ctypes.c_uint32.from_address(id(o) + lay.ob_ref_local_offset).value == lay.immortal_refcnt_local:
            return None
        return ctypes.c_size_t.from_address(id(o) + lay.ob_tid_offset).value

    src, arg = bench.SUITES['real'][name]
    fn, a = bench._make(src, arg)
    paal.install(threshold=20, compile_workers=4, engine='hir', direct_entries=mode == 'direct')
    for _ in range(30):
        for _ in range(5):
            fn(a)
        wait_jit_idle(timeout=120.0)
    for _ in range(20):
        fn(1)
    wait_jit_idle(timeout=120.0)

    def census(title: str) -> None:
        mine = owner(object())
        kinds: dict[str, collections.Counter] = {'merged': collections.Counter(), 'another thread': collections.Counter()}
        total = 0
        for o in gc.get_objects():
            total += 1
            t = owner(o)
            if t is None or t == mine:
                continue
            kinds['merged' if t == 0 else 'another thread'][type(o).__name__] += 1
        print(f'{title}: {total} tracked objects')
        for kind, by_type in kinds.items():
            print(f'  {kind}: {sum(by_type.values())}  ' + ', '.join(f'{t} {n}' for t, n in by_type.most_common(8)))
        # the functions whose counts are merged, against the functions with compiled code
        compiled = merged = both = 0
        for o in gc.get_objects():
            if isinstance(o, types.FunctionType):
                has_code = bool(paal.get_compiled_metadata(o))
                is_merged = owner(o) == 0
                compiled += has_code
                merged += is_merged
                both += has_code and is_merged
        print(f'  functions: {compiled} with compiled code, {merged} with merged counts, {both} both')

    census('warmed up, the compile threads running')
    shutdown_runtime()
    census('the compile threads stopped')
    gc.collect()
    census('after a collection')
    for _ in range(3):
        fn(1)
    census('after three more requests')
    paal.shutdown()


if __name__ == '__main__':
    main()
