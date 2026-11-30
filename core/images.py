"""Server-side image optimisation pipeline for listing photos.

Accepts anything Pillow (+ pillow-heif) can decode — JPEG, PNG, WebP, HEIC/HEIF
from iPhones, AVIF, BMP, GIF, TIFF — and produces two web-ready WebP files:
a large display image and a lightweight thumbnail. EXIF orientation is applied
and all metadata (including GPS coordinates) is stripped for seller privacy.
"""

from __future__ import annotations

import io
import uuid
from dataclasses import dataclass

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from django.utils.translation import gettext as _
from PIL import Image, ImageOps, UnidentifiedImageError

try:  # iPhone HEIC/HEIF support
    from pillow_heif import register_heif_opener

    register_heif_opener()
    HEIF_ENABLED = True
except Exception:  # pragma: no cover - optional dependency
    HEIF_ENABLED = False

Image.MAX_IMAGE_PIXELS = 80_000_000  # guard against decompression bombs

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".heic", ".heif", ".avif", ".bmp", ".gif", ".tif", ".tiff"}


@dataclass
class ProcessedImage:
    image: ContentFile
    thumbnail: ContentFile
    width: int
    height: int


def _to_rgb(img: Image.Image) -> Image.Image:
    if img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info):
        img = img.convert("RGBA")
        background = Image.new("RGB", img.size, (255, 255, 255))
        background.paste(img, mask=img.split()[-1])
        return background
    return img.convert("RGB") if img.mode != "RGB" else img


def _encode_webp(img: Image.Image, max_edge: int, quality: int) -> bytes:
    copy = img.copy()
    copy.thumbnail((max_edge, max_edge), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    copy.save(buf, format="WEBP", quality=quality, method=5)
    return buf.getvalue(), copy.size


def validate_upload(uploaded_file):
    name = (uploaded_file.name or "").lower()
    ext = "." + name.rsplit(".", 1)[-1] if "." in name else ""
    if ext and ext not in ALLOWED_EXTENSIONS:
        raise ValidationError(_("Unsupported file type: %(name)s") % {"name": uploaded_file.name})
    max_bytes = settings.LISTING_PHOTO_MAX_UPLOAD_MB * 1024 * 1024
    size = getattr(uploaded_file, "size", None)
    if size is None:
        pos = uploaded_file.tell()
        uploaded_file.seek(0, 2)
        size = uploaded_file.tell()
        uploaded_file.seek(pos)
    if size > max_bytes:
        raise ValidationError(
            _("%(name)s is too large (max %(mb)s MB).") % {"name": uploaded_file.name, "mb": settings.LISTING_PHOTO_MAX_UPLOAD_MB}
        )


def process_image(uploaded_file) -> ProcessedImage:
    validate_upload(uploaded_file)
    try:
        uploaded_file.seek(0)
        img = Image.open(uploaded_file)
        img.seek(0)  # first frame for animated formats
        img = ImageOps.exif_transpose(img)
        img.load()
    except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError):
        raise ValidationError(
            _("%(name)s could not be read as an image.") % {"name": uploaded_file.name}
        )
    img = _to_rgb(img)
    large, size = _encode_webp(img, settings.LISTING_PHOTO_MAX_EDGE, settings.LISTING_PHOTO_QUALITY)
    thumb, _size = _encode_webp(img, settings.LISTING_THUMB_MAX_EDGE, settings.LISTING_PHOTO_QUALITY - 6)
    stem = uuid.uuid4().hex[:16]
    return ProcessedImage(
        image=ContentFile(large, name=f"{stem}.webp"),
        thumbnail=ContentFile(thumb, name=f"{stem}_t.webp"),
        width=size[0],
        height=size[1],
    )
