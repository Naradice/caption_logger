"""Phase 1: ウィンドウ操作中の取得継続を 1 秒ごとに記録する。

使い方: python phase1_window_ops.py <秒数=120>
各行: 経過秒 / ウィンドウ矩形 / 最小化 / 可視 / ブロック数 / エラー / 末尾ブロック先頭20文字(公開テスト題材のみ)
"""
import sys
import time

import psutil
from pywinauto import Desktop

from phase1_poll import BODY_CLS, TEAMS, _find_container
from phase1_poll_cached import build_request, snapshot


def find_win():
    for w in Desktop(backend="uia").windows():
        try:
            if psutil.Process(w.process_id()).name().lower() == TEAMS and _find_container(w) is not None:
                return w
        except Exception:  # noqa: BLE001
            continue
    return None


def main() -> None:
    dur = int(sys.argv[1]) if len(sys.argv) > 1 else 120
    win = find_win()
    if win is None:
        print("caption window not found")
        return
    cr = build_request()
    native = _find_container(win).element_info.element
    t0 = time.time()
    while time.time() - t0 < dur:
        t = int(time.time() - t0)
        try:
            r = win.rectangle()
            mini = win.is_minimized()
            vis = win.is_visible()
        except Exception as e:  # noqa: BLE001
            r, mini, vis = None, "?", f"err:{type(e).__name__}"
        try:
            snap = snapshot(native, cr)
            tail = snap[-1][1][:20] if snap else ""
            print(f"t={t:3d} rect={(r.left, r.top, r.right, r.bottom) if r else None} min={mini} vis={vis} blocks={len(snap)} err=- last={tail!r}", flush=True)
        except Exception as e:  # noqa: BLE001
            print(f"t={t:3d} rect={r and (r.left, r.top, r.right, r.bottom)} min={mini} vis={vis} blocks=? err={type(e).__name__}", flush=True)
            c = _find_container(win)
            if c is not None:
                native = c.element_info.element
        time.sleep(1)


if __name__ == "__main__":
    main()
