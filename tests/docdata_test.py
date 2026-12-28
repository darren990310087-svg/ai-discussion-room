"""做簡報、Word、Excel 之前，App 自己上網查、數有多少人用；沒打開上網時由 App 判斷要不要開。AI 和網頁都是假的。"""
import json, os, sys, tempfile, time, zipfile
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"]); sys.path.insert(0, r"C:\claude\AI討論\app")
import bulk, engine as e, office, providers, sheets, storage, websearch
assert storage.APP_DIR.startswith(T)
U = {"sub": "t", "email": "", "name": "t", "picture": ""}; e.documents_dir = lambda: T
providers.configured = lambda *a: True; providers.quota_left = lambda *a, **k: None; websearch.available = lambda: False
J = lambda o: f"說明\n```json\n{json.dumps(o, ensure_ascii=False)}\n```"
calls, state = [], {"web": False, "fill": 0}
URLS = [f"https://b{i}.net/p" for i in range(6)]
websearch.open_pages = lambda us: {u: ("配裝 冰槍 套裝 救世主 模組 寒爆 <月牙> 全能 =1+1 " + "字" * 600 + " 火槍 模組 燃燒", "") for u in us if u in URLS}
plan = {"official": [], "sets": [{"name": "guns", "title": "武器配裝", "from": "web", "about": "推薦", "fields": [["mod", "模組"], ["set", "套裝"]], "pick": ["mod", "set"], "names": ["冰槍", "火槍", *(f"槍{i}" for i in range(20))]},
                                 {"name": "food", "title": "食物", "from": "web", "fields": [["mod", "模組"]], "names": "guns"}, {"name": "all", "title": "全部圖鑑", "from": "web", "fields": [["mod", "模組"]], "names": []}]}
DECK = {"title": "配裝推薦", "subtitle": "", "pages": [{"n": 1, "title": "冰槍怎麼配", "points": ["模組：寒爆"], "text": "冰槍的說明", "image": ""}]}
SHEET = {"title": "配裝", "sheets": [{"name": "全部配裝", "data": "guns"}, {"name": "統計", "columns": [{"name": "幾把", "kind": "number"}], "rows": [["=COUNTA('全部配裝'!A2:A2)"]]}]}
def fake(ai, system, prompt, cfg, web=False, **k):
    ph = ("plan" if "要先準備哪些資料" in system else "copy" if "你負責文案" in system else "sheet" if "你負責表格" in system else "review" if "現在是審稿" in system else "weigh" if "像有經驗的人一樣選" in prompt else "site" if "哪些是這個主題的官方網站" in prompt else "same" if "(1)(2) 是不同的說法" in prompt
          else "pages" if "一頁就寫了很多筆" in prompt else "read" if "下面是 App 打開的網頁" in prompt else "collect" if "收集和核對資料" in system else "talk")
    calls.append((ph, ai, bool(web), prompt, system))
    row = lambda u: {"name": "冰槍", "source": u, "mod": ["寒爆", "全能"]}
    b = {"site": lambda: J({"official": []}), "same": lambda: J({"rows": []}), "plan": lambda: J(plan), "copy": lambda: J(DECK), "sheet": lambda: J(SHEET), "review": lambda: J({"approve": True, "issues": []}), "weigh": lambda: J({"rows": [{"id": i, "use": [1], "why": "最合理"} for i in range(1, 16)]}),
         "pages": lambda: J({"pages": URLS}), "read": lambda: J({"rows": [{"_set": "guns", "_page": n, "name": "冰槍", "_as": "冰槍", "set": ["救世主"], "mod": ["寒爆 <月牙>" if n % 2 else "寒爆", "全能"]} for n in range(1, prompt.count("# 網頁 ") + 1)]}), "collect": lambda: J({"rows": []}), "talk": lambda: J({"stance": "agree", "proposal": "推薦冰槍", **({"needs_web": True} if state["web"] and ai == "gpt" else {})})}[ph]()
    return {"text": b, "in": 1, "out": 1, "cost": 0}
