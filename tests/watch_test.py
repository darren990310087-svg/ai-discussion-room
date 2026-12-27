import sys, time, os, shutil, hashlib, tempfile, threading
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine, providers, storage
providers.quota_left = lambda *a, **k: None   # 不讀真實帳號的額度
folder = tempfile.mkdtemp()
open(os.path.join(folder, "a.py"), "w").write("x=1\n")
def fake(agent, system, prompt, cfg, cwd=None, tools="", **kw):
    if "會議書記" in system: return {"text": "【答案】答案", "in": 1, "out": 1, "cost": 0}
    if tools == "write":   # 模擬 Claude 慢慢寫檔
        open(os.path.join(cwd, "new.py"), "w").write("print(1)\n"); time.sleep(6)
        open(os.path.join(cwd, "a.py"), "w").write("x=2\n"); time.sleep(5)
        return {"text": "完成", "in": 10, "out": 10, "cost": 0}
    if "程式碼審查" in system: return {"text": '```json\n{"approve": true, "issues": []}\n```', "in": 1, "out": 1, "cost": 0}
    return {"text": '```json\n{"stance":"agree","proposal":"ok"}\n```', "in": 1, "out": 1, "cost": 0}
providers.call = fake
providers.configured = lambda a, c: True
user = {"sub": "watchtest"}
sid = engine.start(user, "q", "", [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": False})
while (sid in engine._running or sid in engine._settling): time.sleep(0.05)
engine.start_coding(user, sid, folder, "claude", 1, 50000)
seen = []
for _ in range(14):
    time.sleep(1)
    d = engine.live(sid)
    if d: seen.append(([f["path"] for f in d["code"]["changed"]], d.get("phase"), round(time.time() - d.get("phase_at", 0))))
while (sid in engine._running or sid in engine._settling): time.sleep(0.1)
for s in seen[::3]: print(s)
d = storage.load_debate("watchtest", sid)
print("final:", d["code"]["status"], [f["path"] + ":" + f["status"] for f in d["code"]["changed"]])
shutil.rmtree(os.path.join(storage.APP_DIR, "users", hashlib.sha256(b"watchtest").hexdigest()[:16]))
