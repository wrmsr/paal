"""
Standalone Go-like native ELF64 binary end-to-end test (zero CPython VM!):
`Arena` + `Vec[T]` + `HashMap[K, V]` + `Slice[T]` + generics + `match` + atomics, verified bit-for-bit against
`Llpy2Simulator`.
"""
import subprocess
from pathlib import Path

from paal.tools.c.probe import HostToolchainProber

from ..backends import Llpy2Simulator
from ..decls import acq_rel
from ..decls import addr_of
from ..decls import atomic_fetch_add
from ..decls import atomic_load
from ..decls import cast
from ..decls import cstr
from ..decls import extern_fn
from ..decls import fn
from ..decls import global_var
from ..decls import relaxed
from ..driver import Llpy2Compiler
from ..std import Arena
from ..std import HashMap
from ..std import Slice
from ..std import Vec
from ..types import Atomic
from ..types import ConstPtr
from ..types import Ptr
from ..types import c_char
from ..types import i32
from ..types import i64
from ..types import struct
from ..types import u64


##


_c_printf = extern_fn('printf', (ConstPtr[c_char],), i32, vararg=True)


@struct
class GraphNode:
    node_id: u64
    weight: i64
    next_node: Ptr[GraphNode]


@fn(export=False)
def _dot_slice(xs: Slice[i64], ys: Slice[i64]) -> i64:
    n: i64 = xs.len() if xs.len() < ys.len() else ys.len()
    acc: i64 = 0
    for i in range(n):
        acc += xs.get(i) * ys.get(i)
    return acc


@fn(export=False)
def _classify_bucket(v: i64) -> i64:
    match v:
        case 0 | 1:
            return 10
        case 2 | 3:
            return 20
        case _:
            return 30


_g_work_done = global_var('_g_work_done', Atomic[u64], init=0)


@fn(export=True, name='compute_workload')
def compute_workload() -> i64:
    total: i64 = 0

    # Lexical Arena holding a linked chain of `GraphNode`s + two `Slice[i64]` vectors (O(1) bulk free!).
    with Arena.new(8192) as arena:
        head: Ptr[GraphNode] = cast(Ptr[GraphNode], 0)
        for i in range(1, 11):
            node = arena.alloc(GraphNode)
            node.node_id = u64(i)
            node.weight = i * 3 + _classify_bucket(i % 5)
            node.next_node = head
            head = cast(Ptr[GraphNode], node)

        cur: Ptr[GraphNode] = head
        while cast(u64, cur) != 0:
            total += cur.deref.weight
            cur = cur.deref.next_node

        xs = arena.alloc_slice(i64, 6)
        ys = arena.alloc_slice(i64, 6)
        for i in range(6):
            xs.set(i, i + 1)
            ys.set(i, (i + 1) * 2)
        total += _dot_slice(xs, ys)

    # Generic `Vec[i64]` + `HashMap[u64, i64]` histogram!
    with Vec[i64].new() as items:
        with HashMap[u64, i64].new(16) as freq:
            for i in range(30):
                key: u64 = u64(i % 7)
                prev: i64 = freq.get_or(key, 0)
                freq.put(key, prev + 1)
                items.push(prev + 1)

            for k in range(7):
                total += freq.get_or(u64(k), 0) * (k + 1)

            for j in range(items.len()):
                total += items.get(j)

    atomic_fetch_add(addr_of(_g_work_done), 1, acq_rel)
    return total


@fn(export=True, name='main')
def standalone_main() -> i32:
    ans: i64 = compute_workload()
    done: u64 = atomic_load(addr_of(_g_work_done), relaxed)
    _c_printf(cstr('ANS=%lld DONE=%llu\n'), ans, done)
    return 0


def test_standalone_go_like_native_binary(tmp_path: Path) -> None:
    # 1. Compute reference result in pure-Python Simulator.
    sim = Llpy2Simulator(
        structs=(GraphNode,),
        globals_=(_g_work_done,),
        functions=(compute_workload,),
    )
    expected = sim.call(compute_workload)
    assert expected > 0

    # 2. Build & link standalone ELF64 native binary (zero CPython!).
    bundle = HostToolchainProber().probe()
    compiler = Llpy2Compiler()
    _, linked = compiler.build_executable(
        module_name='llpy2_standalone_app',
        bundle=bundle,
        structs=(GraphNode,),
        globals_=(_g_work_done,),
        functions=(compute_workload, standalone_main),
    )

    exe = tmp_path / 'llpy2_standalone_app'
    exe.write_bytes(linked.data)
    exe.chmod(0o700)
    proc = subprocess.run([str(exe)], check=False, capture_output=True, text=True)
    assert proc.returncode == 0, f'standalone binary failed: {proc.stderr}'
    assert proc.stdout.strip() == f'ANS={expected} DONE=1'
