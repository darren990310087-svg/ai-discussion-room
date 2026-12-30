"""AI 做好的網站，由 App 真的用瀏覽器打開檢查：程式錯誤、讀不到的檔案、按鈕按下去會不會出錯、手機寬度會不會超出畫面，再各拍一張圖。
網頁是 AI 寫的，不能相信：瀏覽器用全新的空白設定檔，只看得到專案資料夾裡的檔案，連不到這台電腦和區域網路。"""
import base64
import html
import json
import mimetypes
import os
import re
import shutil
import subprocess
import tempfile
import threading
import urllib.parse
from concurrent.futures import ThreadPoolExecutor
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

from syntaxcheck import CREATE_NO_WINDOW, find_browser

HOST = "arena-site.test"
MAX_SINGLE = 30_000_000   # 合成單一檔案最大多少
MAX_PAGES, SECS, WIDE, TALL, PHONE = 12, 90, 1280, 900, 390
SKIP = {"node_modules", "dist", "build", "venv", "__pycache__", "target", "bin", "obj"}
SERVER = (".py", ".php", ".rb", ".java", ".cs", ".go", ".rs", ".kt", ".jsp", ".vue", ".jsx", ".tsx", ".ts", ".svelte")   # 有這些的要先安裝或啟動，直接打開網頁本來就不會動
# 內部網路和這台電腦的位址都連不到，只剩檢查用的那一個
LOCAL = ("localhost", "*.localhost", "*.local", "127.*", "0.*", "10.*", "192.168.*", "169.254.*", *(f"172.{n}.*" for n in range(16, 32)), "[*]")

# 放進每一頁的檢查程式。按按鈕的那一格只按第一次載入的那一頁；結果用 postMessage 交給外面那一頁
_PROBE = r"""(()=>{const F=window.name;if(!/^arena-/.test(F)||window===top)return;
const send=(k,t)=>top.postMessage({arena:F,k,t:String(t).replace(/\s+/g," ").slice(0,300)},"*");let now="";
const rel=u=>{try{const x=new URL(u,location.href);return x.origin===location.origin?decodeURIComponent(x.pathname.slice(1)):x.href}catch{return u}};
const bad=t=>send("bad",(now?"按「"+now+"」時，":"")+t);
addEventListener("error",e=>{const t=e.target;if(t&&t!==window&&(t.src||t.href))bad("讀不到 "+rel(t.src||t.href));
else bad("程式錯誤："+e.message+(e.filename?"（"+rel(e.filename)+" 第 "+e.lineno+" 行）":""))},true);
addEventListener("unhandledrejection",e=>bad("程式錯誤："+(e.reason&&e.reason.message||e.reason)));
const old=console.error;console.error=(...a)=>{bad("console.error："+a.map(x=>x&&x.message||x).join(" "));old.apply(console,a)};
window.alert=()=>{};window.confirm=()=>false;window.prompt=()=>null;window.print=()=>{};window.open=()=>null;
const local=u=>{try{if(new URL(u,location.href).origin===location.origin)send("fetch",rel(u))}catch{}};
const f0=window.fetch;window.fetch=function(u){local(u&&u.url||u);return f0.apply(this,arguments)};
const x0=XMLHttpRequest.prototype.open;XMLHttpRequest.prototype.open=function(m,u){local(u);return x0.apply(this,arguments)};
const label=b=>((b.innerText||b.getAttribute("aria-label")||b.title||b.value||b.id||b.tagName)+"").trim().slice(0,30);
const wait=ms=>new Promise(r=>setTimeout(r,ms));
addEventListener("load",async()=>{await wait(900);const d=document,b=d.body;
if(F!=="arena-click"){
 if(F==="arena-pc"&&b)top.postMessage({arena:F,k:"text",t:(d.querySelector("main")||b).innerText.slice(0,20000)},"*");
 if(b&&!b.innerText.trim()&&!d.querySelector("img,canvas,svg,video,input,button"))bad("畫面是空白的");
 for(const a of d.querySelectorAll("a[href]")){const u=new URL(a.href,location.href);if(u.origin===location.origin&&(a.getAttribute("href")||"").trim()!=="#")send("link",JSON.stringify([u.pathname,decodeURIComponent(u.hash.slice(1)),u.pathname===location.pathname&&!!u.hash.slice(1)&&!/^#[/!]/.test(u.hash)&&!d.getElementById(decodeURIComponent(u.hash.slice(1)))&&!d.getElementsByName(decodeURIComponent(u.hash.slice(1))).length,label(a)]))}
 const w=d.documentElement.clientWidth,over=d.scrollingElement.scrollWidth-w;
 if(F==="arena-phone"&&over>4&&getComputedStyle(d.documentElement).overflowX!=="hidden"&&(!b||getComputedStyle(b).overflowX!=="hidden")){
  const x=[...d.querySelectorAll("body *")].filter(e=>{const r=e.getBoundingClientRect();return r.width&&r.right>w+4}).pop();
  bad("手機寬度（"+w+"）時畫面左右超出 "+over+" 像素"+(x?"，可能是 <"+x.tagName.toLowerCase()+(x.id?" id="+x.id:x.classList.length?" class="+x.classList[0]:"")+">":""))}
}else if(!sessionStorage.arenaClicked){sessionStorage.arenaClicked=1;let n=0;new MutationObserver(m=>n+=m.length).observe(d,{subtree:true,childList:true,attributes:true,characterData:true});
 for(const e of [...d.querySelectorAll("button:not([disabled]),[role=button],[onclick],summary,input[type=checkbox]")].slice(0,40)){if(!e.isConnected||!e.getClientRects().length)continue;
  now=label(e);n=0;const y=scrollY,s=JSON.stringify(localStorage);try{e.click()}catch(x){bad("程式錯誤："+x.message)}await wait(40);
  if(!n&&y===scrollY&&s===JSON.stringify(localStorage)&&e.tagName!=="INPUT")send("maybe","按「"+now+"」沒有看到反應");now=""}}
send("done","")})})()"""

