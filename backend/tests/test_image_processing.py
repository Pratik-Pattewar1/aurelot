"""Untrusted image handling."""

from io import BytesIO

import pytest
from PIL import Image

from app.core.errors import BusinessRuleError
from app.services.image_processing import MAX_OUTPUT_EDGE, MAX_UPLOAD_BYTES, process_image


def _image_bytes(fmt: str, size=(800, 600), mode="RGB", **save_kwargs) -> bytes:
    buf = BytesIO()
    Image.new(mode, size, (200, 120, 40) if mode == "RGB" else None).save(buf, format=fmt, **save_kwargs)
    return buf.getvalue()


@pytest.mark.parametrize("fmt", ["JPEG", "PNG", "WEBP"])
def test_supported_formats_become_webp(fmt):
    out = process_image(_image_bytes(fmt))
    assert out.content_type == "image/webp"
    assert Image.open(BytesIO(out.data)).format == "WEBP"
    assert (out.width, out.height) == (800, 600)


def test_large_images_are_downscaled():
    out = process_image(_image_bytes("PNG", size=(4000, 2000)))
    assert max(out.width, out.height) == MAX_OUTPUT_EDGE
    assert (out.width, out.height) == (1600, 800)


def test_exif_metadata_is_stripped():
    from PIL.TiffImagePlugin import IFDRational

    exif = Image.Exif()
    exif[0x010F] = "SecretCameraMaker"  # Make
    exif[0x8825] = {1: "N", 2: (IFDRational(12), IFDRational(34), IFDRational(56))}  # GPS latitude
    source = _image_bytes("JPEG", exif=exif.tobytes())
    assert Image.open(BytesIO(source)).getexif().get_ifd(0x8825), "fixture must really contain GPS"

    out = process_image(source)
    assert b"SecretCameraMaker" not in out.data
    assert not Image.open(BytesIO(out.data)).getexif()


def test_transparency_preserved():
    out = process_image(_image_bytes("PNG", mode="RGBA"))
    assert Image.open(BytesIO(out.data)).mode == "RGBA"


@pytest.mark.parametrize("payload", [
    b"",
    b"not an image at all",
    b"<?php system($_GET['c']); ?>",
    b"GIF89a" + b"\x00" * 100,
    _image_bytes("BMP") if True else b"",
])
def test_rejects_non_images_and_unsupported_formats(payload):
    with pytest.raises(BusinessRuleError) as exc:
        process_image(payload)
    assert exc.value.code == "invalid_image"


def test_rejects_disguised_file_regardless_of_name():
    # A script renamed to .jpg has no JPEG magic bytes; the filename is never consulted.
    with pytest.raises(BusinessRuleError):
        process_image(b"#!/bin/sh\nrm -rf /\n")


def test_rejects_truncated_image():
    data = _image_bytes("PNG")
    with pytest.raises(BusinessRuleError):
        process_image(data[: len(data) // 2])


def test_rejects_oversized_upload():
    with pytest.raises(BusinessRuleError):
        process_image(b"\xff\xd8\xff" + b"\x00" * MAX_UPLOAD_BYTES)


def test_rejects_decompression_bomb_dimensions():
    # A tiny PNG file that claims to be 10000 x 10000 pixels.
    data = _image_bytes("PNG", size=(10000, 10000), mode="L")
    assert len(data) < MAX_UPLOAD_BYTES
    with pytest.raises(BusinessRuleError):
        process_image(data)


def test_trailing_polyglot_payload_is_discarded():
    data = _image_bytes("JPEG") + b"<script>alert(1)</script>"
    out = process_image(data)
    assert b"<script>" not in out.data
