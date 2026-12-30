import guard.sitecustomize  # noqa  單獨執行時也不碰真正的紀錄
import sys, time, os, shutil, hashlib, tempfile
sys.path.insert(0, r"C:\claude\AI討論\app")
import engine, providers, storage
providers.configured = lambda a, c: True
left, wrote = {}, []
providers.quota_left = lambda agent, cfg, max_age=30: left.get(agent)
def fake(agent, system, prompt, cfg, **kw):
    if left.get(agent) is not None: left[agent] = round(left[agent] - 1.0, 1)
    if "會議書記" in system: return {"text": "【答案】整合答案", "in": 1, "out": 1, "cost": 0}
    if "程式碼審查" in system: return {"text": '```json\n{"approve": false, "issues": ["請加註解"]}\n```', "in": 3000, "out": 500, "cost": 0}
    if "實際修改" in system: wrote.append(prompt)
    if "實際修改" in system: return {"text": "<<<FILE a.txt>>>\nhi " + str(time.time()) + "\n<<<END>>>", "in": 3000, "out": 500, "cost": 0}
    return {"text": f'x\n```json\n{{"stance":"disagree","proposal":"{agent} {time.time()}"}}\n```', "in": 3000, "out": 500, "cost": 0}
providers.call = fake
user = {"sub": "exttest"}
def wait(sid):
    while (sid in engine._running or sid in engine._settling): time.sleep(0.05)
    return storage.load_debate("exttest", sid)
rounds = lambda d: [m["round"] for m in d["messages"] if m["kind"] == "debate"]
notes = lambda d: [m["body"] for m in d["messages"] if m["kind"] == "note"]

# A：手動續加討論（% 模式）：ChatGPT 上限 2% → 停；續加 +3%、再 2 輪 → 從中斷那輪接著
left.update(gpt=100.0, gemini=90.0)
sid = engine.start(user, "q", "", [{"ai": "gpt", "cap_pct": 2}, {"ai": "gemini", "cap_pct": 50}], {"clarify": False, "max_rounds": 8, "quota_mode": "percent"})
d = wait(sid); print("A1", d["status"], rounds(d), d["final"]["reason"])
assert d["status"] == "limit" and d["final"]["reason"].startswith("ChatGPT 已用掉 2%"); before = rounds(d)
engine.extend(user, sid, {"gpt": {"pct": 3}, "gemini": {"pct": 0}}, 2)
d = wait(sid); print("A2", d["status"], rounds(d), "max", d["max_rounds"], "| caps", d["quota"]["caps"], "|", notes(d)[-1], "|", d["final"].get("reason"))
assert rounds(d)[:len(before)] == before and rounds(d)[len(before):] == [2, 3, 3] and d["max_rounds"] == 3 and d["quota"]["caps"]["gpt"]["pct"] == 6 and d["quota"]["caps"]["gemini"]["pct"] == 50 and any("ChatGPT +3%" in n for n in notes(d)), (rounds(d), d["quota"])   # 從中斷那一輪接著，不重跑

# B：自動續加（每次 +1%、最多 2 次）→ 續加 2 次後才停
left.update(gpt=100.0, gemini=90.0)
sid = engine.start(user, "q", "", [{"ai": "gpt", "cap_pct": 1}, {"ai": "gemini", "cap_pct": 50}],
                   {"clarify": False, "max_rounds": 8, "quota_mode": "percent", "auto_extend": {"on": True, "pct": 1, "max": 2}})
d = wait(sid); print("B", d["status"], rounds(d), "| auto", d["auto_extend"], "|", [n for n in notes(d) if "自動" in n], "|", d["final"]["reason"])
assert d["status"] == "limit" and d["auto_extend"]["count"] == 2 and sum("自動續加" in n for n in notes(d)) == 2 and d["final"]["reason"].startswith("ChatGPT 已用掉 3%"), (d["auto_extend"], notes(d))

# C：快用光（剩 2% 以下）時，自動續加也不會繼續
left.update(gpt=4.0, gemini=90.0)
sid = engine.start(user, "q", "", [{"ai": "gpt", "cap_pct": 50}, {"ai": "gemini", "cap_pct": 50}],
                   {"clarify": False, "max_rounds": 8, "quota_mode": "percent", "auto_extend": {"on": True, "pct": 5, "max": 9}})
d = wait(sid); print("C", d["status"], d["final"]["reason"])
assert d["status"] == "limit" and "只剩 2%" in d["final"]["reason"] and not d["auto_extend"].get("count"), (d["final"], d["auto_extend"])

# D：Token 模式寫程式到上限 → 續加 token 繼續寫，且帶著審查意見
left.clear()
folder = tempfile.mkdtemp()
sid = engine.start(user, "q", "", [{"ai": "gpt"}, {"ai": "gemini"}], {"clarify": False, "max_rounds": 1, "quota_mode": "tokens"})
wait(sid)
engine.start_coding(user, sid, folder, "gpt", 4, None, {"gpt": {"tok": 3000}, "gemini": {"tok": 100000}})
d = wait(sid); print("D1", d["code"]["status"], d.get("limit_reason"), len([m for m in d["messages"] if m["kind"] == "code"]))
assert d["code"]["status"] == "limit" and d["limit_reason"].startswith("ChatGPT 已用 3,500 tokens") and sum(m["kind"] == "code" for m in d["messages"]) == 1, d["code"]
engine.extend(user, sid, {"gpt": {"tok": 8000}}, 1)
d = wait(sid); print("D2", d["code"]["status"], d["code"]["caps"]["gpt"], len([m for m in d["messages"] if m["kind"] == "code"]), "|", notes(d)[-1])
assert d["code"]["caps"]["gpt"]["tok"] == 3500 + 8000 and sum(m["kind"] == "code" for m in d["messages"]) == 2 and any("請加註解" in p for p in wrote[1:]), (d["code"], len(wrote))   # 接著寫時看得到審查意見
# E：還在跑 / 沒結束時不能續加
try:
    engine.extend(user, "nope", {}, 1); raise SystemExit("FAIL 沒有這場討論卻沒擋")
except ValueError as e:
    print("E", e)
print("PASS")
shutil.rmtree(os.path.join(storage.APP_DIR, "users", hashlib.sha256(b"exttest").hexdigest()[:16]))
