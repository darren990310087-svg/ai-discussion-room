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
last = [c for c in calls if "資料閘道" in c[1]][-1]; assert last[0] == "gemini" and last[2].count(FULL) == 1, last[2]   # 前兩位提案相同：只送一次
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
    js = "const S={config:{max_rounds:4}},H={},document={addEventListener:(k,f)=>H[k]=f};" + cap + "const go=(id,v)=>{const x={id,value:v,min:'1',max:'8',defaultValue:''};H.input({target:x});H.change({target:x});return +x.value};console.log(JSON.stringify([...['100','9','8','3','0','-5','2.6',''].map(v=>go('optRounds',v)),go('extRounds','50'),go('other','100'),...['0','','-1'].map(v=>{const x={id:'docRounds',value:v,min:'0',max:'4',defaultValue:'1'};H.input({target:x});H.change({target:x});return +x.value})]))"
    r = subprocess.run(["node", "-e", js], capture_output=True, text=True, encoding="utf-8"); assert r.stdout.strip() == "[8,8,8,3,4,4,3,4,8,100,0,1,1]", (r.stdout, r.stderr)
print("PASS rounds capped on screen")

# 4e 弱的會照抄強的，兩個人一起錯；只重算一次又會把對的改錯（都真的測過）：不一樣的再獨立判斷一次，兩次以上一樣才算數
def solved(redo, two=(), same=(), stance="disagree", last="第1題＝5\n第2題＝無法確認", text="【答案】5 6 7 8 9", want=None):
    seen, left = [], [redo, two]
    def f(ai, system, prompt, cfg, **k):
        r = {"in": 1, "out": 1, "cost": 0}; out = lambda j: {**r, "text": f"理由\n```json\n{json.dumps(j, ensure_ascii=False)}\n```"}
        if "會議書記" in system: seen.append(("final", ai, prompt)); return {**r, "text": f"{text}\n需要寫程式：否"}
        if "判斷清楚" in system:
            seen.append(("redo", ai, prompt)); x = left.pop(0)
            if isinstance(x, Exception): raise x
            return out({"redo": x})
        if "意思一不一樣" in system: seen.append(("same", ai, prompt)); return out({"same": list(same)})
        if "資料閘道" not in system: return out({})
        assert "盡力之後還是缺資料" in system
        return out({"proposal": f"{ai} 的初稿", "stance": "agree", "claims": [{"text": "甲", "source": "推理", "quote": ""}]} if "第一輪" in system else {"stance": stance if ai == "claude" else "agree", "proposal": last if ai == "claude" else "同上", "claims": []})
    p.call = f; storage.edit_config(lambda c: c.update(claude_model="haiku")); i = e.start(U, "10 題推理", "", [{"ai": a} for a in ("claude", "gpt")], {"clarify": False, "max_rounds": 2, "quota_mode": "tokens"}); end = time.time() + 30
    while i in e._running and time.time() < end: time.sleep(.02)
    d = storage.load_debate("t", i); assert not d["error"] and d["final"]["text"] == (want or text[4:]), (d["error"], d["final"]); return seen, "".join(m["body"] for m in d["messages"] if m["body"].startswith("🧮"))
