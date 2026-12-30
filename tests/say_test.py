# AI 工作途中使用者補充：下一個 AI 看得到、沒看過的人要再說一次、寫程式和做文件會照著改
import guard.sitecustomize  # noqa  單獨執行時也不碰真正的紀錄
import sys, os, time, json, tempfile, zipfile
sys.path.insert(0, r"C:\claude\AI討論\app")
import engine as e, providers as p, storage, office
T = tempfile.mkdtemp(); e.documents_dir = lambda: T
def png(svg, path, bg=""):
    with open(path, "wb") as f: f.write(b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + (1200).to_bytes(4, "big") + (900).to_bytes(4, "big"))
office.png = png; p.configured = lambda *a: True; p.quota_left = lambda *a, **k: None
U = {"sub": "saytest", "email": "", "name": "T", "picture": ""}; calls, hook, wrote, SUM = [], {}, [], []; NOTE = "預算只有五萬元"
J = lambda t, o: t + "\n```json\n" + json.dumps(o, ensure_ascii=False) + "\n```"
DECK = {"title": "標題", "subtitle": "", "pages": [{"title": "甲", "points": ["重點"], "text": "講稿", "image": ""}]}
def fake(ai, system, prompt, cfg, **k):
    if "整理成一般人看得懂" in system: assert ai == "claude" and not k.get("model_override"); wrote.append(ai)   # 最終答案用使用者選的模型，不是 haiku
    kind = next((v for w, v in (("你負責文案", "copy"), ("你負責排版", "layout"), ("你負責圖片", "image"), ("現在是審稿", "check"), ("會議書記", "sum"), ("關鍵項目", "list"), ("釐清需求", "ask"), ("實際修改專案程式碼", "code"), ("程式碼審查", "review")) if w in system), "talk")
    calls.append((kind, ai, system, prompt)); n = sum(c[0] == kind for c in calls)
    if (kind, n) in hook: h = hook[kind, n]; e.say(U, next(iter(e._running)), *h if isinstance(h, tuple) else (h,))
    out = {"copy": J("文案", DECK), "layout": J("排版", {"pages": ["bullets"]}), "image": "不用改", "check": J("好", {"approve": True, "issues": []}), "review": J("好", {"approve": True, "issues": []}),
           "list": J("", {"items": []}), "sum": SUM.pop(0) if SUM and kind == "sum" else "【答案】\n結論", "ask": J("分析", {"questions": []}), "code": f"<<<FILE a.py>>>\nx = {n}\n<<<END>>>\n改好了", "talk": J("論點", {"stance": "agree", "proposal": "同一個答案", "claims": []})}[kind]
    return {"text": out, "in": 1, "out": 1, "cost": 0}
p.call = fake
def wait(i):
    end = time.time() + 30
    while i in e._running or i in e._settling: assert time.time() < end; time.sleep(.01)
    d = storage.load_debate("saytest", i); assert not d["error"], d["error"]; return d
def go(h=None, rounds=6, ais=("claude", "gpt"), **o):
    calls.clear(); hook.clear(); hook.update(h or {}); return wait(e.start(U, "題目", "", [{"ai": a} for a in ais], {"clarify": False, "max_rounds": rounds, **o}))
of = lambda k: [c for c in calls if c[0] == k]; saw = lambda c: NOTE in c[2] + c[3]; top = lambda d: max(m["round"] for m in d["messages"] if m["kind"] == "debate")

d = go(); base = len(of("talk")); assert d["status"] == "consensus" and not any(map(saw, calls))
d = go({("talk", base): NOTE}); t = of("talk"); assert d["status"] == "consensus" and len(t) == base + 2 and all(map(saw, t[base:])) and not any(map(saw, t[:base])) and saw(of("sum")[-1]), len(t)   # 快要有共識時才補充：兩個人都要看過
assert [m["body"] for m in d["messages"] if m["kind"] == "say"] == [NOTE] and len({c[2].split(p.TASK_MARK)[0] for c in t if c[1] == "gpt"}) == 1; DRAFT = "Final consensus: total 410.\n\nWrite answer."   # 真的發生過：Claude 交出草稿，App 照樣當成最後答案
for says, want, n in (([DRAFT, "fluffy【答案】\n好\n【答案】第 2 題\n需要寫程式：否"], "好\n【答案】第 2 題", 2), (["**【答案】**\n好"], "好", 1), (["好\n需要寫程式：是"], "好", 1), (["【答案】\n需要寫程式：否", DRAFT], None, 2)):
    SUM[:] = says; d = go(); f = d["final"]; assert len(of("sum")) == n and not SUM and (f["text"] == want if want else "總結失敗" in f["note"] and "Write" not in f["text"] and f["text"]), (says, f)
print("PASS drafts never shown as the final answer"); d = go({("talk", base): NOTE}); t = of("talk")
print("PASS heard by everyone before agreeing; shared background unchanged")
d = go({("talk", base): NOTE}, 2); assert (d["max_rounds"], top(d), d["status"]) == (3, 3, "consensus"), (d["max_rounds"], top(d), d["status"]); print("PASS last round: one more")
d = go({("ask", 1): NOTE}, clarify=True); assert all(map(saw, of("talk"))) and len(of("talk")) == base; print("PASS during analysis")

