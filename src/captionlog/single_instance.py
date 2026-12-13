"""二重起動の防止(Windows の名前付きミューテックス)。"""
from __future__ import annotations

import ctypes

ERROR_ALREADY_EXISTS = 183


class SingleInstance:
    def __init__(self, name: str = "Local\\caption-logger-single-instance") -> None:
        self._name = name
        self._handle = None

    def acquire(self) -> bool:
        k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        k32.CreateMutexW.restype = ctypes.c_void_p
        k32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        k32.CloseHandle.argtypes = [ctypes.c_void_p]
        h = k32.CreateMutexW(None, False, self._name)
        already = ctypes.get_last_error() == ERROR_ALREADY_EXISTS
        if not h:
            return False
        if already:
            k32.CloseHandle(h)
            return False
        self._handle = h
        return True

    def release(self) -> None:
        if self._handle:
            k32 = ctypes.WinDLL("kernel32")
            k32.CloseHandle.argtypes = [ctypes.c_void_p]
            k32.CloseHandle(self._handle)
            self._handle = None