row = lambda n, now, a: {"item": f"第{n}題", "now": now, "answer": a, "how": f"算{n}"}
R = [row(1, "5", "5 顆"), row(2, "無法確認", "9"), row(3, "7", "70"), row(4, "8", "80"), row(5, "無解", "1"), "壞的", row(6, "3", "")]
seen, note = solved(R, [{"n": 1, "answer": "9"}, {"n": "2", "answer": "7", "how": "重來"}, {"n": 3, "answer": "第4題 ＝ 88"}, {"n": 4, "answer": 2}, {"n": 9, "answer": "x"}])
assert [x[:2] for x in seen] == [("redo", "gpt"), ("redo", "gpt"), ("final", "claude")] and "claude 的初稿" in seen[0][2] and not any(x in seen[1][2] for x in ("的初稿", "第1題", "70", "算2")), seen
for x in ("確認｜第1題：5（", "改正｜第2題：9（", "確認｜第3題：7（重來", "未確認｜第4題：8（另外算出 80、88", "未確認｜第5題：1、2（", "5 項"): assert x in note and (x == "5 項" or seen[2][2].count(x) == 2), (x, note)
assert "第6題" not in note
A, B, C = ("用甲方案：便宜、快，而且一個人就可以做完", "用乙方案：比較穩定，之後也容易擴充和維護，不會壞", "選乙：之後好擴充、好維護，也比較穩定不會壞")
seen, note = solved([row(1, A, B)], [{"n": 1, "answer": C}], [{"n": 1, "same": "乙丙"}, {"n": 7, "same": "甲丙"}]); assert [x[0] for x in seen] == ["redo", "redo", "same", "final"] and f"改正｜第1題：{B}" in note, note   # 寫成句子的請 AI 比意思
assert f"未確認｜第1題：{A}" in solved([row(1, A, B)], [{"n": 1, "answer": C}], [{"n": 1, "same": "都不一樣"}])[1] and "未確認｜第1題：5" in solved([row(1, "5", "6")], "壞")[1]
assert [x[0] for x in solved([])[0]] == [x[0] for x in solved(p.ProviderError("壞了"))[0]] == ["redo", "final"] and [x[0] for x in solved(R, stance="agree", last="第1題＝5")[0]] == ["final"]
assert solved([row(1, "5", "6")], p.ProviderError("壞了"))[1] == ""   # 第二次沒算成：不能用只算一次的蓋掉
solved([row(1, "5", "6")], [{"n": 1, "answer": "6"}], text="【答案】第1題 5", want="第1題 5\n\n**更正（以這裡為準）**\n- 第1題：6")   # 整理的人寫回舊答案：App 自己補更正
assert e.same_answer("30", "30 小時。") and not e.same_answer("5", "15") and not e.same_answer("", "") and not e.same_answer("CFHJ", "CF") and e.same_answer("**ＣＦ**", "cf") and not e.same_answer("3 天 2 夜", "3 天")
iq = lambda a, **c: p.ai_iq(a, {**storage.DEFAULT_CONFIG, "gemini_auth": "cli", **c}); assert iq("gemini", gemini_cli_model="gemini-4-hydrogen-low") > iq("claude", claude_model="haiku", claude_effort="low") and iq("claude", claude_model="opus", claude_effort="low") > iq("gemini", gemini_cli_model="gemini-helium-low") and iq("claude", claude_model="haiku", claude_effort="max") > iq("claude", claude_model="haiku"); p.call = fake; print("PASS disputed items are judged again")

# 理由在支持另一個答案：不能算確認，要再獨立算一次；兩次都矛盾就不能算數
def torn(redo, again, bad):
    s, left = e.Session.__new__(e.Session), [again]; s.data, s.stop_flag, s.cheap_ai = {"id": "x"}, __import__("threading").Event(), lambda: ("claude", "haiku"); s.set_phase = s.label = lambda *a: ""
    def judge(ai, prompt, key, **k):
        if key == "clash": return [{"n": str(n)} for n, x in enumerate(prompt.split("理由：")[1:], 1) if bad in x]
        return left.pop(0) if key == "redo" else []
    s.judge = judge; s.twice("claude", "資料", redo); return [(x["mark"], x["answer"]) for x in redo]
one = lambda a, how, now="Katana": {"item": "首選", "now": now, "answer": a, "how": how}
WHY, GOOD = "LOQ 螢幕比較好而且只貴一千，所以選 LOQ", "Katana 比較便宜而且效能一樣，所以選它"
assert torn([one("Katana", GOOD)], [], "選 LOQ") == [("確認", "Katana")]
assert torn([one("Katana", WHY)], [{"n": "1", "answer": "LOQ", "how": GOOD}], "選 LOQ") == [("未確認", "Katana")] and torn([one("Katana", WHY)], [{"n": "1", "answer": "Katana", "how": GOOD}], "選 LOQ") == [("確認", "Katana")]
assert torn([one("Katana", WHY)], [{"n": "1", "answer": "Katana", "how": WHY}], "選 LOQ") == [("未確認", "Katana")] and torn([one("Katana", WHY, "無法確認")], [], "選 LOQ") == [("未確認", "無法確認")]
print("PASS reason must back the answer")

