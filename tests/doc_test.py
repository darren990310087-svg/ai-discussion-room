"""做成簡報 / Word 的流程：分工順序、交接、審稿退回給對的人、額度與停止、不蓋掉使用者改過的檔案。AI 和瀏覽器都是假的。"""
import guard.sitecustomize  # noqa  單獨執行時也不碰真正的紀錄
import json, os, re, shutil, sys, tempfile, threading, time
sys.path.insert(0, r"C:\claude\AI討論\app")
import engine, office, providers, storage

T = tempfile.mkdtemp(); engine.documents_dir = lambda: T   # 不能寫進真的「文件」資料夾
PNG = b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR" + (1200).to_bytes(4, "big") + (900).to_bytes(4, "big")
def png(svg, path, bg=""):
    with open(path, "wb") as f: f.write(PNG + svg.encode())
office.png = png
providers.quota_left = lambda *a, **k: None
providers.configured = lambda a, c: True
U = {"sub": "doctest", "email": "", "name": "T", "picture": ""}
calls, mode = [], {}

DECK = {"title": "標題/一", "subtitle": "副標", "pages": [{"title": "甲", "points": ["重點"], "text": "Word 用的長段落", "image": "流程圖"}, {"title": "乙", "points": ["二"], "text": "", "image": ""}]}
def J(text, o): return f"{text}\n```json\n{json.dumps(o, ensure_ascii=False)}\n```"
def fake(ai, system, prompt, cfg, **kw):
    t = "copy" if "你負責文案" in system else "layout" if "你負責排版" in system else "image" if "你負責圖片" in system else "review" if "現在是審稿" in system else "same" if "現在是檢查重複" in system else "talk"
    calls.append((t, ai, system, prompt)); out = mode.get(t)
    if callable(out): out = out(len([c for c in calls if c[0] == t]), prompt)
    if out is None:
        out = {"copy": J("文案交接", DECK), "layout": J("排版交接", {"accent": "1F5F8B", "pages": ["image_left", "bullets"]}),
               "image": "圖片說明\n<<<FILE 圖1.svg>>>\n<svg onload='x'><text x='1'>步驟一</text><script>1</script></svg>\n<<<END>>",
               "review": J("可以", {"approve": True, "issues": []}), "same": J("", {"issues": [], "example": "有"}), "talk": J("x", {"stance": "agree", "proposal": "答案"})}[t]
    return {"text": out, "in": mode.get("in", 100), "out": 50, "cost": 0}
providers.call = fake; engine.Session.plan_data = lambda *a: False   # 要不要先查資料另外測（docdata_test）

def wait(sid):
    while sid in engine._running or sid in engine._settling: time.sleep(0.02)
    return storage.load_debate(U["sub"], sid)
def new(ais=("claude", "mistral", "copilot")):
    sid = engine.start(U, "附檔問題", "", [{"ai": a} for a in ais], {"clarify": False, "files": [{"name": "a.txt", "content": "附加檔的內容"}]})
    d = wait(sid); assert d["stage"] == "done", (d["stage"], d["error"]); calls.clear(); return sid
def make(sid, roles=None, **kw):
    engine.start_doc(U, sid, kw.pop("kinds", ["pptx", "docx"]), roles or {"copy": "claude", "layout": "copilot", "image": "mistral"}, **kw); return wait(sid)
order = lambda: [c[:2] for c in calls]

