"""手機連線：手機 App 經過 Tailscale（只有使用者自己的裝置連得到的加密網路）連回這台電腦。
這裡管開關、配對、哪些手機可以連、手機能做哪些事；網路入口是 main.PhoneHandler，跟電腦視窗用的入口分開。"""
import hashlib
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time

import devmode
import storage

PATH = os.path.join(storage.APP_DIR, "phones.json")
OWN = os.path.join(storage.APP_DIR, "phone-settings.json")   # 每支手機自己的設定和主畫面選項，跟配對資料分開放
PORT = 8443   # 對手機開的連接埠：不用 443，不會蓋掉使用者自己的 Tailscale 設定
CODE_LIFE, CODE_TRIES = 900, 5   # 15 分鐘：掃碼後還要下載、安裝 App
APK, APK_NAME = 14, "1.0"   # 附在 ui 裡的手機版是第幾版（跟 phone/AndroidManifest.xml 的 versionCode、versionName 一樣）：手機連上後發現比較新，就自動更新
RUN = secrets.token_hex(4)   # 每次開 App 都不一樣：手機看到變了，就重新載入畫面
_lock = threading.Lock()
_now = {"port": 0, "host": "", "state": "off", "note": "", "url": "", "at": 0.0, "busy": False, "code": "", "until": 0.0, "tries": 0, "seen": {}, "near": False, "who": ""}

# 手機能做的事只有這些，沒列出來的一律不行：登入登出、規則檔、開發者模式、刪除、還原、會在電腦上跳視窗的都不放
GET = {"/api/state", "/api/ai-info", "/api/debates", "/api/pic"}
POST = {"/api/beat", "/api/convert", "/api/debate", "/api/settings", "/api/prefs", "/api/test-ai", "/api/unpair"}
ACTS = {"rerun", "stop", "pause", "quota", "answer", "say", "add-quota", "code", "doc", "reload", "resume", "retry", "drop", "feedback", "redo-data", "extend", "unarchive", "pick"}


def allowed(method, path) -> bool:
    p = path.split("/")
    if method == "GET":
        return path in GET or (len(p) == 4 and path.startswith("/api/debate/"))
    return path in POST or (len(p) == 5 and path.startswith("/api/debate/") and p[4] in ACTS)


# ---------- 開關和已配對的手機 ----------
def _load() -> dict:
    try:
        with storage._retry(lambda: open(PATH, encoding="utf-8")) as f:   # 防毒或備份正在讀時會暫時打不開，不能當成一支手機都沒有
            d = json.load(f)
        return {"on": bool(d["on"]), "phones": [p for p in d["phones"] if isinstance(p, dict) and p.get("hash")]}
    except (OSError, ValueError, KeyError, TypeError):
        return {"on": False, "phones": []}   # 讀不到就當成關閉：寧可重新配對，也不能放行


