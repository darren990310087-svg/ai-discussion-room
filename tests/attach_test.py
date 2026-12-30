# 中途附加：回答 AI 的問題、途中補充、修正意見，都跟提問時一樣能附檔案；還沒寫程式前也能加專案資料夾
import guard.sitecustomize  # noqa  單獨執行時也不碰真正的紀錄
import sys, os, time, json, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine as e, providers as p, storage
T = tempfile.mkdtemp(); p.configured = lambda *a: True; p.quota_left = lambda *a, **k: None
U = {"sub": "attachtest", "email": "", "name": "T", "picture": ""}; calls, hook, want = [], {}, {}
J = lambda o: "好\n```json\n" + json.dumps(o, ensure_ascii=False) + "\n```"
def fake(ai, system, prompt, cfg, **k):
    kind = next((v for w, v in (("追問階段", "more"), ("釐清需求", "ask"), ("會議書記", "sum"), ("關鍵項目", "list"), ("實際修改專案程式碼", "code"), ("程式碼審查", "review")) if w in system), "talk")
    calls.append((kind, ai, system + prompt)); n = sum(c[0] == kind for c in calls)
    if (kind, n) in hook: hook.pop((kind, n))()
    if want.get(kind): return {"text": J({"read": want.pop(kind)}), "in": 1, "out": 1, "cost": 0}
    return {"text": {"ask": J({"questions": [{"q": "規格是什麼？"}, {"q": "預算多少？"}]}), "more": J({"questions": []}), "list": J({"items": []}), "sum": "【答案】\n結論", "code": f"<<<FILE a.py>>>\nx = {n}\n<<<END>>>\n好",
                     "review": J({"approve": True, "issues": []}), "talk": J({"stance": "agree", "proposal": "同一個答案", "claims": []})}[kind], "in": 1, "out": 1, "cost": 0}
p.call = fake
def wait(i):
    end = time.time() + 30
    while i in e._running or i in e._settling: assert time.time() < end; time.sleep(.01)
    d = storage.load_debate("attachtest", i); assert not d["error"], d["error"]; return d
