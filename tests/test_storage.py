"""Storage / Session Manager のテスト(合成データのみ)。"""
import json
import subprocess
import sys
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from captionlog.models import Block, Snapshot  # noqa: E402
from captionlog.session import SessionManager  # noqa: E402
from captionlog.storage import CloudSyncedPathError, SessionStorage, is_cloud_synced  # noqa: E402


class FakeSource:
    def __init__(self, frames):
        self.frames = list(frames)
        self.i = 0

    def read(self):
        f = self.frames[min(self.i, len(self.frames) - 1)]
        self.i += 1
        t = time.monotonic()
        return Snapshot(t, tuple(f or ()), ok=f is not None)


def read_jsonl(p):
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()]


def run_session(tmp_path, frames, **kw):
    st = SessionStorage(tmp_path, **kw)
    m = SessionManager(FakeSource(frames), st, interval_s=0.0)
    for _ in range(len(frames)):
        m.step()
    m.stop()
    return st, m


def test_jsonl_and_txt_match_and_japanese_english_ok(tmp_path):
    frames = [[Block("田中", "こんにちは、Hello World 123。")], [Block("田中", "こんにちは、Hello World 123。"), Block("Smith", "Nice to meet you ✓")], [Block("Smith", "Nice to meet you ✓")], []]
    st, _ = run_session(tmp_path, frames)
    rows = read_jsonl(st.dir / "captions.jsonl")
    txt = (st.dir / "captions.txt").read_text(encoding="utf-8").splitlines()
    assert [r["text"] for r in rows] == ["こんにちは、Hello World 123。", "Nice to meet you ✓"]
    assert len(txt) == len(rows)
    for r, line in zip(rows, txt):
        assert r["speaker"] in line and r["text"] in line
    assert set(rows[0]) == {"session_id", "caption_id", "speaker", "first_seen_at", "last_updated_at", "finalized_at", "text", "source", "status"}
    assert rows[0]["source"] == "uia"


def test_unknown_speaker_is_null_not_guessed(tmp_path):
    st, _ = run_session(tmp_path, [[Block(None, "no name")], []])
    row = read_jsonl(st.dir / "captions.jsonl")[0]
    assert row["speaker"] is None
    assert "(話者不明)" in (st.dir / "captions.txt").read_text(encoding="utf-8")


def test_sessions_are_separated(tmp_path):
    a, _ = run_session(tmp_path, [[Block("A", "one")], []])
    b, _ = run_session(tmp_path, [[Block("A", "two")], []])
    assert a.dir != b.dir and a.session_id != b.session_id
    assert [r["text"] for r in read_jsonl(a.dir / "captions.jsonl")] == ["one"]
    assert [r["text"] for r in read_jsonl(b.dir / "captions.jsonl")] == ["two"]


def test_stop_mid_utterance_saved_as_interrupted(tmp_path):
    st, _ = run_session(tmp_path, [[Block("A", "partial")]])
    row = read_jsonl(st.dir / "captions.jsonl")[0]
    assert row["status"] == "interrupted"
    assert "(interrupted)" in (st.dir / "captions.txt").read_text(encoding="utf-8")


def test_gap_is_recorded_in_events(tmp_path):
    st, _ = run_session(tmp_path, [[Block("A", "x")], None, None, [Block("A", "x")], []])
    kinds = [e["event"] for e in read_jsonl(st.dir / "events.jsonl")]
    assert kinds[0] == "session_start" and kinds[-1] == "session_end" and "capture_gap" in kinds


def test_cloud_synced_path_is_refused(tmp_path):
    bad = tmp_path / "OneDrive - Contoso" / "captions"
    assert is_cloud_synced(bad)
    with pytest.raises(CloudSyncedPathError):
        SessionStorage(bad)
    assert not is_cloud_synced(tmp_path / "local")


def test_data_survives_forced_kill(tmp_path):
    """確定・永続化済みのデータは、プロセス強制終了後も残る。"""
    code = (
        "import sys, time; sys.path.insert(0, r'%s')\n"
        "from captionlog.models import Block, Snapshot\n"
        "from captionlog.processor import CaptionRecord\n"
        "from captionlog.models import Status\n"
        "from captionlog.storage import SessionStorage\n"
        "st = SessionStorage(r'%s')\n"
        "for i in range(5):\n"
        "    t = time.monotonic()\n"
        "    st.write_caption(CaptionRecord(i, 'A', f'line {i} 日本語', t, t, t, Status.FINALIZED))\n"
        "print(st.dir, flush=True)\n"
        "time.sleep(60)\n" % (ROOT / "src", tmp_path)
    )
    p = subprocess.Popen([sys.executable, "-c", code], stdout=subprocess.PIPE, text=True)
    d = Path(p.stdout.readline().strip())
    p.kill()  # TerminateProcess 相当。close() は呼ばれない
    p.wait()
    rows = read_jsonl(d / "captions.jsonl")
    assert [r["text"] for r in rows] == [f"line {i} 日本語" for i in range(5)]
    assert len((d / "captions.txt").read_text(encoding="utf-8").splitlines()) == 5


def test_run_loop_stops_and_flushes(tmp_path):
    st = SessionStorage(tmp_path)
    m = SessionManager(FakeSource([[Block("A", "live")]]), st, interval_s=0.01)
    stop = threading.Event()
    th = threading.Thread(target=m.run, args=(stop,))
    th.start()
    time.sleep(0.2)
    stop.set()
    th.join(5)
    assert m.state == "stopped"
    assert [r["status"] for r in read_jsonl(st.dir / "captions.jsonl")] == ["interrupted"]
