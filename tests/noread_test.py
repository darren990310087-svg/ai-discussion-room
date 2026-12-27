# 有專案時 Grok 不讀檔案，只審查別人的說法；沒有專案時照舊。全部用假的 AI
import sys, os, time, json, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine as e, providers as p, storage
F = tempfile.mkdtemp(); open(os.path.join(F, "m.py"), "w", encoding="utf-8").write("def only_in_file():\n    return 'SECRET_CODE'\n")
p.configured = lambda *a: True; p.quota_left = lambda *a, **k: None; U = {"sub": "noread", "email": "", "name": "T", "picture": ""}; calls, ASK_READ, STANCE = [], [False], ["agree"]
def fake(ai, system, prompt, cfg, **k):
    kind = "sum" if "會議書記" in system else "code" if "實際修改專案程式碼" in system else "review" if "程式碼審查" in system else "ana" if "釐清需求" in system else "talk"
    calls.append((kind, ai, system + prompt)); full = system + prompt
    if kind == "talk" and ai != "grok" and "你要看的 m.py" not in full and "已經看過的程式碼" not in full and F_ON[0]: t = '{"read": ["m.py:1-2"]}'
    elif ai == "grok" and ASK_READ[0] and kind in ("talk", "review"): t = '```json\n{"read": ["m.py:1-2"]}\n```'
    else: t = {"sum": "【答案】結論", "code": "<<<FILE new.py>>>\nx = 1\n<<<END>>>\n好", "review": '好\n```json\n{"approve": true, "issues": []}\n```', "ana": '懂了\n```json\n{"simple": false, "questions": []}\n```',
               "talk": '論點_%s\n```json\n{"stance":"%s","proposal":"m.py:2 的回傳值有錯，應該改成別的","claims":[]}\n```' % (ai, STANCE[0])}[kind]
    return {"text": t, "in": 5, "out": 5, "cost": 0}
p.call = fake; F_ON = [True]
def wait(i):
    end = time.time() + 30
    while i in e._running or i in e._settling: assert time.time() < end; time.sleep(.01)
    d = storage.load_debate("noread", i); assert not d["error"], d["error"]; return d
def go(folder, ais=("claude", "gpt", "grok"), rounds=3, stance="agree", ask=False, clarify=False):
    calls.clear(); STANCE[0], ASK_READ[0], F_ON[0] = stance, ask, bool(folder)
    return wait(e.start(U, "找問題", folder, [{"ai": a} for a in ais], {"clarify": clarify, "max_rounds": rounds, "quota_mode": "tokens", "ask": False}))
rounds = lambda d, ai: [m["round"] for m in d["messages"] if m["kind"] == "debate" and m["agent"] == ai]
of = lambda ai, *kinds: [t for k, a, t in calls if a == ai and k in kinds]
notes = lambda d: " ".join(m["body"] for m in d["messages"] if m["kind"] == "note")

d = go(F, stance="disagree"); g = of("grok", "talk"); assert rounds(d, "grok") == [2, 3] and rounds(d, "claude") == [1, 2, 3] and len(g) == 2, (rounds(d, "grok"), len(g))
assert all("SECRET_CODE" not in t and "only_in_file" not in t and "看專案檔案】" not in t and "你的工作：審查" in t and "論點_claude" in t for t in g) and any("SECRET_CODE" in t for t in of("claude", "talk"))
assert notes(d).count("不讀專案檔案") == 1; print("PASS reviews the others, never gets code")
claim = [{"text": "人口 5 萬", "source": "m.py:2", "quote": "檔案裡根本沒有這句話喔"}]; s0 = e.Session(U, "x", F, [{"ai": "claude"}, {"ai": "grok"}], {}, storage.load_config()); say = lambda c: '好\n```json\n' + json.dumps({"proposal": "看 m.py:1", "claims": c}) + '\n```'
assert s0.gate("claude", say([]), [])[1] and not s0.gate("grok", say([]), [])[1] and "沒有人看過" in str(s0.gate("grok", say([]), [])[0]) and s0.gate("grok", say(claim), [])[1]; print("PASS unread places only marked, made-up sources still sent back")
d = go(F, ask=True, stance="disagree"); assert all("SECRET_CODE" not in t for t in of("grok", "talk")) and len(of("grok", "talk")) == 4; print("PASS asking for a file gives nothing")   # 每輪最多退回一次
d = go(F, rounds=1); assert rounds(d, "grok") == [2] and d["max_rounds"] == 2 and d["status"] == "consensus", (rounds(d, "grok"), d["status"]); d = go(F, ("claude", "grok")); assert rounds(d, "grok") and d["status"] == "consensus"; print("PASS always gets to speak")
d = go(F, clarify=True); assert of("grok", "ana") and not any("only_in_file" in t for t in of("grok", "ana")) and any("only_in_file" in t for t in of("gpt", "ana"))
d = go("", stance="disagree"); assert rounds(d, "grok") == [1, 2] == rounds(d, "claude") and not any("你的工作：審查" in t for t in of("grok", "talk")) and "不讀專案檔案" not in notes(d); print("PASS no project: as before")
s = e.Session(U, "x", F, [{"ai": a} for a in ("claude", "gpt", "grok")], {}, storage.load_config()); [s.data["messages"].append({"agent": a, "kind": "debate", "round": 1, "stance": "open", "body": "b", "proposal": "p", "claims": [], "reads": []}) for a in ("claude", "gpt")]
storage.save_debate("noread", {**s.data, "stage": "done", "status": "stopped", "final": {"kind": "stopped", "text": "x"}}); calls.clear(); STANCE[0] = "disagree"; e.extend(U, s.data["id"], {}, 2); d = wait(s.data["id"]); assert rounds(d, "grok") == [2] and rounds(d, "claude") == [1, 2], (rounds(d, "claude"), rounds(d, "grok")); print("PASS stopped after round 1, continued")
for ask in (False, True):
    d = go(F); calls.clear(); ASK_READ[0] = ask; e.start_coding(U, d["id"], F, "gpt", 1, 300000); d = wait(d["id"]); r = of("grok", "review")
    assert len(r) == 1 and "x = 1" in r[0] and "SECRET_CODE" not in r[0] and '{"read"' not in r[0] and "不能再看了" not in r[0] and '{"read"' in of("claude", "review")[0], len(r); assert (d["code"]["status"] == "approved") == (not ask), d["code"]["status"]; os.remove(os.path.join(F, "new.py"))
print("PASS code review: diff only")
