"""用 ego lite 瀏覽器幫 AI 查資料（App 執行，不是 AI 執行）。

流程：AI 在回答的 JSON 裡列出 "search": ["關鍵字", ...] → App 用 ego 到 Bing 搜尋（嚴格安全搜尋）、
讀前幾個相關公開網頁的文字 → 把結果交給之後發言的 AI。
安全：AI 只能給關鍵字，不能指定網址；腳本只開搜尋結果裡的公開 http(s) 網頁，
擋掉本機、內網、信箱、登入、帳號類頁面。關鍵字以 JSON 字串嵌入，不會變成程式碼。
"""
import collections
import ctypes
import ctypes.wintypes as wt
import glob
import html
import http.client
import ipaddress
import json
import os
import re
import select
import shutil
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import unicodedata
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import syntaxcheck

CREATE_NO_WINDOW = 0x08000000
MARK = "@@EGO_RESULT@@"
MAX_QUERIES_PER_TURN = 2
MAX_QUERIES_AT_ONCE = 4   # 大家同時發言時，一次最多查幾個
MAX_QUERIES_PER_SESSION = 8
MAX_FILL = 4              # 整理結論前，還缺的規格或數字再補查幾個（不算在上面的次數裡）


def find_ego() -> str:
    """找 ego-browser.exe（安裝在 Program Files 或使用者資料夾的 Citro Labs\\ego lite\\Application\\<版本>）。"""
    p = shutil.which("ego-browser")
    if p:
        return p
    roots = [os.environ.get("ProgramW6432", ""), os.environ.get("ProgramFiles", ""),
             os.environ.get("ProgramFiles(x86)", ""), os.environ.get("LOCALAPPDATA", "")]
    found = []
    for r in filter(None, roots):
        found += glob.glob(os.path.join(r, "Citro Labs", "ego lite", "Application", "*", "ego-browser.exe"))
    if not found:   # ego 第一次設定完成後放的位置（App 的 PATH 還沒更新時用）
        found = glob.glob(os.path.join(os.path.expanduser("~"), ".local", "share", "ego", "active_version_dir", "ego-browser.exe"))

    def ver(path):
        try:
            return tuple(int(x) for x in os.path.basename(os.path.dirname(path)).split("."))
        except ValueError:
            return (0,)
    return max(found, key=ver) if found else ""


def available() -> bool:
    return bool(find_ego())


# ---------------- App 叫起來的 ego，工作做完或 App 結束時幫忙關掉；使用者自己打開的、或用過的都不關 ----------------
_ours = {"pid": 0, "busy": 0, "tick": 0, "hits": 0, "tabs": ""}   # App 叫起來的 ego；正在查幾次；上次看到的操作時間；使用者在 ego 裡操作了幾次；剛叫起來時使用者的分頁
_ego_lock = threading.Lock()   # 正在關時又要查：等它關完再叫起來；正在叫起來時 App 要結束：等它起來再關
_USED = 3   # 每 2 秒看一次，有 3 次正在操作 ego 就算用過。ego 被叫起來時會自己跳到最前面，切回 App 的那一兩下不算
TABS = """const tabs = JSON.stringify((await listTaskSpaces()).filter((s) => s.ownership === "user" || !String(s.name).startsWith("AI協作討論室")).map((s) => [s.id, s.ownership, s.recentTabTitles]));
"""
CLOSE = TABS + """if (tabs === %s) { const t = await createTaskSpace("AI協作討論室 關閉"); try { await t.cdp("Browser.close"); } catch {} }"""   # 分頁變了：使用者或別的 AI 工具用過，不關


class _Proc(ctypes.Structure):
    _fields_ = [("size", wt.DWORD), ("_1", wt.DWORD), ("pid", wt.DWORD), ("_2", ctypes.c_size_t), ("_3", wt.DWORD), ("_4", wt.DWORD),
                ("parent", wt.DWORD), ("_5", wt.LONG), ("_6", wt.DWORD), ("name", wt.WCHAR * 260)]


class _Input(ctypes.Structure):
    _fields_ = [("size", wt.UINT), ("tick", wt.DWORD)]


