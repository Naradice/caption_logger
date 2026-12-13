"""Caption Processor のシナリオテスト(合成データ。実会議の内容は使わない)。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from captionlog.models import Block, Snapshot, Status  # noqa: E402
from captionlog.processor import CaptionProcessor  # noqa: E402


def B(speaker, text):
    return Block(speaker, text)


def run(frames, settle_s=1.0, flush=True):
    """frames: [(t, [Block...] | None)]。None は取得失敗。確定レコードを返す。"""
    p = CaptionProcessor(settle_s=settle_s)
    out = []
    for t, blocks in frames:
        out += p.feed(Snapshot(t, tuple(blocks or ()), ok=blocks is not None))
    last_t = frames[-1][0]
    if flush:
        out += p.flush(last_t)
    return p, out


def texts(recs):
    return [(r.speaker, r.text, r.status) for r in recs]


def test_repeated_identical_snapshots_no_duplicates():
    frames = [(i * 0.5, [B("A", "hello")]) for i in range(20)]
    _, out = run(frames)
    assert texts(out) == [("A", "hello", Status.INTERRUPTED)]  # 停止時 flush のみ


def test_append_to_tail_is_one_caption():
    frames = [(0, [B("A", "hel")]), (0.5, [B("A", "hello")]), (1.0, [B("A", "hello wor")]), (1.5, [B("A", "hello world")])]
    _, out = run(frames)
    assert [r.text for r in out] == ["hello world"]


def test_mid_correction_keeps_same_caption():
    frames = [(0, [B("A", "I red the book")]), (0.5, [B("A", "I read the book")])]
    _, out = run(frames)
    assert [r.text for r in out] == ["I read the book"]


def test_speaker_switch_creates_separate_captions_and_finalizes_old():
    frames = [(0, [B("A", "first")]), (0.5, [B("A", "first"), B("B", "second")]), (2.0, [B("A", "first"), B("B", "second")])]
    p, out = run(frames, flush=False)
    assert texts(out) == [("A", "first", Status.FINALIZED)]  # 新しいブロックが現れ settle 後に確定
    assert [b.text for b, _ in p.pending] == ["second"]


def test_not_finalized_by_time_alone():
    frames = [(i * 0.5, [B("A", "only one")]) for i in range(40)]  # 20 秒変化なし
    p, out = run(frames, flush=False)
    assert out == []
    assert p.pending[0][1] == Status.PROVISIONAL


def test_scroll_up_finalizes_top_block():
    a, b, c, d = B("A", "one"), B("A", "two"), B("B", "three"), B("B", "four")
    frames = [(0, [a, b, c]), (0.5, [b, c, d])]
    _, out = run(frames, flush=False)
    assert texts(out) == [("A", "one", Status.FINALIZED)]


def test_same_speaker_repeats_same_sentence_is_not_deduplicated():
    a = B("A", "yes")
    frames = [(0, [a]), (0.5, [a, a]), (3.0, [a, a])]
    _, out = run(frames)
    assert [r.text for r in out] == ["yes", "yes"]


def test_repeat_after_scroll_is_kept():
    a, b = B("A", "yes"), B("A", "other")
    frames = [(0, [a, b]), (3, [a, b]), (4, [b, a]), (8, [b, a])]
    _, out = run(frames)
    assert [r.text for r in out] == ["yes", "other", "yes"]


def test_multiple_updates_within_one_interval():
    frames = [(0, [B("A", "one")]), (0.5, [B("A", "one two three four")]), (1.0, [B("A", "one two three four"), B("B", "next")])]
    _, out = run(frames)
    assert [r.text for r in out] == ["one two three four", "next"]


def test_failure_marks_interrupted_and_records_gap():
    a = B("A", "before gap")
    frames = [(0, [a]), (0.5, [a]), (1.0, None), (2.0, None), (3.0, [a, B("A", "after")]), (5.0, [a, B("A", "after")])]
    p, out = run(frames, flush=False)
    assert texts(out) == [("A", "before gap", Status.INTERRUPTED)]
    assert len(p.gaps) == 1 and p.gaps[0].start == 1.0 and p.gaps[0].end == 3.0


def test_panel_recreated_after_gap_old_blocks_interrupted_new_blocks_new():
    frames = [(0, [B("A", "old one"), B("A", "old two")]), (1, None), (2, [B("A", "brand new")])]
    _, out = run(frames)
    assert texts(out) == [
        ("A", "old one", Status.INTERRUPTED),
        ("A", "old two", Status.INTERRUPTED),
        ("A", "brand new", Status.INTERRUPTED),  # flush
    ]


def test_stop_mid_utterance_saves_pending_as_interrupted():
    p, out = run([(0, [B("A", "partial sente")])])
    assert texts(out) == [("A", "partial sente", Status.INTERRUPTED)]


def test_vanish_all_finalizes():
    frames = [(0, [B("A", "x")]), (0.5, [])]
    _, out = run(frames, flush=False)
    assert texts(out) == [("A", "x", Status.FINALIZED)]


def test_speaker_none_is_not_guessed():
    frames = [(0, [B(None, "no speaker")]), (0.5, [B(None, "no speaker yet")])]
    _, out = run(frames)
    assert out[0].speaker is None and out[0].text == "no speaker yet"


def test_late_edit_after_finalize_is_counted_not_duplicated():
    a, b = B("A", "first"), B("B", "second")
    frames = [(0, [a, b]), (2, [a, b]), (3, [B("A", "first!"), b])]
    p, out = run(frames, flush=False)
    assert [r.text for r in out] == ["first"]
    assert p.late_edits == 1
