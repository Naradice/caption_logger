"""Storage: 確定字幕をセッション単位でローカルに逐次保存する(JSONL + TXT)。

- 1 レコードごとに追記 + flush + fsync(強制終了後も永続化済みデータを保持)。
- JSONL と TXT は同一レコードから同時に書く(内容が一致する)。
- タイムスタンプは「字幕が取得された時刻」であり、実際の発言開始時刻ではない。
- クラウド同期フォルダ配下への保存は拒否する。
"""
from __future__ import annotations

import json
import os
import time
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .processor import CaptionRecord, Gap

CLOUD_MARKERS = ("onedrive", "dropbox", "google drive", "googledrive", "icloud", "icloud drive", "box sync")
CLOUD_ENV_VARS = ("OneDrive", "OneDriveCommercial", "OneDriveConsumer")


class CloudSyncedPathError(ValueError):
    pass


def is_cloud_synced(path: Path) -> bool:
    """パスがクラウド同期フォルダ配下らしいか(名前と環境変数による保守的な判定)。"""
    p = path.resolve()
    for var in CLOUD_ENV_VARS:
        root = os.environ.get(var)
        if root:
            try:
                p.relative_to(Path(root).resolve())
                return True
            except ValueError:
                pass
    return any(part.lower().split(" - ")[0] in CLOUD_MARKERS for part in p.parts)


def default_base_dir() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "caption-logger" / "sessions"


class SessionStorage:
    def __init__(self, base_dir: Path, source: str = "uia", session_id: str | None = None) -> None:
        base_dir = Path(base_dir)
        if is_cloud_synced(base_dir):
            raise CloudSyncedPathError("保存先がクラウド同期フォルダ配下です。同期対象外のローカルフォルダを指定してください。")
        self.source = source
        self._wall0 = datetime.now(timezone.utc).astimezone()
        self._mono0 = time.monotonic()
        self.session_id = session_id or f"{self._wall0:%Y%m%d-%H%M%S}-{uuid.uuid4().hex[:6]}"
        self.dir = base_dir / self.session_id
        self.dir.mkdir(parents=True, exist_ok=False)  # セッション単位で分離
        self._jsonl = open(self.dir / "captions.jsonl", "a", encoding="utf-8", newline="\n")
        self._txt = open(self.dir / "captions.txt", "a", encoding="utf-8", newline="\n")
        self._events = open(self.dir / "events.jsonl", "a", encoding="utf-8", newline="\n")
        self._event("session_start")

    # ---- 時刻 ----
    def _wall(self, mono: float) -> str:
        return (self._wall0 + timedelta(seconds=mono - self._mono0)).isoformat(timespec="milliseconds")

    # ---- 書き込み ----
    @staticmethod
    def _write(f, line: str) -> None:
        f.write(line + "\n")
        f.flush()
        os.fsync(f.fileno())

    def write_caption(self, rec: CaptionRecord) -> None:
        first, last, fin = self._wall(rec.first_seen_at), self._wall(rec.last_updated_at), self._wall(rec.finalized_at)
        obj = {
            "session_id": self.session_id,
            "caption_id": rec.caption_id,
            "speaker": rec.speaker,
            "first_seen_at": first,
            "last_updated_at": last,
            "finalized_at": fin,
            "text": rec.text,
            "source": self.source,
            "status": rec.status.value,
        }
        self._write(self._jsonl, json.dumps(obj, ensure_ascii=False))
        flag = "" if rec.status.value == "finalized" else f" ({rec.status.value})"
        # TXT の時刻は「取得時刻(初回取得)」
        self._write(self._txt, f"[{first[11:19]}] {rec.speaker or '(話者不明)'}: {rec.text}{flag}")

    def write_gap(self, gap: Gap) -> None:
        self._event("capture_gap", start=self._wall(gap.start), end=self._wall(gap.end) if gap.end is not None else None)

    def _event(self, kind: str, **extra) -> None:
        self._write(self._events, json.dumps({"session_id": self.session_id, "event": kind, "at": self._wall(time.monotonic()), **extra}, ensure_ascii=False))

    def close(self) -> None:
        if self._jsonl.closed:
            return
        self._event("session_end")
        for f in (self._jsonl, self._txt, self._events):
            f.close()
