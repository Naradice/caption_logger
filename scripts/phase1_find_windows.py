"""Phase 1 step 2: Teams のトップレベルウィンドウを列挙する。

タイトルは会議名を含み得るため出力しない(文字数のみ)。
"""
import psutil
from pywinauto import Desktop

TEAMS_PROCS = {"ms-teams.exe", "teams.exe"}


def main() -> None:
    found = 0
    for w in Desktop(backend="uia").windows():
        try:
            pid = w.process_id()
            pname = psutil.Process(pid).name().lower()
            if pname not in TEAMS_PROCS:
                continue
            r = w.rectangle()
            print(
                f"pid={pid} proc={pname} class={w.friendly_class_name()!r} "
                f"cls_raw={w.element_info.class_name!r} title_len={len(w.window_text())} "
                f"rect=({r.left},{r.top},{r.right},{r.bottom}) visible={w.is_visible()}"
            )
            found += 1
        except Exception as e:  # noqa: BLE001
            print(f"skip: {type(e).__name__}")
    print(f"teams top-level windows: {found}")


if __name__ == "__main__":
    main()
