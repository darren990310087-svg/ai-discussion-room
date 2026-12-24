"""設定、加密（Windows DPAPI）與辯論紀錄存放。"""
import base64
import ctypes
import ctypes.wintypes as wt
import hashlib
import shutil
import json
import os
import re
import threading
import time
import zlib

APP_NAME = "ClaudeMuseArena"
APP_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), APP_NAME)
CONFIG_PATH = os.path.join(APP_DIR, "config.json")
os.makedirs(APP_DIR, exist_ok=True)

_lock = threading.Lock()

DEFAULT_CONFIG = {
    "gpt_base_url": "https://api.openai.com/v1",
    "gpt_model": "gpt-5-mini",
    "gpt_api_key_enc": "",
    "gpt_auth": "cli",           # cli = 本機 Codex CLI（ChatGPT 帳號登入，不用 API）；key = OpenAI API key
    "gpt_cli_path": "",
    "gpt_cli_model": "",         # 空白 = Codex 預設模型
    "gemini_auth": "cli",        # cli = 本機 agy（Google 帳號登入，不用 API）；key = AI Studio API key
    "gemini_cli_path": "",
    "gemini_cli_model": "",      # 空白 = agy 預設模型
    "gemini_base_url": "https://generativelanguage.googleapis.com/v1beta/openai",
    "gemini_model": "gemini-flash-latest",
    "gemini_api_key_enc": "",
    "claude_path": "",
    "claude_model": "sonnet",
    "grok_cli_path": "",
    "grok_cli_model": "",        # 空白 = Grok 預設模型
    "mistral_cli_path": "",
    "mistral_cli_model": "",     # 空白 = Vibe 預設模型
    "copilot_cli_path": "",
    "copilot_cli_model": "",     # 空白 = Copilot 自動選
    "claude_effort": "", "gpt_effort": "", "gemini_effort": "", "mistral_effort": "",   # 思考強度；空白 = 自動（見 providers.call）
    "code_budget": 250000,    # 共同寫程式階段的 token 上限
    "review_rounds": 2,       # 程式審查最多幾輪
    # 額度保護預設值
    "max_rounds": 4,          # 一輪 = 每個 AI 各發言一次
    "token_budget": 60000,    # 整場辯論 token 上限（% 模式時只算查不到 % 的 AI，例如 Claude）
    "quota_mode": "percent",  # percent = 用「% 額度」當上限；tokens = 用 Token 數
    "quota_pct": 10,          # 討論：每個 AI 最多用掉幾 % 額度
    "code_quota_pct": 10,     # 寫程式：每個 AI 最多再用掉幾 % 額度
    "reply_words": 600,       # 每次發言大約幾個字
    "claude_tools_first_turn": True,
    "final_synthesis": True,
    # 常駐規則檔清單：每次都會重新讀取，給所有 AI 遵守（空的 = 不用）。討論、寫程式、做文件各一份
    "rules_paths": [], "rules_code": None, "rules_doc": None,
}

HARD_MAX_ROUNDS = 8
HARD_MAX_BUDGET = 300000
HARD_MAX_CODE_BUDGET = 1000000
HARD_MAX_REVIEW = 4


# ---------- DPAPI ----------
class _Blob(ctypes.Structure):
    _fields_ = [("cbData", wt.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]


def _blob(data: bytes) -> _Blob:
    buf = ctypes.create_string_buffer(data, len(data))
    return _Blob(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char)))


def protect(text: str) -> str:
    if not text:
        return ""
    src, out = _blob(text.encode("utf-8")), _Blob()
    if not ctypes.windll.crypt32.CryptProtectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
        raise OSError("CryptProtectData failed")
    data = ctypes.string_at(out.pbData, out.cbData)
    ctypes.windll.kernel32.LocalFree(out.pbData)
    return base64.b64encode(data).decode()


def unprotect(enc: str) -> str:
    if not enc:
        return ""
    try:
        src, out = _blob(base64.b64decode(enc)), _Blob()
        if not ctypes.windll.crypt32.CryptUnprotectData(ctypes.byref(src), None, None, None, None, 0, ctypes.byref(out)):
            return ""
        data = ctypes.string_at(out.pbData, out.cbData)
        ctypes.windll.kernel32.LocalFree(out.pbData)
        return data.decode("utf-8")
    except Exception:
        return ""


# ---------- config ----------
class _Unread(dict):
    """設定檔在，但暫時讀不到時的預設值：可以先用，不能存，不然會把原本的設定全蓋掉。"""


config_bad = []   # 這次開 App 發現設定檔壞掉時，原檔改名保留在哪裡（畫面會提醒）


