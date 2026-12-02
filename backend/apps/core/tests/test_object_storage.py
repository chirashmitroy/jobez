from urllib.parse import parse_qs, urlparse

from django.core.files.storage import FileSystemStorage
from django.test import override_settings
from storages.backends.s3 import S3Storage

from apps.core.downloads import private_file_response
from apps.core.storage import private_storage

S3_SETTINGS = {
    "USE_OBJECT_STORAGE": True,
    "EVIDENCE_BUCKET": "fmc-evidence-test",
    "AWS_ACCESS_KEY_ID": "AKIAEXAMPLEEXAMPLE00",
    "AWS_SECRET_ACCESS_KEY": "example-secret-key-for-signing-only",
}


class StoredFile:
    def __init__(self, storage, name):
        self.storage = storage
        self.name = name

    def __bool__(self):
        return True


def test_local_storage_by_default():
    assert isinstance(private_storage(), FileSystemStorage)


@override_settings(**S3_SETTINGS)
def test_object_storage_uses_private_bucket_and_five_minute_links():
    storage = private_storage()
    assert isinstance(storage, S3Storage)
    assert storage.bucket_name == "fmc-evidence-test" and storage.default_acl == "private"
    response = private_file_response(StoredFile(storage, "evidence/abc.pdf"), "proof.pdf")
    query = parse_qs(urlparse(response.url).query)
    assert response.status_code == 302 and response["Cache-Control"] == "private, no-store"
    assert query["X-Amz-Expires"] == ["300"]
    assert 'filename="proof.pdf"' in query["response-content-disposition"][0]
