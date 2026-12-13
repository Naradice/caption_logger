"""Phase 1 step 3b: 指定 AutomationId を持つ要素の祖先 N 階層上から下の構造を出す。

- 標準出力のみ、Name/値は出さない(出すのは「文字があるか」= name_len>0 の真偽のみ)。
- ClassName は先頭トークンのみ(Fluent の生成クラスが長いため)。
使い方: python phase1_dump_panel.py <automation_id> [上る階層数=3] [下る深さ=8]
"""
import sys

import psutil
from pywinauto import Desktop

TEAMS_PROCS = {"ms-teams.exe", "teams.exe"}


def find(el, target, depth=0):
    if depth > 40:
        return None
    try:
        if el.element_info.automation_id == target:
            return el
        for c in el.children():
            r = find(c, target, depth + 1)
            if r is not None:
                return r
    except Exception:  # noqa: BLE001
        pass
    return None


def show(el, depth, maxd):
    info = el.element_info
    cls = (info.class_name or "").split(" ")[0]
    has_text = bool(info.name)
    print(f"{'  ' * depth}{info.control_type} id={info.automation_id!r} cls={cls!r} has_name={has_text}")
    if depth >= maxd:
        return
    try:
        for c in el.children():
            show(c, depth + 1, maxd)
    except Exception as e:  # noqa: BLE001
        print(f"{'  ' * (depth + 1)}<error {type(e).__name__}>")


def main() -> None:
    target = sys.argv[1]
    up = int(sys.argv[2]) if len(sys.argv) > 2 else 3
    down = int(sys.argv[3]) if len(sys.argv) > 3 else 8
    for w in Desktop(backend="uia").windows():
        try:
            if psutil.Process(w.process_id()).name().lower() not in TEAMS_PROCS:
                continue
        except Exception:  # noqa: BLE001
            continue
        el = find(w, target)
        if el is None:
            continue
        for _ in range(up):
            p = el.parent()
            if p is None:
                break
            el = p
        show(el, 0, down)
        return
    print("not found")


if __name__ == "__main__":
    main()
