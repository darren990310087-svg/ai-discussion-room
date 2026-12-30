"""AI協作討論室的進入點：啟動本機伺服器，再打開 App 視窗。"""
import base64
import ctypes
import ctypes.wintypes as wt
import gzip
import hashlib
import json
import mimetypes
import os
import re
import secrets
import subprocess
import sys
import threading
import time
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import devmode
import engine
import loginwin
import phone
import providers
import rsi
import rules
import storage
import syntaxcheck
import websearch

# 有些電腦的登錄檔被其他軟體改成 text/plain，瀏覽器就不執行，畫面一片空白 → 固定用正確的類型
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/css", ".css")
mimetypes.add_type("application/vnd.android.package-archive", ".apk")
BASE = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
UI_DIR = os.path.join(BASE, "ui")
WINDOW = os.path.join(BASE, "aidiscuss-window.exe")   # window/ 編譯出來的
TOKEN = secrets.token_urlsafe(24)
STATE = {"user": None, "last_beat": time.time(), "port": 0}
MAX_BODY = 16 * 1024 * 1024   # 單次請求上限，避免被塞爆記憶體
# 畫面只從本機自己的檔案載入：擋掉外部腳本、被別的網站嵌入（iframe）、把資料送去別處
SEC_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                               "img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; "
                               "form-action 'none'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Resource-Policy": "same-origin",
}

def public_config(cfg, wait=True):
    c = {k: v for k, v in cfg.items() if not k.endswith("_enc")}
    for a in ("gpt", "gemini"):
        c[f"{a}_api_key_set"] = bool(cfg.get(f"{a}_api_key_enc"))
    c["ready"] = {a: providers.configured(a, cfg, wait) for a in providers.AI}
    c["roles"] = {k: v[0] for k, v in engine.ROLES.items()}
    c["pct_ais"] = list(providers.PCT_AIS)   # 查得到剩餘 % 的 AI（其他的用 Token 數當上限）
    c["cli"] = providers.cli_state(cfg, wait)   # 每個 AI 各自的安裝 / 登入狀態（None = 檢查中）
    c["ego"] = websearch.available()   # 有沒有裝 ego lite（上網查資料的「ego 瀏覽器」選項）
    c["admin"] = bool(ctypes.windll.shell32.IsUserAnAdmin())   # 用系統管理員身分執行：Edge 打不開要跑程式的網頁，畫面要提醒
    c["ui_prefs"] = storage.load_prefs()   # 上次開新問題時的選擇
    c["rules"] = {k: engine.rules_status(cfg[v], k) for k, v in engine.RULE_KEYS.items()}   # 已加入的常駐規則檔（畫面上的清單，三種模式各一份）
    c["config_bad"] = "".join(storage.config_bad)   # 設定檔壞掉、已改用預設值：原檔的新名稱
    c["dev"] = devmode.is_on()
    c["dev_source"] = devmode.source_dir() if c["dev"] else ""
    if STATE.get("rebuild_failed"):
        c["rebuild_failed"] = True
    return c


def apply_settings(cfg, body):
    """把設定頁送來的欄位檢查過後寫進 cfg（只認得列出來的欄位，數字限制在範圍內）。"""
    for k in ("gpt_base_url", "gpt_model", "gemini_base_url", "gemini_model", "claude_path", "claude_model",
              "gpt_cli_path", "gpt_cli_model", "gemini_cli_path", "gemini_cli_model",
              "grok_cli_path", "grok_cli_model", "mistral_cli_path", "mistral_cli_model", "copilot_cli_path", "copilot_cli_model"):
        if k in body:
            v = str(body[k]).strip()
            # 模型名稱會當成命令列參數傳給 AI 程式：只允許正常字元，且不能以 - 開頭（避免被當成選項）
            if k.endswith("model") and v and not re.fullmatch(r"[A-Za-z0-9][\w.:/\[\]-]{0,80}", v):
                raise ValueError(f"模型名稱「{v[:40]}」格式不正確")
            cfg[k] = v
    for a in ("claude", "gpt", "gemini", "mistral"):
        if body.get(f"{a}_effort") in ("", *providers._EFFORTS):
            cfg[f"{a}_effort"] = body[f"{a}_effort"]
    for a in ("gpt", "gemini"):
        if body.get(f"{a}_auth") in ("cli", "key"):
            cfg[f"{a}_auth"] = body[f"{a}_auth"]
    for k, lo, hi in (("reply_words", 60, 2000),
                      ("code_budget", 20000, storage.HARD_MAX_CODE_BUDGET),
                      ("review_rounds", 1, storage.HARD_MAX_REVIEW)):
        if k in body:
            cfg[k] = max(lo, min(int(body[k]), hi))
    if "code_quota_pct" in body:
        cfg["code_quota_pct"] = max(1.0, min(float(body["code_quota_pct"]), 100.0))
    for k in ("claude_tools_first_turn", "final_synthesis"):
        if k in body:
            cfg[k] = bool(body[k])
    for a in ("gpt", "gemini"):
        if body.get(f"{a}_api_key"):
            cfg[f"{a}_api_key_enc"] = storage.protect(body[f"{a}_api_key"].strip())


