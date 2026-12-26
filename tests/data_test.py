"""大批資料：證據算成百分比、官方也可能是錯的；表格一列都不能少；很大的附加檔整份看得到。AI 和網頁都是假的。"""
import csv, json, os, sys, tempfile, time
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"]); sys.path.insert(0, r"C:\ciaude\AI討論\app")
import bulk, engine as e, office, providers, sitecheck, storage, websearch
assert storage.APP_DIR.startswith(T)
U = {"sub": "t", "email": "", "name": "t", "picture": ""}
providers.configured = lambda *a: True; providers.quota_left = lambda *a, **k: None; sitecheck.check = lambda *a, **k: ([], [], [])

# 1 可信度：看證據強弱，同一個網站只算一次，官方贏不過夠強的反證
O, A, B = "https://www.game.com/w", "https://a.org/w", "https://b.net/w"
def S(*ev):
    st = {"fields": {"x": "x"}, "names": ["n"], "rows": {"n": {"x": [list(x) for x in ev]}}, "official": []}
    return [(v, p) for v, p, *_ in bulk.grade(st)[0]["n"]["x"]]
top = lambda *ev: S(*ev)[0]
assert S(("120", O, "official")) == [("120", 90)] and S(("120", A, "web")) == [("120", 75)] and top(("120", A, "web"), ("120", B, "web"))[1] >= 90
assert S(("120", A, "web"), ("120", A + "/2", "web")) == [("120", 75)], "同一個網站算了兩次"
assert top(("120", O, "official"), ("150", A, "web"))[1] < 80
v, p = top(("120", O, "official"), ("150", A, "web"), ("150", B, "web"), ("150", "", "given")); assert v == "150" and p >= 80, (v, p)   # 官方輸給夠強的反證
long = "造成 120 點火焰傷害，並且讓敵人持續燃燒五秒鐘的時間"; assert S((long, A, "web"), (long, B, "web")) == [(long, 75)], "一字不差的長說明是抄的"
assert not bulk.is_official("https://notgame.com/x", ["game.com"]) and bulk.is_official("https://wiki.game.com/x", ["game.com"])
st = {"name": "w", "title": "武器", "from": "web", "fields": {"atk": "攻擊"}, "names": ["甲"], "rows": {}, "official": ["game.com"]}
for v, u, k in (("120", O, "official"), ("150", A, "web"), ("150", B, "web"), ("150", "", "given")): bulk.add(st, "甲", "atk", v, u, k)
assert bulk.count(st)[:4] == (1, 0, 0, 1) and bulk.count(st)[4][0] == ("game.com", 1, 0), bulk.count(st); bulk.add(st, "甲", "atk", "未確認", A, "web"); assert len(st["rows"]["甲"]["atk"]) == 4
# 強度照實際比對調整：跟別人常常不一致的官方，只有它一個來源的格子就不能再算數；一直都一致的會更可信
def many(wrong):
    st = {"fields": {"x": "x"}, "names": [f"n{k}" for k in range(31)], "rows": {}, "official": ["game.com"]}
    for k in range(30):
        bulk.add(st, f"n{k}", "x", str(100 + k), A, "web"); bulk.add(st, f"n{k}", "x", str(100 + k), B, "web"); bulk.add(st, f"n{k}", "x", str(900 + k if k < wrong else 100 + k), O, "official")
    bulk.add(st, "n30", "x", "555", O, "official"); return st, bulk.grade(st)
