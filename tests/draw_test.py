"""繪圖模式：討論繪圖（各畫一張 → 不看是誰畫的投票 → 平手再投 → 還是平手由使用者選）、直接繪圖。AI 都是假的，圖是真的用瀏覽器畫。"""
import json, os, sys, tempfile, time
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"]); sys.path.insert(0, r"C:\claude\AI討論\app")
import engine as e, office, phone, providers, storage
assert storage.APP_DIR.startswith(T); e.documents_dir = lambda: os.path.join(T, "docs")
providers.configured = lambda *a: True; providers.quota_left = lambda *a, **k: None
U = {"sub": "t", "email": "", "name": "t", "picture": ""}; calls = []; VOTE = {}; BAD = {}; DRAW = {"claude", "gpt", "gemini"}; SAY = ["否"]; hook = [None]
def J(o, say="說明"): return f"{say}\n```json\n{json.dumps(o, ensure_ascii=False)}\n```"
def svg(ai, word="好", x=100): return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 1500"><rect width="1200" height="1500" fill="#223344"/><circle cx="600" cy="700" r="{200 + len(ai)}" fill="#ffcc00"/><text x="{x}" y="1300" font-size="80" fill="#fff">{word}</text></svg>'
def fake(ai, system, prompt, cfg, **k):
    t = "draw" if "你負責畫。" in system else "vote" if "現在是投票" in system else "analysis" if "釐清需求" in system else "talk"
    calls.append((t, ai, system, prompt, k)); n = sum(c[0] == t and c[1] == ai for c in calls)
    if hook[0]: hook[0](t, ai, n)
    if t == "draw":
        text = "我把主角放中間。\n" + (BAD.get(ai) or svg)(ai, "改" if "修正意見" in prompt else "好")
    elif t == "vote":
        text = J({"pick": VOTE[ai][min(n, len(VOTE[ai])) - 1], "why": f"{ai}覺得構圖好"})
    elif "會議書記" in system:
        text = "【答案】畫一顆太陽\n\n需要寫程式：" + SAY[0]
    elif t == "analysis":
        text = J({"simple": True, "needs_code": True, "needs_draw": ai in DRAW and "畫一" in prompt, "questions": []})
    else:
        text = J({"stance": "agree", "proposal": "畫一顆太陽", "claims": []}, "同意")
    return {"text": text, "in": 5, "out": 5, "cost": 0}
providers.call = fake
def wait(i):
    end = time.time() + 60
    while (i in e._running or i in e._settling) and time.time() < end: time.sleep(.02)
    assert i not in e._running; return storage.load_debate("t", i)
def fails(f, word=""):
    try: f()
    except ValueError as x: assert word in str(x), x; return
    raise SystemExit("沒有擋下來：" + word)
def go(ais, opts={}, **vote):
    calls.clear(); BAD.clear(); VOTE.clear(); VOTE.update(vote); hook[0] = None
    return e.start(U, "畫一顆太陽", "", [{"ai": a} for a in ais], {"draw_caps": {a: {"tok": 90000} for a in ais}, "max_rounds": 2, **opts})
of = lambda t: [c for c in calls if c[0] == t]; D = lambda d: d["code"]["doc"]["draw"]

# 三個 AI：討論完自動接著畫，兩個人各畫一張，三個人投票，2 比 1
i = go(["claude", "gpt", "gemini"], claude=["乙"], gpt=["丙"], gemini=["乙"]); d = wait(i); c = d["code"]
assert d["stage"] == "code_done" and c["status"] == "drawn" and not d["error"], (d["stage"], d["error"], c and c["status"])
assert sorted(x[1] for x in of("draw")) == ["claude", "gemini", "gpt"] and len(of("vote")) == 3 and c["caps"]["gpt"]["tok"] == 90000 and any("這次要做的是一張圖" in x[2] for x in of("talk") + of("analysis"))
assert D(d)["win"] == 1 and len(D(d)["votes"]) == 1 and c["doc"]["files"][0] == D(d)["pics"][1]["name"] and "ChatGPT 2 票、Gemini 1 票、Claude 0 票" in str(d["messages"]) and c["used"] == 60 and c["by"]["gpt"] == 20
png = e.doc_file(U, i, c["doc"]["files"][0]); assert open(png, "rb").read(4) == b"\x89PNG" and os.path.exists(png[:-4] + ".svg"); fails(lambda: e.doc_file(U, i, "../x.png"))
# 投票的人看不到是誰畫的；先後順序有換；Claude 開圖檔看，別人看原始碼；ChatGPT 不接著原本的對話
for _, ai, sy, pr, k in of("vote"):
    assert not any(n in pr.split("# 要比的圖")[1] for n in ("Claude", "ChatGPT", "claude", "gpt")) and providers.TASK_MARK not in sy and (k["tools"] == "read") == (ai == "claude"), ai
