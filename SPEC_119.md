# SPEC_119 — QSP Reliable Delivery (ACK & Retransmission)
### Stage119 — ACK / NACK / Retransmission Control  
© 2025 Motohiro Suzuki

---

## 1. Overview（概要）

Stage119 では、Stage118 で実装した

- Handshake（ClientHello / ServerHelloAck）
- SessionID
- Versioned Frame
- AES-256-GCM + HMAC
- 大容量チャンク転送

の上に、**信頼性レイヤ（Reliable Delivery Layer）** を追加する。

具体的には：

- **ACKフレーム**：正常受信の通知
- **NACKフレーム**：欠落またはエラーの通知
- **再送制御**：ACKが返ってこないチャンクを自動再送

を実装し、**ネットワークが不安定でもデータ欠落を防ぐ** 仕組みを作る。

---

## 2. Goals（目的）

1. **CHUNK の送受信を「必ず届いた」と確認できるようにする。**
2. **ACK が来ないチャンクをタイムアウト付きで再送する。**
3. **MAC 検証が失敗した時に NACK を返す。**

これにより、QSP は「安全＋信頼性」を兼ね備えたプロトコルに進化する。

---

## 3. Frame Types（フレーム種別の追加）

Stage118 でのフレーム種別に加え、Stage119 では以下を追加する：

| type      | 説明 |
|-----------|------|
| `ACK`     | ある CHUNK を正常に受信したことを通知 |
| `NACK`    | ある CHUNK に問題があったことを通知（再送要求） |

既存の種別はそのまま利用する：

- `HELLO`
- `HELLO_ACK`
- `MSG`
- `CHUNK`
- `MAC`
- `ERROR`（必要に応じて将来使用）

---

## 4. Header Format（ヘッダ形式）

Stage118 と同様、ヘッダは JSON で表現し、以下を必須とする：

| フィールド名        | 型             | 説明 |
|---------------------|----------------|------|
| `protocol_version`  | string         | `"QSP-119-v1"` 固定 |
| `type`              | string         | `"HELLO"`, `"ACK"`, `"CHUNK"` など |
| `session_id`        | string or null | Handshake で決まるセッションID |
| `seq`               | integer        | メッセージのシーケンス番号 |
| `filename`          | string or null | ファイル転送に使用 |
| `payload_len`       | integer        | ペイロードの長さ |

Stage119 では追加のフィールドとして **ACK対象を明示する** ため、以下を導入する：

| フィールド名        | 型      | 説明 |
|---------------------|---------|------|
| `ack_for_seq`       | integer | ACK / NACK がどの `seq` （CHUNK）に対応するか |
| `ack_status`        | string  | `"OK"` または `"ERROR"`（NACKの場合など） |

`ACK` / `NACK` フレームでは：

- `filename` は対象ファイル名（省略可）
- `payload_len` は通常 0（空ペイロード）

---

## 5. Reliable Delivery Model（信頼性モデル）

### 5.1 クライアント側のモデル

クライアントは CHUNK を送信する際に：

1. 送信済みCHUNKを `pending` テーブルに保存：

```python
pending_chunks = {
  seq: {
    "frame_bytes": <送信したフレーム>,
    "last_sent_at": <timestamp>,
    "retries": <int>
  },
  ...
}
サーバから ACK(type="ACK", ack_for_seq=seq) を受信したら
該当 seq を pending_chunks から削除。

一定時間（例：3秒）ACKが来ない場合：

retries < MAX_RETRY なら再送

retries >= MAX_RETRY ならエラーとして送信停止（ログ出力）

NACK を受信した場合も同様に再送を実施。

5.2 サーバ側のモデル
サーバは CHUNK 受信後：

暗号復号に成功し、ファイルへの書き込みが成功したら：

対象 seq に対する ACK フレームをクライアントに送信。

復号に失敗、MAC エラー、ファイル書き込みエラーなどが発生したら：

対象 seq に対する NACK（ack_status="ERROR"）を返す。

6. ACK Frame Specification（ACK フレーム仕様）
6.1 ヘッダ例
json
コードをコピーする
{
  "protocol_version": "QSP-119-v1",
  "type": "ACK",
  "session_id": "sess-123456",
  "seq": 0,
  "filename": "sample_message.txt",
  "ack_for_seq": 5,
  "ack_status": "OK",
  "payload_len": 0
}
6.2 ペイロード
Stage119 では ACK / NACK のペイロードは空（0バイト）でよい。

7. Retransmission Policy（再送ポリシ）
7.1 クライアント側（送信側）
ACK_TIMEOUT_SEC：ACK を待つ最大時間（例：3秒）

MAX_RETRY：再送の最大回数（例：3回）

動作概要：

CHUNK を送信 → pending_chunks[seq] に登録

別タスクで定期的に pending_chunks をチェック

now - last_sent_at > ACK_TIMEOUT_SEC かつ retries < MAX_RETRY の場合

同じフレームを再送し、retries += 1

retries >= MAX_RETRY の場合

ログに「Permanent failure」として記録し、以降の送信を停止

7.2 サーバ側（受信側）
サーバは ACK / NACK のタイムアウト管理はしない。
受信した CHUNK に対して即座に ACK or NACK を返すのみとする。

8. Interaction Flow（やり取りの流れ）
8.1 正常系（1ファイル送信）
Handshake（HELLO / HELLO_ACK）

クライアント：CHUNK seq=0 送信

サーバ：CHUNK seq=0 復号 → ファイル書き込み → ACK(ack_for_seq=0)

クライアント：pending から seq=0 を削除

全チャンク送信後、MAC フレーム送信

サーバ：MAC 検証 → OK → ログに成功を記録

8.2 再送系
クライアント：CHUNK seq=3 を送信

ネットワーク不調でサーバに届かない

ACK_TIMEOUT_SEC 経過 → 再送判定

クライアント：再送 CHUNK seq=3

サーバ：復号 → 書き込み → ACK(ack_for_seq=3)

9. Limitations（制限事項）
Stage119 では簡略化のため：

パイプライン送信（複数CHUNKを連続送信しつつACK待ち）は未実装

帯域制御、輻輳制御は未対応

再送の上限を超えた場合は「ログのみ」で終了（上位レイヤーのリカバリは今後）

10. Future Work（今後の拡張）
Stage120：鍵ローテーション（一定バイト数ごとに新鍵へ更新）

Stage121：マルチストリーム（stream_id の導入）

Stage122：サーバ側スレッドモデル（暗号・I/O の並列化）

Stage123：QKD 実鍵との統合（鍵プール & 消費ロジック）

Stage124：ベンチマーク（MB/s, RTT, CPUなど）

Stage125：ERROR コード定義・プロトコル安定化

11. License
MIT License © 2025 Motohiro Suzuki