"""Session Manager: 取得 → Caption Processor → Storage を 1 セッションとして駆動する。"""
from __future__ import annotations

import threading
import time
from collections import deque
from typing import Protocol

from .models import Snapshot
from .processor import CaptionProcessor, CaptionRecord
from .storage import SessionStorage


class Source(Protocol):
    def read(self) -> Snapshot: ...


class SessionManager:
    def __init__(self, source: Source, storage: SessionStorage, processor: CaptionProcessor | None = None, interval_s: float = 0.5) -> None:
        self.source = source
        self.storage = storage
        self.processor = processor or CaptionProcessor()
        self.interval_s = interval_s
        self.saved = 0
        self._gaps_written = 0
        self.state = "idle"  # idle / running / stopped
        self.last_error: str | None = None
        self.latest_ok: bool | None = None  # 直近の取得が成功したか(GUI 表示用)
        self.recent: deque[CaptionRecord] = deque(maxlen=50)  # 直近の確定字幕(GUI プレビュー用)

    def step(self) -> None:
        snap = self.source.read()
        self.latest_ok = snap.ok
        for rec in self.processor.feed(snap):
            self.storage.write_caption(rec)
            self.recent.append(rec)
            self.saved += 1
        # 終了済みの gap を 1 度だけイベントとして保存
        gaps = self.processor.gaps
        while self._gaps_written < len(gaps) and gaps[self._gaps_written].end is not None:
            self.storage.write_gap(gaps[self._gaps_written])
            self._gaps_written += 1

    def run(self, stop: threading.Event, max_seconds: float | None = None) -> None:
        self.state = "running"
        t0 = time.monotonic()
        try:
            while not stop.is_set():
                t = time.monotonic()
                try:
                    self.step()
                except OSError as e:  # 保存失敗は握りつぶさず記録して停止
                    self.last_error = f"storage: {type(e).__name__}"
                    break
                if max_seconds is not None and t - t0 >= max_seconds:
                    break
                stop.wait(max(0.0, self.interval_s - (time.monotonic() - t)))
        finally:
            self.stop()

    def stop(self) -> None:
        """未確定字幕を INTERRUPTED として保存し、セッションを閉じる。"""
        if self.state == "stopped":
            return
        try:
            for rec in self.processor.flush(time.monotonic()):
                self.storage.write_caption(rec)
                self.saved += 1
            for g in self.processor.gaps[self._gaps_written :]:
                if g.end is None:
                    g.end = time.monotonic()
                self.storage.write_gap(g)
        finally:
            self.storage.close()
            self.state = "stopped"