good, bad = many(0), many(15); assert good[1][0]["n30"]["x"][0][1] > 90 and bad[1][0]["n30"]["x"][0][1] < 80 and bad[1][1]["game.com"] == (30, 15) and "n30" in bulk.doubts(bad[0], ["n30"]), (good[1][0]["n30"], bad[1][0]["n30"], bad[1][1])
# 討論：AI 只標證據，App 算
r = bulk.rate("B [[網站 a.org、網站 b.net、實測｜官方 game.com]]；C [[網站 a.org、網站 www.a.org]]；D [[官方]]；code [[1, 2]] [[官方說]]")
assert "可信度 84%" in r and "可信度 75%" in r and "可信度 90%" in r and "code [[1, 2]] [[官方說]]" in r and bulk.rate(r) == r, r
import rules
assert "[[" not in bulk.rate(rules.BUILTIN["資料比對審核規則"].split("例：B")[1]).replace("[[支持", ""), "規則裡的範例 App 要看得懂"
near = bulk.near; page = "首頁 武器 烈焰步槍 攻擊力 1,250 暴擊 15% " + "x" * 2000 + " 寒冰弓 攻擊力 900"
assert near(page, "烈焰步槍", "1250") and near(page, "烈焰步槍", "15%") and not near(page, "烈焰步槍", "900") and not near(page, "烈焰步槍", "125") and not near(page, "烈焰步槍", "5") and near(page, "寒冰弓", "900")
assert bulk.same("1,250", "1250") and not bulk.same("120", "150") and bulk.same("造成 120 點火焰傷害並點燃敵人", "對敵人造成 120 點火焰傷害，會點燃") and not bulk.same("造成 120 點火焰傷害並點燃敵人", "造成 150 點火焰傷害並點燃敵人"); print("PASS trust percent")

# 2 計畫檢查：代號不能亂取，檔案要真的有
P = lambda **k: {"name": "w", "title": "武器", "from": "web", "fields": [["atk", "攻擊"]], **k}
clean = lambda *x: [y["name"] for y in bulk.clean_plan({"sets": list(x)}, {"a.csv": "table", "b.txt": "text"})]
assert clean(P(), P(), P(name="__proto__"), P(name="../x"), P(name="t", **{"from": "table"}, file="a.csv"), P(name="no", **{"from": "table"}, file="c.csv"), P(name="n", **{"from": "text"}, file="a.csv"), P(name="e", fields=[])) == ["w", "t"]; print("PASS plan checked")

# 3 表格：整份、每一列；怪字元不能弄壞網頁用的檔案
rows = [["名稱", "攻擊", "說明"]] + [[f"武器{i}", str(i), '"引號",逗號\n換行</script>' if i == 7 else "好"] for i in range(30000)]
big = os.path.join(T, "武器.csv")
with open(big, "w", encoding="utf-8", newline="") as f: csv.writer(f).writerows(rows)
assert os.path.getsize(big) > e.FILE_CAP
[f] = e.load_attachments([{"path": big}], "t"); assert f["truncated"] and len(f["content"]) == e.FILE_CAP and len(f["big"]) == 32
assert len(bulk.tables("a.json", json.dumps([{"a": 1}] * 50))[0][1]) == 50 and bulk.tables("a.txt", "x,y\n1,2") == [] and bulk.tables("空.csv", "") == []
import sheets
book = sheets.clean({"title": "x", "sheets": [{"name": "一", "columns": [{"name": "名稱", "kind": "text"}, {"name": "值", "kind": "number"}], "rows": [["甲", 1], ["乙", 2]]}]})
x = os.path.join(T, "x.xlsx"); sheets.xlsx(x, book[0] if isinstance(book, tuple) else book)
[(t, r)] = bulk.tables("x.xlsx", "", open(x, "rb").read()); assert t == "一" and [list(v.values())[:2] for v in r[-2:]] == [["甲", "1"], ["乙", "2"]], (t, r); print("PASS tables read whole")

