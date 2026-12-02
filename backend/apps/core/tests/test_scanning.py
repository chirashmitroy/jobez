import socket
import threading

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings

from apps.cases.models import CaseEvidence
from apps.cases.tests.factories import engagement
from apps.cases.tests.test_disputes import PDF, open_dispute
from apps.core.scanning import ClamAVScanner, DummyFileScanner, ScannerUnavailable, ScanStatus
from apps.trust.models import Flag

EICAR_REPLY = b"stream: Eicar-Signature FOUND\0"


class DummyInfectedScanner(DummyFileScanner):
    def scan(self, file_bytes):
        return ScanStatus.INFECTED


def fake_clamd(reply: bytes):
    server = socket.socket()
    server.bind(("127.0.0.1", 0))
    server.listen(1)
    received = []

    def answer():
        conn, _ = server.accept()
        with conn:
            data = b""
            while not data.endswith(b"\0\0\0\0"):
                data += conn.recv(65536)
            received.append(data)
            conn.sendall(reply)
        server.close()

    threading.Thread(target=answer, daemon=True).start()
    return server.getsockname()[1], received


@pytest.mark.parametrize(("reply", "status"), [(b"stream: OK\0", "CLEAN"), (EICAR_REPLY, "INFECTED")])
def test_clamav_scanner_speaks_instream(reply, status):
    port, received = fake_clamd(reply)
    with override_settings(CLAMAV_HOST="127.0.0.1", CLAMAV_PORT=port):
        assert ClamAVScanner().scan(b"x" * 70000) == status
    assert received[0].startswith(b"zINSTREAM\0")


def test_clamav_unreachable_raises():
    with override_settings(CLAMAV_HOST="127.0.0.1", CLAMAV_PORT=1), pytest.raises(ScannerUnavailable):
        ClamAVScanner().scan(b"data")


@pytest.mark.django_db
@override_settings(FILE_SCANNER_CLASS="apps.core.tests.test_scanning.DummyInfectedScanner")
def test_infected_upload_is_quarantined_flagged_and_never_served(
    client_for, django_capture_on_commit_callbacks
):
    client, neha, application = engagement()
    case = open_dispute(client_for, neha, application, django_capture_on_commit_callbacks)
    with django_capture_on_commit_callbacks(execute=True):
        response = client_for(neha).post(
            f"/api/cases/{case.pk}/evidence/",
            {"kind": "FILE", "file": SimpleUploadedFile("virus.pdf", PDF)},
            format="multipart",
        )
    item = CaseEvidence.objects.get(pk=response.json()["id"])
    assert item.scan_status == "INFECTED" and item.file.name.startswith("quarantine/")
    assert Flag.objects.filter(profile=neha, kind="INFECTED_UPLOAD").exists()
    assert client_for(neha).get(f"/api/cases/{case.pk}/evidence/{item.pk}/file/").status_code == 400
