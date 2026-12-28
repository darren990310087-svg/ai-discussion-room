import os, sys, tempfile, time
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"])
sys.path.insert(0, r"C:\claude\AI討論\app")
import storage, providers, engine
assert storage.APP_DIR.startswith(T)
U = {"sub": "t", "email": "", "name": "t", "picture": ""}; AIS3 = ["claude", "gpt", "gemini"]
providers.configured = lambda *a: True
left = {}; providers.quota_left = lambda a, *x, **k: left.get(a)
calls, log, fail, stance, use = [], [], {}, {}, {}
def fake(ai, system, prompt, cfg, **k):
    ph = ("followup" if "追問階段" in system else "analysis" if "釐清需求" in system else "debate" if "討論出答案" in system or "精進答案" in system else
          "final" if "會議書記" in system else "write" if "實際修改" in system else "review")
    calls.append((ph, ai)); log.append((ph, ai, system, prompt))
    if fail.get((ph, ai)): fail[(ph, ai)] -= 1; raise providers.QuotaError(f"{ai} 帳號額度用完")
    if ai in left: left[ai] -= use.get(ai, 0)
    b = {"analysis": '分析%s\n```json\n{"simple":false,"questions":[{"q":"問題%s"}]}\n```' % (ai, ai), "followup": '```json\n{"questions":[]}\n```',
         "debate": '%s的完整論點\n```json\n{"stance":"%s","proposal":"%s提案%d"}\n```' % (ai, stance.get(ai, "disagree"), ai if stance.get(ai) != "agree" else "共同", len(calls) if stance.get(ai) != "agree" else 0),
         "final": "結論\n需要寫程式：是", "write": "<<<FILE a.py>>>\nx = 1\n<<<END>>>\n好", "review": '```json\n{"approve":true,"issues":[]}\n```'}[ph]
    return {"text": b, "in": 1, "out": 1, "cost": 0}
providers.call = fake
def wait(i):
    e = time.time() + 15
    while (i in engine._running or i in engine._settling) and time.time() < e: time.sleep(.02)
    assert i not in engine._running, "timeout"; return storage.load_debate("t", i)
def new(ais=AIS3, pct=5, **o):
    calls.clear(); log.clear()
    return engine.start(U, "題目", "", [{"ai": a, "cap_pct": pct} for a in ais], {"quota_mode": "percent", "clarify": False, "drop_on_limit": True, "max_rounds": 4, **o})
said = lambda d: [m["agent"] for m in d["messages"] if m["kind"] == "debate"]
notes = lambda d: " ".join(m["body"] for m in d["messages"] if m["kind"] == "note")

