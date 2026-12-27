import os, sys, tempfile, time, json
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"])
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import storage, providers, engine
assert storage.APP_DIR.startswith(T)
U = {"sub": "t", "email": "", "name": "t", "picture": ""}
providers.configured = lambda *a: True; providers.quota_left = lambda *a, **k: None
J = "```json\n%s\n```"
# 1 拆解
sp = engine.split_plain
for txt, want in [("精確內文\n\n【白話版】\n簡單說。\n第二句", ("精確內文", "簡單說。\n第二句")), ("內文\n**【白話版】**：好懂", ("內文", "好懂")),
                  ("內文\n## 【白話版】\n好懂", ("內文", "好懂")), ("只有內文", ("只有內文", "")), ("【白話版】只有白話", ("只有白話", "只有白話")), ("", ("", "")),
                  ("提到【白話版】這個詞但不在行首", ("提到【白話版】這個詞但不在行首", ""))]:
    assert sp(txt) == want, (txt, sp(txt))
b, j = engine.split_json("內文\n" + J % '{"stance":"agree","proposal":"第一行\n第二行"}' + "\n【白話版】放在後面"); assert j["stance"] == "agree" and sp(b) == ("內文", "放在後面")
print("PASS split")
# 2 整個流程：AI 之間只傳精確版；使用者欄位是白話版
log, bad, plain_on = [], {"final": False}, True
def fake(ai, system, prompt, cfg, **k):
    ph = "analysis" if "釐清需求" in system else "debate" if "討論出答案" in system else "final" if "會議書記" in system else "write" if "實際修改" in system else "review"
    log.append((ph, ai, system, prompt))
    if ph == "final" and bad["final"]: raise RuntimeError("壞了")
    pl = f"\n【白話版】\nPLAIN-{ph}-{ai}\n" if plain_on else "\n"
    b = {"analysis": f"TECH-an-{ai}{pl}" + J % '{"simple":false,"needs_code":true,"questions":[]}',
         "debate": f"TECH-de-{ai}{pl}" + J % '{"stance":"agree","proposal":"PROP"}', "final": "最終白話答案\n需要寫程式：是",
         "write": "<<<FILE a.py>>>\nx = 1\n<<<END>>>\n多了一個功能", "review": "可以用" + J % '{"approve":true,"issues":[]}'}[ph]
    return {"text": b, "in": 1, "out": 1, "cost": 0}
providers.call = fake
def wait(i):
    e = time.time() + 15
    while (i in engine._running or i in engine._settling) and time.time() < e: time.sleep(.02)
    d = storage.load_debate("t", i); assert not d["error"], d["error"]; return d
new = lambda: engine.start(U, "題目", "", [{"ai": "claude"}, {"ai": "gpt"}], {"quota_mode": "tokens", "clarify": True, "max_rounds": 2})
i = new(); d = wait(i)
ms = [m for m in d["messages"] if m["kind"] in ("analysis", "debate")]
assert len(ms) == 5 and all(m["plain"].startswith("PLAIN-") and "PLAIN" not in m["body"] and "白話版" not in m["body"] for m in ms), ms
assert not any("PLAIN-" in x[3] for x in log), "白話版不該傳給其他 AI"
assert any("TECH-de-gpt" in x[3] for x in log if x[:2] == ("debate", "claude"))
assert all("【輸出分兩份】" in x[2] for x in log if x[0] in ("analysis", "debate"))
fin = [x for x in log if x[0] == "final"][0]; assert "日常用語" in fin[3] and "PROP" in fin[3]
assert d["final"]["text"] == "最終白話答案" and "PROP" in d["final"]["detail"] and d["needs_code"] is True; print("PASS flow")
# 3 寫程式和審查：拿得到精確內容；說明要求白話
p = os.path.join(T, "p"); os.mkdir(p); log.clear(); engine.start_coding(U, i, p, "gpt", 1, 100000); d = wait(i)
w, r = [x for x in log if x[0] == "write"][0], [x for x in log if x[0] == "review"][0]
for x in (w, r): assert "最終白話答案" in x[3] and "TECH-de-claude" in x[3] and "TECH-de-gpt" in x[3] and "PLAIN-" not in x[3]
assert "日常用語" in w[2] and "日常用語" in r[2] and d["code"]["status"] == "approved"; print("PASS coding")
# 4 總結失敗 → 顯示白話版；關機中斷也是；沒寫白話版 → 照舊
bad["final"] = True; d = wait(new()); assert d["final"]["text"].startswith("PLAIN-debate"), d["final"]
d["stage"], d["status"] = "debate", "running"; assert engine.heal(U, d)["final"]["text"].startswith("PLAIN-debate")
plain_on = False; d = wait(new()); assert d["final"]["text"] == "PROP" and all(m["plain"] == "" and m["body"].startswith("TECH") for m in d["messages"] if m["kind"] == "debate")
for m in d["messages"]: m.pop("plain", None)   # 舊紀錄沒有這個欄位
d["stage"], d["status"] = "debate", "running"; assert engine.heal(U, d)["final"]["text"] == "PROP"
print("PASS fallback\nALL OK")
