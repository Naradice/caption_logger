"""設定の保存・復元。字幕内容は含めない。"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from .storage import default_base_dir


def default_settings_path() -> Path:
    return Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "caption-logger" / "settings.json"


@dataclass
class Settings:
    save_dir: str = ""
    geometry: str = ""

    def effective_save_dir(self) -> Path:
        return Path(self.save_dir) if self.save_dir else default_base_dir()

    @classmethod
    def load(cls, path: Path | None = None) -> "Settings":
        path = path or default_settings_path()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            known = {f.name for f in fields(cls)}
            return cls(**{k: v for k, v in data.items() if k in known and isinstance(v, str)})
        except (OSError, ValueError, TypeError):
            return cls()  # 無い・壊れている場合は既定値

    def save(self, path: Path | None = None) -> None:
        path = path or default_settings_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, path)  # 書き込み途中で壊れないよう置換
