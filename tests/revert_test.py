import sys, time, hashlib, os, shutil, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine, providers, storage
providers.quota_left = lambda *a, **k: None   # 不讀真實帳號的額度

ok = True
def check(name, cond, info=""):
    global ok
    ok &= bool(cond); print(("PASS " if cond else "FAIL ") + name, "" if cond else info)

def fake(agent, system, prompt, cfg, **kw):
    if "釐清需求" in system:
        return {"text": '```json\n{"simple": true, "questions": []}\n```', "in": 1, "out": 1, "cost": 0}
    if "討論出答案" in system:
        return {"text": 'x\n```json\n{"stance":"agree","proposal":"p"}\n```', "in": 1, "out": 1, "cost": 0}
    if "會議書記" in system:
        return {"text": "p\n需要寫程式：是", "in": 1, "out": 1, "cost": 0}
    if "實際修改專案程式碼" in system:
        return {"text": "<<<FILE ai.py>>>\nx = 1\n<<<END>>>\nok", "in": 1, "out": 1, "cost": 0}
    if "程式碼審查" in system:
        return {"text": '```json\n{"approve": true, "issues": []}\n```', "in": 1, "out": 1, "cost": 0}
    return {"text": "?", "in": 1, "out": 1, "cost": 0}
providers.call = fake
providers.configured = lambda a, c: True
user = {"sub": "revtest", "email": "", "name": "T", "picture": ""}
def wait(sid):
    while (sid in engine._running or sid in engine._settling): time.sleep(0.05)
    return storage.load_debate("revtest", sid)

folder = tempfile.mkdtemp()
open(os.path.join(folder, "mine.py"), "w").write("original = 1\n")
sid = engine.start(user, "x", folder, [{"ai": "gpt"}, {"ai": "gemini"}], {"clarify": True})
wait(sid); engine.start_coding(user, sid, folder, "gpt", 1, 50000); d = wait(sid)
check("AI change recorded", [x["path"] for x in d["code"]["changed"]] == ["ai.py"], d["code"]["changed"])

# 使用者在 App 以外自己改了檔案
open(os.path.join(folder, "mine.py"), "w").write("user edit = 2\n")
open(os.path.join(folder, "user_new.py"), "w").write("new = 3\n")
engine.revert(user, sid)
check("revert removed AI file", not os.path.exists(os.path.join(folder, "ai.py")))
check("revert kept user's edit", open(os.path.join(folder, "mine.py")).read() == "user edit = 2\n")
check("revert kept user's new file", os.path.exists(os.path.join(folder, "user_new.py")))

# 外部修改後送出修正意見 → 重新備份；之後還原只回到修正前
engine.feedback(user, sid, "再改一下"); d = wait(sid)
check("resnap note added", any("重新備份" in (m.get("body") or "") for m in d["messages"]), [m.get("body") for m in d["messages"][-5:]])
engine.revert(user, sid)
check("after resnap, revert keeps user files", open(os.path.join(folder, "mine.py")).read() == "user edit = 2\n" and os.path.exists(os.path.join(folder, "user_new.py")))

# 沒有外部修改 → 不重新備份
s = engine.Session.from_data(user, storage.load_debate("revtest", sid), storage.load_config())
check("no outside change → no resnap", s.rebase_outside() == [])

# 舊紀錄沒有 quota → 讀取時補上
d = storage.load_debate("revtest", sid); d.pop("quota", None)
s = engine.Session.from_data(user, d, storage.load_config())
check("old record gets token quota", s.data["quota"]["mode"] == "tokens" and set(s.data["quota"]["caps"]) == {"gpt", "gemini"}, s.data.get("quota"))

shutil.rmtree(folder, ignore_errors=True)
shutil.rmtree(os.path.join(storage.APP_DIR, "users", hashlib.sha256(b"revtest").hexdigest()[:16]), ignore_errors=True)
print("ALL OK" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
