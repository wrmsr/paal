"""Container, sequence, tuple, and dead-box-local peephole fusions."""
from .boxlocals import (
    elide_dead_box_locals,
)

from .core import (
    default_container_fusions,
    run_container_fusions,
)

from .intlists import (
    unbox_local_int_lists,
)

from .lists import (
    EmptyListExtendFusion,
    ListReversePrefixFusion,
    MapCtorFusion,
)

from .sets import (
    SetAndLenFusion,
    SetIorSubFusion,
    default_set_fusions,
)

from .tuplelookups import (
    fuse_tuple_compare_pairs,
    rewrite_tuple2_dict_lookups,
)

from .tuplesplices import (
    BuildListToTupleFusion,
    TupleConcatFusion,
    TupleRebuildFusion,
    default_tuple_splice_fusions,
)
