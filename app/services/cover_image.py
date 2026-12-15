"""Bound the working set on the Pi and keep small originals byte-for-byte."""
from io import BytesIO
from threading import Lock

from PIL import Image, ImageOps

_MAX_PIXELS = 26_000_000
_MAX_STORED = 10 * 1024 * 1024
_decode = Lock()


def optimize(raw: bytes) -> bytes | None:
    """Return a smaller static cover, the original, or None for unsafe inputs."""
    fallback = raw if len(raw) <= _MAX_STORED else None
    with _decode:
        try:
            with Image.open(BytesIO(raw), formats=("JPEG", "PNG", "GIF", "WEBP")) as im:
                if im.width * im.height > _MAX_PIXELS:
                    return None
                if getattr(im, "is_animated", False):
                    return fallback
                if len(raw) < 100_000 and max(im.size) <= 1600:
                    return raw
                im.thumbnail((1600, 1600), Image.Resampling.LANCZOS)
                ImageOps.exif_transpose(im, in_place=True)
                output = BytesIO()
                if im.has_transparency_data:
                    im.convert("RGBA").save(output, "PNG", optimize=True)
                else:
                    im.convert("RGB").save(output, "JPEG", quality=87, optimize=True)
                data = output.getvalue()
                if 100 <= len(data) <= min(_MAX_STORED, len(raw) * 0.85):
                    return data
                return fallback
        except Image.DecompressionBombError:
            return None
        except (OSError, ValueError, SyntaxError, EOFError):
            # Retain compatibility with small legacy covers that Pillow cannot decode.
            return raw if len(raw) < 100_000 else None
