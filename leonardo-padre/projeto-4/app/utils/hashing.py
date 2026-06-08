"""Utilitários de hash SHA-256 para deduplicação."""
import hashlib
from pathlib import Path


def hash_url(url: str) -> str:
    return hashlib.sha256(url.encode()).hexdigest()


def hash_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def hash_file(path: Path) -> str:
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha.update(chunk)
    return sha.hexdigest()
