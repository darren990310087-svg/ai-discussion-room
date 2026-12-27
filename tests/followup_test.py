import sys, time, hashlib, os, shutil
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine, providers, storage
providers.quota_left = lambda *a, **k: None   # 不讀真實帳號的額度

phases = []
state = {"fu": 0}
def fake(agent, system, prompt, cfg, **kw):
    if "追問階段" in system:
        state["fu"] += 1
        if state["fu"] == 1:   # 第一次追問：問 2 題（其中 1 題重複，應被過濾）
            return {"text": '你說要多人用，需要確認：\n```json\n{"questions": [{"q": "預計多少人同時使用？", "options": ["10", "100", "1000+"]}, {"q": "用什麼語言？"}]}\n```', "in": 5, "out": 5, "cost": 0}
        return {"text": '夠了\n```json\n{"questions": []}\n```', "in": 5, "out": 5, "cost": 0}
    if "釐清需求" in system:
        assert "可以複選" in system and "最多 8 題" in system or "最多 4 題" in system, system
        qs = [{"q": f"問題{i}", "options": ["A", "B", "C", "D", "E", "F"]} for i in range(10)]
        qs[0]["q"] = "用什麼語言？"
        import json
        return {"text": "分析\n```json\n" + json.dumps({"questions": qs}, ensure_ascii=False) + "\n```", "in": 5, "out": 5, "cost": 0}
    if "會議書記" in system:
        return {"text": "【答案】結論", "in": 1, "out": 1, "cost": 0}
    s = engine._running and next(iter(engine._running.values()))
    phases.append((agent, s.data.get("phase_ai") if s else None))
    return {"text": 'x\n```json\n{"stance":"agree","proposal":"答案"}\n```', "in": 5, "out": 5, "cost": 0}

providers.call = fake
providers.configured = lambda a, c: True
user = {"sub": "futest", "email": "", "name": "T", "picture": ""}
def wait(sid):
    while (sid in engine._running or sid in engine._settling): time.sleep(0.05)
    return storage.load_debate("futest", sid)

ok = True
def check(name, cond, info=""):
    global ok
    ok &= bool(cond); print(("PASS " if cond else "FAIL ") + name, info if not cond else "")

sid = engine.start(user, "做一個聊天室", "", [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": True, "max_rounds": 3})
d = wait(sid)
check("first batch capped at 8", len(d["questions"]) == 8, len(d["questions"]))
check("options capped at 5", all(len(q["options"]) <= 5 for q in d["questions"]))
check("awaiting first batch", d["stage"] == "awaiting_user" and d["q_from"] == 0)
engine.answer(user, sid, ["Python、JS；還要 Go"] + [""] * 7)
d = wait(sid)
check("followup asked", d["stage"] == "awaiting_user" and d["followups"] == 1, (d["stage"], d.get("followups")))
check("duplicate followup filtered", [q["q"] for q in d["questions"][8:]] == ["預計多少人同時使用？"], d["questions"][8:])
check("q_from points at new batch", d["q_from"] == 8)
check("first answers kept", d["answers"][0] == "Python、JS；還要 Go" and len(d["answers"]) == 9)
engine.answer(user, sid, ["100、1000+"])
d = wait(sid)
check("second followup said enough -> debate done", d["stage"] == "done", d["stage"])
check("answers aligned", d["answers"][8] == "100、1000+" and len(d["answers"]) == len(d["questions"]))
ctx = engine.Session.from_data(user, d, storage.load_config()).context(False)
check("context has both batches", "Python、JS" in ctx and "100、1000+" in ctx)
check("phase_ai matches running AI", phases and all(a in p.split(",") for a, p in phases), phases)

# 略過 → 不追問，直接討論
state["fu"] = 0
sid2 = engine.start(user, "做一個聊天室", "", [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": True, "max_rounds": 2})
wait(sid2); engine.answer(user, sid2, [], skip=True); d = wait(sid2)
check("skip goes straight to debate", d["stage"] == "done" and state["fu"] == 0 and not d.get("followups"))

# 追問次數上限：AI 一直想追問也最多 2 輪
def always(agent, system, prompt, cfg, **kw):
    if "追問階段" in system:
        n = prompt.count("- ")
        return {"text": f'再問\n```json\n{{"questions": [{{"q": "追問{n}"}}]}}\n```', "in": 1, "out": 1, "cost": 0}
    return fake(agent, system, prompt, cfg, **kw)
providers.call = always
sid3 = engine.start(user, "做一個聊天室", "", [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": True, "max_rounds": 2})
wait(sid3)
for _ in range(5):
    d = storage.load_debate("futest", sid3)
    if d["stage"] != "awaiting_user": break
    engine.answer(user, sid3, ["好"] * 10); wait(sid3)
d = storage.load_debate("futest", sid3)
check("followups capped at 2", d["followups"] == 2 and d["stage"] == "done", (d.get("followups"), d["stage"]))

shutil.rmtree(os.path.join(storage.APP_DIR, "users", hashlib.sha256(b"futest").hexdigest()[:16]), ignore_errors=True)
print("ALL OK" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
