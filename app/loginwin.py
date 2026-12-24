"""登入時把瀏覽器的登入畫面叫到最前面（登入程式在背景跑，Windows 會讓它開的瀏覽器留在後面）。"""
import ctypes
import ctypes.wintypes as wt
import os
import re
import time

# 只認得這幾家官方網站的登入頁：安裝過程印出來的其他網址不會被自動打開
_LOGIN_URL = re.compile(r"https://([\w-]+\.)*(openai\.com|claude\.(ai|com)|anthropic\.com|google\.com|x\.ai|grok\.com|mistral\.ai|github\.com)/"
                        r"\S*(oauth|authorize|device|login|signin)\S*", re.I)
_BROWSERS = ("chrome.exe", "msedge.exe", "firefox.exe", "brave.exe", "opera.exe", "vivaldi.exe")
_TITLE = re.compile(r"登入|登录|log ?in|sign ?in|authori[sz]e|oauth|device|openai|chatgpt|claude|anthropic|google 帳|google acc|xai|grok|mistral|github|copilot",
                    re.I)
_APP_TITLE = "AI協作討論室"

_u, _k = ctypes.WinDLL("user32"), ctypes.WinDLL("kernel32")
_k.OpenProcess.restype = wt.HANDLE
_k.QueryFullProcessImageNameW.argtypes = [wt.HANDLE, wt.DWORD, wt.LPWSTR, ctypes.POINTER(wt.DWORD)]
_k.CloseHandle.argtypes = [wt.HANDLE]
_EnumProc = ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
for _f in ("IsWindowVisible", "IsIconic", "SetForegroundWindow", "GetWindowTextLengthW"):
    getattr(_u, _f).argtypes = [wt.HWND]


def is_login_url(url) -> bool:
    return bool(_LOGIN_URL.fullmatch(url))


def _exe_of(hwnd) -> str:
    pid = wt.DWORD()
    _u.GetWindowThreadProcessId(wt.HWND(hwnd), ctypes.byref(pid))
    h = _k.OpenProcess(0x1000, False, pid.value)   # 只查程式名稱
    if not h:
        return ""
    try:
        buf, n = ctypes.create_unicode_buffer(1024), wt.DWORD(1024)
        return os.path.basename(buf.value).lower() if _k.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(n)) else ""
    finally:
        _k.CloseHandle(h)


def login_windows():
    """標題像登入頁的瀏覽器視窗 [(視窗, 標題)]，最上層的在前面。"""
    found = []

    def each(hwnd, _):
        n = _u.GetWindowTextLengthW(hwnd)
        if _u.IsWindowVisible(hwnd) and n:
            buf = ctypes.create_unicode_buffer(n + 1)
            _u.GetWindowTextW(wt.HWND(hwnd), buf, n + 1)
            if _APP_TITLE not in buf.value and _TITLE.search(buf.value) and _exe_of(hwnd) in _BROWSERS:
                found.append((hwnd, buf.value))
        return True
    _u.EnumWindows(_EnumProc(each), 0)
    return found


def app_window():
    """App 自己的視窗；沒有就回傳 0。"""
    found = []

    def each(hwnd, _):
        buf = ctypes.create_unicode_buffer(64)
        _u.GetWindowTextW(wt.HWND(hwnd), buf, 64)
        if _u.IsWindowVisible(hwnd) and buf.value.startswith(_APP_TITLE) and _exe_of(hwnd) in ("aidiscuss-window.exe", *_BROWSERS):
            found.append(hwnd)
        return True
    _u.EnumWindows(_EnumProc(each), 0)
    return found[0] if found else 0


def _allow_front():
    """Windows 不讓背景程式搶到最前面；先送一個「什麼都不做」的滑鼠輸入，就能取得許可（PowerToys 也這樣做）。"""
    _u.SendInput(1, (ctypes.c_byte * 40)(), 40)   # 全 0 的 INPUT：滑鼠移動 0
    _u.AllowSetForegroundWindow(wt.DWORD(-1))


def bring_front(hwnd) -> bool:
    _allow_front()
    if _u.IsIconic(hwnd):
        _u.ShowWindow(wt.HWND(hwnd), 9)   # 縮小中 → 還原
    return bool(_u.SetForegroundWindow(hwnd))


def show(url, opens_itself=True, before=(), wait=5):
    """opens_itself：登入程式會自己開瀏覽器 → 等它開好再叫到前面；等不到（或它不會開）就由 App 打開。
    before：按登入之前就有的視窗。平常開著的 ChatGPT、Claude 分頁標題也符合，不能當成登入頁。"""
    end = time.time() + wait
    while opens_itself and time.time() < end:
        time.sleep(0.5)
        new = [w for w in login_windows() if w not in before]
        if new:
            return bring_front(new[0][0])
    _allow_front()
    os.startfile(url)
    return True
