"""Caption Processor: Snapshot 列から、重複・欠落の少ない確定字幕を生成する。

方針(Phase 4):
- 画面上のブロック列を前回と位置合わせ(上から消えた数 k を推定)して同一性を判定する。
  本文が同じというだけでは同一とみなさない(実際の繰り返し発言を消さないため)。
- 確定条件: (a) 画面から消えた、または (b) より新しいブロックが現れ、かつ settle_s 秒変化がない。
  一定時間変化がないだけでは確定しない。
- 取得失敗(ok=False)の区間を記録し、その間に未確定だったブロックは INTERRUPTED で確定する。
- 停止時 flush() は未確定ブロックを INTERRUPTED として返す。
"""
from __future__ import annotations

from dataclasses import dataclass, field
from difflib import SequenceMatcher
from itertools import count

from .models import Block, Snapshot, Status

SIMILARITY = 0.6


def _same(a: Block, b: Block) -> bool:
    """同一ブロックの更新(追記・修正)とみなせるか。話者が違えば別ブロック。"""
    if a.speaker != b.speaker:
        return False
    if a.text == b.text or a.text.startswith(b.text) or b.text.startswith(a.text):
        return True
    return SequenceMatcher(None, a.text, b.text).ratio() >= SIMILARITY


@dataclass
class CaptionRecord:
    caption_id: int
    speaker: str | None
    text: str
    first_seen_at: float
    last_updated_at: float
    finalized_at: float
    status: Status


@dataclass
class Gap:
    start: float
    end: float | None = None  # None: 継続中


@dataclass
class _Tracked:
    id: int
    block: Block
    first_seen: float
    last_updated: float
    gap_hit: bool = False  # 未確定の間に取得失敗が起きた
    done: bool = False


@dataclass
class CaptionProcessor:
    settle_s: float = 1.0
    gaps: list[Gap] = field(default_factory=list)
    late_edits: int = 0
    _visible: list[_Tracked] = field(default_factory=list)
    _ids: count = field(default_factory=count)

    # ---- 公開 API ----
    @property
    def pending(self) -> list[tuple[Block, Status]]:
        """未確定ブロックと現在の状態(最新は PROVISIONAL、それ以外は STABLE)。"""
        out = []
        for i, tr in enumerate(self._visible):
            if tr.done:
                continue
            last = i == len(self._visible) - 1
            out.append((tr.block, Status.PROVISIONAL if last else Status.STABLE))
        return out

    def feed(self, snap: Snapshot) -> list[CaptionRecord]:
        if not snap.ok:
            return self._on_failure(snap.t)
        out: list[CaptionRecord] = []
        if self.gaps and self.gaps[-1].end is None:
            self.gaps[-1].end = snap.t
        prev = self._visible
        new = list(snap.blocks)
        k, matches = self._align(prev, new)

        nxt: list[_Tracked] = []
        # 上から消えた分
        for tr in prev[:k]:
            out += self._finalize(tr, snap.t)
        # 重なり部分
        overlap = min(len(prev) - k, len(new))
        for i in range(overlap):
            tr, blk = prev[k + i], new[i]
            if matches.get((k + i, i)):
                if blk != tr.block:
                    if tr.done:
                        self.late_edits += 1  # 確定後に本文が変わった(保存済みの記録は更新しない)
                    tr.block, tr.last_updated = blk, snap.t
                nxt.append(tr)
            else:  # 位置は重なるが別ブロック: 旧は消え、新規が現れた
                out += self._finalize(tr, snap.t)
                nxt.append(self._new(blk, snap.t))
        # 下から消えた分(画面が縮んだ)
        for tr in prev[k + overlap :]:
            out += self._finalize(tr, snap.t)
        # 新規
        for blk in new[overlap:]:
            nxt.append(self._new(blk, snap.t))
        self._visible = nxt

        # 新しいブロックが後ろにあり、settle_s 変化がなければ確定
        for i, tr in enumerate(self._visible[:-1]):
            if not tr.done and snap.t - tr.last_updated >= self.settle_s:
                out += self._finalize(tr, snap.t)
        return out

    def flush(self, t: float) -> list[CaptionRecord]:
        """停止時: 未確定ブロックを INTERRUPTED で返す。"""
        out = [self._record(tr, t, Status.INTERRUPTED) for tr in self._visible if not tr.done]
        self._visible = []
        return out

    # ---- 内部 ----
    def _new(self, blk: Block, t: float) -> _Tracked:
        return _Tracked(next(self._ids), blk, t, t)

    def _on_failure(self, t: float) -> list[CaptionRecord]:
        if not self.gaps or self.gaps[-1].end is not None:
            self.gaps.append(Gap(t))
        for tr in self._visible:
            if not tr.done:
                tr.gap_hit = True
        return []

    def _finalize(self, tr: _Tracked, t: float) -> list[CaptionRecord]:
        if tr.done:
            return []
        tr.done = True
        status = Status.INTERRUPTED if tr.gap_hit else Status.FINALIZED
        return [self._record(tr, t, status)]

    @staticmethod
    def _record(tr: _Tracked, t: float, status: Status) -> CaptionRecord:
        return CaptionRecord(tr.id, tr.block.speaker, tr.block.text, tr.first_seen, tr.last_updated, t, status)

    @staticmethod
    def _align(prev: list[_Tracked], new: list[Block]):
        """上から消えた数 k を推定。一致数が最大、同数なら k が小さい方。"""
        cache: dict[tuple[int, int], bool] = {}

        def eq(pi: int, ni: int) -> bool:
            key = (pi, ni)
            if key not in cache:
                cache[key] = _same(prev[pi].block, new[ni])
            return cache[key]

        best_k, best_score = 0, -1
        for k in range(len(prev) + 1):
            overlap = min(len(prev) - k, len(new))
            score = sum(1 for i in range(overlap) if eq(k + i, i))
            if overlap and score * 2 < overlap:
                continue  # 半数未満しか一致しない位置合わせは採らない
            if score > best_score:
                best_k, best_score = k, score
        if best_score <= 0:  # 一致が全く無い: 全て入れ替わり
            return len(prev), {}
        k = best_k
        return k, {(k + i, i): eq(k + i, i) for i in range(min(len(prev) - k, len(new)))}
