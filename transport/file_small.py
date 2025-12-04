# file_small.py
# small file encrypt/send

from qsp_core.qsp_108_protocol import qsp108_encrypt

def encrypt_small_file(qkd_key: bytes, data: bytes, header: dict, seq: int):
    aad = f"{seq}:{header}".encode()
    return qsp108_encrypt(qkd_key, data, aad)
