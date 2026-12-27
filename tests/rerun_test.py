import os, sys, tempfile, time
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"])
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import storage, providers, engine
assert storage.APP_DIR.startswith(T)
U = {"sub": "t", "email": "", "name": "t", "picture": ""}; left = {}; use = {}; calls = []; seen = []
providers.configured = lambda *a: True; providers.quota_left = lambda a, *x, **k: left.get(a)
def fake(ai, system, prompt, cfg, **k):
    calls.append(ai); seen.append(system + prompt); left[ai] = left.get(ai, 90) - use.get(ai, 0)
    return {"text": '論點\n```json\n{"stance":"disagree","proposal":"%s%d","questions":[]}\n```' % (os.urandom(20).hex(), len(calls)) if "會議書記" not in system else "【答案】結論", "in": 1, "out": 1, "cost": 0}
providers.call = fake
def wait(i):
    e = time.time() + 15
    while (i in engine._running or i in engine._settling) and time.time() < e: time.sleep(.02)
    assert i not in engine._running; return storage.load_debate("t", i)
f = os.path.join(T, "a.html"); open(f, "w", encoding="utf-8").write("舊內容")
def new(ais=("claude", "gpt"), **o):
    left.clear(); left.update(claude=90, gpt=90, gemini=90); calls.clear()
    return engine.start(U, "題目", "", [{"ai": a, "role": "qa", "cap_pct": 5} for a in ais], {"quota_mode": "percent", "clarify": False, "max_rounds": 2, "files": engine.load_attachments([{"name": "a.html", "path": f}]), **o})
# 1 輪數到了停下：加 0 也能繼續，而且不寫「續加額度」（第 3 輪：2 個 AI、1 次「是不是卡住」、1 次結論）
i = new(); d = wait(i); assert d["status"] == "limit"; n = len(calls)
engine.extend(U, i, {"claude": {"pct": 0}, "gpt": {"pct": 0}}, 1); d = wait(i); assert len(calls) == n + 4 and d["max_rounds"] == 3
assert any(m["body"].startswith("繼續討論到第 3 輪：沿用原本額度") for m in d["messages"]); print("PASS zero after rounds")
# 2 全部重跑：新的一場、原本的留著、輪數用原本選的、檔案重新讀、設定一樣
open(f, "w", encoding="utf-8").write("新內容"); before = storage.load_debate("t", i); seen.clear(); j = engine.rerun(U, i); e = wait(j)
assert j != i and storage.load_debate("t", i) == before and e["max_rounds"] == 2 and e["topic"] == "題目" and all("新內容" in p for p in seen if "附加" in p) and any("新內容" in p for p in seen)
assert [(p["ai"], p["role"], p["cap_pct"]) for p in e["participants"]] == [(p["ai"], p["role"], p["cap_pct"]) for p in d["participants"]] and e["quota"]["mode"] == "percent" and e["clarify"] is False
print("PASS rerun")
# 3 有人額度到上限：加 0 要先擋下並說清楚，紀錄不變；加了就能繼續
use["gpt"] = 6; i = new(); d = wait(i); assert d["status"] == "limit" and "ChatGPT" in d["limit_reason"]; n = len(calls)
try: engine.extend(U, i, {"gpt": {"pct": 0}}, 1); assert 0
except ValueError as x: assert "請替 ChatGPT 加一點額度" in str(x), x
assert len(calls) == n and storage.load_debate("t", i) == d; use.clear(); engine.extend(U, i, {"gpt": {"pct": 5}}, 1); wait(i); assert len(calls) > n; print("PASS zero at cap")
# 4 三個 AI：沒開「先退出」加 0 會擋；資料夾不見、還在跑時不能重跑
use["gpt"] = 6; i = new(("claude", "gpt", "gemini")); d = wait(i); use.clear()
d["drop_on_limit"] = True; storage.save_debate("t", d); engine.extend(U, i, {}, 1); d = wait(i); assert "gpt" in d["left"] and d["stage"] == "done"; print("PASS zero with drop")
d["folder"] = os.path.join(T, "gone"); storage.save_debate("t", d)
try: engine.rerun(U, i); assert 0
except ValueError as x: assert "找不到專案資料夾" in str(x)
engine._running["x1"] = 1
try: engine.rerun(U, "x1"); assert 0
except ValueError as x: assert "正在進行中" in str(x)
print("ALL OK")
