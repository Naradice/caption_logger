"""Tkinter(ttk)による GUI。取得処理は Controller に任せ、ここは表示と操作だけを担う。"""
from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Callable

from ..controller import Controller
from ..settings import Settings

POLL_MS = 500
AUTO = "自動(字幕が表示されているウィンドウ)"
HEALTH_TEXT = {
    "stopped": ("停止中", "gray"),
    "capturing": ("取得中", "#0a7d2c"),
    "waiting": ("待機中(字幕が見つかりません。字幕が表示されると自動で再開します)", "#b36b00"),
    "error": ("エラーで停止", "#c0392b"),
}


class App(ttk.Frame):
    def __init__(
        self,
        root: tk.Tk,
        controller: Controller,
        settings: Settings,
        settings_path: Path | None = None,
        list_windows: Callable[[], list[dict]] | None = None,
    ) -> None:
        super().__init__(root, padding=10)
        self.root, self.ctl, self.settings, self._spath = root, controller, settings, settings_path
        self._list_windows = list_windows
        self._windows: dict[str, int | None] = {AUTO: None}
        self._found: queue.Queue[list[dict]] = queue.Queue()
        self._build()
        if settings.geometry:
            try:
                root.geometry(settings.geometry)
            except tk.TclError:
                pass
        root.protocol("WM_DELETE_WINDOW", self.on_close)
        self.pack(fill="both", expand=True)
        self._tick()

    # ---- 画面 ----
    def _build(self) -> None:
        self.root.title("Teams ライブキャプション保存")
        self.columnconfigure(1, weight=1)
        self.rowconfigure(5, weight=1)

        ttk.Label(self, text="対象ウィンドウ").grid(row=0, column=0, sticky="w")
        self.target = ttk.Combobox(self, state="readonly", values=[AUTO])
        self.target.set(AUTO)
        self.target.grid(row=0, column=1, sticky="ew", padx=6)
        self.btn_refresh = ttk.Button(self, text="更新", command=self.refresh_windows)
        self.btn_refresh.grid(row=0, column=2)

        ttk.Label(self, text="保存先").grid(row=1, column=0, sticky="w", pady=6)
        self.dir_var = tk.StringVar(value=str(self.settings.effective_save_dir()))
        ttk.Entry(self, textvariable=self.dir_var).grid(row=1, column=1, sticky="ew", padx=6)
        self.btn_browse = ttk.Button(self, text="参照", command=self.browse)
        self.btn_browse.grid(row=1, column=2)

        bar = ttk.Frame(self)
        bar.grid(row=2, column=0, columnspan=3, sticky="w", pady=4)
        self.btn_start = ttk.Button(bar, text="取得開始", command=self.start)
        self.btn_stop = ttk.Button(bar, text="停止", command=self.stop, state="disabled")
        self.btn_start.pack(side="left")
        self.btn_stop.pack(side="left", padx=6)

        self.status_var = tk.StringVar()
        self.status_lbl = ttk.Label(self, textvariable=self.status_var)
        self.status_lbl.grid(row=3, column=0, columnspan=3, sticky="w")
        self.info_var = tk.StringVar()
        ttk.Label(self, textvariable=self.info_var, foreground="gray").grid(row=4, column=0, columnspan=3, sticky="w")

        box = ttk.LabelFrame(self, text="最新の字幕(プレビュー)")
        box.grid(row=5, column=0, columnspan=3, sticky="nsew", pady=(8, 0))
        box.rowconfigure(0, weight=1)
        box.columnconfigure(0, weight=1)
        self.preview = tk.Text(box, height=12, width=70, wrap="word", state="disabled")
        sb = ttk.Scrollbar(box, command=self.preview.yview)
        self.preview.configure(yscrollcommand=sb.set)
        self.preview.grid(row=0, column=0, sticky="nsew")
        sb.grid(row=0, column=1, sticky="ns")

    # ---- 操作 ----
    def browse(self) -> None:
        d = filedialog.askdirectory(initialdir=self.dir_var.get() or None)
        if d:
            self.dir_var.set(d)

    def refresh_windows(self) -> None:
        if not self._list_windows:
            return
        self.btn_refresh.configure(state="disabled")
        fn = self._list_windows

        def work() -> None:  # 数秒かかるため別スレッド(GUI を止めない)
            try:
                found = fn()
            except Exception:  # noqa: BLE001
                found = []
            self._found.put(found)  # Tk の操作はメインスレッドのみ。_tick が受け取る

        threading.Thread(target=work, daemon=True).start()

    def _apply_windows(self, found: list[dict]) -> None:
        self._windows = {AUTO: None}
        for w in found:
            r = w["rect"]
            self._windows[f"{w['title'][:40]} ({r[2]-r[0]}x{r[3]-r[1]}) #{w['handle']}"] = w["handle"]
        self.target.configure(values=list(self._windows))
        if self.target.get() not in self._windows:
            self.target.set(AUTO)
        self.btn_refresh.configure(state="normal")

    def start(self) -> None:
        save_dir = Path(self.dir_var.get().strip() or self.settings.effective_save_dir())
        err = self.ctl.start(save_dir, self._windows.get(self.target.get()))
        if err:
            messagebox.showerror("開始できません", err, parent=self.root)
            return
        self.settings.save_dir = str(save_dir)
        self._save_settings()

    def stop(self) -> None:
        self.btn_stop.configure(state="disabled")
        threading.Thread(target=self.ctl.stop, daemon=True).start()  # 停止待ちで GUI を止めない

    def on_close(self) -> None:
        # 未確定字幕を保存してから終了する
        self.settings.geometry = self.root.geometry()
        self.settings.save_dir = self.dir_var.get().strip()
        self._save_settings()
        self.ctl.stop()
        self.root.destroy()

    def _save_settings(self) -> None:
        try:
            self.settings.save(self._spath)
        except OSError:
            pass

    # ---- 定期更新 ----
    def _tick(self) -> None:
        try:
            self._apply_windows(self._found.get_nowait())
        except queue.Empty:
            pass
        st = self.ctl.status()
        text, color = HEALTH_TEXT[st.health]
        if st.health == "error" and st.error:
            text += f"({st.error})"
        self.status_var.set(text)
        self.status_lbl.configure(foreground=color)
        running = self.ctl.running
        self.btn_start.configure(state="disabled" if running else "normal")
        self.btn_stop.configure(state="normal" if running else "disabled")
        self.info_var.set(f"保存済み: {st.saved} 件" + (f"  /  セッション: {st.session_dir}" if st.session_dir else ""))
        self._show_preview(st.preview)
        self.root.after(POLL_MS, self._tick)

    def _show_preview(self, rows) -> None:
        text = "\n".join(f"{sp}: {tx}" + ("" if s == "provisional" or s == "stable" else f" ({s})") for sp, tx, s in rows)
        if text == getattr(self, "_last_text", None):
            return
        self._last_text = text
        self.preview.configure(state="normal")
        self.preview.delete("1.0", "end")
        self.preview.insert("end", text)
        self.preview.see("end")
        self.preview.configure(state="disabled")
