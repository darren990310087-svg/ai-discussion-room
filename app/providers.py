"""AI 呼叫介面：
- Claude：本機 Claude Code CLI（Claude 帳號）
- ChatGPT：本機 OpenAI Codex CLI（ChatGPT 帳號登入）；備用 OpenAI API key
- Gemini：本機 Google Antigravity CLI「agy」（Google 帳號登入）；備用 AI Studio API key
- Grok：本機 Grok Build CLI（Grok 帳號）
- Mistral：本機 Mistral Vibe CLI（Mistral 帳號）
- GitHub Copilot：本機 Copilot CLI（GitHub 帳號）
每個 AI 各自用自己的官方程式登入，App 不經手密碼。"""
import calendar
import contextlib
import ctypes
import glob
import hashlib
import itertools
import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from ctypes import wintypes

import loginwin
import storage

CREATE_NO_WINDOW = 0x08000000
# Gemini（agy）會不定時在背景檢查更新，檢查時會跳出一個終端機視窗（就是偶爾冒出來的黑窗）。
# 只對 App 啟動的 agy 關掉自動更新；你自己開 agy 時照常會更新。
os.environ.setdefault("AGY_CLI_DISABLE_AUTO_UPDATE", "1")
# Mistral（vibe）：不在背景檢查更新，也不載入帳號連接的外部服務（跟 Claude 的 --strict-mcp-config 一樣）
os.environ.setdefault("VIBE_ENABLE_UPDATE_CHECKS", "false")
os.environ.setdefault("VIBE_ENABLE_CONNECTORS", "false")

AI = {"claude": {"name": "Claude"}, "gpt": {"name": "ChatGPT"}, "gemini": {"name": "Gemini"}, "grok": {"name": "Grok"},
      "mistral": {"name": "Mistral"}, "copilot": {"name": "GitHub Copilot"}}
ACCOUNT_ONLY = ("claude", "grok", "mistral", "copilot")   # 只有帳號登入（沒有 API key 模式）


class ProviderError(Exception):
    pass


class QuotaError(ProviderError):
    """這個 AI 的帳號額度用完了（討論時可以讓它先退出，其他 AI 繼續）。"""


class SlowError(ProviderError):
    """這個 AI 太久沒回應（討論時可以讓它先退出，其他 AI 繼續）。"""
    partial = ""   # 時間到之前已經寫好的部分（官方工具會邊寫邊交的才有）


class RefusedError(ProviderError):
    """這個 AI 的安全檢查不肯回答這一則。收集資料時跳過那一段就好，不用整場停掉。"""


class LostError(SlowError):
    """等到一半斷線，官方工具也接不回來：不用再等，直接退出。"""


class Cancelled(ProviderError):
    """使用者按了停止：AI 程式已被結束。"""


def _kill_tree(p):
    # claude.cmd / codex 會再開子程式：整棵一起結束，才不會在背景繼續改檔案
    try:
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(p.pid)], capture_output=True, timeout=15,
                       creationflags=CREATE_NO_WINDOW)
    except (OSError, subprocess.SubprocessError):
        pass
    try:
        p.kill()
    except OSError:
        pass


_live = {}   # 正在跑的 AI 程式（App 關閉時一起結束）：{程式: 哪條執行緒在等它}
_lost = set()   # 斷線被 hang_up 結束的
_live_lock = threading.Lock()


def kill_all():
    with _live_lock:
        procs = list(_live)
    for p in procs:
        _kill_tree(p)
    for job in list(_jobs.values()):   # 還在等登入的背景程式一起結束（安裝中的不打斷，免得裝到一半壞掉）
        if job["mode"] != "install" and job["proc"].poll() is None:
            _kill_tree(job["proc"])


_LOCAL = re.compile(r"127\.|0\.0\.0\.0|\[::1?\]")   # 電腦自己跟自己連的，不算對外連線


class _Proc(ctypes.Structure):   # Windows 的 PROCESSENTRY32W
    _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD), ("heap", ctypes.c_size_t),
                ("module", wintypes.DWORD), ("threads", wintypes.DWORD), ("parent", wintypes.DWORD), ("pri", wintypes.LONG),
                ("flags", wintypes.DWORD), ("exe", wintypes.WCHAR * 260)]


def _tree(pid):
    """這個程式和它開的所有子程式的編號。"""
    k = ctypes.WinDLL("kernel32")
    k.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k.Process32FirstW.argtypes = k.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_Proc)]
    k.CloseHandle.argtypes = [wintypes.HANDLE]
    snap, e, kids = k.CreateToolhelp32Snapshot(2, 0), _Proc(size=ctypes.sizeof(_Proc)), {}
    more = k.Process32FirstW(snap, ctypes.byref(e))
    while more:
        kids.setdefault(e.parent, []).append(e.pid)
        more = k.Process32NextW(snap, ctypes.byref(e))
    k.CloseHandle(snap)
    seen, todo = set(), [pid]
    while todo:
        x = todo.pop()
        if x not in seen:
            seen.add(x)
            todo += kids.get(x, [])
    return seen


def _waiting(thread):
    with _live_lock:
        return next((p for p, t in _live.items() if t == thread), None)


def online(thread):
    """這條執行緒正在等的 AI 程式，跟外面還有沒有連線。沒有程式可查（用 API）是 False；電腦太忙、查詢本身失敗是 None（不知道，不能當成斷線）。"""
    p = _waiting(thread)
    try:
        out = subprocess.run(["netstat", "-ano"], capture_output=True, text=True, errors="replace", timeout=15,
                             creationflags=CREATE_NO_WINDOW).stdout if p else "TCP"
    except (OSError, subprocess.SubprocessError):
        return None
    if "TCP" not in out:
        return None
    rows = [x for x in map(str.split, out.splitlines()) if len(x) == 5 and x[0] == "TCP" and x[3] != "CLOSE_WAIT" and not _LOCAL.match(x[2])]
    ids = _tree(p.pid) if rows else ()
    return any(x[4].isdigit() and int(x[4]) in ids for x in rows)


def hang_up(thread):
    """斷線接不回來：結束這條執行緒正在等的 AI 程式，它會收到 LostError。"""
    p = _waiting(thread)
    if p:
        _lost.add(p)
        _kill_tree(p)


def _exec(args, cancel=None, timeout=420, input=None, cwd=None, stdin=None, env=None):
    """跟 subprocess.run 一樣，但 cancel（threading.Event）被設定時會立刻結束 AI 程式。"""
    p = subprocess.Popen(args, stdin=subprocess.PIPE if input is not None else stdin,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
                         errors="replace", cwd=cwd, creationflags=CREATE_NO_WINDOW, env=env)
    with _live_lock:
        _live[p] = threading.get_ident()
    end, first = time.time() + timeout, True
    try:
        while True:
            try:
                out, err = p.communicate(input=input if first else None, timeout=0.5)
                if p in _lost:
                    e = LostError("連線斷了，接不回來")
                    e.output = out
                    raise e
                return subprocess.CompletedProcess(args, p.returncode, out, err)
            except subprocess.TimeoutExpired:
                first = False
                stop = cancel is not None and cancel.is_set()
                if stop or time.time() > end:
                    _kill_tree(p)
                    try:
                        out = p.communicate(timeout=10)[0]   # 停下之前已經輸出的部分
                    except (subprocess.TimeoutExpired, ValueError, OSError):
                        out = ""
                    if stop:
                        e = Cancelled("已停止")
                        e.output = out
                        raise e
                    raise subprocess.TimeoutExpired(args, timeout, out)
    finally:
        with _live_lock:
            _live.pop(p, None)
        _lost.discard(p)


# system 裡「每輪都一樣的背景」和「這一輪的任務」的分界。背景（含附加檔）放前面不變，AI 服務才能用快取，不用每輪整份重算
TASK_MARK = "\n\n【這一次的任務】\n"

