# Stage119 — QSP Handshake の拡張（ACK/SEQ 付きの信頼制御）

Stage119 では、量子安全通信プロトコル **QSP (Quantum Safe Protocol)** に  
以下の改良を加えました。

---

## ✅ 1. 信頼制御（Reliable Message Control）
Stage118 では Handshake（SessionID 付与）が実装されましたが、  
Stage119 ではさらに以下を実現しました。

### ✔ SEQ（シーケンス番号）
各メッセージに **通し番号** を付けて順番を保証。

### ✔ ACK（受信確認）
サーバーがメッセージを受信したら **ACK** を返し、  
クライアントはそれを確認して次のメッセージを送信。

これにより通信が **TCP に近い信頼性** を持ち始めました。

---

## ✅ 2. 非同期（asyncio）版 Handshake の安定化
Stage118 より導入した asyncio ベースの API を以下のように改善：

- 非同期接続（connect）
- 非同期送信（send_text, send_file）
- 非同期受信（receive loop）
- 接続終了時の安定したクローズ処理

---

## 🔧 3. 送信テスト内容（事実ベース）
Stage119では以下の動作を確認済み：

- クライアント → TEXT メッセージ送信（SEQ=1）
- サーバー → ACK 返信
- クライアント → ファイル送信（sample_message.txt）
- サーバー → MAC検証成功
- Handshake → TEXT → FILE の完全動作

---

## 📂 ディレクトリ構成（Stage119）

stage119/
├── api/
│ ├── qsp_client_async.py
│ └── qsp_server_async.py
├── qsp_core/
│ └── qsp_108_protocol.py
├── transport/
│ └── message_frame.py
├── run_client119.py
├── run_server119.py
├── sample_message.txt
├── SPEC_119.md
├── README.md

yaml
コードをコピーする

---

## 🚀 今回の進化ポイント（Stage118 → Stage119）

| 項目 | Stage118 | Stage119 |
|------|----------|-----------|
| Handshake | SessionID 付与 | SEQ/ACK による信頼性向上 |
| メッセージ送信 | 単発の TEXT/FILE | 受信確認つきの安全送信 |
| コア機能 | QKD + AES-256-GCM | プロトコルとしての完成度アップ |
| 将来性 | 実装プロトタイプ | 実運用に近いプロトコル |

Stage119 は **「通信プロトコルとしての第一段階の完成形」** と言えるレベルです。

---

## 📄 License
MIT License © 2025 Motohiro Suzuki