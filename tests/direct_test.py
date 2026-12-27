"""直接製作（跳過討論）、Excel 檔、這次審查修好的問題。AI 都是假的。"""
import json, os, sys, tempfile, time, zipfile
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"]); sys.path.insert(0, r"C:\ciaude\AI討論\app")
import convert, engine as e, office, providers, sheets, storage, syntaxcheck
assert storage.APP_DIR.startswith(T); e.documents_dir = lambda: os.path.join(T, "docs")
providers.configured = lambda *a: True; providers.quota_left = lambda *a, **k: None
U = {"sub": "t", "email": "", "name": "t", "picture": ""}; calls = []; BOOK = {"title": "帳/本", "sheets": [
    {"name": "明細", "columns": [{"name": "日期", "kind": "date"}, {"name": "項目"}, {"name": "金額", "kind": "number"}, {"name": "占比", "kind": "percent"}],
     "rows": [["2026-01-05", "甲", "1,200", "=C2/SUM(C2:C3)"], ["2026/2/30", "乙<&>", 800.5, "25%"], ["合計", None, "=SUM(C2:C3)", None]]},
    {"name": "總表", "columns": [{"name": "合"}], "rows": [["='明細'!C4*2"]]}]}
def J(o, say="說明"): return f"{say}\n```json\n{json.dumps(o, ensure_ascii=False)}\n```"
def fake(ai, system, prompt, cfg, **k):
    t = "sheet" if "你負責表格" in system else "docrev" if "現在是審稿" in system else "review" if "程式碼審查" in system else "code" if "實際修改專案程式碼" in system else "other"
    calls.append((t, ai, system, prompt))
    return {"text": {"sheet": J(BOOK), "docrev": J({"approve": True, "issues": []}), "review": J({"approve": True, "issues": []}), "code": "寫好了\n<<<FILE a.py>>>\nx = 1\n<<<END>>>", "other": "?"}[t], "in": 5, "out": 5, "cost": 0}
providers.call = fake; e.Session.plan_data = lambda *a: False   # 要不要先查資料另外測（docdata_test）
def wait(i):
    end = time.time() + 30
    while (i in e._running or i in e._settling) and time.time() < end: time.sleep(.02)
    assert i not in e._running; return storage.load_debate("t", i)
def fails(f, word=""):
    try: f()
    except ValueError as x: assert word in str(x), x; return
    raise SystemExit("沒有擋下來：" + word)
P = [{"ai": "gpt"}, {"ai": "gemini"}]; F = os.path.join(T, "proj"); os.makedirs(F); count = lambda: len(storage.list_debates("t"))

# 直接寫程式：沒有討論，第一個呼叫就是寫程式；全部重跑也一樣；缺東西時不留下空紀錄
go = {"kind": "code", "writer": "gpt", "rounds": 2, "caps": {"gpt": {"tok": 50000}, "gemini": {"tok": 60000}}}
i = e.start(U, "寫一個小工具", F, P, {"direct": go, "web": True}); d = wait(i)
assert [c[:2] for c in calls] == [("code", "gpt"), ("review", "gemini")] and d["code"]["status"] == "approved" and d["stage"] == "code_done" and d["web"] is False, (calls, d["error"])
assert open(os.path.join(F, "a.py")).read().strip() == "x = 1" and "沒有先討論" in calls[0][3] and "寫一個小工具" in calls[0][2] and d["code"]["caps"]["gemini"]["tok"] == 60000 and d["code"]["review_rounds"] == 2
assert "寫好了" in convert.key_points(d) and "沒有先討論" not in convert.key_points(d)
calls.clear(); j = e.rerun(U, i); d = wait(j); assert j != i and calls[0][0] == "code" and d["direct"]["kind"] == "code"; n = count()
fails(lambda: e.start(U, "x", "", P, {"direct": go}), "資料夾"); fails(lambda: e.start(U, "x", F, P, {"direct": {**go, "writer": "grok"}}), "參與的 AI"); fails(lambda: e.start(U, "x", "", P, {"direct": {"kind": "doc", "kinds": []}}), "Excel")
open(os.path.join(F, "b.txt"), "w").write("new"); A = [{"name": "b.txt", "content": "old"}]
fails(lambda: e.start(U, "x", F, P, {"direct": go, "files": A}), "版本不一樣"); assert count() == n
assert wait(e.start(U, "x", F, P, {"direct": go, "files": A, "reload": True}))["files"][0]["content"] == "new"
e.feedback(U, i, "改一下"); assert wait(i)["code"]["status"] == "approved"; print("PASS direct code")

