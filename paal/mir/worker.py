"""`python -m paal.mir.worker`: the backend compile stage as a hardened subprocess (docs/54) - see stage.py."""
from ..workers.subproc import run_subproc_worker
from .backend import InsMemoCache
from .stage import handle_worker_request


##


def _main() -> None:
    worker_memos = InsMemoCache()
    try:
        run_subproc_worker(
            lambda req: handle_worker_request(req, ins_memos=worker_memos),
            recursion_limit=100_000,
        )
    finally:
        worker_memos.clear()


if __name__ == '__main__':
    _main()
