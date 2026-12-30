"""AI 寫完程式後的自動語法檢查（不執行程式，只檢查寫法對不對）。

- .py：用內建 compile() 解析
- .json，以及 HTML 裡 <script type="application/json">：用 json 解析
- .js / .cjs，以及 HTML 裡的一般 <script>：交給電腦上已有的 Chrome / Edge（看不到的背景視窗）解析。
  每段程式碼包成 `if(0){ ... }` 只解析不執行；檢查頁設了 CSP，不能連網、不能載入任何東西。
  ES module（有 import / export）不檢查，因為無法只解析不執行。
找不到瀏覽器或檢查逾時，JS 就略過（不會誤報），並在 missed 說明哪些沒檢查到。
"""
import base64
import json
import os
import re
import shutil
import subprocess
import tempfile

CREATE_NO_WINDOW = 0x08000000
MAX_FILE = 2_000_000
JS_EXT = {".js", ".cjs"}
HTML_EXT = {".html", ".htm"}
SCRIPT_RE = re.compile(r"<!--.*?-->|<script\b([^>]*)>(.*?)</script\s*>", re.I | re.S)
MODULE_RE = re.compile(r"^\s*(import(?:\s+[\w{*'\"]|[{*'\"])|export\s)", re.M)


BROWSERS = {"chrome": r"Google\Chrome\Application\chrome.exe", "edge": r"Microsoft\Edge\Application\msedge.exe"}


def find_browser(name):
    """瀏覽器執行檔的路徑：先看預設安裝位置，再查登錄檔的 App Paths（裝在別的地方也找得到）；沒有就回傳空字串。"""
    for var in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
        p = os.path.join(os.environ.get(var, ""), BROWSERS[name])
        if os.path.exists(p):
            return p
    import winreg
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            key = rf"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\{os.path.basename(BROWSERS[name])}"
            with winreg.OpenKey(root, key) as k:
                p = winreg.QueryValue(k, None).strip('"')
                if p and os.path.exists(p):
                    return p
        except OSError:
            pass
    return ""


def _browser():
    return find_browser("chrome") or find_browser("edge")


def _attr(attrs, name):
    m = re.search(rf"\b{name}\s*=\s*(\"[^\"]*\"|'[^']*'|[^\s>]+)", attrs, re.I)
    return m.group(1).strip("\"'").strip().lower() if m else None


def _line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def _extract(path, text):
    """回傳 (js_snippets, errors)：js_snippets = [{"path","line0","code"}]，line0 = 程式碼第一行在檔案中的行號。"""
    ext = os.path.splitext(path)[1].lower()
    js, errs = [], []
    if ext == ".py":
        try:
            compile(text, path, "exec")
        except SyntaxError as e:
            errs.append({"path": path, "line": e.lineno or 0, "msg": f"Python 語法錯誤：{e.msg}"})
    elif ext == ".json" and not re.search(r"(^|[\\/])((ts|js)config[^\\/]*|devcontainer|\.vscode[\\/].*)\.json$", path, re.I):   # 這幾種本來就可以寫註解
        try:
            json.loads(text)
        except json.JSONDecodeError as e:
            errs.append({"path": path, "line": e.lineno, "msg": f"JSON 格式錯誤：{e.msg}"})
    elif ext in JS_EXT:
        if not MODULE_RE.search(text):
            text = re.sub(r"\A#!.*", "", text)
            js.append({"path": path, "line0": 1, "code": f"(function(){{{text}\n}})" if ext == ".cjs" else text})   # .cjs 最外層可以寫 return
    elif ext in HTML_EXT:
        for m in SCRIPT_RE.finditer(text):
            attrs, code = m.group(1), m.group(2)
            if code is None:   # 註解掉的
                continue
            if _attr(attrs, "src") is not None or not code.strip():
                continue
            typ = _attr(attrs, "type") or ""
            line0 = _line_of(text, m.start(2))
            if typ in ("application/json", "application/ld+json", "importmap"):
                try:
                    json.loads(code)
                except json.JSONDecodeError as e:
                    errs.append({"path": path, "line": line0 + e.lineno - 1, "msg": f"<script type=\"{typ}\"> 的 JSON 格式錯誤：{e.msg}"})
            elif typ in ("", "text/javascript", "application/javascript", "text/ecmascript"):
                js.append({"path": path, "line0": line0, "code": code})
            # module 與其他類型（模板等）略過
    return js, errs


