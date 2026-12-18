"""Iterator virtualization passes (`range`, sequences, slices, `enumerate`, `reversed`, `dict`, `set`, `tuple`)."""
from .core import run_iterator_virtualization


__all__ = ['run_iterator_virtualization']