_WRAP = r"""<!DOCTYPE html><meta charset="utf-8"><style>html,body{margin:0;background:#888;overflow:hidden}iframe{border:0;background:#fff;position:fixed;top:0}</style>
<iframe name="arena-pc" style="left:0;width:%(w)dpx;height:%(h)dpx"></iframe><iframe name="arena-phone" style="left:%(x)dpx;width:%(p)dpx;height:%(h)dpx"></iframe><iframe name="arena-click" style="left:0;top:%(y)dpx;width:%(w)dpx;height:%(h)dpx"></iframe>
<script>const out=[];addEventListener("message",e=>{const m=e.data;if(!m||typeof m.arena!=="string"||out.length>400)return;out.push([m.arena,String(m.k),String(m.t)]);
document.documentElement.dataset.arena=encodeURIComponent(JSON.stringify(out))});for(const f of document.querySelectorAll("iframe"))f.src=%(u)s;</script>"""


def pages(folder, changed, limit=MAX_PAGES):
    """要檢查哪些網頁：這次有動到網頁相關的檔案，而且不用安裝或啟動就能直接打開的網站。→ (網頁, 不能檢查的原因)"""
    if not any(str(x).lower().endswith((".html", ".htm", ".css", ".js", ".mjs")) for x in changed):
        return [], ""
    found, server = [], ""
    for root, dirs, names in os.walk(folder):
        dirs[:] = sorted(d for d in dirs if d not in SKIP and not d.startswith("."))
        for n in sorted(names):
            rel = os.path.relpath(os.path.join(root, n), folder)
            if n.lower().endswith((".html", ".htm")):
                found.append(rel)
            elif n.lower() == "package.json" or n.lower().endswith(SERVER):
                server = server or rel
    if not found:
        return [], ""
    if server:
        return [], f"這個專案有 {server}，要先安裝或啟動才能打開"
    mine = {os.path.normcase(os.path.normpath(x)) for x in changed}
    found.sort(key=lambda r: (r.count(os.sep), os.path.basename(r).lower() != "index.html", os.path.normcase(r) not in mine))
    return found[:limit], ""


