# ruff: noqa: S101
from .. import bench_dc_next


##


def test_bench_dc_next_parity_all_layouts() -> None:
    """Every hand-written candidate layout in every group produces the exact same deterministic checksum."""

    checksums = bench_dc_next.verify_all_parity(scale=0.04)
    assert set(checksums) == {'ins_vec', 'tmp_table', 'replace', 'synth_qbe'}
    assert all(v != 0 for v in checksums.values())


def test_bench_dc_next_gc_footprint_smoke() -> None:
    fp = bench_dc_next.measure_gc_footprint(scale=0.05)
    assert set(fp) == {
        'baseline_py',
        'current_nogc',
        'pure_py_next_sv4',
        'pure_py_next_sv8',
        'pure_py_next_packed_ba',
        'dc_packed',
    }
    # Pure-Python next-gen layouts and no_gc both slash GC-tracked objects vs baseline slotted classes.
    assert fp['pure_py_next_sv4']['gc_objs_delta'] < fp['baseline_py']['gc_objs_delta']
    assert fp['pure_py_next_sv8']['gc_objs_delta'] < fp['baseline_py']['gc_objs_delta']
    assert fp['pure_py_next_packed_ba']['gc_objs_delta'] < fp['baseline_py']['gc_objs_delta']
    assert fp['dc_packed']['gc_objs_delta'] < fp['baseline_py']['gc_objs_delta']
    assert fp['current_nogc']['gc_objs_delta'] < fp['baseline_py']['gc_objs_delta']
