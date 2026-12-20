"""Wczytywanie wysyłanych plików z twardym limitem rozmiaru."""

from fastapi import HTTPException, UploadFile

CHUNK = 64 * 1024


def read_limited(upload: UploadFile, max_bytes: int, message: str, status: int = 400) -> bytes:
    """Czyta plik kawałkami i przerywa, gdy przekroczy limit.

    `upload.size` bywa puste albo nieprawdziwe, więc rozmiar liczymy z faktycznie odczytanych bajtów.
    """
    data = bytearray()
    while chunk := upload.file.read(CHUNK):
        data += chunk
        if len(data) > max_bytes:
            raise HTTPException(status, message)
    return bytes(data)