def _server(root):
    root = os.path.realpath(root)

    class H(SimpleHTTPRequestHandler):
        def __init__(self, *a, **k):
            super().__init__(*a, directory=root, **k)

        def log_message(self, *a):
            pass

        def _give(self, text, kind):
            raw = text.encode("utf-8", "surrogateescape")
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            u = urllib.parse.urlsplit(self.path)
            if u.path == "/__arena.js":
                return self._give(_PROBE, "text/javascript; charset=utf-8")
            if u.path == "/__arena":
                page, _, spot = ("/" + urllib.parse.parse_qs(u.query).get("p", [""])[0]).partition("#")
                return self._give(_WRAP % {"w": WIDE, "h": TALL, "p": PHONE, "x": WIDE + 20, "y": TALL + 400, "u": json.dumps(urllib.parse.quote(page) + ("#" + urllib.parse.quote(spot, "/!") if spot else "")).replace("<", "\\u003c")}, "text/html; charset=utf-8")
            full = os.path.realpath(self.translate_path(self.path))
            if not full.startswith(os.path.join(root, "")) and full != root or any(p.startswith(".") for p in os.path.relpath(full, root).split(os.sep) if p != "."):
                return self.send_error(404)
            if full.lower().endswith((".html", ".htm")) and os.path.isfile(full):
                with open(full, encoding="utf-8", errors="surrogateescape") as f:
                    text = f.read()
                tag = '<script src="/__arena.js"></script>'
                m = re.search(r"<head\b[^>]*>", text, re.I) or re.match(r"\s*(<!--.*?-->\s*)*<!doctype[^>]*>", text, re.I | re.S)
                if m and re.search(r"<script\b", text[:m.start()], re.I):   # 程式寫在最前面：也要比它早裝上，不然那段的錯看不到
                    m = None
                return self._give(text[:m.end()] + tag + text[m.end():] if m else tag + text, "text/html; charset=utf-8")
            if os.path.isdir(full):   # 直接打開資料夾不會自動找 index.html，也不列出檔案
                return self.send_error(404)
            return super().do_GET()

    class S(ThreadingHTTPServer):
        request_queue_size = 128   # 預設只能排 5 個：檔案多的網站同時讀會隨機被拒絕，誤報成「讀不到」

    s = S(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def _routes(rows, page, limit):
    """用網址 # 後面換頁的網站：第一頁的連結裡，還有哪些畫面要打開。同一類的內頁（例如每一把武器）只看一個。"""
    out = {}
    for _, k, t in rows or []:
        path, spot, lost, _ = json.loads(t) if k == "link" else ("", "", 0, "")
        spot = spot.split("?")[0]
        parts = spot.strip("/!").split("/")
        if parts[0] and (lost or spot[0] in "/!") and urllib.parse.unquote(path).lstrip("/") == page.replace(os.sep, "/"):
            out.setdefault(tuple(parts[:-1]) if parts[1:] else spot, f"{page}#{spot}")
    return sorted(out.values(), key=lambda x: x.count("/"))[:max(0, limit)]


def _open(exe, port, page, shot):
    """打開一頁 → [(哪一格, 種類, 內容)]；打不開就是 None。"""
    work = tempfile.mkdtemp(prefix="site_")
    try:
        rules = ",".join([f"MAP {HOST} 127.0.0.1:{port}", *(f"MAP {x} ~NOTFOUND" for x in LOCAL)])
        # 視窗要比網頁高：瀏覽器的外框會佔掉約 150，不夠高時固定在底部的選單不會出現在圖裡
        args = [exe, "--headless=new", "--do-not-de-elevate", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-background-networking", "--disable-sync",
                "--hide-scrollbars", "--mute-audio", "--no-proxy-server", "--deny-permission-prompts", f"--host-resolver-rules={rules}", f"--user-data-dir={os.path.join(work, 'profile')}",
                f"--window-size={WIDE + 20 + PHONE},{TALL + 200}", "--virtual-time-budget=9000", f"--screenshot={shot}", "--dump-dom", f"http://{HOST}/__arena?p={urllib.parse.quote(page.replace(os.sep, '/'))}"]
        try:
            out = subprocess.run(args, capture_output=True, timeout=SECS, creationflags=CREATE_NO_WINDOW, stdin=subprocess.DEVNULL).stdout or b""
        except (subprocess.TimeoutExpired, OSError):
            return None
        m = re.search(rb'data-arena="([^"]*)"', out)
        return json.loads(urllib.parse.unquote(html.unescape(m[1].decode()))) if m else None
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _static(text):
    """按兩下打開（file://）時瀏覽器一定不准的寫法；檢查時走的是本機伺服器，看不出來。"""
    out = []
    if re.search(r"<script\b[^>]*\btype\s*=\s*[\"']?module", text, re.I):
        out.append("用了 <script type=\"module\">：使用者按兩下打開網頁時瀏覽器不准載入，要改成一般的 <script src>")
    out += [f"網址 {m[1]} 開頭是 /，按兩下打開網頁時會找不到，要改成相對路徑" for m in list(re.finditer(r"\b(?:src|href)\s*=\s*[\"'](/(?!/)[^\"']*)", text, re.I))[:3]]
    return out


ASSET = re.compile(r"\.(png|jpe?g|gif|webp|avif|svg|ico|bmp|mp[34]|webm|ogg|wav|woff2?|ttf|otf|json|csv|css|js|mjs|html?)$", re.I)
_TAGS = re.compile(r"<!--.*?-->|<script\b[^>]*>.*?</script\s*>|<style\b[^>]*>.*?</style\s*>|<(?:link|img|source|audio|video|iframe)\b[^>]*>", re.I | re.S)


def _files(folder):
    """網站的檔案（相對路徑，用 / 分開）。"""
    for root, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP and not d.startswith(".")]
        yield from (os.path.relpath(os.path.join(root, n), folder).replace(os.sep, "/") for n in names if not n.startswith("."))


