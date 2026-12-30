import guard.sitecustomize  # noqa  單獨執行時也不碰真正的紀錄
import sys, time, os, shutil, hashlib
sys.path.insert(0, r"C:\claude\AI討論\app")
import engine, providers, storage
providers.configured = lambda a, c: True
left = {}
providers.quota_left = lambda agent, cfg, max_age=30: left.get(agent)
COST = {"claude": 2.0, "gpt": 1.0, "gemini": 0.5}   # 每發言一次用掉幾 %
def fake(agent, system, prompt, cfg, **kw):
    if agent in left and left[agent] is not None: left[agent] = round(left[agent] - COST[agent], 1)
    if "會議書記" in system: return {"text": "【答案】整合答案", "in": 1, "out": 1, "cost": 0}
    if "程式碼審查" in system: return {"text": '```json\n{"approve": false, "issues": ["x"]}\n```', "in": 3000, "out": 500, "cost": 0}
    if "實際修改" in system: return {"text": "<<<FILE a.txt>>>\nhi\n<<<END>>>", "in": 3000, "out": 500, "cost": 0}
    return {"text": f'x\n```json\n{{"stance":"disagree","proposal":"{agent} {time.time()}"}}\n```', "in": 3000, "out": 500, "cost": 0}
providers.call = fake
user = {"sub": "pcttest"}
def run(parts, opts):
    sid = engine.start(user, "吵架", "", parts, {"clarify": False, "max_rounds": 8, **opts})
    while (sid in engine._running or sid in engine._settling): time.sleep(0.05)
    d = storage.load_debate("pcttest", sid)
    return sid, d
# A：三個都用 %，各自分配：Claude 10%、ChatGPT 50%、Gemini 50% → Claude 先到
left.update(claude=60.0, gpt=100.0, gemini=90.0)
sid, d = run([{"ai": "claude", "cap_pct": 10}, {"ai": "gpt", "cap_pct": 50}, {"ai": "gemini", "cap_pct": 50}], {"quota_mode": "percent"})
print("A", d["status"], "|", d["final"]["reason"], "| caps", d["quota"]["caps"], "| used", d["quota"]["used"])
pcts = lambda c: {a: x["pct"] for a, x in c.items()}
assert d["status"] == "limit" and d["final"]["reason"].startswith("Claude 已用掉 10%") and pcts(d["quota"]["caps"]) == {"claude": 10, "gpt": 50, "gemini": 50} and d["quota"]["used"]["claude"] >= 10, d["quota"]
# B：Gemini 只分配 1%
left.update(claude=60.0, gpt=100.0, gemini=90.0)
sid, d = run([{"ai": "claude", "cap_pct": 50}, {"ai": "gemini", "cap_pct": 1}], {"quota_mode": "percent"})
print("B", d["status"], "|", d["final"]["reason"])
assert d["status"] == "limit" and d["final"]["reason"].startswith("Gemini 已用掉 1%"), d["final"]
# C：ChatGPT 查不到 %（例如 API key 模式）→ 改用它自己的 Token 上限
left.update(claude=60.0, gpt=None, gemini=90.0)
sid, d = run([{"ai": "claude", "cap_pct": 50}, {"ai": "gpt", "cap_pct": 50, "cap_tok": 7000}], {"quota_mode": "percent"})
print("C", d["status"], "|", d["final"]["reason"])
assert d["status"] == "limit" and d["final"]["reason"].startswith("ChatGPT 已用 7,000 tokens"), d["final"]
# D：Token 模式，每個 AI 各自 Token 上限
sid, d = run([{"ai": "gpt", "cap_tok": 100000}, {"ai": "gemini", "cap_tok": 10000}], {"quota_mode": "tokens"})
print("D", d["status"], "|", d["final"]["reason"], "| caps", d["quota"]["caps"])
assert d["status"] == "limit" and d["final"]["reason"].startswith("Gemini 已用 ") and "上限 10,000" in d["final"]["reason"] and d["quota"]["caps"] == {"gpt": {"tok": 100000}, "gemini": {"tok": 10000}}, d["final"]
# E：寫程式也各自分配（% 模式重新起算）
import tempfile
left.update(claude=60.0, gpt=100.0, gemini=90.0)
sid, d = run([{"ai": "gpt", "cap_pct": 50}, {"ai": "gemini", "cap_pct": 50}], {"quota_mode": "percent", "max_rounds": 1})
engine.start_coding(user, sid, tempfile.mkdtemp(), "gpt", 4, None, {"gpt": {"pct": 2}, "gemini": {"pct": 30}})
while (sid in engine._running or sid in engine._settling): time.sleep(0.05)
d = storage.load_debate("pcttest", sid)
print("E", d["code"]["status"], d["error"], "| caps", d["code"]["caps"], "| reason", d.get("limit_reason"))
assert d["code"]["status"] == "limit" and not d["error"] and pcts(d["code"]["caps"]) == {"gpt": 2, "gemini": 30} and d["limit_reason"].startswith("ChatGPT 已用掉 2%"), d["code"]; print("PASS")
shutil.rmtree(os.path.join(storage.APP_DIR, "users", hashlib.sha256(b"pcttest").hexdigest()[:16]))

