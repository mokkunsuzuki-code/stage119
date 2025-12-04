# transport/message_frame.py

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import ClassVar

MAGIC = b"QSP1"
PROTOCOL_VERSION = 1

# ヘッダフォーマット:
# 4s: "QSP1"
# B : version
# B : msg_type
# H : flags
# I : seq
# I : payload_len
HEADER_FMT = "!4sBBHII"
HEADER_SIZE = struct.calcsize(HEADER_FMT)

# メッセージ種別
TYPE_HANDSHAKE = 1
TYPE_TEXT = 2
TYPE_FILE_HEADER = 3
TYPE_FILE_CHUNK = 4
TYPE_ACK = 5


@dataclass
class QSPFrame:
    version: int
    msg_type: int
    flags: int
    seq: int
    payload: bytes

    HEADER_FMT: ClassVar[str] = HEADER_FMT
    HEADER_SIZE: ClassVar[int] = HEADER_SIZE

    def to_bytes(self) -> bytes:
        header = struct.pack(
            HEADER_FMT,
            MAGIC,
            self.version,
            self.msg_type,
            self.flags,
            self.seq,
            len(self.payload),
        )
        return header + self.payload

    @classmethod
    def from_bytes(cls, data: bytes) -> "QSPFrame":
        if len(data) < HEADER_SIZE:
            raise ValueError("data too short for QSPFrame header")
        magic, ver, msg_type, flags, seq, length = struct.unpack(
            HEADER_FMT, data[:HEADER_SIZE]
        )
        if magic != MAGIC:
            raise ValueError("Invalid magic in QSPFrame")

        payload = data[HEADER_SIZE:]
        if len(payload) != length:
            raise ValueError("Payload length mismatch")

        return cls(
            version=ver,
            msg_type=msg_type,
            flags=flags,
            seq=seq,
            payload=payload,
        )


# ==== asyncio 用 ヘルパ ==== #

async def write_frame(writer, frame: QSPFrame) -> None:
    """QSPFrame をソケットに送信."""
    writer.write(frame.to_bytes())
    await writer.drain()


async def read_frame(reader) -> QSPFrame:
    """ソケットから1フレーム読み出し."""
    header = await reader.readexactly(HEADER_SIZE)
    magic, ver, msg_type, flags, seq, length = struct.unpack(HEADER_FMT, header)

    if magic != MAGIC:
        raise ValueError("Invalid magic in QSPFrame")

    payload = await reader.readexactly(length)
    return QSPFrame(
        version=ver,
        msg_type=msg_type,
        flags=flags,
        seq=seq,
        payload=payload,
    )