# 1 gemini 第一輪後到 5% 上限 → 退出；其他兩個跑完 4 輪；看得到它的完整觀點
left.update(claude=90, gpt=90, gemini=90); use.update(gemini=6)
i = new(); d = wait(i)
assert said(d) == AIS3 + ["claude", "gpt"] * 3, said(d)
assert list(d["left"]) == ["gemini"] and "👋 Gemini 先退出討論" in notes(d) and d["stage"] == "done"
late = [x for x in log if x[0] == "debate"][-1]
assert "gemini的完整論點" in late[3] and "退出前的完整觀點" in late[3] and "已退出" in late[2] and "已退出" not in late[2].rpartition(providers.TASK_MARK)[0]   # 誰退出了只能寫在後段，前面的背景要跟之前一樣
fin = [x for x in log if x[0] == "final"][-1]; assert "之後退出" in fin[3] and "gemini提案" in fin[3]; print("PASS cap reached")
# 2 剩下兩個都同意 → 共識（不受已退出的影響）
stance.update(claude="agree", gpt="agree"); left.update(claude=90, gpt=90, gemini=90)
d = wait(new()); assert d["status"] == "consensus" and said(d)[:3] == AIS3 and "gemini" not in said(d)[3:], (d["status"], said(d)); print("PASS consensus of rest")
stance.clear()
# 3 關掉開關 → 跟以前一樣整場停下；手動讓它退出再繼續
left.update(claude=90, gpt=90, gemini=90); j = new(drop_on_limit=False); d = wait(j)
assert d["status"] == "limit" and not d["left"] and said(d) == AIS3 and d["limit_ai"] == "gemini"
engine.drop_ai(U, j, "gemini"); d = wait(j); assert said(d) == AIS3 + ["claude", "gpt"] * 3 and "gemini" in d["left"]
try: engine.drop_ai(U, j, "gpt"); assert 0
except ValueError as e: assert "只剩一個" in str(e)
print("PASS switch off + manual")
# 4 只有兩個 AI：一個到上限 → 由剩下的整理結論；加額度後回來
left.update(claude=90, gpt=90); use.clear(); use.update(claude=6); k = new(["claude", "gpt"]); d = wait(k)
assert d["status"] == "limit" and said(d) == ["claude", "gpt"], said(d)
assert calls[-1] == ("final", "gpt") and "claude" in d["left"] and "只剩 ChatGPT" in notes(d)
try: engine.extend(U, k, {"gpt": {"pct": 5}}, 1); assert 0
except ValueError as e: assert "Claude" in str(e)
use.clear(); engine.extend(U, k, {"claude": {"pct": 50}, "gpt": {"pct": 5}}, 1); d = wait(k)
assert not d["left"] and "claude" in said(d)[1:], (d["left"], said(d)); print("PASS two AIs + rejoin")
# 5 帳號額度真的用完（呼叫時報錯）：討論、分析、追問都能換人接手
left.update(claude=90, gpt=90, gemini=90); fail[("debate", "gpt")] = 1; d = wait(new()); assert "gpt" in d["left"] and "gpt" not in said(d) and d["stage"] == "done" and not d["error"]
fail[("analysis", "claude")] = 1; m = new(clarify=True); d = wait(m); assert d["stage"] == "awaiting_user" and list(d["left"]) == ["claude"] and "先判斷問題難度" in [x for x in log if x[1] == "gpt"][0][2]
fail[("analysis", "gemini")] = 1; m = new(clarify=True); d = wait(m); assert d["stage"] == "awaiting_user" and [q["q"] for q in d["questions"]] == ["問題claude", "問題gpt"]
d = None; m2 = new(clarify=True); wait(m2); fail[("followup", "gemini")] = 1; engine.answer(U, m2, ["甲"]); d = wait(m2); assert ("followup", "gpt") in calls and "gemini" in d["left"] and d["followups"] == 1 and d["stage"] == "done"
fail[("debate", "claude")] = 1; d = wait(new(["claude", "gpt"])); assert d["status"] == "limit" and list(d["left"]) == ["claude"] and d["final"]["alone"]   # 排在後面的 ChatGPT 有答完：照樣給答案，標明沒有互相核對
fail[("debate", "claude")] = fail[("debate", "gpt")] = 1; d = wait(new(["claude", "gpt"])); assert d["status"] == "error" and not d["left"]   # 兩個都沒答：當錯誤，可重試
print("PASS account exhausted")
# 6 自動續加優先於退出；無限討論到剩一個才停
left.update(claude=90, gpt=90, gemini=90); use.update(gemini=6); d = wait(new(auto_extend={"on": True, "pct": 50, "max": 1})); assert not d["left"]
left.update(claude=90, gpt=90, gemini=90); use.update(claude=1, gpt=2, gemini=6); d = wait(new(endless=True)); assert d["status"] == "limit" and set(d["left"]) == {"gemini", "gpt"} and said(d).count("claude") >= 3, (d["left"], said(d))
print("PASS auto-extend, endless")
# 7 寫程式：退出的 AI 額度還夠就回來審查；剩 2% 以下的不參加
use.clear(); p = os.path.join(T, "p"); os.mkdir(p); left["gemini"] = 1; calls.clear()
engine.start_coding(U, i, p, "gpt", 1, 100000); d = wait(i); assert d["code"]["status"] == "approved" and list(d["left"]) == ["gemini"] and calls == [("write", "gpt"), ("review", "claude")], (d["code"], calls)
left["gemini"] = 80; calls.clear(); p = os.path.join(T, "p2"); os.mkdir(p); engine.start_coding(U, i, p, "gpt", 1, 100000); d = wait(i); assert not d["left"] and ("review", "gemini") in calls, (calls, d["left"], d["code"]); print("PASS coding")
# 8 舊紀錄沒有新欄位也能用；一般錯誤可手動退出
fail.clear(); o = storage.load_debate("t", j); [o.pop(x, None) for x in ("left", "drop_on_limit", "limit_ai")]; o["status"], o["stage"], o["error"] = "error", "debate", "x"; storage.save_debate("t", o)
engine.drop_ai(U, j, "gpt"); d = wait(j); assert d["stage"] == "done" and "gpt" in d["left"] and not d["error"]
# 9 額度錯誤辨識
for a in ("gpt", "gemini", "grok"):
    try: providers._cli_error(a, "RESOURCE_EXHAUSTED quota")
    except providers.QuotaError: pass
assert storage.clean_prefs({"drop": False})["drop"] is False
print("ALL OK")

# 額度用完退出的 AI，額度恢復後自己回來；到這場上限的、手動退出的不會
calls.clear(); fail.clear(); stance.clear(); use.clear(); left.update(claude=90, gpt=90, gemini=90); fail[("debate", "gemini")] = 1
real_refresh = providers.refresh_left
def back_at(n):   # 第 n 次查 Gemini 時，額度才恢復
    seen = [0]
    def r(ais, *a, **k):
        if list(ais) == ["gemini"]: seen[0] += 1; left["gemini"] = 100 if seen[0] >= n else 1
        return {x: left.get(x) for x in ais}
    return r
providers.refresh_left = back_at(2); i = new(pct=50); d = wait(i)
s_ = said(d); assert "🔄 Gemini 的額度恢復了" in notes(d) and not d["left"] and s_.count("gemini") >= 2 and s_[:2] == ["claude", "gpt"], s_
print("PASS rejoins after quota reset")
providers.refresh_left = back_at(99); fail[("debate", "gemini")] = 1; i = new(pct=50); d = wait(i)
assert list(d["left"]) == ["gemini"] and "恢復" not in notes(d); print("PASS stays out while still empty")
left.update(claude=90, gpt=90, gemini=90); use.update(gemini=6); providers.refresh_left = back_at(1); i = new(); d = wait(i)
assert list(d["left"]) == ["gemini"] and "恢復" not in notes(d) and said(d).count("gemini") == 1; print("PASS cap stays out")
providers.refresh_left = real_refresh
