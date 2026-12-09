"""Synchronization for Transformers' lazily exported runtime classes."""

from threading import Lock

# Cold model requests can resolve different exports from the same lazy module.
transformers_import_lock = Lock()
