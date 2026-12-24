"""開發者模式：用密碼開啟（只在這次開 App 期間有效），開啟後可以讓 AI 們修改 App 自己的程式碼。

安全設計：
- 密碼不以明文存在程式裡，只存 PBKDF2 雜湊；輸錯太多次會暫時鎖住。
- 修改 App 前先把整個 app 資料夾打包備份（zip），改壞了可以還原。
- 改完自動檢查：所有 Python 檔能不能編譯、有沒有未定義的名稱，網頁檔的語法。
- 重新打包由你按按鈕：App 先關掉，背景打包；打包失敗會自動換回原本的版本。
"""
import hashlib
import hmac
import os
import subprocess
import sys
import threading
import time
import zipfile

import storage
import syntaxcheck

CREATE_NO_WINDOW = 0x08000000
CREATE_NEW_PROCESS_GROUP = 0x00000200

_SALT = bytes.fromhex("babc551ed0c9525dfd08d312e0a78e7f")
_HASH = bytes.fromhex("15d85818ab024e52e01a0d5c95b66214c597d380bd50a94dfdb851c448e17aea")
_ITER = 1_000_000   # 安裝檔會給別人：讓人就算拿到雜湊，也要花很久才猜得出來
MAX_TRIES, LOCK_SECS = 5, 60

STATE = {"on": False}
_lock = threading.Lock()
_fails = []   # 最近輸錯的時間


def unlock(password: str) -> bool:
    with _lock:
        now = time.time()
        _fails[:] = [t for t in _fails if now - t < LOCK_SECS]
        if len(_fails) >= MAX_TRIES:
            raise ValueError(f"密碼錯太多次，請 {int(LOCK_SECS - (now - _fails[0])) + 1} 秒後再試")
        ok = hmac.compare_digest(hashlib.pbkdf2_hmac("sha256", str(password or "").encode(), _SALT, _ITER), _HASH)
        if not ok:
            _fails.append(now)
            return False
        _fails.clear()
        STATE["on"] = True
        return True


def lock():
    STATE["on"] = False


def is_on() -> bool:
    return bool(STATE["on"])


def project_root() -> str:
    """找 App 的原始碼專案資料夾（有 build.ps1 和 app\\main.py 的那層）。找不到就回傳空字串。"""
    here = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
    cands = [os.path.dirname(os.path.dirname(here)), os.path.dirname(here), here]   # dist\ClaudeMuseArena → 專案；app → 專案
    for c in cands:
        if os.path.isfile(os.path.join(c, "build.ps1")) and os.path.isfile(os.path.join(c, "app", "main.py")):
            return c
    return ""


def source_dir() -> str:
    r = project_root()
    return os.path.join(r, "app") if r else ""


def is_app_source(folder: str) -> bool:
    src = source_dir()
    if not src or not folder:
        return False
    a, root = (os.path.normcase(os.path.realpath(x)) for x in (folder, project_root()))   # realpath：捷徑資料夾指過來的也算
    return a == root or a.startswith(root + os.sep)


def holds_app_source(folder: str) -> bool:
    """選的是 App 專案的上層資料夾：會連 App 自己一起改到，又沒有經過開發者模式。"""
    root = project_root()
    if not root:
        return False
    a, b = (os.path.normcase(os.path.realpath(x)).rstrip(os.sep) + os.sep for x in (folder, root))
    return a != b and b.startswith(a)


def backup(folder: str) -> str:
    """把整個 App 原始碼資料夾打包成 zip（不含 __pycache__），回傳 zip 路徑。"""
    d = os.path.join(storage.APP_DIR, "self_backups")
    os.makedirs(d, exist_ok=True)
    path = os.path.join(d, time.strftime("app-%Y%m%d-%H%M%S.zip"))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for base, dirs, files in os.walk(folder):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            for f in files:
                full = os.path.join(base, f)
                z.write(full, os.path.relpath(full, folder))
    old = sorted(x for x in os.listdir(d) if x.endswith(".zip"))
    for x in old[:-10]:   # 只留最近 10 份
        try:
            os.remove(os.path.join(d, x))
        except OSError:
            pass
    return path


