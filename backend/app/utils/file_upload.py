from pathlib import Path
import uuid

from fastapi import UploadFile

from app.core.config import BACKEND_DIR, get_settings
from app.core.exceptions import ValidationAppError

IMAGE_MIME_TO_EXT: dict[str, str] = {
    "image/jpeg": "jpg",
    "image/png": "png",
    "image/webp": "webp",
}

RECEIPT_MIME_TO_EXT: dict[str, str] = {
    **IMAGE_MIME_TO_EXT,
    "application/pdf": "pdf",
}


def _matches_magic_bytes(data: bytes, expected_ext: str) -> bool:
    if expected_ext == "jpg":
        return data.startswith(b"\xff\xd8\xff")
    if expected_ext == "png":
        return data.startswith(b"\x89PNG\r\n\x1a\n")
    if expected_ext == "webp":
        return len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP"
    if expected_ext == "pdf":
        return data.startswith(b"%PDF-")
    return False


def save_validated_upload(
    file: UploadFile,
    *,
    subdir: str,
    allowed_mimes: dict[str, str] | None = None,
) -> str:
    """Validate MIME type, size, and magic bytes, then save under a UUID filename."""
    mime_map = allowed_mimes or IMAGE_MIME_TO_EXT
    content_type = (file.content_type or "").lower().strip()
    if content_type not in mime_map:
        raise ValidationAppError(
            f"Unsupported file content-type '{content_type}'",
            error_code="INVALID_FILE_TYPE",
        )

    expected_ext = mime_map[content_type]
    settings = get_settings()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024

    data = file.file.read(max_bytes + 1)
    if not data:
        raise ValidationAppError("Uploaded file is empty", error_code="EMPTY_FILE")
    if len(data) > max_bytes:
        raise ValidationAppError(
            f"File exceeds maximum allowed size of {settings.max_upload_size_mb}MB",
            error_code="FILE_TOO_LARGE",
        )
    if not _matches_magic_bytes(data, expected_ext):
        raise ValidationAppError(
            "File signature does not match declared content-type",
            error_code="INVALID_FILE_MAGIC",
        )

    base_dir = Path(settings.upload_dir)
    if not base_dir.is_absolute():
        base_dir = BACKEND_DIR / base_dir
    target_dir = (base_dir / subdir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid.uuid4()}.{expected_ext}"
    (target_dir / filename).write_bytes(data)
    clean_subdir = subdir.strip("/\\").replace("\\", "/")
    return f"/uploads/{clean_subdir}/{filename}"


def _resolve_upload_root() -> Path:
    settings = get_settings()
    base_dir = Path(settings.upload_dir)
    if not base_dir.is_absolute():
        base_dir = BACKEND_DIR / base_dir
    return base_dir.resolve()


def save_private_upload(
    file: UploadFile,
    *,
    subdir: str,
    allowed_mimes: dict[str, str] | None = None,
) -> str:
    """Validate MIME type, size, and magic bytes, then save outside public static mounts."""
    mime_map = allowed_mimes or RECEIPT_MIME_TO_EXT
    content_type = (file.content_type or "").lower().strip()
    if content_type not in mime_map:
        raise ValidationAppError(
            f"Unsupported file content-type '{content_type}'",
            error_code="INVALID_FILE_TYPE",
        )

    expected_ext = mime_map[content_type]
    settings = get_settings()
    max_bytes = settings.max_upload_size_mb * 1024 * 1024

    data = file.file.read(max_bytes + 1)
    if not data:
        raise ValidationAppError("Uploaded file is empty", error_code="EMPTY_FILE")
    if len(data) > max_bytes:
        raise ValidationAppError(
            f"File exceeds maximum allowed size of {settings.max_upload_size_mb}MB",
            error_code="FILE_TOO_LARGE",
        )
    if not _matches_magic_bytes(data, expected_ext):
        raise ValidationAppError(
            "File signature does not match declared content-type",
            error_code="INVALID_FILE_MAGIC",
        )

    base_dir = _resolve_upload_root()
    clean_subdir = subdir.strip("/\\").replace("\\", "/")
    target_dir = (base_dir / "_private" / clean_subdir).resolve()
    target_dir.mkdir(parents=True, exist_ok=True)

    filename = f"{uuid.uuid4()}.{expected_ext}"
    (target_dir / filename).write_bytes(data)
    return f"_private/{clean_subdir}/{filename}"


_EXT_TO_MIME: dict[str, str] = {ext: mime for mime, ext in RECEIPT_MIME_TO_EXT.items()}


def resolve_upload_file(stored_ref: str) -> tuple[Path, str] | None:
    """Safely resolve a stored upload reference inside UPLOAD_DIR without traversal."""
    if not stored_ref:
        return None
    rel = stored_ref.strip().lstrip("/")
    if rel.startswith("uploads/"):
        rel = rel[len("uploads/"):]
    base_dir = _resolve_upload_root()
    candidate = (base_dir / rel).resolve()
    try:
        candidate.relative_to(base_dir)
    except ValueError:
        return None
    if not candidate.is_file():
        return None
    ext = candidate.suffix.lstrip(".").lower()
    media_type = _EXT_TO_MIME.get(ext, "application/octet-stream")
    return candidate, media_type
