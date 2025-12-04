# key_manager.py
# QSP-118 MAC Key Manager

import hashlib
import hmac


def derive_mac_key(qkd_key: bytes) -> bytes:
    """QKD鍵から MAC 用の鍵を導出（SHA256）"""
    return hashlib.sha256(qkd_key + b"MAC-KEY").digest()


def calc_mac(mac_key: bytes, data: bytes) -> bytes:
    """HMAC-SHA256 を計算"""
    return hmac.new(mac_key, data, hashlib.sha256).digest()
