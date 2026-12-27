"""AI 自己設計每一頁：固定的是風格，不是版型。App 量得出重疊、放不下、漏重點、擺法重複；使用者要別種風格時整套換掉。"""
import json, os, re, sys, tempfile, zipfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
import engine, office

T = tempfile.mkdtemp()
B = lambda x, y, w, h, **k: {"x": x, "y": y, "w": w, "h": h, **k}
HEAD = [B(5, 5, 80, 11, title=True), B(5, 17, 80, 6, lead=True)]
page = lambda *pts, **k: office.clean_page({"title": "這一頁的標題", "lead": "一句話", "points": list(pts) or ["甲：說明一", "乙：說明二"], "text": "講稿", **k})
def bad(items, p=None):
    p = p or page(); got = office._free(HEAD + items, p); return office.flaws(p, got), got
GOOD = [B(5, 30, 40, 40, fill=1, shape="roundRect"), B(8, 33, 30, 10, point=1, part="head"), B(8, 45, 30, 20, point=1, part="body"), B(55, 30, 40, 40, point=2, fill=8, shape="roundRect")]

why, got = bad(GOOD); assert why == [] and office.own(got) and office._free(got, page()) == got, why   # 清理兩次結果要一樣
for items, word in ((GOOD[:3], "第 2 點沒有放完整"), (GOOD[:2] + GOOD[3:], "第 1 點沒有放完整"), (GOOD + [B(20, 35, 20, 8, text="1")], "疊在一起"), (GOOD + [B(40, 75, 12, 8, text="1"), B(45, 72, 30, 15, fill=2)], "一半在色塊裡"),
                    (GOOD + [B(1, 75, 9, 8, text="1")], "太靠邊"), (GOOD + [B(80, 80, 20, 20, fill=9)], "頁碼"), (GOOD + [B(5, 75, 60, 8, text="我自己加的一句話喔")], "不可以自己加字"), (GOOD + [B(5, 75, 20, 8, text="99%")], "不可以自己加字"),
                    (GOOD[:3] + [B(55, 30, 3, 4, point=2)], "字放不下")):
    why = bad(items)[0]; assert len(why) == 1 and word in why[0], (word, why)
assert "沒有放 lead" in str(office.flaws(page(), office._free(HEAD[:1] + GOOD, page()))) and not office.own(office._free(GOOD, page()))
assert bad(GOOD + [B(5, 75, 20, 8, text="說明一")])[0] == [] and bad(GOOD + [B(0, 0, 100, 26, fill=0)])[0] == []   # 摘自內容的字、出血的底色可以
pic = page(image="流程圖"); assert office._free(HEAD + GOOD, pic) == [] and "太小" in bad(GOOD + [B(5, 72, 20, 18, image=True)], pic)[0][0]
t = page("名稱｜一", "甲｜1", "乙｜2"); assert "表格" in bad(GOOD[:3], t)[0][0] and bad([B(5, 30, 60, 50, chart="table")], t)[0] == [] and bad([B(5, 30, 60, 50, chart="pie")], t)[1][2]["chart"] == "table"
n = page("甲：60%", "乙：40%"); assert bad([B(5, 30, 60, 50, chart="pie"), B(70, 30, 25, 30, text="60%", size=80)], n)[0] == [] and bad([B(5, 30, 60, 50, chart="bars")], n)[0] == [] and "沒有放完整" in bad([B(5, 30, 60, 50, chart="pie")])[0][0]
a = office._free(HEAD + GOOD, page()); assert office.alike(a, office._free([B(9, 9, 60, 11, title=True)] + GOOD, page())) and not office.alike(a, office._free(HEAD + [{**e, "x": e["x"] / 2} for e in GOOD], page()))
assert office.image_high(office._free(HEAD + [B(5, 30, 50, 50, image=True)], pic)) == 680 and (office.image_high("image_full"), office.image_high("image_left"), office.image_high("")) == (400, 850, 850)
# 同樣用途的字一樣大：其中一格字多要縮小，另一格也跟著縮
p = page("短標題：" + "說" * 60, "短標題：短"); v = office._free(HEAD + [B(5, 30, 20, 40, point=1), B(40, 30, 20, 40, point=2)], p)
assert len({b["size"] for b in office._slide(p, v, None)[0] if b["paras" if "paras" in b else "kind"] and b["kind"] == "text" and b["paras"][0][0] == "短標題"}) == 1