_k32, _u32 = ctypes.WinDLL("kernel32"), ctypes.WinDLL("user32")
_k32.CreateToolhelp32Snapshot.restype = _u32.GetForegroundWindow.restype = wt.HANDLE
_k32.Process32FirstW.argtypes = _k32.Process32NextW.argtypes = [wt.HANDLE, ctypes.POINTER(_Proc)]
_k32.CloseHandle.argtypes = [wt.HANDLE]
_u32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]


def _ego_pid():
    """正在跑的 ego 主程式（ego.exe 裡，不是由另一個 ego.exe 開的那個）；沒有就是 0。"""
    snap, p, found = _k32.CreateToolhelp32Snapshot(2, 0), _Proc(size=ctypes.sizeof(_Proc)), {}
    more = _k32.Process32FirstW(snap, ctypes.byref(p))
    while more:
        if p.name.lower() == "ego.exe":
            found[p.pid] = p.parent
        more = _k32.Process32NextW(snap, ctypes.byref(p))
    _k32.CloseHandle(snap)
    return next((pid for pid, up in found.items() if up not in found), 0)


def _front():
    """→ (最前面的視窗是哪個程式, 使用者最後一次動滑鼠或鍵盤的時間)"""
    pid, last = wt.DWORD(), _Input(size=ctypes.sizeof(_Input))
    _u32.GetWindowThreadProcessId(_u32.GetForegroundWindow(), ctypes.byref(pid))
    _u32.GetLastInputInfo(ctypes.byref(last))
    return pid.value, last.tick


def watch_ego():
    """App 開著時每 2 秒叫一次：看使用者有沒有在用 App 叫起來的 ego。"""
    if not _ours["pid"]:
        return
    pid, tick = _front()
    if pid == _ours["pid"] and tick != _ours["tick"] and not _ours["busy"]:
        _ours["hits"] += 1
    _ours["tick"] = tick


def close_ego():
    """工作都做完、或 App 要結束了：ego 是 App 叫起來的、還是同一個、使用者沒用過，才關。只試一次，沒關就留給使用者。"""
    with _ego_lock:
        pid, _ours["pid"] = _ours["pid"], 0
        if pid and _ours["tabs"] and _ours["hits"] < _USED and _ego_pid() == pid:
            _node(CLOSE % json.dumps(_ours["tabs"]))   # 關不掉就留著，不能強制結束：使用者的分頁會不見
            for _ in range(50):   # 等它真的結束，下一次查資料才會重新叫起來
                if _ego_pid() != pid:
                    break
                time.sleep(0.1)


def _remember():
    """ego 是 App 叫起來的：記住是哪一個、使用者有哪些分頁（ego 還沒開的話會順便叫起來）。"""
    m = re.search(r"^TABS(.*)$", _node(TABS + 'console.log("TABS" + tabs);', 30), re.M)
    _ours.update(pid=_ego_pid(), hits=0, tabs=m.group(1).strip() if m else "")


def _node(script, timeout=8):
    try:
        r = subprocess.run([find_ego(), "nodejs"], input=script, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, creationflags=CREATE_NO_WINDOW)
        return r.stdout + r.stderr   # ego 的 console.log 會印在 stderr
    except (OSError, subprocess.SubprocessError):
        return ""


def _script_path():
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    for c in (os.path.join(base, "ego_search.mjs"), os.path.join(base, "app", "ego_search.mjs"),
              os.path.join(os.path.dirname(os.path.abspath(__file__)), "ego_search.mjs")):
        if os.path.exists(c):
            return c
    raise RuntimeError("找不到 ego_search.mjs")


def clean_queries(qs, limit=MAX_QUERIES_PER_TURN):
    """AI 給的關鍵字：只收字串、去掉換行與網址、限制長度與數量、去重。"""
    out = []
    for q in qs if isinstance(qs, list) else []:
        q = " ".join(str(q or "").split())[:120]
        if not q or q.lower().startswith(("http://", "https://", "file:", "javascript:")) or q in out:
            continue
        out.append(q)
        if len(out) >= limit:
            break
    return out