def single(folder, page):
    """把網頁用到的樣式、程式、圖片都放進同一個檔案 → 內容；有放不進去的東西就是 None。"""
    root, used, late = os.path.realpath(folder), {page.replace(os.sep, "/")}, []

    def load(url, base):
        """本機檔案的內容；外面的網址是 None。"""
        url = html.unescape(url).strip()
        if re.match(r"[a-z][a-z0-9+.-]*:|//|#|$", url, re.I):
            return None
        full = os.path.realpath(os.path.join(root, os.path.dirname(base), urllib.parse.unquote(re.split(r"[?#]", url)[0])))
        rel = os.path.relpath(full, root).replace(os.sep, "/")
        if not full.startswith(os.path.join(root, "")) or any(p.startswith(".") for p in rel.split("/")):
            raise ValueError(url)
        with open(full, "rb") as f:
            raw = f.read(MAX_SINGLE + 1)
        used.add(rel)
        return rel, raw

    def data(url, base):
        got = load(url, base)
        return url if got is None else f"data:{mimetypes.guess_type(got[0])[0] or 'application/octet-stream'};base64,{base64.b64encode(got[1]).decode()}"

    def style(text, base):
        if re.search(r"@import\b", text, re.I):
            raise ValueError("@import")
        return re.sub(r"url\(\s*([\"']?)(.*?)\1\s*\)", lambda m: f'url("{data(m[2], base)}")', text, flags=re.I | re.S).replace("</style", "<\\/style")

    def one(m):
        tag = m[0]
        head = re.match(r"<(\w+)[^>]*>", tag)
        if not head:   # 註解
            return tag
        attr = lambda n: next((x[1] if x[1] is not None else x[2] if x[2] is not None else x[3] for x in re.finditer(rf"""\s{n}\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""", head[0], re.I)), None)
        name, src = head[1].lower(), attr("src")
        if name == "script":
            if src is None:
                return tag
            got = load(src, page)
            if got is None:
                return tag
            code = re.sub(r"</(?=script)", r"<\\/", got[1].decode("utf-8-sig"), flags=re.I).replace("<!--", "<\\!--")
            out = f"<script>\n{code}\n</script>"
            if re.search(r"\s(defer|async)\b", head[0], re.I):   # 直接寫在網頁裡的不會等畫面好了才跑：搬到最後面
                late.append(out)
                return ""
            return out
        if name == "style":
            return head[0] + style(tag[head.end():tag.rindex("</")], page) + "</style>"
        if name == "link":
            href, rel = attr("href"), (attr("rel") or "").lower()
            if not href or "stylesheet" not in rel and "icon" not in rel:
                return "" if rel in ("manifest", "preload") else tag
            if "icon" in rel:
                return tag.replace(href, data(href, page))
            got, media = load(href, page), attr("media")
            return tag if got is None else f"<style{f' media={chr(34)}{media}{chr(34)}' if media else ''}>\n{style(got[1].decode('utf-8-sig'), got[0])}\n</style>"
        if attr("srcset"):
            raise ValueError("srcset")
        return tag.replace(src, data(src, page)) if src else tag

    try:
        with open(os.path.join(root, page), encoding="utf-8-sig") as f:
            text = f.read()
        if re.search(r"<script\b[^>]*\btype\s*=\s*[\"']?(module|importmap)|Content-Security-Policy|<base\b", text, re.I):
            return None
        out = _TAGS.sub(one, text)
    except (OSError, ValueError):
        return None
    if late:
        i = out.lower().rfind("</body>")
        out = out + "".join(late) if i < 0 else out[:i] + "\n".join(late) + out[i:]
    # 程式執行時才去讀的檔案放不進來：少了它畫面會壞，寧可不合成
    left = {os.path.basename(x) for x in _files(root) if x not in used and ASSET.search(x)} - {"sw.js", "service-worker.js"}
    if len(out) > MAX_SINGLE or any(re.search(rf"[\"'`/(]{re.escape(n)}[\"'`?#)]", out) for n in left):
        return None
    # 檔名是程式拼出來的（`img/${id}.png`、"img/" + id）：看不出是哪一個，有剩下的檔案就當成會用到
    ends = {re.escape(os.path.splitext(n)[1]) for n in left}
    dirs = {re.escape(os.path.basename(os.path.dirname(x))) for x in _files(root) if os.path.basename(x) in left and "/" in x}
    if any(re.search(rf"[}}\"'`]{e}[\"'`?# >]", out) for e in ends) or any(re.search(rf"[\"'`(/=]{d}/(?:[\"'`]|\$\{{)", out) for d in dirs):
        return None
    return out


