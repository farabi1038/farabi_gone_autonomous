"""Encrypted state storage using AES-256-GCM."""

import base64
import hashlib
import json
import logging
import os
import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# Salt for key derivation
SALT_SIZE = 16
NONCE_SIZE = 12
TAG_SIZE = 16


def derive_key(password: str, salt: bytes) -> bytes:
    """Derive a 256-bit key from password using PBKDF2."""
    import hashlib
    return hashlib.pbkdf2_hmac(
        'sha256',
        password.encode(),
        salt,
        iterations=100000,
        dklen=32,
    )


def encrypt_data(data: bytes, password: str) -> bytes:
    """Encrypt data using AES-256-GCM."""
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        
        salt = secrets.token_bytes(SALT_SIZE)
        key = derive_key(password, salt)
        nonce = secrets.token_bytes(NONCE_SIZE)
        
        aesgcm = AESGCM(key)
        ciphertext = aesgcm.encrypt(nonce, data, None)
        
        # Format: salt + nonce + ciphertext (includes tag)
        return salt + nonce + ciphertext
        
    except ImportError:
        logger.warning("cryptography not installed, using base64 encoding only")
        return base64.b64encode(data)


def decrypt_data(encrypted: bytes, password: str) -> bytes:
    """Decrypt data using AES-256-GCM."""
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        
        salt = encrypted[:SALT_SIZE]
        nonce = encrypted[SALT_SIZE:SALT_SIZE + NONCE_SIZE]
        ciphertext = encrypted[SALT_SIZE + NONCE_SIZE:]
        
        key = derive_key(password, salt)
        aesgcm = AESGCM(key)
        
        return aesgcm.decrypt(nonce, ciphertext, None)
        
    except ImportError:
        logger.warning("cryptography not installed, using base64 decoding only")
        return base64.b64decode(encrypted)


@dataclass
class EncryptedStorage:
    """Encrypted key-value storage."""
    
    def __init__(self, storage_path: Path, password: str = None):
        self.storage_path = storage_path
        self.storage_path.parent.mkdir(parents=True, exist_ok=True)
        self._password = password or os.environ.get("FARABI_ENCRYPTION_PASSWORD", "")
        self._data: dict[str, Any] = {}
        self._load()
    
    def _load(self) -> None:
        """Load and decrypt storage."""
        if not self.storage_path.exists():
            return
        
        try:
            encrypted = self.storage_path.read_bytes()
            if self._password:
                decrypted = decrypt_data(encrypted, self._password)
                self._data = json.loads(decrypted.decode())
            else:
                # No password, try to read as plain JSON
                self._data = json.loads(encrypted.decode())
        except Exception as e:
            logger.error(f"Failed to load encrypted storage: {e}")
            self._data = {}
    
    def _save(self) -> None:
        """Encrypt and save storage."""
        try:
            data_bytes = json.dumps(self._data).encode()
            if self._password:
                encrypted = encrypt_data(data_bytes, self._password)
                self.storage_path.write_bytes(encrypted)
            else:
                self.storage_path.write_bytes(data_bytes)
        except Exception as e:
            logger.error(f"Failed to save encrypted storage: {e}")
    
    def get(self, key: str, default: Any = None) -> Any:
        """Get a value."""
        return self._data.get(key, default)
    
    def set(self, key: str, value: Any) -> None:
        """Set a value."""
        self._data[key] = value
        self._save()
    
    def delete(self, key: str) -> bool:
        """Delete a value."""
        if key in self._data:
            del self._data[key]
            self._save()
            return True
        return False
    
    def keys(self) -> list[str]:
        """List all keys."""
        return list(self._data.keys())
    
    def clear(self) -> None:
        """Clear all data."""
        self._data = {}
        self._save()
    
    def is_encrypted(self) -> bool:
        """Check if storage is encrypted."""
        return bool(self._password)
    
    def change_password(self, new_password: str) -> bool:
        """Change the encryption password."""
        try:
            self._password = new_password
            self._save()
            return True
        except Exception as e:
            logger.error(f"Failed to change password: {e}")
            return False


def encrypt_user_id(user_id: str, password: str) -> str:
    """Encrypt a user ID for privacy-preserving tracking."""
    if not password:
        return hashlib.sha256(user_id.encode()).hexdigest()[:16]
    
    data = user_id.encode()
    encrypted = encrypt_data(data, password)
    return base64.urlsafe_b64encode(encrypted).decode()[:32]


def verify_encryption_setup() -> dict:
    """Verify encryption is properly configured."""
    password = os.environ.get("FARABI_ENCRYPTION_PASSWORD", "")
    
    result = {
        "password_set": bool(password),
        "cryptography_available": False,
        "encryption_working": False,
    }
    
    try:
        from cryptography.hazmat.primitives.ciphers.aead import AESGCM
        result["cryptography_available"] = True
        
        # Test encryption
        test_data = b"test_encryption_data"
        if password:
            encrypted = encrypt_data(test_data, password)
            decrypted = decrypt_data(encrypted, password)
            result["encryption_working"] = decrypted == test_data
        else:
            result["encryption_working"] = False
            
    except ImportError:
        pass
    
    return result