def _saved_config():
    """設定檔的內容；沒有這個檔案、或壞掉已經改名保留 → {}；讀不到 → None。
    讀取、判斷、改名在同一把鎖裡做完：中間不能讓別人存進新的設定，不然會把新的當成壞的搬走。"""
    with _lock:
        try:
            saved = _retry(lambda: _load_json(CONFIG_PATH))
        except FileNotFoundError:
            return {}
        except OSError:
            return None
        except ValueError:
            saved = None
        if isinstance(saved, dict):
            return saved
        bad = CONFIG_PATH + time.strftime(".bad-%Y%m%d-%H%M%S")
        try:
            _retry(lambda: os.replace(CONFIG_PATH, bad))
        except OSError:
            return None
        config_bad[:] = [os.path.basename(bad)]
        return {}


# Gemini 和 Mistral 的官方工具也能選別家的模型（Claude、DeepSeek…）。不列也不用：在 Gemini 卡片選 Claude，等於兩個 Claude 互相審查
_OWN = {"gemini": "gemini", "mistral": "[sx]tral"}   # [sx]tral：Mistral 自家的 Codestral、Devstral、Pixtral 也算


def own_model(agent, mid) -> bool:
    return agent not in _OWN or bool(re.search(_OWN[agent], mid or "", re.I))


def load_config() -> dict:
    cfg = {**DEFAULT_CONFIG, "rules_paths": [], "rules_code": [], "rules_doc": []}
    saved = _saved_config()
    if saved is None:
        return _Unread(cfg)
    if saved:
        try:
            cfg["rules_code"] = cfg["rules_doc"] = None
            for k, v in saved.items():
                if k in cfg:
                    cfg[k] = v
            if cfg["reply_words"] == 220:   # shortcut: 舊版的預設值，太短會逼 AI 把推理刪掉；真的想要 220 字的人改填 219 或 221
                cfg["reply_words"] = DEFAULT_CONFIG["reply_words"]
            for a in _OWN:   # 以前選到別家的：改回預設
                if not own_model(a, cfg[f"{a}_cli_model"]):
                    cfg[f"{a}_cli_model"] = ""
            old = saved.get("rules_path")   # 舊版只能放一個：搬進清單
            if isinstance(old, str) and old and "rules_paths" not in saved:
                cfg["rules_paths"] = [old]
            if not isinstance(cfg["rules_paths"], list):
                cfg["rules_paths"] = []
            cfg["rules_paths"] = [p for p in cfg["rules_paths"] if isinstance(p, str) and p]
            for k in ("rules_code", "rules_doc"):   # 舊版三種共用一份：分開時先照原本的，不會突然少掉規則
                cfg[k] = [p for p in cfg[k] if isinstance(p, str) and p] if isinstance(cfg[k], list) else list(cfg["rules_paths"])
            if any(k.startswith("google_") or k == "refresh_token_enc" for k in saved):
                save_config(cfg)   # 清掉舊版 Google 登入留下的用戶端密碼與登入憑證
        except Exception:
            pass
    return cfg


def save_config(cfg: dict) -> None:
    if isinstance(cfg, _Unread):
        raise ValueError("設定檔暫時讀不到（可能正被防毒或備份程式使用），為了不蓋掉原本的設定，這次沒有儲存。請稍後再試")
    with _lock:
        tmp = CONFIG_PATH + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cfg, f, ensure_ascii=False, indent=2)
        _retry(lambda: os.replace(tmp, CONFIG_PATH))


# 每台裝置（電腦、每支手機）各記各的設定。程式位置、API 網址和金鑰不在裡面：手機改得到的話，就能讓電腦執行別的程式，或把金鑰送到別的地方
DEVICE_KEYS = {"claude_model", "gpt_cli_model", "gemini_cli_model", "grok_cli_model", "mistral_cli_model", "copilot_cli_model",
               "claude_effort", "gpt_effort", "gemini_effort", "mistral_effort", "reply_words", "review_rounds", "claude_tools_first_turn", "final_synthesis"}


def with_device(cfg, dev) -> dict:
    """電腦的設定，換上那支手機自己的設定。"""
    return {**cfg, **{k: v for k, v in (dev or {}).items() if k in DEVICE_KEYS}}


_edit = threading.Lock()


def edit_config(change) -> dict:
    """改設定都走這裡：讀 → 改 → 存一次做完，兩個設定同時改才不會互相蓋掉。change(cfg) 直接改 cfg。"""
    with _edit:
        cfg = load_config()
        change(cfg)
        save_config(cfg)
        return cfg


