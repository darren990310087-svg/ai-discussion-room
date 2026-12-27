"""答案品質：想得夠深、提案和理由不會在中途被刪短、最後整理的人看得到全部。不呼叫真的 AI。"""
import json, os, sys, tempfile, time, types
T = tempfile.mkdtemp(); os.environ["APPDATA"] = T; sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import storage, providers as p, engine as e
assert storage.APP_DIR.startswith(T)

# 1 思考強度：平常 high、小雜事 low；Claude 用環境變數，其他環境變數（路徑、登入）要留著
sent = []; p.find_claude = lambda *a: r"C:\x\claude.exe"; p.find_codex = lambda *a: r"C:\x\codex.exe"
def ex(a, *x, **k):
    sent.append((a, k.get("env")))
    if "-o" in a: open(a[a.index("-o") + 1], "w", encoding="utf-8").write("答案")
    return types.SimpleNamespace(stdout='{"result":"答案"}', stderr="", returncode=0)
real_exec, p._exec = p._exec, ex; cfg = {**storage.DEFAULT_CONFIG, "gpt_auth": "cli"}
for kw, want in (({}, "high"), ({"effort": "low"}, "low")):
    p.call("claude", "s", "q", cfg, **kw); assert sent[-1][1]["CLAUDE_CODE_EFFORT_LEVEL"] == want and sent[-1][1]["PATH"] == os.environ["PATH"]
    p.call("gpt", "s", "q", cfg, **kw); assert f'model_reasoning_effort="{want}"' in sent[-1][0], sent[-1]
import main
main.apply_settings(cfg, {"claude_effort": "max", "gpt_effort": "xhigh", "gemini_effort": "--壞", "grok_effort": "max"}); assert (cfg["claude_effort"], cfg["gpt_effort"], cfg["gemini_effort"]) == ("max", "xhigh", "") and "grok_effort" not in cfg   # 使用者在卡片選的；不認得的不收
p.call("gpt", "s", "q", cfg); assert 'model_reasoning_effort="xhigh"' in sent[-1][0]; p.call("gpt", "s", "q", cfg, effort="low"); assert 'model_reasoning_effort="low"' in sent[-1][0]   # 小雜事不跟著變
p.call("claude", "s", "q", cfg); assert sent[-1][1]["CLAUDE_CODE_EFFORT_LEVEL"] == "max"; main.apply_settings(cfg, {"claude_effort": "", "gpt_effort": ""}); p.call("claude", "s", "q", cfg); assert sent[-1][1]["CLAUDE_CODE_EFFORT_LEVEL"] == "high"
p._exec = real_exec; print("PASS effort")

# 2 舊的預設 220 字換成新的，使用者自己改過的不動
for old, want in ((220, 600), (300, 300)):
    storage.save_config({**storage.load_config(), "reply_words": old}); assert storage.load_config()["reply_words"] == want
print("PASS old default")

# 3 提案裡有程式碼區塊、大括號、反引號，JSON 也要完整讀回來
FULL = "做法：\n```json\n{\"a\": {\"b\": 1}}\n```\n然後\n```python\nd = {1: 2}\n```\n" + "細節" * 300
tail = "\n```json\n" + json.dumps({"stance": "disagree", "proposal": FULL}, ensure_ascii=False) + "\n```"
assert e.split_json("內文" + tail) == ("內文", {"stance": "disagree", "proposal": FULL})
assert e.split_json('範例\n```json\n{"x": 1}\n```\n內文' + tail)[1]["proposal"] == FULL   # 前面另有範例：看最後一個
assert e.split_json("內文" + tail.replace("\\n", "\n"))[1]["proposal"] == FULL and e.split_json("只有文字 ```json {壞的")[1] == {}
print("PASS code inside the proposal")

# 4 整場：同意的人寫「同上」→ 沿用完整原文；歷史不重複送；最後整理的人看得到完整提案和理由
p.configured = lambda *a, **k: True; p.quota_left = lambda *a, **k: 90; calls = []
def fake(ai, system, prompt, cfg, **k):
    calls.append((ai, system, prompt, k)); r = {"in": 1, "out": 1, "cost": 0}
    if "會議書記" in system: return {**r, "text": "【答案】整理好的答案\n需要寫程式：否"}
    if "第一輪" in system: j = {"proposal": f"{ai} 的初稿" + ai * 30}
    elif ai == "claude": j = {"stance": "disagree", "proposal": FULL}
    else: j = {"stance": "agree", "proposal": "同上"}
    return {**r, "text": f"{ai} 的理由\n```json\n{json.dumps(j, ensure_ascii=False)}\n```"}