# 4f 大家都同意也可能一起錯：看不到答案的人抽查，兩次一樣才改；事實沒有 App 核對過的來源不能改；靠什麼成立由 App 數
import threading, websearch
U1, U2, U3 = "https://www.a.com/p", "https://b.org/q", "https://a.com/z"; PAGE = {U1: "玉山高度是 3952 公尺喔", U2: "根據測量，玉山高 3952 公尺", U3: "另一頁寫玉山 3952 公尺高", "https://c.tw": "新版說明：總長度是 88 公里整"}
websearch.open_pages = lambda us: {u: (PAGE[u], "") for u in us if u in PAGE}
def blind(items, first=(), again=(), text="【答案】整理好的"):
    seen, left = [], [first, again]
    def f(ai, system, prompt, cfg, **k):
        r = {"in": 1, "out": 1, "cost": 0}; out = lambda j: {**r, "text": f"理由\n```json\n{json.dumps(j, ensure_ascii=False)}\n```"}
        if "會議書記" in system: seen.append(("final", ai, prompt)); return {**r, "text": f"{text}\n需要寫程式：否"}
        if "列出答案裡的關鍵項目" in system: seen.append(("list", ai, prompt)); return out({"items": items})
        if "判斷清楚" in system:
            seen.append(("blind", ai, prompt)); x = left.pop(0)
            if isinstance(x, Exception): raise x
            return out({"redo": x})
        if "資料閘道" not in system: return out({})
        c = lambda u, q: {"text": "玉山高 3952 公尺", "source": u, "quote": q}
        return out({"proposal": "祕密共識答案", "stance": "agree", "claims": [c(U1, "玉山高度是 3952 公尺"), c(U2, "玉山高 3952 公尺"), c(U3, "玉山 3952 公尺高"), c("常識", "")]})
    p.call = f; i = e.start(U, "題目", "", [{"ai": a} for a in ("claude", "gpt")], {"clarify": False, "max_rounds": 2, "quota_mode": "tokens", "web": True}); end = time.time() + 30
    while i in e._running and time.time() < end: time.sleep(.02)
    d = storage.load_debate("t", i); assert d["status"] == "consensus" and not d["error"] and "總結失敗" not in str(d["final"].get("note")), (d["status"], d["error"], d["final"])
    return d["final"], seen, "".join(m["body"] for m in d["messages"] if m["body"].startswith("🔍"))
it = lambda item, now, kind="事實", by=(), check=True: {"item": item, "now": now, "kind": kind, "by": list(by), "check": check}
got = lambda n, a, **k: {"n": n, "answer": a, "how": "算過", **k}
f, seen, note = blind([it("玉山多高", "3952 公尺", by=[1, 2, 3, 99], check=False), it("玉山幾公尺", "3952", by=[1, 3], check=False), it("別的數字", "777", by=[1], check=False), it("雞兔各幾隻", "5", "推理"), it("多長", "77 公里"), it("多重", "60 公斤"), it("第四項", "4", "推理")],
    [got(1, "9"), got(2, "88 公里", source="https://c.tw", quote="總長度是 88 公里整"), got(3, "70 公斤", source="https://沒有.tw", quote="總重量是 70 公斤")], [got(1, "9"), got(2, "88 公里"), got(3, "70 公斤")])
