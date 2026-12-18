"""Container, sequence, tuple, and dead-box-local peephole fusions."""
from .boxlocals import elide_dead_box_locals
from .core import default_container_fusions
from .core import run_container_fusions
from .lists import EmptyListExtendFusion
from .lists import ListReversePrefixFusion
from .lists import MapCtorFusion
from .sets import SetAndLenFusion
from .sets import SetIorSubFusion
from .sets import default_set_fusions
from .tuplelookups import fuse_tuple_compare_pairs
from .tuplelookups import rewrite_tuple2_dict_lookups
from .tuplesplices import BuildListToTupleFusion
from .tuplesplices import TupleConcatFusion
from .tuplesplices import TupleRebuildFusion
from .tuplesplices import default_tuple_splice_fusions


__all__ = [
    'BuildListToTupleFusion',
    'EmptyListExtendFusion',
    'ListReversePrefixFusion',
    'MapCtorFusion',
    'SetAndLenFusion',
    'SetIorSubFusion',
    'TupleConcatFusion',
    'TupleRebuildFusion',
    'default_container_fusions',
    'default_set_fusions',
    'default_tuple_splice_fusions',
    'elide_dead_box_locals',
    'fuse_tuple_compare_pairs',
    'rewrite_tuple2_dict_lookups',
    'run_container_fusions',
]
