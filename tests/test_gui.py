"""Controller / 設定 / 二重起動 / GUI のテスト(合成データのみ)。"""
import json
import sys
import threading
import time
import tkinter as tk
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from captionlog.controller import Controller  # noqa: E402
from captionlog.models import Block, Snapshot  # noqa: E402
from captionlog.settings import Settings  # noqa: E402
from captionlog.single_instance import SingleInstance  # noqa: E402


class Fake:
    """frames を順に返す。None のフレームは取得失敗。"""

    def __init__(self, frames):
        self.frames, self.i = frames, 0

    def read(self):
        f = self.frames[min(self.i, len(self.frames) - 1)]
        self.i += 1
        return Snapshot(time.monotonic(), tuple(f or ()), ok=f is not None)


def make(frames, **kw):
    return Controller(lambda hwnd: Fake(frames), interval_s=0.01, **kw)


def wait(cond, timeout=3.0):
    t = time.time()
    while time.time() - t < timeout:
        if cond():
            return True
        time.sleep(0.01)
    return False


def test_start_stop_20_times_no_error(tmp_path):
    ctl = make([[Block("A", "hello")]])
    for i in range(20):
        assert ctl.start(tmp_path) is None
        assert wait(lambda: ctl.status().health == "capturing")
        ctl.stop()
        st = ctl.status()
        assert st.health == "stopped" and st.error == "" and not ctl.running
        assert st.saved == 1  # 停止時に未確定字幕が interrupted で保存される
    assert len(list(tmp_path.iterdir())) == 20  # セッションごとに分離
    assert threading.active_count() <= 2


def test_double_start_is_refused(tmp_path):
    ctl = make([[Block("A", "x")]])
    assert ctl.start(tmp_path) is None
    assert ctl.start(tmp_path) is not None
    assert len(list(tmp_path.iterdir())) == 1  # 二重取得されていない
    ctl.stop()


def test_waiting_when_captions_missing_then_recovers(tmp_path):
    frames = [None] * 30 + [[Block("A", "back")]]
    ctl = make(frames)
    ctl.start(tmp_path)
    assert wait(lambda: ctl.status().health == "waiting")
    assert wait(lambda: ctl.status().health == "capturing")
    ctl.stop()


def test_cloud_synced_destination_is_rejected(tmp_path):
    ctl = make([[Block("A", "x")]])
    err = ctl.start(tmp_path / "OneDrive - Corp" / "c")
    assert err and not ctl.running


def test_source_exception_becomes_error_without_content(tmp_path):
    class Boom:
        def read(self):
            raise RuntimeError("secret meeting text")

    ctl = Controller(lambda hwnd: Boom(), interval_s=0.01)
    ctl.start(tmp_path)
    assert wait(lambda: ctl.status().health == "error")
    st = ctl.status()
    assert st.error == "RuntimeError" and "secret" not in st.error


def test_preview_shows_latest_and_provisional(tmp_path):
    ctl = make([[Block("A", "first"), Block("B", "second")]])
    ctl.start(tmp_path)
    assert wait(lambda: any(t == "second" for _, t, _ in ctl.status().preview))
    ctl.stop()


def test_settings_roundtrip_and_corrupt_file(tmp_path):
    p = tmp_path / "s.json"
    Settings(save_dir=str(tmp_path / "out"), geometry="500x400+10+10").save(p)
    s = Settings.load(p)
    assert s.save_dir == str(tmp_path / "out") and s.geometry == "500x400+10+10"
    p.write_text("{broken", encoding="utf-8")
    assert Settings.load(p).save_dir == ""
    assert Settings.load(tmp_path / "none.json").save_dir == ""


def test_single_instance_blocks_second():
    name = f"Local\\caption-logger-test-{time.time_ns()}"
    a, b = SingleInstance(name), SingleInstance(name)
    assert a.acquire()
    assert not b.acquire()
    a.release()
    assert b.acquire()
    b.release()


def test_gui_start_stop_preview_and_settings_restore(tmp_path):
    from captionlog.gui.tk_app import App

    try:
        root = tk.Tk()
    except tk.TclError:
        pytest.skip("GUI を作成できない環境")
    root.withdraw()
    spath = tmp_path / "settings.json"
    ctl = make([[Block("A", "gui preview line")]])
    app = App(root, ctl, Settings(save_dir=str(tmp_path / "out")), spath, list_windows=lambda: [{"handle": 7, "title": "t", "rect": (0, 0, 10, 10)}])

    def pump(seconds):
        end = time.time() + seconds
        while time.time() < end:
            root.update()
            time.sleep(0.01)

    app.start()
    pump(1.2)
    assert str(app.btn_start.cget("state")) == "disabled" and str(app.btn_stop.cget("state")) == "normal"
    assert "gui preview line" in app.preview.get("1.0", "end")
    assert "取得中" in app.status_var.get()
    app.refresh_windows()
    pump(0.5)
    assert any("#7" in v for v in app.target.cget("values"))
    app.on_close()  # 終了時に未確定字幕を保存し、設定を書く
    s = json.loads(spath.read_text(encoding="utf-8"))
    assert s["save_dir"] == str(tmp_path / "out") and s["geometry"]
    sessions = list((tmp_path / "out").iterdir())
    assert len(sessions) == 1
    rows = [json.loads(l) for l in (sessions[0] / "captions.jsonl").read_text(encoding="utf-8").splitlines()]
    assert rows[0]["status"] == "interrupted"
