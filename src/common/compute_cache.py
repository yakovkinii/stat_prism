#  Copyright (C) 2023-2026  StatPrism Team
#  Balashevych O. K., Petrova N. V., Yakovkin I. I.
#
#  This file is part of StatPrism.
#
#  StatPrism is free software: you can redistribute it and/or modify it under
#  the terms of the GNU General Public License as published by the Free Software
#  Foundation, either version 3 of the License, or (at your option) any later
#  version.
#
#  StatPrism is distributed in the hope that it will be useful, but WITHOUT ANY
#  WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR
#  A PARTICULAR PURPOSE.  See the GNU General Public License for more details.
#
#  You should have received a copy of the GNU General Public License along with
#  StatPrism.  If not, see <https://www.gnu.org/licenses/>.


import functools
import hashlib
import threading
from collections import OrderedDict

import numpy as np
import pandas as pd

# In-process, content-addressed memo for expensive pure-math functions (polychoric estimation,
# the mediation bootstrap, parallel analysis). A study re-runs in full whenever the user changes
# any setting, including cosmetic ones (colour, prose level, verbal toggles); decorating the heavy
# functions here lets those re-renders reuse the earlier result instead of recomputing it. The key
# is a hash of the actual argument values, so a genuine data or parameter change misses the cache
# and recomputes, while an unrelated cosmetic change hits it. Only functions that return immutable
# values (tuples/floats) are safe to decorate, since cached results are shared, not copied.

_MAX_ENTRIES = 4096
_cache = OrderedDict()
_lock = threading.Lock()
_MISSING = object()


def _hash_into(hasher, value):
    if isinstance(value, np.ndarray):
        array = np.ascontiguousarray(value)
        hasher.update(b"nd")
        hasher.update(str(array.dtype).encode())
        hasher.update(str(array.shape).encode())
        hasher.update(array.tobytes())
    elif isinstance(value, pd.Series):
        hasher.update(b"sr")
        hasher.update(pd.util.hash_pandas_object(value, index=True).values.tobytes())
    elif isinstance(value, pd.DataFrame):
        hasher.update(b"df")
        hasher.update(repr(list(value.columns)).encode())
        hasher.update(pd.util.hash_pandas_object(value, index=True).values.tobytes())
    else:
        hasher.update(b"py")
        hasher.update(repr(value).encode())


def _make_key(qualname, args, kwargs):
    hasher = hashlib.blake2b(digest_size=16)
    hasher.update(qualname.encode())
    for arg in args:
        hasher.update(b"|")
        _hash_into(hasher, arg)
    for name in sorted(kwargs):
        hasher.update(b"|kw|")
        hasher.update(name.encode())
        _hash_into(hasher, kwargs[name])
    return hasher.digest()


def cached_compute(func):
    """Memoize a pure-math function on a content hash of its arguments. The wrapped function must
    return an immutable value (float, tuple of floats, or similar) because the cached object is
    returned to every caller without copying."""

    @functools.wraps(func)
    def wrapper(*args, **kwargs):
        key = _make_key(func.__qualname__, args, kwargs)
        with _lock:
            cached = _cache.get(key, _MISSING)
            if cached is not _MISSING:
                _cache.move_to_end(key)
                return cached
        result = func(*args, **kwargs)
        with _lock:
            _cache[key] = result
            _cache.move_to_end(key)
            while len(_cache) > _MAX_ENTRIES:
                _cache.popitem(last=False)
        return result

    return wrapper


def clear_compute_cache():
    """Drop every memoized result (used by tests)."""
    with _lock:
        _cache.clear()
