import io
import uuid
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps, UnidentifiedImageError

MAX_UPLOAD_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_IMAGE_WIDTH = 1600
ALLOWED_FORMATS = {"PNG", "JPEG", "WEBP"}


@dataclass(frozen=True)
class SavedMedia:
    url: str
    filename: str
    width: int
    height: int
    size_bytes: int


class MediaValidationError(ValueError):
    """Raised when uploaded file is invalid, unsupported, or exceeds size limits."""


def save_optimized_webp(raw_bytes: bytes, uploads_dir: Path) -> SavedMedia:
    if not raw_bytes:
        raise MediaValidationError("Файл порожній.")
    if len(raw_bytes) > MAX_UPLOAD_BYTES:
        raise MediaValidationError("Файл перевищує обмеження 5 МБ.")

    try:
        with Image.open(io.BytesIO(raw_bytes)) as img:
            if img.format not in ALLOWED_FORMATS:
                raise MediaValidationError("Підтримуються лише зображення PNG, JPEG або WebP.")
            normalized = ImageOps.exif_transpose(img)
            if normalized.mode not in ("RGB", "RGBA"):
                normalized = normalized.convert("RGBA" if "A" in normalized.getbands() else "RGB")

            if normalized.width > MAX_IMAGE_WIDTH:
                ratio = MAX_IMAGE_WIDTH / float(normalized.width)
                new_height = max(1, int(normalized.height * ratio))
                normalized = normalized.resize(
                    (MAX_IMAGE_WIDTH, new_height), Image.Resampling.LANCZOS
                )

            uploads_dir.mkdir(parents=True, exist_ok=True)
            filename = f"{uuid.uuid4().hex}.webp"
            target_path = uploads_dir / filename

            out_buffer = io.BytesIO()
            normalized.save(out_buffer, format="WEBP", quality=84, method=4)
            webp_bytes = out_buffer.getvalue()
            target_path.write_bytes(webp_bytes)

            return SavedMedia(
                url=f"/static/uploads/{filename}",
                filename=filename,
                width=normalized.width,
                height=normalized.height,
                size_bytes=len(webp_bytes),
            )
    except UnidentifiedImageError as exc:
        raise MediaValidationError("Не вдалося розпізнати зображення.") from exc