P = os.path.join(T, "proj"); os.makedirs(P); open(os.path.join(P, "a.py"), "w").write("x = 0\n")
def code(h): calls.clear(); hook.clear(); hook.update(h); e.start_coding(U, i, P, "gpt", 1, 100000); return wait(i)
i = go({("talk", 1): "先前說的"})["id"]; d = code({}); assert len(of("code")) == 1 and "使用者途中的補充" not in of("code")[0][3] and "先前說的" in of("code")[0][3]; e.revert(U, i)   # 討論時說過的不會讓它重做
d = code({("code", 1): NOTE}); c = of("code"); assert len(c) == 2 and not saw(c[0]) and f"使用者途中的補充（{e.SAID}）" in c[1][3] and saw(c[1]) and saw(of("review")[0]) and d["code"]["status"] == "approved"; e.revert(U, i)
d = code({("review", 1): NOTE}); assert [x[0] for x in calls] == ["code", "review", "code", "review"] and d["code"]["status"] == "approved" and all(map(saw, calls[2:])); print("PASS coding")

for h in ({("copy", 1): NOTE}, {("check", 1): NOTE}):
    i = go()["id"]; calls.clear(); hook.update(h); e.start_doc(U, i, ["pptx"], {"copy": "claude", "layout": "gpt", "image": "gpt"}); d = wait(i); c = of("copy")
    assert len(c) == 2 and saw(c[1]) and saw(of("layout")[-1]) and saw(of("check")[-1]) and d["code"]["status"] == "approved" and zipfile.is_zipfile(os.path.join(d["code"]["folder"], d["code"]["doc"]["files"][-1])), [x[:2] for x in calls]
print("PASS documents")

A = os.path.join(T, "報價.txt"); open(A, "w", encoding="utf-8").write("總價是八萬八千元"); F = lambda c: "總價是八萬八千元" in c[2] + c[3]
d = go({("talk", base): ("", [{"path": A}, {"name": "報價.txt", "content": "第二份報價"}])}); t = of("talk"); assert len(t) == base + 2 and all(map(F, t[base:])) and not any(map(F, t[:base])) and "第二份報價" in t[-1][2] + t[-1][3]
assert [f["name"] for f in d["files"]] == ["報價.txt", "報價-2.txt"] and [m["body"] for m in d["messages"] if m["kind"] == "say"] == ["📎 附加檔案：報價.txt、報價-2.txt"], d["files"]
i = d["id"]; d = code({("code", 1): (NOTE, [{"name": "規格.md", "content": "按鈕要綠色"}])}); c = of("code"); assert len(c) == 2 and "按鈕要綠色" in c[1][2] + c[1][3] and saw(c[1]) and F(c[0]) and len(d["files"]) == 3; e.revert(U, i); print("PASS files")
assert all("按鈕要綠色" in x[2] + x[3] for x in of("review")[1:]) and of("review"), "審查的人看不到途中附加的檔案"
s = e.Session(U, "題目", "", [{"ai": "claude"}, {"ai": "gpt"}], {}, storage.load_config()); s.data["messages"].append({"agent": "user", "kind": "say", "body": NOTE})
assert not s.gate("claude", J("好", {"stance": "agree", "proposal": "x", "claims": [{"text": "預算五萬", "source": "使用者", "quote": NOTE}]}), [])[1]   # 引用補充的話不是編造
s.data["left"] = {"claude": "x", "gpt": "x"}; assert s.cheap_ai()[0] == "claude"; print("PASS notes count as evidence, reviewer sees late files")
def no(f, word):
    try: f()
    except ValueError as x: assert word in str(x), x; return
    raise SystemExit("沒擋：" + word)
no(lambda: e.say(U, i, "晚了"), "已經停下來"); no(lambda: e.say(U, i, "  "), "請輸入"); assert not any(m["body"] == "晚了" for m in storage.load_debate("saytest", i)["messages"])
real = p.call; got = []
def pick(ai, system, prompt, cfg, **k):   # 讀不了、太多：整個不送，討論照常
    s = next(iter(e._running))
    if not got:
        got.append(1); no(lambda: e.say(U, s, "看這個", [{"path": os.path.join(T, "沒有.txt")}, {"path": A}]), "沒有.txt"); no(lambda: e.say(U, s, "x", [{"name": f"{n}.txt", "content": "a"} for n in range(31)]), "最多附加 30 個")
    return real(ai, system, prompt, cfg, **k)
p.call = pick; d = go(); assert d["status"] == "consensus" and not d["files"] and not any(m["kind"] == "say" for m in d["messages"]); got.clear(); print("PASS bad files send nothing")
def late(ai, system, prompt, cfg, **k):
    if "會議書記" in system:
        try: e.say(U, next(iter(e._running)), "晚了")
        except ValueError as x: got.append(str(x))
    return real(ai, system, prompt, cfg, **k)
p.call = late; d = go(); assert got and not any(m["body"] == "晚了" for m in d["messages"]); assert wrote; print("PASS too late is refused, never lost silently")