# 還能重做時，不夠好看的也退：字太小、空一大片；已經沒有機會重做就算了
small = office._free(HEAD + [B(5, 27, 13, 12, point=1, part="body"), B(30, 27, 60, 60, point=2), B(5, 70, 18, 15, point=1, part="head")], page("甲：" + "說" * 26, "乙：二"))
assert office.flaws(page("甲：" + "說" * 26, "乙：二"), small) == [] and "太小" in office.flaws(page("甲：" + "說" * 26, "乙：二"), small, True)[0] and "y 70~92 整條空著" in office.flaws(page(), got := office._free(HEAD + GOOD, page()), True)[0] and office.flaws(page(), got) == []
assert office._free([B(6.5, 5, 80, 11, title=True)] + GOOD, page())[0]["x"] == 5   # 標題左邊對齊
# 卡片裡的字不能被拉去對齊標題（真的發生過：第 5 頁的字貼死在卡片邊緣）；已經貼著邊的要讓開；沒有卡片的照舊
def at(x, w, **k): return next((e["x"], e["w"]) for e in office._free([B(5, 5, 80, 11, title=True), B(5, 22, 28, 68, shape="roundRect", fill=2), B(x, 54, w, 20, **k)], {**page(), "lead": "一句話"}) if e.get("lead") or e.get("point"))
assert at(8, 22, lead=True) == (8, 22) and at(5, 25, lead=True) == (8, 22) and at(5, 25, point=1) == (6.5, 23.5) and at(5, 25, point=1, align="center") == (5, 25) and at(7, 60, lead=True) == (5, 62)
TBL = {"title": "分工", "points": ["AI 成員｜在 App 裡的分工", "Claude｜可以直接編輯你選的資料夾", "Grok｜有專案時不讀檔，專門審查別人的說法", "Mistral｜只負責回答", "Gemini｜寫的程式由 App 檢查後存檔", "GitHub Copilot｜只負責回答"], "text": "", "image": ""}
b = next(b for b in office._slide(TBL, office._free([B(5, 5, 80, 11, title=True), {"x": 36, "y": 22, "w": 59, "h": 68, "chart": "table"}], TBL), None)[0] if b["kind"] == "table"); assert len(set(b["highs"])) == 1, b["highs"]

# 風格整套換：預設色一個都不能留下，字要看得清楚；沒說就是預設
deck = office.clean_deck({"title": "封面", "subtitle": "副標", "pages": [page(), page(), n, t]})
new = {"bg": "#FFFFFF", "text": "222222", "accent": "C8102E", "six": ["1D3557", "457B9D", "A8DADC", "E9C46A", "F4A261", "2A9D8F"], "corner": "square", "strip": False}
cover = [B(5, 30, 50, 20, title=True, size=60), B(5, 55, 50, 8, lead=True), B(70, 0, 30, 100, fill=8)]
own = [HEAD + GOOD + [B(5, 75, 6, 10, icon="鎖", fill=9), B(15, 75, 6, 10, icon="人"), B(30, 75, 10, 10, text="甲", fill=7)], "cards", HEAD + [B(5, 30, 60, 50, chart="pie")], HEAD + [B(5, 30, 90, 50, chart="table")]]
def xml(d):
    f = os.path.join(T, "a.pptx"); office.pptx(f, deck, d, {}); z = zipfile.ZipFile(f); s = {n: z.read(n).decode() for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)}
    for x in s.values(): office.ET.fromstring(x)
    return "".join(s.values())
