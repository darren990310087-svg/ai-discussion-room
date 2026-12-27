# 「繼續討論」的額度數字要準：停下後在別處用掉的、額度重置、最後一次發言，都要算對
import os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine, providers, storage
providers.configured = lambda *a, **k: True
left, slow, asked = {}, [0], []
def look(a, *x, **k):
    asked.append(a); time.sleep(slow[0]); return left.get(a)
providers.quota_left = look
def fake(agent, system, prompt, cfg, **kw):
    left[agent] -= 1
    if "會議書記" in system: return {"text": "整合答案\n需要寫程式：否", "in": 1, "out": 1, "cost": 0}
    return {"text": f'x\n```json\n{{"stance":"disagree","proposal":"{agent} {time.time()}"}}\n```', "in": 10, "out": 10, "cost": 0}
providers.call = fake
user = {"sub": "qt"}
def wait(i):
    end = time.time() + 60
    while (i in engine._running or i in engine._settling) and time.time() < end: time.sleep(.02)
    d = storage.load_debate("qt", i); assert not d.get("error"), d.get("error"); return d
def go(cap=50, rounds=2):
    left.update(claude=60, gpt=90)
    i = engine.start(user, "q", "", [{"ai": "claude", "cap_pct": cap}, {"ai": "gpt", "cap_pct": 50}],
                     {"clarify": False, "max_rounds": rounds, "quota_mode": "percent"})
    return i, wait(i)

# 1 最後一次發言和整理結論也算進去：記錄的 = 真正用掉的
i, d = go(); q = d["quota"]
assert q["used"] == {"claude": 60 - left["claude"], "gpt": 90 - left["gpt"]} and q["now"] == left, (q, left)
print("PASS 停下後補量")

# 2 停著時在別處用掉 20%：核對視窗看到最新剩餘，這場已用不變，也不會一繼續就被擋
i, d = go(cap=10); used = d["quota"]["used"]["claude"]; left["claude"] -= 20
n = engine.quota_now(user, i)
assert n["now"]["claude"] == left["claude"] and n["used"]["claude"] == used, n
before = left["claude"]; engine.extend(user, i, {}, 1); d = wait(i); q = d["quota"]
assert q["used"]["claude"] == used + before - left["claude"] and len([m for m in d["messages"] if m["kind"] == "debate"]) > 4, q
print("PASS 別處用掉的不算這場")

# 3 停著時額度重置（剩餘變多）：這場已用不會歸零
left["claude"] = 100; used = q["used"]["claude"]; engine.extend(user, i, {"claude": {"pct": 20}}, 1); q = wait(i)["quota"]
assert q["used"]["claude"] == used + 100 - left["claude"], q
print("PASS 停著時重置")

# 4 討論途中重置也不歸零
s = engine._session(user, i); q = s.data["quota"]; used = q["used"]["claude"]
left["claude"] = 100 if q["now"]["claude"] < 100 else 101
s.measure(); assert q["used"]["claude"] == used, q
left["claude"] -= 3; s.measure(); assert q["used"]["claude"] == used + 3, q
print("PASS 途中重置")

# 4b 同時跑兩場、用同一個帳號：帳號一共掉 12%，花了 3/4 tokens 的那場算 9%，另一場算 3%，不會兩場都記 12%
def two():
    out = []
    for _ in range(2):
        x = engine.Session(user, "q", "", [{"ai": "claude", "cap_pct": 50}, {"ai": "gpt", "cap_pct": 50}], {"quota_mode": "percent"}, storage.load_config()); x.init_quota(); out.append(x)
    return out
def spend(x, n, drop):
    left["claude"] -= drop; x.data["usage"]["claude"]["in"] += n; engine._burn["claude"] = engine._burn.get("claude", 0) + n; x.measure(0)
