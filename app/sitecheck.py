"""AI 做好的網站，由 App 真的用瀏覽器打開檢查：程式錯誤、讀不到的檔案、按鈕按下去會不會出錯、手機寬度會不會超出畫面，再各拍一張圖。
網頁是 AI 寫的，不能相信：瀏覽器用全新的空白設定檔，只看得到專案資料夾裡的檔案，連不到這台電腦和區域網路。"""
import html
import json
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
 if(b&&!b.innerText.trim()&&!d.querySelector("img,canvas,svg,video,input,button"))bad("畫面是空白的");
 for(const a of d.querySelectorAll("a[href]")){const u=new URL(a.href,location.href);if(u.origin===location.origin&&(a.getAttribute("href")||"").trim()!=="#")send("link",JSON.stringify([u.pathname,decodeURIComponent(u.hash.slice(1)),u.pathname===location.pathname&&!!u.hash.slice(1)&&!d.getElementById(decodeURIComponent(u.hash.slice(1)))&&!d.getElementsByName(decodeURIComponent(u.hash.slice(1))).length,label(a)]))}
 const w=d.documentElement.clientWidth,over=d.scrollingElement.scrollWidth-w;
 if(F==="arena-phone"&&over>4&&getComputedStyle(d.documentElement).overflowX!=="hidden"&&(!b||getComputedStyle(b).overflowX!=="hidden")){
  const x=[...d.querySelectorAll("body *")].filter(e=>{const r=e.getBoundingClientRect();return r.width&&r.right>w+4}).pop();
  bad("手機寬度（"+w+"）時畫面左右超出 "+over+" 像素"+(x?"，可能是 <"+x.tagName.toLowerCase()+(x.id?" id="+x.id:x.classList.length?" class="+x.classList[0]:"")+">":""))}
}else if(!sessionStorage.arenaClicked){sessionStorage.arenaClicked=1;let n=0;new MutationObserver(m=>n+=m.length).observe(d,{subtree:true,childList:true,attributes:true,characterData:true});
 for(const e of [...d.querySelectorAll("button:not([disabled]),[role=button],[onclick],summary,input[type=checkbox]")].slice(0,40)){if(!e.isConnected||!e.getClientRects().length)continue;
  now=label(e);n=0;const y=scrollY,s=JSON.stringify(localStorage);try{e.click()}catch(x){bad("程式錯誤："+x.message)}await wait(40);
  if(!n&&y===scrollY&&s===JSON.stringify(localStorage)&&e.tagName!=="INPUT")send("maybe","按「"+now+"」沒有看到反應");now=""}}
send("done","")})})()"""

_WRAP = r"""<!DOCTYPE html><meta charset="utf-8"><style>html,body{margin:0;background:#888;overflow:hidden}iframe{border:0;background:#fff;position:absolute;top:0}</style>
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
                page = "/" + urllib.parse.parse_qs(u.query).get("p", [""])[0]
                return self._give(_WRAP % {"w": WIDE, "h": TALL, "p": PHONE, "x": WIDE + 20, "y": TALL + 50, "u": json.dumps(urllib.parse.quote(page)).replace("<", "\\u003c")}, "text/html; charset=utf-8")
            full = os.path.realpath(self.translate_path(self.path))
            if not full.startswith(os.path.join(root, "")) and full != root or any(p.startswith(".") for p in os.path.relpath(full, root).split(os.sep) if p != "."):
                return self.send_error(404)
            if full.lower().endswith((".html", ".htm")) and os.path.isfile(full):
                with open(full, encoding="utf-8", errors="surrogateescape") as f:
                    text = f.read()
                tag = '<script src="/__arena.js"></script>'
                m = re.search(r"<head\b[^>]*>", text, re.I) or re.match(r"\s*(<!--.*?-->\s*)*<!doctype[^>]*>", text, re.I | re.S)
                return self._give(text[:m.end()] + tag + text[m.end():] if m else tag + text, "text/html; charset=utf-8")
            if os.path.isdir(full):   # 直接打開資料夾不會自動找 index.html，也不列出檔案
                return self.send_error(404)
            return super().do_GET()

    s = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=s.serve_forever, daemon=True).start()
    return s


def _open(exe, port, page, shot):
    """打開一頁 → [(哪一格, 種類, 內容)]；打不開就是 None。"""
    work = tempfile.mkdtemp(prefix="site_")
    try:
        rules = ",".join([f"MAP {HOST} 127.0.0.1:{port}", *(f"MAP {x} ~NOTFOUND" for x in LOCAL)])
        args = [exe, "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check", "--disable-extensions", "--disable-background-networking", "--disable-sync",
                "--hide-scrollbars", "--mute-audio", "--no-proxy-server", "--deny-permission-prompts", f"--host-resolver-rules={rules}", f"--user-data-dir={os.path.join(work, 'profile')}",
                f"--window-size={WIDE + 20 + PHONE},{TALL}", "--virtual-time-budget=9000", f"--screenshot={shot}", "--dump-dom", f"http://{HOST}/__arena?p={urllib.parse.quote(page.replace(os.sep, '/'))}"]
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


def check(folder, todo, shots, alone=True):
    """→ ([問題], [不確定、給 AI 看圖時參考的], [沒檢查到的網頁])。shots：畫面存在這個資料夾，檔名是 1.png、2.png…（照 todo 的順序）。
    alone：使用者會按兩下直接打開網頁（新做的網站），連那時候才會壞的寫法也要抓。"""
    exe = find_browser("chrome") or find_browser("edge")
    if not exe:
        return [], [], ["找不到 Chrome 或 Edge"]
    s = _server(folder)
    try:
        with ThreadPoolExecutor(3) as ex:
            got = list(ex.map(lambda x: _open(exe, s.server_port, x[1], os.path.join(shots, f"{x[0]}.png")), enumerate(todo, 1)))
    finally:
        s.shutdown()
        s.server_close()
    bad, maybe, missed = [], [], []
    for page, rows in zip(todo, got):
        name = page.replace(os.sep, "/")
        with open(os.path.join(folder, page), encoding="utf-8", errors="replace") as f:
            mine = _static(f.read()) if alone else []
        if not rows or not any(k == "done" for _, k, _ in rows):
            missed.append(name)
        for _, k, t in rows or []:
            if k == "bad":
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
        bad += [f"{name}：{t}" for t in dict.fromkeys(mine)][:12]
    return bad, list(dict.fromkeys(maybe))[:20], missed