def _guarded(folder):
    """程式會先看是不是放在網路上（location.protocol）再決定要不要讀檔：檢查時走的是本機伺服器，看到的不一定是按兩下打開的樣子。
    shortcut: 只看有沒有這個寫法，不知道是哪一行；要更準就得真的用 file:// 打開"""
    for x in _files(folder):
        if x.lower().endswith((".js", ".html", ".htm")) and not x.startswith("app-data/") and os.path.getsize(os.path.join(folder, x)) < 2_000_000:
            with open(os.path.join(folder, x), encoding="utf-8", errors="replace") as f:
                if "location.protocol" in f.read():
                    return True
    return False


def check(folder, todo, shots, alone=True):
    """→ ([問題], [不確定、給 AI 看圖時參考的], [沒檢查到的網頁], [(編號, 網頁, 看得到的文字)])。shots：畫面存在這個資料夾，檔名是 編號.png。
    shortcut: # 換頁的網站只打開首頁連得到的畫面；要更深就得從每個畫面再找一次連結
    alone：使用者會按兩下直接打開網頁（新做的網站），連那時候才會壞的寫法也要抓。"""
    exe = find_browser("chrome") or find_browser("edge")
    if not exe:
        return [], [], ["找不到 Chrome 或 Edge"], []
    s = _server(folder)
    try:
        with ThreadPoolExecutor(3) as ex:
            look = lambda x: _open(exe, s.server_port, x[1], os.path.join(shots, f"{x[0]}.png"))
            got = list(ex.map(look, enumerate(todo, 1)))
            more = [r for page, rows in zip(todo, got) for r in _routes(rows, page, MAX_PAGES)][:max(0, MAX_PAGES - len(todo))]
            got += ex.map(look, enumerate(more, len(todo) + 1))
    finally:
        s.shutdown()
        s.server_close()
    bad, maybe, missed, seen, old = [], [], [], [], {}
    online = alone and _guarded(folder)
    for n, (page, rows) in enumerate(zip([*todo, *more], got), 1):
        name = page.replace(os.sep, "/")
        file, _, spot = page.partition("#")
        shown = next((t for _, k, t in rows or [] if k == "text"), "")
        if spot and rows and any(shown == t for _, x, t in seen if x.partition("#")[0] == file.replace(os.sep, "/")):   # 同一個畫面
            continue
        seen.append((n, name, shown))
        with open(os.path.join(folder, file), encoding="utf-8", errors="replace") as f:
            text = f.read()
        mine = _static(text) if alone and not spot else []
        if not rows or not any(k == "done" for _, k, _ in rows):
            missed.append(name)
        for _, k, t in rows or []:
            lost = re.search(r"(?:^|，)讀不到 (.+)", t) if k == "bad" else None
            if online and (k == "fetch" or lost and os.path.basename(lost[1]) not in text):
                maybe.append(f"{name}：放到網路上才會讀 {lost[1] if lost else t}，按兩下打開時不會用到")
            elif k == "bad":
                mine.append(t)
            elif k == "maybe":
                if not any(x.startswith(t.split("沒有看到反應")[0].strip() + "時") for x in mine):   # 已經當成錯誤列出來的不用再說
                    maybe.append(f"{name}：{t}")
            elif k == "fetch" and alone:
                mine.append(f"用 fetch 或 XMLHttpRequest 讀 {t}：使用者按兩下打開網頁時瀏覽器不准，要改成用 <script src> 載入的 .js 檔")
            elif k == "link":
                path, _, lost, label = json.loads(t)
                full = os.path.normpath(os.path.join(folder, urllib.parse.unquote(path).lstrip("/")))
                if os.path.isdir(full) and not alone:
                    continue
                if not os.path.isfile(full):
                    mine.append(f"連結「{label}」指到 {urllib.parse.unquote(path).lstrip('/') or '資料夾'}，沒有這個網頁")
                elif lost:
                    maybe.append(f"{name}：連結「{label}」要跳到的位置不在這一頁")
        had = old.setdefault(file, set())   # 每個畫面都有的同一個錯，只說一次
        bad += [f"{name}：{t}" for t in dict.fromkeys(mine) if t not in had][:12]
        had.update(mine)
    return bad, list(dict.fromkeys(maybe))[:20], missed, seen
