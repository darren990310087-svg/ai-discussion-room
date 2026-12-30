import guard.sitecustomize  # noqa  單獨執行時也不碰真正的紀錄
import sys, time, os, shutil, hashlib, tempfile, threading
sys.path.insert(0, r"C:\claude\AI討論\app")
import engine, providers, storage
providers.quota_left = lambda *a, **k: None   # 不讀真實帳號的額度
folder = tempfile.mkdtemp(); seen = []
open(os.path.join(folder, "a.py"), "w").write("x=1\n")
def fake(agent, system, prompt, cfg, cwd=None, tools="", **kw):
    if "會議書記" in system: return {"text": "【答案】答案", "in": 1, "out": 1, "cost": 0}
    if tools == "write":   # 模擬 Claude 慢慢寫檔：寫完一個，等畫面真的看到它，才寫下一個
        open(os.path.join(cwd, "new.py"), "w").write("print(1)\n"); end = time.time() + 40
        while time.time() < end and not seen:
            time.sleep(.1); d = engine.live(sid)
            if d and d["code"].get("changed"): seen.append((d["code"]["changed"], d["phase"]))
        open(os.path.join(cwd, "a.py"), "w").write("x=2\n")
        return {"text": "完成", "in": 10, "out": 10, "cost": 0}
    if "程式碼審查" in system: return {"text": '```json\n{"approve": true, "issues": []}\n```', "in": 1, "out": 1, "cost": 0}
    return {"text": '```json\n{"stance":"agree","proposal":"ok"}\n```', "in": 1, "out": 1, "cost": 0}
providers.call = fake
providers.configured = lambda a, c: True
user = {"sub": "watchtest"}
sid = engine.start(user, "q", "", [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": False})
while (sid in engine._running or sid in engine._settling): time.sleep(0.05)
engine.start_coding(user, sid, folder, "claude", 1, 50000)
while (sid in engine._running or sid in engine._settling): time.sleep(0.1)
d = storage.load_debate("watchtest", sid)
assert seen and seen[0][0] == [{"path": "new.py", "status": "新增"}] and "正在寫程式" in seen[0][1], seen   # 還在寫的時候畫面就看得到
assert d["code"]["status"] == "approved" and [f["path"] + ":" + f["status"] for f in d["code"]["changed"]] == ["a.py:修改", "new.py:新增"], d["code"]; print("PASS")
shutil.rmtree(os.path.join(storage.APP_DIR, "users", hashlib.sha256(b"watchtest").hexdigest()[:16]))
