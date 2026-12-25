import base64
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM


class SecretCipher:
    """Small AES-GCM envelope used for provider credentials at rest."""

    def __init__(self, secret_key: str) -> None:
        self._key = hashlib.sha256(secret_key.encode("utf-8")).digest()

    def encrypt(self, value: str) -> str:
        nonce = os.urandom(12)
        encrypted = AESGCM(self._key).encrypt(nonce, value.encode("utf-8"), None)
        return base64.urlsafe_b64encode(nonce + encrypted).decode("ascii")

    def decrypt(self, value: str) -> str:
        raw = base64.urlsafe_b64decode(value.encode("ascii"))
        return AESGCM(self._key).decrypt(raw[:12], raw[12:], None).decode("utf-8")

