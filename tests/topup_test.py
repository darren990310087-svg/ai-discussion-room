# AI 工作途中替 AI 加額度：退出的會回來、一定說到話才結束；沒退出的不會到上限停下
import sys, os, time, json, tempfile
sys.path.insert(0, r"C:\ciaude\AI討論\app")
import engine as e, providers as p, storage
p.configured = lambda *a: True; U = {"sub": "topup", "email": "", "name": "T", "picture": ""}
LEFT, calls, hook, got = {}, [], {}, []
p.quota_left = lambda ai, *a, **k: LEFT.get(ai)
def fake(ai, system, prompt, cfg, **k):
    kind = "sum" if "會議書記" in system else "code" if "實際修改專案程式碼" in system else "review" if "程式碼審查" in system else "talk"
    calls.append((kind, ai)); n = sum(c[0] == kind for c in calls)
    if ai in LEFT: LEFT[ai] -= COST.get(ai, 0)
    if (kind, n) in hook:
        try: e.add_quota(U, next(iter(e._running)), *hook[kind, n])
        except ValueError as x: got.append(str(x))
    return {"text": {"sum": "【答案】結論", "code": f"<<<FILE a.py>>>\nx = {n}\n<<<END>>>\n好", "review": '```json\n{"approve": %s, "issues": ["改"]}\n```' % ("true" if n > 2 else "false"),
                     "talk": '論點\n```json\n{"stance":"%s","proposal":"%s","claims":[]}\n```' % (STANCE[0], "同一個答案" if STANCE[0] == "agree" else os.urandom(20).hex())}[kind], "in": 100, "out": 100, "cost": 0}
p.call = fake; STANCE, COST = ["agree"], {}
def wait(i):
    end = time.time() + 30
    while i in e._running or i in e._settling: assert time.time() < end; time.sleep(.01)
    d = storage.load_debate("topup", i); assert not d["error"], d["error"]; return d
def go(left, cost, h, rounds=4, mode="percent", cap=10, stance="agree", drop=True, ais=("claude", "gpt", "gemini")):
    LEFT.clear(); LEFT.update(left); COST.clear(); COST.update(cost); hook.clear(); hook.update(h); calls.clear(); got.clear(); STANCE[0] = stance
    return wait(e.start(U, "題目", "", [{"ai": a, "cap_pct": cap, "cap_tok": 100000 if mode == "percent" else cap} for a in ais], {"clarify": False, "max_rounds": rounds, "quota_mode": mode, "drop_on_limit": drop, "ask": False}))
says = lambda d, ai: [m["round"] for m in d["messages"] if m["kind"] == "debate" and m["agent"] == ai]
notes = lambda d: " ".join(m["body"] for m in d["messages"] if m["kind"] == "note")
FULL = {"claude": 90, "gpt": 90, "gemini": 90}

d = go(FULL, {"gemini": 11}, {}, stance="disagree"); assert says(d, "gemini") == [1] and "gemini" in d["left"]   # 不加：用到 10% 上限就退出
d = go(FULL, {"gemini": 11}, {("talk", 4): ("gemini", 50, 0)}, stance="disagree"); assert says(d, "gemini") == [1, 2, 3, 4] and not d["left"] and "加額度：+50%" in notes(d) and not got, (says(d, "gemini"), got, notes(d))
d = go(FULL, {"gemini": 11}, {("talk", 4): ("gemini", 50, 0)}); assert says(d, "gemini")[1:] and d["status"] == "consensus", says(d, "gemini")   # 其他人都同意了，也要等它說到話
d = go(FULL, {"gemini": 11}, {("talk", 7): ("gemini", 50, 0)}, 3, stance="disagree"); assert says(d, "gemini") == [1, 4] and d["max_rounds"] == 4, (says(d, "gemini"), d["max_rounds"]); print("PASS comes back and always gets to speak")   # 最後一輪才加：多給一輪

