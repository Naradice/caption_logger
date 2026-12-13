"""Teams ライブキャプションを取得し、セッションとして保存する(CLI。GUI は Phase 6)。

注意: 字幕本文をファイルに保存する。保存先はクラウド同期対象外のローカルフォルダ。
使い方: python scripts/run_capture.py [--dir 保存先] [--seconds N]   (Ctrl+C で停止、未確定字幕は interrupted で保存)
"""
import argparse
import sys
import threading
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from captionlog.session import SessionManager  # noqa: E402
from captionlog.storage import SessionStorage, default_base_dir  # noqa: E402
from captionlog.uia_source import UiaCaptionSource  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, default=default_base_dir())
    ap.add_argument("--seconds", type=float, default=None)
    a = ap.parse_args()
    storage = SessionStorage(a.dir)
    mgr = SessionManager(UiaCaptionSource(), storage)
    print(f"session: {storage.dir}")
    stop = threading.Event()
    try:
        mgr.run(stop, max_seconds=a.seconds)
    except KeyboardInterrupt:
        stop.set()
        mgr.stop()
    print(f"saved={mgr.saved} state={mgr.state} error={mgr.last_error}")


if __name__ == "__main__":
    main()