# 4 整場：表格全部進網站、上網查的逐格核對、有疑問的對官方；資料檔不送審
calls = []; J = lambda o: f"```json\n{json.dumps(o, ensure_ascii=False)}\n```"
plan = {"site": True, "official": ["game.com"], "sets": [P(name="mine", title="我的", **{"from": "table"}, file="武器.csv"), P(name="armor", title="護甲", fields=[["def", "防禦"], ["set", "套裝"]]), P(name="lore", title="人物", **{"from": "text"}, file="故事.txt", fields=[["job", "職業"]])]}
story = os.path.join(T, "故事.txt"); open(story, "w", encoding="utf-8").write("阿明 是 鐵匠。" + "填充文字。" * 9000 + "小華 是 醫生。")
web = {O: "官方 頭盔 防禦 50 套裝 狼群。 靴子 防禦 10 套裝 熊王", A: "頭盔 防禦 50 套裝 狼群。 靴子 防禦 12 套裝 熊王。 手套 防禦 77 套裝 鷹眼", B: "靴子 防禦 12 套裝 熊王"}
websearch.open_pages = lambda urls: {u: (web[u] + " " + "字" * 600, "") if u in web else None for u in urls}
def fake(ai, system, prompt, cfg, web=False, **k):
    ph = "plan" if "要先準備哪些資料" in system else "names" if "上網找出名稱" in prompt else "fill" if "收集和核對資料" in system and "要查：" in prompt else "audit" if "目前只有一個來源" in prompt else "official" if "先找官方的原始資料" in prompt else "again" if "只查這些欄位" in prompt else "text" if "收集和核對資料" in system else "write" if "實際修改" in system else "review"
    calls.append((ph, ai, bool(web), prompt, system))
    row = lambda n, u, d="", s="": {"name": n, "source": u, "def": d, "set": s}
    b = {"plan": lambda: J(plan), "names": lambda: J({"names": ["頭盔", "靴子", "手套", "頭 盔"], "done": True, "official": ["https://www.game.com"]}),
         "fill": lambda: J({"rows": [row("頭盔", O, "50", "狼群"), row("靴子", O, "10", "熊王"), row("手套", A, "99", "鷹眼"), row("不存在", O, "1", "1")]}),
         "again": lambda: J({"rows": [row("手套", "", "88", ""), row("靴子", A, "12", "熊王")]}),
         "official": lambda: J({"rows": [row("手套", B, "", ""), row("手套", "https://c.io/x", "", "鷹眼")]}),
         "audit": lambda: J({"rows": [row("頭盔", A, "50", ""), row("靴子", A, "12", "熊王")] if "頭盔" in prompt.split("只查")[1] else [row("靴子", A, "12", "熊王")]}),
         "text": lambda: J({"rows": [{"name": n, "job": j} for n, j in (("阿明", "鐵匠"), ("小華", "醫生"), ("編的人", "國王")) if n in prompt] + ([{"name": "阿明", "job": "國王"}] if "阿明" in prompt else [])}),
         "write": lambda: "<<<FILE index.html>>>\n<!DOCTYPE html><title>x</title><p>網站內容</p>\n<<<END>>>\n<<<FILE app-data/armor.js>>>\n壞掉\n<<<END>>>\n好\n" + J({"add": [], "done": []}), "review": lambda: J({"approve": True, "issues": []})}[ph]()
    return {"text": b, "in": 1, "out": 1, "cost": 0}
providers.call = fake; F = os.path.join(T, "p"); os.mkdir(F)
def wait(i):
    end = time.time() + 60
    while (i in e._running or i in e._settling) and time.time() < end: time.sleep(.02)
    assert i not in e._running; return storage.load_debate("t", i)
def go(folder, **o): calls.clear(); return e.start(U, "做一個遊戲圖鑑網站", folder, [{"ai": a} for a in ("gpt", "gemini")], {"direct": {"kind": "code", "writer": "gpt", "rounds": 1}, "quota_mode": "tokens", "token_budget": 900000, "files": e.load_attachments([{"path": big}, {"path": story}], "t"), "web": True, **o})
i = go(F); d = wait(i); assert d["code"]["status"] == "approved", (d["code"]["status"], d["error"], d["messages"][-3:])
def data(n, folder=F):
    t = open(os.path.join(folder, "app-data", n + ".js"), encoding="utf-8").read(); assert t.startswith(bulk.MARK), t[:50]
    return json.loads(t.split('"] = ', 1)[1].rstrip().rstrip(";"))