left.update(claude=80, gpt=90); a, b = two(); U = lambda x: x.data["quota"]["used"]["claude"]
spend(a, 300, 4); spend(b, 100, 4); spend(a, 300, 4); spend(b, 100, 0); a.measure(0)
assert (U(a), U(b)) == (9, 3) and a.data["quota"]["now"]["claude"] == 68 and a.data["quota"]["start"]["claude"] == 77, (a.data["quota"], b.data["quota"])
left["claude"] -= 10; a.measure(0, rebase=True); assert U(a) == 9; spend(a, 50, 2); assert U(a) == 11, a.data["quota"]   # 停著時別人用掉的不算，接著只算自己的
print("PASS 同時跑兩場會分攤")

# 5 真的到上限還是會擋，而且失敗時不會把加的額度存進去
i, d = go(cap=2, rounds=5); caps = d["quota"]["caps"]
try: engine.extend(user, i, {"gpt": {"pct": 5}}, 1); raise SystemExit("FAIL 沒擋")
except ValueError as e: assert "上限" in str(e), e
assert storage.load_debate("qt", i)["quota"]["caps"] == caps
print("PASS 到上限會擋")

# 6 補量還沒好就按繼續：等它存好，不會讀到舊數字；這時刪除也不會又寫回來
slow[0] = .3; left.update(claude=60, gpt=90)
i = engine.start(user, "q", "", [{"ai": "claude", "cap_pct": 50}, {"ai": "gpt", "cap_pct": 50}], {"clarify": False, "max_rounds": 1, "quota_mode": "percent"})
while i in engine._running: time.sleep(.005)
assert i in engine._settling; assert engine.quota_now(user, i)["used"]["claude"] == 60 - left["claude"]
i = engine.start(user, "q", "", [{"ai": "claude", "cap_pct": 50}, {"ai": "gpt", "cap_pct": 50}], {"clarify": False, "max_rounds": 1, "quota_mode": "percent"})
while i in engine._running: time.sleep(.005)
t = engine._settling[i][1]; engine.delete(user, i); t.join(); assert not storage.load_debate("qt", i)
print("PASS 補量中按繼續、刪除")

# 7 寫程式：停止再繼續，已用 % 接著算，上限不變；到上限就不再多寫一次
import os, tempfile
slow[0] = 0; F = tempfile.mkdtemp(); left.update(claude=90, gpt=90); wrote = []; cost = {"claude": 1, "gpt": 1}; stop = [True]; talk = fake
def coder(agent, system, prompt, cfg, **kw):
    if "實際修改" not in system and "程式碼審查" not in system: return talk(agent, system, prompt, cfg, **kw)
    left[agent] -= cost[agent]
    if "程式碼審查" in system: return {"text": '```json\n{"approve": false, "issues": ["再改"]}\n```', "in": 10, "out": 10, "cost": 0}
    wrote.append(1); open(os.path.join(F, "a.txt"), "w").write(str(len(wrote)))
    if stop[0]: engine.stop(sid)
    return {"text": "好", "in": 10, "out": 10, "cost": 0}