_CHECKER = """<!DOCTYPE html><html><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'unsafe-inline' 'unsafe-eval'">
<script type="application/json" id="snips">__SNIPS__</script></head><body><pre id="out">PENDING</pre>
<script>
(function(){
  var snips = JSON.parse(document.getElementById("snips").textContent), res = [], cur = -1;
  window.addEventListener("error", function(e){
    if (cur >= 0) res.push({i: cur, line: e.lineno || 0, msg: String(e.message || "SyntaxError")});
    e.preventDefault();
  });
  for (var i = 0; i < snips.length; i++) {
    // 第一關：包成 if(0){...}，最後再接一行「一定是語法錯誤」的 ) → 整段永遠無法執行。
    // 瀏覽器只回報第一個錯誤：錯在最後那行 = 程式碼本身沒錯；錯在別行 = 那就是真正的錯誤行號
    var text = "if(0){\\n" + snips[i] + "\\n}\\n)", sentinel = text.split("\\n").length, before = res.length;
    cur = i;
    var s = document.createElement("script");
    s.text = text;
    document.body.appendChild(s);
    cur = -1;
    if (res.length > before && res[res.length - 1].line === sentinel) res.pop();   // 只撞到哨兵 → 沒錯
    // 包在 { } 裡時，同名的 var 和 function 會被誤認成重複宣告：以第二關的結果為準
    var first = res.length > before ? res.pop() : null;
    if (first && !/already been declared/.test(first.msg)) { res.push(first); continue; }
    // 第二關：new Function 只編譯不執行，程式碼必須是完整的函式本體 → 抓「括號不成對、跳出包裝」的寫法
    try { new Function(snips[i]); }
    catch (err) { res.push(first || {i: i, line: 0, msg: String(err && err.message || err)}); }
  }
  cur = -1;
  document.getElementById("out").textContent = "R:" + btoa(unescape(encodeURIComponent(JSON.stringify(res)))) + ":R";
})();
</script></body></html>"""


def _check_js(snips, missed, timeout=60):
    exe = _browser()
    if not snips:
        return []
    names = "、".join(dict.fromkeys(s["path"] for s in snips))
    if not exe:
        missed.append(f"{names}（找不到 Chrome 或 Edge，JavaScript 沒辦法檢查）")
        return []
    work = tempfile.mkdtemp(prefix="syn_")
    try:
        blob = json.dumps([s["code"] for s in snips], ensure_ascii=True).replace("<", "\\u003c")   # 內容裡的 </script>、<!-- 都不能被當成網頁標籤
        page = os.path.join(work, "check.html")
        with open(page, "w", encoding="utf-8") as f:
            f.write(_CHECKER.replace("__SNIPS__", blob))
        # App 用系統管理員身分執行時，Edge 會換成一般身分重開，拿不到結果：叫它不要換。只用在 App 自己做的網頁，上網查資料的不加（用管理員身分開外面的網頁太危險）
        args = [exe, "--headless=new", "--do-not-de-elevate", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
                "--disable-extensions", "--disable-background-networking", "--disable-sync",
                f"--user-data-dir={os.path.join(work, 'profile')}", "--dump-dom",
                "file:///" + page.replace("\\", "/")]
        try:
            r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                               timeout=timeout, creationflags=CREATE_NO_WINDOW, stdin=subprocess.DEVNULL)
        except subprocess.TimeoutExpired:
            missed.append(f"{names}（檢查 JavaScript 逾時）")
            return []
        m = re.search(r'<pre id="out">R:([A-Za-z0-9+/=]*):R', r.stdout or "")   # 被檢查的程式碼也在這一頁裡，不能只找 R:
        if not m:
            missed.append(f"{names}（瀏覽器沒有回報檢查結果）")
            return []
        out = []
        for e in json.loads(base64.b64decode(m.group(1)).decode("utf-8")):
            s = snips[e["i"]]
            line = max(0, int(e.get("line") or 0) - 1)   # 扣掉包裝用的第一行
            out.append({"path": s["path"], "line": s["line0"] + line - 1 if line else s["line0"],
                        "msg": "JavaScript 語法錯誤：" + re.sub(r"^(Uncaught )?(SyntaxError: )?(Failed to execute '\w+' on '\w+': )?", "", e["msg"])})
        return out
    finally:
        shutil.rmtree(work, ignore_errors=True)


def check(folder, paths, missed=None):
    """檢查 folder 底下的 paths（相對路徑），回傳 [{"path","line","msg"}]。missed：該檢查卻沒檢查到的，會加進這個串列。"""
    root, missed = os.path.realpath(folder), [] if missed is None else missed
    snips, errs = [], []
    for rel in paths:
        full = os.path.realpath(os.path.join(root, rel))
        if not full.startswith(os.path.join(root, "")) or not os.path.isfile(full):
            continue
        known = os.path.splitext(rel)[1].lower() in {".py", ".json", *JS_EXT, *HTML_EXT}
        if os.path.getsize(full) > MAX_FILE:
            if known:
                missed.append(f"{rel}（檔案太大）")
            continue
        try:
            with open(full, encoding="utf-8-sig") as f:
                text = f.read()
        except (OSError, UnicodeDecodeError):
            if known:
                missed.append(f"{rel}（讀不到，或不是 UTF-8 文字檔）")
            continue
        js, e = _extract(rel, text)
        snips += js
        errs += e
    return errs + _check_js(snips, missed)


def describe(errs, limit=10):
    return "\n".join(f"- {e['path']} 第 {e['line']} 行：{e['msg']}" for e in errs[:limit]) + \
        (f"\n- …還有 {len(errs) - limit} 個" if len(errs) > limit else "")
