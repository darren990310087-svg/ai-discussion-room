import guard.sitecustomize  # noqa  單獨執行時也不碰真正的紀錄
import sys, time, os, shutil, hashlib
sys.path.insert(0, r"C:\claude\AI討論\app")
import engine, providers, storage
providers.configured = lambda a, c, wait=True: True
providers.quota_left = lambda agent, cfg, max_age=30: None
CASE = {}
def fake(agent, system, prompt, cfg, **kw):
    if "會議書記" in system:
        return {"text": "【答案】- 用 Flask 寫一個登入頁\n- 加上密碼雜湊\n\n" + CASE["synth"], "in": 1, "out": 1, "cost": 0}
    if "釐清需求" in system:
        return {"text": f'分析\n```json\n{{"simple": false, "needs_code": {CASE["analysis"]}, "questions": []}}\n```', "in": 10, "out": 10, "cost": 0}
    return {"text": 'x\n```json\n{"stance":"agree","proposal":"same"}\n```', "in": 10, "out": 10, "cost": 0}
providers.call = fake
user = {"sub": "needtest"}
def run(want, analysis, synth, clarify=True):
    CASE.update(analysis=analysis, synth=synth)
    sid = engine.start(user, "q", "", [{"ai": "gpt"}, {"ai": "gemini"}], {"clarify": clarify, "max_rounds": 1, "quota_mode": "tokens"})
    while (sid in engine._running or sid in engine._settling): time.sleep(0.05)
    d = storage.load_debate("needtest", sid)
    got = d.get("needs_code"), d["final"]["text"].splitlines()[-1]; assert got == (want, "- 加上密碼雜湊") and not d["error"], (got, d["error"])   # 「需要寫程式」那一行不給使用者看
    return got
print("1 需要（兩次都是）     ", run(True, "true", "需要寫程式：是"))
print("2 不需要（兩次都否）   ", run(False, "false", "需要寫程式：否"))
print("3 結論推翻初判          ", run(True, "false", "**需要寫程式：是**"))
print("4 沒寫判斷 → 用初判     ", run(True, "true", ""))
print("5 不問細節（只看結論）  ", run(False, "true", "需要寫程式： 否", clarify=False))
print("PASS")
shutil.rmtree(os.path.join(storage.APP_DIR, "users", hashlib.sha256(b"needtest").hexdigest()[:16]))
