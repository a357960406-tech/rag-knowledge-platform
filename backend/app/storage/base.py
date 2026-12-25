from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO


@dataclass(slots=True, frozen=True)
class StoredObject:
    key: str
    size_bytes: int
    sha256: str


class ObjectStorage(ABC):
    """Storage boundary used by the ingestion pipeline.

    Business models persist only ``key``. Implementations decide how that key
    maps to a local volume or a future S3/OSS object.
    """

    @abstractmethod
    def put(self, key: str, source: BinaryIO) -> StoredObject:
        raise NotImplementedError

    @abstractmethod
    def open(self, key: str) -> BinaryIO:
        raise NotImplementedError

    @abstractmethod
    def delete(self, key: str) -> None:
        raise NotImplementedError

    @abstractmethod
    def exists(self, key: str) -> bool:
        raise NotImplementedError

    def local_path(self, key: str) -> Path | None:
        """Return a local path when supported by the implementation."""

        return None
