# api/qsp_client_async.py

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path
from typing import Optional

from qsp_core.qsp_108_protocol import qsp108_encrypt, QSP108Ciphertext
from transport.message_frame import (
    QSPFrame,
    TYPE_HANDSHAKE,
    TYPE_TEXT,
    TYPE_FILE_HEADER,
    TYPE_FILE_CHUNK,
    TYPE_ACK,
    write_frame,
    read_frame,
)

# デモ用 QKD キー（32 byte あればOK）
DEMO_QKD_KEY = b"QSP-108-DEMO-KEY-0123456789AB"  # 28byte なので後ろに埋める
if len(DEMO_QKD_KEY) < 32:
    DEMO_QKD_KEY = DEMO_QKD_KEY.ljust(32, b"_")

CHUNK_SIZE = 256 * 1024  # 256KB
ACK_TIMEOUT = 3.0        # 秒
MAX_RETRY = 3            # 再送回数上限


class QSPClientAsync:
    """Stage119: ACK付き QSP クライアント."""

    def __init__(self) -> None:
        self.reader: Optional[asyncio.StreamReader] = None
        self.writer: Optional[asyncio.StreamWriter] = None
        self.session_id: Optional[str] = None
        self._seq = 1

    # ==== 内部ユーティリティ ==== #

    def _next_seq(self) -> int:
        s = self._seq
        self._seq += 1
        return s

    async def _send_with_ack(self, frame: QSPFrame) -> None:
        """1フレーム送信し、対応する ACK を待つ（簡易再送付き）."""
        for attempt in range(1, MAX_RETRY + 1):
            await write_frame(self.writer, frame)
            try:
                ack = await asyncio.wait_for(read_frame(self.reader), timeout=ACK_TIMEOUT)
            except asyncio.TimeoutError:
                print(f"[Client] ACK timeout, retry {attempt}/{MAX_RETRY} (seq={frame.seq})")
                continue

            if ack.msg_type != TYPE_ACK:
                print(f"[Client] Unexpected frame instead of ACK: type={ack.msg_type}")
                continue

            try:
                data = json.loads(ack.payload.decode("utf-8"))
            except json.JSONDecodeError:
                print("[Client] Invalid ACK payload (JSON error)")
                continue

            if data.get("ack_seq") == frame.seq:
                # ACK 成功
                return

            print(f"[Client] ACK seq mismatch: expected {frame.seq}, got {data.get('ack_seq')}")

        raise RuntimeError(f"[Client] Failed to get ACK for seq={frame.seq}")

    # ==== 接続・ハンドシェイク ==== #

    async def connect(self, host: str = "127.0.0.1", port: int = 50244) -> None:
        self.reader, self.writer = await asyncio.open_connection(host, port)
        self.session_id = os.urandom(8).hex()

        print(f"[Client] Connected to {host}:{port}, session_id={self.session_id}")

        # ハンドシェイクフレーム
        hs_obj = {
            "role": "client",
            "stage": 119,
            "session_id": self.session_id,
            "info": "QSP Stage119 demo client",
        }
        payload = json.dumps(hs_obj).encode("utf-8")

        frame = QSPFrame(
            version=1,
            msg_type=TYPE_HANDSHAKE,
            flags=0,
            seq=self._next_seq(),
            payload=payload,
        )
        await self._send_with_ack(frame)
        print("[Client] Handshake sent & ACK received.")

    async def close(self) -> None:
        if self.writer is not None:
            self.writer.close()
            await self.writer.wait_closed()
            print("[Client] Connection closed.")

    # ==== TEXT 送信 ==== #

    async def send_text(self, text: str) -> None:
        aad = b"QSP-TEXT"
        cipher = qsp108_encrypt(DEMO_QKD_KEY, text.encode("utf-8"), aad)
        payload = json.dumps(cipher.to_json_obj()).encode("utf-8")

        frame = QSPFrame(
            version=1,
            msg_type=TYPE_TEXT,
            flags=0,
            seq=self._next_seq(),
            payload=payload,
        )
        await self._send_with_ack(frame)
        print("[Client] TEXT sent & ACK confirmed.")

    # ==== ファイル送信 ==== #

    async def send_file(self, file_path: str) -> None:
        path = Path(file_path)
        data = path.read_bytes()
        filesize = len(data)

        # 1. ヘッダ（ファイル情報）を送信
        header_obj = {
            "filename": path.name,
            "filesize": filesize,
            "chunk_size": CHUNK_SIZE,
        }
        header_payload = json.dumps(header_obj).encode("utf-8")

        header_frame = QSPFrame(
            version=1,
            msg_type=TYPE_FILE_HEADER,
            flags=0,
            seq=self._next_seq(),
            payload=header_payload,
        )
        await self._send_with_ack(header_frame)
        print(f"[Client] FILE header sent for {path.name} ({filesize} bytes)")

        # 2. チャンクに分けて暗号化送信
        aad = b"QSP-FILE-CHUNK"
        offset = 0
        chunk_index = 0

        while offset < filesize:
            chunk = data[offset : offset + CHUNK_SIZE]
            offset += len(chunk)
            chunk_index += 1

            cipher = qsp108_encrypt(DEMO_QKD_KEY, chunk, aad)
            payload = json.dumps(cipher.to_json_obj()).encode("utf-8")

            frame = QSPFrame(
                version=1,
                msg_type=TYPE_FILE_CHUNK,
                flags=0,
                seq=self._next_seq(),
                payload=payload,
            )
            await self._send_with_ack(frame)
            print(f"[Client] Sent FILE chunk {chunk_index}, size={len(chunk)}")

        print("[Client] FILE transfer completed.")