assert [(x["from"], x["now"], x.get("redo")) for x in f["basis"]] == [(["a.com", "b.org"], "3952 公尺", None), (["a.com"], "3952", None), ([], "777", None), ([], "9", "改正"), (["c.tw"], "88 公里", "改正"), ([], "60 公斤", "未確認"), ([], "4", None)], f["basis"]   # 同一個網站只算一個；數字對不上的依據不算；最多抽 3 項
assert [x[0] for x in seen] == ["list", "blind", "blind", "final"] and [x[1] for x in seen][1:3] == ["gpt", "gpt"] and not any(x in s[2] for s in seen[1:3] for x in ("祕密共識", "77 公里", "初稿")), [x[:2] for x in seen]
assert "**更正（以這裡為準）**\n- 雞兔各幾隻：9\n- 多長：88 公里" in f["text"] and "多重：7" not in f["text"] and "未確認｜多重：60 公斤" in note and "未確認｜多重：60 公斤" in seen[-1][2] and "第四項" not in note, (f["text"], note)
f, seen, note = blind([it("甲", "5", "推理"), it("乙", "台北")], [got(1, "5 隻"), got(2, "無法確認")]); assert [x.get("redo") for x in f["basis"]] == ["確認", None] and f["text"] == "整理好的" and "確認｜甲：5" in note and len(seen) == 3   # 一樣就不用再算；查不到不代表原本的錯
f, seen, note = blind([it("甲", "5", "推理")], [got(1, "6")], [got(1, "7")]); assert f["basis"][0]["redo"] == "未確認" and f["basis"][0]["now"] == "5" and "更正" not in f["text"]   # 兩次不一樣不能改
f, seen, note = blind([it("甲", "5", "推理")], p.ProviderError("壞了")); assert "redo" not in f["basis"][0] and f["text"] == "整理好的" and not note
assert blind("壞的")[0]["basis"] == blind([])[0]["basis"] == blind([{"item": "", "now": None}, 3])[0]["basis"] == []
# 多寫的字會改變意思的不算一樣；單位、說明照樣算一樣
for a, b in (("5", "-5"), ("5", "−5"), ("3 天內", "超過 3 天內"), ("5%", "減少 5%"), ("是 5", "不是 5"), ("10", "10 以上"), ("3 天", "3 天前")): assert not e.same_answer(a, b) and not e.same_answer(b, a), (a, b)
for a, b in (("-5", "-5 度"), ("30", "大約 30 小時"), ("5 座", "共 5 座"), ("5%", "增加 5%")): assert e.same_answer(a, b) and e.same_answer(b, a), (a, b)
# 依據要真的有這個答案：只有年份一樣、只有一位數也要比、沒有數字的看用詞
c = lambda text, quote: {"text": text, "quote": quote, "source": U1}
for now, x, want in (("2024 年 2,340 萬人", c("2024 年人口", "人口是 2,100 萬人"), False), ("2024 年 2,340 萬人", c("2024 年人口", "人口是 2340 萬人"), True), ("2024 年 2,340 萬人", c("2020 年人口", "人口是 2340 萬人"), False), ("99 公里", c("長 99 公里", "總長 88 公里"), False),
                     ("9 座", c("", "一共 5 座"), False), ("2024 年", c("", "2024 年成立"), True), ("坎培拉", c("", "雪梨是最大的城市"), False), ("坎培拉", c("首都是坎培拉", "Canberra is the capital"), True), ("是", c("", "這是真的"), False)): assert gate.backs(x, now) is want, (now, x)
# 改正事實：附的原文是真的，但沒有寫到新的答案 → 不能改
for now, new in (("77 公里", "99 公里"), ("雪梨", "坎培拉")):
    f, seen, note = blind([it("甲", now)], [got(1, new, source="https://c.tw", quote="總長度是 88 公里整")], [got(1, new)]); assert (f["basis"][0]["now"], f["basis"][0]["from"], f["basis"][0]["redo"]) == (now, [], "未確認") and "更正" not in f["text"], f
