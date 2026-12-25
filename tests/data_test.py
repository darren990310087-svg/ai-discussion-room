"""大批資料：證據算成百分比、官方也可能是錯的；表格一列都不能少；很大的附加檔整份看得到。AI 和網頁都是假的。"""
import csv, json, os, sys, tempfile, time
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"]); sys.path.insert(0, r"C:\ciaude\AI討論\app")
import bulk, engine as e, office, providers, sitecheck, storage, websearch
assert storage.APP_DIR.startswith(T)
U = {"sub": "t", "email": "", "name": "t", "picture": ""}
providers.configured = lambda *a: True; providers.quota_left = lambda *a, **k: None; sitecheck.check = lambda *a, **k: ([], [], [])

# 1 可信度：看證據強弱，同一個網站只算一次，官方贏不過夠強的反證
O, A, B = "https://www.game.com/w", "https://a.org/w", "https://b.net/w"
S = lambda *ev: [(v, p) for v, p, _ in bulk.score([list(x) for x in ev])]
assert S(("120", O, "official")) == [("120", 90)] and S(("120", A, "web")) == [("120", 75)] and S(("120", A, "web"), ("120", B, "web")) == [("120", 90)]
assert S(("120", A, "web"), ("120", A + "/2", "web")) == [("120", 75)], "同一個網站算了兩次"
assert S(("120", O, "official"), ("150", A, "web")) == [("120", 69), ("150", 23)]
assert S(("120", O, "official"), ("150", A, "web"), ("150", B, "web"), ("150", "", "given")) == [("150", 84), ("120", 14)]
assert not bulk.is_official("https://notgame.com/x", ["game.com"]) and bulk.is_official("https://wiki.game.com/x", ["game.com"])
st = {"name": "w", "title": "武器", "from": "web", "fields": {"atk": "攻擊"}, "names": ["甲"], "rows": {}, "official": []}
for v, u, k in (("120", O, "official"), ("150", A, "web"), ("150", B, "web"), ("150", "", "given")): bulk.add(st, "甲", "atk", v, u, k)
assert bulk.wrong_official(st, "甲", "atk") == "120" and bulk.count(st) == (1, 0, 1); bulk.add(st, "甲", "atk", "未確認", A, "web"); assert len(st["rows"]["甲"]["atk"]) == 4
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
    ph = "plan" if "要先準備哪些資料" in system else "names" if "找出全部的名稱" in prompt else "fill" if "收集和核對資料" in system and "要查：" in prompt else "official" if "先找官方的原始資料" in prompt else "again" if "只查這些欄位" in prompt else "text" if "收集和核對資料" in system else "write" if "實際修改" in system else "review"
    calls.append((ph, ai, bool(web), prompt, system))
    row = lambda n, u, d="", s="": {"name": n, "source": u, "def": d, "set": s}
    b = {"plan": lambda: J(plan), "names": lambda: J({"names": ["頭盔", "靴子", "手套", "頭 盔"], "done": True, "official": ["https://www.game.com"]}),
         "fill": lambda: J({"rows": [row("頭盔", O, "50", "狼群"), row("靴子", O, "10", "熊王"), row("手套", A, "99", "鷹眼"), row("不存在", O, "1", "1")]}),
         "again": lambda: J({"rows": [row("手套", "", "88", ""), row("靴子", A, "12", "熊王")]}),
         "official": lambda: J({"rows": [row("手套", B, "", ""), row("手套", "https://c.io/x", "", "鷹眼")]}),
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
assert a["頭盔"]["def"] == "50" and a["頭盔"]["_trust"] == 90 and a["頭盔"]["_source"] == O and not a["頭盔"]["_unsure"]
assert a["手套"]["def"] == "" and "def" in a["手套"]["_unsure"], a["手套"]   # 三種說法都沒有根據：不能放進網站
assert ("again" in [c[0] for c in calls]) and ("official" in [c[0] for c in calls]) and [c[1] for c in calls if c[0] in ("fill", "again")][:2] == ["gpt", "gemini"]
again = next(c[3] for c in calls if c[0] == "again"); assert "99" not in again and "頭盔" not in again.split("只查這些欄位")[1]   # 不能先告訴第二個 AI 答案；沒疑問的不用再查
l = {x["name"]: x["job"] for x in data("lore")["rows"]}; assert l["小華"] == "醫生" and "編的人" not in l and l["阿明"] == "鐵匠", l
assert all(c[2] for c in calls if c[0] in ("names", "fill", "again", "official")) and not any(c[2] for c in calls if c[0] in ("text", "write", "review", "plan"))
rev = [c for c in calls if c[0] == "review"][-1][3]; assert "不用審查" in rev and "武器25000" not in rev and "app-data/mine.js" in rev.replace("\\", "/") and len(rev) < 90000, len(rev)   # 附加檔本身約 7 萬字
assert "window.APP_DATA" in next(c[3] for c in calls if c[0] == "write"); r = open(os.path.join(F, "app-data", "核對結果.csv"), encoding="utf-8-sig").read(); assert "未確認" in r and "90%" in r and "武器1" not in r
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
print("ALL OK")