def rsi_models(parts):
    """RSI 自己選的模型和思考強度 → 只給這次 RSI 用的設定，不會改到主畫面。沒選的不列，照主畫面。"""
    cfg, own, out = storage.load_config(), {}, {}
    for p in parts if isinstance(parts, list) else []:
        if isinstance(p, dict) and p.get("ai") in providers.AI:
            own.update({k: p[f] for f, k in (("model", providers.model_key(p["ai"], cfg)), ("effort", f"{p['ai']}_effort")) if isinstance(p.get(f), str)})
    apply_settings(out, own)
    return out


def sign_out(ai):
    """登出一個 AI 的帳號。正在用它討論或寫程式時不登出，不然那一場會中途出錯。"""
    if rsi.using(ai=ai):
        raise ValueError(f"RSI 正在用 {providers.AI[ai]['name']}，請先停止 RSI 再登出")
    if any(ai in s.ais() for s in list(engine._running.values())):
        raise ValueError(f"{providers.AI[ai]['name']} 正在討論、寫程式或做文件，請先停止那一場再登出")
    providers.logout(ai, storage.load_config())


def rebuild(before=None):
    if STATE.get("quit"):
        raise ValueError("已經在重新打包了")
    if engine._running or rsi.status()["on"]:
        raise ValueError("還有討論、寫程式、做文件或 RSI 在進行中，等它結束（或按停止）再重新打包")
    if before:
        before()
    log = devmode.start_rebuild()
    STATE["quit"] = True   # 讓主程式結束 → 背景打包 → 打包完自動重開
    return log


