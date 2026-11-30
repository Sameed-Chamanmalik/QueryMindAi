"""
QueryMind AI - Symmetric Encryption for External DB Credentials
"""
import base64
import os

def _get_key() -> bytes:
    key = os.environ.get("DB_ENCRYPT_KEY", "querymind-super-secure-key-32bytes!")
    return key[:32].encode("utf-8").ljust(32, b"0")

def encrypt_connection_string(plain: str) -> str:
    """XOR-based symmetric encryption suitable for local/demo credential storage."""
    key = _get_key()
    encoded = plain.encode("utf-8")
    encrypted = bytes(b ^ key[i % 32] for i, b in enumerate(encoded))
    return base64.urlsafe_b64encode(encrypted).decode("utf-8")

def decrypt_connection_string(encrypted: str) -> str:
    """Decrypt an encrypted connection string."""
    key = _get_key()
    decoded = base64.urlsafe_b64decode(encrypted.encode("utf-8"))
    decrypted = bytes(b ^ key[i % 32] for i, b in enumerate(decoded))
    return decrypted.decode("utf-8")
