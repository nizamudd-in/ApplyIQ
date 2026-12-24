import base64
import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.config import get_settings


def _derive_key() -> bytes:
    settings = get_settings()
    secret = (settings.outreach_encryption_key or settings.jwt_secret_key).encode("utf-8")
    return hashlib.sha256(secret).digest()


def encrypt_secret(plaintext: str) -> str:
    if not plaintext:
        return ""
    key = _derive_key()
    nonce = os.urandom(12)
    ct = AESGCM(key).encrypt(nonce, plaintext.encode("utf-8"), None)
    payload = base64.urlsafe_b64encode(nonce + ct).decode("ascii")
    return f"v1:{payload}"


def decrypt_secret(token: str) -> str:
    if not token:
        return ""
    if not token.startswith("v1:"):
        raise ValueError("Unsupported encrypted token format.")
    raw = base64.urlsafe_b64decode(token[3:].encode("ascii"))
    if len(raw) < 13:
        raise ValueError("Malformed encrypted token.")
    nonce, ct = raw[:12], raw[12:]
    key = _derive_key()
    return AESGCM(key).decrypt(nonce, ct, None).decode("utf-8")
