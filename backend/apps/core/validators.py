import io
import re
from pathlib import PurePath

import magic
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.files.base import ContentFile
from PIL import Image, UnidentifiedImageError

MAGIC_SAMPLE_BYTES = 2048
MAX_IMAGE_PIXELS = 40_000_000

DOCUMENT_TYPES = {
    "pdf": {"application/pdf"},
    "jpg": {"image/jpeg"},
    "jpeg": {"image/jpeg"},
    "png": {"image/png"},
    "webp": {"image/webp"},
}
ATTACHMENT_TYPES = {
    **DOCUMENT_TYPES,
    "docx": {"application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/zip"},
    "xlsx": {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/zip"},
    "zip": {"application/zip"},
}
IMAGE_TYPES = {key: DOCUMENT_TYPES[key] for key in ("jpg", "jpeg", "png", "webp")}
IMAGE_SAVE_FORMATS = {"JPEG": "jpg", "PNG": "png", "WEBP": "webp"}

GSTIN_PATTERN = re.compile(r"^[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")
GSTIN_ALPHABET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
INDIAN_MOBILE_PATTERN = re.compile(r"^[6-9][0-9]{9}$")


def file_extension(name):
    return PurePath(name).suffix.lower().lstrip(".")


def detect_mime_type(uploaded_file):
    uploaded_file.seek(0)
    sample = uploaded_file.read(MAGIC_SAMPLE_BYTES)
    uploaded_file.seek(0)
    return magic.from_buffer(sample, mime=True)


def validate_upload(uploaded_file, allowed_types=DOCUMENT_TYPES, max_mb=None):
    max_bytes = (max_mb or settings.MAX_UPLOAD_MB) * 1024 * 1024
    if uploaded_file.size > max_bytes:
        raise ValidationError(f"File is larger than {max_bytes // (1024 * 1024)} MB.")
    extension = file_extension(uploaded_file.name)
    if extension not in allowed_types:
        raise ValidationError("This file type is not allowed.")
    if detect_mime_type(uploaded_file) not in allowed_types[extension]:
        raise ValidationError("File contents do not match its type.")
    return extension


def validate_image(uploaded_file, max_mb=None):
    validate_upload(uploaded_file, IMAGE_TYPES, max_mb)
    try:
        uploaded_file.seek(0)
        with Image.open(uploaded_file) as image:
            image_format = image.format
            if image_format not in IMAGE_SAVE_FORMATS:
                raise ValidationError("This image type is not allowed.")
            if image.width * image.height > MAX_IMAGE_PIXELS:
                raise ValidationError("Image is too large.")
            image.load()
            clean_image = Image.new(image.mode, image.size)
            clean_image.paste(image)
    except (UnidentifiedImageError, OSError) as error:
        raise ValidationError("Image could not be read.") from error
    output = io.BytesIO()
    clean_image.save(output, format=image_format)
    return ContentFile(output.getvalue(), name=f"image.{IMAGE_SAVE_FORMATS[image_format]}")


def gstin_check_character(first_fourteen):
    total = 0
    for position, character in enumerate(first_fourteen):
        factor = 1 if position % 2 == 0 else 2
        product = GSTIN_ALPHABET.index(character) * factor
        total += product // 36 + product % 36
    return GSTIN_ALPHABET[(36 - total % 36) % 36]


def validate_gstin(value):
    gstin = (value or "").strip().upper()
    if not GSTIN_PATTERN.match(gstin):
        raise ValidationError("Enter a valid 15-character GSTIN.")
    if gstin_check_character(gstin[:14]) != gstin[14]:
        raise ValidationError("GSTIN check digit is wrong.")
    return gstin


def validate_indian_phone(value):
    digits = re.sub(r"[\s-]", "", value or "")
    if digits.startswith("+91"):
        digits = digits[3:]
    elif digits.startswith("0"):
        digits = digits[1:]
    if not INDIAN_MOBILE_PATTERN.match(digits):
        raise ValidationError("Enter a valid Indian mobile number.")
    return f"+91{digits}"
