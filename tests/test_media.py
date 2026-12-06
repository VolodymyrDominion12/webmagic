import io
from pathlib import Path

import pytest
from PIL import Image

from webmagic.services.media import MediaValidationError, save_optimized_webp


def _make_png_bytes(width: int, height: int) -> bytes:
    img = Image.new("RGB", (width, height), color=(37, 99, 235))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def test_save_optimized_webp_converts_and_preserves_dimensions(tmp_path: Path) -> None:
    raw = _make_png_bytes(400, 200)
    saved = save_optimized_webp(raw, tmp_path)

    assert saved.url.startswith("/static/uploads/")
    assert saved.filename.endswith(".webp")
    assert saved.width == 400
    assert saved.height == 200
    assert (tmp_path / saved.filename).exists()


def test_save_optimized_webp_resizes_oversized_images(tmp_path: Path) -> None:
    raw = _make_png_bytes(2400, 1200)
    saved = save_optimized_webp(raw, tmp_path)

    assert saved.width == 1600
    assert saved.height == 800


def test_save_optimized_webp_rejects_invalid_and_empty_files(tmp_path: Path) -> None:
    with pytest.raises(MediaValidationError):
        save_optimized_webp(b"", tmp_path)

    with pytest.raises(MediaValidationError):
        save_optimized_webp(b"not an image at all", tmp_path)