assert len({x[3].split("# 要比的圖\n")[1][:4] for x in of("vote")}) > 1 and all(f"## {own}" not in x[3] and x[3].count("<svg") == 2 for x in of("vote") for own in [dict(claude="甲", gpt="乙", gemini="丙")[x[1]]])
# 修正意見只改當選的那張，不用再投票；改之前的圖還在；使用者可以改選另一張
calls.clear(); e.feedback(U, i, "字改掉"); d2 = wait(i); assert [x[:2] for x in calls] == [("draw", D(d)["pics"][1]["ai"])] and "字改掉" in calls[0][3] and "目前的圖" in calls[0][3] and d2["code"]["status"] == "drawn"
assert D(d2)["pics"][0] == D(d)["pics"][0] and D(d2)["pics"][1]["name"] != D(d)["pics"][1]["name"] and os.path.exists(png)
e.pick_draw(U, i, 0); d3 = storage.load_debate("t", i); assert D(d3)["win"] == 0 and d3["code"]["doc"]["files"][0] == D(d)["pics"][0]["name"]
for bad in (3, -1, "0", None, True): fails(lambda: e.pick_draw(U, i, bad), "不能選")
print("PASS vote, blind, feedback, pick")

# 每個人都畫失敗：按重試要真的重畫，不能永遠停在同一個錯誤
i = go(["claude", "gpt"], claude=["乙"], gpt=["甲"]); BAD.update(claude=lambda *a: "不會畫", gpt=lambda *a: "不會畫"); d = wait(i); assert d["code"]["status"] == "error" and "還沒有畫出" in d["error"], d["error"]
calls.clear(); BAD.clear(); e.retry(U, i); d = wait(i); assert sorted(x[1] for x in of("draw")) == ["claude", "gpt"] and len(D(d)["pics"]) == 2 and not d["error"], (d["error"], len(calls)); print("PASS retry after every drawing failed")

# 兩個 AI 平手 → 沒有中立的人，只投一次就交給使用者，不會互相說服
i = go(["claude", "gpt"], claude=["甲", "乙"], gpt=["乙"]); d = wait(i)
assert D(d)["win"] is None and len(D(d)["votes"]) == 1 and len(of("vote")) == 2 and d["code"]["status"] == "tie" and "再投一次" not in str(d["messages"]) and [v["why"] for v in D(d)["votes"][0]], D(d)
# 三個人各得一票 → 三張再比；兩張並列 → 只比那兩張，輸的不再出現；投自己的不算
i = go(["claude", "gpt", "gemini"], claude=["乙", "乙"], gpt=["丙", "丙"], gemini=["甲", "乙"]); d = wait(i); assert D(d)["win"] == 1 and len(D(d)["votes"]) == 2 and "平手" in str(d["messages"]) and "上一輪平手" not in of("vote")[0][3] and "claude覺得構圖好" in of("vote")[-1][3]
i = go(["claude", "gpt", "gemini", "copilot"], claude=["乙", "乙"], gpt=["甲", "乙"], gemini=["甲", "乙"], copilot=["乙"]); d = wait(i); assert D(d)["win"] == 1 and [v["ai"] for v in D(d)["votes"][1]] == ["gemini", "copilot"] and len(D(d)["votes"]) == 2 and all("## 丙" not in x[3] and "## 丁" not in x[3] for x in of("vote")[4:]), D(d)
i = go(["claude", "gpt", "gemini"], claude=["甲"], gpt=["丙"], gemini=["丙"]); d = wait(i); assert D(d)["win"] == 2 and "這票不算" in str(d["messages"])
# 三個 AI 一直平手 → 最多三輪就交給使用者
i = go(["claude", "gpt", "gemini"], claude=["乙"], gpt=["丙"], gemini=["甲"]); d = wait(i); assert D(d)["win"] is None and len(D(d)["votes"]) == 3 and d["code"]["status"] == "tie", D(d)
# 還沒選就給修正意見：兩張都改、重新投票
i = go(["claude", "gpt"], claude=["甲"], gpt=["乙"]); d = wait(i); assert D(d)["win"] is None and len(D(d)["votes"]) == 1 and d["code"]["status"] == "tie" and "交給你選" in str(d["messages"]) and d["phase"].startswith("投票平手")
calls.clear(); VOTE.update(claude=["乙"]); e.feedback(U, i, "亮一點"); d = wait(i); assert len(of("draw")) == 2 and D(d)["win"] == 1 and len(D(d)["pics"]) == 2 and d["code"]["status"] == "drawn"
# 沒有選的票不算
i = go(["claude", "gpt"], claude=["一樣好"], gpt=["乙"]); d = wait(i); assert D(d)["win"] == 1 and "這票不算" in str(d["messages"])
print("PASS tie, revote, user decides")