d = office.clean_design({"pages": own, "cover": cover}, deck); assert office.check(deck, d, {}) == [] and office.clean_design(d, deck) == d and not d.keys() & {"six", "corner", "strip"}, office.check(deck, d, {})
x = xml(d); assert all(c in x for c in ("1C1834", "FFF8EA", *office._SIX)) and "roundRect" in x and not re.search(r'val="(on|by|card|text|soft|head|accent)', x)
d = office.clean_design({"pages": own, "cover": cover, **new}, deck); assert office.check(deck, d, {}) == [] and office.clean_design(d, deck) == d and d["six"] == new["six"]
x = xml(d); assert not [c for c in ("1C1834", "FFF8EA", "FFC93C", "A89DCF", *office._SIX) if c in x] and "roundRect" not in x and all(c in x for c in new["six"][:2]) and not re.search(r'val="(on|by|card|text|soft|head|accent)', x), [c for c in ("1C1834", "FFF8EA", "FFC93C", *office._SIX) if c in x]
for bad6 in (["x"] * 6, new["six"][:5], "x", None): assert "six" not in office.clean_design({"six": bad6}, deck)
assert all(office.clean_design({**new, "look": k}, deck)["look"] % 4 for k in range(12)) and all(office.clean_design({"look": k, "bg": b}, deck)["look"] % 4 == 0 for k in range(12) for b in ("1C1834", "FAFAFA"))   # 預設的封面一定有標誌

# 引擎：有問題的頁退回只重做那幾頁；最後一次還不行就用內建版型；換風格時圖片也要換
class D(engine.Session):
    def __init__(s, deck, design=None, images=()): s.data = {"topic": "做簡報", "answers": ["預設就好"], "messages": [{"kind": "feedback", "body": "整份換成 白底紅字，封面也重做"}], "code": {"folder": T, "doc": {"deck": deck, "design": design, "images": dict(images), "fix": {}, "kinds": ["pptx"], "todo": []}}}
    doc = property(lambda s: s.data["code"]["doc"])
def fails(f, *a):
    try: f(*a)
    except ValueError as e: return str(e)
I = lambda i, x: {"n": i, "items": x}
FULL, flip = GOOD + [B(5, 78, 90, 12, fill=0)], [B(5, 27, 40, 60, point=1), B(55, 27, 40, 60, point=2)]   # 排滿整頁的
two = office.clean_deck({"title": "t", "subtitle": "s", "pages": [page(), page("丙：一", "丁：二"), page("戊：一", "己：二")]}); s = D(two)
e = fails(s.doc_lay, {"pages": [I(1, HEAD + FULL), I(2, HEAD + FULL), I(3, HEAD + GOOD[:3])]}, [1, 2, 3], False, False); assert "第 2 頁：擺法跟第 1 頁一樣" in e and "第 3 頁：第 2 點" in e and "第 1 頁：" not in e and s.doc_unlaid() == [2, 3], e
assert "第 3 頁：這一頁沒有寫" in fails(s.doc_lay, {"pages": [I(2, HEAD + flip), I(1, "cards")]}, [2, 3], False, False) and s.doc_unlaid() == [3] and office.own(s.doc["design"]["pages"][0])   # 收下的頁不能被改掉
s.doc_lay({"pages": [I(3, HEAD + GOOD[:3])]}, [3], False, True); assert s.doc["design"]["pages"][2] == "cards" and not s.doc_unlaid()
was = list(s.doc["design"]["pages"]); s.doc["deck"]["pages"][0]["image"] = "圖"; s.doc["images"] = {"圖": "p.png"}
def fake_png(svg, path, bg=""): open(path, "w").close(); return dims
office.png, dims = fake_png, []; open(os.path.join(T, "p.png"), "w").close()
def draw(): open(os.path.join(T, "p.svg"), "w", encoding="utf-8").write('<svg fill="#1C1834"><a fill="#30264a"/><b fill="#D9633A"/><c fill="#0F0"/></svg>')
draw(); s.doc["deck"]["pages"][0]["image"] = ""   # 有圖的頁要有放圖的位置，這裡只試換色
s.doc_lay({"pages": [I(1, HEAD + GOOD[:3])]}, [1, 2, 3], True, True, was); assert s.doc["design"]["pages"] == was and "image" not in s.doc["fix"]   # 改壞了就留原本的
said = {**new, "style": "「換成白底紅字」"}
for no in ({}, {"style": "投影片用淺底深字"}, {"style": "預設就好"}):   # 使用者沒說要換，結論寫了也不算；第一次製作不用重做，修正時才再問一次
    t = D(two); t.add = lambda **k: t.data["messages"].append(k); t.doc_lay({**new, "cover": cover, **no, "pages": [I(i, "cards") for i in (1, 2, 3)]}, [1, 2, 3], False, False)
    assert (t.doc["design"]["bg"], t.doc["design"]["look"] % 4, t.doc["design"].keys() & {"six", "cover", "corner", "strip"}) == ("1C1834", 0, set()) and ("style" in no and "預設" in no["style"] or "維持原本的風格" in t.data["messages"][-1]["body"]), no