# ---------- 開新問題時的選項（記住上次的選擇）----------
# App 每次啟動用不同的連接埠，瀏覽器的 localStorage 會跟著換 → 存不住，所以改存成檔案
PREFS_PATH = os.path.join(APP_DIR, "ui_prefs.json")
_AIS = ("claude", "gpt", "gemini", "grok", "mistral", "copilot")


def _num(v, lo, hi):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return max(lo, min(f, hi)) if f == f else None


def clean_prefs(p) -> dict:
    """只留認得的欄位、限制長度與範圍（這個檔案的內容來自網頁畫面）。"""
    p, out = p if isinstance(p, dict) else {}, {}
    sel = p.get("sel") if isinstance(p.get("sel"), dict) else {}
    out["sel"] = {}
    for a in _AIS:
        s = sel.get(a)
        if not isinstance(s, dict):
            continue
        o = {"on": bool(s.get("on")), "role": str(s.get("role") or "")[:40], "custom": str(s.get("custom") or "")[:200]}
        if _num(s.get("pct"), 0.5, 100) is not None:
            o["pct"] = _num(s["pct"], 0.5, 100)
        if _num(s.get("tok"), 1000, HARD_MAX_BUDGET) is not None:
            o["tok"] = int(_num(s["tok"], 1000, HARD_MAX_BUDGET))
        if _num(s.get("code"), 1, 100) is not None:   # 寫程式上限，每個 AI 分開
            o["code"] = _num(s["code"], 1, 100)
        if _num(s.get("codeTok"), 2000, HARD_MAX_CODE_BUDGET) is not None:
            o["codeTok"] = int(_num(s["codeTok"], 2000, HARD_MAX_CODE_BUDGET))
        out["sel"][a] = o
    a = p.get("auto") if isinstance(p.get("auto"), dict) else None
    if a is not None:
        out["auto"] = {"on": bool(a.get("on")), "pct": _num(a.get("pct"), 0.5, 50) or 5,
                       "tok": int(_num(a.get("tok"), 2000, 300000) or 30000), "max": int(_num(a.get("max"), 1, 20) or 5)}
    if isinstance(p.get("rsi"), dict):   # RSI 自己的額度上限（跟主畫面分開）：每輪討論 pct、每輪寫程式和審查 code、整次最多 all
        out["rsi"] = {a: {**{k: _num(v.get(k), 1, 100) for k in ("pct", "code", "all") if _num(v.get(k), 1, 100) is not None},
                          **({"on": v["on"]} if isinstance(v.get("on"), bool) else {}),   # RSI 自己的參加開關
                          **{k: str(v[k] or "")[:n] for k, n in (("role", 40), ("custom", 200), ("model", 81), ("effort", 10)) if k in v}}   # RSI 自己的身份、模型和思考強度
                      for a, v in p["rsi"].items() if a in _AIS and isinstance(v, dict)}
    for k in ("web", "clarify", "endless", "drop", "rulesOpen", "rsiJump", "rsiTalk"):
        if k in p:
            out[k] = bool(p[k])
    if p.get("webEng") in ("builtin", "ego"):
        out["webEng"] = p["webEng"]
    if p.get("qMode") in ("percent", "tokens"):
        out["qMode"] = p["qMode"]
    if _num(p.get("rounds"), 1, HARD_MAX_ROUNDS) is not None:
        out["rounds"] = int(_num(p["rounds"], 1, HARD_MAX_ROUNDS))
    return out


def load_prefs() -> dict:
    try:
        return clean_prefs(_read_json(PREFS_PATH))
    except (OSError, ValueError):
        return {}


_prefs_rev = [0]   # 這次開 App 以來收到的最新版本號


def save_prefs(p, rev=None) -> bool:
    """rev：畫面送來的遞增版本號。比已存的舊（兩個請求順序顛倒）就不存，免得新的選擇被舊的蓋掉。"""
    p = clean_prefs(p)
    with _lock:
        if rev is not None:
            try:
                rev = int(rev)
            except (TypeError, ValueError):
                rev = None
        if rev is not None:
            if rev <= _prefs_rev[0]:
                return False
            _prefs_rev[0] = rev
        with open(PREFS_PATH + ".tmp", "w", encoding="utf-8") as f:
            json.dump(p, f, ensure_ascii=False, indent=2)
        _retry(lambda: os.replace(PREFS_PATH + ".tmp", PREFS_PATH))
    return True


def reset_prefs() -> None:
    with _lock:
        try:
            _retry(lambda: os.remove(PREFS_PATH))
        except FileNotFoundError:
            pass


