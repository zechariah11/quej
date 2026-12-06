"""Validate and store uploaded images.

Every upload is decoded with Pillow (so only real images get in), rotated upright, downscaled,
and re-encoded as JPEG. Re-encoding drops all metadata, including EXIF GPS coordinates.
"""

from __future__ import annotations

import hashlib
import io
import os
import uuid
from dataclasses import dataclass
from pathlib import Path

import pillow_heif
from PIL import Image, ImageOps, UnidentifiedImageError

pillow_heif.register_heif_opener()

Image.MAX_IMAGE_PIXELS = 60_000_000  # refuse decompression bombs
ALLOWED_FORMATS = {"JPEG", "MPO", "PNG", "WEBP", "HEIF", "GIF"}
MAX_EDGE = 2000  # plenty for reading poster text; Claude downsizes beyond ~1568 px anyway
THUMB_EDGE = 480


class ImageRejected(ValueError):
    pass


@dataclass(frozen=True)
class StoredImage:
    width: int
    height: int
    size_bytes: int
    sha256: str
    mime: str = "image/jpeg"


def asset_path(assets_dir: Path, asset_id: uuid.UUID, thumb: bool = False) -> Path:
    return assets_dir / f"{asset_id}{'.thumb' if thumb else ''}.jpg"


def _flatten(im: Image.Image) -> Image.Image:
    if im.mode in ("RGBA", "LA", "P"):
        im = im.convert("RGBA")
        bg = Image.new("RGB", im.size, (255, 255, 255))
        bg.paste(im, mask=im.getchannel("A"))
        return bg
    return im.convert("RGB") if im.mode != "RGB" else im


def _encode(im: Image.Image, edge: int, quality: int) -> bytes:
    copy = im.copy()
    copy.thumbnail((edge, edge), Image.Resampling.LANCZOS)
    out = io.BytesIO()
    copy.save(out, "JPEG", quality=quality, optimize=True, progressive=True)
    return out.getvalue()


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640)
    with os.fdopen(fd, "wb") as f:
        f.write(data)
    os.replace(tmp, path)


def _load(data: bytes) -> Image.Image:
    """Decode an upload into an upright RGB image, or raise ImageRejected."""
    if not data:
        raise ImageRejected("The file is empty.")
    try:
        with Image.open(io.BytesIO(data)) as probe:
            if probe.format not in ALLOWED_FORMATS:
                raise ImageRejected("Only photos and screenshots (JPEG, PNG, HEIC, WebP, GIF) can be added.")
            probe.verify()
        im = Image.open(io.BytesIO(data))
        im.seek(0)
        im.load()
    except ImageRejected:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, SyntaxError, ValueError) as e:
        raise ImageRejected("That file isn't an image we can read.") from e
    return _flatten(ImageOps.exif_transpose(im))


def to_jpeg(data: bytes) -> bytes:
    """The same JPEG store_image keeps, without writing it anywhere."""
    return _encode(_load(data), MAX_EDGE, 86)


def store_image(data: bytes, assets_dir: Path, asset_id: uuid.UUID) -> StoredImage:
    im = _load(data)
    full = _encode(im, MAX_EDGE, 86)
    thumb = _encode(im, THUMB_EDGE, 80)
    assets_dir.mkdir(parents=True, exist_ok=True)
    _write_atomic(asset_path(assets_dir, asset_id), full)
    _write_atomic(asset_path(assets_dir, asset_id, thumb=True), thumb)
    with Image.open(io.BytesIO(full)) as stored:
        w, h = stored.size
    return StoredImage(w, h, len(full), hashlib.sha256(full).hexdigest())


def delete_image(assets_dir: Path, asset_id: uuid.UUID) -> None:
    for thumb in (False, True):
        asset_path(assets_dir, asset_id, thumb).unlink(missing_ok=True)