assert "style" in fails(t.doc_lay, dict(new), [1, 2, 3], True, False, was)
s.doc_lay(dict(said), [1, 2, 3], True, True, was); assert s.doc["design"]["pages"] == was and s.doc["design"]["bg"] == "FFFFFF"
s.doc["deck"]["pages"][0]["image"] = "圖"; old = {"bg": "1C1834", "text": "FFF8EA", "accent": "FFC93C"}
assert s.doc_recolor(old, s.doc["design"]) == [] and open(os.path.join(T, "p.svg"), encoding="utf-8").read() == '<svg fill="#FFFFFF"><a fill="#FFFFFF"/><b fill="#1D3557"/><c fill="#00FF00"/></svg>'   # 接近的也換，不相干的留著
open(os.path.join(T, "p.svg"), "w", encoding="utf-8").write('<svg><rect x="0" y="0" width="90" height="60" fill="#D9633A"/><text x="40" y="40" fill="#FFF8EA">字</text><text x="200" y="40" fill="#FFF8EA">外</text></svg>'); s.doc_recolor(old, s.doc["design"])
got = open(os.path.join(T, "p.svg"), encoding="utf-8").read(); assert 'y="40" fill="#FFFFFF">字' in got and 'fill="#222222">外' in got, got   # 深字在深方塊上 → 改白
dims = ["字看不清楚"]; draw(); assert s.doc_recolor(old, s.doc["design"]) == ["第 1 頁（字看不清楚）"]; s.doc["deck"]["pages"][0]["image"] = ""
s.doc["fix"] = {"image": "換風格"}; s.doc_lay({"bg": "FAFAFA", "style": "白底"}, [1, 2, 3], True, True, was); assert s.doc["fix"]["image"].startswith("換風格") and "App 已經換好" in s.doc["fix"]["image"]
look = json.loads(s.doc_look(False)); assert look["six"] == new["six"] and "pages" not in look and [p["n"] for p in json.loads(s.doc_look([2]))["pages"]] == [2] and json.loads(D(two, {}).doc_look(False))["six"] == [*office._SIX]
assert "封面" not in (fails(s.doc_lay, {"cover": cover, "style": "封面也重做"}, [1, 2, 3], True, True, was) or "") and office.own(s.doc["design"]["cover"]) and "cover" in fails(s.doc_lay, {"style": "封面也重做", "cover": cover + [B(5, 30, 20, 9, text="s")]}, [1, 2, 3], True, False, was)
s.data["messages"].append({"kind": "feedback", "body": "改回預設風格"}); b = json.loads(json.dumps(s.doc)); s.doc_lay({"style": "改回預設風格"}, [1, 2, 3], True, True, was); k = s.doc["design"]; assert k["bg"] == "1C1834" and k["pages"] == was and not k.keys() & {"six", "cover", "corner"}; s.data["code"]["doc"] = b   # 改回來，構圖不變
# 改字之後放得下就不用重排，放不下或多了一點才重排
s.doc_write({"pages": [{"n": 1, "title": "新標題", "lead": "新", "points": ["甲：改短", "乙：好"]}]}); assert office.own(s.doc["design"]["pages"][0])
s.doc_write({"pages": [{"n": 1, "title": "新標題", "lead": "新", "points": ["甲：改短", "乙：好", "丙：多"]}]}); assert s.doc_unlaid() == [1]
only = D(office.clean_deck({"title": "t", "pages": [{"title": "a", "text": "只有內文"}]})); only.doc_lay({"pages": [I(1, HEAD[:1])]}, [1], False, False); assert only.doc["design"]["pages"] == ["bullets"]
print("PASS style, not templates")
