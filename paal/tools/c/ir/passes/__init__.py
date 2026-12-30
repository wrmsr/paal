from .base import IrPass
from .base import PassManager
from .cfg import SimplifyCfgPass
from .dce import DeadCodeElimPass
from .fold import ConstantFoldingPass
from .inline import InlinePass
from .strip import DeadGlobalStripPass
