"""Phase 1: UIA CacheRequest で部分木を一括取得する版。統計のみ出力(本文は出さない)。

使い方: python phase1_poll_cached.py <秒数=30> <間隔ms=500>
"""
import hashlib
import statistics
import sys
import time

import psutil
from comtypes.gen import UIAutomationClient as UIA
from pywinauto import Desktop
from pywinauto.uia_defines import IUIA

from phase1_poll import BODY_CLS, TEAMS, _find_container


def build_request():
    cr = IUIA().iuia.CreateCacheRequest()
    cr.TreeScope = UIA.TreeScope_Subtree
    cr.AddProperty(UIA.UIA_ControlTypePropertyId)
    cr.AddProperty(UIA.UIA_NamePropertyId)
    cr.AddProperty(UIA.UIA_ClassNamePropertyId)
    return cr


def snapshot(native, cr):
    root = native.BuildUpdatedCache(cr)
    kids = root.GetCachedChildren()
    out = []
    for i in range(kids.Length):
        blk = kids.GetElement(i)
        if not (blk.CachedClassName or "").startswith(BODY_CLS):
            continue
        sub = blk.GetCachedChildren()
        texts = []
        for j in range(sub.Length):
            c = sub.GetElement(j)
            if c.CachedControlType == UIA.UIA_TextControlTypeId:
                texts.append(c.CachedName or "")
        out.append((texts[0], texts[-1]) if len(texts) >= 2 else ("", texts[0] if texts else ""))
    return out


def main() -> None:
    dur = float(sys.argv[1]) if len(sys.argv) > 1 else 30
    interval = (float(sys.argv[2]) if len(sys.argv) > 2 else 500) / 1000
    win = None
    for w in Desktop(backend="uia").windows():
        try:
            if psutil.Process(w.process_id()).name().lower() == TEAMS and _find_container(w) is not None:
                win = w
                break
        except Exception:  # noqa: BLE001
            continue
    if win is None:
        print("caption window not found")
        return
    cr = build_request()
    native = _find_container(win).element_info.element
    durs, errors, changes, last = [], 0, 0, None
    prev_n, appeared, vanished, max_blocks = None, 0, 0, 0
    t_end = time.time() + dur
    while time.time() < t_end:
        t0 = time.perf_counter()
        try:
            snap = snapshot(native, cr)
            h = hashlib.sha256(repr(snap).encode()).hexdigest()
            if h != last:
                changes += 1
                last = h
            if prev_n is not None:
                appeared += max(0, len(snap) - prev_n)
                vanished += max(0, prev_n - len(snap))
            prev_n = len(snap)
            max_blocks = max(max_blocks, len(snap))
        except Exception:  # noqa: BLE001
            errors += 1
            c = _find_container(win)
            if c is not None:
                native = c.element_info.element
        el = time.perf_counter() - t0
        durs.append(el)
        time.sleep(max(0, interval - el))
    durs.sort()
    p95 = durs[int(len(durs) * 0.95) - 1]
    print(f"polls={len(durs)} errors={errors} changes={changes} appeared={appeared} vanished={vanished} max_blocks={max_blocks}")
    print(f"get_time_ms mean={statistics.mean(durs)*1000:.1f} p95={p95*1000:.1f} max={durs[-1]*1000:.1f}")


if __name__ == "__main__":
    main()