# 直接做 Excel：只需要做表格的人，其他人審稿
calls.clear(); i = e.start(U, "記帳表", "", P, {"direct": {"kind": "doc", "kinds": ["xlsx"], "roles": {"sheet": "gemini"}, "rounds": 1}}); d = wait(i)
assert [c[:2] for c in calls] == [("sheet", "gemini"), ("docrev", "gpt")] and d["code"]["status"] == "approved" and d["code"]["doc"]["files"] == ["帳 本.xlsx"], (d["error"], [c[:2] for c in calls])
assert "=SUM(C2:C3)" in calls[1][3] and "負責圖片" not in str(d["messages"]) and "SUMIF" in calls[0][2]
x = convert.to_text("a.xlsx", open(os.path.join(d["code"]["folder"], "帳 本.xlsx"), "rb").read())
assert "2\t2026-01-05\t甲\t1200\t=C2/SUM(C2:C3)" in x and "3\t2026/2/30\t乙<&>\t800.5\t25%" in x and "4\t合計\t\t=SUM(C2:C3)" in x and "='明細'!C4*2" in x, x
print("PASS direct excel")

# 公式：連到外面的、算到自己的、指到空格的都要擋
one = lambda f, name="表": sheets.clean({"sheets": [{"name": name, "columns": [{"name": "a", "kind": "number"}, {"name": "b"}], "rows": [[1, "x"], [f, "y"]]}]})
for f, why in (('=HYPERLINK("http://e")', "HYPERLINK"), ('=WEBSERVICE("http://e/"&A2)', "WEBSERVICE"), ("=cmd|'/C calc'!A0", ""), ("=SUM(A2:A3)", "自己"), ("=A9", "沒有資料"), ("=C2", "沒有資料"), ("=SUM(A:A)", "看不懂"), ("='別的'!A1", "不存在"), ("=[x.xlsx]表!A1", ""), ("=INDIRECT(\"A2\")", "INDIRECT"), ("=A2)", "看不懂"), ("='表'!A2&WEBSERVICE(A2)&\"x\"", "WEBSERVICE")): fails(lambda: one(f), why)
for f in ("=A2*2", "=IF(A2>0,\"有 http\",\"無\")", "=ROUND(SUM($A$2,3)/2,1)", "=表!A2", "=COUNTIF(B2:B3,\"x\")"): assert one(f)["sheets"][0]["rows"][1][0] == f
for bad in (None, {}, {"sheets": []}, {"sheets": [{"name": "a", "columns": [], "rows": []}]}, {"sheets": [1]}): fails(lambda: sheets.clean(bad))
b = sheets.clean({"sheets": [{"name": "a/b:*" + "長" * 40, "columns": [{"name": "x"}], "rows": [["1"]]}, {"name": "a/b:*" + "長" * 40, "columns": [{"name": "x", "kind": "number"}], "rows": [[float("inf")], [10 ** 16], [True]]}]})
assert len({s["name"] for s in b["sheets"]}) == 2 and all(len(s["name"]) <= 31 and not set("/:*") & set(s["name"]) for s in b["sheets"]) and b["sheets"][1]["rows"] == [["inf"], ["1" + "0" * 16], ["是"]]; print("PASS formulas")

# 審查修好的
assert e.decode(b"%PDF-1.7\nabc") is None and "已略過" in e.load_attachments([{"path": (lambda p: open(p, "wb").write(b"%PDF-1.7 abc") and p)(os.path.join(T, "a.pdf"))}])[0]["skipped"]
big = os.path.join(T, "big.html"); open(big, "w", encoding="utf-8").write("前<img src='data:image/png;base64," + "QUJD" * 250000 + "'>後"); a = e.load_attachments([{"path": big}])[0]; assert a["truncated"] and len(a["content"]) < 200
raw = b"\xef\xbb\xbf" + ("a" + "字" * 300000).encode(); assert "\ufffd" not in e.decode(raw[:e.FILE_CAP * 4], True) and "\ufffd" not in e.decode(raw[:e.FILE_CAP * 4 - 1], True)
rec = {"id": "0" * 12, "topic": "t", "created": 5, "messages": [], "participants": [{"ai": "gpt"}], "final": None}; assert "還沒有結論" in e.load_attachments([{"name": "x.json", "content": json.dumps(rec)}])[0]["skipped"]
old = {**storage.load_debate("t", i), "id": "c" * 12, "created": 5}; q = os.path.join(T, "o.json"); json.dump(e.portable(old), open(q, "w", encoding="utf-8")); assert e.import_file(U, q) is True and storage.list_debates("t")[0]["id"] == "c" * 12 and e.import_file(U, q) is False
W = 'xmlns:w="w"'; c = lambda s: f"<w:tc><w:p><w:r><w:t>{s}</w:t></w:r></w:p></w:tc>"
z = os.path.join(T, "f.docx"); zipfile.ZipFile(z, "w").writestr("word/document.xml", f"<w:document {W}><w:body><w:tbl><w:tr>{c('姓名')}<w:sdt><w:sdtContent>{c('王')}</w:sdtContent></w:sdt></w:tr></w:tbl></w:body></w:document>"); assert convert.to_text("f.docx", open(z, "rb").read()).endswith("姓名 | 王")
S = os.path.join(T, "syn"); os.makedirs(S)
for n, t in (("a.js", "#!/usr/bin/env node\nvar foo;\nfunction foo(){}\n"), ("b.cjs", "#!/usr/bin/env node\nif (1) return;\nvar z = 1;"), ("tsconfig.json", "{// 註解\n}"), ("bad.js", "let a = 1;\nlet a = 2;\n"), ("bad.cjs", "var a = ;"), ("bad.json", "{// x\n}")): open(os.path.join(S, n), "w", encoding="utf-8").write(t)
got = sorted({(x["path"], x["line"]) for x in syntaxcheck.check(S, sorted(os.listdir(S)))}); assert got == [("bad.cjs", 1), ("bad.js", 2), ("bad.json", 1)], got
k = office.clean_deck({"title": "a", "pages": [{"title": "t", "points": ["重點：" + "說" * 45] * 5}]}); assert office.clean_design({"pages": ["section"]}, k)["pages"] == ["cards"]; print("PASS review fixes")

