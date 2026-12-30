import guard.sitecustomize  # noqa  單獨執行時也不碰真正的紀錄
import sys, time, hashlib, os, shutil, tempfile
sys.path.insert(0, r"C:\claude\AI討論\app")
import engine, providers, storage

ok = True
def check(name, cond, info=""):
    global ok
    ok &= bool(cond); print(("PASS " if cond else "FAIL ") + name, "" if cond else info)

BAD = "<!DOCTYPE html><html><body><button id='b'>x</button>\n<script>\nconst b = document.getElementById('b');\nreturn;\nb.onclick = () => alert(1);\n})();\n</script></body></html>"
GOOD = "<!DOCTYPE html><html><body><button id='b'>x</button>\n<script>\n(() => {\nconst b = document.getElementById('b');\nb.onclick = () => alert(1);\n})();\n</script></body></html>"
log = []
mode = {"fix": True}
providers.quota_left = lambda *a, **k: None   # 不讀真實帳號的額度
def fake(agent, system, prompt, cfg, **kw):
    if "釐清需求" in system:
        return {"text": '```json\n{"simple": true, "questions": []}\n```', "in": 1, "out": 1, "cost": 0}
    if "討論出答案" in system:
        return {"text": 'x\n```json\n{"stance":"agree","proposal":"做一個按鈕頁"}\n```', "in": 1, "out": 1, "cost": 0}
    if "會議書記" in system:
        return {"text": "做一個按鈕頁\n需要寫程式：是", "in": 1, "out": 1, "cost": 0}
    if "實際修改專案程式碼" in system:
        fixing = "自動語法檢查發現" in prompt
        log.append(("write", "fix" if fixing else "first"))
        content = GOOD if fixing and mode["fix"] else BAD
        return {"text": f"<<<FILE index.html>>>\n{content}\n<<<END>>>\n寫好了", "in": 10, "out": 10, "cost": 0}
    if "程式碼審查" in system:
        log.append(("review", "語法檢查" in prompt and "沒有發現語法錯誤" in prompt))
        return {"text": '好\n```json\n{"approve": true, "issues": []}\n```', "in": 5, "out": 5, "cost": 0}
    return {"text": "?", "in": 1, "out": 1, "cost": 0}

providers.call = fake
providers.configured = lambda a, c: True
user = {"sub": "syntest", "email": "", "name": "T", "picture": ""}
def wait(sid):
    while (sid in engine._running or sid in engine._settling): time.sleep(0.05)
    return storage.load_debate("syntest", sid)

# 1) 寫壞 → 自動抓到 → 寫程式的 AI 修好 → 才審查，審查通過
folder = tempfile.mkdtemp()
sid = engine.start(user, "做一個按鈕頁", folder, [{"ai": "gpt"}, {"ai": "gemini"}], {"clarify": True})
wait(sid)
engine.start_coding(user, sid, folder, "gpt", 1, 50000)
d = wait(sid)
syn = [m for m in d["messages"] if m["kind"] == "syntax"]
check("flow order: write, fix, review", log == [("write", "first"), ("write", "fix"), ("review", True)], log)
check("syntax error message recorded with line", syn and not syn[0]["ok"] and syn[0]["errors"][0]["path"] == "index.html" and syn[0]["errors"][0]["line"] == 4, syn[:1])
check("fixed message recorded", len(syn) == 2 and syn[1]["ok"])
check("approved (review round not used up by syntax fix)", d["code"]["status"] == "approved" and not d["code"].get("syntax"), (d["code"]["status"], d["code"].get("syntax")))
check("file on disk is the good one", open(os.path.join(folder, "index.html"), encoding="utf-8").read().strip() == GOOD.strip(), repr(open(os.path.join(folder, "index.html"), encoding="utf-8").read()[-40:]))

# 2) 一直修不好 → 不浪費額度請人審查，最後標記仍有錯
log.clear(); mode["fix"] = False
folder2 = tempfile.mkdtemp()
sid2 = engine.start(user, "做一個按鈕頁", folder2, [{"ai": "gpt"}, {"ai": "gemini"}], {"clarify": True})
wait(sid2)
engine.start_coding(user, sid2, folder2, "gpt", 2, 50000)
d = wait(sid2)
check("never-fixed: no reviewer called", not any(k == "review" for k, _ in log), log)
check("never-fixed: writer retried (1 + 2 tries, + round fix + 2 tries)", [k for k, _ in log].count("write") == 6, log)
check("never-fixed: status limit with syntax left", d["code"]["status"] == "limit" and d["code"]["syntax"], (d["code"]["status"], d["code"].get("syntax")))

# 3) 檢查器壞掉不能擋住流程
log.clear(); mode["fix"] = True
real = engine.syntaxcheck.check
engine.sitecheck.check = lambda *a, **k: ([], [], [], [])   # 這裡只看語法檢查壞掉；開網站檢查會抓到同一個錯
engine.syntaxcheck.check = lambda f, p, missed=None: (_ for _ in ()).throw(RuntimeError("boom"))
folder3 = tempfile.mkdtemp()
sid3 = engine.start(user, "做一個按鈕頁", folder3, [{"ai": "gpt"}, {"ai": "gemini"}], {"clarify": True})
wait(sid3); engine.start_coding(user, sid3, folder3, "gpt", 1, 50000); d = wait(sid3)
check("checker crash: flow continues, reviewer is told", ("review", False) in log and any("語法檢查沒有完成" in (m.get("body") or "") for m in d["messages"]) and d["code"]["status"] == "approved", (log, d["code"]["status"]))
engine.syntaxcheck.check = real

for f in (folder, folder2, folder3):
    shutil.rmtree(f, ignore_errors=True)
shutil.rmtree(os.path.join(storage.APP_DIR, "users", hashlib.sha256(b"syntest").hexdigest()[:16]), ignore_errors=True)
print("ALL OK" if ok else "SOME FAILED"); sys.exit(0 if ok else 1)