# ---------- 本機使用者（不需要登入）----------
def local_user() -> dict:
    """App 不再用 Google 登入：紀錄都存在這台電腦的「本機使用者」底下。
    第一次執行時，把以前用 Google 帳號登入時的紀錄（討論、寫程式的還原點）複製過來，舊資料夾保留不刪。"""
    mine = os.path.dirname(user_dir("local"))
    flag = os.path.join(mine, ".migrated")
    if not os.path.exists(flag):
        base = os.path.join(APP_DIR, "users")
        for name in os.listdir(base):
            src = os.path.join(base, name)
            if os.path.normcase(src) == os.path.normcase(mine) or not os.path.isdir(src):
                continue
            for sub in ("debates", "snapshots"):
                s = os.path.join(src, sub)
                if not os.path.isdir(s):
                    continue
                os.makedirs(os.path.join(mine, sub), exist_ok=True)
                for f in os.listdir(s):
                    dst = os.path.join(mine, sub, f)
                    if f.endswith(".json") and not os.path.exists(dst):
                        shutil.copy2(os.path.join(s, f), dst)
        open(flag, "w").close()
    name = os.environ.get("USERNAME") or "本機使用者"
    return {"sub": "local", "email": "這台電腦", "name": name, "picture": ""}


# ---------- 辯論紀錄 ----------
KEEP = 10   # 清單留幾筆不封存；多的從最舊的開始壓縮成 .arc（第一行是清單要用的欄位，後面是壓縮過的整份紀錄）


def user_dir(sub: str) -> str:
    d = os.path.join(APP_DIR, "users", hashlib.sha256(sub.encode()).hexdigest()[:16], "debates")
    os.makedirs(d, exist_ok=True)
    return d


def _retry(fn, tries=8):
    """Windows：檔案正被別的程式（防毒、備份、搜尋索引）開著時，替換或讀取會暫時被拒，等一下再試。"""
    for n in range(tries):
        try:
            return fn()
        except PermissionError:
            if n == tries - 1:
                raise
            time.sleep(0.05 * (n + 1))


def _dump(d) -> str:
    for left in range(5, -1, -1):
        try:
            return json.dumps(d, ensure_ascii=False, indent=1)
        except RuntimeError:   # 別的執行緒剛好加了一項：再試一次，不能讓整場因為存檔中斷
            if not left:
                raise
            time.sleep(.02)


def save_debate(sub: str, debate: dict, skip=None) -> None:
    path = os.path.join(user_dir(sub), f"{debate['id']}.json")
    with _lock:   # 讀紀錄也用同一把鎖：畫面每 1.5 秒讀一次，剛好讀到一半時 Windows 不准替換檔案，存檔就會失敗
        if skip and skip():   # 等鎖期間這筆剛被刪掉：不要寫回來
            return
        with open(path + ".tmp", "w", encoding="utf-8", errors="replace") as f:   # AI 偶爾給半個表情符號：換成 ?，不能讓整場存不進去
            f.write(_dump(debate))
            f.flush()
            os.fsync(f.fileno())   # 確定存進硬碟再替換：不然突然斷電會剩一個空檔
        try:
            _retry(lambda: os.replace(path + ".tmp", path), 20)   # 最多等 10 秒：存不進去，整場就要停下來
        except PermissionError as e:
            raise PermissionError("這場討論的紀錄正被別的程式鎖住（例如備份或防毒軟體），存不進去。請稍等一下再重試") from e
        _drop(path[:-5] + ".arc")   # 有新內容了，封存的那份就過期了


def _drop(path):
    """刪掉一個紀錄檔；要拿著 _lock 呼叫。"""
    if os.path.exists(path):
        _retry(lambda: os.remove(path))
    _summary.pop(path, None)


def _row(j):
    kept = j.get("kept")
    c = j.get("code") or {}
    return {"id": j["id"], "topic": j["topic"], "status": j["status"], "created": j.get("created", 0), "kept": kept if isinstance(kept, (int, float)) else 0,
            "folder": (not c.get("doc") and c.get("folder")) or j.get("folder") or ""}   # 手機選專案資料夾用


def _load_arc(path, head=False):
    with open(path, "rb") as f:
        first = f.readline()
        try:
            return json.loads(first if head else zlib.decompress(f.read()))
        except zlib.error as e:
            raise ValueError(str(e)) from None


def _load_json(path):
    with open(path, encoding="utf-8") as f:   # 一定要關好：壞檔出錯時還開著的話，Windows 不准改名保留
        return json.load(f)


def _read_json(path):
    with _lock:
        return _retry(lambda: _load_arc(path, head=True) if path.endswith(".arc") else _load_json(path))