def _save(d) -> None:
    with open(PATH + ".tmp", "w", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(PATH + ".tmp", PATH)


def _hash(token) -> str:
    return hashlib.sha256(str(token).encode()).hexdigest()


def is_on() -> bool:
    return _now["state"] != "off"


def check(token) -> bool:
    """這把鑰匙是不是已配對的手機。電腦只存雜湊，檔案被看到也變不回鑰匙。"""
    h = _hash(token)
    for p in _load()["phones"] if token and is_on() else ():
        if secrets.compare_digest(p["hash"], h):
            _now["seen"][p["id"]] = time.time()
            return True
    return False


def new_code() -> None:
    with _lock:
        _now.update(code=f"{secrets.randbelow(10 ** 8):08d}", until=time.time() + CODE_LIFE, tries=0)


def pair(code, name) -> str:
    """配對碼對了 → 給這支手機一把專用鑰匙。配對碼只能用一次，錯 5 次或過 15 分鐘就作廢。"""
    with _lock:
        if not is_on() or not _now["code"] or time.time() > _now["until"]:
            raise ValueError("配對碼已經失效。請在電腦的「設定 → 手機連線」按「配對新手機」，拿一組新的")
        if not secrets.compare_digest(re.sub(r"\D", "", str(code)).encode(), _now["code"].encode()):
            _now["tries"] += 1
            if _now["tries"] >= CODE_TRIES:
                _now["code"] = ""
                raise ValueError("配對碼錯太多次，已經作廢。請在電腦上拿一組新的")
            raise ValueError("配對碼不對，請再看一次電腦上的數字")
        _now["code"] = ""
        d, token = _load(), secrets.token_urlsafe(32)
        d["phones"].append({"id": secrets.token_hex(4), "name": re.sub(r"\s+", " ", str(name)).strip()[:40] or "手機", "hash": _hash(token), "added": time.time()})
        _save(d)
        return token


def remove(pid) -> None:
    with _lock:
        d = _load()
        d["phones"] = [p for p in d["phones"] if p["id"] != pid]
        _save(d)
    keep(pid)


def unpair(token) -> None:
    """手機自己解除綁定：只能移除自己。"""
    h = _hash(token)
    for p in _load()["phones"]:
        if p["hash"] == h:
            remove(p["id"])


# ---------- 每支手機自己記住的設定（set）和主畫面選項（prefs）----------
_rev = {}   # 手機 -> 收到的最新版本號：兩個存檔順序顛倒時，舊的不能蓋掉新的


def pid(token) -> str:
    h = _hash(token)
    return next((p["id"] for p in _load()["phones"] if p["hash"] == h), "")


def _own_all() -> dict:
    try:
        with storage._retry(lambda: open(OWN, encoding="utf-8")) as f:
            d = json.load(f)
        return {k: v for k, v in d.items() if isinstance(v, dict)}
    except (FileNotFoundError, ValueError, AttributeError):
        return {}


def own(who) -> dict:
    """這支手機自己的設定。第一次連上時先照電腦現在的抄一份，之後各改各的。"""
    got = _own_all().get(who)
    if not got:
        cfg = storage.load_config()
        got = keep(who, set={k: cfg[k] for k in storage.DEVICE_KEYS}, prefs=storage.load_prefs())
    return {"set": got.get("set") or {}, "prefs": storage.clean_prefs(got.get("prefs"))}


def keep(who, rev=None, **new) -> dict:
    """記住這支手機的 set 或 prefs；什麼都沒給 = 手機移除了，刪掉。"""
    with _lock:
        d = _own_all()
        if rev is not None:
            if rev <= _rev.get(who, 0):
                return d.get(who) or {}
            _rev[who] = rev
        if new:
            d[who] = {**(d.get(who) or {}), **new}
        elif d.pop(who, None) is None:
            return {}
        with open(OWN + ".tmp", "w", encoding="utf-8") as f:
            json.dump(d, f, ensure_ascii=False)
        storage._retry(lambda: os.replace(OWN + ".tmp", OWN))
        return d.get(who) or {}


# ---------- 對外的位置：由 Tailscale 轉進來，這個 App 自己不對外開連接埠 ----------
def _exe() -> str:
    p = shutil.which("tailscale") or os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), "Tailscale", "tailscale.exe")
    return p if os.path.isfile(p) else ""