def _tokens(s):
    """比對用的詞：英文數字一個字一組（B14WFK-897TW 是兩組），中文兩個字一組。"""
    return {w[i:i + 2] if w[0] > "\u2fff" else w for w in re.findall(r"[a-z0-9][a-z0-9.+#]*|[\u3040-\u30ff\u3400-\u9fff]+", unicodedata.normalize("NFKC", s).lower())
            for i in (range(max(1, len(w) - 1)) if w[0] > "\u2fff" else (0,)) if len(w) > 1}


def pick(text, q, size):
    """網頁太長：只留跟關鍵字有關的幾段，照原本的順序，中間略過的寫「…」。
    愈少出現的詞愈重要：每一行都有的品牌名、選單和「別人也看了」不會把型號、規格擠掉。"""
    if len(text) <= size:
        return text
    rows = [x for line in text.splitlines() for x in re.findall(r".{1,300}(?:[。！？；，、\s]|$)|.{1,300}", line) if x.strip()]
    want = _tokens(q)
    has = [_tokens(x) & want for x in rows]
    count = collections.Counter(w for x in has for w in x)
    own = [sum(1 / count[w] for w in x) for x in has]
    # 旁邊幾行一起留：價格常寫在品名下面幾行，標題寫在內容上面一行
    score = [max(own[k] * (.7 ** (i - k) if k <= i else .5) for k in range(max(0, i - 3), min(len(rows), i + 2))) for i in range(len(rows))]
    first = {}
    for i, x in enumerate(rows):
        if first.setdefault(x.strip(), i) != i:   # 選單、規格表常整段重複：沒出現過的先留
            score[i] /= 2
    keep, room = set(), size
    for i in sorted(range(len(rows)), key=lambda i: (-score[i], first[rows[i].strip()] != i, not re.search(r"\d", rows[i]), i)):
        if len(rows[i]) + 3 <= room:
            keep.add(i)
            room -= len(rows[i]) + 3   # 換行和「…」
    return "\n".join(("…\n" if i and i - 1 not in keep else "") + rows[i] for i in sorted(keep))


def search(queries, space="AI協作討論室查資料", per_query=2, chars=6000, timeout=180):
    """回傳 {"ok", "results": [{"q", "hits": [{"title","url","snippet","text"}]}], "error"}。"""
    exe = find_ego()
    if not exe:
        return {"ok": False, "error": "找不到 ego lite（請先安裝 ego lite 並完成首次設定）", "results": []}
    queries = clean_queries(queries, MAX_QUERIES_PER_SESSION)
    if not queries:
        return {"ok": True, "results": []}
    job = {"queries": queries, "space": space[:60], "per_query": max(1, min(int(per_query), 3)),
           "chars": 30000}
    with open(_script_path(), encoding="utf-8") as f:
        body = f.read()
    script = f"const job = {json.dumps(job, ensure_ascii=True)};\n" + body
    with _ego_lock:
        fresh = not _ego_pid()   # 現在沒開：等一下出現的就是 App 叫起來的
        _ours["busy"] += 1
        if fresh:
            _remember()   # 先記住再查：查到一半 App 就結束，也知道要關
    try:
        r = subprocess.run([exe, "nodejs"], input=script, capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout, creationflags=CREATE_NO_WINDOW)
    except subprocess.TimeoutExpired:
        return {"ok": False, "error": "ego 查資料逾時", "results": []}
    finally:
        _ours["busy"] -= 1
        with _ego_lock:
            if fresh and _ours["pid"] and _ego_pid() == _ours["pid"]:   # 剛叫起來時分頁可能還沒載完，再記一次；已經關掉的不能又叫起來
                _remember()
    out = (r.stdout or "") + (r.stderr or "")
    a = out.find(MARK)
    b = out.find(MARK, a + len(MARK)) if a >= 0 else -1
    if a < 0 and "takeOverTaskSpace" in out:   # ego 規定：使用者停止或接手之後，不能自己再試
        return {"ok": False, "error": "ego 查資料的分頁被停止或改由你操作了（例如按了停止、點了那個分頁）。AI 查資料時，請先不要動那個分頁", "results": []}
    if a < 0 or b < 0:
        return {"ok": False, "error": f"ego 沒有回傳結果：{out.strip()[-300:]}", "results": []}
    try:
        j = json.loads(out[a + len(MARK):b])
    except json.JSONDecodeError:
        return {"ok": False, "error": "ego 回傳格式不對", "results": []}
    if not isinstance(j, dict):
        return {"ok": False, "error": "ego 回傳格式不對", "results": []}
    for x in j.get("results") or []:
        for h in x.get("hits") or []:
            h["text"] = pick(h.get("text") or "", f"{x.get('q')}", chars)
    return j


