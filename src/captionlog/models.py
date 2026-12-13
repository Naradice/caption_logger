"""共通字幕データ形式(Phase 4)。取得方式(UIA/OCR)に依存しない。"""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class Status(str, Enum):
    PROVISIONAL = "provisional"  # 発言途中。更新される可能性がある
    STABLE = "stable"  # 一定期間変化なし。修正される可能性は残る
    FINALIZED = "finalized"  # 保存対象として確定
    INTERRUPTED = "interrupted"  # 取得中断等で完全性を保証できない


@dataclass(frozen=True)
class Block:
    """画面上の字幕 1 ブロック。speaker は取得できなければ None(推測しない)。"""

    speaker: str | None
    text: str


@dataclass(frozen=True)
class Snapshot:
    """ある時刻に取得した、画面上の全ブロック(古い順)。

    ok=False は取得失敗(字幕パネル非表示・要素破棄など)。blocks は空。
    t は単調増加の秒(time.monotonic 基準)。取得時刻であり、発言開始時刻ではない。
    """

    t: float
    blocks: tuple[Block, ...]
    ok: bool = True
    source: str = "uia"
