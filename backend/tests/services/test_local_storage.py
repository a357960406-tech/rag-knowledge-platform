from __future__ import annotations

import io

import pytest

from app.storage.local import InvalidObjectKey, LocalObjectStorage


def test_local_storage_round_trip(tmp_path) -> None:
    storage = LocalObjectStorage(tmp_path)
    stored = storage.put("documents/abc/source.txt", io.BytesIO(b"hello knowledge"))

    assert stored.size_bytes == 15
    assert stored.sha256 == "d3a539b57b3fd80ae49c098386559e97238da89cd3b837c2c5a41218307332f6"
    assert storage.exists(stored.key)
    with storage.open(stored.key) as handle:
        assert handle.read() == b"hello knowledge"

    storage.delete(stored.key)
    assert not storage.exists(stored.key)


@pytest.mark.parametrize("key", ["../secret", "/absolute", "a/../../secret"])
def test_local_storage_rejects_traversal(tmp_path, key: str) -> None:
    storage = LocalObjectStorage(tmp_path)
    with pytest.raises(InvalidObjectKey):
        storage.put(key, io.BytesIO(b"no"))
