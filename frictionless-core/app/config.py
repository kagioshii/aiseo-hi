import os
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
import base64

class CredentialProtector:
    """Encryption utility handling key derivation and Fernet symmetric encryption."""
    
    def __init__(self, master_key: str = None, salt: bytes = b'tenant_credentials_salt'):
        master_key_str = master_key or os.environ.get("TENANT_MASTER_KEY", "fallback_local_key_do_not_use_in_prod")
        
        kdf = PBKDF2HMAC(
            algorithm=hashes.SHA256(),
            length=32,
            salt=salt,
            iterations=480000,
        )
        key = base64.urlsafe_b64encode(kdf.derive(master_key_str.encode("utf-8")))
        self.fernet = Fernet(key)

    def encrypt_key(self, raw_text: str) -> str:
        if not raw_text:
            raise ValueError("Cannot encrypt an empty string.")
        return self.fernet.encrypt(raw_text.encode("utf-8")).decode("utf-8")

    def decrypt_key(self, encrypted_text: str) -> str:
        if not encrypted_text:
            raise ValueError("Cannot decrypt an empty string.")
        try:
            return self.fernet.decrypt(encrypted_text.encode("utf-8")).decode("utf-8")
        except Exception as e:
            raise ValueError(f"Failed to decrypt the credential. Invalid key or corrupted data: {str(e)}")
