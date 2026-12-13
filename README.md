# Teams ライブキャプション保存ツール

Windows 11 の新しい Microsoft Teams(`ms-teams.exe`)のライブキャプションを、UI Automation で直接取得し、ローカルファイル(JSONL / TXT)に保存するツールです。音声認識や OCR は使いません。

> **状態: 開発中(Phase 6 途中)。** 実機での GUI 検証と精度評価は未完了です。

## 重要な注意

- 会議内容の取得・保存は、組織のセキュリティポリシーと参加者への通知要件に従ってください。
- このツールは実行時に外部へ通信しません(クラウド API・テレメトリ・モデルのダウンロードなし)。ただし Teams 自体の通信は対象外です。
- 保存されるのは**字幕の本文**です。保存先は、クラウド同期フォルダ(OneDrive など)の外にしてください。同期フォルダ配下を指定すると、開始を拒否します。
- 開発・動作確認には、機密情報を含まないテスト会議(例: 公開された朗読の再生)を使ってください。

## 必要なもの

- Windows 11
- 新しい Teams(Microsoft Store 版 / `ms-teams.exe`)。旧 Teams は未検証です。
- Python 3.13(開発環境で確認。Tkinter 付きの標準インストール)

## セットアップ

プロジェクトのフォルダで、仮想環境(`.venv`)を作って依存を入れます。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

## 使い方

### 1. Teams 側の準備

1. 会議に参加します(テスト会議)。
2. ライブキャプションをオンにします(会議中の「その他」→「言語と音声」→「ライブキャプションをオンにする」)。
3. **字幕が画面に表示されている状態で**取得を開始してください。字幕が出ていない間は「待機中」になり、字幕が表示されると自動で再開します。

### 2. GUI で使う(exe)

[Releases](https://github.com/Naradice/caption_logger/releases) から `caption-logger.exe` をダウンロードして実行します。Python のインストールは不要です。

- 署名していない exe のため、Windows SmartScreen やセキュリティソフトが警告することがあります。
- 同じ場所の `caption-logger.exe.sha256` と、`Get-FileHash caption-logger.exe -Algorithm SHA256` の結果を比べて、改変されていないことを確認できます。
- 組織の PC で使う場合は、事前にセキュリティポリシーを確認してください。

自分でビルドする場合:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-build.txt
powershell -File scripts\build_exe.ps1
```

### 2'. GUI で使う(ソースから)

```powershell
.\.venv\Scripts\python.exe scripts\run_gui.py
```

| 操作 | 説明 |
|---|---|
| 対象ウィンドウ | 「自動」で通常は問題ありません。複数ある場合は「更新」で、字幕が表示されている Teams ウィンドウを一覧から選べます。 |
| 保存先 | 字幕を保存するフォルダ。既定は `%LOCALAPPDATA%\caption-logger\sessions`。 |
| 取得開始 / 停止 | 停止時、未確定の字幕は `interrupted` として保存されます。 |
| 状態表示 | 取得中 / 待機中(字幕が見つからない) / エラーで停止 / 停止中 |
| プレビュー | 直近の字幕を表示します。 |

- ウィンドウを閉じても、未確定の字幕を保存してから終了します。
- 保存先とウィンドウ位置は `%LOCALAPPDATA%\caption-logger\settings.json` に保存され、次回起動時に復元されます。
- 二重起動はできません。

### 3. コマンドラインで使う(GUI なし)

```powershell
.\.venv\Scripts\python.exe scripts\run_capture.py --dir <保存先> --seconds 180
```

`--seconds` を省略すると、Ctrl+C で停止するまで続けます。

## 保存されるデータ

保存先の下に、セッションごとのフォルダ(`YYYYMMDD-HHMMSS-xxxxxx`)が作られます。

| ファイル | 内容 |
|---|---|
| `captions.jsonl` | 確定した字幕(話者、本文、時刻、状態) |
| `captions.txt` | 同じ内容の閲覧用テキスト |
| `events.jsonl` | 開始・終了と、取得できなかった区間(`capture_gap`) |

- 話者名が取得できない場合は推測せず、`null`(TXT では「話者不明」)になります。
- 時刻は「字幕を取得した時刻」であり、実際の発言開始時刻ではありません。
- `captions.jsonl` のフィールド: `session_id` / `caption_id` / `speaker` / `first_seen_at` / `last_updated_at` / `finalized_at` / `text` / `source` / `status`
- `status` は `finalized`(確定)または `interrupted`(未確定のまま停止した、または取得できない区間があり完全性を保証できない)です。

## 既知の制約

- 字幕パネルが非表示の間、および Teams が字幕要素を破棄した後は取得できません(再表示後に自動で復帰します)。
- 画面から消えた字幕は取得できません。
- 字幕パネルが作り直されると、それ以前の表示履歴は失われます。
- 強制終了した場合、確定済みの字幕は残りますが、未確定の字幕は失われます。
- Teams 内部の画面構造に依存するため、Teams の更新で動かなくなる可能性があります。
- 話者の対応付け率、日本語字幕、長時間動作(4 時間以上)は未検証です。

## テスト

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

テストは合成データだけを使い、Teams がなくても実行できます。

## ディレクトリ構成

| パス | 内容 |
|---|---|
| `src/captionlog/` | 本体(`uia_source` 取得、`processor` 字幕処理、`storage` 保存、`session` 駆動、`controller` 制御、`gui/` 画面) |
| `scripts/` | 起動スクリプト(`run_gui.py`, `run_capture.py`)と、検証用スクリプト(`phase1_*`, `record_snapshots.py`, `replay.py`) |
| `tests/` | 自動テスト |
| `output/` | 検証用の出力(gitignore 済み。字幕本文を含み得るので共有しないこと) |
