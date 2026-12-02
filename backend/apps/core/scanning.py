import socket
import struct
from pathlib import PurePath

from django.conf import settings
from django.core.files.base import ContentFile
from django.db import models

from apps.core.exceptions import RuleBroken
from apps.core.providers import get_provider
from apps.core.signals import upload_infected

CHUNK_BYTES = 64 * 1024
CLAMAV_TIMEOUT_SECONDS = 30
QUARANTINE_FOLDER = "quarantine"
STILL_SCANNING = "This file is still being checked for viruses. Try again in a minute."


class ScanStatus(models.TextChoices):
    PENDING = "PENDING"
    CLEAN = "CLEAN"
    INFECTED = "INFECTED"


class ScannerUnavailable(Exception):
    pass


class FileScanner:
    def scan(self, file_bytes: bytes) -> str:
        raise NotImplementedError


class DummyFileScanner(FileScanner):
    def scan(self, file_bytes):
        return ScanStatus.CLEAN


class ClamAVScanner(FileScanner):
    def scan(self, file_bytes):
        try:
            with socket.create_connection(
                (settings.CLAMAV_HOST, settings.CLAMAV_PORT), CLAMAV_TIMEOUT_SECONDS
            ) as conn:
                conn.sendall(b"zINSTREAM\0")
                for start in range(0, len(file_bytes), CHUNK_BYTES):
                    chunk = file_bytes[start : start + CHUNK_BYTES]
                    conn.sendall(struct.pack("!L", len(chunk)) + chunk)
                conn.sendall(struct.pack("!L", 0))
                reply = conn.recv(4096).decode(errors="replace").strip("\0 \n")
        except OSError as error:
            raise ScannerUnavailable("ClamAV did not answer.") from error
        if reply.endswith("OK"):
            return ScanStatus.CLEAN
        if reply.endswith("FOUND"):
            return ScanStatus.INFECTED
        raise ScannerUnavailable(f"Unexpected ClamAV reply: {reply[:100]}")


def quarantine(field_file) -> str:
    with field_file.open("rb") as handle:
        content = handle.read()
    storage = field_file.storage
    new_name = storage.save(f"{QUARANTINE_FOLDER}/{PurePath(field_file.name).name}", ContentFile(content))
    storage.delete(field_file.name)
    return new_name


def scan_upload(field_file, owner_profile=None) -> tuple[str, str]:
    with field_file.open("rb") as handle:
        status = get_provider("FILE_SCANNER_CLASS").scan(handle.read())
    if status != ScanStatus.INFECTED:
        return status, field_file.name
    new_name = quarantine(field_file)
    if owner_profile is not None:
        upload_infected.send(sender=ScanStatus, profile=owner_profile, file_name=new_name)
    return status, new_name


def require_clean(scan_status: str) -> None:
    if scan_status != ScanStatus.CLEAN:
        raise RuleBroken(STILL_SCANNING)
