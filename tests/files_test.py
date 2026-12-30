import guard.sitecustomize  # noqa  單獨執行時也不碰真正的紀錄
import sys, time, os, shutil, hashlib, tempfile
sys.path.insert(0, r"C:\claude\AI討論\app")
import engine, providers, storage
providers.quota_left = lambda *a, **k: None   # 不讀真實帳號的額度
seen = []
def fake(agent, system, prompt, cfg, **kw):
    seen.append(prompt)
    if "釐清需求" in system:
        return {"text": '```json\n{"simple": true, "questions": []}\n```', "in": 1, "out": 1, "cost": 0}
    return {"text": '```json\n{"stance":"agree","proposal":"ok"}\n```', "in": 1, "out": 1, "cost": 0}
providers.call = fake
providers.configured = lambda a, c: True
d = tempfile.mkdtemp(); p = os.path.join(d, "spec.md")
open(p, "w", encoding="utf-8").write("# 規格\n玩家要能跳躍 SECRET123")
user = {"sub": "filetest"}
files = engine.load_attachments([{"path": p}, {"name": "drop.txt", "content": "拖曳內容 XYZ789"}])
sid = engine.start(user, "看看我的規格", "", [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": True, "files": files})
while (sid in engine._running or sid in engine._settling): time.sleep(0.05)
data = storage.load_debate("filetest", sid)
print("note:", [m["body"] for m in data["messages"] if m["kind"] == "note"][:1])
print("file in first prompt:", "SECRET123" in seen[0], "XYZ789" in seen[0], "| status", data["status"])
assert "SECRET123" in seen[0] and "XYZ789" in seen[0] and data["status"] == "consensus" and not data["error"], (seen[0][-500:], data["status"], data["error"])
assert any("spec.md、drop.txt" in m["body"] for m in data["messages"] if m["kind"] == "note"); print("PASS")
shutil.rmtree(os.path.join(storage.APP_DIR, "users", hashlib.sha256(b"filetest").hexdigest()[:16]))