# App 量到問題 → 請它重畫；一直畫不出來 → 報錯，另一張有留著，重試只補沒畫的
i = go(["claude", "gpt"], claude=["甲"], gpt=["甲"]); BAD["gpt"] = lambda ai, w: "我不會畫"; d = wait(i)
assert d["code"]["status"] == "drawn" and D(d)["win"] == 0 and "3 次都不能用" in str(d["messages"]) and len(D(d)["pics"]) == 1 and len(of("draw")) == 4 and not of("vote"), (d["error"], D(d))
BAD["claude"] = BAD["gpt"]; pic = D(d)["pics"][0]; e.feedback(U, i, "改紅色"); d = wait(i); assert D(d)["pics"] == [pic] and "先留著原本那張" in str(d["messages"])
i = go(["claude", "gpt"], claude=["甲"], gpt=["甲"]); BAD["claude"] = BAD["gpt"] = lambda ai, w: "我不會畫"; d = wait(i); assert d["code"]["status"] == "error" and "還沒有畫出" in d["error"]
def broken(t, ai, n):
    if t == "draw" and ai == "gpt": raise providers.ProviderError("斷了")
i = go(["claude", "gpt"], claude=["甲"], gpt=["甲"]); hook[0] = broken; d = wait(i); assert d["code"]["status"] == "error" and D(d)["need"] == ["gpt"] and d["code"]["doc"]["files"]
hook[0] = None; calls.clear(); BAD["gpt"] = lambda ai, w: svg(ai, "很長的一句話超出畫面右邊邊界", 900) if sum(x[0] == "draw" for x in calls) == 1 else svg(ai); e.retry(U, i); d = wait(i)
assert [x[1] for x in of("draw")] == ["gpt", "gpt"] and "上次畫的有問題" in of("draw")[1][3] and not D(d)["pics"][1]["bad"] and d["code"]["status"] == "drawn", (d["error"], D(d)["pics"])
assert len([f for f in os.listdir(d["code"]["folder"]) if f.endswith(".png")]) == 2   # 畫壞的那張不留
# 投票時按停止 → 繼續只補投票，不重畫
i = go(["claude", "gpt"], claude=["甲"], gpt=["甲"]); hook[0] = lambda t, ai, n: t == "vote" and e.stop(i)
def slow(t, ai, n):
    if t == "draw" and ai == "gpt": e.stop(i)
