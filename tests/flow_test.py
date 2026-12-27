import os, sys, time, tempfile, json
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine, providers, storage
providers.quota_left = lambda *a, **k: None   # 不讀真實帳號的額度

calls = []
def fake(agent, system, prompt, cfg, cwd=None, tools="", max_tokens=1500, model_override=None, timeout=420, **kw):
    calls.append((agent, tools))
    if "釐清需求" in system:
        return {"text": f"{agent} 理解。\n```json\n{{\"questions\": [{{\"q\": \"用什麼語言？\", \"options\": [\"Python\", \"JS\"]}}]}}\n```", "in": 100, "out": 50, "cost": 0}
    if "討論出答案" in system:
        st = "agree" if "第 2/" in prompt or "第 1/" in prompt else "disagree"
        return {"text": f"{agent} 觀點\n```json\n{{\"stance\": \"{st}\", \"proposal\": \"寫一個 hello.py 印出 hello\"}}\n```", "in": 200, "out": 80, "cost": 0}
    if "會議書記" in system:
        return {"text": "【答案】- 建立 hello.py\n- 印出 hello", "in": 50, "out": 20, "cost": 0}
    if "實際修改專案程式碼" in system:
        n = len([c for c in calls if c[0] == agent and "w" in c[1]]) if False else 0
        content = "print('hello')" if "審查意見" not in prompt else "def main():\n    print('hello')\n\nmain()"
        return {"text": f"<<<FILE hello.py>>>\n{content}\n<<<END>>>\n<<<FILE ../evil.txt>>>\nx\n<<<END>>>\n新增 hello.py", "in": 300, "out": 100, "cost": 0}
    if "程式碼審查" in system:
        ok = "def main" in prompt
        return {"text": f"審查\n```json\n{{\"approve\": {str(ok).lower()}, \"issues\": {[] if ok else ['請包成 main 函式']!r}}}\n```".replace("'", '"'), "in": 150, "out": 40, "cost": 0}
    return {"text": "?", "in": 1, "out": 1, "cost": 0}

providers.call = fake
providers.configured = lambda a, c: True
user = {"sub": "flowtest", "email": "", "name": "T", "picture": ""}
folder = tempfile.mkdtemp()
open(os.path.join(folder, "README.md"), "w").write("demo\n")

def wait(sid):
    while (sid in engine._running or sid in engine._settling): time.sleep(0.05)
    return storage.load_debate("flowtest", sid)

sid = engine.start(user, "寫個 hello world", folder, [{"ai": "gpt", "role": "devil"}, {"ai": "gemini", "role": "custom", "custom": "效能專家"}], {"clarify": True})
d = wait(sid); print("1", d["stage"], d["status"], [q["q"] for q in d["questions"]])
engine.answer(user, sid, ["Python"])
d = wait(sid); print("2", d["stage"], d["status"], d["final"]["text"][:30], len([m for m in d["messages"] if m["kind"] == "debate"]))
engine.start_coding(user, sid, folder, "gpt", 2, 50000)
d = wait(sid); print("3", d["stage"], d["code"]["status"], d["code"]["changed"], open(os.path.join(folder, "hello.py")).read()[:20])
print("evil escaped?", os.path.exists(os.path.join(os.path.dirname(folder), "evil.txt")))
print("kinds", [m["kind"] + ":" + m["agent"] for m in d["messages"]])
engine.revert(user, sid)
print("4 after revert hello exists:", os.path.exists(os.path.join(folder, "hello.py")), "readme:", open(os.path.join(folder, "README.md")).read().strip())
# 兩個 AI 都不同意 → 測僵局/上限
def stubborn(agent, system, prompt, cfg, **kw):
    if "會議書記" in system: return {"text": "【答案】整合\n仍有分歧：A vs B", "in": 1, "out": 1, "cost": 0}
    return {"text": f'x\n```json\n{{"stance":"disagree","proposal":"{agent} 的方案"}}\n```', "in": 10, "out": 10, "cost": 0}
providers.call = stubborn
sid2 = engine.start(user, "吵架", "", [{"ai": "claude"}, {"ai": "gpt"}, {"ai": "gemini"}], {"clarify": False, "max_rounds": 8})
d = wait(sid2); print("5", d["status"], len(d["messages"]), d["final"]["unresolved"])
# 簡單問題：第一位分析者回 simple=true → 不問細節、不讓其他人分析、直接討論
seen = []
def simple(agent, system, prompt, cfg, **kw):
    seen.append(agent + (":analysis" if "釐清需求" in system else ""))
    if "釐清需求" in system:
        assert '"simple": false' in system, "first analyst prompt lacks simple flag"
        return {"text": '簡單\n```json\n{"simple": true, "questions": []}\n```', "in": 5, "out": 5, "cost": 0}
    if "會議書記" in system: return {"text": "【答案】2", "in": 1, "out": 1, "cost": 0}
    return {"text": 'x\n```json\n{"stance":"agree","proposal":"答案是 2"}\n```', "in": 5, "out": 5, "cost": 0}
providers.call = simple
sid3 = engine.start(user, "1+1 等於多少", "", [{"ai": "claude"}, {"ai": "gpt"}, {"ai": "gemini"}], {"clarify": True, "max_rounds": 6})
d = wait(sid3); print("6 simple:", d["stage"], d["status"], "questions", d["questions"], "max_rounds", d["max_rounds"], "calls", seen)
import shutil; shutil.rmtree(os.path.join(storage.APP_DIR, "users", __import__("hashlib").sha256(b"flowtest").hexdigest()[:16]))