class Handler(BaseHTTPRequestHandler):
    gz = False   # 要不要壓縮：電腦自己連自己不用

    def _cfg(self):
        return storage.load_config()

    def _config(self, cfg, wait=True):
        return public_config(cfg, wait)

    def log_message(self, *a):
        pass

    def _beat(self):
        STATE["last_beat"] = time.time()

    def _send(self, code, body, ctype="application/json; charset=utf-8"):
        data = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8", "replace")
        self.send_response(code)
        if self.gz and len(data) > 1400 and "gzip" in self.headers.get("Accept-Encoding", ""):
            data = gzip.compress(data, 5)
            self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        for k, v in SEC_HEADERS.items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _host_ok(self):
        # 擋 DNS rebinding：只接受直接連到本機這個連接埠的請求
        port = STATE["port"]
        return self.headers.get("Host", "") in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _authed(self):
        if not self._host_ok():
            return False
        origin = self.headers.get("Origin")
        if origin and origin not in (f"http://127.0.0.1:{STATE['port']}", f"http://localhost:{STATE['port']}"):
            return False   # 別的網站送來的請求
        return secrets.compare_digest(self.headers.get("X-Token", ""), TOKEN)

    def _json(self):
        n = int(self.headers.get("Content-Length") or 0)
        if n < 0 or n > MAX_BODY:
            raise ValueError("資料太大")
        return json.loads(self.rfile.read(n).decode() or "{}") if n else {}

    def do_GET(self):
        try:
            self._get()
        except ValueError as e:   # 例如紀錄檔壞了：把原因告訴畫面，不要直接斷線
            self._send(400, {"error": str(e)})
        except ConnectionError:   # 畫面已經關掉或換頁
            pass
        except Exception as e:
            self._send(500, {"error": f"{type(e).__name__}: {e}"})

    def _get(self):
        u = urllib.parse.urlparse(self.path)
        path, q = u.path, urllib.parse.parse_qs(u.query)

        if not self._host_ok():
            return self._send(403, {"error": "forbidden"})
        if not path.startswith("/api/"):
            f = "index.html" if path in ("/", "") else urllib.parse.unquote(path).lstrip("/")
            full = os.path.normpath(os.path.join(UI_DIR, f))
            if not full.startswith(UI_DIR + os.sep) or not os.path.isfile(full):
                return self._send(404, {"error": "not found"})
            with open(full, "rb") as fh:
                return self._send(200, fh.read(), (mimetypes.guess_type(full)[0] or "text/plain") + "; charset=utf-8")

        if not self._authed():
            return self._send(403, {"error": "forbidden"})
        self._beat()
        user = STATE["user"]
        if path == "/api/state":
            # ?fast=1：開啟時用，不等登入檢查（還沒查完的顯示「檢查中」，畫面馬上出來）
            return self._send(200, {"user": user, "config": public_config(storage.load_config(),
                                                                          wait=q.get("fast") != ["1"])})
        if not user:
            return self._send(401, {"error": "請先登入"})
        ai = (q.get("ai") or [""])[0]
        if path == "/api/ai-info" and ai in providers.AI:   # 可用模型 + 剩餘額度；一次查一個，先查好的先顯示
            return self._send(200, providers.ai_info(ai, self._cfg(), fresh=q.get("fresh") == ["1"]))
        if path == "/api/rsi":
            return self._send(200, rsi.status())
        if path == "/api/debates":
            return self._send(200, storage.archive_old(user["sub"], {*engine._running, *engine._settling}))
        if path.startswith("/api/debate/"):
            did = path.rsplit("/", 1)[-1]
            d = engine.live(did) or storage.load_debate(user["sub"], did)
            if d:
                d = dict(engine.heal(user, d), running=did in engine._running, files=[], gone="" if did in engine._running else engine.gone(d))   # 畫面用不到附加檔內容，不要每次更新都傳
                # 跟畫面手上的一樣就只回「沒變」：整份可能有幾百 KB，每 1.5 秒問一次，手機用行動網路時會吃掉很多流量
                d.pop("collected", None)   # 收集的資料可能有好幾 MB，畫面用不到
                if d.get("code"):
                    d["code"] = {**{k: v for k, v in d["code"].items() if k != "data"}, "has_data": engine.has_data(d)}
                raw = json.dumps(d, ensure_ascii=False).encode("utf-8", "replace")
                tag = hashlib.sha1(raw).hexdigest()[:16]
                now = storage.now()   # 手機的時鐘跟這台電腦可能差幾秒：畫面算「已經多久」要用這台的
                return self._send(200, {"same": True, "clock": now} if q.get("tag") == [tag] else b'{"tag": "%s", "clock": %f, ' % (tag.encode(), now) + raw[1:])
            return self._send(404, {"error": "not found"})
        if path == "/api/phone":
            return self._send(200, phone.status())
        if path == "/api/pic":   # AI 畫的圖，直接顯示在畫面上
            with open(engine.doc_file(user, (q.get("id") or [""])[0], (q.get("name") or ["?"])[0]), "rb") as fh:
                return self._send(200, {"data": "data:image/png;base64," + base64.b64encode(fh.read()).decode()})
        return self._send(404, {"error": "not found"})

    def do_POST(self):
        """網址 → 下面的小函式（POST 表）；回傳要給畫面的內容，沒有回傳就是「好了」。"""
        if not self._authed():
            return self._send(403, {"error": "forbidden"})
        self._beat()
        path = urllib.parse.urlparse(self.path).path
        try:
            body, user, parts = self._json(), STATE["user"], path.split("/")
            if not user and path not in NO_USER:
                return self._send(401, {"error": "請先登入"})
            if path.startswith("/api/debate/") and len(parts) == 5 and parts[4] in ACTS:
                out = ACTS[parts[4]](user, parts[3], body)
                if parts[4] not in ("rerun", "export", "quota"):   # 其他的只回「好了」，引擎的回傳值不給畫面看
                    out = None
            elif path in POST:
                out = POST[path](self, user, body)
            else:
                return self._send(404, {"error": "not found"})
            return self._send(200, {"ok": True} if out is None else out)
        except engine.ReuseError as e:
            return self._send(409, {"error": str(e), "code": "reuse"})
        except engine.MismatchError as e:
            return self._send(409, {"error": str(e), "code": "mismatch", "files": e.files})
        except (ValueError, providers.ProviderError, RuntimeError) as e:
            return self._send(400, {"error": str(e)})
        except Exception as e:
            return self._send(500, {"error": f"{type(e).__name__}: {e}"})

    def _post_open_url(self, user, body):
        url = body.get("url", "")
        if url.startswith(("https://aistudio.google.com/",
                           "https://platform.openai.com/", "https://chatgpt.com/", "https://code.claude.com/",
                           "https://claude.ai/", "https://antigravity.google/", "https://tailscale.com/", "https://login.tailscale.com/", "https://lite.ego.app/",
                           "https://grok.com/", "https://console.mistral.ai/", "https://github.com/settings/copilot")):
            loginwin.show(url, opens_itself=False)   # 用預設瀏覽器打開並叫到最前面

    def _post_pick_folder(self, user, body):
        return {"folder": pick_folder()}

    def _post_pick_files(self, user, body):
        return {"files": file_info(pick("files"))}

    def _post_settings(self, user, body):
        return self._config(storage.edit_config(lambda c: apply_settings(c, body)))

    def _post_rules(self, user, body):
        """常駐規則檔：預設跳出選檔視窗加入；remove = 從清單移除（不會刪檔案）"""
        key = engine.RULE_KEYS.get(body.get("mode") or "talk")
        if not key:
            raise ValueError("不認得的模式")
        picked = [] if body.get("remove") else pick("files")   # 選完檔才讀設定：選檔視窗開著時改的其他設定才不會被蓋掉
        if not body.get("remove") and not picked:
            return public_config(storage.load_config())
        return public_config(storage.edit_config(lambda c: c.update(
            {key: [p for p in c[key] if p != body["remove"]] if body.get("remove") else engine.add_rules(c[key], picked)})))

    def _post_rules_view(self, user, body):
        """看規則檔內容：只能看清單裡的檔案"""
        p = body.get("path")
        if p in rules.BUILTIN:
            return {"name": p, "path": "內建在 App 裡", "text": rules.BUILTIN[p], "truncated": False}
        cfg = storage.load_config()
        if not any(p in cfg[k] for k in engine.RULE_KEYS.values()):
            raise ValueError("這個檔案不在常駐規則檔清單裡")
        text = engine.read_rules_file(p)
        if text is None:
            raise ValueError("讀不到這個檔案，可能被移動或刪除了")
        return {"name": os.path.basename(p), "path": p, "text": text[:engine.RULES_CAP], "truncated": len(text) > engine.RULES_CAP}

    def _post_prefs(self, user, body):
        """記住開新問題時的選項（reset = 恢復預設）"""
        if body.get("reset"):
            storage.reset_prefs()
            # 舊版可以在「設定」改的討論預設值，現在只在主畫面調整 → 一起恢復
            storage.edit_config(lambda c: c.update({k: storage.DEFAULT_CONFIG[k] for k in ("quota_mode", "quota_pct", "token_budget", "max_rounds")}))
            return {"ok": True}
        return {"saved": storage.save_prefs(body.get("prefs"), body.get("rev"))}

    def _post_ai_console(self, user, body):
        """每個 AI 分開登入：install = 官方安裝程式 + 登入；login = 只登入；device = ChatGPT 用代碼登入。"""
        # 預設在 App 的登入視窗裡跑（不跳黑色終端機）；terminal=true 才改開終端機視窗（備案）
        mode = body.get("mode") if body.get("mode") in ("install", "device") else "login"
        ai, cfg = body.get("ai"), storage.load_config()
        if mode != "install" and not providers.env_login(ai):
            if body.get("relogin"):   # 使用者確認過要換帳號：先登出，才不會沿用舊帳號
                try:
                    sign_out(ai)
                except providers.ProviderError:
                    if providers.logged_in(ai, cfg) is not False:   # 本來就沒登入：登出失敗沒關係
                        raise
            elif providers.logged_in(ai, cfg):   # 畫面以為沒登入、其實有：不能沒問過就把帳號登出
                return {"ok": True, "already": True}
        if body.get("terminal"):
            providers.open_login(body.get("ai"), mode, storage.load_config())
        else:
            providers.login_start(body.get("ai"), mode, storage.load_config())

    def _post_ai_logout(self, user, body):
        sign_out(body.get("ai"))

    def _post_ai_console_poll(self, user, body):
        return providers.login_poll(body.get("ai"), int(body.get("since") or 0))

    def _post_ai_console_input(self, user, body):
        providers.login_input(body.get("ai"), body.get("text", ""))

    def _post_open_login_url(self, user, body):
        """登入視窗裡偵測到的網址：只開 https"""
        url = str(body.get("url") or "")
        if re.fullmatch(r"https://[^\s\"'<>]{4,2000}", url):
            os.startfile(url)

    def _post_dev_unlock(self, user, body):
        if body.get("off"):
            devmode.lock()
            return {"dev": False}
        if not devmode.unlock(body.get("password", "")):
            raise ValueError("密碼錯誤")
        return {"dev": True, "source": devmode.source_dir()}

    def _post_dev_rebuild(self, user, body):
        if not devmode.is_on():
            raise ValueError("要先開啟開發者模式")
        return {"ok": True, "log": rebuild()}

    def _post_rsi(self, user, body):
        act = body.get("act")
        if act == "start":
            body["device"] = rsi_models(body.get("participants"))
            rsi.start(user, body.get("participants"), body.get("rounds"), body.get("focus"), body)
        elif act == "stop":
            rsi.stop()
        elif act == "pause":
            rsi.pause(body.get("on"))
        elif act == "add":
            rsi.add(user, str(body.get("ai") or ""), body.get("pct"))
        elif act == "discard":
            rsi.discard()
        elif act == "apply":   # 寫進真正的程式碼，接著重新打包並重開
            picks = body.get("picks")
            rebuild(lambda: rsi.apply(picks if isinstance(picks, list) else None))
        return rsi.status()

    def _post_phone(self, user, body):
        """手機連線：開關、配對、移除手機"""
        act = body.get("act")
        if act == "on":
            phone.start(phone_port())
        elif act == "off":
            phone.stop()
        elif act == "code":
            phone.new_code()
        elif act == "remove":
            phone.remove(str(body.get("id") or ""))
        elif act == "apk":   # 在檔案總管選好手機版安裝檔，使用者再自己傳到手機
            subprocess.Popen(f'explorer /select,"{os.path.join(UI_DIR, "AI協作討論室-手機版.apk")}"')
        return phone.status()

    def _post_import(self, user, body):
        """選檔視窗 → 匯入下載的討論檔（可多選，壞的檔案不影響其他的）"""
        added, same, bad = 0, 0, []
        for p in pick("import"):
            try:
                if engine.import_file(user, p):
                    added += 1
                else:
                    same += 1
            except ValueError as e:
                bad.append(str(e))
        return {"added": added, "same": same, "bad": bad}

    def _post_test_ai(self, user, body):
        return {"msg": providers.test(body.get("ai"), self._cfg())}

    def _post_debate(self, user, body):
        topic = body.get("topic", "").strip()
        if not topic:
            raise ValueError("請輸入你的問題")
        body["files"] = engine.load_attachments(body.get("files"), user["sub"])
        return {"id": engine.start(user, topic, body.get("folder", ""), body.get("participants"), body)}

    def _post_convert(self, user, body):
        """拖曳進來的 Office 檔：畫面讀不懂，交給這裡轉成文字"""
        name = str(body.get("name") or "")
        if not name.lower().endswith(engine.convert.OFFICE):
            raise ValueError("不是 Word、Excel 或 PowerPoint 檔")
        return {"content": engine.read_any(name, raw=base64.b64decode(str(body.get("data") or "")))[0]}


