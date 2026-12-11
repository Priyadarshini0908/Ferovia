"""Secure file upload validation helpers for batch photos and CSV imports."""

import csv
import io
import uuid
from pathlib import Path

from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image, UnidentifiedImageError
from rest_framework.exceptions import ValidationError

MAX_PHOTO_BYTES = 5 * 1024 * 1024  # 5 MB
MAX_CSV_BYTES = 2 * 1024 * 1024  # 2 MB

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
ALLOWED_IMAGE_MIMES = {"image/jpeg", "image/png", "image/webp"}
ALLOWED_PIL_FORMATS = {"JPEG", "PNG", "WEBP"}

ALLOWED_CSV_MIMES = {
    "text/csv",
    "application/csv",
    "text/plain",
    "application/vnd.ms-excel",
}

DANGEROUS_BINARY_PREFIXES = (
    b"MZ",        # PE / Windows EXE / DLL
    b"\x7fELF",   # Linux ELF
    b"#!",        # Shell / script shebang
    b"PK\x03\x04", # ZIP / APK / JAR
    b"%PDF",      # PDF
    b"<?php",     # PHP
    b"<svg",      # SVG
    b"<html",     # HTML
    b"<!DOCTYPE", # HTML
)

FORMULA_PREFIXES = ("=", "+", "@", "\t", "\r")


def _validate_single_extension(filename: str, allowed_exts: set[str]) -> str:
    """Reject empty names, path traversal, double extensions, and unallowed extensions."""
    if not filename or "\x00" in filename:
        raise ValidationError({"file": "Invalid filename."})
    if "/" in filename or "\\" in filename:
        raise ValidationError({"file": "Filename must not contain path separators."})
    base = Path(filename).name
    parts = base.split(".")
    if len(parts) != 2 or not parts[0] or not parts[1]:
        raise ValidationError(
            {"file": "Filename must have a single valid extension (double extensions are rejected)."}
        )
    ext = f".{parts[1].lower()}"
    if ext not in allowed_exts:
        raise ValidationError(
            {"file": f"Unsupported file extension '{ext}'. Allowed: {', '.join(sorted(allowed_exts))}."}
        )
    return ext


def _reject_dangerous_signatures(header_bytes: bytes) -> None:
    stripped = header_bytes.lstrip().lower()
    for sig in DANGEROUS_BINARY_PREFIXES:
        if header_bytes.startswith(sig) or stripped.startswith(sig.lower()):
            raise ValidationError({"file": "Executable or active script content is rejected."})


def validate_and_sanitize_photo(uploaded_file) -> SimpleUploadedFile:
    """Validate uploaded image size, single extension, MIME type, magic bytes, and Pillow decode."""
    if uploaded_file is None:
        raise ValidationError({"photo": "No photo file provided."})
    if uploaded_file.size == 0:
        raise ValidationError({"photo": "Uploaded file is empty."})
    if uploaded_file.size > MAX_PHOTO_BYTES:
        raise ValidationError({"photo": "Photo exceeds maximum allowed size of 5 MB."})

    ext = _validate_single_extension(uploaded_file.name, ALLOWED_IMAGE_EXTENSIONS)
    content_type = (getattr(uploaded_file, "content_type", "") or "").lower().split(";")[0].strip()
    if content_type and content_type not in ALLOWED_IMAGE_MIMES:
        raise ValidationError({"photo": f"Unsupported MIME type '{content_type}'."})

    raw = uploaded_file.read()
    _reject_dangerous_signatures(raw[:64])

    try:
        with Image.open(io.BytesIO(raw)) as img:
            img.verify()
            pil_format = (img.format or "").upper()
    except (UnidentifiedImageError, OSError, SyntaxError):
        raise ValidationError({"photo": "Uploaded file is not a valid image."})

    if pil_format not in ALLOWED_PIL_FORMATS:
        raise ValidationError({"photo": f"Image format '{pil_format}' is not permitted."})

    safe_name = f"{uuid.uuid4().hex}{ext}"
    return SimpleUploadedFile(name=safe_name, content=raw, content_type=content_type or f"image/{pil_format.lower()}")


def parse_and_validate_csv(uploaded_file, required_cols=None, max_rows: int = 200) -> list[dict]:
    """Validate uploaded CSV file and return parsed row dicts."""
    if uploaded_file is None:
        raise ValidationError({"file": "No CSV file provided."})
    if uploaded_file.size == 0:
        raise ValidationError({"file": "Uploaded CSV file is empty."})
    if uploaded_file.size > MAX_CSV_BYTES:
        raise ValidationError({"file": "CSV file exceeds maximum allowed size of 2 MB."})

    _validate_single_extension(uploaded_file.name, {".csv"})
    content_type = (getattr(uploaded_file, "content_type", "") or "").lower().split(";")[0].strip()
    if content_type and content_type not in ALLOWED_CSV_MIMES:
        raise ValidationError({"file": f"Unsupported MIME type '{content_type}' for CSV."})

    raw = uploaded_file.read()
    if b"\x00" in raw:
        raise ValidationError({"file": "Binary null bytes detected in CSV upload."})
    _reject_dangerous_signatures(raw[:64])

    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValidationError({"file": "CSV must be valid UTF-8 text."})

    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise ValidationError({"file": "CSV header row is missing."})

    required_cols = set(required_cols or {"batch_code", "name", "organism"})
    missing_cols = required_cols - set(reader.fieldnames)
    if missing_cols:
        raise ValidationError(
            {"file": f"Missing required CSV columns: {', '.join(sorted(missing_cols))}."}
        )

    rows = []
    for idx, row in enumerate(reader, start=2):
        if idx > max_rows + 2:
            raise ValidationError({"file": f"CSV import is limited to {max_rows} rows per upload."})
        cleaned = {}
        for k, v in row.items():
            if k is None:
                continue
            val = (v or "").strip()
            if val.startswith(FORMULA_PREFIXES):
                raise ValidationError(
                    {"file": f"Row {idx} column '{k}' starts with a disallowed formula prefix."}
                )
            if val != "":
                cleaned[k] = val
        rows.append(cleaned)

    if not rows:
        raise ValidationError({"file": "CSV contains no data rows."})
    return rows
