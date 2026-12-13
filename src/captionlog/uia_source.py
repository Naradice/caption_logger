"""UI Automation Source: Teams ライブキャプションを UIA の CacheRequest で一括取得する。

Phase 1 の結論: 要素単位の取得は遅い(P95 752ms)ため CacheRequest 必須。
字幕パネルが非表示/再作成されると参照が切れるので、失敗時は再探索する。
"""
from __future__ import annotations

import time

import psutil
from comtypes.gen import UIAutomationClient as UIA
from pywinauto import Desktop
from pywinauto.uia_defines import IUIA

from .models import Block, Snapshot

BODY_CLS = "fui-ChatMessageCompact__body"
TEAMS_PROC = "ms-teams.exe"


def _find_container(el, depth: int = 0):
    """字幕ブロックの親要素を返す。字幕が 1 件も出ていない間は None。"""
    if depth > 45:
        return None
    try:
        for c in el.children():
            if (c.element_info.class_name or "").startswith(BODY_CLS):
                return el
            r = _find_container(c, depth + 1)
            if r is not None:
                return r
    except Exception:  # noqa: BLE001
        return None
    return None


def list_caption_windows() -> list[dict]:
    """ms-teams.exe のウィンドウのうち、字幕が表示されているものを返す(数秒かかる場合がある)。

    戻り値: [{"handle": int, "title": str, "rect": (l, t, r, b)}]
    """
    out = []
    for w in Desktop(backend="uia").windows():
        try:
            if psutil.Process(w.process_id()).name().lower() != TEAMS_PROC:
                continue
            if _find_container(w) is None:
                continue
            r = w.rectangle()
            out.append({"handle": w.handle, "title": w.window_text(), "rect": (r.left, r.top, r.right, r.bottom)})
        except Exception:  # noqa: BLE001
            continue
    return out


class UiaCaptionSource:
    def __init__(self, hwnd: int | None = None) -> None:
        """hwnd 指定時は、そのウィンドウだけを対象にする(他ウィンドウは読まない)。"""
        self._hwnd = hwnd
        self._win = None
        self._native = None
        cr = IUIA().iuia.CreateCacheRequest()
        cr.TreeScope = UIA.TreeScope_Subtree
        for pid in (UIA.UIA_ControlTypePropertyId, UIA.UIA_NamePropertyId, UIA.UIA_ClassNamePropertyId):
            cr.AddProperty(pid)
        self._cr = cr

    def _locate(self) -> bool:
        """Teams ウィンドウ(ms-teams.exe のみ)から字幕コンテナを探す。"""
        windows = [self._win] if self._win is not None else Desktop(backend="uia").windows()
        for w in windows:
            try:
                if self._hwnd is not None and w.handle != self._hwnd:
                    continue
                if psutil.Process(w.process_id()).name().lower() != TEAMS_PROC:
                    continue
                c = _find_container(w)
                if c is not None:
                    self._win, self._native = w, c.element_info.element
                    return True
            except Exception:  # noqa: BLE001
                continue
        self._win = self._native = None
        return False

    def read(self) -> Snapshot:
        t = time.monotonic()
        if self._native is None and not self._locate():
            return Snapshot(t, (), ok=False)
        try:
            root = self._native.BuildUpdatedCache(self._cr)
            kids = root.GetCachedChildren()
            blocks = []
            for i in range(kids.Length):
                blk = kids.GetElement(i)
                if not (blk.CachedClassName or "").startswith(BODY_CLS):
                    continue
                sub = blk.GetCachedChildren()
                texts = [
                    sub.GetElement(j).CachedName or ""
                    for j in range(sub.Length)
                    if sub.GetElement(j).CachedControlType == UIA.UIA_TextControlTypeId
                ]
                if len(texts) >= 2:
                    blocks.append(Block(texts[0] or None, texts[-1]))
                elif texts:
                    blocks.append(Block(None, texts[0]))
            return Snapshot(t, tuple(blocks))
        except Exception:  # noqa: BLE001  参照切れ。次回再探索
            self._native = None
            self._win = None
            return Snapshot(t, (), ok=False)