f, seen, note = blind([it("甲", "5", "推理")], [got(1, "-5")], [got(1, "-5")]); assert f["basis"][0]["redo"] == "改正" and f["basis"][0]["now"] == "-5"   # 正負號算錯要抓到
f, seen, note = blind([it("甲", "5", "推理")], [got(1, "9")], [got(1, "9")], text="【答案】1995 年的題目，共 5 隻"); assert "- 甲：9" in f["text"], f["text"]   # 1995 裡的 9 不算寫對了
assert gate.origins([{"source": U1, "quote": "同一句轉載的話"}, {"source": U2, "quote": "同一句 轉載的話"}, {"source": "a.py:3", "quote": "x"}, {"source": "a.py:9", "quote": "y"}, {"source": "使用者", "quote": "z"}]) == ["a.com", "a.py", "你提供的內容"]
# 4g 重新判斷和抽查同時做：真的同時在跑；補查的資料兩邊都看得到；查到同一項以重新判斷的為準；對不出來時抽查的不能用
def both(pair, last="甲＝5，乙＝無法確認"):
    s = e.Session.__new__(e.Session); s.data, s.stop_flag, s.cfg = {"messages": []}, threading.Event(), storage.load_config(); meet, order, notes, asked = threading.Barrier(2), [], [], {}
    s.ais = lambda: ["claude", "gpt"]; s.label = s.name = lambda a: a; s.set_phase = lambda *a: None; s.cheap_ai = lambda: ("claude", "haiku"); s.context = lambda **k: "資料"; s.add = lambda **k: notes.append(k["body"])
    s.fill_gaps = lambda m: order.append("fill"); s.gate = lambda *a: ([], "")
    def judge(ai, prompt, key, **k):
        if key == "clash": return []
        if key == "pair":
            order.append("pair")
            if isinstance(pair, Exception): raise pair
            return pair
        if key == "items":
            asked["list"] = prompt; return [{"item": "甲多少", "now": "5", "kind": "推理", "by": "", "check": "True"}, {"item": "丙多少", "now": "1", "kind": "推理", "by": "", "check": "True"}]
        if "請回答這幾項" in prompt or "目前的答案" in prompt: order.append("ask"); meet.wait(5)   # 沒有同時跑，這裡會等到逾時
        if "甲多少" in prompt and "丙多少" in prompt: return [{"n": "1", "answer": "8", "how": ""}, {"n": "2", "answer": "2", "how": ""}]
        return [{"item": "甲是多少", "now": "5", "answer": "6", "how": "", "n": "1"}]
    s.judge = judge; msgs = [{"stance": "open", "proposal": "初稿甲"}, {"stance": "agree", "proposal": last}]; redo, basis = s.double_check(msgs); return redo, basis, order, notes, asked["list"]
redo, basis, order, notes, ask = both([{"n": "1", "m": "1"}, {"n": "9", "m": "1"}, {"n": "x"}])
assert order == ["fill", "ask", "ask", "pair"] and "初稿甲" in ask and "另外有人在重新判斷" in ask, order
assert [(x["item"], x["mark"], x["answer"]) for x in redo] == [("甲是多少", "改正", "6"), ("丙多少", "改正", "2")] and [(x["now"], x.get("redo")) for x in basis] == [("6", None), ("2", "改正")] and all(set(x) <= {"item", "now", "fact", "from", "redo"} for x in basis), (redo, basis)
assert len(notes) == 2 and not any("：8" in x for x in notes)   # 同一項不能同時說是 6 又是 8
redo, basis, order, notes, ask = both(p.ProviderError("壞了")); assert [x["answer"] for x in redo] == ["6"] and basis == [] and len(notes) == 1
print("PASS checks run side by side")
# 用系統管理員身分執行時，Edge 會換身分重開、拿不到結果：App 自己的網頁叫它不要換，外面的網頁不可以
for n, want in (("office", 1), ("syntaxcheck", 1), ("sitecheck", 1), ("websearch", 0)): src = open(os.path.join(os.path.dirname(e.__file__), n + ".py"), encoding="utf-8").read(); assert src.count('"--headless=new"') == 1 and src.count('"--do-not-de-elevate"') == want, n
keep = p.cli_state; p.cli_state = lambda *a, **k: {}; assert isinstance(main.public_config(storage.load_config(), wait=False)["admin"], bool); p.cli_state = keep
if shutil.which("node"):
    fn = JS[JS.index("const basisList"):JS.index("const claimList")]; row = lambda **k: {"item": "<b>", "now": "5", "fact": True, "from": [], **k}
    h = subprocess.run(["node", "-e", "const esc = (s) => String(s).replace(/</g, '&lt;');" + fn + f"console.log(basisList({json.dumps([row(**{'from': ['a', 'b']}), row(**{'from': ['a']}), row(), row(fact=False, redo='確認'), row(**{'from': ['a', 'b']}, redo='未確認')])}))"], capture_output=True, text=True, encoding="utf-8").stdout
    assert [h.count(x) for x in ("兩個以上來源", "只有一個來源", "只有 AI 這樣說", "AI 推算的", "還不能確定</b>", "重新做的結果一樣", "<b>\u3000")] == [1, 1, 1, 1, 1, 1, 0], h
print("PASS everyone agreeing is not proof")

# 5 小雜事才想得少
assert not any("effort" in k for _, x, _, k in calls if "關鍵項目" not in x); p.call = fake; s.call("claude", "s", "q", effort="low"); assert calls[-1][3]["effort"] == "low"; print("PASS chores")
print("ALL OK")
