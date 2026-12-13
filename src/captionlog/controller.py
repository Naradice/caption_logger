"""Controller: GUI から独立した、取得セッションの開始・停止・状態管理。

tkinter には依存しない。別の UI 実装(PySide6 等)からも同じ API で使える。
状態文字列(status().health)の意味:
  stopped   停止中
  capturing 取得中(字幕を取得できている)
  waiting   待機中(対象の字幕が見つからない。非表示・ウィンドウ消失など。字幕が出れば自動で再開)
  error     エラーで停止(error に種別のみ。字幕本文は含めない)
"""
from __future__ import annotations

import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from .models import Block
from .session import Source, SessionManager
from .storage import SessionStorage


@dataclass(frozen=True)
class Status:
    health: str = "stopped"
    saved: int = 0
    session_dir: str = ""
    error: str = ""
    preview: tuple[tuple[str, str, str], ...] = field(default_factory=tuple)  # (話者, 本文, 状態)


class Controller:
    def __init__(self, source_factory: Callable[[int | None], Source], interval_s: float = 0.5) -> None:
        self._factory = source_factory
        self._interval = interval_s
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._mgr: SessionManager | None = None
        self._storage: SessionStorage | None = None
        self._error = ""
        self._last_saved = 0
        self._last_dir = ""

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self, save_dir: Path, hwnd: int | None = None) -> str | None:
        """開始する。失敗時はエラー文を返す(二重開始・保存先不正など)。"""
        with self._lock:
            if self.running:
                return "すでに取得中です。"
            try:
                storage = SessionStorage(Path(save_dir))
            except Exception as e:  # noqa: BLE001  クラウド同期先・作成不可など
                return str(e) if str(e) else type(e).__name__
            self._error = ""
            self._last_saved = 0
            self._storage = storage
            self._mgr = None
            self._last_dir = str(storage.dir)
            self._stop = threading.Event()
            self._thread = threading.Thread(target=self._run, args=(storage, hwnd, self._stop), name="capture", daemon=True)
            self._thread.start()
            return None

    def _run(self, storage: SessionStorage, hwnd: int | None, stop: threading.Event) -> None:
        mgr = None
        try:
            # COM を使うソースはワーカースレッド内で生成する
            mgr = SessionManager(self._factory(hwnd), storage, interval_s=self._interval)
            self._mgr = mgr
            mgr.run(stop)
            if mgr.last_error:
                self._error = mgr.last_error
        except Exception as e:  # noqa: BLE001  本文を含み得るので種別のみ記録
            self._error = type(e).__name__
        finally:
            if mgr is not None:
                mgr.stop()
                self._last_saved = mgr.saved
            else:
                storage.close()

    def stop(self, timeout: float = 10.0) -> None:
        """停止し、未確定字幕を interrupted で保存してから戻る。"""
        t = self._thread
        if t is None:
            return
        self._stop.set()
        t.join(timeout)

    def status(self) -> Status:
        mgr, t = self._mgr, self._thread
        if t is None:
            return Status()
        if not t.is_alive():
            return Status("error" if self._error else "stopped", self._last_saved, self._last_dir, self._error, self._preview(mgr))
        health = "waiting" if (mgr is None or mgr.latest_ok is not True) else "capturing"
        return Status(health, mgr.saved if mgr else 0, self._last_dir, "", self._preview(mgr))

    @staticmethod
    def _preview(mgr: SessionManager | None, n: int = 12) -> tuple[tuple[str, str, str], ...]:
        if mgr is None:
            return ()
        try:
            rows = [(r.speaker or "(話者不明)", r.text, r.status.value) for r in list(mgr.recent)]
            rows += [((b.speaker or "(話者不明)") if isinstance(b, Block) else "", b.text, s.value) for b, s in mgr.processor.pending]
            return tuple(rows[-n:])
        except RuntimeError:  # 別スレッドの更新と競合した場合は次回に回す
            return ()
