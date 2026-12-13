"""GUI を起動する。二重起動は拒否する。"""
import sys
import tkinter as tk
from pathlib import Path
from tkinter import messagebox

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from captionlog.controller import Controller  # noqa: E402
from captionlog.gui.tk_app import App  # noqa: E402
from captionlog.settings import Settings  # noqa: E402
from captionlog.single_instance import SingleInstance  # noqa: E402
from captionlog.uia_source import UiaCaptionSource, list_caption_windows  # noqa: E402


def main() -> None:
    root = tk.Tk()
    guard = SingleInstance()
    if not guard.acquire():
        root.withdraw()
        messagebox.showwarning("二重起動", "すでに起動しています。")
        return
    App(root, Controller(lambda hwnd: UiaCaptionSource(hwnd)), Settings.load(), list_windows=list_caption_windows)
    try:
        root.mainloop()
    finally:
        guard.release()


if __name__ == "__main__":
    main()