NO_USER = ("/api/beat", "/api/open-url", "/api/pick-folder", "/api/pick-files")   # 還沒登入也能用
POST = {
    "/api/beat": lambda h, user, body: None,
    "/api/open-url": Handler._post_open_url,
    "/api/pick-folder": Handler._post_pick_folder,
    "/api/pick-files": Handler._post_pick_files,
    "/api/settings": Handler._post_settings,
    "/api/rules": Handler._post_rules,
    "/api/rules/view": Handler._post_rules_view,
    "/api/prefs": Handler._post_prefs,
    "/api/ai-console": Handler._post_ai_console,
    "/api/ai-logout": Handler._post_ai_logout,
    "/api/ai-console/poll": Handler._post_ai_console_poll,
    "/api/ai-console/input": Handler._post_ai_console_input,
    "/api/open-login-url": Handler._post_open_login_url,
    "/api/dev/unlock": Handler._post_dev_unlock,
    "/api/dev/rebuild": Handler._post_dev_rebuild,
    "/api/rsi": Handler._post_rsi,
    "/api/phone": Handler._post_phone,
    "/api/import": Handler._post_import,
    "/api/test-ai": Handler._post_test_ai,
    "/api/debate": Handler._post_debate,
    "/api/convert": Handler._post_convert,
}