m = data("mine"); assert len(m["rows"]) == 30000 and m["rows"][29999] == {"名稱": "武器29999", "攻擊": "29999", "說明": "好"} and m["rows"][7]["說明"] == '"引號",逗號\n換行</script>'
a = {x["name"]: x for x in data("armor")["rows"]}; assert list(a) == ["頭盔", "靴子", "手套"], a
assert a["頭盔"]["def"] == "50" and a["頭盔"]["_trust"] >= 80 and a["頭盔"]["_source"] == O and not a["頭盔"]["_unsure"]
assert a["手套"]["def"] == "" and "def" in a["手套"]["_unsure"], a["手套"]   # 三種說法都沒有根據：不能放進網站
aud = [c for c in calls if c[0] == "audit"]; assert aud and "game.com" in aud[0][3] and "50" not in aud[0][3].split("只有一個來源")[1], "抽查不能先告訴它答案"
assert ("again" in [c[0] for c in calls]) and ("official" in [c[0] for c in calls]) and [c[1] for c in calls if c[0] in ("fill", "again")][:2] == ["gpt", "gemini"]
again = next(c[3] for c in calls if c[0] == "again"); assert "99" not in again and "頭盔" not in again.split("只查這些欄位")[1]   # 不能先告訴第二個 AI 答案；沒疑問的不用再查
l = {x["name"]: x["job"] for x in data("lore")["rows"]}; assert l["小華"] == "醫生" and "編的人" not in l and l["阿明"] == "鐵匠", l
assert all(c[2] for c in calls if c[0] in ("names", "fill", "again", "official")) and not any(c[2] for c in calls if c[0] in ("text", "write", "review", "plan"))
rev = [c for c in calls if c[0] == "review"][-1][3]; assert "不用審查" in rev and "武器25000" not in rev and "app-data/mine.js" in rev.replace("\\", "/") and len(rev) < 90000, len(rev)   # 附加檔本身約 7 萬字
assert "window.APP_DATA" in next(c[3] for c in calls if c[0] == "write"); r = open(os.path.join(F, "app-data", "核對結果.csv"), encoding="utf-8-sig").read(); assert "未確認" in r and "%" in r and "只有一個來源" in r and "武器1" not in r
n = sum(c[0] == "text" for c in calls); assert n == 2, n; print("PASS whole run")
assert bulk.report(F, [{"title": "=1+1", "name": "z", "from": "web", "names": ["甲"], "fields": {"a": "@x"}, "rows": {"甲": {"a": [["=cmd", A, "web"]]}}}]) and "'=cmd" in open(os.path.join(F, "app-data", "核對結果.csv"), encoding="utf-8-sig").read()
# 5 沒開上網：不查，也要說；還原會把資料檔一起拿掉；刪掉紀錄時存的大檔案也刪掉
F2 = os.path.join(T, "p2"); os.mkdir(F2); i2 = go(F2, web=False); d = wait(i2); assert not any(c[0] == "names" for c in calls) and any("沒有打開「上網查資料」" in x["body"] for x in d["messages"]) and open(os.path.join(F2, "app-data", "armor.js"), encoding="utf-8").read().strip() == "壞掉"   # 假的 AI 自己寫的，App 沒有寫
e.revert(U, i2); assert not os.path.exists(os.path.join(F2, "app-data", "mine.js"))
root = e._big_root("t"); mine = d["files"][0]["big"]; assert os.path.isdir(os.path.join(root, mine)); e.delete(U, i2); assert not os.path.exists(os.path.join(root, mine)) and not os.path.exists(os.path.join(root, mine + ".raw")); print("PASS no web, revert, delete")
# 6 很大的附加檔：後面的也搜尋得到、對得到原文；別人給的編號不能指到別的地方
s = e.Session.from_data(U, storage.load_debate("t", i), storage.load_config()); s.data["stage"] = "debate"; s.data["folder"] = ""
assert "武器29998" in e.read_project(s.where(), "?武器29998")[1] and "討論時可以搜尋" in s.background() and len(s.background()) < 90000
c, bad = s.gate("gpt", J({"proposal": "x", "claims": [{"text": "t", "source": "武器.csv", "quote": "武器29998,29998"}, {"text": "u", "source": "武器.csv", "quote": "武器99999,99999"}]}), []); assert c[0]["ok"] and not c[1]["ok"], c
assert not s.big_dir({"name": "x", "big": "..\\..\\.."}) and not s.big_dir({"name": "x", "big": "C:\\Windows"}) and "big" not in json.dumps(e.portable(s.data)["files"]); print("PASS big attachment")
# 7 討論：AI 標的證據換成 App 算的百分比
s.data["stage"] = "debate"; providers.call = lambda *a, **k: {"text": "A 是 5 [[官方 x.com｜網站 y.com]]", "in": 1, "out": 1, "cost": 0}
assert "可信度 69%" in s.call("gpt", "", "")["text"]; print("PASS discussion percent")
# 8 額度不夠：每一組都要有查好的，不能只列名稱；要留額度給寫的和審查的；同一個資料夾下次可以沿用
F3 = os.path.join(T, "p3"); os.mkdir(F3); plan["sets"] = [P(name=n, title=n, fields=[["def", "防禦"]]) for n in ("aa", "bb", "cc")]; web[O] = " ".join(f"{s}{k}號 防禦 {k + 100}。" + "空" * 300 for s in ("aa", "bb", "cc") for k in range(200))
def lots(ai, system, prompt, cfg, **k):
    s = next((x for x in ("aa", "bb", "cc") if f"要收集：{x}" in prompt), "")
    cost = 20000 if "收集和核對" in system else 1
    if "上網找出名稱" in prompt:
        n = prompt.split("已經有的：")[1].count("號"); t = J({"names": [f"{s}{i}號" for i in range(n, n + 30)], "done": False})
    elif "收集和核對" in system:
        import re; t = J({"rows": [{"name": f"{s}{i}號", "source": O, "def": str(int(i) + 100)} for i in dict.fromkeys(re.findall(s + r"(\d+)號", prompt))]})
    else: return fake(ai, system, prompt, cfg, **k)
    calls.append(("get", ai, s, prompt, system)); return {"text": t, "in": cost, "out": 0, "cost": 0}
