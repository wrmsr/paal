from .base import (
    IrPass,
    PassManager,
)

from .cfg import (
    SimplifyCfgPass,
)

from .dce import (
    DeadCodeElimPass,
)

from .fold import (
    ConstantFoldingPass,
)

from .inline import (
    InlinePass,
)

from .rotate import (
    LoopRotatePass,
)

from .strip import (
    DeadGlobalStripPass,
)

from .unroll import (
    LoopUnrollPass,
)