def _stop(user, sid):
    st = rsi.status()
    rsi.stop() if st["on"] and st["sid"] == sid else engine.stop(sid, user)   # RSI 的討論：停的是整個 RSI，不是只停這一場又接著寫程式


def _delete(user, sid):
    if rsi.using(sid=sid):
        raise ValueError("RSI 正在用這場討論，請先停止 RSI 再刪除")
    engine.delete(user, sid)


def _add_quota(user, sid, ai, pct, tok):
    rsi.add(user, ai, pct) if pct and rsi.using(sid=sid) else engine.add_quota(user, sid, ai, pct, tok)


def _feedback(user, sid, b):
    redo = b.get("redo") is True
    if not redo and not b.get("text", "").strip():
        raise ValueError("請輸入修正意見")
    engine.feedback(user, sid, b.get("text", ""), items=b.get("files"), folder=_folder(b), redo=redo)


def _folder(b):
    return str(b.get("folder") or "")


# 一場討論可以做的事：/api/debate/<id>/<動作>，b 是畫面送來的內容
ACTS = {
    "rerun": lambda u, sid, b: {"id": engine.rerun(u, sid, b.get("reuse"))},   # 用同樣的設定從頭開一場新的
    "export": lambda u, sid, b: engine.export(u, sid),   # 下載一場討論
    "quota": lambda u, sid, b: engine.quota_now(u, sid),   # 按「繼續」前核對用的最新額度
    "stop": lambda u, sid, b: _stop(u, sid),
    "pause": lambda u, sid, b: rsi.pause(b.get("on")) if rsi.using(sid=sid) else engine.pause(sid, b.get("on"), u),   # 暫停或繼續；RSI 的討論：整個 RSI 一起
    "unarchive": lambda u, sid, b: storage.unarchive(u["sub"], sid),
    "delete": lambda u, sid, b: _delete(u, sid),
    "answer": lambda u, sid, b: engine.answer(u, sid, b.get("answers"), bool(b.get("skip")), b.get("files"), _folder(b)),
    "say": lambda u, sid, b: engine.say(u, sid, b.get("text"), b.get("files"), _folder(b)),   # AI 工作途中補充一句話或檔案
    "add-quota": lambda u, sid, b: _add_quota(u, sid, str(b.get("ai") or ""), b.get("pct"), b.get("tok")),   # AI 工作途中替一個 AI 加額度
    "code": lambda u, sid, b: engine.start_coding(u, sid, b.get("folder", ""), b.get("writer"), b.get("review_rounds"), b.get("budget"), b.get("caps"),
                                                  bool(b.get("reload")), reuse=b.get("reuse")),
    "doc": lambda u, sid, b: engine.start_doc(u, sid, b.get("kinds"), b.get("roles"), b.get("caps"), b.get("rounds"), b.get("pages")),   # 把結論做成簡報 / Word
    "pick": lambda u, sid, b: engine.pick_draw(u, sid, b.get("n")),   # 投票一直平手：使用者自己選一張
    "open": lambda u, sid, b: os.startfile(engine.doc_file(u, sid, str(b.get("name") or ""))),   # 打開做好的檔案，或它所在的資料夾
    "reload": lambda u, sid, b: engine.reload_files(u, sid, _folder(b)),   # 暫停後重新讀取專案檔案（可指定資料夾的新位置）
    "resume": lambda u, sid, b: engine.resume(u, sid),   # 停止 / 暫停後繼續寫程式
    "retry": lambda u, sid, b: engine.retry(u, sid),   # 發生錯誤後：重新讀取設定與檔案，從出錯的地方繼續
    "drop": lambda u, sid, b: engine.drop_ai(u, sid, str(b.get("ai") or "")),   # 讓某個 AI 先退出，其他 AI 繼續
    "feedback": _feedback,
    "redo-data": lambda u, sid, b: engine.redo_data(u, sid),   # 查好的資料重新對照、重新計算
    "extend": lambda u, sid, b: engine.extend(u, sid, b.get("extra"), b.get("rounds"), b.get("auto"), b.get("text"), b.get("files"), _folder(b)),   # 到上限停下、還不滿意 → 替每個 AI 再加額度並繼續
    "revert": lambda u, sid, b: engine.revert(u, sid),
}


