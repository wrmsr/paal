# First, before any other module of the package is imported: every one after it is run with the package's own copy
# of the builtins, which the program's changes to the shared `builtins` module do not reach (paal.isolation).
from . import isolation as _isolation  # noqa: I001

__builtins__ = _isolation.BUILTINS  # type: ignore[assignment]  # noqa: A001

from .api import (  # noqa
    disable_code,
    enqueue_compile_request,
    get_build_info,
    get_compile_failure,
    get_compiled_metadata,
    get_code_info,
    get_code_state,
    get_type_feedback,
    install,
    is_compiled,
    is_installed,
    shutdown,
    take_compile_request,
    uninstall,
)

from .codeinfo import (  # noqa
    CodeInfo,
)

from .compiler import (  # noqa
    CompileFailure,
)

from .feedback import (  # noqa
    FeedbackBuffer,
    SiteFeedback,
    TypeFeedback,
)

from .marks import (  # noqa
    CompileMarks,
    compile_under_instrumentation,
)