providers.call = fake
def wait(i):
    end = time.time() + 60
    while (i in e._running or i in e._settling) and time.time() < end: time.sleep(.02)
    assert i not in e._running; return storage.load_debate("t", i)
def talk(topic, **o): calls.clear(); return e.start(U, topic, "", [{"ai": a} for a in ("gpt", "gemini")], {"clarify": False, "quota_mode": "tokens", "token_budget": 900000, **o})
def doc(i, *kinds): calls.clear(); e.start_doc(U, i, list(kinds), {}); return wait(i)
seen = lambda ph: [c for c in calls if c[0] == ph]
notes = lambda d: "\n".join(m["body"] for m in d["messages"] if m["agent"] == "system")

# 1 討論：沒打開上網，有 AI 說這題要查就打開這一場，不另外多問一次；說了不要上網、或本來就開著，就不用判斷
d = wait(talk("七日世界冰槍怎麼配最好")); assert all("needs_web" in c[4] for c in seen("talk")[:2]) and not d["web"] and not any(c[2] for c in seen("talk"))
state["web"] = True; i = talk("七日世界冰槍怎麼配最好", web_engine="ego"); d = wait(i); assert d["web"] and d["web_ok"] and d["web_engine"] == "builtin" and not any(c[2] for c in seen("talk")[:2]) and any(c[2] for c in seen("talk")) and notes(d).count("App 已經自己打開上網") == 1 and "ChatGPT 判斷" in notes(d), notes(d)
for topic, o in (("推薦配裝，不要上網", {}), ("推薦配裝", {"web": True}), ("推薦配裝", {"ask": False})): d = wait(talk(topic, **o)); assert not any("needs_web" in c[4] for c in seen("talk")) and d["web"] is bool(o.get("web")), (topic, o)
for t, no in (("不要上網", 1), ("請勿上網", 1), ("不能上網查", 1), ("能不能上網查", 0), ("要不要上網查", 0), ("可不可以上網查資料", 0), ("幫我上網查", 0)): assert bool(e.NO_WEB.search(t)) == bool(no), t
s = e.Session.from_data(U, d, storage.load_config()); s.data.update(topic="不要上網", ask=True); assert s.web_no(); s.data["messages"].append({"kind": "say", "agent": "user", "body": "還是上網查好了"}); assert not s.web_no(); print("PASS App decides web")

# 2 簡報：沒打開上網也會自己打開來查；最多 15 筆，沒列名稱的那組不查；有比例和理由，寫的和審的都看得到；不放網站用的資料檔
state["web"] = False; i = talk("比較六都人口"); assert not e.NEED_DATA.search("比較六都人口"); wait(i); d = doc(i, "docx"); c = d["code"]; assert not d["error"] and c["status"] == "approved", (d["error"], c["status"], notes(d))
assert [st["name"] for st in c["data"]] == ["guns", "food"] and all(len(st["names"]) == e.DOC_ROWS == 15 for st in c["data"]) and d["web_ok"] and not d["web"] and "App 已經自己打開上網" in notes(d) and "做文件之前" in notes(d), notes(d)
assert "這次的成品是Word" in seen("plan")[0][3] and "最多 15 個" in seen("plan")[0][3] and any(x[2] for x in seen("collect"))
for ph in ("copy", "review"): p = seen(ph)[-1][3]; assert "App 上網查好並核對過的資料" in p and "看到 6 份" in p and "寒爆 100% 的人用" in p and "救世主 100% 的人用" in p and "全部圖鑑" not in p, (ph, p[-1500:])
assert os.listdir(os.path.join(c["folder"], "app-data")) == ["核對結果.csv"] and not os.path.exists(e._data_file("t", c["folder"])) and calls.index(seen("copy")[0]) > calls.index(seen("read")[-1])
# 修正意見跟資料無關：不再查；寫的人不會被叫去改資料
plan["search"] = False; plan["sets"], old = [], plan["sets"]; calls.clear(); e.feedback(U, i, "標題改短"); d = wait(i); assert not any(x[2] for x in calls) and "有更新" not in seen("copy")[0][3] and d["code"]["status"] == "approved"
plan["sets"] = old; print("PASS doc collects by itself")

