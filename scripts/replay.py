"""記録済みスナップショット(JSONL)を Caption Processor に流し、統計を表示する。

使い方: python scripts/replay.py output/replay/alice1.jsonl [--show N]
--show N: 確定字幕の先頭 N 件を表示(公開テスト題材のみで使うこと)
"""
import json
import statistics
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from captionlog.models import Block, Snapshot  # noqa: E402
from captionlog.processor import CaptionProcessor  # noqa: E402


def main() -> None:
    path = sys.argv[1]
    show = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 0
    p = CaptionProcessor()
    out, last_t = [], 0.0
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        last_t = r["t"]
        out += p.feed(Snapshot(r["t"], tuple(Block(s, t) for s, t in r["blocks"]), ok=r["ok"]))
    out += p.flush(last_t)

    print("captions:", len(out), dict(Counter(r.status.value for r in out)))
    print("gaps:", [(g.start, g.end) for g in p.gaps], "late_edits:", p.late_edits)
    lat = sorted(r.finalized_at - r.last_updated_at for r in out if r.status.value == "finalized")
    if lat:
        print("finalize delay s: median %.2f p95 %.2f max %.2f" % (statistics.median(lat), lat[int(len(lat) * .95) - 1], lat[-1]))
    texts = [(r.speaker, r.text) for r in out]
    dup = len(texts) - len(set(texts))
    print("identical (speaker,text) pairs saved more than once:", dup)
    for r in out[:show]:
        print(f"  #{r.caption_id} [{r.status.value}] {r.speaker}: {r.text}")


if __name__ == "__main__":
    main()