p.call = fake; U = {"sub": "t", "email": "", "name": "t", "picture": ""}
i = e.start(U, "題目", "", [{"ai": a} for a in ("claude", "gpt", "gemini")], {"clarify": False, "max_rounds": 4, "quota_mode": "tokens"}); end = time.time() + 30
while i in e._running and time.time() < end: time.sleep(.02)
d = storage.load_debate("t", i); says = [m for m in d["messages"] if m["kind"] == "debate"]
assert d["status"] == "consensus" and [m["proposal"] for m in says[-3:]] == [FULL] * 3, (d["status"], [m["proposal"][:40] for m in says])
ask = next(c[2] for c in calls if "會議書記" in c[1]); assert ask.count(FULL) == 1 and all(f"{a} 的理由" in ask for a in ("claude", "gpt", "gemini")) and "350 字" not in ask, ask.count(FULL)
assert calls[-2][0] == "gemini" and calls[-2][2].count(FULL) == 1, calls[-2][2]   # 前兩位提案相同：只送一次
s = e.Session.from_data(U, d, storage.load_config()); assert s.answer_for_ai().count(FULL) == 1 and d["final"]["detail"].count(FULL) == 1
print("PASS nothing gets lost on the way")

# 4b 反駁時把整份縮成一小段：退回一次；只是補正就改成同意，真的要精簡的照收；同意的人寫的短版不會取代完整版
LONG = "第一頁封面，第二頁目錄，細節一二三。" * 80; import gate
def talk(replies):
    calls.clear(); left = list(replies)
    def f(ai, system, prompt, cfg, **k):
        calls.append((ai, system, prompt, k)); r = {"in": 1, "out": 1, "cost": 0}
        if "會議書記" in system: return {**r, "text": "【答案】好\n需要寫程式：否"}
        j = {"proposal": f"{ai} 的初稿"} if "第一輪" in system else {"stance": "disagree", "proposal": LONG} if ai == "claude" else left.pop(0) if left else {"stance": "agree", "proposal": "同上"}
        return {**r, "text": f"{ai} 的理由\n```json\n{json.dumps({**j, 'claims': []}, ensure_ascii=False)}\n```"}
    p.call = f; i = e.start(U, "題目", "", [{"ai": a} for a in ("claude", "gpt", "gemini")], {"clarify": False, "max_rounds": 2, "quota_mode": "tokens"}); end = time.time() + 30
    while i in e._running and time.time() < end: time.sleep(.02)
    d = storage.load_debate("t", i); assert not d["error"], d["error"]; return d, [m for m in d["messages"] if m["kind"] == "debate"][4:]
# 4c 整理好的答案由另一個 AI 對照：寫錯的改掉、漏掉的補回來；對不到原文的不亂改，核對的人出錯也不能弄丟答案；短的答案不用核對
def checked(reply, sample=LONG):
    asked = []
    def f(ai, system, prompt, cfg, **k):
        r = {"in": 1, "out": 1, "cost": 0}
        if "會議書記" in system: return {**r, "text": "【答案】一共 5 頁。\n第二句\n需要寫程式：否"}
        if "負責核對最終答案" in system:
            asked.append((ai, prompt))
            if isinstance(reply, Exception): raise reply
            return {**r, "text": f"```json\n{json.dumps(reply, ensure_ascii=False)}\n```"}
        return {**r, "text": f"理由\n```json\n{json.dumps({'proposal': f'{ai} 的初稿' + sample} if '第一輪' in system else {'stance': 'agree', 'proposal': '同上'}, ensure_ascii=False)}\n```"}
    p.call = f; i = e.start(U, "題目", "", [{"ai": a} for a in ("claude", "gpt")], {"clarify": False, "max_rounds": 2, "quota_mode": "tokens"}); end = time.time() + 30
    while i in e._running and time.time() < end: time.sleep(.02)
    d = storage.load_debate("t", i); assert not d["error"] and "總結失敗" not in str(d["final"].get("note")), (d["error"], d["final"]); return d["final"]["text"], asked
