"""SHA-256 hashing utilities for deduplication."""
import hashlib
from pathlib import Path


def hash_url(url: str) -> str:
    """Return the SHA-256 hex digest of a URL string."""
    return hashlib.sha256(url.encode()).hexdigest()


def hash_file(path: Path) -> str:
    """Return the SHA-256 hex digest of a file's contents."""
    sha = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            sha.update(chunk)
    return sha.hexdigest()