# ---------------- 核對 AI 引用的網頁：AI 內建的搜尋在它們的伺服器上跑，App 看不到 → 自己打開它引用的網址，比對原文 ----------------
# 網址是 AI 給的，不能相信：只連公開網路的 80 / 443，每次轉址都重新檢查；不帶 cookie；內容只拿來比對，不交給 AI
MAX_PAGE, MAX_URL, PAGE_SECS = 3_000_000, 200, 12
THIN, MAX_RUNS, RUNS = 500, 8, ((3000, 25), (8000, 45))   # 看得到的字比這還少就用瀏覽器跑；一次最多跑幾頁；每次給網頁多少毫秒、最多等幾秒（實測第一次大約四成是空的，久一點就有）
_pages, _pages_lock = {}, threading.Lock()   # 網址 -> (時間, 結果)；好幾個 AI 會同時核對
_HIDE = re.compile(r"<(script|style|noscript)\b", re.I)
_SHOW = {k: re.compile(rf"</{k}\s*>", re.I) for k in ("script", "style", "noscript")}


def _visible(text):
    """網頁上看得到的文字。每一步都只往前走一次：網頁內容不能相信，有的寫法會讓一條正規表示式跑上好幾個小時。"""
    out, i = [], 0
    while m := _HIDE.search(text, i):
        out.append(text[i:m.start()])
        end = _SHOW[m[1].lower()].search(text, m.end())
        if not end:   # 沒有關的標籤：後面都不算看得到的
            break
        i = end.end()
    else:
        out.append(text[i:])
    return _plain(re.sub(r"<[^<>]*>", " ", " ".join(out)))


def _plain(text):
    return re.sub(r"[\s\0]+", " ", html.unescape(text))   # 攻略網頁真的夾過 NUL，交給 AI 時整場會停掉


def _connect(address, timeout=None, source=None):
    host, port = address
    if port not in (80, 443):
        raise OSError("只能連 80 或 443")
    ips = [x[4][0] for x in socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)]
    if not ips or not all(ipaddress.ip_address(i).is_global for i in ips):
        raise OSError("不是公開網路的網址")
    return socket.create_connection((ips[0], port), timeout)   # 直接連檢查過的位址：再查一次可能拿到不同的結果


def _safe(cls):
    def make(*a, **k):
        c = cls(*a, **k)
        c._create_connection = _connect
        return c
    return make


class _Http(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_safe(http.client.HTTPConnection), req)


class _Https(urllib.request.HTTPSHandler):
    def https_open(self, req):
        return self.do_open(_safe(http.client.HTTPSConnection), req)


class _Redirect(urllib.request.HTTPRedirectHandler):
    def http_error_302(self, req, fp, code, msg, headers):
        fp.read = lambda *a: b""   # 轉址頁的內容用不到：原本會整份讀完，對方可以塞好幾百 MB
        return super().http_error_302(req, fp, code, msg, headers)
    http_error_301 = http_error_303 = http_error_307 = http_error_308 = http_error_302


_JUMP = re.compile(r"https://vertexaisearch\.cloud\.google\.com/grounding-api-redirect/[\w=-]{1,2000}")   # Gemini 的來源都是這種 Google 轉址
_moved = {}   # 轉址 -> 真正的網址


def real(url):
    """Gemini 給的轉址 → 真正的網址；還不知道轉到哪裡就是空的：不能把轉址當成另一個獨立的網站。"""
    return _moved.get(url, "") if _JUMP.match(url or "") else url