F1 = os.path.join(T, "solo"); os.makedirs(F1); calls.clear(); d = wait(e.start(U, "一個人寫", F1, P[:1], {"direct": {"kind": "code", "writer": P[0]["ai"], "rounds": 2}})); assert d["code"]["status"] == "solo" and not any(m["kind"] == "review" for m in d["messages"]), (d["code"]["status"], d["error"]); print("PASS one AI")

# 第二次審查修好的
evil = """='a"b'!A2&WEBSERVICE(A2)&'a"b'!A2"""
for names in (('a"b', "a0b"), ("a0b", "x")): fails(lambda: sheets.clean({"sheets": [{"name": n, "columns": [{"name": "c"}, {"name": "d"}], "rows": [["1", evil]]} for n in names]}))
for good in ("=SUM(A2,)", "=IF(A2<>1,,2)", "=-A2^2%", "=IF(AND(A2>1,NOT(A2=2)),TRUE,FALSE)", "=ROUND(A2,1)&\" 元\"", "=YEAR(TODAY())"): one(good)
for bad in ("=SUM(A2:A2", "=A2+", "=()", "=A2)(", "=ROUND(A2)", "=SUM()", "=１+１", "=A2 3", "=A2**2", "=SUM(*A2)"): fails(lambda: one(bad))   # 寫進去的話，Excel 整份打不開
r = lambda rows, **k: sheets.clean({"sheets": [{"name": "s", "columns": [{"name": "a", "kind": "number"}, {"name": "b", "kind": "number"}], "rows": rows, **k}]})["sheets"][0]
assert len(r([[1, 2], [None, ""], [3, "=A2*2"], ["", ""]])["rows"]) == 3   # 中間的空白列要留著，公式才不會指到別列
assert r([["3,5", "1,234.5"], [10 ** 400, 1]])["rows"][0] == ["3,5", 1234.5] and r([[1, 1]], name="History")["name"] != "History" and all(len(s["name"].encode("utf-16-le")) <= 62 for s in sheets.clean({"sheets": [{"name": "😀" * 31, "columns": [{"name": "a"}], "rows": [["1"]]}] * 3})["sheets"])
b = sheets.clean({"sheets": [{"name": "日", "columns": [{"name": "d", "kind": "date"}], "rows": [["2024-02-30"], ["1890-01-01"], ["2024/2/9"]]}]}); assert b["sheets"][0]["rows"] == [["2024-02-30"], ["1890-01-01"], ["2024-02-09"]]
x = os.path.join(T, "d.xlsx"); sheets.xlsx(x, b); assert "2024-02-30\n" in convert.to_text("d.xlsx", open(x, "rb").read()) and convert.to_text("d.xlsx", open(x, "rb").read()).endswith("2024-02-09")
calls.clear(); wait(e.start(U, "介紹專案", F, P, {"direct": {"kind": "doc", "kinds": ["xlsx"], "roles": {"sheet": "gemini"}, "rounds": 1}})); assert all("a.py" in c[2] for c in calls), [c[:2] for c in calls]
s = lambda left, ais="abc": type("S", (), {"data": {"left": left}, "cfg": {}, "all_ais": lambda self: list(ais)})()
o = s({"b": "帳號快用完"}); providers.refresh_left = lambda a, *x, **k: dict.fromkeys(a, 1); e._seats(o, {"a"}, ["c"]); assert set(o.data["left"]) == {"c"}, o.data
e._busy["d" * 12] = 1; fails(lambda: e.delete(U, "d" * 12), "稍等"); e._busy.clear()
d = storage.load_debate("t", j); d["id"], d["folder"] = "e" * 12, ""; storage.save_debate("t", d); fails(lambda: e.rerun(U, "e" * 12), "匯入的"); print("PASS second review")