def ask(): calls.clear(); hook.clear(); d = wait(e.start(U, "題目", "", [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": True, "max_rounds": 3})); assert d["stage"] == "awaiting_user"; calls.clear(); return d["id"]
def no(f, word):
    try: f()
    except ValueError as x: assert word in str(x), x; return
    raise SystemExit("沒擋：" + word)
of = lambda k: [c[2] for c in calls if c[0] == k]
A = os.path.join(T, "規格.txt"); open(A, "w", encoding="utf-8").write("外殼要用不鏽鋼")
F = os.path.join(T, "proj"); os.makedirs(F); open(os.path.join(F, "CLAUDE.md"), "w", encoding="utf-8").write("變數一律用英文"); open(os.path.join(F, "a.py"), "w", encoding="utf-8").write("def hello_there():\n    return 1\n")

# 1 只附檔案、沒打字：算有回答，每個 AI 都看得到內容
i = ask(); no(lambda: e.answer(U, i, ["", ""], items=[{"path": A}, {"path": os.path.join(T, "沒有.txt")}]), "沒有.txt")
d = storage.load_debate("attachtest", i); assert d["stage"] == "awaiting_user" and not d["files"] and not calls   # 有一個讀不了：整個不送，還可以再答
e.answer(U, i, ["", "五萬"], items=[{"path": A}]); d = wait(i)
assert of("more") and len(of("talk")) >= 2 and all("外殼要用不鏽鋼" in c for c in of("more") + of("talk")) and [f["name"] for f in d["files"]] == ["規格.txt"]
assert "規格.txt" in d["answers"][0] and d["answers"][1] == "五萬" and "使用者未回答" not in of("talk")[0] and any(m["kind"] == "answers" and "📎 附加檔案：規格.txt" in m["body"] for m in d["messages"]); print("PASS answer with only a file")
i = ask(); e.answer(U, i, ["", ""]); d = wait(i); assert not of("more") and d["answers"] == ["", ""]; print("PASS nothing attached: same as before")
i = ask(); e.answer(U, i, None, True, [{"path": A}]); d = wait(i); assert not of("more") and d["files"] and all("外殼要用不鏽鋼" in c for c in of("talk")); print("PASS skip keeps the files")

# 2 專案資料夾：看得到程式、讀得到專案的規則
i = ask(); no(lambda: e.answer(U, i, [], folder=os.path.join(T, "不存在")), "找不到資料夾"); e.answer(U, i, [], folder=F); d = wait(i)
assert d["folder"] == F and {c[1] for c in calls if c[0] == "talk"} == {"claude", "gpt"} and all("hello_there" in c and "變數一律用英文" in c for c in of("talk")), of("talk")[0][-600:]
i = ask(); hook["talk", 1] = lambda: (e.say(U, i, "", [], F), no(lambda: e.say(U, i, "", [], F), "已經有這個資料夾")); e.answer(U, i, ["甲", "乙"]); d = wait(i); t = of("talk")
assert d["folder"] == F and "hello_there" not in t[0] and "hello_there" in t[-1] and len(t) > 2 and any(m["kind"] == "say" and "📁 附加專案資料夾：proj" in m["body"] for m in d["messages"]); print("PASS project folder")

# 3 修正意見附檔案：寫的人和審查的人都看得到，不會被資料夾裡的同名檔案換掉
e.start_coding(U, i, F, "gpt", 1, 100000); wait(i); calls.clear()
e.feedback(U, i, "照附件改", items=[{"name": "a.py", "content": "參考寫法 = 987"}]); d = wait(i)
assert of("code") and of("review") and all("參考寫法 = 987" in c for c in of("code") + of("review")) and any(m["kind"] == "feedback" and "📎" in m["body"] for m in d["messages"]); calls.clear(); e.feedback(U, i, "再改一次"); wait(i); assert of("code") and all("參考寫法 = 987" in c for c in of("code") + of("review")), "第二次提意見時，附的檔案被資料夾裡的同名檔案換掉了"
print("PASS feedback with a file")
no(lambda: e.feedback(U, i, "x", items=[{"name": f"{n}.txt", "content": "a"} for n in range(e.MAX_FILES)]), f"最多附加 {e.MAX_FILES} 個")

# 4 停下來之後按「繼續討論」：可以順便補充和附檔案，每個 AI 都要看過
i = wait(e.start(U, "題目", "", [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": False, "max_rounds": 3}))["id"]; calls.clear()
no(lambda: e.extend(U, i, {}, 2, text="x", items=[{"path": os.path.join(T, "沒有.txt")}]), "沒有.txt"); d = storage.load_debate("attachtest", i); assert d["stage"] == "done" and not calls and not any(m["kind"] == "say" for m in d["messages"])
e.extend(U, i, {}, 1, text="改成要防水", items=[{"path": A}], folder=F); d = wait(i); t = of("talk")
assert {c[1] for c in calls if c[0] == "talk"} == {"claude", "gpt"} and all("改成要防水" in c and "外殼要用不鏽鋼" in c and "變數一律用英文" in c for c in t) and "改成要防水" in of("sum")[-1] and d["stage"] == "done" and d["folder"] == F, len(t)
calls.clear(); e.extend(U, i, {}, 1); d = wait(i); assert of("talk") and sum(m["kind"] == "say" for m in d["messages"]) == 1; print("PASS continue with a note and a file")

# 5 已經有專案（或已經在寫程式）時再加資料夾：當成參考，看得到、查得到，但不會改
def put(d, n, t): os.makedirs(d, exist_ok=True); open(os.path.join(d, n), "w", encoding="utf-8").write(t); return d
R1 = put(os.path.join(T, "素材 一"), "重點.md", "# 重點\n" + "\n".join(f"第{n}點：毛利率 {n}.5%" for n in range(1, 60))); put(R1, "config.json", '{"password": "zQ7-x9Kp2"}'); put(R1, "a.py", "print('參考的')\n")
R2 = put(os.path.join(T, "別處", "素材 一"), "b.md", "第二份素材"); N1 = "參考資料夾-素材_一"; disk = lambda d: {n: open(os.path.join(d, n), encoding="utf-8").read() for n in os.listdir(d)}; was = disk(R1)
put(F, "a.py", "def hello_there():\n    return 1\n"); calls.clear(); want["talk"] = [f"{N1}/重點.md:50-51", f"{N1}/config.json", "a.py"]; e.extend(U, i, {}, 1, folder=R1); d = wait(i); t = of("talk")
assert d["folder"] == F and [r["name"] for r in d["refs"]] == [N1] and all(f"# {N1}（使用者附加" in c and "hello_there" in c for c in t) and any("📁 附加參考資料夾：素材 一（AI 只會看" in m["body"] for m in d["messages"])
got = next(c for c in t if "你要看的" in c); assert "50| 第49點" in got and "可能有密碼" in got and "zQ7-x9Kp2" not in "".join(c[2] for c in calls) and "1| def hello_there" in got, got[-900:]   # 只寫 a.py：看專案的，不是參考的
no(lambda: e.extend(U, i, {}, 1, folder=R1), "已經有這個資料夾"); print("PASS reference folder in a discussion")
e.start_coding(U, i, F, "gpt", 1, 100000); wait(i); calls.clear(); want["review"] = [f"{N1}/重點.md:3-4", f"{N1}/重點.md:?第7點"]; e.feedback(U, i, "照素材改", folder=R2); d = wait(i)
assert [r["name"] for r in d["refs"]] == [N1, N1 + "_2"] and "第二份素材" in of("code")[0] and "只有下面的節錄" in of("code")[0] and f"- {N1}_2/b.md" in of("review")[0] and f"{N1}/重點.md:8 第7點" in of("review")[1] and "3| 第2點" in of("review")[1] and disk(R1) == was and {x["path"] for x in d["code"]["changed"]} == {"a.py"}; print("PASS reference folder while coding, never written")
os.rename(R2, R2 + "x"); calls.clear(); e.feedback(U, i, "再改"); d = wait(i); assert "現在找不到這個資料夾" in of("code")[0] and any("找不到參考資料夾" in m["body"] for m in d["messages"]); os.rename(R2 + "x", R2)
e.feedback(U, i, "x", folder=put(os.path.join(T, "三"), "c.md", "c")); wait(i); no(lambda: e.feedback(U, i, "x", folder=T), "最多加 3 個")
assert "refs" not in e.portable(storage.load_debate("attachtest", i)); j = e.rerun(U, i); d = wait(j); assert len(d["refs"]) == 3 and d["folder"] == F
d = wait(e.start(U, "題目", "", [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": False, "max_rounds": 1, "refs": [{"name": "x", "path": R1}]})); assert d["refs"] == []; print("PASS missing, limit, rerun, export, no path from the page")

# 6 等使用者回答時也能暫停和停止
began = time.time(); i = ask(); no(lambda: e.pause(i, True), "已經停下來"); e.pause(i, True, U); d = storage.load_debate("attachtest", i); assert d["paused"] and d["stage"] == "awaiting_user"
e.answer(U, i, ["甲", "乙"]); time.sleep(1); assert not calls and e._running[i].data["paused"] and e._running[i].data["ran"][1] == 0; e.pause(i, False, U); d = wait(i); assert d["stage"] == "done" and of("talk") and not d["paused"] and d["ran"][0] < time.time() - began - .8, d["ran"]   # 暫停的那 1 秒不能算進去；跟實際時間比，電腦忙也不會誤判
i = ask(); e.pause(i, True, U); e.pause(i, False, U); e.answer(U, i, ["甲", "乙"]); wait(i); assert of("talk")
i = ask(); e.pause(i, True, U); e.stop(i, U); d = storage.load_debate("attachtest", i); assert (d["stage"], d["status"], d["paused"]) == ("done", "stopped", False) and not calls and i not in e._busy; no(lambda: e.answer(U, i, ["甲"]), "目前不需要"); no(lambda: e.stop(i, U), "已經停下來")
e.extend(U, i, {}, 1); d = wait(i); assert d["stage"] == "done" and {c[1] for c in calls if c[0] == "talk"} == {"claude", "gpt"}; print("PASS pause and stop while waiting for the user")

# 7 寫程式做完：可以打開專案資料夾，但不能指定檔案，也不會去執行檔案
P = tempfile.mkdtemp(); f = os.path.join(P, "a.exe"); open(f, "w").close(); d["code"] = {"folder": P}; storage.save_debate("attachtest", d); assert e.doc_file(U, i) == P
no(lambda: e.doc_file(U, i, "a.exe"), "找不到"); d["code"]["folder"] = f; storage.save_debate("attachtest", d); no(lambda: e.doc_file(U, i), "不見了"); print("PASS open the code folder")
