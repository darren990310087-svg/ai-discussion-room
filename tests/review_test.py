import sys, time, os, shutil, hashlib, tempfile, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine, providers, storage
providers.configured = lambda a, c, wait=True: True
left = {}
providers.quota_left = lambda agent, cfg, max_age=30: left.get(agent)
SLOW = {"on": False}
def fake(agent, system, prompt, cfg, **kw):
    if SLOW["on"]: time.sleep(0.3)
    if left.get(agent) is not None: left[agent] = round(left[agent] - 1.0, 1)
    if "會議書記" in system: return {"text": "【答案】整合答案", "in": 1, "out": 1, "cost": 0}
    if "程式碼審查" in system: return {"text": '```json\n{"approve": false, "issues": ["請加註解"]}\n```', "in": 3000, "out": 500, "cost": 0}
    if "實際修改" in system: return {"text": "<<<FILE a.txt>>>\nhi " + str(time.time()) + "\n<<<END>>>", "in": 3000, "out": 500, "cost": 0}
    return {"text": 'x\n```json\n{"stance":"disagree","proposal":"p' + str(time.time()) + '"}\n```', "in": 3000, "out": 500, "cost": 0}
providers.call = fake
user = {"sub": "reviewtest"}
def wait(sid):
    while (sid in engine._running or sid in engine._settling): time.sleep(0.05)
    return storage.load_debate("reviewtest", sid)

# 1) % 模式寫程式續加：用量接著算、上限不扣。Gemini 填 0 → 上限不變；ChatGPT +3 → 從上限（或已超用的量）往上加 3
left.update(gpt=100.0, gemini=90.0)
sid = engine.start(user, "q", "", [{"ai": "gpt"}, {"ai": "gemini"}], {"clarify": False, "max_rounds": 1, "quota_mode": "percent"})
wait(sid)
engine.start_coding(user, sid, tempfile.mkdtemp(), "gpt", 4, None, {"gpt": {"pct": 2}, "gemini": {"pct": 5}}, {"pct": 6})
d = wait(sid); used = d["quota"]["used"]; print("1a 停下", d.get("limit_reason"), "| 用掉", used, "| caps", {a: c["pct"] for a, c in d["code"]["caps"].items()})
engine.extend(user, sid, {"gpt": {"pct": 3}, "gemini": {"pct": 0}}, 1, None, {"pct": 0})
time.sleep(0.01)
d2 = storage.load_debate("reviewtest", sid) if sid not in engine._running else engine.live(sid)
caps = {a: c["pct"] for a, c in d2["code"]["caps"].items()}
assert caps == {"gpt": max(2, used["gpt"]) + 3, "gemini": 5} and d2["code"]["total"] == {"pct": 6}, (caps, used, d2["code"]["total"]); print("PASS 1b 續加後", caps)
wait(sid)

# 2) 刪除進行中的討論 → 之後不會被寫回來
left.clear(); SLOW["on"] = True
sid = engine.start(user, "q", "", [{"ai": "gpt"}, {"ai": "gemini"}], {"clarify": False, "max_rounds": 4, "quota_mode": "tokens"})
time.sleep(0.5)
engine.delete(user, sid)
wait(sid); time.sleep(0.2); SLOW["on"] = False
print("2 刪除後還在嗎？", storage.load_debate("reviewtest", sid) is not None)

# 3) 靜態檔案路徑：ui 資料夾外面的兄弟資料夾不能讀
import main
ui = main.UI_DIR
print("3 ../ui2 通過檢查？", os.path.normpath(os.path.join(ui, "..\\ui2\\x.txt")).startswith(ui + os.sep),
      "| ui/app.js 通過？", os.path.normpath(os.path.join(ui, "app.js")).startswith(ui + os.sep))
shutil.rmtree(os.path.join(storage.APP_DIR, "users", hashlib.sha256(b"reviewtest").hexdigest()[:16]), ignore_errors=True)

# 審查的 AI 可以先看沒列在 diff 裡的程式，再決定要不要退件；只有一次機會，用量兩次都算
import tempfile as _t, os as _o
D = _t.mkdtemp(); open(_o.path.join(D, "lib.py"), "w", encoding="utf-8").write("def helper():\n    return 'KEEP_ME'\n"); seen = []
real_call = providers.call
def ask(ai, system, prompt, cfg, **k):
    if "程式碼審查" in system:
        seen.append(prompt); t = '```json\n{"read": ["lib.py:1-9", "沒有這個檔.py"]}\n```' if ai == "gemini" and "你要看的 " not in prompt else '好\n```json\n{"approve": true, "issues": []}\n```' if ai != "gpt" else '```json\n{"read": ["lib.py"]}\n```'
    elif "實際修改" in system: t = "<<<FILE use.py>>>\nimport lib\nlib.helper()\n<<<END>>>\n好"
    else: t = '論點\n```json\n{"stance":"agree","proposal":"一樣的提案"}\n```'
    return {"text": t, "in": 10, "out": 1, "cost": 0}
providers.call = ask; providers.configured = lambda *a, **k: True
UU = {"sub": "rv", "email": "", "name": "", "picture": ""}
def run_code(ais, writer):
    import time as _tm
    w = lambda i: ([_tm.sleep(.02) for _ in iter(lambda: i in engine._running or i in engine._settling, False)], storage.load_debate("rv", i))[1]
    seen.clear(); i = engine.start(UU, "題目", D, [{"ai": a} for a in ais], {"clarify": False, "max_rounds": 1, "quota_mode": "tokens"}); w(i); engine.start_coding(UU, i, D, writer, 1, 300000); return w(i)
d = run_code(["grok", "gemini"], "grok"); m = [x for x in d["messages"] if x["kind"] == "review"][0]
assert len(seen) == 2 and "KEEP_ME" not in seen[0] and "KEEP_ME" in seen[1] and "找不到這個檔案" in seen[1] and m["approve"] and m["tokens"] == 22 and d["code"]["status"] == "approved", (len(seen), m)
_o.remove(_o.path.join(D, "use.py")); d = run_code(["grok", "gpt"], "grok"); m = [x for x in d["messages"] if x["kind"] == "review"][0]; assert len(seen) == 3 and "不能再看了" in seen[2] and "KEEP_ME" in seen[2] and not m["approve"] and d["code"]["status"] == "limit" and "沒有給出審查結論" in d["messages"][-1]["body"], (len(seen), d["messages"][-1]); print("PASS reviewer can look first")   # 一直只要求看、不表態：不能算通過
providers.call = real_call
