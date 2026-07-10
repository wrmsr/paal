"""
The comprehension ops LIST_APPEND / SET_ADD / MAP_ADD peek a container at the bottom of a pass-through `unused[oparg-1]`
window (the oparg-deep addressing) and call PyList_Append / PySet_Add / PyDict_SetItem directly. They are only *emitted*
by inlined comprehensions, whose bytecode also carries an exception table + LOAD_FAST_AND_CLEAR / RERAISE that the
front-end does not yet lower - so they are not reachable end-to-end here. This pins that their recipes lower to valid
machine code (real execution rides on exception-table support landing). The oparg-deep addressing itself is exercised
end-to-end by COPY / SWAP in test_small_ops (`lst[i] += 1`).
"""
from ... import _rt
from ...mir.backend import assemble
from ...opinfo import OP_INFO_BY_NAME
from ...symbols import SymbolTable
from ..frontend import Block
from ..frontend import DecodedCode
from ..frontend import DecodedInstr
from ..lowering import lower


##


def _native_arch() -> str | None:
    m = _rt.get_build_info()['machine']
    return m if m in ('arm64', 'amd64') else None


def _assemble_single(name: str, oparg: int, depth_in: int) -> bytes:
    # a two-instruction program: <op> at full input depth, then RETURN_VALUE of the container left on top. Enough of a
    # CFG to drive the real lowering + backend and assert the op emits valid, relocation-free machine code.
    arch = _native_arch()
    assert arch is not None

    op = DecodedInstr(offset=0, opinfo=OP_INFO_BY_NAME[name], oparg=oparg, stack_depth=depth_in, target=None)
    depth_after = depth_in - op.opinfo.pops(oparg) + op.opinfo.pushes(oparg)
    ret = DecodedInstr(offset=2, opinfo=OP_INFO_BY_NAME['RETURN_VALUE'], oparg=0, stack_depth=depth_after, target=None)
    block = Block(label='bb0', offset=0, entry_depth=depth_in, instrs=(op, ret), successors=())
    decoded = DecodedCode(blocks=(block,), entry_label='bb0', stacksize=depth_in)

    mir = lower(decoded, nlocalsplus=4, helpers=SymbolTable(_rt.get_helper_addrs()), name='t')
    return assemble(mir, arch)


def test_comprehension_ops_lower_to_valid_code() -> None:
    if _native_arch() is None:
        return

    # (op, oparg, input depth): LIST_APPEND/SET_ADD = [container, unused[oparg-1], v]; MAP_ADD adds key+value on top
    for name, oparg, depth in [
        ('LIST_APPEND', 2, 3),
        ('SET_ADD', 2, 3),
        ('MAP_ADD', 2, 4),
        ('LIST_APPEND', 5, 6),  # a deeper window: container is 5 slots down
    ]:
        code = _assemble_single(name, oparg, depth)
        assert len(code) > 0, name


def test_comprehension_op_table_shapes() -> None:
    la = OP_INFO_BY_NAME['LIST_APPEND']
    assert la.may_error and not la.terminator
    assert la.pops(2) == 3 and la.pushes(2) == 2  # [list, unused[1], v] -> [list, unused[1]] : one net pop (v)
    assert la.pops(4) == 5 and la.pushes(4) == 4
    assert la.refuse_when_present == ()            # the unused window is pass-through, never refused

    ma = OP_INFO_BY_NAME['MAP_ADD']
    assert ma.pops(2) == 4 and ma.pushes(2) == 2  # [dict, unused[1], key, value] -> [dict, unused[1]] : two net pops
