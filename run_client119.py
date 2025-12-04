# run_client119.py

import asyncio

from api.qsp_client_async import QSPClientAsync


async def main():
    client = QSPClientAsync()
    await client.connect(host="127.0.0.1", port=50244)

    # 1. テキスト送信
    await client.send_text("こんにちは！これは Stage119 の TEXT メッセージです。")

    # 2. ファイル送信（同じフォルダの sample_message.txt）
    await client.send_file("sample_message.txt")

    await client.close()


if __name__ == "__main__":
    asyncio.run(main())