# 3 Excel：整份由 App 放，不用 AI 抄；網頁來的字不會變成公式；給 AI 看的只有前幾列
del plan["search"]; i = talk("推薦配裝"); wait(i); d = doc(i, "xlsx"); book = d["code"]["doc"]["sheets"]; assert not d["error"], d["error"]
assert "代號 guns" in seen("sheet")[0][3] and "第 2～2 列，欄位：A 名稱、B 模組、C 套裝、D 怎麼選的" in seen("sheet")[0][3] and book["sheets"][0]["data"] == "guns" and book["sheets"][0]["rows"][0][:2] == ["冰槍", "寒爆、全能"] and "看到 6 份" in book["sheets"][0]["rows"][0][3], book
x = zipfile.ZipFile(os.path.join(d["code"]["folder"], d["code"]["doc"]["files"][0])).read("xl/worksheets/sheet1.xml").decode(); assert "寒爆" in x and "<f>" not in x
st = {"name": "z", "fields": {"n": "數值", "t": "文字"}}; R = lambda n, a, b: {"name": n, "n": a, "t": b, "_why": {}, "_other": {}, "_maybe": ["t"], "_unsure": ["n"], "_source": "https://a.tw"}
w = sheets.whole(st, [R("甲", "1,250", "= =cmd()"), R("乙", "", "5%")] * 5); assert [x["kind"] for x in w["columns"][:3]] == ["text", "number", "text"] and w["rows"][0][2] == "cmd()" and w["rows"][0][5:] == ["文字", "數值", "https://a.tw"], w
b = sheets.clean({"sheets": [{"name": "一", "data": "z"}, {"name": "二", "data": "沒有", "columns": [{"name": "a"}], "rows": [["x"]]}]}, {"z": w}); assert b["sheets"][0]["rows"][0][1] == 1250 and len(b["sheets"][0]["rows"]) == 10 and "data" not in b["sheets"][1]
s = e.Session.from_data(U, d, storage.load_config()); s.data["code"]["doc"]["sheets"] = b; assert "共 10 列" in s.doc_sheets() and s.doc_sheets().count("cmd()") == 2; print("PASS excel whole set")

# 4 沿用：專案收集過、又跟這次有關的直接用，不重查，也不能蓋掉專案那一份；無關的不帶；說了不要上網還是用得到
F = os.path.join(T, "p"); os.mkdir(F); one = next(x for x in d["code"]["data"] if x["name"] == "guns"); far = {**one, "name": "far", "title": "氣象站", "names": ["臺中站"], "rows": {"臺中站": one["rows"]["冰槍"]}, "also": {}}
p = e._data_file("t", F); os.makedirs(os.path.dirname(p), exist_ok=True); json.dump({"at": 1.7e9, "site": True, "sets": [one, far]}, open(p, "w", encoding="utf-8")); was = open(p, "rb").read()
calls.clear(); i = e.start(U, "冰槍的推薦，不要上網", F, [{"ai": a} for a in ("gpt", "gemini")], {"clarify": False, "quota_mode": "tokens", "token_budget": 900000}); wait(i); d = doc(i, "docx")
assert "沿用" in notes(d) and [x["name"] for x in d["code"]["data"]] == ["guns"] and not seen("plan") and not any(x[2] for x in calls) and "看到 6 份" in seen("copy")[0][3] and open(p, "rb").read() == was and not d["web_ok"], notes(d)
print("PASS reuse")

# 5 AI 列的資料 App 收不下：說原因再問一次；還是不行要告訴使用者。安全檢查不肯回答的那一段跳過，不能整場停掉
good, bad, real, n = plan["sets"], [{"name": "guns", "title": "配裝", "from": "web", "fields": [["mod", "模組"]], "names": "weapons"}], fake, [0]; i = talk("推薦配裝"); wait(i)
def flaky(ai, system, prompt, cfg, **k):
    if "要先準備哪些資料" in system: plan["sets"] = good if "一組都沒收下" in prompt and n[0] else bad
    if "下面是 App 打開的網頁" in prompt and n[0] == 1: n[0] = 2; raise providers.RefusedError("safeguards flagged")
    return real(ai, system, prompt, cfg, **k)
