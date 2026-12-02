import io

import pytest
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.core.validators import (
    gstin_check_character,
    validate_gstin,
    validate_image,
    validate_indian_phone,
    validate_upload,
)

PDF_BYTES = b"%PDF-1.4\n1 0 obj\n<<>>\nendobj\ntrailer\n<<>>\n%%EOF\n"


def png_bytes(with_exif=False):
    output = io.BytesIO()
    image = Image.new("RGB", (4, 4), "red")
    if with_exif:
        exif = Image.Exif()
        exif[0x010F] = "SecretCamera"
        image.save(output, format="PNG", exif=exif)
    else:
        image.save(output, format="PNG")
    return output.getvalue()


def test_validate_upload_accepts_matching_pdf():
    upload = SimpleUploadedFile("degree.pdf", PDF_BYTES)

    assert validate_upload(upload) == "pdf"


def test_validate_upload_rejects_wrong_magic_type():
    upload = SimpleUploadedFile("degree.pdf", b"MZ\x90\x00 this is really an exe")

    with pytest.raises(ValidationError, match="do not match"):
        validate_upload(upload)


def test_validate_upload_rejects_unknown_extension():
    upload = SimpleUploadedFile("script.exe", PDF_BYTES)

    with pytest.raises(ValidationError, match="not allowed"):
        validate_upload(upload)


def test_validate_upload_rejects_oversize(settings):
    settings.MAX_UPLOAD_MB = 1
    upload = SimpleUploadedFile("big.pdf", PDF_BYTES + b"0" * (1024 * 1024))

    with pytest.raises(ValidationError, match="larger than 1 MB"):
        validate_upload(upload)


def test_validate_image_reencodes_and_drops_exif():
    upload = SimpleUploadedFile("photo.png", png_bytes(with_exif=True))

    cleaned = validate_image(upload)

    with Image.open(io.BytesIO(cleaned.read())) as image:
        assert image.format == "PNG"
        assert not image.getexif()


def test_validate_image_rejects_pdf_named_as_png():
    upload = SimpleUploadedFile("photo.png", PDF_BYTES)

    with pytest.raises(ValidationError):
        validate_image(upload)


def valid_gstin(first_fourteen="27AAPFU0939F1Z"):
    return first_fourteen + gstin_check_character(first_fourteen)


def test_gstin_known_valid_value():
    assert validate_gstin("27AAPFU0939F1ZV") == "27AAPFU0939F1ZV"


def test_gstin_is_upper_cased():
    assert validate_gstin(valid_gstin().lower()) == valid_gstin()


def test_gstin_wrong_check_digit_rejected():
    gstin = valid_gstin()
    wrong = gstin[:14] + ("A" if gstin[14] != "A" else "B")

    with pytest.raises(ValidationError, match="check digit"):
        validate_gstin(wrong)


@pytest.mark.parametrize("value", ["", "27AAPFU0939F1Z", "27AAPFU0939F1XV", "ABAAPFU0939F1ZV"])
def test_gstin_bad_format_rejected(value):
    with pytest.raises(ValidationError, match="15-character"):
        validate_gstin(value)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("9876543210", "+919876543210"),
        ("+91 98765 43210", "+919876543210"),
        ("098765-43210", "+919876543210"),
    ],
)
def test_indian_phone_normalised(raw, expected):
    assert validate_indian_phone(raw) == expected


@pytest.mark.parametrize("raw", ["5876543210", "98765", "+1 2025550100", "abcdefghij"])
def test_indian_phone_rejected(raw):
    with pytest.raises(ValidationError):
        validate_indian_phone(raw)
