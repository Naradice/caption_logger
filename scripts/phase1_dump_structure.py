"""Phase 1 step 3: 字幕関連と思われる UI 要素の構造だけを標準出力へ出す。

- ファイルには保存しない。
- Name / 値の本文は出力しない(文字数も出さない)。
- ControlType / AutomationId / ClassName に KEYWORDS を含む要素と、その祖先経路のみ表示。
"""
import psutil
from pywinauto import Desktop

TEAMS_PROCS = {"ms-teams.exe", "teams.exe"}
KEYWORDS = ("caption", "subtitle", "transcript")
MAX_DEPTH = 40


def hit(info) -> bool:
    s = f"{info.control_type} {info.automation_id} {info.class_name}".lower()
    return any(k in s for k in KEYWORDS)


def walk(el, depth, path):
    """path: 祖先の要約行リスト。ヒット時に祖先ごと出力する。"""
    if depth > MAX_DEPTH:
        return
    try:
        info = el.element_info
        line = f"{'  ' * depth}{info.control_type} id={info.automation_id!r} cls={info.class_name!r}"
        if hit(info):
            for p in path:
                print(p)
            print(line + "   <== HIT")
            path.clear()  # 祖先は一度だけ出す
        for c in el.children():
            walk(c, depth + 1, path + [line] if path is not None else [line])
    except Exception as e:  # noqa: BLE001
        print(f"{'  ' * depth}<error {type(e).__name__}>")


def main() -> None:
    for i, w in enumerate(Desktop(backend="uia").windows()):
        try:
            if psutil.Process(w.process_id()).name().lower() not in TEAMS_PROCS:
                continue
        except Exception:  # noqa: BLE001
            continue
        print(f"=== window #{i} ===")
        walk(w, 0, [])


if __name__ == "__main__":
    main()
