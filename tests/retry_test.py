import os, sys, json, tempfile, time
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"])
sys.path.insert(0, r"C:\claude\AI討論\app")
import storage, providers, engine
assert storage.APP_DIR.startswith(T)
U = {"sub": "t", "email": "", "name": "t", "picture": ""}
P = [{"ai": "claude"}, {"ai": "gpt"}, {"ai": "gemini"}]
providers.configured = lambda *a: True; providers.quota_left = lambda *a, **k: None
calls, fail, seen = [], {}, []
def phase(s):
    return ("followup" if "追問階段" in s else "analysis" if "釐清需求" in s else "debate" if "討論出答案" in s else
            "final" if "會議書記" in s else "list" if "關鍵項目" in s else "write" if "實際修改" in s else "review" if "審查" in s else "?")
def fake(ai, system, prompt, cfg, **k):
    ph = phase(system); calls.append((ph, ai)); seen.append((system, prompt, cfg["gemini_cli_model"]))
    if fail.get((ph, ai), 0) > 0:
        fail[(ph, ai)] -= 1; raise providers.ProviderError("模擬錯誤")
    body = {"analysis": '分析%s\n```json\n{"simple":false,"needs_code":true,"questions":[{"q":"問題%s","options":[]}]}\n```' % (ai, ai),
            "followup": '夠了\n```json\n{"questions":[]}\n```', "debate": '說%s\n```json\n{"stance":"agree","proposal":"答案甲"}\n```' % ai,
            "list": '```json\n{"items":[]}\n```', "final": "答案甲\n需要寫程式：是", "write": "<<<FILE a.py>>>\nx = 1\n<<<END>>>\n好", "review": '```json\n{"approve":true,"issues":[]}\n```'}[ph]
    return {"text": body, "in": 1, "out": 1, "cost": 0}
providers.call = fake
def wait(i):
    e = time.time() + 15
    while (i in engine._running or i in engine._settling) and time.time() < e: time.sleep(.02)
    assert i not in engine._running, "timeout"; return storage.load_debate("t", i)
att = os.path.join(T, "data.txt"); open(att, "w", encoding="utf-8").write("舊資料")
rule = os.path.join(T, "r.md"); open(rule, "w", encoding="utf-8").write("規則一")
c = storage.load_config(); c["rules_paths"] = [rule]; c["quota_mode"] = "tokens"; storage.save_config(c)
def new(**o): return engine.start(U, "題目", "", P, {"quota_mode": "tokens", "token_budget": 100000, "files": engine.load_attachments([{"name": "data.txt", "path": att}]), **o})

# 1 分析到第二位出錯
fail[("analysis", "gpt")] = 1; i = new(); d = wait(i); assert d["status"] == "error" and d["stage"] == "analysis"
open(att, "w", encoding="utf-8").write("新資料"); open(rule, "w", encoding="utf-8").write("規則二")
c = storage.load_config(); c["gemini_cli_model"] = "gemini-new"; storage.save_config(c)
calls.clear(); seen.clear(); engine.retry(U, i); d = wait(i)
assert calls == [("analysis", "gpt"), ("final", "claude")], calls
assert all("規則二" in s and "新資料" in p and m == "gemini-new" for s, p, m in seen[:1])     # 規則、附加檔、模型都重新讀取
assert "分析claude" not in seen[0][1] and d["stage"] == "awaiting_user" and d["status"] == "waiting" and not d["error"]
print("PASS analysis")
# 2 追問判斷出錯
fail[("followup", "gemini")] = 1; engine.answer(U, i, ["甲"]); d = wait(i); assert d["status"] == "error" and d["stage"] == "awaiting_user"
# 3 接著討論第一輪第二位出錯兩次
fail[("debate", "gpt")] = 2; calls.clear(); engine.retry(U, i); d = wait(i)
assert calls[0] == ("followup", "gemini") and sorted(calls[1:]) == [("debate", a) for a in ("claude", "gemini", "gpt")], calls
assert d["followups"] == 1 and d["status"] == "error" and d["stage"] == "debate"; print("PASS followup")
calls.clear(); engine.retry(U, i); d = wait(i); assert d["status"] == "error" and calls == [("debate", "gpt")]   # 又錯一次還能再按
calls.clear(); engine.retry(U, i); d = wait(i)
assert calls == [("debate", "gpt"), ("debate", "claude"), ("debate", "gpt"), ("debate", "gemini"), ("list", "claude"), ("final", "claude")], calls   # gemini 還沒表態前不能算共識
assert d["stage"] == "done" and d["status"] == "consensus" and [m["agent"] for m in d["messages"] if m["kind"] == "debate"] == ["claude", "gemini", "gpt", "claude", "gpt", "gemini"]; print("PASS debate")
try: engine.retry(U, i); assert 0
except ValueError as e: assert "沒有發生錯誤" in str(e)
# 4 開場第一位就出錯、無限討論
fail[("debate", "claude")] = 1; j = new(clarify=False); d = wait(j); assert d["status"] == "error"
engine.retry(U, j); assert wait(j)["status"] == "consensus"; print("PASS first speaker")
# 5 寫程式出錯
proj = os.path.join(T, "proj"); os.mkdir(proj); fail[("write", "gpt")] = 1
engine.start_coding(U, i, proj, "gpt", 1, 100000); d = wait(i); assert d["code"]["status"] == "error" and d["error"], d["code"]
calls.clear(); engine.retry(U, i); d = wait(i); assert d["code"]["status"] == "approved" and not d["error"] and calls[0] == ("write", "gpt"), (d["code"], calls)
assert os.path.exists(os.path.join(proj, "a.py")); print("PASS coding")
# 6 AI 沒登入：擋下並說明，錯誤狀態保留可再試
fail[("debate", "claude")] = 1; k = new(clarify=False); wait(k); providers.configured = lambda a, *x: a != "gpt"
try: engine.retry(U, k); assert 0
except ValueError as e: assert "ChatGPT" in str(e)
assert storage.load_debate("t", k)["status"] == "error"
os.remove(att); assert engine.reread_attachments(storage.load_debate("t", k)["files"]) == []   # 附加檔不見了：保留舊內容
print("ALL OK")