hook[0] = slow; d = wait(i); assert d["code"]["status"] == "stopped" and len(D(d)["pics"]) == 2 and not of("vote"), d["code"]["status"]
calls.clear(); hook[0] = None; e.resume(U, i); d = wait(i); assert not of("draw") and len(of("vote")) == 2 and d["code"]["status"] == "drawn"
# 討論時按停止 → 不會自己開始畫；使用者按「開始畫圖」照原本選的人
i = go(["claude", "gpt", "gemini"], claude=["乙"], gpt=["甲"], gemini=["甲"]); hook[0] = lambda t, ai, n: t == "talk" and e.stop(i); d = wait(i); assert d["stage"] == "done" and not d["code"] and not of("draw")
hook[0] = None; e.start_doc(U, i, ["draw"], None); d = wait(i); assert sorted(x[1] for x in of("draw")) == ["claude", "gemini", "gpt"] and d["code"]["caps"]["gemini"]["tok"] == 90000
# 一般的討論結束後也可以畫。討論時不會被當成在討論圖
calls.clear(); i = e.start(U, "怎麼曬太陽", "", [{"ai": a} for a in ("claude", "gpt", "gemini")], {"max_rounds": 2}); d = wait(i); assert d["stage"] == "done" and not d["code"] and not any("這次要做的是一張圖" in x[2] for x in calls)
VOTE.update(claude=["乙"], gpt=["甲"], gemini=["甲"]); e.start_doc(U, i, ["draw"], None); d = wait(i); assert sorted(x[1] for x in of("draw")) == ["claude", "gemini", "gpt"] and len(of("vote")) == 3 and d["code"]["status"] == "drawn"
# 是不是要畫圖由 AI 判斷：一半以上說是才算；沒有先分析的看最後那一行；RSI 和已經判斷過「不是」的不會畫
DRAW.clear(); DRAW.add("claude"); i = go(["claude", "gpt"]); d = wait(i); assert d["draw"] is False and not d["code"] and "「畫圖」" not in str(d["messages"])
SAY[0] = "畫圖"; i = go(["claude", "gpt"]); d = wait(i); assert d["draw"] is False and not d["code"] and d["needs_code"] is False
i = go(["claude", "gpt"], {"clarify": False}, claude=["甲"], gpt=["甲"]); d = wait(i); assert d["draw"] is True and d["code"]["status"] == "drawn" and "畫圖" not in d["final"]["text"], (d["draw"], d["final"])
i = go(["claude", "gpt"], {"clarify": False, "ask": False}); d = wait(i); assert d["draw"] is False and not d["code"]
SAY[0] = "否"; DRAW.update(("gpt", "gemini")); i = go(["claude", "gpt"], claude=["甲"], gpt=["甲"]); d = wait(i); assert "AI 判斷你要的是一張圖" in str(d["messages"]) and d["code"]["status"] == "drawn"
print("PASS redraw, retry, stop, resume, AI decides")

# 直接繪圖：不討論，一樣每人畫一張再投票；一個 AI 就可以；有附加的圖檔原始碼看得到；全部重跑一樣
calls.clear(); BAD.clear(); go1 = {"direct": {"kind": "doc", "kinds": ["draw"], "rounds": 1, "caps": {"gpt": {"tok": 80000}}}, "files": [{"name": "a.svg", "content": "<svg>MARK</svg>"}]}
i = e.start(U, "畫一隻貓", "", [{"ai": "gpt"}], go1); d = wait(i); assert [x[:2] for x in calls] == [("draw", "gpt")] and d["code"]["status"] == "drawn" and D(d)["win"] == 0 and "MARK" in calls[0][2] and "沒有先討論" in calls[0][3], (d["error"], calls)
calls.clear(); d = wait(e.rerun(U, i)); assert [x[:2] for x in calls] == [("draw", "gpt")]
calls.clear(); VOTE.update(claude=["乙"], gpt=["乙"]); d2 = wait(e.start(U, "畫一隻貓", "", [{"ai": "claude"}, {"ai": "gpt"}], go1)); assert len(of("draw")) == 2 == len(of("vote")) == len(calls) - 2 and D(d2)["win"] == 1
assert phone.allowed("GET", "/api/pic") and phone.allowed("POST", f"/api/debate/{i}/pick")
# 高的圖不能被壓扁（文件裡的圖最高 1.2 倍，單獨的圖到 2 倍）
b = open(e.doc_file(U, i, d["code"]["doc"]["files"][0]) if d["id"] == i else os.path.join(d["code"]["folder"], d["code"]["doc"]["files"][0]), "rb").read(); w, h = int.from_bytes(b[16:20]), int.from_bytes(b[20:24]); assert abs(h / w - 1.25) < .02, (w, h)
print("PASS direct draw")
# 沒寫 ```json 也算有投票（真的發生過：ChatGPT 投了兩次都被當成沒投，當選的圖就錯了）
for t in ('選這張。\n{"pick": "丙", "why": "貓最清楚"}', '{"pick":"丙","why":"貓最清楚"}', '說明\n```\n{"pick":"丙","why":"貓最清楚"}\n```'): assert e.split_json(t)[1] == {"pick": "丙", "why": "貓最清楚"}, t
assert e.split_json('說明 {"a": 1} 後面還有字') == ('說明 {"a": 1} 後面還有字', {}); print("PASS bare json vote counts")
