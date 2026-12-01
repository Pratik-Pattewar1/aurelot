"""Untrusted image upload -> safe, normalised WebP.

Security properties:
  * The format is detected from the file CONTENT (magic bytes via Pillow),
    never from the filename or the client-supplied Content-Type.
  * Pixel-count limit defends against decompression bombs.
  * Full decode + re-encode discards everything that is not pixels: EXIF
    (including GPS location), ICC/XMP metadata, trailing polyglot payloads.
"""

from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.errors import BusinessRuleError

ALLOWED_FORMATS = frozenset({"JPEG", "PNG", "WEBP"})
MAX_UPLOAD_BYTES = 5 * 1024 * 1024
MAX_PIXELS = 40_000_000           # e.g. 8000 x 5000
MAX_OUTPUT_EDGE = 1600            # longest edge after resizing
WEBP_QUALITY = 82


@dataclass(frozen=True, slots=True)
class ProcessedImage:
    data: bytes
    width: int
    height: int
    content_type: str = "image/webp"


def _reject(message: str) -> BusinessRuleError:
    return BusinessRuleError(message, code="invalid_image")


def process_image(raw: bytes) -> ProcessedImage:
    if not raw:
        raise _reject("The file is empty.")
    if len(raw) > MAX_UPLOAD_BYTES:
        raise _reject("Images must be 5 MB or smaller.")

    try:
        with Image.open(BytesIO(raw)) as probe:
            if probe.format not in ALLOWED_FORMATS:
                raise _reject("Only JPEG, PNG and WebP images are accepted.")
            width, height = probe.size
            if width * height > MAX_PIXELS:
                raise _reject("The image dimensions are too large.")
            probe.verify()  # structural integrity check (consumes the image)

        with Image.open(BytesIO(raw)) as img:
            img = ImageOps.exif_transpose(img)  # honour camera rotation, then drop EXIF
            img = img.convert("RGBA" if img.mode in ("RGBA", "LA", "P") else "RGB")
            img.thumbnail((MAX_OUTPUT_EDGE, MAX_OUTPUT_EDGE), Image.Resampling.LANCZOS)
            out = BytesIO()
            img.save(out, format="WEBP", quality=WEBP_QUALITY, method=4)
            return ProcessedImage(data=out.getvalue(), width=img.width, height=img.height)
    except BusinessRuleError:
        raise
    except (UnidentifiedImageError, Image.DecompressionBombError, OSError, ValueError, SyntaxError) as exc:
        raise _reject("The file is not a valid image.") from exc