class PhoneHandler(Handler):
    """手機的入口：只接受 Tailscale 轉進來、已配對的手機，而且只放行 phone 裡列出來的動作。"""
    gz = True
    timeout = 60   # 手機斷線時不要一直占著

    def _mine(self):
        return phone.own(phone.pid(self.headers.get("X-Token", "")))

    def _cfg(self):
        return storage.with_device(storage.load_config(), self._mine()["set"])

    def _config(self, cfg, wait=True):
        return {**phone.trim(public_config(cfg, wait)), "ui_prefs": self._mine()["prefs"], "folders": phone.folders(storage.list_debates(STATE["user"]["sub"]))}

    def _beat(self):   # 電腦的視窗關了，App 還是要照常結束，不能被手機撐著
        pass

    def _host_ok(self):
        return phone.host_ok(self.headers.get("Host", ""))

    def _authed(self):
        return self._host_ok() and phone.origin_ok(self.headers.get("Origin")) and phone.check(self.headers.get("X-Token", ""))

    def _pass(self, method):
        """可以繼續 → 路徑；不行就直接回覆原因。"""
        path, n = urllib.parse.urlparse(self.path).path, self.headers.get("Content-Length") or ""
        if path.startswith("/api/") and not (self._authed() and phone.allowed(method, path)) and n.isdecimal():
            self.rfile.read(min(int(n), 65536))   # 沒讀完就關線，Windows 有時會直接斷線，手機看不到下面的原因
        if path.startswith("/api/") and not phone._now["host"]:   # App 剛打開或正在關閉：不能回「沒有權限」，手機會以為被移除，把配對資料刪掉
            self._send(503, {"error": "電腦的手機連線還沒準備好，請等幾秒再試一次"})
        elif path.startswith("/api/") and not self._authed():
            self._send(403, {"error": "這支手機沒有權限。請在電腦的「設定 → 手機連線」重新配對", "code": "unpaired"})
        elif path.startswith("/api/") and not phone.allowed(method, path):
            self._send(403, {"error": "這個動作只能在電腦上做"})
        else:
            return path
        return None

    def _get(self):
        path = self._pass("GET")
        if path == "/api/state":
            return self._send(200, {"user": STATE["user"], "config": self._config(self._cfg(), wait="fast=1" not in self.path)})
        if path:
            super()._get()

    def do_POST(self):
        path = urllib.parse.urlparse(self.path).path
        if path == "/api/pair" and self._host_ok() and phone.origin_ok(self.headers.get("Origin")):
            try:
                n = int(self.headers.get("Content-Length") or 0)
                if n > 1000:
                    self.rfile.read(min(n, 65536))   # 沒讀完就關線，手機可能看不到原因
                    raise ValueError("資料太大")
                body = Handler._json(self)
                return self._send(200, {"token": phone.pair(body.get("code"), body.get("name"))})
            except (ValueError, AttributeError) as e:
                return self._send(400, {"error": str(e)})
            except OSError as e:
                return self._send(500, {"error": f"存不了配對資料：{e}"})
        path = self._pass("POST")
        if path == "/api/unpair":
            Handler._json(self)
            phone.unpair(self.headers.get("X-Token", ""))
            return self._send(200, {"ok": True})
        if path in ("/api/settings", "/api/prefs"):   # 手機自己的設定和主畫面選項：只記在這支手機名下，不動電腦的
            try:
                body, who = Handler._json(self), phone.pid(self.headers.get("X-Token", ""))
                if path == "/api/prefs":
                    phone.keep(who, prefs=storage.clean_prefs(body.get("prefs")), rev=int(body.get("rev") or 0))
                    return self._send(200, {"saved": True})
                cfg = self._cfg()
                apply_settings(cfg, {k: v for k, v in body.items() if k in storage.DEVICE_KEYS})
                phone.keep(who, set={k: cfg[k] for k in storage.DEVICE_KEYS})
                return self._send(200, self._config(cfg))
            except (ValueError, TypeError, AttributeError) as e:
                return self._send(400, {"error": str(e)})
            except OSError as e:
                return self._send(500, {"error": f"存不了設定：{e}"})
        if path:
            super().do_POST()

    def _json(self):
        body, user = super()._json(), STATE["user"]
        body = phone.clean(body, storage.list_debates(user["sub"]))
        path = urllib.parse.urlparse(self.path).path   # 一定要拿掉 ? 後面的再比：不然網址多加 ?x 就能塞進沒檢查過的模型名稱
        p = path.split("/")
        if path == "/api/debate":
            body["device"] = self._mine()["set"]
        if len(p) == 5 and p[4] not in ("stop", "pause", "add-quota"):   # 會改到 App 自己程式的：手機只能看、暫停、停止和加額度。只是拿來討論、做文件的不算
            d = engine.live(p[3]) or storage.load_debate(user["sub"], p[3]) or {}
            writes = p[4] == "code" or p[4] == "rerun" and (d.get("direct") or {}).get("kind") == "code"   # 沒指定資料夾時，會寫進這場的專案資料夾
            if rsi.using(sid=p[3]) or any(f and phone._own(f) for f in ((d.get("code") or {}).get("folder"), writes and (body.get("folder") or d.get("folder")))):
                raise ValueError("這場改的是 App 自己的程式，只能在電腦上操作")
        return body


