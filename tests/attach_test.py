# 中途附加：回答 AI 的問題、途中補充、修正意見，都跟提問時一樣能附檔案；還沒寫程式前也能加專案資料夾
import sys, os, time, json, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine as e, providers as p, storage
T = tempfile.mkdtemp(); p.configured = lambda *a: True; p.quota_left = lambda *a, **k: None
U = {"sub": "attachtest", "email": "", "name": "T", "picture": ""}; calls, hook = [], {}
J = lambda o: "好\n```json\n" + json.dumps(o, ensure_ascii=False) + "\n```"
def fake(ai, system, prompt, cfg, **k):
    kind = next((v for w, v in (("追問階段", "more"), ("釐清需求", "ask"), ("會議書記", "sum"), ("實際修改專案程式碼", "code"), ("程式碼審查", "review")) if w in system), "talk")
    calls.append((kind, ai, system + prompt)); n = sum(c[0] == kind for c in calls)
    if (kind, n) in hook: hook.pop((kind, n))()
    return {"text": {"ask": J({"questions": [{"q": "規格是什麼？"}, {"q": "預算多少？"}]}), "more": J({"questions": []}), "sum": "【答案】\n結論", "code": f"<<<FILE a.py>>>\nx = {n}\n<<<END>>>\n好",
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

# 2 專案資料夾：看得到程式、讀得到專案的規則；只能有一個
i = ask(); no(lambda: e.answer(U, i, [], folder=os.path.join(T, "不存在")), "找不到專案資料夾"); e.answer(U, i, [], folder=F); d = wait(i)
assert d["folder"] == F and {c[1] for c in calls if c[0] == "talk"} == {"claude", "gpt"} and all("hello_there" in c and "變數一律用英文" in c for c in of("talk")), of("talk")[0][-600:]
i = ask(); hook["talk", 1] = lambda: (e.say(U, i, "", [], F), no(lambda: e.say(U, i, "", [], T), "已經有資料夾")); e.answer(U, i, ["甲", "乙"]); d = wait(i); t = of("talk")
assert d["folder"] == F and "hello_there" not in t[0] and "hello_there" in t[-1] and len(t) > 2 and any(m["kind"] == "say" and "📁 附加專案資料夾：proj" in m["body"] for m in d["messages"]); print("PASS project folder")

# 3 修正意見附檔案：寫的人和審查的人都看得到，不會被資料夾裡的同名檔案換掉
e.start_coding(U, i, F, "gpt", 1, 100000); wait(i); calls.clear()
e.feedback(U, i, "照附件改", items=[{"name": "a.py", "content": "參考寫法 = 987"}]); d = wait(i)
assert of("code") and of("review") and all("參考寫法 = 987" in c for c in of("code") + of("review")) and any(m["kind"] == "feedback" and "📎" in m["body"] for m in d["messages"]); calls.clear(); e.feedback(U, i, "再改一次"); wait(i); assert of("code") and all("參考寫法 = 987" in c for c in of("code") + of("review")), "第二次提意見時，附的檔案被資料夾裡的同名檔案換掉了"
print("PASS feedback with a file")
no(lambda: e.feedback(U, i, "x", items=[{"name": f"{n}.txt", "content": "a"} for n in range(10)]), "最多附加 10 個")

# 4 停下來之後按「繼續討論」：可以順便補充和附檔案，每個 AI 都要看過
i = wait(e.start(U, "題目", "", [{"ai": "claude"}, {"ai": "gpt"}], {"clarify": False, "max_rounds": 3}))["id"]; calls.clear()
no(lambda: e.extend(U, i, {}, 2, text="x", items=[{"path": os.path.join(T, "沒有.txt")}]), "沒有.txt"); d = storage.load_debate("attachtest", i); assert d["stage"] == "done" and not calls and not any(m["kind"] == "say" for m in d["messages"])
e.extend(U, i, {}, 1, text="改成要防水", items=[{"path": A}], folder=F); d = wait(i); t = of("talk")
assert {c[1] for c in calls if c[0] == "talk"} == {"claude", "gpt"} and all("改成要防水" in c and "外殼要用不鏽鋼" in c and "變數一律用英文" in c for c in t) and "改成要防水" in of("sum")[-1] and d["stage"] == "done" and d["folder"] == F, len(t)
calls.clear(); e.extend(U, i, {}, 1); d = wait(i); assert of("talk") and sum(m["kind"] == "say" for m in d["messages"]) == 1; print("PASS continue with a note and a file")