providers.call = lots; cap = {"token_budget": 400000, "files": [], "direct": {"kind": "code", "writer": "gpt", "rounds": 1, "caps": {a: {"tok": 400000} for a in ("gpt", "gemini")}}}
i3 = go(F3, **cap); d = wait(i3); c = d["code"]; got = {x["name"]: len(x["rows"]) for x in c["data"]}
assert c["status"] == "approved" and all(v >= 10 for v in got.values()) and not all(x["done"] for x in c["data"]), (c["status"], got, d["error"], c.get("by"))
assert c["by"]["gpt"] <= 400000 * .3 + 60000 and c["by"]["gemini"] <= 400000 * .5 + 60000, c["by"]
assert len(data("bb", F3)["rows"]) == got["bb"] and any("留給寫程式和審查" in x["body"] for x in d["messages"]) and "還在收集" in next(x[3] for x in calls if x[0] == "write")
try: go(F3, **cap); raise SystemExit("沒有先問要不要沿用")
except e.ReuseError as x: assert "aa" in str(x) and "筆" in str(x)
i4 = go(F3, reuse=True, **cap); d2 = wait(i4); more = {x["name"]: len(x["rows"]) for x in d2["code"]["data"]}
assert all(more[k] >= got[k] for k in got) and sum(more.values()) > sum(got.values()) and any("沿用" in x["body"] for x in d2["messages"]), (got, more)
assert not any("要查：" in x[3] and "aa0號、" in x[3].split("要查：")[1] for x in calls if x[0] == "get"), "查好的又重查"
F5 = os.path.join(T, "p5"); os.mkdir(F5); wait(go(F5, **cap)); os.remove(e._data_file("t", F5)); wait(go(F5, reuse=False, **cap)); print("PASS shared quota, reuse")
# 9 下載 → 另一台電腦匯入 → 附加「以前的討論」：收集的資料一起帶過去，網址不會壞；別人改壞的檔案不收
box = e.export(U, i3); V = {"sub": "v", "email": "", "name": "v", "picture": ""}; assert box["collected"]["sets"] and not box["code"]
box["collected"]["sets"][0]["rows"]["aa0號"]["def"] = [["100", O + "?a=1&b=2", "official"], ["<b>", "javascript:x", "official"], ["7", O, "騙人的"]]
pth = os.path.join(T, "box.json"); json.dump(box, open(pth, "w", encoding="utf-8"), ensure_ascii=False); assert e.import_file(V, pth) and not e.import_file(V, pth)
kept = storage.load_debate("v", i3)["collected"]["sets"]; assert kept[0]["rows"]["aa0號"]["def"] == [["100", O + "?a=1&b=2", "official"]], kept[0]["rows"]["aa0號"]
U, F6 = V, os.path.join(T, "p6"); os.mkdir(F6); old = e.load_attachments([{"debate": i3}], "v"); assert old[0]["debate"] == i3
try: go(F6, **{**cap, "files": old}); raise SystemExit("附加的討論有資料，沒有問要不要沿用")
except e.ReuseError: pass
i6 = go(F6, reuse=True, **{**cap, "files": old}); wait0 = time.time() + 60
while (i6 in e._running or i6 in e._settling) and time.time() < wait0: time.sleep(.02)
d6 = storage.load_debate("v", i6); assert not d6["error"] and all(len(x["rows"]) >= got[x["name"]] for x in d6["code"]["data"]) and "aa0號" in data("aa", F6)["rows"][0]["name"], d6["error"]
for bad in (None, {}, {"at": 1, "sets": [1]}, {"at": "x", "sets": kept}, {"at": 1, "sets": [{**kept[0], "name": "../x"}]}, {"at": 1, "sets": [{**kept[0], "rows": []}]}): assert bulk.saved(bad) is None, bad
print("PASS import, reuse")
# 10 使用者說附加檔要重新查證：舊檔只列名稱，數值全部上網查；AI 還是寫 text 也不行；使用者的回答要看得到
F7 = os.path.join(T, "p7"); os.mkdir(F7); note = os.path.join(T, "舊圖鑑.txt"); open(note, "w", encoding="utf-8").write("頭盔 防禦 999 套裝 舊的。" + "填充文字。" * 9000 + "靴子 防禦 888 套裝 舊的。")
plan.update(recheck=True, sets=[P(name="armor", title="護甲", **{"from": "text"}, file="舊圖鑑.txt", fields=[["def", "防禦"], ["set", "套裝"]])]); web[O] = "官方 頭盔 防禦 50 套裝 狼群。 靴子 防禦 10 套裝 熊王"
def re_do(ai, system, prompt, cfg, **k):
    if "列出這幾種東西的名稱" not in prompt: return fake(ai, system, prompt, cfg, **k)
    calls.append(("seed", ai, k.get("web"), prompt, system)); return {"text": J({"armor": [n for n in ("頭盔", "靴子") if n in prompt] + ["編的"]}), "in": 1, "out": 1, "cost": 0}