# ---------------- Claude CLI ----------------
def _which_fresh(name):
    """先看 App 自己的 PATH；找不到再讀 Windows 目前的 PATH（App 開著時才安裝的程式，App 的 PATH 還沒更新）。"""
    p = shutil.which(name)
    if p:
        return p
    import winreg
    dirs = []
    for root, key in ((winreg.HKEY_CURRENT_USER, "Environment"),
                      (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):
        try:
            with winreg.OpenKey(root, key) as k:
                dirs += os.path.expandvars(str(winreg.QueryValueEx(k, "Path")[0])).split(os.pathsep)
        except OSError:
            pass
    return shutil.which(name, path=os.pathsep.join(d for d in dirs if d)) or ""


def _locate(custom, cmd, places, missing):
    """自訂路徑 → PATH → 常見安裝位置。places：[(環境變數, 底下的相對路徑，可用萬用字元)]。"""
    if custom and os.path.exists(custom):
        return custom
    p = _which_fresh(cmd)
    if p:
        return p
    for var, rel in places:
        base = os.environ.get(var)
        for hit in glob.iglob(os.path.join(glob.escape(base), rel), recursive=True) if base else ():
            return hit
    raise ProviderError(missing)


_WINGET = r"Microsoft\WinGet"


def find_claude(custom: str = "") -> str:
    return _locate(custom, "claude", [("USERPROFILE", r".local\bin\claude.exe"),
                                      ("LOCALAPPDATA", _WINGET + r"\Packages\Anthropic.ClaudeCode*\**\claude.exe"),
                                      ("APPDATA", r"npm\claude.cmd")],
                   "找不到 claude CLI。請先安裝 Claude Code 並登入，或在設定中指定 claude.exe 路徑。")


# AI 不能寫的位置：git hooks、編輯器自動任務會被自動執行；也不能產生執行檔。Claude 直接編輯、App 代替其他 AI 寫檔（engine.safe_rel）都用這一份
BLOCK_DIRS = (".git", ".hg", ".svn", ".vscode", ".idea", ".vs")
BLOCK_EXT = (".exe", ".dll", ".scr", ".com", ".pif", ".msi", ".lnk", ".url", ".hta", ".cpl", ".sys", ".reg")
WEB_TOOLS = ("WebSearch", "WebFetch")   # Claude 內建的網路搜尋 / 讀網頁（不能執行指令、不能碰檔案）


def _edited(out):
    """Claude 逐步輸出的紀錄 → 它動過哪些檔案；看不出來就回傳 None。"""
    files, known = set(), False
    for line in (out or "").splitlines():
        try:
            j = json.loads(line)
        except json.JSONDecodeError:   # 停止時最後一行可能只有一半
            continue
        known = known or j.get("type") in ("system", "assistant")
        for b in ((j.get("message") or {}).get("content") or []) if j.get("type") == "assistant" else []:
            if isinstance(b, dict) and b.get("name") in ("Write", "Edit") and (b.get("input") or {}).get("file_path"):
                files.add(b["input"]["file_path"])
    return files if known else None


def _claude_result(out):
    """Claude 輸出裡真正的結果那一行。不一定是最後一行：後面可能還有工作摘要（system task_summary）。"""
    for line in reversed((out or "").splitlines()):
        try:
            j = json.loads(line)
        except ValueError:
            continue
        if isinstance(j, dict) and (j.get("type") == "result" or "result" in j):
            return j
    return {}


# 不管在哪個資料夾，都不准 Claude 自己打開的檔案（App 找得到的另外用 hide 給）
NO_READ = ("**/.env", "**/.env.local", "**/.env.production", "**/*.env", "**/*.pem", "**/*.key", "**/*.pfx", "**/id_rsa", "**/credentials.json", "**/secrets.json")


def call_claude(prompt, system, model, cwd=None, tools="", claude_path="", timeout=420, web=False, cancel=None, edited=None, effort="high", hide=(), see=""):
    """see：寫程式時另外能看的資料夾（App 拍的畫面）。hide：不准讀的檔案（可能有密碼），相對於 cwd 的路徑。
    tools: "" = 無工具；"read" = 唯讀；"write" = 可讀寫檔案（不能執行指令）。
    web: 允許上網搜尋（寫程式模式不開，避免網頁內容影響寫進檔案的東西）。
    edited：寫程式時傳一個 dict，結束後 edited["files"] = Claude 動過的檔案（中途停止或出錯也有）。"""
    exe = find_claude(claude_path)
    via_cmd = exe.lower().endswith((".cmd", ".bat"))
    # --setting-sources 留空：不載入這台電腦的外掛、hooks 和個人設定（會多吃 token，也會影響回答）
    fmt = ["stream-json", "--verbose"] if edited is not None else ["json"]   # 逐步輸出的最後一行跟 json 格式一樣
    args = [exe, "-p", "--output-format", *fmt, "--model", model or "sonnet", "--no-session-persistence", "--setting-sources", "",
            "--strict-mcp-config"]   # 帳號連接的外部服務也不載入：AI 不該碰到，而且時有時無會讓快取失效
    sys_file = None
    if TASK_MARK in system:   # Claude 的快取以整段系統提示為單位：會變的任務要移到後面
        system, _, task = system.rpartition(TASK_MARK)
        prompt = f"{TASK_MARK.strip()}\n{task}\n\n{prompt}"
    if via_cmd:   # npm 版 claude.cmd 會經過 cmd.exe：文字參數可能被當成指令，所以系統提示改從標準輸入送
        prompt = f"<system_instructions>\n{system}\n</system_instructions>\n\n{prompt}"
    elif len(system) > 20_000:   # 放不進命令列
        fd, sys_file = tempfile.mkstemp(prefix="cla_", suffix=".txt")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(system)
        args += ["--system-prompt-file", sys_file]
    else:
        args += ["--system-prompt", system]
    web = bool(web) and tools != "write"
    if tools == "read" and cwd:
        # 不可以寫 --allowedTools Read：那會連資料夾以外都放行。工作資料夾裡本來就能讀，外面的會被拒絕
        args += ["--tools", ",".join(["Read", "Glob", "Grep", *(WEB_TOOLS if web else ())])] + (["--allowedTools", *WEB_TOOLS] if web else [])
    elif web:
        args += ["--tools", ",".join(WEB_TOOLS), "--allowedTools", *WEB_TOOLS]
    elif tools == "write" and cwd:
        args += [*(("--add-dir", see) if see else ()), "--tools", "Read,Write,Edit,Glob,Grep", "--permission-mode", "acceptEdits",   # 只放行工作資料夾裡的修改，外面的會被拒絕
                 "--disallowedTools", *[f"{t}({p})" for t in ("Write", "Edit")
                                        for p in (*(f"{at}{d}/**" for d in BLOCK_DIRS for at in ("", "**/")), *(f"**/*{x}" for x in BLOCK_EXT))]]   # **/：子資料夾裡的也擋
    else:
        args += ["--tools", ""]
    if tools and cwd:
        hide = hide if len(hide) <= 50 else {f"**/{os.path.basename(x)}" for x in hide}   # 命令列有長度上限
        no = [f"Read({re.sub(r'[^\w./*-]', '?', x.replace(os.sep, '/'))})" for x in (*NO_READ, *sorted(hide))]   # 特殊符號換成萬用字元：不會被當成規則或指令的一部分
        at = args.index("--disallowedTools") + 1 if "--disallowedTools" in args else len(args)
        args[at:at] = no if at < len(args) else ["--disallowedTools", *no]
    workdir = cwd if (cwd and os.path.isdir(cwd)) else tempfile.gettempdir()
    out = ""
    try:
        # 思考強度用環境變數給：舊版 Claude Code 不認得 --effort 參數會直接報錯，環境變數只會被忽略
        r = _exec(args, cancel, timeout, input=prompt, cwd=workdir, env={**os.environ, "CLAUDE_CODE_EFFORT_LEVEL": effort})
        out = (r.stdout or "").strip()
    except (subprocess.TimeoutExpired, Cancelled) as e:
        out = getattr(e, "output", "")
        if isinstance(e, Cancelled):
            raise
        raise SlowError(f"Claude 等了 {timeout // 60} 分鐘還沒答完")
    finally:
        if sys_file:
            os.remove(sys_file)
        if edited is not None:
            edited["files"] = _edited(out)
    j = _claude_result(out)
    if not j and r.returncode == 0:
        raise ProviderError(f"Claude CLI 輸出無法解析：{(r.stderr or out)[-400:]}")
    if j.get("is_error") or r.returncode != 0:
        msg = re.sub(r"(?m)^\[claude-code:.*\n?", "", str(j.get("result") or r.stderr or out[-400:])).strip()[:400]   # 官方工具的提醒，不是出錯的原因
        msg = msg or "官方工具沒有說原因就結束了（關掉 App 或電腦太忙時會這樣），可以按重試"
        if re.search(r"usage limit|rate limit|hit your .*limit|limit reached|out of .*usage|credit balance", msg, re.I):
            raise QuotaError(f"Claude 的帳號額度暫時用完了：{msg}")
        raise (RefusedError if re.search(r"safeguards flagged|anthropic\.com/legal/aup", msg) else ProviderError)(f"Claude CLI 錯誤：{msg}")
    u = j.get("usage", {}) or {}
    # 快取讀取的 token 很便宜，只算 10% 進預算
    tin = (u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
           + int(u.get("cache_read_input_tokens", 0) * 0.1))
    return {"text": j.get("result", ""), "in": tin, "out": u.get("output_tokens", 0),
            "cost": j.get("total_cost_usd", 0) or 0}


# ---------------- OpenAI 相容 API（ChatGPT / Gemini 的 API key 模式）----------------
def _api_conf(agent, cfg):
    return (cfg[f"{agent}_base_url"].rstrip("/"), cfg[f"{agent}_model"],
            storage.unprotect(cfg.get(f"{agent}_api_key_enc", "")))


def _http(url, key, body=None, timeout=180):
    import http.client
    import urllib.error
    import urllib.request   # 只有 API key 模式才用得到，用到時才載入（加快開啟）
    req = urllib.request.Request(url, data=json.dumps(body).encode() if body is not None else None, headers={
        "Content-Type": "application/json", "Authorization": f"Bearer {key}"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        msg = e.read().decode(errors="replace")[:400]
        kind = QuotaError if e.code in (402, 429) and re.search(r"quota|billing|credit", msg, re.I) else ProviderError
        raise kind(f"API 錯誤 {e.code}：{msg}")
    except urllib.error.URLError as e:
        raise ProviderError(f"無法連線：{e.reason}")
    except TimeoutError:
        raise SlowError(f"API 等了 {timeout // 60} 分鐘還沒答完")
    except (OSError, ValueError, http.client.HTTPException) as e:   # 答到一半斷線，或回來的不是 JSON
        raise ProviderError(f"連線中斷，或回傳的內容不完整：{e}")


def call_api(agent, messages, cfg, max_tokens=1500, timeout=240):
    base, model, key = _api_conf(agent, cfg)
    if not key:
        raise ProviderError(f"尚未設定 {AI[agent]['name']} 的 API key，請到「⚙ 設定」填入。")
    lim = "max_completion_tokens" if agent == "gpt" else "max_tokens"   # OpenAI 新模型只收 max_completion_tokens
    body = {"model": model, "messages": messages, lim: max_tokens * 3,   # 思考也算在上限裡
            "reasoning_effort": "medium"}
    try:
        j = _http(base + "/chat/completions", key, body, timeout)
    except ProviderError as e:
        # 某些模型不支援 reasoning_effort → 用最精簡參數重試一次
        if "API 錯誤 400" not in str(e):
            raise
        j = _http(base + "/chat/completions", key, {"model": model, "messages": messages, lim: body[lim]}, timeout)
    try:
        text = j["choices"][0]["message"]["content"]
        if isinstance(text, list):
            text = "".join(p.get("text", "") for p in text if isinstance(p, dict))
    except (KeyError, IndexError, TypeError):
        raise ProviderError(f"{AI[agent]['name']} 回應格式不符：{str(j)[:300]}")
    if not text:
        raise ProviderError(f"{AI[agent]['name']} 回傳空白內容（可能 max_tokens 不足）")
    u = j.get("usage", {}) or {}
    # 若 API 沒回傳用量就估算（中文約 1 字 ≈ 1 token），確保 Token 預算上限仍然有效
    tin = u.get("prompt_tokens") or sum(len(str(m.get("content", ""))) for m in messages)
    tout = u.get("completion_tokens") or len(text)
    return {"text": text, "in": tin, "out": tout, "cost": 0}


# ---------------- 共用：找程式、包裝提示 ----------------
def _wrap(system, prompt):
    return (f"【你的角色與規則】\n{system}\n\n【任務】\n{prompt}\n\n"
            "（請直接用文字回答，不要建立或修改任何檔案，也不要執行任何指令。）")


def _short_err(r, said=False):
    """said：輸出的是寫到一半的回答，不是錯誤訊息。回答裡提到 429、quota，不能當成額度用完。"""
    return ((r.stderr or "") + "\n" + ("" if said else r.stdout or "")).strip()[-400:]


# ---------------- ChatGPT（本機 OpenAI Codex CLI，用 ChatGPT 帳號登入）----------------
def find_codex(custom: str = "") -> str:
    # winget 版的主程式叫 codex-x86_64-pc-windows-msvc.exe；同資料夾還有 codex-code-mode-host.exe 等輔助程式，不能用
    pkg = _WINGET + r"\Packages\OpenAI.Codex*"
    return _locate(custom, "codex", [("LOCALAPPDATA", _WINGET + r"\Links\codex.exe"), ("APPDATA", r"npm\codex.cmd"),
                                     ("LOCALAPPDATA", pkg + r"\codex.exe"), ("LOCALAPPDATA", pkg + r"\codex-*-windows-*.exe"),
                                     ("LOCALAPPDATA", r"Programs\OpenAI\Codex\bin\codex.exe"),   # OpenAI 官方安裝程式
                                      ("LOCALAPPDATA", pkg + r"\**\codex.exe")],
                   "找不到 ChatGPT（Codex）。請按 ChatGPT 卡片上的「安裝並登入」。")


def _codex_events(out):
    """codex --json 的輸出：(對話編號, 累計用量, 錯誤訊息)。"""
    tid, usage, err = "", None, ""
    for line in (out or "").splitlines():
        try:
            j = json.loads(line)
        except ValueError:
            continue
        if not isinstance(j, dict):
            continue
        tid = j.get("thread_id") or tid
        usage = j.get("usage") or usage
        if j.get("type") in ("error", "turn.failed"):
            err = str(j.get("message") or (j.get("error") or {}).get("message") or err)
    return tid, usage, err


def call_codex(system, prompt, cfg, timeout=420, web=False, cancel=None, thread=None, effort="high"):
    """thread：這個 AI 在這場討論的對話 {"id","key","in","out"}（會被更新）。背景沒變就接續同一段對話，
    只送新的任務；ChatGPT 的快取是跟著對話走的，每次開新對話就得整份重算。"""
    full = system
    key = hashlib.sha1(system.rpartition(TASK_MARK)[0].encode("utf-8", "replace")).hexdigest() if thread is not None else ""
    resume = bool(thread) and thread.get("key") == key and thread.get("id")
    if resume:
        system = system.rpartition(TASK_MARK)[2]
    exe = find_codex(cfg.get("gpt_cli_path", ""))
    work = tempfile.mkdtemp(prefix="gpt_")   # 空資料夾 + 唯讀沙箱：碰不到你的檔案
    out = os.path.join(work, "answer.txt")
    # --search：打開 ChatGPT 內建的網路搜尋（是總選項，要放在 exec 前面）
    args = [exe, *(["--search"] if web else []), "exec", *(["resume"] if resume else []), "--json", "--skip-git-repo-check",
            "-o", out, "-c", 'sandbox_mode="read-only"', "-c", f'model_reasoning_effort="{effort}"', "-c", 'approval_policy="never"']
    if cfg.get("gpt_cli_model"):
        args += ["-m", cfg["gpt_cli_model"]]
    args += [resume, "-"] if resume else ["-"]   # 題目從 stdin 讀入，避免命令列長度上限
    try:
        r = _exec(args, cancel, timeout, input=_wrap(system, prompt), cwd=work)
        text = ""
        if os.path.exists(out):
            with open(out, encoding="utf-8", errors="replace") as f:
                text = f.read().strip()
    except subprocess.TimeoutExpired:
        raise SlowError(f"ChatGPT 等了 {timeout // 60} 分鐘還沒答完")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    tid, u, err = _codex_events(r.stdout)
    if r.returncode != 0 or not text:
        try:
            _cli_error("gpt", err or _short_err(r, '"agent_message"' in (r.stdout or "")))
        except QuotaError:
            raise
        except ProviderError:
            if not resume:
                raise
        thread.clear()   # 接不回原本的對話（例如紀錄被清掉）：開新的，整份重送一次
        return call_codex(full, prompt, cfg, timeout, web, cancel, thread, effort)
    tin, tout = len(system) + len(prompt), len(text)
    if u:   # 用量是整段對話的累計：減掉之前的才是這一次的；快取的部分很便宜，只算 10%（跟 Claude 一樣）
        cin, cout = u.get("input_tokens", 0) - int(u.get("cached_input_tokens", 0) * 0.9), u.get("output_tokens", 0)
        tin, tout = (max(0, cin - thread["in"]), max(0, cout - thread["out"])) if resume else (cin, cout)
        if thread is not None and tid:
            thread.update(id=tid, key=key, **{"in": cin, "out": cout})
    return {"text": text, "in": tin, "out": tout, "cost": 0}


# ---------------- Gemini（本機 Google Antigravity CLI「agy」，用 Google 帳號登入）----------------
def find_agy(custom: str = "") -> str:
    return _locate(custom, "agy", [("LOCALAPPDATA", r"agy\bin\agy.exe"), ("LOCALAPPDATA", r"agy\bin\agy.cmd")],
                   "找不到 Gemini（agy）。請按 Gemini 卡片上的「安裝並登入」。")


def _ints(d):
    return sum(v for v in (d or {}).values() if isinstance(v, int))


def _json_out(out):
    """官方工具的 JSON 輸出（前面可能夾雜幾行訊息）；不是 JSON 就回傳空的。"""
    for cand in (out, out[out.find("{"):] if "{" in out else ""):
        try:
            j = json.loads(cand)
            return j if isinstance(j, dict) else {}
        except (json.JSONDecodeError, ValueError):
            continue
    return {}


def _agy_out(out):
    """agy 逐步輸出的紀錄 → (最後的結果, 目前寫好的字)。"""
    j, text = {}, ""
    for line in (out or "").splitlines():
        try:
            x = json.loads(line)
        except ValueError:   # 中斷時最後一行可能只有一半
            continue
        if not isinstance(x, dict):
            continue
        j = x.get("result") or j if x.get("event") == "result" else j
        s = x.get("step_update") or {}
        if s.get("step_type") == "tool":   # 用工具之前說的「我先讀取 prompt.txt」不是答案
            text = ""
        elif s.get("step_type") == "agent_response":
            text += s.get("text_delta") or ""
    return j, text.strip()


def call_agy(system, prompt, cfg, timeout=420, cancel=None, effort="high"):
    exe = find_agy(cfg.get("gemini_cli_path", ""))
    work = tempfile.mkdtemp(prefix="gem_")   # 空資料夾：碰不到你的檔案
    full = _wrap(system, prompt)
    args = [exe, "--output-format", "stream-json", "--sandbox", "--disable-slash-commands",   # 邊寫邊交：時間到時，寫好的部分還拿得到
            "--print-timeout", f"{timeout // 60 + 1}m"]   # 比下面的逾時長：由 App 判定太慢
    model = cfg.get("gemini_cli_model") or ""
    if model:
        args += ["--model", model]
    # 模型名稱已經帶思考強度（例如 gemini-helium-high）時不能再指定 --effort，兩個不同 agy 會直接報錯
    if not re.search(r"-(none|minimal|low|medium|high|xhigh|max)$", model.lower()):
        args += ["--effort", effort]
    if len(subprocess.list2cmdline([full])) < 24000 and exe.lower().endswith(".exe"):
        args += ["-p", full]
    else:   # 太長放不進命令列 → 寫成檔案請它讀
        with open(os.path.join(work, "prompt.txt"), "w", encoding="utf-8") as f:
            f.write(full)
        args += ["-p", "請完整讀取目前資料夾中的 prompt.txt，依照裡面的角色、規則與任務，直接用文字回答。不要修改任何檔案，也不要執行指令。"]
    try:
        r = _exec(args, cancel, timeout, cwd=work, stdin=subprocess.DEVNULL)
    except (subprocess.TimeoutExpired, LostError) as x:
        e = x if isinstance(x, LostError) else SlowError(f"Gemini 等了 {timeout // 60} 分鐘還沒答完")
        e.partial = _agy_out(x.output)[1]
        raise e
    finally:
        shutil.rmtree(work, ignore_errors=True)
    out = (r.stdout or "").strip()
    j, wrote = _agy_out(out)
    j = j or ({} if wrote else _json_out(out))
    text = (j.get("response") or "").strip()
    if not j and out and r.returncode == 0:
        text = wrote or out   # 舊版不支援 json 時就用純文字
    if r.returncode != 0 or not text or (j and j.get("status") not in (None, "SUCCESS")):
        _cli_error("gemini", _short_err(r, text or wrote), str(j.get("error") or ""))
    u = j.get("usage")
    tin = (u or {}).get("input_tokens") or (u or {}).get("prompt_tokens") or len(full)
    tout = (u or {}).get("output_tokens") or (u or {}).get("completion_tokens") or len(text)
    if u and not (u.get("input_tokens") or u.get("prompt_tokens")) and _ints(u):
        tin = max(_ints(u) - tout, 0)
    return {"text": text, "in": tin, "out": tout, "cost": 0}


# ---------------- Grok（xAI 官方 Grok Build CLI，用 Grok 帳號登入）----------------
def find_grok(custom: str = "") -> str:
    return _locate(custom, "grok", [("USERPROFILE", r".grok\bin\grok.exe")],
                   "找不到 Grok（Grok Build）。請按 Grok 卡片上的「安裝並登入」。")


def call_grok(system, prompt, cfg, timeout=420, web=False, cancel=None):
    exe = find_grok(cfg.get("grok_cli_path", ""))
    work = tempfile.mkdtemp(prefix="grok_")   # 空資料夾：碰不到你的檔案
    full = _wrap(system, prompt) + "\n（字數限制是大約值，不要逐字計算，也不要反覆檢查格式；想清楚答案就直接寫出來。）"   # 它會花很多額度在數字數
    # 題目不長就直接當參數（grok.exe 是真的執行檔，不經過 cmd.exe）；太長放不進命令列才寫成檔案請它讀
    if len(subprocess.list2cmdline([full])) < 24000:   # 引號、反斜線放進命令列會變長
        ask = full
    else:
        with open(os.path.join(work, "prompt.txt"), "w", encoding="utf-8") as f:
            f.write(full)
        ask = "目前資料夾中的 prompt.txt 是這次的完整題目：讀取後依照裡面的角色、規則與任務直接回答，不用說明你讀了檔案。"
    # dontAsk：沒有明確允許的動作一律拒絕 → 只允許讀檔，不能執行指令、不能改檔
    # 思考強度 low：帳號有提供才有效，免費帳號只有 medium（2026-12-22 實測一次發言約 1~2 萬 tokens、每週額度約 8%）
    args = [exe, "-p", ask, "--output-format", "json", "--no-alt-screen", "--cwd", work, "--reasoning-effort", "low",
            "--permission-mode", "dontAsk", *(() if ask is full else ("--allow", "Read")), "--no-memory", "--no-subagents"]
    if not web:
        args += ["--disable-web-search", "--tools", "read_file"]   # 其他工具本來就不准用，連說明都不用送
    if cfg.get("grok_cli_model"):
        args += ["--model", cfg["grok_cli_model"]]
    try:
        r = _exec(args, cancel, timeout, cwd=work, stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        raise SlowError(f"Grok 等了 {timeout // 60} 分鐘還沒答完")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    out = (r.stdout or "").strip()
    j = _json_out(out) if out.startswith("{") else {}   # 舊版可能只有純文字，答案裡的大括號不能當成 JSON
    text = str(j.get("text") or "").strip() if "stopReason" in j or "usage" in j else out
    if r.returncode != 0 or not text or j.get("is_error"):
        _cli_error("grok", _short_err(r, text and (j or (r.stderr or "").strip())), str(j.get("error") or ""))
    lines = text.splitlines()
    if ask is not full and len(lines) > 1 and "prompt.txt" in lines[0]:   # 開頭那句「我先讀取 prompt.txt…」不是答案
        text = "\n".join(lines[1:]).strip()
    u = j.get("usage") or {}
    if u.get("output_tokens"):   # 官方回報的真實用量（輸出含思考）；快取讀取便宜，算 10%
        return {"text": text, "in": u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
                + int(u.get("cache_read_input_tokens", 0) * 0.1), "out": u["output_tokens"], "cost": 0}
    return {"text": text, "in": len(system) + len(prompt), "out": len(text), "cost": 0}   # 沒有回報就用字數估算


# ---------------- Mistral（官方 Mistral Vibe CLI，用 Mistral 帳號登入）----------------
def find_mistral(custom: str = "") -> str:
    return _locate(custom, "vibe", [("USERPROFILE", r".local\bin\vibe.exe")],
                   "找不到 Mistral（Vibe）。請按 Mistral 卡片上的「安裝並登入」。")


def call_mistral(system, prompt, cfg, timeout=420, web=False, cancel=None, effort="low"):
    exe = find_mistral(cfg.get("mistral_cli_path", ""))
    work = tempfile.mkdtemp(prefix="vibe_")   # 空資料夾：碰不到你的檔案
    # 工具全部關掉，要上網時只開搜尋；ask：需要批准的動作一律拒絕。題目從標準輸入送，沒有長度限制
    args = [exe, "-p", "--output", "text", "--output-dir", work, "--approval-policy", "ask",
            *(("--enabled-tools", "web_search") if web else ("--disabled-tools", "*"))]
    if cfg.get("mistral_cli_model"):
        args += ["--model", cfg["mistral_cli_model"]]
        # 沒指定時官方用 high（2026-12-22 實測：輸出有 93% 是思考）。模型沒列出的強度不能送，會被拒絕
        if effort in _mistral_efforts(cfg["mistral_cli_model"]):
            args += ["--thinking", effort]
    try:
        end = time.time() + timeout
        for _ in range(2):   # 電腦很忙時，官方工具會來不及啟動；這時題目還沒送出去、沒有用到額度，再試一次
            r = _exec(args, cancel, max(1, end - time.time()), input=_wrap(system, prompt), cwd=work)
            if "app-server did not start" not in (r.stderr or ""):
                break
        else:
            raise SlowError("Mistral 的官方工具啟動不了，可能是電腦太忙。關掉一些程式，再按「繼續」")
        try:
            with open(os.path.join(work, "export.json"), encoding="utf-8") as f:
                j = json.load(f)
        except (OSError, ValueError):
            j = {}
    except subprocess.TimeoutExpired:
        raise SlowError(f"Mistral 等了 {timeout // 60} 分鐘還沒答完")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    text = (r.stdout or "").strip()
    if r.returncode != 0 or not text:
        _cli_error("mistral", _short_err(r, (r.stderr or "").strip()), str((j.get("error") or {}).get("message") or ""))
    u = j.get("usage") or {}   # 快取的部分很便宜，只算 10%
    return {"text": text, "in": u.get("input_tokens", len(system) + len(prompt)) - int(u.get("cached_input_tokens", 0) * 0.9),
            "out": u.get("output_tokens", len(text)), "cost": 0}


# ---------------- GitHub Copilot（官方 Copilot CLI，用 GitHub 帳號登入）----------------
def find_copilot(custom: str = "") -> str:
    return _locate(custom, "copilot", [("LOCALAPPDATA", r"GitHubCopilotCLI\copilot.exe"), ("LOCALAPPDATA", _WINGET + r"\Links\copilot.exe"),
                                       ("LOCALAPPDATA", _WINGET + r"\Packages\GitHub.Copilot*\**\copilot.exe"),
                                       ("APPDATA", r"npm\copilot.cmd")],
                   "找不到 GitHub Copilot。請按 GitHub Copilot 卡片上的「安裝並登入」。")


def call_copilot(system, prompt, cfg, timeout=420, web=False, cancel=None):
    exe = find_copilot(cfg.get("copilot_cli_path", ""))
    work = tempfile.mkdtemp(prefix="cop_")   # 空資料夾：碰不到你的檔案
    usage = os.path.join(work, "usage.json")
    # 只留讀檔工具（要上網時加開網頁）：固定開銷少很多；不載入個人的指示檔和外部服務。題目從標準輸入送，沒有長度限制
    args = [exe, "-s", "--no-ask-user", "--no-auto-update", "--no-custom-instructions", "--disable-builtin-mcps", "--no-color",
            "--log-level=none", "--available-tools=" + ("view,web_fetch" if web else "view"), "--usage-output-file=" + usage]
    if web:
        args.append("--allow-tool=url")
    if cfg.get("copilot_cli_model"):
        args.append("--model=" + cfg["copilot_cli_model"])
    try:
        end = time.time() + timeout
        for _ in range(2):   # 連 GitHub 要模型清單就斷線：題目還沒送出去、沒有用到額度，再試一次
            r = _exec(args, cancel, max(1, end - time.time()), input=_wrap(system, prompt), cwd=work)
            if not (r.returncode and "retrieve the list of available models" in _short_err(r)):
                break
        else:
            raise LostError("連不上 GitHub Copilot（試了 2 次），可能是網路或 GitHub 暫時不穩")
        try:
            with open(usage, encoding="utf-8") as f:
                u = json.load(f).get("tokenDetails") or {}
        except (OSError, ValueError, AttributeError):
            u = {}
    except subprocess.TimeoutExpired:
        raise SlowError(f"GitHub Copilot 等了 {timeout // 60} 分鐘還沒答完")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    text = (r.stdout or "").strip()
    if r.returncode != 0 or not text:
        _cli_error("copilot", _short_err(r, (r.stderr or "").strip()))
    tok = lambda k: int((u.get(k) or {}).get("tokenCount") or 0)
    return {"text": text, "in": tok("input") + tok("cache_write") + int(tok("cache_read") * 0.1) or len(system) + len(prompt),
            "out": tok("output") or len(text), "cost": 0}


# ---------------- 本機 AI 程式：各自登入 ----------------
CLI = {
    "claude": {"name": "Claude", "account": "Claude 帳號", "path_key": "claude_path", "find": find_claude},
    "gpt": {"name": "ChatGPT", "account": "ChatGPT 帳號", "path_key": "gpt_cli_path", "find": find_codex},
    "gemini": {"name": "Gemini", "account": "Google 帳號", "path_key": "gemini_cli_path", "find": find_agy},
    "grok": {"name": "Grok", "account": "Grok 帳號", "path_key": "grok_cli_path", "find": find_grok},
    "mistral": {"name": "Mistral", "account": "Mistral 帳號", "path_key": "mistral_cli_path", "find": find_mistral},
    "copilot": {"name": "GitHub Copilot", "account": "GitHub 帳號", "path_key": "copilot_cli_path", "find": find_copilot},
}


def cli_mode(agent, cfg) -> bool:
    if agent in ACCOUNT_ONLY:
        return True
    return cfg.get(f"{agent}_auth", "cli") != "key"


_find_cache = {}   # (agent, 自訂路徑) -> (time, 找到的路徑)


def find_cli(agent, cfg) -> str:
    """找到的路徑快取 60 秒（還在就直接用）；找不到時不快取，裝好之後馬上就會偵測到。"""
    key = (agent, cfg.get(CLI[agent]["path_key"], ""))
    t, p = _find_cache.get(key, (0, ""))
    if p and time.time() - t < 60 and os.path.exists(p):
        return p
    p = CLI[agent]["find"](key[1])
    _find_cache[key] = (time.time(), p)
    return p


_login_cache = {}   # agent -> (time, ok, exe)
_refreshing = set()


def logged_in(agent, cfg, fresh=False, wait=True):
    """各 AI 自己的登入狀態。已登入快取 60 秒、未登入 10 秒（方便登入後很快變成已就緒）；
    快取過期時先回舊結果、背景更新，畫面不會卡住。
    wait=False 且還沒檢查過：在背景開始檢查，先回傳 None（畫面顯示「檢查中」）。"""
    try:
        exe = find_cli(agent, cfg)
    except ProviderError:
        return False
    t, ok, e = _login_cache.get(agent, (0, False, ""))
    known = e == exe
    if fresh or (not known and wait):
        return _check_login(agent, exe)
    if time.time() - t >= ((60 if ok else 10) if wait else (300 if ok else 60)) or not known:   # 不等結果的是主畫面定時更新：每次檢查都要開一個程式，不用那麼勤
        if agent not in _refreshing:
            _refreshing.add(agent)
            threading.Thread(target=_check_login, args=(agent, exe), daemon=True).start()
    return ok if known else None


_check_locks = {}


def _check_login(agent, exe):
    """同一個 AI 同時只跑一次檢查：正在檢查時，後來的人等它的結果，不再開一次程序。"""
    asked = time.time()
    with _check_locks.setdefault(agent, threading.Lock()):
        t, ok, e = _login_cache.get(agent, (0, False, ""))
        if e == exe and t >= asked:
            _refreshing.discard(agent)
            return ok
        return _run_login_check(agent, exe)


_ENV_LOGIN = {"grok": ("XAI_API_KEY",), "copilot": ("COPILOT_GITHUB_TOKEN", "GH_TOKEN", "GITHUB_TOKEN")}


def env_login(agent) -> str:
    """這台電腦有沒有設「直接當成登入」的環境變數：回傳它的名字。登出指令清不掉它。"""
    return next((k for k in _ENV_LOGIN.get(agent, ()) if os.environ.get(k)), "")


def _grok_login() -> bool:
    """Grok 沒有「查詢登入狀態」的指令：看它們登入後留下的設定檔（只看有沒有，不讀出任何憑證）。"""
    home = os.path.expanduser("~")
    if env_login("grok"):
        return True
    p = os.path.join(os.environ.get("GROK_HOME") or os.path.join(home, ".grok"), "auth.json")
    return os.path.isfile(p) and os.path.getsize(p) > 2


def _mistral_login() -> bool:
    """登入時會寫下這個檔（只記用哪種方式登入，沒有憑證），登出時會刪掉。"""
    return os.path.isfile(os.path.join(os.environ.get("VIBE_HOME") or os.path.expanduser(r"~\.vibe"), "auth_mechanism.json"))


def _copilot_login() -> bool:
    if env_login("copilot"):
        return True
    try:   # 設定檔裡有註解，不能用 json 讀；只看「已登入的帳號」是不是空的
        with open(os.path.join(os.environ.get("COPILOT_HOME") or os.path.expanduser(r"~\.copilot"), "config.json"), encoding="utf-8") as f:
            return bool(re.search(r'"loggedInUsers"\s*:\s*\[\s*\{', f.read()))
    except FileNotFoundError:
        return False


def _run_login_check(agent, exe):
    """True / False；None = 不知道（查太久、官方工具正在更新）。"""
    try:
        if agent in ("grok", "mistral", "copilot"):   # 沒有「查詢登入狀態」的指令
            ok = {"grok": _grok_login, "mistral": _mistral_login, "copilot": _copilot_login}[agent]()
        else:
            r = _run([exe, *{"claude": ("auth", "status", "--json"), "gpt": ("login", "status"),
                             "gemini": ("login", "--status")}[agent]], 25)
            out = (r.stdout + r.stderr).lower()
            # Codex 也可能是用 API key 登入的：那是照用量付費，不算 ChatGPT 帳號登入
            ok = r.returncode == 0 and "not logged in" not in out and not (agent == "gpt" and "api key" in out)
            if agent == "claude":
                try:
                    ok = bool(json.loads(r.stdout).get("loggedIn"))
                except (ValueError, AttributeError):
                    ok = r.returncode == 0
    except Exception:   # 不知道不等於沒登入：沿用上次查到的，不能讓畫面變成「尚未設定」
        _, ok, e = _login_cache.get(agent, (0, None, exe))
        ok = ok if e == exe else None
    _login_cache[agent] = (time.time(), ok, exe)
    _refreshing.discard(agent)
    return ok


def cli_state(cfg, wait=True) -> dict:
    def one(a):
        try:
            found = find_cli(a, cfg)
        except ProviderError:
            found = ""
        return a, {"mode": cli_mode(a, cfg), "found": found, "logged": bool(found) and logged_in(a, cfg, wait=wait),
                   "account": CLI[a]["account"]}
    with ThreadPoolExecutor(len(CLI)) as ex:   # 每個 AI 同時檢查，不用一個等一個
        return dict(ex.map(one, CLI))


# ---------------- 偵測模型 / 查詢剩餘額度 ----------------
_CLAUDE_DESC = {"opus": "最強，較耗額度", "fable": "很強，最耗額度", "sonnet": "速度與能力平衡（建議）", "haiku": "最快、最省額度"}
# 清單由 Claude Code 自己回報（_claude_models）；這裡是它還沒列出來、但直接指定也能用的新版（2.1.352 還沒有 5.6），也當成問不到時的備用
CLAUDE_MODELS = [{"id": f"claude-{n.lower().replace(' ', '-').replace('.', '-')}", "name": n, "efforts": ["low", "medium", "high", "xhigh", "max"]}
                 for n in ("Opus 5.6", "Opus 5.5", "Fable 5.2", "Sonnet 5.6", "Haiku 5.5")]
_info_cache = {}   # (agent, mode) -> (time, info)

# 智力分數：Artificial Analysis Intelligence Index v5.1 各模型最高思考強度的分數（2026-12-22 查的）。由上往下看第一個符合的，新模型出來要更新
# 例外沒有 v5.1 的分數，用舊版的差距推的：gpt-5.6-luna 比 GPT-6 Luna 高 2 分；deepseek、glm-5-3 比 Mistral Large 4 高 6～7 分；
# Gemini 4 Carbon 是 v5 的 59 分，Neon 官方只說「比 Carbon 高一點」（2026-12-24 查的）
_SMART = (("opus", 65), ("fable", 62), ("astra", 61), ("neon", 60), ("sonnet", 59), ("carbon", 59), ("helium", 55), ("sol", 54), ("hydrogen", 50), ("terra", 47),
          ("mistral-5-0-flash", 37), ("haiku", 34), ("nano", 33), ("deepseek", 32), ("glm-5-3-flash", 26), ("glm", 31),
          ("gpt-5.6-luna", 26), ("luna", 24), ("mistral-large", 24), ("mini|lite", 20))
_EFFORTS = {"low": -29, "medium": -15, "high": -4, "xhigh": 0, "max": 1}   # 名稱帶思考強度時扣的分：照 Gemini 兩個模型實測的差距


def _split_effort(mid):
    """gemini-helium-low → (gemini-helium, low)；名稱沒帶思考強度時，後面是 None。"""
    return re.fullmatch(rf"(.*?)(?:-({'|'.join(_EFFORTS)}))?", mid, re.S).groups()


def model_iq(mid) -> tuple:
    """這個模型大概多聰明，越大越聰明（排序用）。沒見過的當中間；同系列新版在前。"""
    base, effort = _split_effort(mid.lower())
    score = next((n for p, n in _SMART if re.search(rf"(?<![a-z])({p})(?![a-z])", base)), 35)
    return score + _EFFORTS.get(effort, 0), [int(x) for x in re.findall(r"\d+", base)]


def model_key(agent, cfg) -> str:
    """這個 AI 目前使用中的模型存在設定的哪個欄位。"""
    if agent == "claude":
        return "claude_model"
    return f"{agent}_cli_model" if cli_mode(agent, cfg) else f"{agent}_model"


def effort_of(agent, cfg) -> str:
    """使用者選的思考強度：有的寫在模型名稱裡，有的另外設定。沒選（自動）是空的。"""
    return _split_effort(str(cfg.get(model_key(agent, cfg)) or "").lower())[1] or cfg.get(f"{agent}_effort") or ""


def ai_iq(agent, cfg) -> tuple:
    """這個 AI 照現在的模型和思考強度大概多聰明。思考強度有的寫在模型名稱裡，有的另外設定。"""
    mid = str(cfg.get(model_key(agent, cfg)) or "")
    score, ver = model_iq(mid)
    effort = cfg.get(f"{agent}_effort") or ("low" if agent == "mistral" else "high")   # 預設跟 call 一樣
    return score + (0 if _split_effort(mid.lower())[1] else _EFFORTS.get(effort, 0)), ver


def _run(args, timeout=30, input=None):
    return subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
                          creationflags=CREATE_NO_WINDOW, **({"stdin": subprocess.DEVNULL} if input is None else {"input": input}))


@contextlib.contextmanager
def _rpc(args, timeout=25, framed=False):
    """跟官方工具的背景服務對話（JSON-RPC over stdio）。framed：每則訊息前面有 Content-Length，否則一行一則。
    給出 send(方法, 參數) → 編號、wait(編號) → 結果（逾時或程式結束是 None）、notes（對方主動送來的訊息）。"""
    p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                         creationflags=CREATE_NO_WINDOW, cwd=tempfile.gettempdir())
    q, res, notes, ids, end = queue.Queue(), {}, [], itertools.count(), time.time() + timeout

    def read():
        for line in iter(p.stdout.readline, b""):
            if framed:
                if not line.lower().startswith(b"content-length:"):
                    continue
                p.stdout.readline()   # 標頭後面的空行
                line = p.stdout.read(int(line.split(b":")[1]))
            q.put(line)
        q.put(None)
    threading.Thread(target=read, daemon=True).start()

    def send(method, params=None, note=False):
        i = None if note else next(ids)
        body = json.dumps({"jsonrpc": "2.0", "method": method, **({} if note else {"id": i}),
                           **({} if params is None else {"params": params})}).encode()
        try:
            p.stdin.write(b"Content-Length: %d\r\n\r\n%s" % (len(body), body) if framed else body + b"\n")
            p.stdin.flush()
        except OSError:
            pass   # 程式已經結束：wait 會回 None
        return i

    def wait(i):
        while i not in res and time.time() < end:
            try:
                raw = q.get(timeout=max(0.1, end - time.time()))
                if raw is None:
                    q.put(None)   # 後面的 wait 也要知道已經結束了
                    break
                j = json.loads(raw)
            except (queue.Empty, ValueError):
                continue
            if "method" in j:
                notes.append(j)
            elif "id" in j:
                res[j["id"]] = j.get("result") if "result" in j else {"_error": j.get("error")}
        return res.get(i)

    try:
        yield send, wait, notes
    finally:
        _kill_tree(p)


def _codex_rpc(exe, calls, timeout=25):
    """透過 Codex 的 app-server 查詢模型清單、額度。calls: [(method, params)]"""
    with _rpc([exe, "app-server"], timeout) as (send, wait, _):
        wait(send("initialize", {"clientInfo": {"name": "ai-arena", "title": "AI Arena", "version": "1.0"}}))
        send("initialized", note=True)
        return [wait(i) for i in [send(m, params) for m, params in calls]]


def _copilot_rpc(exe, *methods):
    """透過 Copilot 的背景服務（官方 SDK 用的那個）查額度、模型或登出：不呼叫模型，不花額度。"""
    with _rpc([exe, "--headless", "--stdio", "--no-auto-update", "--log-level=none"], framed=True) as (send, wait, _):
        return [wait(i) for i in [send(m, {}) for m in methods]]


def _window(mins):
    if not mins:
        return ""
    if mins == 300:
        return "5 小時內"   # 跟 Claude、Gemini 同一種額度，寫法要一樣（_left_of 也靠它認）
    if mins % 1440 == 0:
        d = mins // 1440
        return {1: "每天", 7: "每週", 30: "每月"}.get(d, f"每 {d} 天")
    return f"每 {mins // 60} 小時" if mins % 60 == 0 else f"每 {mins} 分鐘"


def _iso_ts(s):
    try:
        return calendar.timegm(time.strptime(s[:19], "%Y-%m-%dT%H:%M:%S"))   # agy 給的是 UTC 時間
    except (ValueError, TypeError):
        return None


def _api_models(agent, cfg):
    base, _, key = _api_conf(agent, cfg)
    if not key:
        return []
    j = _http(base + "/models", key, timeout=30)
    ids = sorted({m.get("id", "").replace("models/", "") for m in j.get("data", []) if m.get("id")})
    keep = [i for i in ids if any(k in i for k in ("gpt", "o3", "o4", "gemini"))] or ids
    return [{"id": i, "name": i, "desc": ""} for i in keep[:60]]


_MON = {m: i for i, m in enumerate(("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov",
                                     "dec"), 1)}


def _claude_reset(text):
    """把「resets Dec 19, 3:40am」轉成時間戳（本機時區）。"""
    m = re.search(r"resets\s+([A-Za-z]{3})[a-z]*\s+(\d{1,2})(?:,\s*(\d{1,2})(?::(\d{2}))?\s*([ap]m))?", text, re.I)
    if not m or m.group(1).lower() not in _MON:
        return None
    hour = int(m.group(3) or 0) % 12 + (12 if (m.group(5) or "").lower() == "pm" else 0)
    now = time.localtime()
    for year in (now.tm_year, now.tm_year + 1):
        ts = time.mktime((year, _MON[m.group(1).lower()], int(m.group(2)), hour, int(m.group(4) or 0), 0, 0, 0, -1))
        if ts > time.time() - 86400:
            return ts
    return None


def claude_usage(cfg):
    """用 Claude Code 內建的 /usage 查額度：本機指令，不呼叫模型、不消耗 token。
    回傳 [{"label","left","reset"}]，例如「5 小時內」剩 60%、「每週」剩 86%。"""
    r = _run([find_cli("claude", cfg), "-p", "/usage", "--output-format", "json", "--no-session-persistence",
              "--setting-sources", "", "--strict-mcp-config"], 40)   # 不載入外掛和外部服務：快一倍
    try:
        text = json.loads((r.stdout or "").strip().splitlines()[-1]).get("result", "")
    except (json.JSONDecodeError, ValueError, IndexError, AttributeError):
        text = r.stdout or ""
    out = []
    for line in text.splitlines():
        m = re.match(r"\s*(Current [^:]+):\s*(\d+(?:\.\d+)?)%\s*used", line, re.I)
        if not m:
            continue
        name = m.group(1).lower()
        label = ("5 小時內" if "session" in name else
                 "每週" + (f"（{m.group(1).split('(')[1].rstrip(')')}）" if "(" in name and "all models" not in name else "")
                 if "week" in name else m.group(1))
        out.append({"label": label, "left": max(0, round(100 - float(m.group(2)))), "reset": _claude_reset(line)})
    return out


NO_QUOTA = "暫時查不到額度（請確認已登入）"
_slow_cache = {}   # agent -> (time, 模型清單或方案名稱)


def _both(agent, slow, fast):
    """同時查「很少變的」（模型清單、方案；查到後記一小時）和額度。其中一個失敗不影響另一個。回傳 (slow, fast, 額度的錯誤)。"""
    def rare():
        t, v = _slow_cache.get(agent, (0, None))
        if v and time.time() - t < 3600:
            return v
        try:
            got = slow()
        except Exception:
            got = None
        if got:
            _slow_cache[agent] = (time.time(), got)
        return got or v
    with ThreadPoolExecutor(1) as ex:
        r = ex.submit(rare)
        try:
            f, err = fast(), None
        except Exception as e:
            f, err = None, e
    return r.result(), f, err


def _why(e):
    return "電腦太忙，查太久了，請再按一次重新整理" if isinstance(e, subprocess.TimeoutExpired) else f"查詢失敗：{str(e)[:120]}"


def _plan_name(raw):
    """每個官方工具的寫法都不同（free、Free、pro、沒給）：統一成「免費版」「付費版 名稱」「方案不明」。"""
    raw = str(raw or "").strip().replace("_", " ")
    if not raw or "版" in raw or raw.lower() == "unknown":   # agy_plan 已經寫好
        return raw if "版" in raw else "方案不明"
    return "免費版" if "free" in raw.lower() else "付費版 " + (raw.capitalize() if raw.islower() else raw)


def _claude_models(exe):
    """這個帳號能用的 Claude 模型：Claude Code 打招呼時會回報名稱、版本和思考強度（不問問題，不花額度）。"""
    r = _run([exe, "-p", "--input-format", "stream-json", "--output-format", "stream-json", "--verbose", "--no-session-persistence",
              "--setting-sources", "", "--strict-mcp-config"], 40,
             json.dumps({"type": "control_request", "request_id": "1", "request": {"subtype": "initialize"}}) + "\n")
    out = []
    for line in (r.stdout or "").splitlines():
        try:
            rows = json.loads(line)["response"]["response"]["models"]
        except (ValueError, KeyError, TypeError):
            continue
        out = [{"id": m.get("resolvedModel") or m["value"], "alias": m["value"], "name": m.get("displayName") or m["value"],
                "efforts": m.get("supportedEffortLevels") or []} for m in rows if m.get("value") not in (None, "default")]
    ids, seen = {m["id"] for m in out}, set()
    out = sorted(out + [dict(m) for m in CLAUDE_MODELS if m["id"] not in ids], key=lambda m: model_iq(m["id"]), reverse=True)
    for m in out:
        line = next((k for k in _CLAUDE_DESC if k in m["id"]), "")
        m["desc"], m["old"] = _CLAUDE_DESC.get(line, ""), line in seen   # 同一系列只有最新的不算舊版
        seen.add(line)
    return out


def _info_claude(cfg):
    quota = {"plan": "", "note": "", "link": "https://claude.ai/settings/usage", "limits": []}

    def rare():
        exe = find_cli("claude", cfg)
        j = json.loads(_run([exe, "auth", "status", "--json"], 25).stdout)
        return str(j.get("subscriptionType") or j.get("planTier") or ""), _claude_models(exe)
    got, limits, err = _both("claude", rare, lambda: claude_usage(cfg))
    quota["plan"], models = got or ("", CLAUDE_MODELS)
    quota["limits"] = limits or []
    if not quota["limits"]:
        quota["note"] = _why(err) if err else NO_QUOTA
    return models, quota


def _codex_limits(rl):
    r = (rl or {}).get("rateLimits") or {}
    return [{"label": _window(w.get("windowDurationMins")) or "額度", "left": round(100 - float(w["usedPercent"]), 1),
             "reset": w.get("resetsAt")}
            for w in (r.get("primary"), r.get("secondary")) if w and w.get("usedPercent") is not None]


def _info_codex(cfg):
    models, rl = _codex_rpc(find_cli("gpt", cfg), [("model/list", {"includeHidden": True}), ("account/rateLimits/read", None)])
    # 隱藏的裡面，有版本的是這個帳號不能選的模型（鎖住）；沒版本的是官方工具自己用的，不列
    out = [{"id": m.get("id") or m.get("model"), "name": m.get("displayName") or m.get("id"),
            "desc": m.get("description", ""), "default": bool(m.get("isDefault")), "locked": bool(m.get("hidden")),
            "efforts": [x["reasoningEffort"] for x in m.get("supportedReasoningEfforts") or [] if x.get("reasoningEffort") in _EFFORTS]}
           for m in (models or {}).get("data", []) if not m.get("hidden") or re.match(r"gpt-\d", m.get("id") or "")]
    r = (rl or {}).get("rateLimits") or {}
    return out, {"plan": r.get("planType"),
                 "limits": [dict(l, left=max(0, l["left"])) for l in _codex_limits(rl)],
                 "note": NO_QUOTA if not r else
                         "額度已用完，請等重置時間" if r.get("rateLimitReachedType") else ""}


def agy_plan(data):
    """agy 沒有直接給方案名稱，用官方說明的額度規則判斷（agy 內建文件「Personal Google Accounts」）：
    免費版和 Google AI Plus 只有每週重置；Google AI Pro / Ultra 有 5 小時 + 每週。看不出來就回傳空白，不亂猜。"""
    try:
        wins = {" ".join(str(b.get(k) or "") for k in ("window", "id", "name")).lower()
                for g in data["groups"] for b in g.get("buckets") or []}
    except (KeyError, TypeError, AttributeError):
        return "", ""
    if any(re.search(r"\b(5|five)[\s_-]?h", w) for w in wins):
        return "付費版", "有 5 小時和每週兩種額度，屬於付費的 Google AI Pro / Ultra（或公司方案）"
    if wins and all("week" in w for w in wins):
        return "免費版或 Plus", "只有每週額度。免費版和 Google AI Plus 的額度規則相同，Gemini 的工具沒有提供資料可以再細分"
    return "", ""


def _agy_limits(text):
    out, rows = [], [[x.strip() for x in line.split("\t")] for line in (text or "").splitlines()]
    for parts in [r for r in rows if "gemini" in r[0].lower()] or rows:   # 有別家模型的額度時只看 Gemini 的
        pct = next((x for x in parts if re.fullmatch(r"\d+(\.\d+)?%", x)), None)
        if not pct:
            continue
        lab = parts[1] if len(parts) > 1 else "額度"
        low, left = lab.lower(), float(pct[:-1])
        out.append({"label": "每週" if "week" in low else "每天" if "dai" in low else
                    "5 小時內" if re.search(r"\b(5|five)[\s-]?h", low) else lab,
                    "left": round(100 - left if "used" in low and "remain" not in low else left, 1),
                    "reset": _iso_ts(next((x for x in parts if re.match(r"\d{4}-\d\d-\d\dT", x)), ""))})
    return out


def _info_agy(cfg):
    exe = find_cli("gemini", cfg)
    quota = {"plan": "", "note": "", "limits": []}

    def models():
        rows = [line.strip().split("\t") for line in (_run([exe, "models"], 40).stdout or "").splitlines()]
        out = []
        for i, name in ((x[0], x[1]) for x in rows if len(x) >= 2 and " " not in x[0]):
            base, effort = _split_effort(i)
            ver = re.match(r"gemini-(\d[\d.]*)-", i)   # 官方名稱沒寫版本，從編號補上：gemini-4-neon → Gemini 4 Neon
            name = re.sub(r"\s*\((x?high|medium|low|max)\)$", "", name, flags=re.I) if effort else name
            out.append({"id": i, "name": name.replace("Gemini ", f"Gemini {ver[1]} ", 1) if ver and ver[1] not in name else name, "desc": "",
                        **({"base": base, "effort": effort} if effort else {})})
        return out

    def usage():
        r = _run([exe, "usage", "--json"], 40)   # JSON 裡有同樣的文字表格，另外多了額度種類（判斷方案用）
        try:
            j = json.loads(r.stdout or "")
            text = j["response"]
            quota["plan"], quota["plan_note"] = agy_plan((j.get("command") or {}).get("data"))
        except (ValueError, KeyError, TypeError, AttributeError):
            text = _run([exe, "usage"], 40).stdout   # 舊版 agy 沒有 --json
        return _agy_limits(text)
    out, limits, err = _both("gemini", models, usage)
    quota["limits"] = limits or []
    if not limits:
        quota["note"] = _why(err) if err else NO_QUOTA
    return out or [], quota


def grok_usage(cfg):
    """`grok usage --json`：方案的用量上限（每週用了幾 %、何時重置），本機指令，不呼叫模型。"""
    r = _run([find_cli("grok", cfg), "usage", "--json"], 40)
    out = (r.stdout or "").strip()
    j = json.loads(out[out.find("{"):]) if "{" in out else {}
    if not isinstance(j, dict) or j.get("usedPercent") is None:
        return "", []
    period = {"weekly": "每週", "daily": "每天", "monthly": "每月"}.get(str(j.get("period") or "").lower(), "額度")
    reset = _iso_ts(str(j.get("resetsAt") or ""))
    return str(j.get("plan") or ""), [{"label": period, "left": max(0, round(100 - float(j["usedPercent"]))),
                                       "reset": reset}]


def _info_grok(cfg):
    def models():
        ids = []
        for line in (_run([find_cli("grok", cfg), "models"], 40).stdout or "").splitlines():
            m = re.match(r"\s*[*>-]?\s*([a-z0-9][\w.:-]{2,60})\b", line.strip().lower())
            if m and any(c.isdigit() for c in m.group(1)) and m.group(1) not in ids:
                ids.append(m.group(1))
        return [{"id": i, "name": i.replace("grok-", "Grok ", 1)} for i in ids[:20]]
    out, got, err = _both("grok", models, lambda: grok_usage(cfg))
    plan, limits = got or ("", [])
    return out or [], {"plan": plan, "limits": limits, "link": "https://grok.com/",
                       "note": "" if limits else _why(err) if err else NO_QUOTA}


def mistral_usage(cfg):
    return _mistral_ask(cfg)[0]


def _mistral_ask(cfg):
    """Vibe 背景服務的 account/read：用掉的 % 有小數。舊版沒有時改用 /usage（「Vibe plan: 42% used, resets on 1 Dec 2026.」，
    四捨五入成整數，一場討論常常看起來沒有動）。都不呼叫模型。順便拿能選的模型和方案。"""
    budget, acct = None, {}
    with _rpc([os.path.join(os.path.dirname(find_cli("mistral", cfg)), "vibe-acp.exe")], 90) as (send, wait, notes):
        wait(send("initialize", {"protocolVersion": 1, "clientCapabilities": {}}))
        new = wait(send("session/new", {"cwd": tempfile.gettempdir(), "mcpServers": []})) or {}
        sid = new.get("sessionId")
        if sid:
            acct = wait(send("_account/read", {"sessionId": sid})) or {}
            budget = acct.get("budget") or {}
            budget = budget if budget.get("usagePercentage") is not None else None
        if sid and not budget:
            wait(send("session/prompt", {"sessionId": sid, "prompt": [{"type": "text", "text": "/usage"}]}))
    m = re.search(r"Vibe plan: (\d+)% used(?:, resets on (\d+) ([A-Z][a-z]{2})\w* (\d{4}))?", json.dumps(notes))
    models = [{"id": o["value"], "name": o.get("name") or o["value"]}
              for c in new.get("configOptions") or [] if c.get("id") == "model" for o in c.get("options") or []]
    plan = (acct.get("plan") or {}).get("title")
    if budget:
        return [{"label": "每月", "left": round(max(0, 100 - budget["usagePercentage"]), 1), "reset": _iso_ts(budget.get("resetAt"))}], models, plan
    if not m:
        return [], models, plan
    mon = _MON.get((m.group(3) or "").lower())
    return [{"label": "每月", "left": max(0, 100 - int(m.group(1))),
             "reset": calendar.timegm((int(m.group(4)), mon, int(m.group(2)), 0, 0, 0)) if mon else None}], models, plan


def _mistral_catalog():
    """Vibe 每次連線會把官方的模型清單存在這個檔（沒有憑證）。"""
    try:
        with open(os.path.join(os.environ.get("VIBE_HOME") or os.path.expanduser(r"~\.vibe"), "model_catalog_cache.json"), encoding="utf-8") as f:
            return [m for m in max(json.load(f).values(), key=lambda v: v["stored_at_timestamp"])["payload"]["models"] if isinstance(m, dict)]
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def _mistral_efforts(mid):
    """這個模型能選的思考強度（官方清單裡的 none 是「不思考」，不列）。"""
    return next(([x for x in (m.get("parameters") or {}).get("reasoning") or [] if x in _EFFORTS] for m in _mistral_catalog() if m.get("id") == mid), [])


def _mistral_locked(ids=()):
    """官方清單裡有、這個帳號不能選的模型。ids：能選的；沒查到能選的時候，只列確定要更高方案的。"""
    return [{"id": m["id"], "name": m.get("label") or m["id"], "locked": True} for m in _mistral_catalog()
            if m.get("id") and m["id"] not in ids and (m.get("requires") or ids)]


def _info_mistral(cfg):
    limits, models, plan = _mistral_ask(cfg)
    models = [{**m, "efforts": _mistral_efforts(m["id"])} for m in models]
    return models + _mistral_locked([m["id"] for m in models]), {"plan": plan, "limits": limits, "link": "https://console.mistral.ai/",
                "note": "" if limits else NO_QUOTA}


def _copilot_limits(got):
    """免費方案看 chat、付費方案看 premium_interactions；沒有上限的和自動完成（completions）不算。"""
    rows = [v for k, v in ((got or {}).get("quotaSnapshots") or {}).items()
            if k != "completions" and v.get("entitlementRequests") and v.get("remainingPercentage") is not None and not v.get("isUnlimitedEntitlement")]
    return [{"label": "每月", "left": round(max(0, v["remainingPercentage"]), 1), "reset": _iso_ts(v.get("resetDate"))}
            for v in sorted(rows, key=lambda v: v["remainingPercentage"])[:1]]


def _info_copilot(cfg):
    models, got, auth = _copilot_rpc(find_cli("copilot", cfg), "models.list", "account.getQuota", "account.getCurrentAuth")
    user = ((auth or {}).get("authInfo") or {}).get("copilotUser") or {}   # 免費和付費的 copilot_plan 都是 individual，要看 access_type_sku
    plan = "free" if "free_limited" in str(user.get("access_type_sku")) else {"individual": "Pro", "individual_pro": "Pro+"}.get(user.get("copilot_plan"), user.get("copilot_plan"))
    limits = _copilot_limits(got)
    # auto 就是預設，不用列；另外列出這個方案不能用的模型和等級（官方有標明）
    out = [{"id": m["id"], "name": m.get("name") or m["id"], "locked": (m.get("policy") or {}).get("state") == "disabled"}
           for m in (models or {}).get("models") or [] if m["id"] != "auto"]
    for t in ((models or {}).get("auto") or {}).get("tiers") or []:
        st = t.get("status") or {}
        if st.get("pickerVisible") and st.get("enabled") is False:
            out.append({"id": t["id"], "name": f"Auto {t.get('displayName') or t['id']}", "locked": True})
    return out, {
        "plan": plan, "limits": limits, "link": "https://github.com/settings/copilot",
        "note": "" if limits else NO_QUOTA}


_info_locks = {a: threading.Lock() for a in AI}


def ai_info(agent, cfg, fresh=False) -> dict:
    """偵測可用模型 + 查詢剩餘額度（快取 90 秒，避免一直開程序）。
    同一個 AI 正在查的時候，後來的請求等它查完直接用結果，不會再開一次程序。"""
    mode, asked = "cli" if cli_mode(agent, cfg) else "key", time.time()
    with _info_locks[agent]:
        at, info = _info_cache.get((agent, mode), (0, None))
        if info and time.time() - at < 90 and (not fresh or at >= asked):   # at >= asked：等鎖的期間別人剛查好
            info = dict(info)
        else:
            try:
                if mode == "key":
                    models, quota = _api_models(agent, cfg), {"plan": "API", "limits": [],
                                                              "note": "API 照用量計費，用量請到 API 平台查看"}
                elif not find_cli(agent, cfg) or logged_in(agent, cfg) is False:
                    models, quota = [], {"plan": "", "limits": [], "note": "登入後才能偵測模型與額度"}
                else:
                    models, quota = {"claude": _info_claude, "gpt": _info_codex, "gemini": _info_agy,
                                     "grok": _info_grok, "mistral": _info_mistral, "copilot": _info_copilot}[agent](cfg)
                    quota["plan"] = _plan_name(quota["plan"])
                    quota["limits"].sort(key=lambda l: l["label"] != "5 小時內")   # 每個 AI 都是最快重置的在上
            except Exception as e:
                models, quota = [], {"plan": "", "limits": [], "note": _why(e)}
            models = [m for m in models if mode == "key" or storage.own_model(agent, m["id"])]
            # 能選的在上、舊版本和鎖住的在下；各自聰明的在上
            models = sorted(sorted(models, key=lambda m: model_iq(m["id"]), reverse=True), key=lambda m: (bool(m.get("locked")), bool(m.get("old"))))
            info = {"models": models, "quota": quota, "checked": time.time()}
            if models or quota["limits"]:
                _info_cache[(agent, mode)] = (time.time(), info)
            left = _left_of(agent, quota["limits"])
            if mode == "cli" and left is not None:
                _left_cache[agent] = (time.time(), left)
        info["model_key"] = model_key(agent, cfg)
        saved = cfg.get(info["model_key"], "")
        info["model"] = next((m["id"] for m in info["models"] if saved and m.get("alias") == saved), saved)   # 設定裡存的是「opus」這種簡稱：畫面要標出現在是哪一版
        return info


# 查得到剩餘 % 的 AI（Claude 用 /usage，Codex 用 app-server，agy 用 usage，Grok 用 usage --json，
# Mistral 和 Copilot 用背景服務）
PCT_AIS = ("claude", "gpt", "gemini", "grok", "mistral", "copilot")
_left_cache = {}
low_left = {}   # agent -> 所有時段裡最少的那個剩幾 %


def _left_of(agent, limits):
    """討論用的剩餘 %：有「5 小時內」就看它（每週的動得很慢，會整場都像沒用到）；沒有的看最少的時段。
    最少的另外記在 low_left：每週快用光時一樣要停。"""
    lefts = [l["left"] for l in limits or [] if l.get("left") is not None]
    if not lefts:
        return None
    # 單一模型的每週額度用完，其他模型還能用，不能因此停下
    low_left[agent] = min([l["left"] for l in limits if l.get("left") is not None and not str(l.get("label")).startswith("每週（")] or lefts)
    return round(next((l["left"] for l in limits if l.get("label") == "5 小時內"), low_left[agent]), 1)


def quota_left(agent, cfg, max_age=30):
    """這個 AI 目前剩幾 %（看哪個時段見 _left_of）；查不到回傳 None。結果快取 max_age 秒，避免每一句都去查。"""
    if agent not in PCT_AIS or not cli_mode(agent, cfg):
        return None
    t, v = _left_cache.get(agent, (0, None))
    if time.time() - t < max_age:
        return v
    if agent == "mistral" and max_age and v is not None and time.time() - t < 300:   # 官方工具光啟動就要 16 秒以上：先用上次的，背景更新
        if agent not in _asking:
            _asking.add(agent)
            threading.Thread(target=_ask_left, args=(agent, cfg), daemon=True).start()
        return v
    return _ask_left(agent, cfg)


_asking = set()   # 正在背景查額度的 AI


def _ask_left(agent, cfg):
    try:
        if agent == "claude":
            limits = claude_usage(cfg)
        elif agent == "gpt":
            limits = _codex_limits(_codex_rpc(find_cli("gpt", cfg), [("account/rateLimits/read", None)])[0])
        elif agent == "grok":
            limits = grok_usage(cfg)[1]
        elif agent == "mistral":
            limits = mistral_usage(cfg)
        elif agent == "copilot":
            limits = _copilot_limits(_copilot_rpc(find_cli("copilot", cfg), "account.getQuota")[0])
        else:
            limits = _agy_limits(_run([find_cli("gemini", cfg), "usage"], 40).stdout)
        v = _left_of(agent, limits)
    except Exception:
        v = None
    _left_cache[agent] = (time.time(), v)
    _asking.discard(agent)
    return v


def refresh_left(agents, cfg, max_age=30):
    """同時查多個 AI 剩幾 %（原本一個查完才查下一個，最慢要 6 秒以上）。"""
    agents = list(agents)
    if len(agents) < 2:
        return {a: quota_left(a, cfg, max_age) for a in agents}
    with ThreadPoolExecutor(len(agents)) as ex:
        return dict(zip(agents, ex.map(lambda a: quota_left(a, cfg, max_age), agents)))


def warm_up(cfg):
    """App 一打開就在背景先檢查登入、偵測模型與額度，等畫面出來時已經查好了。"""
    def run():
        try:
            cli_state(cfg)
            all_info(cfg)
        except Exception:
            pass
    threading.Thread(target=run, daemon=True).start()


def all_info(cfg, fresh=False) -> dict:
    with ThreadPoolExecutor(len(AI)) as ex:
        return dict(zip(AI, ex.map(lambda a: ai_info(a, cfg, fresh), AI)))


def _cli_error(agent, err, said=""):
    """said：官方工具自己寫的錯誤。有的話只給使用者看這句，不要整串原始輸出。"""
    low = f"{said}\n{err}".lower()
    exe = _login_cache.pop(agent, (0, None, ""))[2]
    name, acct = CLI[agent]["name"], CLI[agent]["account"]
    code = lambda n: re.search(rf"\b{n}\b", low)   # 要是單獨的數字：編號、毫秒數裡常常剛好有 401、429
    if code(401) or any(w in low for w in ("not logged in", "authentication required", "unauthorized")) or (
            any(w in low for w in ("sign in", "log in", "login")) and not (exe and _check_login(agent, exe))):   # 只是提到這些字：先查過真的沒登入才這樣說
        raise ProviderError(f"{name} 尚未登入。按 {name} 卡片上的「登入」，用你的 {acct}登入。")
    if code(429) or any(w in low for w in ("usage limit", "rate limit", "quota", "resource_exhausted")):
        raise QuotaError(f"{name} 的帳號額度暫時用完了，請稍後再試，或先關掉 {name} 改用其他 AI。")
    if "certificate" in low:
        raise ProviderError(f"{name} 連不上：安全連線的憑證沒有通過檢查。通常是網路剛好不穩，按重試就好；一直這樣的話，先關掉 VPN 或防毒的網頁掃描、換個網路再試。")
    raise ProviderError(f"{name} 錯誤：{said.strip()[:400] or err[-400:].strip() or '官方工具沒有說原因就結束了（關掉 App 或電腦太忙時會這樣），可以按重試'}")


# 安裝 / 登入：開一個看得見的終端機視窗，讓使用者自己在瀏覽器登入（App 不經手任何密碼）
# 先把結果設成失敗：登入程式沒裝好、跑不起來、或被取消時，才不會誤報「完成」
_ASSUME_FAIL = "$global:LASTEXITCODE=1;"
_DONE = ("Write-Host '';if($LASTEXITCODE){Write-Host '登入沒有完成。關掉後再按一次「登入」重試。' -Fore Red}"
         "else{Write-Host '完成！回到 AI協作討論室，卡片會自動變成「已就緒」。這個視窗可以關掉。' -Fore Green}")
_INSTALL = {
    "claude": ("正在安裝 Anthropic 官方 Claude Code...", "irm https://claude.ai/install.ps1 | iex",
               r"$env:USERPROFILE\.local\bin", "claude auth login"),
    # 先用 winget；這台電腦沒有 winget、或裝完還是找不到，就改用 OpenAI 官方安裝程式
    "gpt": ("正在安裝 OpenAI 官方 Codex...",
            "$find={$c=(Get-Command codex -EA 0).Source;if(-not $c){$c=(Get-ChildItem "
            "($env:LOCALAPPDATA+'\\Microsoft\\WinGet\\Packages\\OpenAI.Codex*\\codex-*-windows-*.exe'),"
            "($env:LOCALAPPDATA+'\\Microsoft\\WinGet\\Packages\\OpenAI.Codex*\\codex.exe'),"
            "($env:LOCALAPPDATA+'\\Programs\\OpenAI\\Codex\\bin\\codex.exe') -EA 0|Select-Object -First 1).FullName};$c};"
            "if(Get-Command winget -EA 0){winget install --id OpenAI.Codex -e --accept-source-agreements "
            "--accept-package-agreements --disable-interactivity};"
            "if(-not (& $find)){Write-Host '改用 OpenAI 官方安裝程式...' -Fore Cyan;$env:CODEX_NON_INTERACTIVE='1';"
            "irm https://chatgpt.com/codex/install.ps1 | iex}",
            r"$env:LOCALAPPDATA\Microsoft\WinGet\Links", "$c=& $find;& $c login"),
    "gemini": ("正在安裝 Google 官方 Antigravity CLI（agy）...", "irm https://antigravity.google/cli/install.ps1 | iex",
               r"$env:LOCALAPPDATA\agy\bin", "agy login"),
    "grok": ("正在安裝 xAI 官方 Grok Build（grok）...", "irm https://x.ai/cli/unified/install.ps1 | iex",
             r"$env:USERPROFILE\.grok\bin", "grok login"),
    "mistral": ("正在安裝 Mistral 官方 Vibe...",
                "$env:Path+=';'+$env:USERPROFILE+'\\.local\\bin';if(-not(Get-Command uv -EA 0)){irm https://astral.sh/uv/install.ps1 | iex};"
                "uv tool install --python 3.14 mistral-vibe",
                r"$env:USERPROFILE\.local\bin", ""),   # 登入見 _mistral_setup
    "copilot": ("正在安裝 GitHub 官方 Copilot CLI...",
                "winget install --id GitHub.Copilot -e --accept-source-agreements --accept-package-agreements --disable-interactivity",
                r"$env:LOCALAPPDATA\Microsoft\WinGet\Links", "copilot login"),
}
_LOGIN_ARGS = {"claude": "auth login", "gpt": "login", "gemini": "login", "grok": "login", "copilot": "login"}


def _mistral_setup(exe):
    """Vibe 的 `--setup` 會要人選一堆個人化設定；改走它給編輯器用的登入介面：拿到網址就開瀏覽器，等登入完成。"""
    return ("[Console]::InputEncoding=[Text.Encoding]::ASCII;$p=New-Object Diagnostics.Process;$s=$p.StartInfo;"   # 不能送出 BOM，Vibe 會看不懂
            f"$s.FileName='{exe}';$s.UseShellExecute=$false;$s.CreateNoWindow=$true;"
            "$s.RedirectStandardInput=$true;$s.RedirectStandardOutput=$true;[void]$p.Start();"
            "function Ask($id,$m,$x){$p.StandardInput.WriteLine((@{jsonrpc='2.0';id=$id;method=$m;params=$x}|ConvertTo-Json -Compress -Depth 5));"
            "while($null -ne ($l=$p.StandardOutput.ReadLine())){$r=$l|ConvertFrom-Json;if($r.id -eq $id){return $r}}};"
            "$k='browser-auth-delegated';$r=Ask 1 'initialize' @{protocolVersion=1;clientCapabilities=@{_meta=@{$k=$true}}};"
            "$r=Ask 2 'authenticate' @{methodId=$k;_meta=@{action='start'}};$a=$r.result._meta.$k;"
            "if($a.signInUrl -like 'https://*'){Write-Host $a.signInUrl;if($a.userCode){Write-Host ('網頁要代碼的話，輸入：'+$a.userCode)};Start-Process $a.signInUrl;"
            "$r=Ask 3 'authenticate' @{methodId=$k;_meta=@{action='complete';attemptId=$a.attemptId}};"
            "if($r.result._meta.$k.status -eq 'completed'){$global:LASTEXITCODE=0}};"
            "if($r.error){Write-Host $r.error.message -Fore Red};if(-not $p.HasExited){$p.Kill()}")


def _login_cmd(agent, mode, cfg):
    acct = CLI[agent]["account"]
    hello = f"Write-Host '接著會開啟瀏覽器，請登入你的 {acct}。' -Fore Cyan;"
    if mode == "install":
        msg, inst, bindir, login = _INSTALL[agent]
        if agent == "mistral":
            login = _mistral_setup("vibe-acp.exe")
        return (f"Write-Host '{msg}' -Fore Cyan;{inst};"
                "$env:Path=[Environment]::GetEnvironmentVariable('Path','User')+';'+$env:Path+';'+\"" + bindir + "\";"
                + hello + _ASSUME_FAIL + login + ";" + _DONE)
    exe = find_cli(agent, cfg)
    safe = exe.replace("'", "''")   # PowerShell 單引號字串跳脫
    if agent == "gpt" and mode == "device":   # 代碼登入：不靠瀏覽器連回這台電腦，被防火牆擋住或想用手機登入時用
        return _ASSUME_FAIL + f"& '{safe}' login --device-auth;" + _DONE
    if agent == "mistral":
        return hello + _ASSUME_FAIL + _mistral_setup(os.path.join(os.path.dirname(safe), "vibe-acp.exe")) + ";" + _DONE
    return hello + _ASSUME_FAIL + f"& '{safe}' {_LOGIN_ARGS[agent]};" + _DONE


_LOGOUT_ARGS = {"claude": ("auth", "logout"), "gpt": ("logout",), "gemini": ("logout",), "grok": ("logout",),
                "mistral": ("logout",)}


def _forget(agent):
    """登入、登出都可能換了帳號：上一個帳號的方案、模型和額度不能留給下一個。"""
    for cache in (_login_cache, _slow_cache, low_left, _left_cache):
        cache.pop(agent, None)
    for k in [k for k in list(_info_cache) if k[0] == agent]:
        _info_cache.pop(k, None)


def logout(agent, cfg):
    """用官方工具登出這台電腦上的帳號，再實際檢查一次；沒有真的登出就丟 ProviderError。"""
    if agent not in CLI:
        raise ProviderError("未知的 AI")
    exe = find_cli(agent, cfg)
    if (_jobs.get(agent) or {}).get("mode") != "install":
        login_stop(agent)   # 還在等登入的程式先結束，不然登出後可能又被它登入
    try:
        if agent == "copilot":   # 沒有登出指令，要透過背景服務
            r = _copilot_rpc(exe, "account.logoutCurrent")[0]
            ok, why = r is not None and "_error" not in str(r), "" if r is None else str(r)[-300:]
        else:
            r = _run([exe, *_LOGOUT_ARGS[agent]])
            ok, why = r.returncode == 0, (r.stderr or r.stdout or "").strip()[-300:]
    except (OSError, subprocess.SubprocessError) as e:
        ok, why = False, _why(e)
    _forget(agent)
    if ok and env_login(agent):
        raise ProviderError(f"{AI[agent]['name']} 的帳號已登出，但這台電腦設了環境變數 {env_login(agent)}，官方工具會一直用它登入。要完全登出，請到 Windows 的環境變數設定刪掉它")
    if _check_login(agent, exe) or not ok:
        raise ProviderError(f"{AI[agent]['name']} 沒有登出成功：{why or '官方工具仍然顯示已登入'}")


def open_login(agent, mode, cfg):
    """terminal = 舊做法：開一個看得見的終端機視窗（App 內的登入視窗不能用時的備案）。"""
    if agent not in CLI:
        raise ProviderError("未知的 AI")
    _installing(agent)
    _forget(agent)
    open_console(_login_cmd(agent, mode, cfg))


# ---- App 內的登入視窗：在背景跑安裝 / 登入，輸出顯示在 App 的視窗裡，不跳出黑色終端機 ----
_ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*(\x07|\x1b\\)|\x1b[()][A-Z0-9]|\r")
_URL = re.compile(r"https?://[^\s'\"<>）)\]]+")
_CODE = re.compile(r"[A-Z0-9]{4}-[A-Z0-9]{4,6}")   # 代碼登入要使用者輸入的一次性代碼
_jobs = {}
_jobs_lock = threading.Lock()


def _installing(agent):
    job = _jobs.get(agent)
    if job and job["mode"] == "install" and job["proc"].poll() is None:
        raise ProviderError(f"{CLI[agent]['name']} 還在安裝，中途打斷會裝到一半壞掉。請等它裝完再登入")


def login_start(agent, mode, cfg):
    if agent not in CLI:
        raise ProviderError("未知的 AI")
    with _jobs_lock:
        if mode != "install":
            _installing(agent)
        old = _jobs.get(agent)
        if old and old["proc"].poll() is None:
            if old["mode"] == "install":   # 又按一次安裝：看原本那個的進度，不重裝
                return True
            _kill_tree(old["proc"])
        before = loginwin.login_windows()
        cmd = "[Console]::OutputEncoding=[Text.Encoding]::UTF8;$ProgressPreference='SilentlyContinue';" + \
              _login_cmd(agent, mode, cfg) + ";exit $LASTEXITCODE"
        env = dict(os.environ, NO_COLOR="1", TERM="dumb", PYTHONIOENCODING="utf-8")
        p = subprocess.Popen(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", cmd],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                             encoding="utf-8", errors="replace", bufsize=1, env=env,
                             creationflags=CREATE_NO_WINDOW, cwd=os.path.expanduser("~"))
        job = {"proc": p, "lines": [], "n": 0, "urls": [], "mode": mode, "done": False, "rc": None, "shown": False, "started": time.time()}
        _jobs[agent] = job
    _forget(agent)

    def pump():
        for raw in p.stdout:
            line = _ANSI.sub("", raw).rstrip()
            if not line.strip():
                continue
            with _jobs_lock:
                job["lines"] = (job["lines"] + [line[:500]])[-300:]
                job["n"] += 1
                for u in _URL.findall(line):
                    u = u.rstrip(".,;")
                    if u not in job["urls"]:
                        job["urls"].append(u)
                        if not job["shown"] and loginwin.is_login_url(u):   # 登入網頁出現 → 彈到最前面（只做一次）
                            job["shown"] = True
                            threading.Thread(target=loginwin.show, args=(u, mode != "device", before), daemon=True).start()
        job["rc"] = p.wait()
        _forget(agent)   # 要在 done 之前：畫面看到 done 會馬上查登入狀態
        job["done"] = True
    threading.Thread(target=pump, daemon=True).start()
    return True


def login_poll(agent, since=0):
    job = _jobs.get(agent)
    if not job:
        return {"none": True}
    with _jobs_lock:
        lines = job["lines"]
        text = "\n".join(lines).lower()
        code = next((l.strip() for l in lines if _CODE.fullmatch(l.strip())), "") if job["mode"] == "device" else ""
        return {"lines": lines[max(0, since - job["n"] + len(lines)):], "total": job["n"],   # 只留最後 300 行，since 是從頭算的
                 "urls": list(job["urls"]), "done": job["done"],
                "rc": job["rc"], "mode": job["mode"], "code": code,
                # 有些登入程式一定要真正的終端機才能跑：提示改用終端機視窗
                "need_terminal": job["done"] and job["rc"] not in (0, None) and any(
                    w in text for w in ("raw mode", "not a tty", "isatty", "stdin is not", "requires a terminal",
                                        "interactive terminal", "inappropriate ioctl", "no console"))}


def login_input(agent, text):
    job = _jobs.get(agent)
    if not job or job["done"]:
        raise ProviderError("登入程式已經結束")
    try:
        job["proc"].stdin.write(str(text)[:2000] + "\n")
        job["proc"].stdin.flush()
    except OSError:
        raise ProviderError("送不出去：登入程式已經結束")


def login_stop(agent):
    job = _jobs.get(agent)
    if job and job["proc"].poll() is None:
        _kill_tree(job["proc"])


def open_console(cmd: str):
    """開一個看得見的 PowerShell 視窗（給使用者安裝 / 登入用）。"""
    subprocess.Popen(["powershell", "-NoExit", "-NoProfile", "-Command", cmd],
                     creationflags=subprocess.CREATE_NEW_CONSOLE, cwd=os.path.expanduser("~"))


# ---------------- 統一入口 ----------------
def call(agent, system, prompt, cfg, cwd=None, tools="", max_tokens=1500, model_override=None, timeout=420, web=False,
         cancel=None, thread=None, edited=None, effort=None, hide=(), see=""):
    """edited：見 call_claude。cancel：threading.Event，設定後立刻結束正在跑的 AI 程式（寫程式階段的「停止」按鈕）。thread：見 call_codex。
    effort：想多深。合併問題這類小雜事指定 low；其他照使用者在 AI 卡片選的，沒選就是 high（Mistral 太慢，沒選是 low）。Grok 固定 low，Copilot 沒得選。"""
    if agent not in AI:
        raise ProviderError(f"{agent} 已從程式移除，這筆舊紀錄無法繼續，請按「＋ 新的問題」重新開始。")
    effort = effort or cfg.get(f"{agent}_effort") or ("low" if agent == "mistral" else "high")
    system, prompt = (x.encode("utf-8", "replace").decode("utf-8").replace("\0", " ") for x in (system, prompt))   # 半個表情符號寫不進檔案、NUL 字元不能放進指令，都會讓整次發言失敗
    if agent == "claude":
        return call_claude(prompt, system, model_override or cfg["claude_model"], cwd, tools,
                           cfg.get("claude_path", ""), timeout, web=web, cancel=cancel, edited=edited, effort=effort, hide=hide, see=see)
    if agent in ("grok", "mistral", "copilot"):
        return {"grok": call_grok, "mistral": call_mistral, "copilot": call_copilot}[agent](
            system, prompt, cfg, timeout, web=web, cancel=cancel, **({"effort": effort} if agent == "mistral" else {}))
    if cli_mode(agent, cfg):
        if agent == "gpt":
            return call_codex(system, prompt, cfg, timeout, web=web, cancel=cancel, thread=thread, effort=effort)
        return call_agy(system, prompt, cfg, timeout, cancel=cancel, effort=effort)   # Gemini（agy）本身就會用 Google 搜尋，沒有開關
    if cancel is not None and cancel.is_set():
        raise Cancelled("已停止")
    return call_api(agent, [{"role": "system", "content": system}, {"role": "user", "content": prompt}],
                    cfg, max_tokens=max_tokens, timeout=timeout)


def test(agent, cfg) -> str:
    """測試連線，不消耗 token。"""
    if cli_mode(agent, cfg):
        exe = find_cli(agent, cfg)
        ok = logged_in(agent, cfg, fresh=True)
        if ok is None:
            raise ProviderError("電腦太忙，查太久了，請再按一次")
        if not ok:
            raise ProviderError(f"已安裝，但還沒登入 {CLI[agent]['account']}。請先按「登入」。")
        r = subprocess.run([exe, "--version"], capture_output=True, text=True, timeout=30,
                           creationflags=CREATE_NO_WINDOW, stdin=subprocess.DEVNULL)
        return f"✓ 已用{CLI[agent]['account']}登入（{((r.stdout or '').strip().splitlines() or [''])[0][:60]}）"
    base, model, key = _api_conf(agent, cfg)
    if not key:
        raise ProviderError("尚未填入 API key")
    j = _http(base + "/models", key, timeout=30)
    ids = [m.get("id", "").replace("models/", "") for m in j.get("data", [])]
    if model in ids or not ids:
        return f"✓ 連線成功，模型 {model} 可用"
    hint = ", ".join(i for i in ids if agent in i or "flash" in i or "pro" in i)[:300] or ", ".join(ids[:8])
    return f"⚠ 金鑰有效，但找不到模型「{model}」。可用的例如：{hint}"


def configured(agent, cfg, wait=True):
    if cli_mode(agent, cfg):
        return logged_in(agent, cfg, wait=wait)
    return bool(cfg.get(f"{agent}_api_key_enc"))