def self_test(folder: str) -> list:
    """檢查 App 原始碼：回傳問題清單（空 = 通過）。"""
    problems, py, web = [], [], []
    for base, dirs, files in os.walk(folder):
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        for f in files:
            rel = os.path.relpath(os.path.join(base, f), folder)
            if f.endswith(".py"):
                py.append(rel)
            elif f.endswith((".js", ".html", ".css")):
                web.append(rel)
    for rel in py:
        try:
            with open(os.path.join(folder, rel), encoding="utf-8") as fh:
                compile(fh.read(), rel, "exec")
        except SyntaxError as e:
            problems.append(f"{rel} 第 {e.lineno} 行：{e.msg}")
        except (OSError, UnicodeDecodeError) as e:
            problems.append(f"{rel}：{e}")
    root = project_root()
    venv_py = os.path.join(root, ".venv", "Scripts", "python.exe") if root else ""
    if venv_py and os.path.isfile(venv_py) and not problems:   # 有 pyflakes 就順便抓「未定義的名稱」等錯誤
        try:
            r = subprocess.run([venv_py, "-m", "pyflakes", "."], cwd=folder, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", timeout=120, creationflags=CREATE_NO_WINDOW,
                               stdin=subprocess.DEVNULL)
            for line in (r.stdout or "").splitlines():
                if any(w in line for w in ("undefined name", "unable to detect undefined", "redefinition of unused")):
                    problems.append(line.strip()[:200])
        except (OSError, subprocess.SubprocessError):
            pass
    try:
        missed = []
        for e in syntaxcheck.check(folder, web, missed) or []:
            problems.append(f"{e['path']} 第 {e.get('line', '?')} 行：{e['msg']}")
        problems += [f"沒有檢查到：{x}" for x in missed]
    except Exception as e:
        problems.append(f"網頁語法沒有檢查完成：{e}")
    return problems[:30]


_REBUILD = r"""
$ErrorActionPreference = 'Continue'
$root = '{root}'; $log = '{log}'; $appPid = {pid}
"開始：$(Get-Date)" | Out-File $log -Encoding utf8
try {{ Wait-Process -Id $appPid -Timeout 60 -ErrorAction SilentlyContinue }} catch {{}}
Start-Sleep 2
$dist = Join-Path $root 'dist\ClaudeMuseArena'; $prev = Join-Path $root 'dist\ClaudeMuseArena_prev'
if (Test-Path $prev) {{ Remove-Item $prev -Recurse -Force }}
# 用改名：整個成功或完全不動。Move-Item 遇到占用的檔案會只搬一半
if (Test-Path $dist) {{ Rename-Item $dist 'ClaudeMuseArena_prev' }}
if (Test-Path $dist) {{   # 資料夾被別的程式占用、搬不走：什麼都不能刪，直接開回原本的版本
  "搬不走原本的版本（資料夾被別的程式占用），沒有打包" | Out-File $log -Append -Encoding utf8
  New-Item -ItemType File (Join-Path '{appdir}' 'rebuild_failed.flag') -Force | Out-Null
  Start-Process (Join-Path $dist 'ClaudeMuseArena.exe'); exit 1
}}
& powershell -NoProfile -ExecutionPolicy Bypass -File (Join-Path $root 'build.ps1') *>> $log
$ok = ($LASTEXITCODE -eq 0) -and (Test-Path (Join-Path $dist 'ClaudeMuseArena.exe'))
if ($ok) {{ "打包成功" | Out-File $log -Append -Encoding utf8; if (Test-Path $prev) {{ Remove-Item $prev -Recurse -Force }} }}
else {{
  "打包失敗，換回原本的版本" | Out-File $log -Append -Encoding utf8
  if (Test-Path $dist) {{ Remove-Item $dist -Recurse -Force }}
  if (Test-Path $prev) {{ Rename-Item $prev 'ClaudeMuseArena' }}
  New-Item -ItemType File (Join-Path '{appdir}' 'rebuild_failed.flag') -Force | Out-Null
}}
Start-Process (Join-Path $dist 'ClaudeMuseArena.exe')
"""


def start_rebuild() -> str:
    """啟動背景打包（等 App 關掉後才開始），回傳紀錄檔路徑。呼叫端接著要讓 App 自己結束。"""
    root = project_root()
    if not root:
        raise ValueError("找不到 App 的原始碼專案資料夾（要有 build.ps1），無法重新打包")
    log = os.path.join(storage.APP_DIR, "rebuild.log")
    q = lambda s: s.replace("'", "''")
    script = _REBUILD.format(root=q(root), log=q(log), pid=os.getpid(), appdir=q(storage.APP_DIR))
    path = os.path.join(storage.APP_DIR, "rebuild.ps1")
    with open(path, "w", encoding="utf-8-sig") as f:
        f.write(script)
    subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-WindowStyle", "Hidden", "-File", path],
                     creationflags=CREATE_NO_WINDOW | CREATE_NEW_PROCESS_GROUP, cwd=root,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
    return log


def take_rebuild_failed() -> bool:
    """上一次重新打包失敗（已換回原本的版本）→ 回傳 True 並清掉記號。"""
    p = os.path.join(storage.APP_DIR, "rebuild_failed.flag")
    if os.path.exists(p):
        try:
            os.remove(p)
        except OSError:
            pass
        return True
    return False