d = go({**FULL, "gemini": 13}, {"gemini": 11}, {("talk", 4): ("gemini", 50, 0)}, stance="disagree"); assert says(d, "gemini") == [1] and "只剩 2%" in got[0]; print("PASS account nearly empty: refused, with the reason")
d = go(FULL, {"claude": 4}, {("talk", 2): ("claude", 40, 0)}, 5, stance="disagree", drop=False); assert d["status"] == "limit" and says(d, "claude") == [1, 2, 3, 4, 5] and not d.get("limit_reason"), d.get("limit_reason")   # 還沒退出就先加：不會停
d = go({}, {}, {("talk", 2): ("gpt", 0, 50000)}, 3, "tokens", 2000, "disagree", ais=("claude", "gpt")); assert d["quota"]["caps"]["gpt"]["tok"] == 52000 and d["quota"]["caps"]["claude"]["tok"] == 2000
d = go({"claude": 90, "gpt": 90}, {"gpt": 11}, {("talk", 4): ("gemini", 5, 0)}); assert got and "查不到" in got[0] or says(d, "gemini"), got
for a in (("nobody", 5, 0), ("gpt", 0, 0), ("gpt", "x", None)):
    go(FULL, {}, {("talk", 2): a}); assert "大於 0" in got[0], got
try: e.add_quota(U, d["id"], "gpt", 5, 0); assert 0
except ValueError as x: assert "繼續討論" in str(x)
print("PASS bad input and finished talks refused")

# 降低額度：照新的上限停下；最低只到已經用掉的量；自動續加不能把它加回去
d = go(FULL, {"gemini": 4}, {("talk", 4): ("gemini", -3, 0)}, stance="disagree"); assert says(d, "gemini") == [1, 2] and d["quota"]["caps"]["gemini"]["pct"] == 7 and "上限 10% → 7%" in notes(d) and not got, (says(d, "gemini"), notes(d), got)
d = go(FULL, {"gemini": 4}, {("talk", 4): ("gemini", -99, 0), ("talk", 5): ("gemini", -1, 0)}, stance="disagree"); assert says(d, "gemini") == [1] and d["quota"]["caps"]["gemini"]["pct"] == 4 and got, (says(d, "gemini"), got)
d = go({}, {}, {("talk", 2): ("gpt", 0, -90000)}, 3, "tokens", 100000, "disagree", ais=("claude", "gpt")); assert d["quota"]["caps"]["gpt"]["tok"] == 10000 and d["quota"]["caps"]["claude"]["tok"] == 100000, d["quota"]["caps"]
d = go(FULL, {"gemini": 11}, {("talk", 5): ("gemini", -1, 0)}, stance="disagree"); assert "已經退出" in got[0]
real = e.make_auto; e.make_auto = lambda a: {"on": True, "pct": 5, "tok": 30000, "max": 5, "count": 0}
d = go(FULL, {"gemini": 4}, {("talk", 4): ("gemini", -6, 0)}, stance="disagree"); e.make_auto = real; assert says(d, "gemini") == [1] and "自動續加也關掉了" in notes(d) and "⚡" not in notes(d), (says(d, "gemini"), notes(d)); print("PASS lowering a quota")

# 等使用者回答時也能加，回答完照新的上限跑
i = go(FULL, {}, {})["id"]; d = storage.load_debate("topup", i); d.update(stage="awaiting_user", status="waiting", paused=True, final=None, questions=[{"q": "哪一種？", "options": []}], answers=[]); storage.save_debate("topup", d)
e.add_quota(U, i, "gemini", 5, 0); d = storage.load_debate("topup", i); assert d["quota"]["caps"]["gemini"]["pct"] == 15 and d["stage"] == "awaiting_user" and d["paused"] and "加額度：+5%" in notes(d)
e.answer(U, i, [], True); e.pause(i, False); d = wait(i); assert d["quota"]["caps"]["gemini"]["pct"] == 15 and d["status"] == "consensus", d["status"]; print("PASS add while waiting for answers")