providers.call = coder
sid = engine.start(user, "q", F, [{"ai": "claude", "cap_pct": 50}, {"ai": "gpt", "cap_pct": 50}], {"clarify": False, "max_rounds": 1, "quota_mode": "percent"}); wait(sid)
cost["claude"] = 8; engine.start_coding(user, sid, F, "claude", 1, None, {"claude": {"pct": 10}, "gpt": {"pct": 10}}, {"pct": 40}); d = wait(sid)
assert d["code"]["status"] == "stopped" and d["quota"]["used"]["claude"] == 8, d["quota"]
left["claude"] -= 20   # 停著時在別處用掉的不算
engine.resume(user, sid); d = wait(sid); assert d["quota"]["used"]["claude"] == 16 and d["code"]["caps"]["claude"]["pct"] == 10 and len(wrote) == 2, d["quota"]
engine.resume(user, sid); d = wait(sid); assert len(wrote) == 2 and d["code"]["status"] == "limit" and "上限 10%" in d["limit_reason"], (len(wrote), d["code"]["status"])
print("PASS 停止再繼續不歸零")
# 8 用了 16%、上限 10%、再加 5% → 真的能再用 5%；沒加就擋下，不花額度
try: engine.extend(user, sid, {}, 1); raise SystemExit("FAIL 沒擋")
except ValueError as e: assert "加一點額度" in str(e), e
cost["claude"] = 1; stop[0] = False; engine.extend(user, sid, {"claude": {"pct": 5}}, 1); d = wait(sid); assert d["code"]["caps"]["claude"]["pct"] == 21 and len(wrote) == 3 and d["quota"]["used"]["claude"] == 17, (d["code"]["caps"], d["quota"])
d["code"]["total"] = {"pct": 5}; storage.save_debate("qt", d)
try: engine.extend(user, sid, {}, 1); raise SystemExit("FAIL 總上限沒擋")
except ValueError as e: assert "總上限加" in str(e), e
used = sum(d["quota"]["used"].values()); engine.extend(user, sid, {}, 1, None, {"pct": 4}); d = wait(sid); assert d["code"]["total"]["pct"] == round(used + 4, 1) and len(wrote) == 4, d["code"]["total"]
engine.feedback(user, sid, "再改"); d = wait(sid); assert d["quota"]["used"]["claude"] < 5 and d["code"]["caps"]["claude"]["pct"] == 21; print("PASS 超用後續加")
# 9 自動續加：次數用完、或帳號快沒額度，按繼續要先擋下；還有次數就放行
def ses(auto, now=50, **q):
    s = engine.Session(user, "x", "", [{"ai": "claude", "cap_pct": 5}, {"ai": "gpt", "cap_pct": 5}], {"quota_mode": "percent", "clarify": False}, storage.load_config()); d = s.data
    left.update(claude=now, gpt=50); d.update(stage="done", status="limit", final={"kind": "limit", "text": ""}, auto_extend={"on": True, "pct": 1, "tok": 1000, **auto}); d["quota"].update(start={"claude": now + 10, "gpt": 50}, now={"claude": now, "gpt": 50}, used={"claude": 10, "gpt": 0}); s.save(); return s
for auto, now in (({"max": 1, "count": 1}, 50), ({"max": 9, "count": 0}, 2)):
    try: engine.extend(user, ses(auto, now).data["id"], {}, 1); raise SystemExit("FAIL 沒擋")
    except ValueError as e: assert "Claude" in str(e), e
i = ses({"max": 9, "count": 0}).data["id"]; engine.extend(user, i, {}, 1); assert [m for m in wait(i)["messages"] if m["kind"] == "debate"]; print("PASS 自動續加用完會擋")
# 10 自動續加一次就要加到超過已用量；最後一定重新檢查
s = ses({"max": 9, "count": 0}); assert s.budget_hit() is False and s.caps()["claude"]["pct"] == 11 and s.data["auto_extend"]["count"] == 1, s.caps()
s = ses({"max": 0, "count": 0}); assert s.budget_hit() is True; print("PASS 自動續加不會白加")
# 11 一直查不到額度：偶爾一次沒關係，超過 5 分鐘就停；按繼續會重新給機會
s = ses({"on": False}); s.caps()["claude"]["pct"] = 50; now = [1000.0]; real = storage.now; storage.now = lambda: now[0]; s.data["quota"]["settled"] = False; s.init_quota()
assert not s.budget_hit(); left["claude"] = None; assert not s.budget_hit(); now[0] += 200; assert not s.budget_hit(); left["claude"] = 50; assert not s.budget_hit(); now[0] += 200; left["claude"] = None
assert not s.budget_hit(); now[0] += 301; assert s.budget_hit() and "查不到 Claude" in s.data["limit_reason"]; s.init_quota(); assert not s.budget_hit(); storage.now = real; print("PASS 查不到額度會停")

# 12 兩個 AI 都到上限：一次說完
s = ses({"on": False}); s.data["quota"]["used"]["gpt"] = 7; s.save()
try: engine.extend(user, s.data["id"], {}, 1); raise SystemExit("FAIL 沒擋")
except ValueError as e: assert "請替 Claude、ChatGPT 加" in str(e), e
print("PASS 一次列出所有到上限的")
