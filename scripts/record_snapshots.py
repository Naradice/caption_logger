"""字幕スナップショットを JSONL に記録する(リプレイテスト用データの採取)。

注意: 本文を保存する。公開テスト題材(例: YouTube の朗読)でのみ使うこと。
      実会議では実行しない。出力先は output/replay/(gitignore 済み)。
使い方: python scripts/record_snapshots.py <秒数> <出力名> [間隔ms=500]
"""
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from captionlog.uia_source import UiaCaptionSource  # noqa: E402


def main() -> None:
    dur = float(sys.argv[1])
    name = sys.argv[2]
    interval = (float(sys.argv[3]) if len(sys.argv) > 3 else 500) / 1000
    out = Path("output/replay")
    out.mkdir(parents=True, exist_ok=True)
    src = UiaCaptionSource()
    t0 = time.monotonic()
    n = fails = 0
    with open(out / f"{name}.jsonl", "w", encoding="utf-8") as f:
        while time.monotonic() - t0 < dur:
            s = src.read()
            f.write(json.dumps({
                "t": round(s.t - t0, 3),
                "ok": s.ok,
                "blocks": [[b.speaker, b.text] for b in s.blocks],
            }, ensure_ascii=False) + "\n")
            f.flush()
            n += 1
            fails += not s.ok
            time.sleep(max(0, interval - (time.monotonic() - s.t)))
    print(f"snapshots={n} failed={fails} -> {out / (name + '.jsonl')}")


if __name__ == "__main__":
    main()