P = tempfile.mkdtemp(); open(os.path.join(P, "a.py"), "w").write("x = 0\n"); i = go(FULL, {}, {})["id"]
def code(h): calls.clear(); got.clear(); hook.clear(); hook.update(h); e.start_coding(U, i, P, "gpt", 4, 100000, {a: {"pct": 10} for a in FULL}, {"pct": 12}); return wait(i)
COST.update(gemini=11); d = code({("code", 2): ("gemini", 60, 0)}); r = [a for k, a in calls if k == "review"]
assert r.count("gemini") == 2 and d["code"]["total"]["pct"] == 72 and d["code"]["status"] == "approved" and "下一次審查會一起看" in notes(d), (r, d["code"]["total"], d["code"]["status"], got); print("PASS coding: back for the next review, total raised too")

# 畫面：正在替一個 AI 加額度時，只鎖它的按鈕；另一個可以按，送出時排隊
import subprocess
ui = open(r"C:\ciaude\AI討論\app\ui\app.js", encoding="utf-8").read(); part = next(x for x in ui.splitlines() if x.startswith("const capDiff = ")) + "\nconst adding = new Set()" + ui.split("const adding = new Set()")[1].split("\n};\n")[0] + "\n};\n"
assert 'adding.has(`${d.id} ${p.ai}`) ? " disabled>' in ui and "S.adding" not in ui
js = r'''"use strict"; const box = {}, $ = () => box, AIS = {}, isOut = () => false, tokUsed = () => 0, fmt = String, shortTopic = String, toast = () => {}, tick = () => {}, prompt = () => fill, sent = [], open = [];
const S = { data: { id: "d", topic: "t", stage: "debate", quota: { mode: "percent", caps: { a: { pct: 10 }, b: { pct: 10 } }, start: { a: 1, b: 1 } } } };
let last, fill; const api = (u, x) => { sent.push(x.ai); last = x; return new Promise((ok, no) => open.push([ok, no])); }, wait = () => new Promise((r) => setTimeout(r, 5)), is = (x, y) => { if (JSON.stringify(x) !== JSON.stringify(y)) throw Error(JSON.stringify([x, y])); };
''' + part + r'''const click = (ai, v = 15) => { fill = v; const b = { dataset: { addq: ai } }; box.onclick({ target: { closest: () => b } }); return b; };
(async () => { click("a"); click("a"); const b = click("b"); await wait(); is(sent, ["a"]); is([...adding], ["d a", "d b"]); is(b.disabled, true);
  open[0][1](Error("查不到")); await wait(); is(sent, ["a", "b"]); is([...adding], ["d b"]); open[1][0](); await wait(); is([...adding], []); click("a"); await wait(); is(sent.length, 3); is(last.pct, 5); open[2][0](); await wait(); click("b", 4); await wait(); is(last.pct, -6);
  is([capDiff("15", 10, 3), capDiff("20", 10, 12), capDiff("11", 10, 12), capDiff("7.5", 10, 3), capDiff("0", 10, 3), capDiff("10", 10, 3), capDiff("", 10, 3), capDiff("x", 10, 3), capDiff("-5", 10, 3)], [5, 8, 0, -2.5, -10, 0, 0, 0, 0]); console.log("ok"); })().catch((e) => { console.error(e); process.exit(1); });'''
r = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, encoding="utf-8", timeout=30); assert r.stdout.strip() == "ok", r.stderr; print("PASS adding quota locks only that AI")

# 畫面：修改現有的網站只動到 js 時，也要有「打開網站」
line = next(x for x in ui.splitlines() if x.startswith("const hasSite = ")); assert "${hasSite(c) ? `<button" in ui
js = line + r"""
const f = (path, status = "修改") => ({ path, status }); console.log(JSON.stringify([{ changed: [f("a.js")], site_missed: [] }, { changed: [f("index.html", "新增")] }, { changed: [f("a.js")], site_missed: "" }, { changed: [f("a.js")] }, { changed: [f("a.html", "刪除")] }, { changed: [f("a.html")], site_missed: [], self_dev: true }].map(hasSite)));"""
r = subprocess.run(["node", "-"], input=js, capture_output=True, text=True, encoding="utf-8", timeout=30); assert json.loads(r.stdout) == [True, True, False, False, False, False], r; print("PASS open-site button")
