from __future__ import annotations

import base64
import os
from dataclasses import dataclass

from nacl.exceptions import CryptoError
from nacl.secret import SecretBox


@dataclass(frozen=True)
class EncryptedSecret:
    ciphertext: str
    nonce: str


def generate_key_b64() -> str:
    return base64.b64encode(os.urandom(SecretBox.KEY_SIZE)).decode("ascii")


def _decode_key(key_b64: str) -> bytes:
    key = base64.b64decode(key_b64, validate=True)
    if len(key) != SecretBox.KEY_SIZE:
        raise ValueError("ENCRYPTION_KEY must decode to 32 bytes")
    return key


def secretbox_from_env(env_var: str = "ENCRYPTION_KEY") -> SecretBox:
    key_b64 = os.getenv(env_var)
    if not key_b64:
        raise RuntimeError(f"{env_var} is required")
    return SecretBox(_decode_key(key_b64))


def encrypt_secret(plaintext: str, key_b64: str | None = None) -> EncryptedSecret:
    box = SecretBox(_decode_key(key_b64)) if key_b64 else secretbox_from_env()
    nonce = os.urandom(SecretBox.NONCE_SIZE)
    encrypted = box.encrypt(plaintext.encode("utf-8"), nonce)
    return EncryptedSecret(
        ciphertext=base64.b64encode(encrypted.ciphertext).decode("ascii"),
        nonce=base64.b64encode(nonce).decode("ascii"),
    )


def decrypt_secret(ciphertext: str, nonce: str, key_b64: str | None = None) -> str:
    box = SecretBox(_decode_key(key_b64)) if key_b64 else secretbox_from_env()
    ciphertext_bytes = base64.b64decode(ciphertext, validate=True)
    nonce_bytes = base64.b64decode(nonce, validate=True)
    if len(nonce_bytes) != SecretBox.NONCE_SIZE:
        raise ValueError("nonce must decode to 24 bytes")
    try:
        plaintext = box.decrypt(ciphertext_bytes, nonce_bytes)
    except CryptoError as exc:
        raise ValueError("failed to decrypt secret") from exc
    return plaintext.decode("utf-8")
