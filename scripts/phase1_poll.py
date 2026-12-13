"""Phase 1 step 4-7: ポップアウト字幕ウィンドウを定期取得し、統計だけを出力する。

本文・話者名は出力しない(件数・文字数・ハッシュ・処理時間のみ)。
使い方: python phase1_poll.py <秒数=30> <間隔ms=500>
"""
import hashlib
import statistics
import sys
import time

import psutil
from pywinauto import Desktop

BODY_CLS = "fui-ChatMessageCompact__body"
TEAMS = "ms-teams.exe"


def find_window():
    for w in Desktop(backend="uia").windows():
        try:
            if psutil.Process(w.process_id()).name().lower() != TEAMS:
                continue
            if _find_container(w) is not None:
                return w
        except Exception:  # noqa: BLE001
            continue
    return None


def _find_container(el, d=0):
    """字幕ブロックの親 (ui-box) を返す。"""
    if d > 45:
        return None
    try:
        for c in el.children():
            if (c.element_info.class_name or "").startswith(BODY_CLS):
                return el
            r = _find_container(c, d + 1)
            if r is not None:
                return r
    except Exception:  # noqa: BLE001
        return None
    return None


def snapshot(container):
    """[(speaker, text), ...] を返す。"""
    out = []
    for blk in container.children():
        if not (blk.element_info.class_name or "").startswith(BODY_CLS):
            continue
        texts = [c.element_info.name or "" for c in blk.children() if c.element_info.control_type == "Text"]
        out.append((texts[0], texts[-1]) if len(texts) >= 2 else ("", texts[0] if texts else ""))
    return out


def main() -> None:
    dur = float(sys.argv[1]) if len(sys.argv) > 1 else 30
    interval = (float(sys.argv[2]) if len(sys.argv) > 2 else 500) / 1000
    w = find_window()
    if w is None:
        print("caption window not found")
        return
    container = _find_container(w)
    proc = psutil.Process(w.process_id())
    proc.cpu_percent(None)
    durs, errors, changes, last = [], 0, 0, None
    max_blocks, empty_speaker = 0, 0
    prev_n, prev_last, appeared, vanished, text_updates = None, None, 0, 0, 0
    t_end = time.time() + dur
    while time.time() < t_end:
        t0 = time.perf_counter()
        try:
            snap = snapshot(container)
            h = hashlib.sha256(repr(snap).encode()).hexdigest()
            if h != last:
                changes += 1
                last = h
            if prev_n is not None:
                if len(snap) > prev_n:
                    appeared += len(snap) - prev_n
                elif len(snap) < prev_n:
                    vanished += prev_n - len(snap)
            if snap and prev_last is not None and snap[-1] != prev_last and len(snap) == prev_n:
                text_updates += 1  # 末尾ブロックの本文更新(追記・修正)
            prev_n = len(snap)
            prev_last = snap[-1] if snap else None
            max_blocks = max(max_blocks, len(snap))
            empty_speaker += sum(1 for s, _ in snap if not s)
        except Exception:  # noqa: BLE001
            errors += 1
            container = _find_container(w) or container
        el = time.perf_counter() - t0
        durs.append(el)
        time.sleep(max(0, interval - el))
    durs.sort()
    p95 = durs[int(len(durs) * 0.95) - 1] if durs else 0
    print(f"polls={len(durs)} errors={errors} changes={changes} max_blocks={max_blocks} empty_speaker_seen={empty_speaker}")
    print(f"blocks_appeared={appeared} blocks_vanished={vanished} last_block_updates={text_updates}")
    print(f"get_time_ms mean={statistics.mean(durs)*1000:.1f} p95={p95*1000:.1f} max={durs[-1]*1000:.1f}")
    print(f"cpu%(ms-teams pid, all cores normalized)={proc.cpu_percent(None)/psutil.cpu_count():.2f} rss_mb={psutil.Process().memory_info().rss/1e6:.0f}(self)")


if __name__ == "__main__":
    main()
