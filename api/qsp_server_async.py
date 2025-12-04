# api/qsp_server_async.py

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import Optional, Dict, Any

from qsp_core.qsp_108_protocol import qsp108_decrypt, QSP108Ciphertext, MIN_QKD_KEY_LEN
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

# デモ用 QKD キー（クライアントと同じもの）
from api.qsp_client_async import DEMO_QKD_KEY  # 同じキーを共有


class QSPServerAsync:
    """Stage119: ACK付き QSP サーバ."""

    def __init__(self, host: str = "127.0.0.1", port: int = 50244) -> None:
        self.host = host
        self.port = port
        self.server: Optional[asyncio.AbstractServer] = None

    async def start(self) -> None:
        self.server = await asyncio.start_server(
            self._handle_client, self.host, self.port
        )
        addr = ", ".join(str(sock.getsockname()) for sock in self.server.sockets)
        print(f"[Server] Stage119 server running on {addr}")
        async with self.server:
            await self.server.serve_forever()

    # ==== クライアント処理 ==== #

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        peer = writer.get_extra_info("peername")
        print(f"[Server] Client connected: {peer}")

        session_id: Optional[str] = None
        file_ctx: Optional[Dict[str, Any]] = None

        try:
            # 1. Handshake を受信
            frame = await read_frame(reader)
            if frame.msg_type != TYPE_HANDSHAKE:
                print("[Server] First frame is not HANDSHAKE, closing.")
                writer.close()
                await writer.wait_closed()
                return

            hs_obj = json.loads(frame.payload.decode("utf-8"))
            session_id = hs_obj.get("session_id")
            print(f"[Server] Handshake received: {hs_obj}")

            # ACK 返信
            await self._send_ack(writer, frame.seq, info="handshake-ok")

            # 2. 以降のフレームを処理
            while True:
                try:
                    frame = await read_frame(reader)
                except asyncio.IncompleteReadError:
                    print(f"[Server] Client {peer} disconnected.")
                    break

                if frame.msg_type == TYPE_TEXT:
                    await self._handle_text_frame(frame, session_id, writer)
                elif frame.msg_type == TYPE_FILE_HEADER:
                    file_ctx = await self._handle_file_header(frame, session_id, writer)
                elif frame.msg_type == TYPE_FILE_CHUNK:
                    await self._handle_file_chunk(
                        frame, session_id, writer, file_ctx
                    )
                else:
                    print(f"[Server] Unknown msg_type={frame.msg_type}, seq={frame.seq}")
                    await self._send_ack(writer, frame.seq, info="ignored")

        finally:
            writer.close()
            await writer.wait_closed()
            print(f"[Server] Connection closed: {peer}")

    # ==== ACK 送信 ==== #

    async def _send_ack(self, writer: asyncio.StreamWriter, seq: int, info: str = ""):
        ack_obj = {"ack_seq": seq, "info": info}
        payload = json.dumps(ack_obj).encode("utf-8")
        frame = QSPFrame(
            version=1,
            msg_type=TYPE_ACK,
            flags=0,
            seq=seq,  # ACK側のseqは同じ値をそのまま入れておく
            payload=payload,
        )
        await write_frame(writer, frame)

    # ==== 個別フレーム処理 ==== #

    async def _handle_text_frame(
        self,
        frame: QSPFrame,
        session_id: Optional[str],
        writer: asyncio.StreamWriter,
    ) -> None:
        cipher_obj = QSP108Ciphertext.from_json_obj(json.loads(frame.payload.decode()))
        plaintext = qsp108_decrypt(DEMO_QKD_KEY, cipher_obj)
        text = plaintext.decode("utf-8")

        print(f"[Server][{session_id}] TEXT: {text}")
        await self._send_ack(writer, frame.seq, info="text-ok")

    async def _handle_file_header(
        self,
        frame: QSPFrame,
        session_id: Optional[str],
        writer: asyncio.StreamWriter,
    ) -> Dict[str, Any]:
        header = json.loads(frame.payload.decode("utf-8"))
        filename = header["filename"]
        filesize = header["filesize"]
        chunk_size = header["chunk_size"]

        out_dir = Path("received_stage119")
        out_dir.mkdir(exist_ok=True)
        out_path = out_dir / filename

        # 既存ファイルがあれば削除
        if out_path.exists():
            out_path.unlink()

        print(
            f"[Server][{session_id}] FILE header: filename={filename}, "
            f"filesize={filesize}, chunk_size={chunk_size}"
        )

        await self._send_ack(writer, frame.seq, info="file-header-ok")

        return {
            "path": out_path,
            "filesize": filesize,
            "received": 0,
        }

    async def _handle_file_chunk(
        self,
        frame: QSPFrame,
        session_id: Optional[str],
        writer: asyncio.StreamWriter,
        file_ctx: Optional[Dict[str, Any]],
    ) -> None:
        if file_ctx is None:
            print("[Server] Received FILE_CHUNK but no file_ctx. Ignoring.")
            await self._send_ack(writer, frame.seq, info="no-file-ctx")
            return

        cipher_obj = QSP108Ciphertext.from_json_obj(json.loads(frame.payload.decode()))
        chunk = qsp108_decrypt(DEMO_QKD_KEY, cipher_obj)

        out_path: Path = file_ctx["path"]
        with out_path.open("ab") as f:
            f.write(chunk)

        file_ctx["received"] += len(chunk)

        print(
            f"[Server][{session_id}] FILE chunk received: "
            f"{len(chunk)} bytes (total={file_ctx['received']}/{file_ctx['filesize']})"
        )

        await self._send_ack(writer, frame.seq, info="file-chunk-ok")

        if file_ctx["received"] >= file_ctx["filesize"]:
            print(f"[Server][{session_id}] FILE receive completed: {out_path}")
