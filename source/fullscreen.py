"""Full-screen dialogs that cover the monitor, including its taskbar area."""

import sys

from PySide6.QtCore import QEvent, QTimer, Qt
from PySide6.QtWidgets import QDialog

if sys.platform == 'win32':
    import ctypes
    from ctypes import wintypes
    from uuid import UUID

    class MonitorInfo(ctypes.Structure):
        _fields_ = [('size', wintypes.DWORD), ('monitor', wintypes.RECT),
                    ('work', wintypes.RECT), ('flags', wintypes.DWORD)]

    class Guid(ctypes.Structure):
        _fields_ = [('data', ctypes.c_ubyte * 16)]

    user32 = ctypes.WinDLL('user32')
    user32.MonitorFromWindow.argtypes = (wintypes.HWND, wintypes.DWORD)
    user32.MonitorFromWindow.restype = wintypes.HMONITOR
    user32.GetMonitorInfoW.argtypes = (wintypes.HMONITOR, ctypes.POINTER(MonitorInfo))
    user32.GetMonitorInfoW.restype = wintypes.BOOL
    user32.SetWindowPos.argtypes = (wintypes.HWND, wintypes.HWND, ctypes.c_int, ctypes.c_int,
                                    ctypes.c_int, ctypes.c_int, wintypes.UINT)
    user32.SetWindowPos.restype = wintypes.BOOL

    ole32 = ctypes.WinDLL('ole32')
    ole32.CoInitializeEx.argtypes = (ctypes.c_void_p, wintypes.DWORD)
    ole32.CoInitializeEx.restype = ctypes.c_long
    ole32.CoUninitialize.argtypes = ()
    ole32.CoUninitialize.restype = None
    ole32.CoCreateInstance.argtypes = (ctypes.POINTER(Guid), ctypes.c_void_p, wintypes.DWORD,
                                       ctypes.POINTER(Guid), ctypes.POINTER(ctypes.c_void_p))
    ole32.CoCreateInstance.restype = ctypes.c_long
    taskbar_class = Guid.from_buffer_copy(UUID('56fdf344-fd6d-11d0-958a-006097c9a090').bytes_le)
    taskbar_list2 = Guid.from_buffer_copy(UUID('602d4995-b13a-429b-a66e-1935e44f4317').bytes_le)

    MONITOR_DEFAULTTONEAREST = 2
    SWP_NOSIZE, SWP_NOMOVE = 0x0001, 0x0002
    SWP_NOACTIVATE, SWP_NOOWNERZORDER = 0x0010, 0x0200
    HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
    RPC_E_CHANGED_MODE = -2147417850

    def mark_fullscreen(hwnd, enabled):
        initialized = ole32.CoInitializeEx(None, 2)  # COINIT_APARTMENTTHREADED
        if initialized < 0 and initialized != RPC_E_CHANGED_MODE:
            return
        try:
            taskbar = ctypes.c_void_p()
            if ole32.CoCreateInstance(ctypes.byref(taskbar_class), None, 1,
                                      ctypes.byref(taskbar_list2), ctypes.byref(taskbar)) < 0:
                return
            methods = ctypes.cast(taskbar, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p))).contents
            release = ctypes.WINFUNCTYPE(wintypes.ULONG, ctypes.c_void_p)(methods[2])
            try:
                initialize = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p)(methods[3])
                if initialize(taskbar) >= 0:
                    mark = ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p,
                                              wintypes.HWND, wintypes.BOOL)(methods[8])
                    mark(taskbar, hwnd, enabled)
            finally:
                release(taskbar)
        finally:
            if initialized >= 0:
                ole32.CoUninitialize()


class FullscreenDialog(QDialog):
    def __init__(self, parent, flags=Qt.Dialog):
        super().__init__(parent, flags)
        self._native_fullscreen = False
        self._fullscreen_update = QTimer(self, singleShot=True, interval=0)
        self._fullscreen_update.timeout.connect(self._sync_fullscreen)

    def showEvent(self, event):
        super().showEvent(event)
        self._fullscreen_update.start()

    def hideEvent(self, event):
        self._fullscreen_update.stop()
        self._release_fullscreen()
        super().hideEvent(event)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() in (QEvent.WindowStateChange, QEvent.ActivationChange) and self.isVisible():
            self._fullscreen_update.start()

    def _sync_fullscreen(self):
        if sys.platform != 'win32' or not self.isVisible():
            return
        if not self.isFullScreen():
            self._release_fullscreen()
            return
        if self.isMinimized():
            return

        hwnd = int(self.winId())
        pinned = bool(self.windowFlags() & Qt.WindowStaysOnTopHint)
        if not self.isActiveWindow() and not pinned:
            if self._native_fullscreen:
                user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0,
                                    SWP_NOACTIVATE | SWP_NOOWNERZORDER | SWP_NOMOVE | SWP_NOSIZE)
            return

        monitor = user32.MonitorFromWindow(hwnd, MONITOR_DEFAULTTONEAREST)
        bounds = MonitorInfo(size=ctypes.sizeof(MonitorInfo))
        if not user32.GetMonitorInfoW(monitor, ctypes.byref(bounds)):
            return
        # Use physical screen coordinates so the app covers the dock at mixed DPI.
        rect = bounds.monitor
        user32.SetWindowPos(hwnd, HWND_TOPMOST, rect.left, rect.top,
                            rect.right - rect.left, rect.bottom - rect.top,
                            SWP_NOACTIVATE | SWP_NOOWNERZORDER)
        if not self._native_fullscreen:
            mark_fullscreen(hwnd, True)
            self._native_fullscreen = True

    def _release_fullscreen(self):
        if self._native_fullscreen:
            hwnd = int(self.winId())
            mark_fullscreen(hwnd, False)
            if not (self.windowFlags() & Qt.WindowStaysOnTopHint):
                user32.SetWindowPos(hwnd, HWND_NOTOPMOST, 0, 0, 0, 0,
                                    SWP_NOACTIVATE | SWP_NOOWNERZORDER | SWP_NOMOVE | SWP_NOSIZE)
            self._native_fullscreen = False
