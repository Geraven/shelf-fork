"""Version private browser URLs and bound resident cover bytes per worker."""
from collections import OrderedDict
from hashlib import blake2s
import os
from threading import Lock

from app import household
from app.services import covers, cover_image

LIMIT = 64 * 1024 * 1024
_entries = OrderedDict()
_size = 0
_lock = Lock()


def version(info):
    identity = (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns,
                household.current_household.get(), household.current_user.get())
    return blake2s(repr(identity).encode(), digest_size=12).hexdigest()


def browser_path(path, width=None):
    if not path or not path.startswith("covers/") or path.startswith("covers/preview_"):
        return path
    try:
        file = covers.cover_file(path)
        if file and not file.is_symlink():
            return f"{path}?v={version(file.stat())}" + (f"&w={width}" if width in (120, 240) else "")
    except OSError:
        pass
    return path


def resident(path, tag, width):
    """Look up bytes only after the route has checked current permissions."""
    key = (path, tag, width)
    with _lock:
        if key in _entries:
            _entries.move_to_end(key)
            return _entries[key]
    return None


def read(path, tag, width=None):
    """Call only after household, visibility and path checks."""
    global _size
    key = (path, tag, width)
    data = resident(path, tag, width)
    if data is not None:
        return data
    with open(path, "rb") as stream:
        if version(os.fstat(stream.fileno())) != tag:
            return None
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        return None
    if width:
        data = cover_image.thumbnail(data, width)
    with _lock:
        if key not in _entries:
            while _entries and (_size + len(data) > LIMIT or len(_entries) >= 4096):
                _size -= len(_entries.popitem(last=False)[1])
            _entries[key] = data
            _size += len(data)
    return data