providers.call = flaky; d = doc(i, "docx"); assert len(seen("plan")) == 2 and "兩次都沒有列清楚" in notes(d) and not d["code"]["data"] and not d["error"], notes(d)
n[0] = 1; i = talk("推薦配裝"); wait(i); d = doc(i, "docx"); assert n[0] == 2 and not d["error"] and len(seen("plan")) == 2 and d["code"]["data"][0]["names"] and seen("collect") and d["code"]["status"] == "approved" and "兩次都沒有列清楚" not in notes(d) and notes(d).count("安全檢查不肯回答") == 1, (d["error"], notes(d))
print("PASS plan retry, refusal")

# 6 同一個網站寫了新舊兩種人口，不能當成輸給別的網站：沒有爭議的面積還是要放進去（標待確認）；真的輸給別的網站才扣
W, O = "https://w.org/a", ["https://o1.net/a", "https://o2.net/a"]; N = [f"市{k}" for k in range(6)]
st = {"name": "c", "title": "市", "from": "web", "official": [], "fields": {"area": "面積", "pop": "人口"}, "names": N, "rows": {n: {"area": [[f"{k}71.5", W, "web"]], "pop": [[f"{k}500", W, "web"], [f"{k}900", W, "web"]]} for k, n in enumerate(N, 1)}}
g, met = bulk.grade(st); assert not met and all(bulk.HINT <= g[n]["area"][0][1] < bulk.PASS for n in N), (met, g)
for n in N: st["rows"][n]["pop"] = [["1", W, "web"], *(["99", o, "web"] for o in O)]
g, met = bulk.grade(st); assert met["w.org"] == (6, 0) and g[N[0]]["area"][0][1] < bulk.HINT
for n in N: st["rows"][n]["pop"] = [["500", W, "web"], ["900", W, "web"], ["900", O[0], "web"]]   # 新的跟別的網站一致，舊的不一致：算對
g, met = bulk.grade(st); assert met == {"w.org": (6, 6), "o1.net": (6, 6)} and all(bulk.HINT <= g[n]["area"][0][1] < bulk.PASS and g[n]["pop"][0][0] == "900" for n in N), (met, g[N[0]]); print("PASS self clash")

# 7 同一件事的不同寫法不算矛盾；親眼看到的不能被「那一頁其實沒寫」的說法拉到留空，真的有別的網站寫不同才留空
for a, b, yes in (("271.80", "271.7997", 1), ("2,052.57", "2,052.5667 平方公里", 1), ("271.81", "271.7997", 0), ("2", "2.4", 0), ("2.4", "2.41", 0), ("15.5%", "15.52 秒", 0), ("2026年11月", "民國115年11月底", 1), ("2026年11月 / 民國115年11月", "2026年11月", 1), ("2026年11月", "2026-11", 1), ("2026-11", "2020-11", 0), ("2026年11月", "115年10月底", 0), ("2026年11月開服", "2026年11月", 0)):
    assert bulk.same(a, b) == bulk.same(b, a) == bool(yes) and bulk.clash(a, b) == (not yes), (a, b)
one = lambda kind: bulk.grade({"name": "c", "title": "市", "from": "web", "official": [], "fields": {"pop": "人口"}, "names": ["甲"], "rows": {"甲": {"pop": [["2,417,792", W, "web"], ["2,418,066", O[0], kind]]}}})[0]["甲"]["pop"][0]
assert one("weak")[:2] == ("2,417,792", bulk.HINT) and one("web")[1] < bulk.HINT; print("PASS same thing, unseen rival")