providers.call = re_do; U = {**U, "sub": "t"}; was_plan = e.Session.plan_data
def told(s, *a): s.data.update(questions=[{"q": "資料從哪來？"}, {"q": "空的？"}], answers=["原檔可以當線索，但每一項都要重新查證", ""]); return was_plan(s, *a)
e.Session.plan_data = told; d = wait(go(F7, reuse=False, files=e.load_attachments([{"path": note}, {"debate": i3}], "t"))); e.Session.plan_data = was_plan
ask = next(x[3] for x in calls if x[0] == "plan"); assert "每一項都要重新查證" in ask and "空的？" not in ask and "# 附加的以前的討論\n（這是 " in ask
[st] = d["code"]["data"]; assert not d["error"] and st["from"] == "web" and st["file"] == "" and st["names"][:2] == ["頭盔", "靴子"] and "編的" not in st["names"], (d["error"], st)
assert sum(x[0] == "seed" for x in calls) == 2 and not any(x[0] == "text" for x in calls) and not any("999" in x[3] or "888" in x[3] for x in calls if x[0] in ("fill", "again", "official", "audit"))
got = {x["name"]: x for x in data("armor", F7)["rows"]}; assert got["頭盔"]["def"] == "50" and "999" not in json.dumps(got) and "888" not in json.dumps(got) and any("內容全部重新查" in x["body"] for x in d["messages"]), got
F8 = os.path.join(T, "p8"); os.mkdir(F8); plan["sets"] = []; d = wait(go(F8, files=[])); assert any("沒有先上網收集" in x["body"] for x in d["messages"])   # 不能默默跳過
print("PASS attached file rechecked")
print("ALL OK")