try:
    # 正常：順序、交接、惡意 SVG 清掉、產生兩個檔案、通過
    i = new(); d = make(i); c = d["code"]
    assert order() == [("copy", "claude"), ("layout", "copilot"), ("image", "mistral")] + [("review", a) for a in ("claude", "mistral", "copilot")], order()
    assert d["stage"] == "code_done" and c["status"] == "approved" and c["doc"]["files"] == ["標題 一.pptx", "標題 一.docx"], c
    assert "文案交接" in calls[1][3] and "排版交接" in calls[2][3] and "文案" in calls[0][2].split("\n")[0]
    assert "附加檔的內容" in calls[0][2] and "附加檔的內容" not in calls[1][2] + calls[2][2] and "附加檔的內容" in calls[3][2]   # 排版和圖片不重讀附加檔
    assert "步驟一" in calls[3][3] and "文案交接" in calls[3][3]   # 審稿的人看得到負責的人的說明，才不會一直退同一點
    svg = open(engine.os.path.join(c["folder"], c["doc"]["images"]["流程圖"])[:-4] + ".svg", encoding="utf-8").read()
    assert "script" not in svg and "onload" not in svg and c["folder"].startswith(T)
    assert "Word 用的長段落" not in str(office.zipfile.ZipFile(os.path.join(c["folder"], "標題 一.pptx")).read("ppt/slides/slide2.xml"), "utf-8")
    assert engine.doc_file(U, i, "標題 一.pptx") and engine.doc_file(U, i) == c["folder"]
    for bad in ("..\\x", "圖片", "a.exe"):
        try: engine.doc_file(U, i, bad); assert 0, bad
        except ValueError: pass

    # 審稿 0 輪：照樣做好檔案，沒有人審；之後的修正意見、續加也不審；沒填還是 1 輪，寫程式不能是 0
    j = new(); d = make(j, rounds=0); assert [o[0] for o in order()] == ["copy", "layout", "image"] and d["code"]["status"] == "unread" and d["code"]["doc"]["files"] and any("這次不審稿" in m["body"] for m in d["messages"]), (order(), d["code"]["status"])
    calls.clear(); engine.feedback(U, j, "第一頁改短"); d = wait(j); assert calls and "review" not in [o[0] for o in order()] and d["code"]["status"] == "unread", order()
    calls.clear(); engine.extend(U, j, {}, 1); d = wait(j); assert d["code"]["review_rounds"] == 1 and "review" in [o[0] for o in order()] and d["code"]["status"] == "approved", (order(), d["code"]["status"])
    engine.extend(U, j, {}, 0); assert wait(j)["code"]["review_rounds"] == 0; calls.clear()

    # 修正意見：跟自己無關的回「不用改」；使用者改過的檔案不能蓋掉，另存一份
    with open(os.path.join(c["folder"], "標題 一.pptx"), "wb") as f: f.write(b"mine")
    calls.clear(); mode.update(image=lambda n, p: "不用改", layout=lambda n, p: "不用改")
    engine.feedback(U, i, "第一頁改短"); d = wait(i); c = d["code"]
    assert open(os.path.join(c["folder"], "標題 一.pptx"), "rb").read() == b"mine" and c["doc"]["files"] == ["標題 一（2）.pptx", "標題 一.docx"], c["doc"]["files"]
    assert c["status"] == "approved" and all("第一頁改短" in x[3] for x in calls[:3]) and len([1 for x in calls if x[0] == "image"]) == 1
    try: engine.revert(U, i); assert 0
    except ValueError: pass
    mode.clear()

    # 審稿退件：只有被點名的人重做；沒寫意見的退件也不能算通過；最後一輪改完是 fixed
    i = new(); mode["review"] = J("圖不對", {"approve": False, "issues": [{"who": "圖片", "text": "箭頭畫反"}]}); d = make(i, rounds=1)
    assert [o[0] for o in order()].count("copy") == 1 and [o[0] for o in order()].count("image") == 2 and "箭頭畫反" in calls[-1][3] and d["code"]["status"] == "fixed", order()
    i = new(); mode["review"] = J("第二頁看不懂", {"approve": False, "issues": []}); d = make(i)
    assert calls[-1][0] == "copy" and "第二頁看不懂" in calls[-1][3] and d["code"]["status"] == "fixed", order()
    i = new(); mode["review"] = "看起來不錯"; d = make(i); assert d["code"]["status"] != "approved", d["code"]["status"]
    mode.clear()

    # 排版前先檢查各頁有沒有重複：由沒寫的人看，有就先改好文案再排版；只看一次，沒看成也不能卡住
    four = {**DECK, "pages": [{"title": x, "points": [f"{x}：說明{x}{x}"], "text": "長段落", "image": ""} for x in "甲乙丙丁"]}
    notes = lambda d: "\n".join(m["body"] for m in d["messages"] if m["kind"] == "note")
    def redone(n, p): return J("改好", {"pages": [{**four["pages"][2], "n": 3, "title": "換成新內容"}]}) if "排版前先檢查" in p else J("寫好", four)
    lay = J("排好", {"pages": ["bullets"] * 4})
    i = new(); mode.update(copy=redone, layout=lay, same=J("", {"issues": ["第 3 頁跟第 1 頁都在講甲"], "example": "沒有"})); d = make(i, kinds=["pptx"])
    assert order()[:4] == [("copy", "claude"), ("same", "mistral"), ("copy", "claude"), ("layout", "copilot")] and [t for t, _ in order()].count("same") == 1, order()
    assert "第 3 頁跟第 1 頁" in calls[2][3] and "長段落" not in calls[1][3] and "換成新內容" in calls[3][3] and d["code"]["status"] == "approved" and not d["code"]["doc"]["check"]
    assert "第 3 頁跟第 1 頁" in notes(d) and "沒有真實的例子" in notes(d), notes(d)
    calls.clear(); engine.feedback(U, i, "第一頁改短"); wait(i); assert "same" not in [t for t, _ in order()], order()   # 之後的修正由審稿看
    i = new(); mode["same"] = J("", {"issues": [], "example": "有"}); d = make(i, kinds=["docx"])
    assert [t for t, _ in order()].count("copy") == 1 and "沒有找到" in notes(d) and "真實的例子" not in notes(d) and "長段落" in next(c for c in calls if c[0] == "same")[3], order()
    # 整份重做：從頭寫、重新排版和檢查重複；不給看上一份的內容和交接，之前的要求還在；舊檔案留著，新的另存
    i = new(); mode.update(same=J("", {"issues": []})); d = make(i, kinds=["pptx"]); folder, old = d["code"]["folder"], d["code"]["doc"]["files"]; engine.feedback(U, i, "標題用綠色"); wait(i); calls.clear()
    was = open(os.path.join(folder, old[0]), "rb").read(); engine.feedback(U, i, "多講例子", redo=True); d = wait(i); p = calls[0][3]
    assert order()[:3] == [("copy", "claude"), ("same", "mistral"), ("layout", "copilot")] and "已經做過一次" not in p and "目前的內容" not in p and "寫好" not in p.split("# 這次的任務")[0], (order(), p)
    assert all(x in p for x in ("整份重做", "多講例子", "標題用綠色", "甲、乙")) and d["code"]["status"] == "approved" and d["messages"][d["code"]["doc"]["since"]]["body"] == "【整份重做】多講例子", p
    assert d["code"]["doc"]["files"] != old and open(os.path.join(folder, old[0]), "rb").read() == was, d["code"]["doc"]["files"]
    calls.clear(); engine.feedback(U, i, "", redo=True); d = wait(i); assert order()[0] == ("copy", "claude") and d["code"]["status"] == "approved" and len(d["code"]["doc"]["files"]) == 1, (order(), d["error"])   # 不寫意見也能重做
    def broke(n, p): raise providers.ProviderError("壞掉")
    i = new(); mode["same"] = broke; d = make(i, kinds=["pptx"]); assert d["code"]["status"] == "approved" and "先跳過" in notes(d), (d["error"], notes(d))
    def junk(n, p): return "看不懂" if "排版前先檢查" in p else J("寫好", four)
    i = new(); mode.update(copy=junk, same=J("", {"issues": ["重複"]})); d = make(i, kinds=["pptx"]); assert d["code"]["status"] == "approved" and "先用原本的內容" in notes(d), (d["error"], notes(d))
    def halt(n, p): engine._running[i].stop_flag.set(); raise providers.Cancelled("停")
    i = new(); mode.update(copy=redone, same=halt); d = make(i, kinds=["pptx"]); assert d["code"]["doc"]["check"] and not d["code"]["doc"]["fix"].get("copy") and "layout" not in [t for t, _ in order()], (order(), d["code"]["doc"]["fix"])
    calls.clear(); mode["same"] = J("", {"issues": ["第 3 頁重複"]}); engine.resume(U, i); d = wait(i); assert order()[:3] == [("same", "mistral"), ("copy", "claude"), ("layout", "copilot")] and d["code"]["status"] == "approved", order()   # 停在檢查時：接著檢查，文案不重寫
    i = new(); mode.clear(); d = make(i, kinds=["pptx"]); assert "same" not in [t for t, _ in order()], order()   # 只有 2 頁不用另外看
    mode.clear()

    # 沒有人閒著時互相審；有閒著的人時由他審
    i = new(("claude", "copilot", "gpt")); d = make(i, {"copy": "claude", "layout": "claude", "image": "copilot"}); assert [a for t, a in order() if t == "review"] == ["gpt"], order()

    # 輸出壞掉：重試一次；再壞就報錯，按「重新讀取並繼續」從壞掉的地方接著做
    i = new(); mode["layout"] = lambda n, p: "沒有 JSON"; d = make(i); assert d["code"]["status"] == "error" and "排版" in d["error"] and order() == [("copy", "claude")] + [("layout", "copilot")] * 3, (order(), d["error"])
    mode.clear(); calls.clear(); engine.retry(U, i); d = wait(i); assert d["code"]["status"] == "approved" and not d["error"] and "layout" in [o[0] for o in order()], order()
    # 圖一直畫壞：不報錯，照樣產生檔案，並說清楚缺圖
    i = new(); mode["image"] = lambda n, p: "<<<FILE 圖1.svg>>>\n<svg\n<<<END>>>"; d = make(i); assert d["code"]["status"] == "fixed" and d["code"]["doc"]["files"] and any("缺少圖片" in m["body"] for m in d["messages"] if m["agent"] == "system"), d["code"]["status"]
    mode.clear()

    # 額度到上限：先把做好的部分組成檔案；加額度之後接著做完
    i = new(); mode["in"] = 60000; d = make(i, caps={a: {"tok": 50000} for a in ("claude", "mistral", "copilot")}); assert d["code"]["status"] == "limit" and order() == [("copy", "claude")] and d["code"]["doc"]["files"], (order(), d["code"]["status"])
    mode.clear(); calls.clear(); engine.extend(U, i, {a: {"tok": 100000} for a in ("claude", "mistral", "copilot")}, 1); d = wait(i); assert d["code"]["status"] == "approved", (order(), d["code"]["status"])

    # 真的發生過：審稿後文案換了圖，寫文案的人剛好到上限 → 畫圖的人還有額度就畫完；選「有人到上限就全部停」，就換成沒有圖的版面並說清楚
    BOX = lambda **k: {"x": 5, "y": 5, "w": 40, "h": 10, **k}; LAY = [[BOX(title=True), BOX(y=20, h=60, image=True), BOX(x=50, y=20, h=60, point=1)], "bullets"]
    swap = json.loads(json.dumps(DECK)); swap["pages"][0]["image"] = "新的圖"
    def capped(caps, drop=True):
        i = new(("claude", "gpt")); s = storage.load_debate(U["sub"], i); s["drop_on_limit"] = drop; storage.save_debate(U["sub"], s)
        mode.update(**{"in": 60000}, layout=lambda n, p: J("排版", {"pages": LAY}), copy=lambda n, p: J("改圖", swap if n > 1 else DECK), review=lambda n, p: J("改", {"approve": False, "issues": [{"who": "文案", "text": "第 1 頁的圖畫錯了"}]}))
        d = make(i, {"copy": "claude", "layout": "gpt", "image": "gpt"}, kinds=["pptx"], rounds=2, caps={a: {"tok": t} for a, t in caps.items()}); x = d["code"]
        page = str(office.zipfile.ZipFile(os.path.join(x["folder"], x["doc"]["files"][0])).read("ppt/slides/slide2.xml"), "utf-8"); assert x["status"] == "limit" and sum(t == "copy" for t, _ in order()) == 2, (x["status"], order())
        return d, page.count("<p:pic>"), any("第 1 頁的圖還沒畫好" in m["body"] for m in d["messages"]), sum(t == "image" for t, _ in order())
    d, pics, said, drew = capped({"claude": 170000, "gpt": 900000}); assert (pics, said, drew, d["code"]["doc"]["undrawn"]) == (1, False, 2, []), (pics, said, drew)
    d, pics, said, drew = capped({"claude": 170000, "gpt": 900000}, False); assert (pics, said, drew, d["code"]["doc"]["undrawn"]) == (0, True, 1, [1]) and any(e.get("image") for e in d["code"]["doc"]["design"]["pages"][0]), (pics, said, drew)
    mode.clear(); calls.clear(); engine.feedback(U, d["id"], "補上第 1 頁的圖，其他頁不要改"); d = wait(d["id"]); assert d["code"]["doc"]["undrawn"] == [] and "image" in [o[0] for o in order()], order()

    # 停止：立刻停，之後可以繼續；匯出的檔案不帶這台電腦的位置；做完文件還是可以寫程式
    i = new(); mode["layout"] = lambda n, p: engine._running[i].stop_flag.set() or J("好", {"pages": ["bullets", "bullets"]}); d = make(i); assert d["code"]["status"] == "stopped" and "image" not in [o[0] for o in order()], order()
    mode.clear(); calls.clear(); engine.resume(U, i); d = wait(i); assert d["code"]["status"] == "approved" and "image" in [o[0] for o in order()], order()
    assert engine.export(U, i)["code"] is None and T not in json.dumps(engine.export(U, i)["files"])

    for kinds, roles in (([], None), ("pptx", None), (["pptx"], {"copy": "gpt"}), (["pptx"], {"copy": ["claude", "mistral", "copilot"]})):
        try: engine.start_doc(U, new(), kinds, roles or {"copy": "claude"}); assert 0, kinds
        except ValueError: pass

    # 沒分配的自動分給工作最少的人；兩個人負責就分著做
    S = type("S", (), {"ais": lambda self: ["claude", "gpt", "gemini", "grok"], "all_ais": lambda self: ["claude", "gpt", "gemini", "grok"]})()
    assert engine.assign_jobs(None, ["copy", "layout", "image", "sheet"], S) == {"copy": ["claude"], "layout": ["gemini"], "image": ["gpt"], "sheet": ["claude"]}
    assert engine.assign_jobs({"copy": ["gpt", "grok"], "image": []}, ["copy", "layout", "image"], S) == {"copy": ["gpt", "grok"], "image": ["gemini"], "layout": ["claude"]}

    # 25 頁：超過一次能寫的量就分幾次，兩個人輪流；圖分批畫；版型不合適時自己擺
    N = 25; page = lambda n: {"n": n, "title": f"題{n}", "points": [f"重點{n}"], "text": "講稿", "image": f"圖說{n}" if n % 2 else ""}
    def nums(p, key): return [int(x) for x in re.findall(r"\d+", re.search(key + r" ([\d、]+) 頁", p)[1])]
    def big_copy(k, p):
        if "不要寫 plan" not in p: assert "plan 由你定出全部的頁" in p; return J("先寫一半", {"title": "大報告", "plan": [f"題{n}" for n in range(1, N + 1)], "pages": [page(n) for n in range(1, 13)]})
        return J("接著", {"pages": [page(n) for n in nums(p, "這次只寫第")]})
    FREE = [{"x": 0, "y": 0, "w": 45, "h": 40, "text": "左", "fill": 1, "shape": "roundRect"}, {"x": 50, "y": 0, "w": 45, "h": 40, "text": "右", "size": 999}, {"x": "壞"}, 5]
    def big_layout(k, p):
        m = nums(p, "這次只排第") if "這次只排第" in p else range(1, N + 1); return J("排", {"pages": [FREE if n == 2 else "image_right" if n % 2 else "bullets" for n in m], "icons": []})
    def big_image(k, p): return "".join(f"<<<FILE 圖{n}.svg>>>\n<svg><text>字{n}</text></svg>\n<<<END>>>\n" for n in map(int, re.findall(r"- 第 (\d+) 頁：.*還沒畫", p)))
    both = threading.Barrier(2, timeout=20)   # 兩個人沒有同時在畫，就會等到逾時出錯
    def pair_image(k, p): k < 5 and both.wait(); return big_image(k, p)
    mode.update(copy=big_copy, layout=big_layout, image=pair_image)
    i = new(("claude", "gpt", "gemini", "grok")); d = make(i, {"copy": ["claude", "gpt"], "layout": ["gemini", "claude"], "image": ["gpt", "gemini"]}); c = d["code"]; doc = c["doc"]
    assert c["status"] == "approved" and [p["title"] for p in doc["deck"]["pages"]] == [f"題{n}" for n in range(1, N + 1)] and not doc["todo"], (c["status"], d["error"], order())
    o = order(); assert o[:6] == [("copy", "claude"), ("copy", "gpt"), ("copy", "claude"), ("same", "gemini"), ("layout", "gemini"), ("layout", "claude")] and o[11:] == [("review", "grok")], o
    drew = [(x[1], re.findall(r"- 第 (\d+) 頁：.*還沒畫", x[3])) for x in calls if x[0] == "image"]; assert sorted(a for a, _ in drew) == ["gemini"] * 2 + ["gpt"] * 3 and max(len(n) for _, n in drew) == 3 and sorted(int(n) for _, ns in drew for n in ns) == list(range(1, N + 1, 2)), drew
    assert [isinstance(x, list) for x in doc["design"]["pages"]].index(True) == 1 and doc["design"]["pages"][24] == "image_right" and len(doc["images"]) == 13
    assert len([n for n in office.zipfile.ZipFile(os.path.join(c["folder"], "大報告.pptx")).namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]) == N + 1
    # 兩個人同時畫，一個太慢退出：它的圖由另一個人畫完，不能少；重試時只補沒畫的，不把畫好的再送一次；改圖時兩個人各看一半
    def slow_image(ai, system, prompt, cfg, **kw):
        if ai == "gemini" and "你負責圖片" in system: raise providers.SlowError("太慢")
        return fake(ai, system, prompt, cfg, **kw)
    mode["image"] = big_image; providers.call = slow_image; team = {"copy": ["claude", "gpt"], "layout": ["claude"], "image": ["gpt", "gemini"]}
    j = new(("claude", "gpt", "gemini", "grok")); d = make(j, team); x = d["code"]["doc"]; assert "gemini" in d["left"] and len(x["images"]) == 13 and not x["undrawn"], (d["left"], d["error"], x["images"])
    providers.call = fake; s = engine._session(U, d["id"]); x = s.data["code"]["doc"]; s.data["left"] = {}; s.data["code"]["used"] = 0; calls.clear()
    for n in (1, 3): x["images"].pop(f"圖說{n}")
    x["fix"] = {"image": engine.DOC_START}; assert s.doc_images(engine.DOC_START) and len(calls) == 2 and len(x["images"]) == 13 and all("頁目前的圖" not in c[3] for c in calls), order()
    calls.clear(); mode["image"] = "不用改"; x["fix"] = {"image": "顏色太花"}; assert s.doc_images("顏色太花"); assert sorted(c[3].count("頁目前的圖") for c in calls) == [6, 7], order()
    calls.clear(); assert s.doc_images("第 7 頁的圖太花") and [c[3].count("頁目前的圖") for c in calls] == [1], order(); calls.clear()
    # 只改第 5 頁：不重寫別頁；插一頁、刪一頁：其他頁的內容和版型跟著走
    mode.update(copy=lambda k, p: J("改好", {"pages": [{"n": 5, "title": "新五", "points": ["改"]}]}), layout="不用改", image="不用改"); calls.clear()
    engine.feedback(U, i, "第 5 頁改短"); doc = wait(i)["code"]["doc"]; assert doc["deck"]["pages"][4]["title"] == "新五" and doc["deck"]["pages"][5]["title"] == "題6" and len(doc["deck"]["pages"]) == N
    mode["copy"] = lambda k, p: J("插入", {"plan": [1, "插進來", 2, *range(4, N + 1)], "pages": [{"n": 2, "title": "插進來", "points": ["x"]}]}); mode["layout"] = lambda k, p: J("排", {"pages": ["image_right", "statement", FREE, *["bullets"] * (N - 3)]}) if "已經排好的頁" in p else "不用改"; calls.clear()
    engine.feedback(U, i, "刪掉第 3 頁，第 1 頁後面加一頁"); d = wait(i); doc = d["code"]["doc"]; assert [p["title"] for p in doc["deck"]["pages"]][:5] == ["題1", "插進來", "題2", "題4", "新五"] and doc["design"]["pages"][1] == "statement" and isinstance(doc["design"]["pages"][2], list), (d["error"], doc["design"]["pages"][:4])
    # 寫到一半到上限：繼續時只補沒寫的，不重寫
    mode.clear(); mode.update(copy=big_copy, layout=big_layout, image=big_image); mode["in"] = 60000
    i = new(("claude", "gpt")); d = make(i, {"copy": ["claude", "gpt"]}, caps={a: {"tok": 50000} for a in ("claude", "gpt")}); assert d["code"]["status"] == "limit" and order() == [("copy", "claude")] and len(d["code"]["doc"]["todo"]) == 13, order()
    k = i; before = json.dumps(d["code"]["doc"])
    mode["in"] = 10; calls.clear(); engine.extend(U, i, {a: {"tok": 900000} for a in ("claude", "gpt")}, 1); d = wait(i); assert d["code"]["status"] == "approved" and [o[0] for o in order()][:3] == ["copy", "copy", "layout"] and "不要寫 plan" in calls[0][3], (order(), d["error"])
    # 沒寫完就送修正意見：先補完，再把寫好的頁也照意見改（不能默默丟掉）
    d["code"]["doc"] = json.loads(before); d["code"]["status"] = "limit"; d["id"] = "f" * 12; storage.save_debate(U["sub"], d)
    mode["copy"] = lambda k, p: big_copy(k, p) if "這次只寫第" in p else J("改", {"pages": [{"n": 1, "title": "新一", "points": ["y"]}]}) ; calls.clear(); engine.feedback(U, d["id"], "第 1 頁改標題"); d = wait(d["id"])
    ps = d["code"]["doc"]["deck"]["pages"]; assert ps[0]["title"] == "新一" and len(ps) == N and ps[-1]["title"] == f"題{N}" and order()[:3] == [("copy", "claude"), ("copy", "gpt"), ("copy", "claude")], (order(), d["error"])
    # 標題一樣的兩頁：照順序沿用，內容不能互蓋；舊紀錄（沒有 fix、一個人名）停在意見沒改完：接著改
    s = engine._session(U, d["id"]); doc = s.data["code"]["doc"]; doc.update(deck={"title": "t", "subtitle": "", "pages": [{"title": "同", "points": [x], "text": "", "image": ""} for x in "ab"]}, todo=[], design=None)
    s.doc_write({"plan": ["同", "新", "同"], "pages": [{"n": 2, "points": ["c"]}]}); assert [p["points"] for p in doc["deck"]["pages"]] == [["a"], ["c"], ["b"]] and not doc["todo"]
    doc.pop("fix"); doc["roles"] = {j: "claude" for j in doc["roles"]}; assert s.doc_who("copy") == ["claude"]; s.data["messages"].append({"agent": "gpt", "kind": "review", "approve": False, "issues": ["【文案】錯字"], "body": ""}); assert "錯字" in engine._continue_task(s, "")
    mode.clear()
    # 兩個人排版：前一個人有一頁一直不合格，只重做那一頁；不能連另一個人的頁一起要、一起用內建版型頂替
    asks = []
    def halves(k, p):
        m = nums(p, "這次只排第") if k == 1 or "上次的輸出有問題" not in p else nums(p, "pages 只寫第"); asks.append(m); assert k == 1 or not re.search(r"只排第 [\d、]*1[、 ]", p.split("# 這次的任務")[1]), p[-900:]
        return J("排", {"style": "附檔問題", "cover": [{"title": True, "x": 8, "y": 30, "w": 80, "h": 20, "size": 50}, {"lead": True, "x": 8, "y": 55, "w": 80, "h": 10, "size": 22}] if k == 1 else [], "pages": [{"n": n, "items": [{"text": "沒有標題", "x": 5, "y": 20, "w": 40, "h": 40}] if n == 2 else "statement"} for n in m]})
    mode.update(layout=halves, copy=J("寫", {"title": "四頁", "subtitle": "副標題", "pages": [{"n": n, "title": f"題{n}", "points": [f"重點{n}"], "text": "", "image": ""} for n in range(1, 5)]}))
    i = new(("claude", "gpt", "gemini", "grok")); d = make(i, {"copy": ["gpt"], "layout": ["gemini", "claude"], "image": ["gpt"]}); looks = d["code"]["doc"]["design"]["pages"]
    assert asks == [[1, 2], [2], [2], [3, 4]] and [a for t, a in order() if t == "layout"] == ["gemini"] * 3 + ["claude"] and looks[0] == looks[2] == looks[3] == "statement" and looks[1] and looks[1] != "statement" and d["code"]["doc"]["design"].get("cover"), (asks, looks, d["error"])
    mode.clear()
    # 只做 Word：一般文件，不套用 App 風格，也不用排版的人；指定的字型和顏色照用
    mode["copy"] = lambda k, p: J("寫好", {**DECK, "font": "楷體", "accent": "AA0000"}) if "指定" in p.split("# 這次的任務")[1] else None
    i = new(("claude", "gpt")); d = make(i, {"copy": []}, kinds=["docx"]); c = d["code"]; x = lambda f: office.zipfile.ZipFile(os.path.join(c["folder"], c["doc"]["files"][0])).read(f).decode()
    assert [o[0] for o in order()] == ["copy", "image", "review", "review"] and "不要手繪風" in calls[1][3] and "FFFFFF" in calls[1][3] and "AA0000" in x("word/styles.xml") and "DFKai-SB" in x("word/styles.xml") and office._BG not in x("word/document.xml"), order()
    i = new(("claude", "gpt")); d = make(i, {"copy": []}); z = office.zipfile.ZipFile(os.path.join(d["code"]["folder"], [f for f in d["code"]["doc"]["files"] if f.endswith("docx")][0])).read("word/styles.xml").decode(); assert office._BG not in z and "不要手繪風" not in calls[-1][3]
    mode.clear()
    # 只做 Word：只改顏色也算有改；舊紀錄的深色底不沿用。整份重看排版時少給幾頁：不能照順序蓋掉排好的
    s = engine._session(U, i); doc = s.data["code"]["doc"]; doc.update(kinds=["docx"], todo=[], design={"bg": office._BG, "accent": office._MARK, "font": "楷體"}); n = len(doc["deck"]["pages"])
    s.doc_write({"accent": "C00000"}); assert doc["design"] == {**engine.PLAIN, "font": "楷體", "accent": "C00000"} and len(doc["deck"]["pages"]) == n
    doc.update(kinds=["pptx"], design={"pages": ["statement"] + [""] * (n - 1)})
    try: s.doc_lay({"pages": ["cards"]}, list(range(1, n + 1)), False); raise SystemExit("少給頁沒擋")
    except ValueError: assert doc["design"]["pages"][0] == "statement"
    assert "{DOC" not in "".join(c[2] + c[3] for c in calls)
    # 退出過的 AI：可以指定它排版；沒指定時先給沒退出的；製作途中退出的，送修正意見時會回來，帳號快用完的不回來
    lefts, keep = {}, engine.providers.refresh_left; engine.providers.refresh_left = lambda ais, *x, **k: {a: lefts.get(a, 80) for a in ais}
    def out(i, *ais): d = storage.load_debate(U["sub"], i); d["left"] = dict.fromkeys(ais, "超過 2 分鐘沒有回應"); storage.save_debate(U["sub"], d)
    i = new(("claude", "gpt", "gemini")); out(i, "gemini"); d = make(i, {"layout": ["gemini"]}); assert ("layout", "gemini") in order() and not d["left"] and d["code"]["status"] == "approved", (order(), d["left"], d["error"])
    out(i, "gemini"); calls.clear(); engine.feedback(U, i, "第 1 頁換版型"); d = wait(i); assert ("layout", "gemini") in order() and not d["left"], (order(), d["left"])
    lefts["gemini"] = 1; out(i, "gemini"); calls.clear(); engine.feedback(U, i, "第 1 頁換版型"); d = wait(i); assert "gemini" not in [o[1] for o in order()] and list(d["left"]) == ["gemini"], (order(), d["left"])
    i = new(("claude", "gpt", "gemini")); out(i, "gemini"); d = make(i, {"copy": []}); assert "gemini" not in [a for v in d["code"]["doc"]["roles"].values() for a in v]
    engine.providers.refresh_left = keep
    # 有附專案：討論完再做文件也看得到專案和統計，寫之前可以先看檔案；空著沒填的、前後頁重複的會被退回
    src = os.path.join(T, "proj"); os.makedirs(os.path.join(src, "app")); open(os.path.join(src, "app", "a.py"), "w", encoding="utf-8").write("SECRET_LIMIT = 42\n" * 200); open(os.path.join(src, "app", "b.js"), "w", encoding="utf-8").write("let a = 1;\n" * 100)
    bad = {"title": "t", "pages": [{"title": "一", "points": ["審查流程：先看有沒有錯字，再看數字對不對"], "text": ""}, {"title": "二", "points": ["審查流程：先看有沒有錯字，再看數字對不對。", "安全：【待補】", "甲｜乙"], "text": ""}]}
    good = {"title": "t", "pages": [bad["pages"][0], {"n": 2, "title": "二", "points": ["上限：程式裡寫的是 42，到了就停"], "text": ""}]}
    def reader(k, p): return "不用改" if "排版前先檢查" in p else J("", {"read": ["app/a.py:1-3"]}) if "SECRET_LIMIT" not in p else J("改好", {"pages": good["pages"][1:]}) if "審稿的意見" in p else J("寫好", bad)
    mode.update(copy=reader, layout=lambda k, p: "不用改" if "已經做過" in p else J("排", {"pages": ["cards", "cards"]})); calls.clear()
    i = engine.start(U, "介紹這個專案", src, [{"ai": a} for a in ("claude", "gpt")], {"clarify": False}); wait(i); calls.clear(); d = make(i, {"copy": ["claude"], "layout": ["claude"], "image": ["claude"]}, kinds=["pptx"]); m = [x for x in d["messages"] if x["kind"] == "doc" and x["job"] == "copy"]
    assert [o[0] for o in order()][:5] == ["copy", "copy", "copy", "layout", "review"] and "跟第 1 頁講的一樣" in calls[2][3] and "Python 76.0%" in calls[0][2] and "app\\a.py 3800" in calls[0][2] and "你要看的 app/a.py:1-3" in calls[1][3] and "檔案統計" not in calls[3][2] and "檔案統計" in calls[4][2], (order(), calls[0][2][:1500])
    assert m[0]["reads"] == ["app/a.py:1-3"] and any("1 個地方空著沒填" in c[3] and "跟第 1 頁講的一樣" in c[3] and "第 2 頁的表格排不出來" in c[3] for c in calls if c[0] == "copy") and "42" in d["code"]["doc"]["deck"]["pages"][1]["points"][0] and not any("還有問題沒改好" in x["body"] for x in d["messages"]), (m, d["error"], d["code"]["status"])
    mode["copy"] = lambda k, p: J("", {"read": ["app/a.py:1-3"]}); i = engine.start(U, "介紹這個專案", src, [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": False}); wait(i); calls.clear(); d = make(i, {"copy": ["claude"]}, kinds=["pptx"])   # 一直只要看檔案：不會沒完沒了
    assert len([1 for c in calls if c[0] == "copy"]) <= 4 and d["error"], (order(), d["error"]); mode.clear()
    # 內容和「想看檔案」一起交：直接用寫好的；附的檔案全都讀不到時也要讓 AI 知道
    mode["copy"] = J("寫好", {**good, "read": ["app/a.py"]}); s = engine.start(U, "介紹這個專案", src, [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": False, "files": [{"name": "照片.heic", "content": "", "skipped": "不支援這種檔案"}]}); wait(s); told = any("照片.heic" in c[2] + c[3] for c in calls); calls.clear(); d = make(s, {"copy": ["claude"]}, kinds=["pptx"])
    assert [c[0] for c in calls].count("copy") == 1 and d["code"]["doc"]["deck"]["pages"][0]["title"] == "一" and told, (order(), told, d["error"]); mode.clear()
    # 只有一個 AI：直接做得完，不自己審自己，也不能說「審查通過」
    calls.clear(); i = engine.start(U, "一個人做", "", [{"ai": "gpt"}], {"direct": {"kind": "doc", "kinds": ["pptx"], "roles": {}, "rounds": 1}}); d = wait(i)
    assert d["code"]["status"] == "solo" and order() == [("copy", "gpt"), ("layout", "gpt"), ("image", "gpt")] and "只有一個 AI" in d["phase"], (order(), d["error"], d["phase"])
    # 填了要做幾頁：第一次就寫錯張數，排版前就退回；一直不對會列出來；修正意見說要加頁，就不再照填的
    P = lambda n, words=200: J("寫", {"title": "頁數", "plan": [f"題{k}" for k in range(1, n + 1)], "pages": [{"n": k, "title": f"題{k}", "points": [f"重點{k}"], "text": "字" * words, "image": ""} for k in range(1, n + 1)]})
    mode["copy"] = lambda k, p: P(5 if k == 1 else 7); i = new(("claude", "gpt")); d = make(i, {"copy": ["claude"], "layout": ["claude"]}, kinds=["pptx"], pages={"pptx": "8", "docx": 3}); doc = d["code"]["doc"]
    assert doc["count"] == {"pptx": 8} and [o[0] for o in order()][:4] == ["copy", "copy", "same", "layout"] and "plan 要剛好 7 頁" in calls[0][3] and "這次是 5 頁" in calls[1][3] and len(doc["deck"]["pages"]) == 7 and d["code"]["status"] == "approved" and "剛好 8 張" in calls[-1][3] and any("簡報 8 張（含封面）" in m["body"] for m in d["messages"]), (order(), doc["count"], d["error"])
    mode["copy"] = lambda k, p: P(8); calls.clear(); engine.feedback(U, i, "最後加一頁問答"); d = wait(i); assert len(d["code"]["doc"]["deck"]["pages"]) == 8 and "指定要做幾頁" not in calls[0][3] and not any("還有問題" in m["body"] for m in d["messages"]), (order(), d["error"])
    mode["copy"] = lambda k, p: P(5); d = make(new(("claude", "gpt")), {"copy": ["claude"]}, kinds=["pptx"], pages={"pptx": 8}); assert any("還有問題沒改好" in m["body"] and "現在是 6 張" in m["body"] for m in d["messages"]) and d["code"]["doc"]["files"], d["error"]
    mode["copy"] = lambda k, p: P(6, 1550 if "Word 要大約 10 頁，現在" in p else 200); d = make(new(("claude", "gpt")), {"copy": ["claude"]}, kinds=["docx"], pages={"docx": 10}); assert "大約 8000 字" in calls[0][3] and [o[0] for o in order()].count("copy") == 2 and d["code"]["status"] == "fixed" and not any("還有問題" in m["body"] for m in d["messages"]), (order(), [m["body"][:200] for m in d["messages"]][-3:])
    s = engine._session(U, i); s.data["messages"] = []; s.data["code"].update({"from": 0}); s.data["code"]["doc"]["count"] = {"pptx": 8}
    for text, on in (("第 3 頁換成藍色", 1), ("第12頁文字太多", 1), ("第十二頁改標題", 1), ("改成 12 頁", 0), ("只要十頁", 0), ("刪掉第 3 頁", 0), ("整份縮短", 0), ("頁數減半", 0), ("內容太長了", 0), ("寫詳細一點", 0), ("標題換成藍色", 1)): s.data["messages"] = [{"kind": "feedback", "body": text}]; assert bool(s.doc_count()) == bool(on), text
    for pages in ({"pptx": 20, "docx": 2}, {"pptx": 3, "docx": 30}):
        try: engine.start_doc(U, new(), ["pptx", "docx"], {}, pages=pages); assert 0
        except ValueError as x: assert "Word 要填" in str(x)
    # Word 很長：每次只寫放得下的頁數，不會一次寫太多被截斷；沒填簡報張數時，告訴 AI 幾張才放得下
    long = lambda ns, **k: J("寫", {"title": "長", **k, "pages": [{"n": x, "title": f"題{x}", "points": [], "text": "字" * 2700, "image": ""} for x in ns]})
    mode["copy"] = lambda k, p: long(nums(p, "這次只寫第")) if "這次只寫第" in p else long([1, 2, 3], plan=[f"題{x}" for x in range(1, 13)])
    d = make(new(("claude", "gpt")), {"copy": ["claude"]}, kinds=["docx"], pages={"docx": 30}); cs = [c for c in calls if c[0] == "copy"]
    assert [nums(c[3], "這次只寫第") for c in cs[1:]] == [[4, 5, 6, 7], [8, 9, 10, 11], [12]] and "最多大約 8000 字" in cs[0][3] and d["code"]["status"] == "approved", ([c[3][-300:] for c in cs], d["error"])
    mode["copy"] = lambda k, p: P(5); make(new(("claude", "gpt")), {"copy": ["claude"]}, pages={"docx": 5}); assert "3～16 張" in calls[0][3] and "一次最多寫 12 頁" in calls[0][2]
    make(new(("claude", "gpt")), {"copy": ["claude"]}, pages={"pptx": 11, "docx": 30}); assert "一次最多寫 4 頁" in calls[0][2] and "大約 1800 字" in calls[0][3]
    mode.clear(); i = engine.start(U, "直接", "", [{"ai": "gpt"}, {"ai": "claude"}], {"direct": {"kind": "doc", "kinds": ["pptx"], "roles": {}, "rounds": 1, "pages": {"pptx": 3}}}); assert wait(i)["code"]["doc"]["count"] == {"pptx": 3}; j = engine.rerun(U, i); assert wait(j)["code"]["doc"]["count"] == {"pptx": 3}
    for bad in ("x", ["pptx"], {"pptx": "abc"}, {"pptx": {}}, {"pptx": -5}, {"pptx": 999}, None): d = make(new(("claude", "gpt")), {"copy": []}, kinds=["pptx"], pages=bad); assert d["code"]["doc"]["count"].get("pptx") in (None, 2, 60), (bad, d["code"]["doc"]["count"])
    mode.clear()
    try: engine.start(U, "x", "", [{"ai": "gpt"}], {}); assert 0
    except ValueError: pass
    print("PASS")
finally:
    shutil.rmtree(T, ignore_errors=True)
