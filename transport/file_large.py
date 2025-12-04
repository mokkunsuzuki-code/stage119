# file_large.py
# Large file → chunk encryption helper

from pathlib import Path
from qsp_core.qsp_108_protocol import qsp108_encrypt, QSP108Ciphertext

CHUNK_SIZE = 262144  # 256KB


def encrypt_large_file(qkd_key: bytes, filepath: str):
    """
    大きなファイルを 256KB チャンクに分割して
    QSP108 で暗号化しながら seq を付けて yield する
    """
    path = Path(filepath)
    seq = 0

    with path.open("rb") as f:
        while True:
            block = f.read(CHUNK_SIZE)
            if not block:
                break
            aad = f"FILE:{seq}".encode("utf-8")
            ct = qsp108_encrypt(qkd_key, block, aad)
            yield seq, ct
            seq += 1