def _ts(*args, timeout=20):
    """跑 tailscale 指令，回傳 (成功, 輸出)。它在等使用者到網頁上同意時不會結束，時間到就把目前的輸出拿回來。"""
    try:
        r = subprocess.run([_exe(), *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, timeout=timeout,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        return r.returncode == 0, r.stdout.decode("utf-8", "replace")
    except subprocess.TimeoutExpired as e:
        return False, (e.stdout or b"").decode("utf-8", "replace")
    except OSError as e:
        return False, str(e)


def _connect() -> dict:
    """看 Tailscale 準備好了沒，好了就把手機入口接上去。回傳要顯示的狀態。"""
    if not _exe():
        return {"state": "missing", "note": "這台電腦還沒有 Tailscale。先安裝，再登入你自己的帳號（免費）。", "url": "https://tailscale.com/download/windows"}
    ok, out = _ts("status", "--json")
    try:
        st = json.loads(out)
    except ValueError:
        return {"state": "error", "note": "問不到 Tailscale 的狀態。請確認右下角工作列的 Tailscale 有在執行。"}
    if st.get("BackendState") != "Running":
        return {"state": "login", "note": "Tailscale 還沒連線。請登入並連線（也可以按右下角工作列的 Tailscale 圖示）。",
                "url": str(st.get("AuthURL") or "") or "https://login.tailscale.com/admin/machines"}
    host = str((st.get("Self") or {}).get("DNSName") or "").rstrip(".").lower()
    if not host:
        return {"state": "error", "note": "Tailscale 沒有給這台電腦網址。請到 Tailscale 後台的 DNS 頁面開啟 MagicDNS。", "url": "https://login.tailscale.com/admin/dns"}
    ok, out = _ts("serve", "--bg", f"--https={PORT}", f"http://127.0.0.1:{_now['port']}")
    if not ok:
        url = re.search(r"https://login\.tailscale\.com/\S+", out)
        return {"state": "consent", "note": "還差一步：到 Tailscale 網頁同意開啟這個功能（只要一次）。", "url": url[0]} if url else \
            {"state": "error", "note": "Tailscale 沒有接上：" + (" ".join(out.split())[:200] or "沒有回應")}
    # 手機沒有登入同一個 Tailscale 帳號、或沒打開連線時，掃配對的 QR 只會打不開：先讓畫面教使用者做這一步
    near = any(p.get("OS") == "android" and p.get("Online") for p in (st.get("Peer") or {}).values())
    who = str(((st.get("User") or {}).get(str(st["Self"].get("UserID"))) or {}).get("LoginName") or "")
    return {"state": "ready", "host": host, "note": "", "near": near, "who": who}


def _refresh() -> None:
    try:
        got = _connect()
    except Exception as e:   # 背景執行緒：出錯要說出來，不能一直停在「連線中」
        got = {"state": "error", "note": f"{type(e).__name__}: {e}"}
    with _lock:
        _now["busy"] = False
        off = not is_on()
        if not off:   # 等的時候使用者可能已經關掉
            _now.update({"host": "", "url": "", **got})
    if off:
        _ts("serve", f"--https={PORT}", "off", timeout=8)


def refresh(max_age=5) -> None:
    """還沒接好就在背景再試：使用者裝好、登入好之後，畫面會自己變成可以用。"""
    with _lock:
        if not is_on() or _now["busy"] or time.time() - _now["at"] < max_age:
            return
        _now.update(busy=True, at=time.time())
    threading.Thread(target=_refresh, daemon=True).start()


def start(port) -> None:
    _now.update(port=port, state="starting", at=0.0)
    d = _load()
    if not d["on"]:
        _save({**d, "on": True})
    refresh(0)


def stop(forget=True) -> None:
    """關掉手機入口。forget=False：只是 App 要結束，下次開 App 再自動打開。"""
    was = _now["state"]
    _now.update(state="off", host="", code="", note="", url="")
    if forget:
        with _lock:
            _save({**_load(), "on": False})
    if was == "ready":
        _ts("serve", f"--https={PORT}", "off", timeout=8)


def wanted() -> bool:
    return _load()["on"]


def status() -> dict:
    """給電腦的設定畫面看。"""
    if _now["state"] != "ready":
        refresh()
    elif time.time() > _now["until"] and _now["tries"] < CODE_TRIES and not _load()["phones"]:
        new_code()   # 還沒有任何手機：接好就直接給代碼，不用再按一次。錯太多次作廢的不自動換，要使用者自己按
    if _now["state"] == "ready" and _now["code"] and not _now["near"]:
        refresh()   # 等手機加入 Tailscale
    left = max(0, round(_now["until"] - time.time())) if _now["code"] else 0
    return {"on": is_on(), "state": _now["state"], "note": _now["note"], "url": _now["url"], "host": _now["host"],
            "code": _now["code"] if left else "", "left": left, "near": _now["near"], "who": _now["who"],
            "phones": [{"id": p["id"], "name": p["name"], "added": p.get("added", 0), "seen": _now["seen"].get(p["id"], 0)} for p in _load()["phones"]]}


def host_ok(host) -> bool:
    return bool(_now["host"]) and host.lower() == f"{_now['host']}:{PORT}"


def origin_ok(origin) -> bool:
    return not origin or origin.lower() == f"https://{_now['host']}:{PORT}"


# ---------- 手機送來的內容 ----------
def _key(p) -> str:
    return os.path.normcase(os.path.realpath(p))


def _own(p) -> bool:
    return devmode.is_app_source(p) or devmode.holds_app_source(p)


def folders(rows) -> list:
    """手機可以選的專案資料夾：只有在電腦上用過、現在還在的。App 自己的程式碼不算。"""
    seen, out = set(), []
    for r in rows:
        p = r.get("folder") or ""
        if p and _key(p) not in seen:
            seen.add(_key(p))
            if os.path.isdir(p) and not _own(p):
                out.append(p)
    return out


def clean(body, rows) -> dict:
    """手機不能指定電腦上的任何位置：檔案只能從手機上傳內容，資料夾只能選用過的。"""
    if not isinstance(body, dict):
        raise ValueError("格式不對")
    for f in body.get("files") or []:
        if not isinstance(f, dict) or f.get("path"):
            raise ValueError("手機只能附加手機裡的檔案")
    if body.get("folder"):
        want = _key(str(body["folder"]))
        body["folder"] = next((p for p in folders(rows) if _key(p) == want), None)
        if not body["folder"]:
            raise ValueError("手機只能用電腦上已經用過的專案資料夾")
    return body


def trim(cfg) -> dict:
    """給手機看的設定：拿掉電腦上的路徑和網址，開發者模式一律當成關閉。"""
    return {**{k: v for k, v in cfg.items() if not k.endswith(("_path", "_base_url"))}, "dev": False, "dev_source": "", "remote": True, "apk": APK, "apk_name": APK_NAME, "run": RUN}
