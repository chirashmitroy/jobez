import uuid
from pathlib import PurePath

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from storages.backends.s3 import S3Storage


def private_storage():
    if settings.USE_OBJECT_STORAGE:
        return S3Storage(
            bucket_name=settings.EVIDENCE_BUCKET,
            default_acl="private",
            file_overwrite=False,
            querystring_auth=True,
            querystring_expire=settings.PRESIGNED_URL_SECONDS,
        )
    return FileSystemStorage(location=settings.PRIVATE_MEDIA_ROOT, base_url=None)


def random_name(folder: str, filename: str) -> str:
    extension = PurePath(filename).suffix.lower()
    return f"{folder}/{uuid.uuid4().hex}{extension}"


def credential_upload_path(instance, filename):
    return random_name("credentials", filename)


def evidence_upload_path(instance, filename):
    return random_name("evidence", filename)


def attachment_upload_path(instance, filename):
    return random_name("attachments", filename)


def evidence_pack_upload_path(instance, filename):
    return random_name("evidence-packs", filename)
