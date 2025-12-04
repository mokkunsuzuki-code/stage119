# qsp_core/qsp_108_protocol.py

from __future__ import annotations

import os
import base64
from dataclasses import dataclass
from typing import Any, Dict

from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

# QKDキーとして最低 32 byte を要求
MIN_QKD_KEY_LEN = 32
HKDF_SALT = b"QSP-108-HKDF-SALT"
HKDF_INFO = b"QSP-108-AES256-GCM"
AES_KEY_LEN = 32  # 256bit
NONCE_LEN = 12    # AESGCM 標準


@dataclass
class QSP108Ciphertext:
    """QSP-108 形式の暗号データコンテナ."""
    nonce: bytes
    ciphertext: bytes
    tag: bytes
    associated_data: bytes

    def to_json_obj(self) -> Dict[str, str]:
        """JSON化しやすい dict に変換（Base64文字列）"""
        return {
            "nonce": base64.b64encode(self.nonce).decode("ascii"),
            "ciphertext": base64.b64encode(self.ciphertext).decode("ascii"),
            "tag": base64.b64encode(self.tag).decode("ascii"),
            "aad": base64.b64encode(self.associated_data).decode("ascii"),
        }

    @classmethod
    def from_json_obj(cls, obj: Dict[str, Any]) -> "QSP108Ciphertext":
        return cls(
            nonce=base64.b64decode(obj["nonce"]),
            ciphertext=base64.b64decode(obj["ciphertext"]),
            tag=base64.b64decode(obj["tag"]),
            associated_data=base64.b64decode(obj["aad"]),
        )


def _derive_key(qkd_key: bytes) -> bytes:
    """QKDキーから AES-256 鍵を HKDF-SHA256 で導出."""
    if not isinstance(qkd_key, (bytes, bytearray)):
        raise TypeError("qkd_key must be bytes")

    if len(qkd_key) < MIN_QKD_KEY_LEN:
        raise ValueError(f"QKD key too short, need >= {MIN_QKD_KEY_LEN} bytes")

    hkdf = HKDF(
        algorithm=hashes.SHA256(),
        length=AES_KEY_LEN,
        salt=HKDF_SALT,
        info=HKDF_INFO,
    )
    return hkdf.derive(qkd_key)


def qsp108_encrypt(qkd_key: bytes, plaintext: bytes, aad: bytes) -> QSP108Ciphertext:
    """QSP-108 ルールで AES-256-GCM 暗号化."""
    if not isinstance(plaintext, (bytes, bytearray)):
        raise TypeError("plaintext must be bytes")
    if not isinstance(aad, (bytes, bytearray)):
        raise TypeError("aad must be bytes")

    base_key = _derive_key(qkd_key)
    aesgcm = AESGCM(base_key)

    nonce = os.urandom(NONCE_LEN)
    ct_with_tag = aesgcm.encrypt(nonce, plaintext, aad)

    # 最後の 16 byte が GCM タグ
    ciphertext = ct_with_tag[:-16]
    tag = ct_with_tag[-16:]

    return QSP108Ciphertext(
        nonce=nonce,
        ciphertext=ciphertext,
        tag=tag,
        associated_data=aad,
    )


def qsp108_decrypt(qkd_key: bytes, cipher_obj: QSP108Ciphertext) -> bytes:
    """QSP-108 形式データを復号."""
    base_key = _derive_key(qkd_key)
    aesgcm = AESGCM(base_key)

    ct_with_tag = cipher_obj.ciphertext + cipher_obj.tag
    plaintext = aesgcm.decrypt(
        cipher_obj.nonce,
        ct_with_tag,
        cipher_obj.associated_data,
    )
    return plaintext