def phone_port():
    """手機入口也只聽這台電腦自己（127.0.0.1），對外由 Tailscale 轉進來。第一次用到才打開。"""
    if not STATE.get("phone_port"):
        server = ThreadingHTTPServer(("127.0.0.1", 0), PhoneHandler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        STATE["phone_port"] = server.server_address[1]
    return STATE["phone_port"]


def pick(kind: str) -> list:
    """開選擇視窗（window/ 裡用 Rust 寫的）。kind：folder 一個資料夾、files 附加檔案、import 匯入討論檔。取消 → 空的。"""
    r = subprocess.run([WINDOW, "--pick", kind], capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode:
        raise ValueError("選擇視窗打不開，請再試一次")
    return [x for x in r.stdout.splitlines() if x and os.path.exists(x)]


def pick_folder() -> str:
    got = pick("folder")
    return got[0] if got else ""


def file_info(paths):
    out = []
    for p in paths[:engine.MAX_FILES]:
        try:
            out.append({"name": os.path.basename(p), "path": p, "size": os.path.getsize(p)})
        except OSError:
            pass
    return out


def find_browser():
    """App 自己的視窗開不起來時，改用哪個瀏覽器。"""
    for name in ("chrome", "edge"):
        p = syntaxcheck.find_browser(name)
        if p:
            return name, p
    return "", None


_k = ctypes.WinDLL("kernel32")
_k.CreateEventW.restype = _k.CreateMutexW.restype = wt.HANDLE
_k.CreateEventW.argtypes = [wt.LPVOID, wt.BOOL, wt.BOOL, wt.LPCWSTR]
_k.CreateMutexW.argtypes = [wt.LPVOID, wt.BOOL, wt.LPCWSTR]
_k.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
_k.SetEvent.argtypes = _k.ResetEvent.argtypes = [wt.HANDLE]


def _signaled(handle, ms):
    return _k.WaitForSingleObject(handle, ms) in (0, 0x80)   # 0x80：上一份沒有正常結束，鎖一樣拿得到


def only_one(wait=10_000):
    """同一份資料只能有一個 App 在用：兩份會把對方正在跑的討論當成中斷、互相蓋掉紀錄。
    我是第一份 → 回傳「又有人打開 App」的通知；已經有一份 → 把它的視窗叫出來，回傳 None（呼叫端直接結束）。"""
    name = "Local\\ClaudeMuseArena-" + hashlib.sha1(os.path.normcase(storage.APP_DIR).encode()).hexdigest()[:16]
    show, lock = _k.CreateEventW(None, False, False, name + "-show"), _k.CreateMutexW(None, False, name)
    if not (show and lock):   # Windows 不給：寧可少這個保護，也不能打不開
        return _k.CreateEventW(None, False, False, None)
    if not _signaled(lock, 0):
        w = loginwin.app_window()
        if w:
            loginwin.bring_front(w)
            return None
        _k.SetEvent(show)   # 視窗關了、背景還沒結束：請它重新打開視窗；它剛好要結束的話，由我接手
        if not _signaled(lock, wait):
            return None
    _k.ResetEvent(show)
    return show


def reopen(asked, beat, now, closed):
    """又有人打開 App、但找不到視窗時：True = 重新開視窗，False = 視窗其實還在，None = 還不確定，再等等。
    只看畫面有沒有回報（每 4 秒一次）：視窗剛關掉時 Chrome 還會再跑幾秒，不能因為它還在就當成視窗還在。"""
    if beat > asked:
        return False
    return True if now - beat > (6 if closed else 12) else None


def busy():
    """還有工作在做（暫停中的也算）：右下角的圖示會寫出來。"""
    return bool(engine._running or engine._settling or rsi.S.get("on"))


def tell(proc, word):
    """跟 App 視窗說一句話（看 window/src/main.rs）→ 有沒有說到。用 Chrome 或 Edge 開的視窗聽不到。"""
    try:
        proc.stdin.write(word.encode() + b"\n")
        proc.stdin.flush()
        return True
    except (AttributeError, OSError, ValueError):
        return False


def main():
    show = only_one()
    if show is None:
        return
    os.chdir(os.path.expanduser("~"))   # 從 App 打開的 PowerPoint 會沿用這個位置：留在程式資料夾的話，簡報沒關就不能更新 App
    cfg = storage.load_config()
    STATE["user"] = storage.local_user()   # 不用登入，直接進主畫面
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    STATE["port"] = port
    threading.Thread(target=server.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{port}/#t={TOKEN}"
    # 先開視窗（最花時間的是瀏覽器啟動），其他檢查之後在背景做
    proc = open_window(url)
    providers.warm_up(cfg)   # 背景先查登入 / 模型 / 額度
    if phone.wanted():
        phone.start(phone_port())
    STATE["rebuild_failed"] = devmode.take_rebuild_failed()
    STATE["last_beat"] = time.time() + 20
    asked = 0   # 又有人打開 App 的時間；0 = 沒有
    while True:
        if phone.is_on():
            _k.SetThreadExecutionState(1)   # 開著手機連線時，電腦閒置也不要自動睡眠（睡了手機就連不到）
            if phone._now["state"] != "ready":
                phone.refresh(15)   # 剛開機時 Tailscale 可能還沒準備好：自己再試，不能等使用者打開設定頁
        if _signaled(show, 300 if STATE.get("quit") or asked else 2000):   # 平常等 2 秒，順便等「又有人打開 App」
            asked = time.time()
        if proc is not None and proc.poll() == NO_WEBVIEW:
            proc = open_window(url, browser=True)
        closed = proc is None or proc.poll() is not None
        if closed and proc is not None and proc.poll() == QUIT:
            break
        if not closed:
            tell(proc, "busy" if busy() else "idle")
            if asked and tell(proc, "show"):   # 視窗藏在右下角：叫出來
                asked = 0
            websearch.watch_ego()
            if not busy():
                websearch.close_ego()   # 工作都做完了：不用等 App 結束
        elif phone.is_on() and proc is not None and proc.args[0] == WINDOW:   # 視窗關了，手機馬上斷開；背景多留 30 秒只是等使用者重開。Chrome 會換手，行程結束不代表視窗關了
            phone.stop(forget=False)
        if asked and not STATE.get("quit"):
            again = reopen(asked, STATE["last_beat"], time.time(), closed)
            if again:
                proc = open_window(url)
                STATE["last_beat"] = time.time() + 20
                if phone.wanted() and not phone.is_on():
                    phone.start(phone_port())
            if again is not None:
                asked = 0
            continue
        if STATE.get("quit"):   # 開發者模式「重新打包並重開」：關掉視窗，讓背景打包接手
            tell(proc, "bye")   # 直接關掉視窗程式的話，右下角的圖示會留著
            time.sleep(1.5)     # 讓畫面先收到回應
            if proc is not None and proc.poll() is None:
                try:
                    subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=15,
                                   creationflags=providers.CREATE_NO_WINDOW)
                except (OSError, subprocess.SubprocessError):
                    pass
            break
        if closed and time.time() - STATE["last_beat"] > 30:
            break
    phone.stop(forget=False)
    providers.kill_all()   # App 關掉了：還在跑的 AI 程式一起結束，不會在背景繼續改檔案
    websearch.close_ego()
    server.shutdown()


QUIT = 4   # window/src/main.rs 回報：使用者在右下角的圖示選了「結束」
NO_WEBVIEW = 3   # window/src/main.rs 回報：這台電腦沒有 WebView2，或視窗開不起來


def open_window(url, browser=False):
    """打開 App 的視窗（window/ 裡用 Rust 寫的）。browser：它開不起來，改用 Chrome 或 Edge。"""
    if not browser and os.path.isfile(WINDOW):
        try:
            return subprocess.Popen([WINDOW, url, os.path.join(storage.APP_DIR, "window-app")], stdin=subprocess.PIPE)
        except OSError:   # 例如被防毒擋住
            pass
    engine_name, exe = find_browser()
    if exe:
        profile = os.path.join(storage.APP_DIR, "window" if engine_name == "edge" else "window-chrome")
        return subprocess.Popen([exe, f"--app={url}", f"--user-data-dir={profile}", "--start-maximized",   # 不能同時給 --window-size，會變成不放大
                                 "--no-first-run", "--no-default-browser-check", "--disable-features=Translate",
                                 "--disable-extensions", "--disable-sync", "--disable-background-networking",
                                 "--disable-component-update", "--disable-default-apps",
                                 # 視窗縮小時不要讓 Chrome 放慢計時器（不然心跳停掉，背景程式會以為視窗關了）
                                 "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
                                 "--disable-backgrounding-occluded-windows"])
    import webbrowser
    webbrowser.open(url)
    return None


if __name__ == "__main__":
    main()
    os._exit(0)   # 一般的結束會等所有工作做完；暫停中的工作永遠在等「繼續」，App 就關不掉