def native(src, url):
    """網頁自己標的繁體中文版網址；沒有就是空的。名稱是中文的才對得上清單，只認同一個網站。"""
    got = {k.lower(): html.unescape(u) for k, u in re.findall(r"""(?i)<link[^>]{0,200}?hreflang=["'](zh-[a-z]+)["'][^>]{0,60}?href=["'](https://[^"'<>\s]{4,300})["']""", src)}
    return next((got[k] for k in ("zh-tw", "zh-hant", "zh-hk") if k in got and urllib.parse.urlparse(got[k]).netloc == urllib.parse.urlparse(url).netloc and got[k] != url), "")


def dated(src):
    """網頁自己標的最後更新日期「2024-08-24」；沒有標就是空的。src：open_pages 給的原始碼。"""
    got = re.findall(r"(dateModified|modified_time|datePublished|published_time)\W{1,30}(20\d\d-[01]\d-[0-3]\d)", src)
    return max((d for k, d in got if "odified" in k), default=max((d for _, d in got), default=""))


def _open_page(url):
    """→ (看得到的文字, 整份原始碼)；打不開、不是網頁就回傳 None。"""
    try:
        u = urllib.parse.urlsplit(url)
        # 太長的網址不開：AI 可能被網頁裡的文字誘導，把你的內容塞進網址送出去
        if u.scheme not in ("http", "https") or u.username or not u.hostname or len(urllib.parse.unquote(url)) > MAX_URL and not _JUMP.fullmatch(url):
            return None
        url = urllib.parse.quote(url, safe="%/:=&?~#+!$,;'@()*[]")
        op = urllib.request.OpenerDirector()   # 不用 build_opener：它會加上 file、ftp 和系統代理
        for h in (_Http, _Https, _Redirect, urllib.request.HTTPDefaultErrorHandler, urllib.request.HTTPErrorProcessor):
            op.add_handler(h())
        end, raw = time.time() + PAGE_SECS, b""
        with op.open(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)", "Accept-Language": "zh-TW,zh;q=0.9,en;q=0.8"}), timeout=8) as r:
            if _JUMP.fullmatch(url) and not _JUMP.match(r.geturl()):
                _moved[url] = r.geturl()
            if not re.match(r"text/|application/(xhtml|json|xml)", r.headers.get_content_type()):
                return None
            while len(raw) < MAX_PAGE and time.time() < end:
                part = r.read1(65536)   # 有多少先拿多少：等湊滿的話，很慢的網站會讓時間上限失效
                if not part:
                    break
                raw += part
            else:
                part = b"..."   # 太大或太慢，沒有讀完
            cs = r.headers.get_content_charset() or (re.search(rb"charset=[\"']?([\w-]+)", raw[:3000]) or [b"", b"utf-8"])[1].decode()
            cs = {"sjis": "cp932", "x-sjis": "cp932", "ms932": "cp932"}.get(cs.lower(), cs)
            if not re.match(r"utf|iso|windows|cp\d|big5|gb|shift|euc|koi8|latin|us-ascii|ascii|ks_c", cs, re.I):   # punycode 這類編碼解起來極慢，網頁不會真的用
                cs = "utf-8"
        text = raw.decode(cs, "replace")
    except (OSError, ValueError, LookupError, http.client.HTTPException):
        return None
    see, src = _visible(text), _plain(re.sub(r"\\u([0-9a-fA-F]{4})", lambda m: chr(int(m[1], 16)), text))
    return ("", f"{see}\n{src}") if part else (see, src)   # 沒讀完：找得到原文照樣算，找不到也不能說 AI 造假（gate 看第一個夠不夠長）


class _Tunnel(socketserver.StreamRequestHandler):
    """瀏覽器的每一條連線都從這裡出去，用同一套檢查：網頁裡的程式也連不到這台電腦和家裡的網路。"""
    timeout = 20

    def handle(self):
        try:
            verb, to, _ = self.rfile.readline(4000).decode("latin-1").split(" ", 2)
            while self.rfile.readline(8000).strip():
                pass
            host, _, port = to.rpartition(":")
            if verb != "CONNECT":   # shortcut: 只走 https，真的遇到 http 又要跑程式的網站再加
                raise OSError("只能連 https")
            up = _connect((host.strip("[]"), int(port)), 8)
        except (OSError, ValueError):
            self.wfile.write(b"HTTP/1.1 403 Forbidden\r\n\r\n")
            return
        self.wfile.write(b"HTTP/1.1 200 OK\r\n\r\n")
        with up:
            try:
                while ready := select.select([self.connection, up], [], [], 20)[0]:
                    for s in ready:
                        data = s.recv(65536)
                        if not data:
                            return
                        (up if s is self.connection else self.connection).sendall(data)
            except OSError:
                pass