# 8 AI 說「官網寫的」、App 打開官網卻找不到：不給選，以前選過的也不算；「人」這種單位拿掉存成數字，單位混在一起的照原樣
st = {"name": "c", "title": "市", "from": "web", "official": ["gov.tw"], "fields": {"pop": "人口"}, "names": ["甲"], "rows": {"甲": {"pop": [["2,417,792", W, "web"], ["2,688,140", O[0], "web"], ["2,485,387 人", "https://gov.tw/", "weak"]]}}}
(_, _, use, say), = bulk.weigh(st); assert sorted(use) == ["2,417,792", "2,688,140"] and "gov.tw" not in say, (use, say)
st["chose"] = {"甲": {"pop": {"use": ["2,485,387 人"], "sure": True, "n": 3, "why": "官方"}}}; assert bulk.grade(st)[0]["甲"]["pop"][0][0] != "2,485,387 人"
st["chose"]["甲"]["pop"]["use"] = ["2,417,792"]; assert bulk.grade(st)[0]["甲"]["pop"][0][:2] == ("2,417,792", bulk.HINT)
col = lambda t, *v: (lambda w: (w["columns"][1], [r[1] for r in w["rows"]]))(sheets.whole({"name": "z", "fields": {"n": t}}, [{"name": "a", "n": x, "_why": {}, "_other": {}, "_maybe": [], "_unsure": [], "_source": ""} for x in v]))
assert col("人口", "2,485,387 人", "2,417,792", "") == ({"name": "人口", "kind": "number"}, ["2,485,387", "2,417,792", ""]) and col("重量", "5 kg", "7.5kg") == ({"name": "重量（kg）", "kind": "number"}, ["5", "7.5"])
for v in (("5 kg", "5000"), ("5 kg", "3 g"), ("5%", "6%"), ("5～10 人", "3 人"), ("10 以上", "3")): assert col("重量", *v) == ({"name": "重量", "kind": "text"}, list(v)), v
print("PASS unseen not offered, numbers")

# 9 真的發生過：44 種食物都查到效果，只因為是英文就一個都沒放進網站。翻成中文再放；數字變了、沒翻的不收；原文留在核對結果
en = "Weakspot DMG +25% while Sanity is above 80%"; st = {"name": "food", "title": "食物", "about": "", "from": "web", "file": "", "official": [], "fields": {"effect": "效果"}, "names": ["甲", "乙"], "done": True, "listed": True, "at": 2, "rows": {"甲": {"effect": [[en, W, "web"]]}, "乙": {"effect": [["最大生命 +10%", W, "web"]]}}}
assert [r["name"] for r in bulk.table(st)] == ["乙"] and bulk.untold(st) == [("effect", en)]
for bad in ("弱點傷害 +20%，理智高於 80% 時", en, None, "弱點傷害提高"): assert not bulk.tell(st, "effect", en, bad) and bulk.untold(st), bad
s = e.Session.from_data(U, d, storage.load_config()); s.data["code"]["data"] = [st]; s.find_official = s.same_texts = lambda: None; s.spare = lambda part=1: ["gpt"]; s.save = lambda *x: None; asked = []
s.fan = lambda jobs, web=True: asked.append((len(jobs), web, jobs[0][1])) or [{"rows": [{"id": 1, "zh": "理智高於 80% 時，弱點傷害 +25%"}, {"id": 9, "zh": "多的 1"}, "x"]}]
s.weigh_data(); s.weigh_data(); assert len(asked) == 1 and asked[0][:2] == (1, False) and en in asked[0][2] and "最大生命" not in asked[0][2], asked
row = next(r for r in bulk.table(st) if r["name"] == "甲"); assert row["effect"] == "理智高於 80% 時，弱點傷害 +25%" and row["_maybe"] == ["effect"]
f = tempfile.mkdtemp(); bulk.report(f, [st]); assert f"理智高於 80% 時，弱點傷害 +25%（原文：{en}）" in open(os.path.join(f, bulk.DIR, "核對結果.csv"), encoding="utf-8-sig").read()
back = bulk.saved({"at": 1, "sets": [st]})["sets"][0]; assert next(r for r in bulk.table(back) if r["name"] == "甲")["effect"] == row["effect"]
print("PASS foreign text translated"); print("ALL OK")
