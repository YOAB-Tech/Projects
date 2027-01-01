"""Serialize read-modify-replace operations across Studio HTTP threads."""

from functools import wraps
from threading import RLock


_lock = RLock()


def serialized_update(function):
    @wraps(function)
    def update(*args, **kwargs):
        with _lock:
            return function(*args, **kwargs)
    return update