_summary = {}   # 紀錄檔 -> ((修改時間, 大小), 清單要用的欄位)：沒變的不用整份重讀


def list_debates(sub: str) -> list:
    out = []
    d = user_dir(sub)
    for name in os.listdir(d):
        if not name.endswith((".json", ".arc")) or name.endswith(".arc") and os.path.exists(os.path.join(d, name[:-4] + ".json")):
            continue
        try:
            path = os.path.join(d, name)
            st = os.stat(path)
            sig = (st.st_mtime_ns, st.st_size)
            if _summary.get(path, (None,))[0] != sig:
                try:
                    row = _row(_read_json(path))
                except (ValueError, KeyError, TypeError, AttributeError):   # 壞掉的紀錄也要列出來：不然看不到、也刪不掉
                    row = {"id": name.rsplit(".", 1)[0], "topic": f"⚠ 這筆紀錄讀不到（{name} 可能壞掉了，可以刪除）", "status": "error", "created": st.st_mtime, "kept": 0}
                _summary[path] = (sig, row)
            out.append(dict(_summary[path][1], archived=name.endswith(".arc"), at=st.st_mtime))   # at：畫面用來看開著的那場有沒有新進度
        except FileNotFoundError:
            pass
        except OSError:   # 還在、只是暫時讀不到：用上次的，不能從清單消失，看起來像被刪掉
            row = _summary.get(path, (None, {"id": name.rsplit(".", 1)[0], "topic": "⚠ 這筆紀錄暫時讀不到（檔案被別的程式鎖住），請稍後再看", "status": "error", "created": time.time(), "kept": 0}))[1]
            out.append(dict(row, archived=name.endswith(".arc")))
    out.sort(key=lambda x: x["kept"] or x["created"], reverse=True)
    return out


def archive_old(sub: str, busy=()) -> list:
    """清單只留 10 筆，多的從最舊的開始封存，回傳清單。正在跑、等使用者回答、寫到一半的不封存（改封存下一筆，總數還是 10）；讀不到的壞檔也不動。"""
    rows = list_debates(sub)
    more = sum(not r["archived"] for r in rows) - KEEP
    for row in rows[:0:-1]:   # 最新的一筆一定留著
        if more <= 0:
            break
        if row["archived"] or row["id"] in busy or row["status"] in ("running", "waiting"):
            continue
        base = os.path.join(user_dir(sub), row["id"])
        try:
            with _lock:
                raw = _retry(lambda: _read_bytes(base + ".json"))
                j = json.loads(raw)
                if j["status"] in ("running", "waiting") or j.get("stage") == "coding":
                    continue
                with open(base + ".arc.tmp", "wb") as f:
                    f.write(json.dumps(_row(j)).encode() + b"\n" + zlib.compress(raw))
                    f.flush()
                    os.fsync(f.fileno())   # 確定寫進硬碟了，才能刪原本的
                _retry(lambda: os.replace(base + ".arc.tmp", base + ".arc"))
                _drop(base + ".json")
            row["archived"] = True
            more -= 1
        except (OSError, ValueError, KeyError, TypeError, AttributeError):   # 這次封存不了就維持原樣，下次再試
            pass
    return rows


def _read_bytes(path):
    with open(path, "rb") as f:
        return f.read()


def unarchive(sub: str, did: str) -> None:
    d = load_debate(sub, did)
    if not d:
        raise ValueError("找不到這個討論")
    d["kept"] = now()   # 排到清單最上面，才不會馬上又被封存
    save_debate(sub, d)


def load_debate(sub: str, did: str):
    path = os.path.join(user_dir(sub), f"{os.path.basename(did)}.json")
    try:
        with _lock:   # 兩種檔要一起看：中間剛好封存或取消封存，會變成兩邊都找不到
            try:
                d = _retry(lambda: _load_json(path))
            except FileNotFoundError:
                d = _retry(lambda: _load_arc(path[:-5] + ".arc"))
        return d if d.get("id") == did else None   # 換個寫法（大寫、前面加資料夾）也讀得到同一個檔：不能當成另一場，不然會同時跑兩份
    except FileNotFoundError:
        return None
    except ValueError:
        raise ValueError(f"這筆紀錄的檔案壞掉了，讀不到內容（{os.path.basename(path)}）。可以在左邊清單刪除它") from None


def delete_debate(sub: str, did: str) -> None:
    path = os.path.join(user_dir(sub), f"{os.path.basename(did)}.json")
    with _lock:   # 和存檔、讀檔用同一把鎖：畫面剛好在讀這筆時，Windows 不准刪
        _drop(path)
        _drop(path[:-5] + ".arc")


def now() -> float:
    return time.time()
