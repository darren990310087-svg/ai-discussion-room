import sys, time, os, shutil, hashlib, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine, providers, storage
providers.configured = lambda a, c, wait=True: True
left = {}
providers.quota_left = lambda agent, cfg, max_age=30: left.get(agent)
def fake(agent, system, prompt, cfg, **kw):
    if left.get(agent) is not None: left[agent] = round(left[agent] - 1.0, 1)
    if "會議書記" in system: return {"text": "【答案】整合答案", "in": 1, "out": 1, "cost": 0}
    if "程式碼審查" in system: return {"text": '```json\n{"approve": false, "issues": ["請加註解"]}\n```', "in": 3000, "out": 500, "cost": 0}
    if "實際修改" in system: return {"text": "<<<FILE a.txt>>>\nhi " + str(time.time()) + "\n<<<END>>>", "in": 3000, "out": 500, "cost": 0}
    return {"text": f'x\n```json\n{{"stance":"agree","proposal":"same"}}\n```', "in": 3000, "out": 500, "cost": 0}
providers.call = fake
user = {"sub": "totaltest"}
def wait(sid):
    while (sid in engine._running or sid in engine._settling): time.sleep(0.05)
    return storage.load_debate("totaltest", sid)
codes = lambda d: len([m for m in d["messages"] if m["kind"] == "code"])
notes = lambda d: [m["body"] for m in d["messages"] if m["kind"] == "note"]
def debate(mode):
    sid = engine.start(user, "q", "", [{"ai": "gpt"}, {"ai": "gemini"}], {"clarify": False, "max_rounds": 1, "quota_mode": mode})
    wait(sid); return sid

# A：Token 模式，各 AI 上限很大，但總上限 5000 → 被「總上限」擋下
left.clear(); f = tempfile.mkdtemp(); sid = debate("tokens")
engine.start_coding(user, sid, f, "gpt", 4, None, {"gpt": {"tok": 100000}, "gemini": {"tok": 100000}}, {"tok": 5000})
d = wait(sid); print("A", d["code"]["status"], "|", d.get("limit_reason"), "| total", d["code"]["total"])

# B：續加總上限 +8000 → 接著跑，用量不歸零
engine.extend(user, sid, {}, 1, None, {"tok": 8000})
d = wait(sid); print("B", d["code"]["status"], "| total", d["code"]["total"], "| codes", codes(d), "|", notes(d)[-1])

# C：送出修正意見 → 這一段重新起算，不會一開始就被舊用量擋住（能寫 + 至少審查一次）
before = codes(d); rv = len([m for m in d["messages"] if m["kind"] == "review"])
engine.feedback(user, sid, "加上註解")
d = wait(sid); print("C codes +", codes(d) - before, "reviews +", len([m for m in d["messages"] if m["kind"] == "review"]) - rv, "| reason", d.get("limit_reason"))

# D：% 模式，總上限 3%（兩個 AI 加總）→ 加總到 3% 就停
left.update(gpt=100.0, gemini=90.0); f2 = tempfile.mkdtemp(); sid = debate("percent")
engine.start_coding(user, sid, f2, "gpt", 4, None, {"gpt": {"pct": 50}, "gemini": {"pct": 50}}, {"pct": 3})
d = wait(sid); print("D", d["code"]["status"], "|", d.get("limit_reason"), "| used", d["quota"]["used"])

# E：自動續加也會幫總上限加（每次 +1%，最多 2 次）
left.update(gpt=100.0, gemini=90.0); f3 = tempfile.mkdtemp()
sid = engine.start(user, "q", "", [{"ai": "gpt"}, {"ai": "gemini"}], {"clarify": False, "max_rounds": 1, "quota_mode": "percent",
                   "auto_extend": {"on": True, "pct": 1, "max": 2}})
wait(sid)
engine.start_coding(user, sid, f3, "gpt", 4, None, {"gpt": {"pct": 50}, "gemini": {"pct": 50}}, {"pct": 2})
d = wait(sid); print("E", d["code"]["total"], [n for n in notes(d) if "總上限" in n], "|", d.get("limit_reason"))

# F：填 0 = 不限總量
left.clear(); f4 = tempfile.mkdtemp(); sid = debate("tokens")
engine.start_coding(user, sid, f4, "gpt", 1, None, {"gpt": {"tok": 100000}, "gemini": {"tok": 100000}}, {"tok": 0})
d = wait(sid); print("F total", d["code"]["total"], d["code"]["status"])
shutil.rmtree(os.path.join(storage.APP_DIR, "users", hashlib.sha256(b"totaltest").hexdigest()[:16]))