class _Tunnels(socketserver.ThreadingTCPServer):
    daemon_threads = True

    def handle_error(self, *_):   # 瀏覽器關掉時連線會斷，是正常的
        pass


def _run_page(url):
    """先快快打開，還是空的才多等一下再開一次 → 內容比較多的那次。"""
    best = ""
    for ms, secs in RUNS:
        best = max(best, _run_once(url, ms, secs), key=lambda x: len(_visible(x)))
        if len(_visible(best)) >= THIN:
            break
    return best


def _run_once(url, ms, secs):
    """用電腦裡的瀏覽器打開要跑程式才有內容的網頁 → 跑完以後的原始碼；不行就是空的。每次都用全新的空白設定，沒有任何登入。"""
    exe = syntaxcheck.find_browser("edge") or syntaxcheck.find_browser("chrome")
    if not exe or not url.startswith("https://"):
        return ""
    work = tempfile.mkdtemp(prefix="page_")
    with _Tunnels(("127.0.0.1", 0), _Tunnel) as srv:
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            return subprocess.run([exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-background-networking", "--disable-sync", "--mute-audio",
                                   "--deny-permission-prompts", "--blink-settings=imagesEnabled=false", f"--proxy-server=http://127.0.0.1:{srv.server_address[1]}", "--proxy-bypass-list=<-loopback>",
                                   "--force-webrtc-ip-handling-policy=disable_non_proxied_udp", f"--user-data-dir={os.path.join(work, 'profile')}", f"--virtual-time-budget={ms}", "--dump-dom", url],
                                  capture_output=True, timeout=secs, creationflags=CREATE_NO_WINDOW, stdin=subprocess.DEVNULL).stdout.decode("utf-8", "replace")[:MAX_PAGE]
        except (subprocess.TimeoutExpired, OSError):
            return ""
        finally:
            srv.shutdown()
            shutil.rmtree(work, ignore_errors=True)


def open_pages(urls):
    """同時打開幾個網址 → {網址: _open_page 的結果}。10 分鐘內開過的不再開一次。"""
    urls, now = list(dict.fromkeys(urls)), time.time()
    with _pages_lock:
        for k in [k for k, (t, _) in _pages.items() if now - t > 600]:
            del _pages[k]
        got = {u: _pages[u][1] for u in urls if u in _pages}
    rest, runs = [u for u in urls if u not in got], MAX_RUNS
    while rest:   # 一次 8 個：太多一起開，後面的會因為搶不到時間被當成打不開
        todo, rest = rest[:8], rest[8:]
        done, end = {}, time.time() + PAGE_SECS + 8
        ts = [threading.Thread(target=lambda u=u: done.update({u: _open_page(u)}), daemon=True) for u in todo]
        for t in ts:
            t.start()
        for t in ts:   # 故意一個字一個字慢慢回的網站：時間到就不等了，當成打不開
            t.join(max(0, end - time.time()))
        new = {u: done.get(u) for u in todo}
        thin = [u for u, x in new.items() if x and x[0] and len(x[0]) < THIN and "<script" in x[1]][:max(0, runs)]   # 內容是網頁裡的程式另外載入的
        runs -= len(thin)
        if thin:
            with ThreadPoolExecutor(3) as ex:
                for u, src in zip(thin, ex.map(_run_page, thin)):
                    if len(see := _visible(src)) > len(new[u][0]):
                        new[u] = see, _plain(src)
        with _pages_lock:
            _pages.update({u: (now, x) for u, x in new.items() if x})   # 打不開的不記：有的網站斷線幾十秒就好了
        got.update(new)
    return got


if __name__ == "__main__":   # 手動測試：python websearch.py 關鍵字
    print(json.dumps(search(sys.argv[1:] or ["Python 最新版本"]), ensure_ascii=False, indent=1)[:3000])
