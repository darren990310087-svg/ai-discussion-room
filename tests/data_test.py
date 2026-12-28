"""大批資料：證據算成百分比、官方也可能是錯的；表格一列都不能少；很大的附加檔整份看得到。AI 和網頁都是假的。"""
import csv, json, os, sys, tempfile, time
T = tempfile.mkdtemp(); os.environ["APPDATA"] = os.path.join(T, "ad"); os.makedirs(os.environ["APPDATA"]); sys.path.insert(0, r"C:\ciaude\AI討論\app")
import bulk, engine as e, office, providers, sitecheck, storage, websearch
assert storage.APP_DIR.startswith(T)
U = {"sub": "t", "email": "", "name": "t", "picture": ""}
providers.configured = lambda *a: True; providers.quota_left = lambda *a, **k: None; sitecheck.check = lambda *a, **k: ([], [], [], [])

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
# 1b 真的發生過：查到了卻全部不採用。繁簡、省幾個字都要對得到；數字不對、接到別的句子上不行
pg = "M700-绝响 配裝 命中弱點必觸發碎彈併疊 1 層【殘響】（最多 4 層），滿層尾彈傷害 +20% 且額外觸發 4 次；暴擊率 +16%、攻擊力 +50%"
assert near(pg, "SN700（M700）－絕響", "命中弱點必觸發碎彈併疊 1 層殘響（最多 4 層）；滿層尾彈傷害 +20%") and not near(pg, "SN700（M700）－絕響", "命中弱點必觸發碎彈併疊 1 層殘響（最多 4 層）；滿層尾彈傷害 +30%")
assert not near(pg, "絕響", "攻擊力 +16%，暴擊率 +50%，滿層尾彈傷害") and not near(pg, "AWS－絕響", "暴擊率 +16%") and bulk.key("堡壘") == bulk.key("堡垒") != bulk.key("堡主") and bulk.key("a\0b") and bulk.key("") == ""
assert not bulk.clash("命中弱點必定觸發碎彈，最多疊加 4 層", "槍械命中時有 40% 機率觸發碎彈，換彈會清空") and bulk.clash("造成 120 點火焰傷害並點燃敵人", "造成 150 點火焰傷害並點燃敵人") and bulk.clash("120", "150")
assert [p for _, p in S(("命中弱點必定觸發碎彈，最多疊加 4 層", A, "web"), ("槍械命中時有 40% 機率觸發碎彈，換彈會清空", B, "web"))] == [75, 75], "寫法不同不是互相矛盾"
m = {"fields": {"x": "x"}, "names": ["絕響", "SN700（M700）－絕響", "P90－全息共振", "P90（PDW90）－全息共振", "台北－車站", "高雄－車站", "車站", "AK-47", "M-47"], "rows": {"絕響": {"x": [["1", A, "web"]]}, "SN700（M700）－絕響": {"x": [["1", B, "web"]]}}, "official": [], "at": 0}
bulk.merge(m); assert m["names"] == ["絕響", "P90（PDW90）－全息共振", "台北－車站", "高雄－車站", "車站", "AK-47", "M-47"] or m["names"][1] == "P90－全息共振" and len(m["names"]) == 7, m["names"]
assert len(m["rows"]["絕響"]["x"]) == 2 and bulk.find_name(m["names"], "M700-絕響") == "絕響" and bulk.find_name(m["names"], "台中－車站") == "車站" and bulk.find_name(m["names"], "絕") == ""
ln = bulk.links('<a href="../a/">絕響 配裝</a><a href="/zh-tw/b/z">別的</a><a href="/en/b/a/">x</a><a href="//evil.com/b">絕響</a><a href="javascript:x">絕響</a><a href="/b/c/">無語言</a><a href="x.png">絕響</a>', "https://w.io/zh-tw/b/", {bulk.key("絕響")})
assert ln == (["https://w.io/zh-tw/a/"], ["https://w.io/zh-tw/b/z", "https://w.io/zh-tw/b/c/"]), ln
g = "https://vertexaisearch.cloud.google.com/grounding-api-redirect/ABC"; assert websearch.real(g) == "" and websearch.real(A) == A; websearch._moved[g] = A; assert websearch.real(g) == A
print("PASS real pages match")
# 1c 真的發生過（2026-12-26 用真的 AI 查八大行星）：講的一樣、寫法不同，被當成互相矛盾，16 格全部不採用
yes = [("51,118", "51,118 kilometers"), ("2", "two"), ("2", "Mars has two small moons, Phobos and Deimos"), ("0", "Mercury has no natural satellites."), ("0", "Mercury doesn't have moons."), ("0", "沒有衛星"), ("1", "only one moon"), ("2", "兩顆"), ("28", "28 known moons"), ("12,756", "7,926 miles (12,756 kilometers)"), ("115", "115 (as of 2026 [ update ] )"), ("5 秒", "5s"), ("1.50", "1.5"), ("50%", "+50%")]
no = [("5 km", "5 miles"), ("5 秒", "5 層"), ("5%", "5 秒"), ("1.5", "1.5萬"), ("5", "-5"), ("10", "10-20"), ("10", "100"), ("700", "M700"), ("5", "超過 5"), ("5", "5 或 6"), ("95", "115"), ("1", "0"), ("2", "Mercury has no moons"), ("步槍", "手槍"), ("3", "二十三個")]
assert all(bulk.same(a, b) and bulk.same(b, a) and not bulk.clash(a, b) for a, b in yes), [x for x in yes if not bulk.same(*x) or bulk.clash(*x)]
assert not any(bulk.same(a, b) or bulk.same(b, a) for a, b in no) and all(bulk.clash(a, b) for a, b in no), [x for x in no if bulk.same(*x) or not bulk.clash(*x)]
N, W, Z, I = "https://nssdc.gsfc.nasa.gov/f", "https://en.wikipedia.org/wiki/S", "https://zh.wikipedia.org/wiki/T", "https://science.nasa.gov/f"
real = S(("28 known moons", I, "web"), ("28", Z, "web"), ("28", N, "weak")); assert len(real) == 1 and real[0][0] == "28" and real[0][1] >= 90, real
real = S(("115 moons", I, "web"), ("95", Z, "web"), ("101", W, "web")); assert len(real) == 3 and real[0][1] < bulk.HINT, real   # 真的不一樣的還是不能放行
ln = bulk.links("".join(f'<a href="/wiki/{x}">x</a>' for x in ("Special:Random", "Wikipedia:About", "Help:%E9%A6%96", "Talk:Solar_System", "Main_Page", "Portal%3ANews", "Jupiter", "Category:Planets", "Contact_lens")), W, set()); assert ln[0] == [] and ln[1] == ["https://en.wikipedia.org/wiki/" + x for x in ("Jupiter", "Category:Planets", "Contact_lens")], ln
assert near("行星 直徑 衛星 木星 142,984 95 土星 120,536 274", "木星", "142,984") and near("木星 142,984 95 土星", "木星", "95") and not near("木星 142,984 95 土星", "木星", "98495")
[x] = bulk.clean_plan({"sets": [{"name": "planets", "from": "web", "fields": [["d", "直徑"], ["source_url", "來源網址"], ["how", "來源"]], "names": [["木星", "Jupiter", "岁星"], "土星", ["Jupiter"], 5, []]}, ]}, {})   # Jupiter 已經是木星；遊戲的「來源」是拿到的方法，要留
assert x["names"] == ["木星", "土星"] and x["listed"] and x["fixed"] and list(x["fields"]) == ["d", "how"] and bulk.known(x, "jupiter") == "木星" and bulk.known(x, "歲星") == "木星" and bulk.known(x, "Mars") == "", x
bulk.alias(x, "土星", "Jupiter"); bulk.alias(x, "土星", "Saturn"); assert bulk.aka(x, "土星") == ["土星", "Saturn"]; bulk.add(x, "木星", "d", "1", W, "web"); y = bulk.saved({"at": 1, "sets": [x]})["sets"][0]; assert bulk.known(y, "Saturn") == "土星"
[x] = bulk.clean_plan({"sets": [{"name": "guns", "from": "web", "file": "a.txt", "fields": [["d", "x"]], "names": ["M4"]}]}, {"a.txt": "text"}); assert x["names"] == [] and not x["listed"]
print("PASS same number, different words")
# 中英文、不同寫法的名稱併在一起：兩個 AI 都這樣說才算；基本款和特別款不會混在一起；拿掉的不會再加回來
def guns(**k): return {"names": ["絕響", "SN700", "SN700 - Finale", "SN700 Finale Customize", "沙鷹 大白鯊", "DE.50 - Jaws", "Finale 2"], "rows": {"絕響": {"crit": [["10%", A, "web"]]}, "SN700 - Finale": {"crit": [["10%", B, "web"]]}, "SN700": {"crit": [["2%", B, "web"]]}}, "fields": {"crit": "暴擊率"}, "official": [], "at": 3, **k}
one = {"same": [["絕響", "SN700 - Finale", "Zuexiang"], ["沙鷹 大白鯊", "DE.50 - Jaws"], ["SN700", "Finale 2"], "壞的", [1]], "drop": ["SN700 Finale Customize", "SN700"]}
two = {"same": [["SN700 - finale", "絕響", "Zuexiang"], ["DE.50 - Jaws", "沙鷹 大白鯊", "Desert Eagle Jaws"]], "drop": ["SN700 Finale Customize", 5]}
x = guns(); assert bulk.doubts(x, ["絕響"]); got = bulk.tidy(x, [one, two]); assert got == ([("絕響", "SN700 - Finale"), ("沙鷹 大白鯊", "DE.50 - Jaws")], ["SN700 Finale Customize"]), got
assert x["names"] == ["絕響", "SN700", "沙鷹 大白鯊", "Finale 2"] and x["at"] == 2 and not bulk.doubts(x, ["絕響"]) and len(x["rows"]["SN700"]["crit"]) == 1, x
assert bulk.known(x, "SN700 - Finale") == "絕響" == bulk.known(x, "Zuexiang") and bulk.known(x, "SN700") == "SN700" and not bulk.known(x, "Desert Eagle Jaws") and x["skip"] == [bulk.key("SN700 Finale Customize")], x
left = bulk.unsure(x, [one, two]); assert left == [["SN700", "Finale 2"], ["沙鷹 大白鯊", "Desert Eagle Jaws"]], left
y = json.loads(json.dumps(x)); assert bulk.tidy(y, [{"same": left}, {"same": [["Desert Eagle Jaws", "沙鷹 大白鯊"], ["絕響", "SN700"]]}]) == ([], []) and bulk.known(y, "Desert Eagle Jaws") == "沙鷹 大白鯊" and y["names"] == x["names"], y   # 上網查的只能決定有人提過的
y = json.loads(json.dumps(x)); assert bulk.tidy(y, [{"same": left}, {"same": [["SN700", "Finale 2"]]}])[0] == [("SN700", "Finale 2")] and bulk.unsure(guns(), []) == []
assert bulk.hints(guns()).splitlines()[:3] == ["絕響｜10%", "SN700｜2%", "SN700 - Finale｜10%"] and bulk.hints(guns()).endswith("\nFinale 2")
x = guns(fixed=True); assert bulk.tidy(x, [{"drop": ["SN700"]}]) == ([], []) and "SN700" in x["names"]; x = guns(); assert bulk.tidy(x, []) == bulk.tidy(x, [{}]) == bulk.tidy(x, [{"same": 1, "drop": 2}]) == ([], []) and x["names"] == guns()["names"]
assert not bulk.clash("Sniper Rifle", "狙擊槍") and bulk.clash("手槍", "步槍") and bulk.clash("Pistol", "Rifle") and bulk.clash("5 kg", "6 公斤") and bulk.clash("4%", "6%"); print("PASS names tidied")
# 分類欄位：語言不同的同一種類型要對得起來；AI 看法不同的、比較細的分類不能混；數字和說明不問
C = "https://c.org/x"; kinds = {"names": list("甲乙丙丁戊"), "fields": {"t": "類型", "n": "數字", "e": "說明"}, "official": [], "rows": {k: {"t": [[a, A, "web"], [b, B, "web"]], "n": [["5%", A, "web"], ["6%", B, "web"]], "e": [["命中之後有機會觸發爆炸，對周圍的敵人造成傷害" + k, A, "web"]]} for k, a, b in zip("甲乙丙丁戊", ("SMG", "SMG", "冲锋枪", "Rifle", "Rifle"), ("衝鋒槍", "冲锋枪", "SMG", "步槍", "栓動步槍"))}}
assert bulk.words(kinds, "n") == bulk.words(kinds, "e") == [] and not bulk.words({**kinds, "names": ["戊"]}, "t"); kinds["rows"]["甲"]["t"].append(["SMG", C, "web"]); kinds["rows"]["丁"]["t"].append(["Rifle", C, "web"]); v = bulk.words(kinds, "t"); assert v == ["SMG", "衝鋒槍", "冲锋枪", "Rifle", "步槍", "栓動步槍"], v
assert set(bulk.doubts(kinds, kinds["names"])["乙"]) == {"t", "n", "e"}; got = bulk.settle(kinds, "t", v, [{"same": [["衝鋒槍", "SMG", "冲锋枪", "編的"], ["步槍", "Rifle", "栓動步槍"]]}, {"same": [["SMG", "衝鋒槍"], ["Rifle", "步槍"], 5]}]); assert got == [("衝鋒槍", ["SMG", "冲锋枪"]), ("步槍", ["Rifle"])], got
c = bulk.grade(kinds)[0]; assert all(c[n]["t"][0][0] == "衝鋒槍" and c[n]["t"][0][1] >= bulk.PASS and c[n]["t"][0][3] > 1 for n in "甲乙丙") and c["丁"]["t"][0][0] == "步槍" and c["戊"]["t"][0][1] < bulk.PASS and c["甲"]["n"][0][1] < bulk.PASS, c
assert kinds["rows"]["乙"]["t"][0][0] == "SMG" and bulk.saved({"at": 1, "sets": [{**kinds, "name": "k", "title": "k", "listed": True}]})["sets"][0]["eq"] == kinds["eq"]; bulk.settle(kinds, "t", v, [{"same": 3}]); assert bulk.grade(kinds)[0]["乙"]["t"][0][1] < bulk.PASS; print("PASS same type, different words")
# 使用者看中文：日文、英文的說明只當參考，日文名稱不放；簡體轉成繁體；要原文的欄位、英文專有名詞、日文主題不受影響
JP, ZH, EN = "高確率でパワーサージが発動する ・効果をスタックできる", "命中后有30%概率触发电涌，范围内的敌人受到伤害", "Hits have a chance to trigger a power surge on the target"
gun = lambda **k: {"names": ["甲", "乙", "丙", "丁", "戊", "己", "猟銃"], "from": "web", "title": "武器", "fields": {"e": "特效說明", "o": "日文原名"}, "official": ["o.org"], "rows": {"甲": {"e": [[JP, "https://o.org/1", "official"], [ZH, A, "web"]], "o": [["パワーサージの銃", "https://o.org/1", "official"]]}, "乙": {"e": [[EN, "https://o.org/1", "official"]]}, "丙": {"o": [["Power Surge Mk II", "https://o.org/1", "official"]]}, "猟銃": {"e": [["命中時觸發電湧", "https://o.org/1", "official"]]}}, **k}
c = bulk.grade(gun())[0]; assert c["甲"]["e"][0][0] == ZH and c["甲"]["e"][1][0] == JP and c["甲"]["e"][1][1] < bulk.HINT > c["乙"]["e"][0][1] and c["丙"]["o"][0][1] >= bulk.PASS <= c["甲"]["o"][0][1], c
t = {r["name"]: r for r in bulk.table(gun())}; assert set(t) == {"甲", "丙"} and t["甲"]["e"] == "命中後有30%概率觸發電涌，範圍內的敵人受到傷害" and t["甲"]["o"] == "パワーサージの銃" and t["甲"]["_maybe"] == ["e"], t
assert "猟銃" in {r["name"] for r in bulk.table(gun(names=["甲", "猟銃"]))} and bulk.grade(gun(title="武器の一覧ですよ", fields={"e": "効果"}))[0]["甲"]["e"][0][0] == JP
assert bulk.trad("皇后发射之后并合并") == "皇后發射之後並合併" and bulk.trad("槍械命中后") == "槍械命中后" and bulk.trad("") == "" and bulk.trad("SMG 5%") == "SMG 5%"; print("PASS readable language")
# 每個欄位分開打分：數字都對，不代表只有它寫的說明也對；只寫關鍵字的不算反駁也不算說明；都同意的不會因為來源弱就倒扣；數字全同的中英文算同一段
FULL, OTHER = "命中時有30%機率觸發灼燒，持續8秒，最多疊加5層", "When a shot hits, 30% chance to trigger Burn for 8s, stacking up to 5 times"
many = {f"槍{i}": {"n": [[f"{i}%", "https://a.com/1", "web"], [f"{i}%", "https://b.com/1", "web"]]} for i in range(40, 80)}
st = {"names": [*many, "空殼"], "from": "web", "title": "武器", "fields": {"n": "暴擊率", "e": "特效說明", "x": "其他", "y": "類型"}, "official": [], "rows": {**many, "空殼": {"y": [["手槍", "https://b.com/1", "web"]]}}}
many["槍40"]["e"] = [[FULL, "https://a.com/1", "web"]]; many["槍41"]["e"] = [[OTHER, "https://b.com/1", "web"], [FULL, "https://a.com/1", "web"], ["灼燒", "https://c.com/1", "web"]]
c = bulk.grade(st)[0]; assert c["槍40"]["n"][0][1] >= bulk.PASS > c["槍40"]["e"][0][1] >= bulk.HINT and c["槍41"]["e"][0][0] == FULL and c["槍41"]["e"][0][3] == 2 and c["槍41"]["e"][0][1] >= bulk.PASS, c["槍41"]
assert not bulk.clash("灼燒", FULL + "，灼燒傷害提高10%，換彈速度提高20%") and bulk.clash("狙擊槍", "栓動狙擊槍") and not bulk.same(FULL.replace("5", "6"), OTHER) and "空殼" not in {r["name"] for r in bulk.table(st)}
low = {"a.com": .3, "b.com": .3}; one, two = (bulk._odds([("x", dict.fromkeys(k, "web"), [])], low)[0] for k in (["a.com"], ["a.com", "b.com"])); assert two >= one >= .5, (one, two)
# 每個名稱先各讀一頁，不同等級的排後面；沒寫到名稱的另外放
ln = bulk.links("".join(f'<a href="/g/{n}{i}">{n}（等級{i}）</a>' for n in ("絕響", "藍焰") for i in (1, 2)) + '<a href="/food">食物</a><a href="/other"><img src="/x-mp5.png">別的</a><a href="/pic"><img src="/x.png" alt="MP5">' + "<source srcset=/mp5>" * 200 + "</a>", "https://w.io/list", {"绝响", "蓝焰", "焰", "mp5"}); at = lambda *x: ["https://w.io" + i for i in x]
assert [bulk.urllib.parse.unquote(u) for u in ln[0]] == at("/g/絕響1", "/g/藍焰1", "/pic", "/g/絕響2", "/g/藍焰2") and ln[1] == at("/food", "/other"), ln; print("PASS field trust and reading order")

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
INDEX, COPY, TIDY, SPLIT = [], lambda p: [], {}, []
calls = []; J = lambda o: f"```json\n{json.dumps(o, ensure_ascii=False)}\n```"
plan = {"site": True, "official": ["game.com"], "sets": [P(name="mine", title="我的", **{"from": "table"}, file="武器.csv"), P(name="armor", title="護甲", fields=[["def", "防禦"], ["set", "套裝"]]), P(name="lore", title="人物", **{"from": "text"}, file="故事.txt", fields=[["job", "職業"]])]}
story = os.path.join(T, "故事.txt"); open(story, "w", encoding="utf-8").write("阿明 是 鐵匠。" + "填充文字。" * 9000 + "小華 是 醫生。")
web = {O: "官方 頭盔 防禦 50 套裝 狼群。 靴子 防禦 10 套裝 熊王", A: "頭盔 防禦 50 套裝 狼群。 靴子 防禦 12 套裝 熊王。 手套 防禦 77 套裝 鷹眼", B: "靴子 防禦 12 套裝 熊王"}
websearch.open_pages = lambda urls: {u: (web[u] + " " + "字" * 600, "") if u in web else None for u in urls}
def fake(ai, system, prompt, cfg, web=False, **k):
    ph = "site" if "哪些是這個主題的官方網站" in prompt else "same" if "(1)(2) 是不同的說法" in prompt else "pair" if "逐行判斷" in prompt else "weigh" if "像有經驗的人一樣選" in prompt else "ask" if "有的沒有這樣說" in prompt else "tidy" if "目前的名稱清單" in prompt else "pages" if "一頁就寫了很多筆" in prompt else "copy" if "下面是 App 打開的網頁" in prompt else "plan" if "要先準備哪些資料" in system else "names" if "上網找出名稱" in prompt else "fill" if "收集和核對資料" in system and "要查：" in prompt else "audit" if "目前只有一個來源" in prompt else "official" if "先找官方的原始資料" in prompt else "again" if "只查這些欄位" in prompt else "text" if "收集和核對資料" in system else "write" if "實際修改" in system else "review"
    calls.append((ph, ai, bool(web), prompt, system))
    row = lambda n, u, d="", s="": {"name": n, "source": u, "def": d, "set": s}
    b = {"site": lambda: J({"official": []}), "same": lambda: J({"rows": []}), "pair": lambda: J({"same": []}), "weigh": lambda: J({"rows": [{"id": k, "use": []} for k in range(1, 16)]}), "ask": lambda: J({"same": SPLIT}), "tidy": lambda: J({**TIDY, "same": [*TIDY.get("same", []), *(SPLIT if ai == "gpt" else [])]}), "pages": lambda: J({"pages": INDEX}), "copy": lambda: J({"rows": COPY(prompt)}), "plan": lambda: J(plan), "names": lambda: J({"names": ["頭盔", "靴子", "手套", "頭 盔"], "done": True, "official": ["https://www.game.com"]}),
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
def go(folder, more="", **o): calls.clear(); return e.start(U, "做一個遊戲圖鑑網站" + more, folder, [{"ai": a} for a in ("gpt", "gemini")], {"direct": {"kind": "code", "writer": "gpt", "rounds": 1}, "quota_mode": "tokens", "token_budget": 900000, "files": e.load_attachments([{"path": big}, {"path": story}], "t"), "web": True, **o})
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
# 5 說了不要上網：不查，也要說；還原會把資料檔一起拿掉；刪掉紀錄時存的大檔案也刪掉
F2 = os.path.join(T, "p2"); os.mkdir(F2); i2 = go(F2, "，不要上網", web=False); d = wait(i2); assert not any(c[0] == "names" for c in calls) and any("你說過不要上網" in x["body"] for x in d["messages"]) and open(os.path.join(F2, "app-data", "armor.js"), encoding="utf-8").read().strip() == "壞掉"   # 假的 AI 自己寫的，App 沒有寫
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
    elif "目前的名稱清單" in prompt: t, cost = J({}), 1
    elif "收集和核對" in system:
        import re; t = J({"rows": [{"name": f"{s}{i}號", "source": O, "def": str(int(i) + 100)} for i in dict.fromkeys(re.findall(s + r"(\d+)號", prompt))]})
    else: return fake(ai, system, prompt, cfg, **k)
    calls.append(("get", ai, s, prompt, system)); return {"text": t, "in": cost, "out": 0, "cost": 0}
providers.call = lots; cap = {"token_budget": 400000, "files": [], "direct": {"kind": "code", "writer": "gpt", "rounds": 1, "caps": {a: {"tok": 400000} for a in ("gpt", "gemini")}}}
i3 = go(F3, **cap); d = wait(i3); c = d["code"]; got = {x["name"]: len(x["rows"]) for x in c["data"]}
assert c["status"] == "approved" and all(v >= 10 for v in got.values()) and not all(x["done"] for x in c["data"]), (c["status"], got, d["error"], c.get("by"))
assert c["by"]["gpt"] <= 400000 * .3 + 60000 and c["by"]["gemini"] <= 400000 * .5 + 60000, c["by"]
assert len(data("bb", F3)["rows"]) == got["bb"] and any("留給寫程式和檢查" in x["body"] for x in d["messages"]) and "還在收集" in next(x[3] for x in calls if x[0] == "write")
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
assert not any(n in x[3] + x[4] for n in ("999", "888") for x in calls if x[0] in ("write", "review")) and "只能用來列名稱的檔案" in next(x[3] + x[4] for x in calls if x[0] == "write"), "舊檔的內容不能再送給寫和審的人"
assert sum(x[0] == "seed" for x in calls) == 2 and not any(x[0] == "text" for x in calls) and not any("999" in x[3] or "888" in x[3] for x in calls if x[0] in ("fill", "again", "official", "audit"))
got = {x["name"]: x for x in data("armor", F7)["rows"]}; assert got["頭盔"]["def"] == "50" and "999" not in json.dumps(got) and "888" not in json.dumps(got) and any("內容全部重新查" in x["body"] for x in d["messages"]), got
F8 = os.path.join(T, "p8"); os.mkdir(F8); plan["sets"] = []; d = wait(go(F8, files=[])); assert any("沒有先上網收集" in x["body"] for x in d["messages"])   # 不能默默跳過
print("PASS attached file rechecked")
# 11 整頁讀：一頁抄好幾組；斷線的過一下再試；清單上沒有的頁不花額度；一個來源的標「待確認」
F9 = os.path.join(T, "p9"); os.mkdir(F9); note2 = os.path.join(T, "名單.txt"); open(note2, "w", encoding="utf-8").write("頭盔、靴子、碎裂麵包")
plan.update(recheck=True, sets=[P(name="armor", title="護甲", **{"from": "web"}, file="名單.txt", fields=[["def", "防禦"]]), P(name="food", title="食物", **{"from": "web"}, file="名單.txt", fields=[["eff", "效果"]])])
W1, W2, W3 = "https://w.io/b/", "https://w.io/b/one", "https://w.io/b/none"; INDEX[:] = [W1]; tries, e.PAGE_REST = {}, .01
site = {W1: ("目錄 " + "字" * 600, '<a href="one">頭盔 配裝</a><a href="none">其他</a>'), W2: ("頭盔 防禦 50 說明。 碎裂麵包 槍械傷害提高 25% 持續三十分鐘。 新護甲 防禦 77 " + "字" * 600, ""), W3: ("跟這個無關 " + "字" * 600, "")}
def flaky(urls):
    for u in urls: tries[u] = tries.get(u, 0) + 1
    return {u: None if u == W2 and tries[u] < 3 else site.get(u) for u in urls}
old_open, websearch.open_pages = websearch.open_pages, flaky
COPY = lambda p: [{"_set": "armor", "_page": 1, "name": "頭 盔", "def": "50"}, {"_set": "food", "_page": 1, "name": "碎裂麵包", "eff": "槍械傷害提高 25%"}, {"_set": "armor", "_page": 1, "name": "新護甲", "def": "77"}, {"_set": "armor", "_page": 1, "name": "編的", "def": "7"}, {"_set": "armor", "_page": 9, "name": "靴子", "def": "1"}, "x"]
def seed2(ai, system, prompt, cfg, **k):
    if "列出這幾種東西的名稱" in prompt: return {"text": J({"armor": ["頭盔", "靴子"], "food": ["碎裂麵包"]}), "in": 1, "out": 1, "cost": 0}
    if "要查：" in prompt or "只查這些欄位" in prompt: calls.append(("slow", ai, True, prompt, system)); return {"text": J({"rows": []}), "in": 1, "out": 1, "cost": 0}
    return fake(ai, system, prompt, cfg, **k)
TIDY.update(same=[["頭盔", "Helmet"]], drop=["編錯的"]); SPLIT.append(["靴子", "Boots"]); site[W2] = (site[W2][0] + "。 Helmet armor 50", ""); providers.call = seed2; d = wait(go(F9, reuse=False, files=e.load_attachments([{"path": note2}], "t"))); assert not d["error"], d["error"]
assert d["code"]["data"][0]["also"] == {"頭盔": ["Helmet"], "靴子": ["Boots"]} and next(i for i, x in enumerate(calls) if x[0] == "tidy") < next(i for i, x in enumerate(calls) if x[0] == "pages"), "要在讀網頁之前先整理名稱"; assert not any(x[2] for x in calls if x[0] == "tidy"), "整份清單不上網，不然很花額度"; [ask] = [x for x in calls if x[0] == "ask"]; assert ask[2] and "靴子｜Boots" in ask[3] and "Helmet" not in ask[3], "只有看法不同的才上網"; assert calls.index(ask) > max(i for i, x in enumerate(calls) if x[0] == "copy"), "讀完網頁才上網查名稱"
arm, food = {x["name"]: x for x in data("armor", F9)["rows"]}, data("food", F9)["rows"]
assert arm["頭盔"]["def"] == "50" and arm["頭盔"]["_maybe"] == ["def"] and arm["新護甲"]["def"] == "77" and "編的" not in arm and "靴子" not in arm and food[0]["eff"] == "槍械傷害提高 25%" and food[0]["_source"] == W2, (arm, food)
cp = [x for x in calls if x[0] == "copy"]; assert len(cp) == 1 and not cp[0][2] and "跟這個無關" not in cp[0][3] and tries[W2] >= 3 and any("欄標「待確認」" in x["body"] for x in d["messages"]), (len(cp), tries)
assert next(i for i, x in enumerate(calls) if x[0] == "copy") < next(i for i, x in enumerate(calls) if x[0] == "slow") and "_maybe" in next(x[3] for x in calls if x[0] == "write")
# 上次打不開、這次打得開：不花 AI 就變成看過原文
s = e.Session.from_data(U, storage.load_debate("t", d["id"]), storage.load_config()); [ev] = s.data["code"]["data"][0]["rows"]["頭盔"]["def"]; ev[2] = "maybe"; assert s.recheck() and ev[2] == "web" and not s.recheck()
# 網站做好了、要換資料卻一筆都沒查到：不能白寫一次程式
c = s.data["code"]; c.update(changed=[{"path": "index.html", "status": "新增"}], data_for=0); s.collect = lambda: None
for x in c["data"]: x.update(rows={}, done=False, count=0)
s.write_all = lambda *a: (_ for _ in ()).throw(AssertionError("白寫了")); s._code_steps("x"); assert c["status"] == "limit" and "先不改程式" in s.data["messages"][-1]["body"]
# 真的發生過：先查武器、後來才加搖籃，App 沒有再替搖籃找網頁，一直用 2024 年的舊文章
s = e.Session.from_data(U, storage.load_debate("t", d["id"]), storage.load_config()); c = s.data["code"]; asked = []; N1 = "https://db.io/cradles"
for x in c["data"]: x.update(done=False, file="")
c["pages"] = {"todo": ["https://w.io/old1"], "seen": [W1], "bad": {}, "later": ["https://w.io/old2"], "idle": 8}; s.spare = lambda part=1: ["gpt"]; opened = []; websearch.open_pages = lambda urls: opened.extend(urls) or {}; s.stop_flag.wait = lambda x: None
s.fan = lambda jobs, web=True: asked.append(jobs[0][1]) or [{"pages": [N1, W1]}]; s.read_pages(); assert "- food：" in asked[0] and "- armor：" not in asked[0] and opened[0] == N1 and W1 not in opened and "https://w.io/old1" in opened and c["pages"]["for"] == ["armor", "food"], (opened[:4], c["pages"].get("for"))
n = len(asked); s.read_pages(); assert len(asked) == n, "找過的不能每次重找"
# 網頁有中文版就讀中文版；每頁都有的選單只送一次
EN, TW = "https://db.io/en/m1", "https://db.io/zh-TW/m1"; menu = " ".join(f"選單{k}" for k in range(60)); link = f'<link rel="alternate" hrefLang="zh-CN" href="https://db.io/zh-CN/m1"/><link rel="alternate" hrefLang="zh-TW" href="{TW}"/>'
assert websearch.native(link, EN) == TW and not websearch.native(link, TW) and not websearch.native(link, "https://evil.io/x") and not websearch.native("", EN)
three = bulk.lean([(f"https://db.io/{k}", f"名稱{k} {menu} 效果{k}") for k in range(4)] + [("https://x.io/", f"別站 {menu}")]); assert menu in three[0][1] and [x[1] for x in three[1:4]] == [f"名稱{k} 效果{k}" for k in (1, 2, 3)] and menu in three[4][1], three
assert bulk.lean([("https://db.io/1", menu), ("https://db.io/2", menu)])[1][1] == menu   # 只有兩頁：可能是同一段真的內容，不拿掉
c["pages"] = {"todo": [EN], "seen": [], "bad": {}, "later": [], "idle": 0, "for": ["armor", "food"]}; sent = []; websearch.open_pages = lambda urls: {u: ("Helmet armor 51 " + "x " * 300, link) if u == EN else ("頭盔 防禦 50 " + "字 " * 300, "") if u == TW else None for u in urls}
s.fan = lambda jobs, web=True: sent.append(jobs[0][1]) or [{"rows": []}]; s.read_pages(); assert len(sent) == 1 and "頭盔 防禦 50" in sent[0] and "Helmet armor 51" not in sent[0] and c["pages"]["seen"] == [TW], (len(sent), c["pages"]["seen"])
websearch.open_pages = old_open; print("PASS whole pages read")
# 12 還沒查到新的：不能用空的蓋掉網站原本的資料，也不能接著白寫程式；這一場自己寫過的可以清空
s = e.Session.from_data(U, storage.load_debate("t", d["id"]), storage.load_config()); c = s.data["code"]; js, rep = (os.path.join(F9, bulk.DIR, x) for x in ("armor.js", "核對結果.csv")); was = open(js, "rb").read(), open(rep, "rb").read(); assert b'"rows":[{' in was[0]
c["data"] = c["data"][:1]; st = c["data"][0]; st.update(rows={}, done=False, count=0); s.put_data(tell=True); assert (open(js, "rb").read(), open(rep, "rb").read()) == was and "原本的資料先留著" in s.data["messages"][-1]["body"] and "核對結果.csv" not in s.data["messages"][-1]["body"]
c.update(changed=[]); s.collect = lambda: None; s.write_all = lambda *a: (_ for _ in ()).throw(AssertionError("白寫了")); s._code_steps("x"); assert c["status"] == "limit"
st["count"] = 2; s.put_data(); assert b'"rows":[]' in open(js, "rb").read(); print("PASS old data kept")
# 13 讀網頁以前：額度用掉一半就先不整理名稱；網頁的樣式碼不送給 AI
st.update(names=["頭盔", "靴子"], ask=[], also={}); st.pop("tidy", None); s.spare = lambda part=1: ["gpt", "gemini"] if part == 1 else ["gemini"]; asked = []; s.fan = lambda jobs, web=True: asked.append((len(jobs), web)) or [{"same": []}] * len(jobs)
s.tidy_names(early=True); assert not asked and "tidy" not in st; s.tidy_names(); assert asked == [(2, False)] and st["tidy"] == 2
s.given = lambda: ([], {"a.html": "<style>\nbody{}\n</style><b>頭盔</b><STYLE x>p{}</STYLE>"}); assert s.parts_of("a.html") == ["<b>頭盔</b>"]; print("PASS pages first")
# 14 寫法只問一次，有新的才再問；收集額度用完也會問；答不出來就算了
s.data["code"]["data"] = [k] if (k := {**json.loads(json.dumps(kinds)), "from": "web", "file": "", "title": "槍", "about": "", "done": False}) else []; k.pop("eq"); s.spare = lambda part=1: []; asked = []
s.fan = lambda jobs, web=True: asked.append((len(jobs), web, jobs[0][1])) or [None] * len(jobs); s.same_words(); assert "eq" not in k
s.fan = lambda jobs, web=True: asked.append((len(jobs), web, jobs[0][1])) or [{"t": [["衝鋒槍", "SMG"]]}] * len(jobs); s.same_words(); s.same_words(); assert [x[:2] for x in asked] == [(2, False)] * 2 and "- t（類型）：SMG｜衝鋒槍" in asked[1][2] and "- n" not in asked[1][2] and "衝鋒槍 ← SMG" in s.data["messages"][-1]["body"]
[bulk.add(k, n, "t", "Submachine gun", C, "web") for n in "甲乙"]; s.same_words(); assert len(asked) == 3; print("PASS words asked once")
# 15 「重新整理資料」：不上網、不寫程式，更新資料檔後回到原本的狀態；出錯也不會變成失敗
d = storage.load_debate("t", d["id"]); c = d["code"]; st = c["data"][0]; c["data"] = [st]; c.update(status="approved", folder=F9); d["stage"] = "code_done"
st.update({**json.loads(json.dumps(kinds)), "name": "armor", "done": False, "count": 9}); st.pop("eq"); storage.save_debate("t", d); assert e.has_data(d) and not e.has_data({"code": {"data": [{"from": "web", "rows": {}}]}}) and not e.has_data({})
more = []
def redo(ai, system, prompt, cfg, web=False, **k):
    if (own := "哪些是這個主題的官方網站" in prompt) or "(1)(2) 是不同的說法" in prompt or "目前的名稱清單" in prompt: more.append((own, web)); return {"text": J({"official": ["沒看過.com"]} if own else {"rows": [], "same": []}), "in": 1, "out": 1, "cost": 0}
    calls.append(("redo", ai, web, prompt)); judge = "像有經驗的人一樣選" in prompt; assert judge or "各網站查到的寫法" in prompt, prompt[:200]
    if FAIL: raise RuntimeError("壞了")
    return {"text": J({"rows": [{"id": k, "use": [1], "why": "較合理"} for k in range(1, 16)]} if judge else {"t": [["衝鋒槍", "SMG"], ["步槍", "Rifle"]]}), "in": 1, "out": 1, "cost": 0}
providers.call = redo; calls.clear(); FAIL = [1]; e.redo_data(U, d["id"]); x = wait(d["id"]); assert x["code"]["status"] == "approved" and x["stage"] == "code_done" and not x["error"] and "沒有重新整理好" in x["messages"][-1]["body"], x["messages"][-1]
FAIL.clear(); calls.clear(); e.redo_data(U, d["id"]); x = wait(d["id"]); assert x["code"]["status"] == "approved" and x["stage"] == "code_done" and len(calls) == 4 and sum("像有經驗的人一樣選" in z[3] for z in calls) == 2 and not any(z[2] for z in calls), (x["code"]["status"], len(calls))
assert {r["name"]: r["t"] for r in data("armor", F9)["rows"]}["乙"] == "衝鋒槍" and any(m["body"].startswith("📚 資料準備好了") for m in x["messages"][-2:])
assert more and not any(w for _, w in more); more.clear(); calls.clear(); e.redo_data(U, d["id"]); x = wait(d["id"]); assert not calls and not more and "檔案沒有變" in x["messages"][-1]["body"]   # 再按一次不花額度
print("PASS redo data")
# 16 真的發生過（2026-12-27）：上次還沒查完，使用者只要改版面、也寫了不要上網，App 還是花 18 分鐘先去查
providers.call = fake; plan.update(sets=[], search=False); SEARCH = {"pages", "copy", "seed", "tidy", "ask", "fill", "again", "official", "audit", "miss", "slow"}
def fix(text): calls.clear(); e.feedback(U, d["id"], text); x = wait(d["id"]); assert not x["error"], x["error"]; return [z[0] for z in calls], x
def undone(): x = storage.load_debate("t", d["id"]); x["code"]["data"][0] = {"at": 0, "listed": True, "official": [], "about": "", "file": "", **x["code"]["data"][0], "done": False}; x["code"].pop("pages", None); storage.save_debate("t", x)
undone(); did, x = fix("把每一頁的版面弄成一樣"); assert not SEARCH & set(did) and "write" in did and any("這次不上網查" in m["body"] for m in x["messages"]) and not any(z[2] for z in calls), did
undone(); plan["search"] = True; did, x = fix("這次不要上網查資料，只整理網站"); assert not SEARCH & set(did) and "write" in did, did   # AI 判斷錯也不能查
undone(); plan["search"] = False; did, x = fix("繼續查資料"); assert SEARCH & set(did) and x["code"]["search"], did
undone(); plan["search"] = True; did, x = fix("更新武器類型"); assert SEARCH & set(did), did; print("PASS no search unless asked")
# 新舊網頁說法矛盾：一年以上沒更新的只當參考；沒有別的說法時還是照放
O1, N1 = "https://old.com/a", "https://db.com/b"; cell = lambda ev, **x: [v[:2] for v in bulk.grade({"names": ["甲"], "title": "t", "about": "", "fields": {"e": "效果"}, "rows": {"甲": {"e": ev}}, **x})[0]["甲"]["e"]]
two = [["換彈後前三次命中，弱點傷害+30%", O1, "web"], ["換彈後前三次命中，弱點傷害+50%", N1, "web"]]; assert cell(two)[0][1] < bulk.HINT; got = cell(two, dates={O1: "2024-08-24", N1: ""}); assert "+50%" in got[0][0] and got[0][1] >= bulk.HINT > got[1][1], got
assert cell(two[:1], dates={O1: "2024-08-24"}) == cell(two[:1]); assert websearch.dated('"datePublished":"2024-07-23T01","dateModified":"2024-08-24T05"') == "2024-08-24" and websearch.dated("2024-08-24") == ""; print("PASS newer page wins")
# 17 查不到詳細資料的：整筆寫 0 的是網站沒填；兩個 AI 都說不需要才拿掉，需要的留著下次先查，使用者說的最大
ev = lambda t, z=None: {"type": [[t, A, "web"], [t, B, "web"]], **({f: [[z, B, "web"]] for f in ("a", "b", "c")} if z else {})}
def bare(**k): return {"names": ["真槍", "皮膚", "少資料", "怪名", "還沒查"], "rows": {"真槍": ev("步槍", "5%"), "皮膚": ev("步槍", "0.0%"), "少資料": ev("手槍"), "怪名": ev("手槍")}, "fields": {"type": "類型", "a": "暴擊率", "b": "暴擊傷害", "c": "弱點傷害"}, "name": "guns", "title": "槍", "about": "", "from": "web", "file": "", "official": [], "at": 4, "listed": True, "done": True, **k}
x = bare(); assert bulk._unfilled(x["rows"]["皮膚"]) and set(bulk.grade(x)[0]["皮膚"]) == {"type"} and len(bulk.grade(x)[0]["真槍"]) == 4 and bulk.sift(x) == ["皮膚", "少資料", "怪名"] and [r["name"] for r in bulk.table(x)] == ["真槍"], bulk.sift(x)
x["rows"]["皮膚"]["a"].append(["0%", A, "web"]); assert not bulk._unfilled(x["rows"]["皮膚"])   # 別的網站也寫 0：就是真的 0
assert bulk.sift(bare(fixed=True)) == bulk.sift(bare(file="a.txt")) == bulk.sift(bare(names=["少資料", "怪名"])) == []   # 使用者指定的、整組都還沒查到的不判斷
s.data["code"].update(data=[x := bare()], folder=F9); s.spare = lambda part=1: []; asked = []; SAY = [["no", "need", "no"], ["no", "need", "unsure"]]
s.fan = lambda jobs, web=True: asked.append((len(jobs), web, jobs[0][1])) or [{"rows": [{"id": i, "is": k, "why": "只是外觀"} for i, k in enumerate(z, 1)]} for z in SAY]
assert s.sift_data() and asked[0][:2] == (2, False) and "1. 皮膚｜步槍" in asked[0][2] and "還沒查" not in asked[0][2].split("# 要判斷的")[1].split("```")[0] and x["names"] == ["真槍", "少資料", "怪名", "還沒查"] and x["at"] == 3 and x["done"], x   # 寫程式途中不能自己又重查
z = json.loads(json.dumps(x)); bulk.reopen(z); assert z["names"] == ["真槍", "怪名", "少資料", "還沒查"] and z["at"] == 2 and not z["done"], z   # 使用者說要繼續查才先查需要的
assert "皮膚（只是外觀）" in (m := s.data["messages"][-1]["body"]) and "不確定 1 個" in m and "加回來" in m and not s.sift_data() and len(asked) == 1, m   # 判斷過的不再問
assert [(r["name"], r["a"], r["_why"].get("a")) for r in bulk.table(x)] == [("真槍", "5%", None), ("少資料", "", "還沒查到")]
y = bulk.saved({"at": 1, "sets": [json.loads(json.dumps(x))]})["sets"][0]; assert bulk.sift(y) == [] and bulk._said(y, "少資料") == "need"; bulk.again(y); assert y["names"][:2] == ["少資料", "還沒查"], y["names"]   # 需要的先查
s.keep_data = lambda: None; s.user_says([x], {"drop": ["怪名", "真槍"], "back": ["皮膚"]}, ["把皮膚加回來，怪名不要"]); assert "皮膚" in x["names"] and "怪名" not in x["names"] and "真槍" in x["names"] and bulk._said(x, "皮膚") == "keep" and "皮膚" not in bulk.sift(x), x   # 使用者沒寫到的（真槍）不能拿掉
bulk.add(x, "少資料", "type", "手槍", "https://c.io/x", "web"); assert bulk.sift(x) == ["少資料"]; s.fan = lambda jobs, web=True: [{"rows": []}, None]; assert not s.sift_data() and "少資料" in x["names"]   # 查到新的再判斷；沒人答就不動
print("PASS sift names without details")
# 18 真的發生過（2026-12-27）：攻略網頁的文字夾了看不見的 NUL 字元，交給 Gemini 時整場「embedded null character」停掉
assert websearch._visible("<p>贪欲巨锲】 \0位置\0（5945</p>") == websearch._plain(" 贪欲巨锲】 \0位置\0（5945 ") == " 贪欲巨锲】 位置 （5945 "
import importlib, subprocess, unittest.mock as mock; importlib.reload(providers); sent = []
with mock.patch.object(providers, "find_agy", lambda p="": sys.executable), mock.patch.object(providers, "_exec", lambda args, *a, **k: sent.append(args) or subprocess.CompletedProcess(args, 0, '{"type":"result","response":"好"}', "")):
    try: providers.call("gemini", "系\0統", "位置\0代頓", {**storage.load_config(), "gemini_auth": "cli"})
    except providers.ProviderError: pass   # 只看送出去的內容
assert sent and "代頓" in sent[0][-1] and not any("\0" in a for a in sent[0]), sent; print("PASS no NUL to AIs")
# 19 真的發生過（2026-12-27）：最近 41 頁只有 5 頁有用，還一直讀 TapTap 的標籤頁；使用者說先查的也一直沒輪到
bad, good = [f"https://tap.cn/moment/{k}" for k in range(20)], [f"https://db.gg/w/{k}" for k in range(20)]
assert bulk.dry(bad, set(bad[-2:])) and not bulk.dry(bad, set(bad[-3:])) and not bulk.dry(bad[:15], set()) and not bulk.dry(good, set(good))
got = sorted(["https://db.gg/tag/x", "https://bbs.tw/B.php", "https://tap.cn/moment/99", "https://new.gg/tags-guide", "https://db.gg/w/99"], key=bulk.page_order(bad + good[:4], set(good))); assert got == ["https://new.gg/tags-guide", "https://db.gg/w/99", "https://tap.cn/moment/99", "https://db.gg/tag/x", "https://bbs.tw/B.php"], got
x = bare(done=False); s.data["code"].update(data=[x], pages={"todo": bad[8:], "seen": bad[:8], "bad": {}, "later": good, "for": ["guns"]}); s.data["web"] = True; s.spare = lambda part=1: ["gpt"]; s.stop_flag.clear(); opened = []
websearch.open_pages = lambda urls: opened.extend(urls) or {u: ("沒有清單上的東西 " + "字 " * 300, "") for u in urls}; s.fan = lambda *a, **k: (_ for _ in ()).throw(AssertionError("沒有用的頁不能花額度")); s.read_pages()
assert opened[:8] == good[:8] and len(opened) == 16 and len(s.data["code"]["pages"]["seen"]) == 24, opened   # 沒用的網站排後面；連續 16 頁沒用就停
s.data["code"]["pages"]["for"] = ["guns"]; opened.clear(); x["done"] = False; s.read_pages(); assert not opened   # 再按一次繼續查也不會又去讀
import types; order = []; two = [bare(name=n, done=False, listed=False) for n in ("a1", "b1")]; t = types.SimpleNamespace(data={"code": {"data": two, "first": ["b1"], "data_for": 0, "search": True}, "messages": [], "web": True}, stop_flag=s.stop_flag)
for n in ("save", "seed_names", "tidy_names", "recheck", "same_words", "page_dates", "weigh_data", "sift_data", "put_data", "keep_data", "add", "set_phase"): setattr(t, n, lambda *a, **k: None)
t.spare = lambda part=1: ["gpt"]; t.read_pages = lambda: order.append("pages"); t.fill_text = t.fill_table = None; t.fill_web = lambda st: (order.append(st["name"]), st.update(done=True)); t.fill_sets = lambda sets: e.Session.fill_sets(t, sets)
e.Session.collect(t); assert order == ["b1", "pages", "a1"], order; print("PASS dry pages, first sets")
print("ALL OK")
