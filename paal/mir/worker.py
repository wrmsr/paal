"""`python -m paal.mir.worker`: the backend compile stage as a hardened subprocess (docs/54) - see stage.py."""
from ..workers.subproc import run_subproc_worker
from .stage import handle_worker_request


##


if __name__ == '__main__':
    run_subproc_worker(handle_worker_request, recursion_limit=100_000)