t, asked = checked({"fix": [{"old": "一共 5 頁", "new": "一共 6 頁"}, {"old": "沒有這句話", "new": "亂改"}, "壞的"], "add": ["第三頁要放目錄", "第二句", ""]})
assert t == "一共 6 頁。\n第二句\n\n**補充**\n- 第三頁要放目錄" and len(asked) == 1 and asked[0][0] == "gpt" and "claude 的初稿" in asked[0][1] and "gpt 的初稿" in asked[0][1], (t, asked and asked[0][0])
assert checked(p.ProviderError("壞了"))[0] == checked({"fix": None, "add": "x"})[0] == "一共 5 頁。\n第二句" and checked({"add": ["多的"]}, "短")[1] == []; print("PASS final answer is checked against every first answer")
short = {"stance": "disagree", "proposal": "只改來源的短版"}
d, m = talk([short, {"stance": "agree", "proposal": "同上"}]); back = [c[2] for c in calls if "提案變短太多" in c[2]]
assert d["status"] == "consensus" and len(back) == 1 and "只改來源的短版" in back[0] and [x["proposal"] for x in m] == [LONG] * 2, (d["status"], len(back))
d, m = talk([short, short]); assert m[0]["stance"] == "disagree" and m[0]["proposal"] == "只改來源的短版" and sum("提案變短太多" in c[2] for c in calls) == 1   # 只退一次，不會一直退
d, m = talk([{"stance": "agree", "proposal": "同上，但第二頁的來源要補上官方網站的網址才行"}]); assert m[0]["proposal"] == LONG and "補充：同上，但第二頁" in m[0]["body"] and d["status"] == "consensus" and not any("提案變短太多" in c[2] for c in calls)
assert not gate.shrunk(short, "短的上一份") and not gate.shrunk({"stance": "disagree", "proposal": LONG[:-300]}, LONG) and gate.shrunk({"stance": "disagree", "proposal": "同上，但是把第二頁改成只放三個重點就好了喔"}, LONG); print("PASS details do not shrink away")

# 4c 畫面的共識度：看幾個 AI 接受目前這一版，不看文字長短
import shutil, subprocess
JS = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "ui", "app.js"), encoding="utf-8").read(); fn = JS[JS.index("function consensusScore"):JS.index("const STEPS")]
def score(*says, left=(), status="running"):
    d = {"status": status, "running": True, "left": {a: "x" for a in left}, "participants": [{"ai": a} for a in "abc"], "messages": [{"kind": "debate", "agent": a, "stance": s, "proposal": "x" * n} for a, s, n in says]}
    return json.loads(subprocess.run(["node", "-e", "const isOut = (d, a) => a in d.left;" + fn + f"console.log(JSON.stringify(consensusScore({json.dumps(d)})))"], capture_output=True, text=True, encoding="utf-8").stdout)
if shutil.which("node"):
    O = [(a, "open", 9) for a in "abc"]; assert score()[0] == 0 and score(*O) == [0, "共識度：各自提出答案中"] and score(*O, ("a", "disagree", 900))[0] == 33
    assert score(*O, ("a", "disagree", 900), ("b", "agree", 10)) == [67, "共識度：2／3 個 AI 接受目前這一版"] and score(*O, ("a", "disagree", 9), ("b", "agree", 9), ("c", "agree", 9))[0] == 95 and score(*O, status="consensus")[0] == 100
    assert score(*O, ("a", "disagree", 9), ("b", "agree", 9), ("c", "agree", 9), ("a", "disagree", 9))[0] == 33 and score(*O, ("a", "disagree", 9), ("b", "agree", 9), left="c")[0] == 95
print("PASS score counts people")

# 4d 輪數打超過上限，畫面要馬上改回上限（電腦端只會跑到上限，畫面寫 100 會讓人誤會）
HTML = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app", "ui", "index.html"), encoding="utf-8").read(); assert f'id="optRounds" min="1" max="{storage.HARD_MAX_ROUNDS}"' in HTML and f"上限 {storage.HARD_MAX_ROUNDS} 輪" in HTML and f"上限 ${{coding ? {storage.HARD_MAX_REVIEW} : {storage.HARD_MAX_ROUNDS}}}" in JS
if shutil.which("node"):
    cap = JS[JS.index('for (const ev of ["input", "change"])'):]; cap = cap[:cap.index("}, true);") + 9]
    js = "const S={config:{max_rounds:4}},H={},document={addEventListener:(k,f)=>H[k]=f};" + cap + "const go=(id,v)=>{const x={id,value:v,min:'1',max:'8',defaultValue:''};H.input({target:x});H.change({target:x});return +x.value};console.log(JSON.stringify([...['100','9','8','3','0','-5','2.6',''].map(v=>go('optRounds',v)),go('extRounds','50'),go('other','100')]))"
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8"); assert r.stdout.strip() == "[8,8,8,3,4,4,3,4,8,100]", (r.stdout, r.stderr)
print("PASS rounds capped on screen")

# 5 小雜事才想得少
assert not any("effort" in k for *_, k in calls); s.call("claude", "s", "q", effort="low"); assert calls[-1][3]["effort"] == "low"; print("PASS chores")
print("ALL OK")
