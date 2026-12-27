"""office.py：壞輸入、惡意 SVG、轉 PNG、pptx / docx 的結構。"""
import os
import posixpath
import shutil
import sys
import tempfile
import zipfile
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app"))
TMP = tempfile.mkdtemp(prefix="office_test_")
os.environ["APPDATA"] = TMP
import office  # noqa: E402

A = "{http://schemas.openxmlformats.org/drawingml/2006/main}"


def package(path):
    """每個零件是合法 XML、有 Content_Types、每個 rels 目標都在。回傳 {名稱: XML 根}。"""
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        xml = {n: ET.fromstring(z.read(n)) for n in names if not n.endswith(".png")}
    ct = xml["[Content_Types].xml"]
    defaults = {e.get("Extension") for e in ct if e.tag.endswith("Default")}
    overrides = {e.get("PartName")[1:] for e in ct if e.tag.endswith("Override")}
    assert overrides <= names, overrides - names
    for n in names - {"[Content_Types].xml"}:
        assert n in overrides or n.rsplit(".", 1)[1] in defaults, n
    for n, root in xml.items():
        if n.endswith(".rels"):
            base = posixpath.dirname(posixpath.dirname(n))
            for r in root:
                assert posixpath.normpath(posixpath.join(base, r.get("Target"))) in names, (n, r.get("Target"))
    return xml


def rejected(f, *args):
    try:
        f(*args)
    except ValueError:
        return True
    return False


try:
    for bad in (None, 1, "x", [], {}, {"title": "a"}, {"title": 5, "pages": []}, {"title": "a", "pages": "x"},
                {"title": "a", "pages": [1, None, {}, {"title": []}]}):
        assert rejected(office.clean_deck, bad), bad
    d = office.clean_deck({"title": "a", "subtitle": {}, "pages": [{"title": "t", "points": [1, "p" * 500] + ["q"] * 9,
                                                                   "text": 3, "image": "i" * 500}] * 90})
    assert len(d["pages"]) == office.MAX_PAGES and len(d["pages"][0]["points"]) == 10 and len(d["pages"][0]["points"][0]) == 120
    assert len(d["pages"][0]["image"]) == 200 and sum(bool(p["image"]) for p in d["pages"]) == office.MAX_IMAGES
    for bad in (None, "x", {"bg": 3, "text": [], "font": {}, "pages": [[], {}, "nope"]}):
        s = office.clean_design(bad, d)
        assert len(s["pages"]) == len(d["pages"]) and s["font"] in office.FONTS
    assert s["pages"][0] == "image_right" and s["pages"][-1] == "bullets"
    for bg in ("#000000", "FFFFFF", "777777", "808080"):
        s = office.clean_design({"bg": bg, "text": bg}, d)
        assert office._contrast(s["text"], s["bg"]) >= 4.5, s

    s = office.clean_design({"icons": [["鎖", "沒有這個", 3], "x"]}, d)
    assert s["icons"][0] == ["鎖", "", ""] and len(s["icons"]) == len(d["pages"]) and not any(s["icons"][1:]), s["icons"]
    assert (s["bg"], s["text"], s["accent"]) == ("1C1834", "FFF8EA", "FFC93C"), s   # 沒指定顏色就跟 App 畫面一樣
    assert office._lines("一二三四", 2) == 2 and office._lines("甲 abcdefghij", 6) == 2 and office._lines("a" * 40, 5) == 5 and office._lines("", 5) == 1

    many = office.clean_deck({"title": "a", "pages": [{"title": "t", "points": ["1", "2", "3"]}] * 2})
    assert office.clean_design({"pages": ["statement", "cover"]}, many)["pages"] == ["statement", "bullets"]   # 封面由 App 加

    pick = lambda name, *pts: office.clean_design({"pages": [name]}, office.clean_deck({"title": "a", "pages": [{"title": "t", "points": list(pts)}]}))["pages"][0]
    assert pick("bullets", "甲：一", "乙：二") == "cards" and pick("bullets", "甲：一", "乙", "丙") == "bullets" and pick("steps", "只有一個") == "bullets" and pick("steps", "甲", "乙") == "steps"
    assert pick("bars", "甲：1,200 元", "乙：約 30 元") == "bars" and pick("bars", "甲：3 元", "乙：4 個") == "cards" and pick("bars", "甲：4/8", "乙：2/4") == "cards" and pick("bars", "甲：0%", "乙：0%") == "cards" and pick("bars", "討論流程 engine.py：3723 行", "連接各家 AI providers.py：1510 行") == "bars"
    assert pick("numbers", "98%：正確", "6 個：AI") == "numbers" and pick("numbers", "很多：正確", "6 個：AI") == "cards" and office._split("https://a.b/c") == ("https://a.b/c", "")

    ns = 'xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"'
    evil = (f'<svg {ns} onload="alert(1)"><script>alert(1)</script><style>*{{}}</style><foreignObject><b>x</b></foreignObject>'
            '<image href="http://evil/a.png"/><a href="http://evil"><rect/></a><animate/><use xlink:href="http://evil#a"/>'
            '<use href="#ok"/><rect fill="url(http://evil)" stroke="url(#g)" onclick="x" style="fill:u\\72l(http://evil)"/>'
            "<circle style=\"fill:URL('http://evil')\" fill=\"url(#g) url(//evil)\"/></svg>")
    out = office.safe_svg(evil)
    for word in ("evil", "script", "onload", "onclick", "foreignObject", "<style", "image", "animate", "<a "):
        assert word not in out, (word, out)
    assert 'href="#ok"' in out and 'stroke="url(#g)"' in out and 'viewBox="0 0 1200 900"' in out
    for bad in ('<!DOCTYPE svg><svg/>', '<!ENTITY a "b"><svg/>', "<svg", "<html/>", "", None, "<svg>" + " " * 60001 + "</svg>",
                "<svg>" + "<g>" * 5000 + "</g>" * 5000 + "</svg>"):
        assert rejected(office.safe_svg, bad), str(bad)[:60]

    pic = os.path.join(TMP, "a.png")
    office.png('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 900"><circle cx="600" cy="450" r="300" fill="#2F5D8A"/>'
               '<text x="600" y="850" text-anchor="middle" font-size="60">圖 &amp; 文</text></svg>', pic)
    assert office._png_size(pic) == (2400, 1800), office._png_size(pic)
    for box, high in (("0 0 1200 500", 1000), ("0,0,10,9000", 2880), ("0 0 0 0", 1800)):   # 照圖的比例，太扁太長的有上下限
        office.png(f'<svg viewBox="{box}"><rect width="9" height="9"/></svg>', os.path.join(TMP, "b.png"))
        assert office._png_size(os.path.join(TMP, "b.png")) == (2400, high), (box, office._png_size(os.path.join(TMP, "b.png")))

    T = lambda x, y, s: f'<text x="{x}" y="{y}" font-size="48">{s}</text>'   # 審稿的 AI 看不到畫面，由 App 量
    got = office.png('<svg viewBox="0 0 1200 600"><rect x="20" y="20" width="260" height="120" fill="#FFFFFF"/>' + T(40, 90, "放得下的") + T(40, 130, "這一行比方塊寬") + T(1100, 300, "跑到外面去") + T(400, 400, "疊在一起") + T(420, 410, "看不清楚") + T(700, 500, "陰影") + T(703, 503, "陰影") + "</svg>", os.path.join(TMP, "b.png"))
    assert len(got) == 3 and "這一行比方塊寬" in got[0] and "方塊寬" in got[0] and "跑到外面去" in got[1] and "超出" in got[1] and "疊在一起" in got[2] and "看不清楚" in got[2], got
    # 2026-12-23 真的 AI 畫的圖：置中的字左右都超出、字掉到方塊外、字跟圓環同色、字型寫成電腦不認得的名稱；後面幾個是正常的，不能誤報
    M = lambda x, y, s, c="#FFF8EA", more="": f'<text x="{x}" y="{y}" text-anchor="middle" font-size="38" fill="{c}" {more}>{s}</text>'
    R4 = lambda x, y, w, h, c="#4B7BEA": f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{c}"/>'
    got = office.png('<svg viewBox="0 0 1200 850">' + R4(45, 405, 245, 85) + M(167, 460, "storage.py 存紀錄") + R4(915, 315, 245, 150) + M(1037, 465, "資料夾")
                     + '<circle cx="605" cy="425" r="270" fill="none" stroke="#4B7BEA" stroke-width="48"/>' + M(605, 180, "路徑檢查", "#4B7BEA")
                     + R4(45, 40, 300, 90) + M(195, 98, "放得剛好") + M(605, 440, "圓環中間", "#4B7BEA") + R4(45, 700, 300, 90) + M(195, 758, "有外框的字", "#4B7BEA", 'stroke="#FFFFFF"') + "</svg>", os.path.join(TMP, "b.png"))
    assert len(got) == 3 and "存紀錄" in got[0] and "方塊寬" in got[0] and "資料夾" in got[1] and "下緣" in got[1] and "路徑檢查" in got[2] and "顏色太像" in got[2], got
    # 2026-12-23 第二份：旁邊的小圖示不能當成字的方塊；字被線劃過、壓到圖示要抓到；放在色塊正中央、旁邊有線但沒碰到的不能誤報
    got = office.png('<svg viewBox="0 0 1200 850">' + R4(825, 640, 350, 150) + R4(865, 694, 62, 52, "#FFF8EA") + M(1020, 758, "產生文件") + R4(45, 400, 400, 100, "#FFF8EA") + '<line x1="90" y1="450" x2="400" y2="450" stroke="#1C1834" stroke-width="6"/>'
                     + M(245, 463, "整理結論", "#1C1834") + '<circle cx="80" cy="700" r="29" fill="#FFF8EA"/>' + M(180, 713, "providers.py") + R4(500, 40, 300, 90) + M(650, 98, "沒碰到線") + '<line x1="500" y1="140" x2="800" y2="140" stroke="#FFC93C" stroke-width="6"/>'
                     + R4(500, 720, 300, 100, "#FFF8EA") + '<line x1="520" y1="770" x2="780" y2="770" stroke="#1C1834" stroke-width="6"/>' + M(650, 783, "最下面的", "#1C1834") + M(950, 98, "故意劃掉") + R4(80, 720, 360, 105, "#A05AAB") + '<rect x="110" y="745" width="58" height="48" rx="15" fill="none" stroke="#FFF8EA" stroke-width="10"/><circle cx="1100" cy="560" r="30" fill="#4B7BEA"/>' + M(262, 786, "API key 加密") + M(1100, 575, "3") + '<line x1="860" y1="60" x2="1040" y2="110" stroke="#D9633A" stroke-width="12"/></svg>', os.path.join(TMP, "b.png"))
    assert len(got) == 4 and all("壓到線" in x for x in got) and "整理結論" in got[0] and "providers" in got[1] and "最下面的" in got[2] and "API" in got[3], got
    dark = f'<svg viewBox="0 0 1200 600">{M(300, 200, "深色字", "#1C1834")}{M(300, 400, "淺色字")}</svg>'
    assert ["深色字" in x and "顏色太像" in x for x in office.png(dark, os.path.join(TMP, "b.png"), "1C1834")] == [True] and "淺色字" in office.png(dark, os.path.join(TMP, "b.png"), "FFFFFF")[0]
    same = [open(os.path.join(TMP, "b.png"), "rb").read() for f in ("正黑體", "Microsoft JhengHei") if office.png(f'<svg viewBox="0 0 1200 600"><text x="100" y="200" font-size="80" style="font-family:{f}" font-family="{f}">AI 連線</text></svg>', os.path.join(TMP, "b.png")) == []]
    assert len(same) == 2 and same[0] == same[1]
    out = office.safe_svg('<svg><defs><marker id="a" markerWidth="12" markerHeight="6"/><marker id="b" markerUnits="userSpaceOnUse" markerWidth="20" markerHeight="20"/><marker id="c" markerWidth="x"/></defs></svg>')   # 箭頭不能乘上線的粗細
    assert 'markerWidth="40" markerHeight="20"' in out and 'viewBox="0 0 12 6"' in out and 'markerWidth="20" markerHeight="20"' in out and out.count("userSpaceOnUse") == 2, out

    for name, pts in (("steps", ["短標題：" + "說" * 45] * 6), ("cards", ["短標題八個字內：" + "說" * 45] * 5), ("numbers", ["1,234 萬元：" + "說" * 45] * 4), ("bars", [f"項目名稱{x}：{x}.5%" for x in range(1, 7)])):
        q = office.clean_deck({"title": "a", "pages": [{"title": "標題" * 10, "points": pts}]}); s = office.clean_design({"pages": [name]}, q)   # 照規定寫滿字數也要放得下
        assert s["pages"] == [name] and office.check(q, s, {}) == [], (name, s["pages"], office.check(q, s, {}))
        office.pptx(os.path.join(TMP, "v.pptx"), q, s, {}); package(os.path.join(TMP, "v.pptx"))

    q = office.clean_deck({"title": "a", "subtitle": "b", "pages": [{"title": "標題" * 10, "points": [("短標題：" if k else "短標題八個字內：") + "說" * (12, 45)[k]] * n} for n in range(2, 7) for k in (0, 1)]})
    seen, covers = set(), set()
    for look in range(12):   # 每一套封面、裝飾、卡片畫法都不能超出或讓文字重疊
        s = office.clean_design({"pages": ["cards"] * len(q["pages"]), "look": look, **({"six": ["1D3557", "457B9D", "A8DADC", "E9C46A", "F4A261", "2A9D8F"]} if look % 4 else {})}, q); kinds = office._kinds(s); seen.update(kinds)
        assert s["look"] == look and s["pages"] == ["cards"] * len(q["pages"]) and office.check(q, s, {}) == [], (look, office.check(q, s, {}))
        drawn = [office._slide({"title": "a", "text": "b"}, "cover", None, look=look)[0]] + [office._slide(p, "cards", None, (), i + 1, look, k)[0] for i, (p, k) in enumerate(zip(q["pages"], kinds))]
        covers.add(str([b["rect"] for b in drawn[0]]))
        for boxes in drawn:
            words = [b["rect"] for b in boxes if b["kind"] not in ("shape", "art")]
            assert all(min(b["rect"][:2]) >= 0 and min(b["rect"][2:]) > 0 and b["rect"][0] + b["rect"][2] <= office._W and b["rect"][1] + b["rect"][3] <= office._H for b in boxes), look
            for i, (x, y, w, h) in enumerate(words):
                assert all(x + w <= x2 or x2 + w2 <= x or y + h <= y2 or y2 + h2 <= y for x2, y2, w2, h2 in words[i + 1:]), ("重疊", look, words)
    assert seen == set(range(4)) and len(covers) == 4, (seen, len(covers))
    for n in range(2, 7):   # 同一張卡片裡，短標題不能比說明小；兩個重點是對照，兩邊要一樣大
        for t in ("標題", "短標題六個字", "短標題有九個字喔", "短標題寫到十六個字這麼長的時候也一樣"[:16]):
            p = office.clean_page({"title": "a", "points": [f"{t}：{'說' * 12}"] * n})
            for layout, kind in [("steps", 0)] + [("cards", k) for k in range(4)]:
                for seed in (1, 2):
                    boxes, over = office._slide(p, layout, None, (), seed, 0, kind)
                    hs, ds = [[b["size"] for b in boxes if b["kind"] == "text" and s in b["paras"][0][0] and "：" not in b["paras"][0][0]] for s in (t, "說說")]
                    assert not over and len(hs) == len(ds) == n and all(a >= b for a, b in zip(hs, ds)) and (n > 2 or len(hs) == len(ds) == 2 and len(set(hs)) == 1), (n, t, layout, kind, hs, ds)
    boxes = office._slide({"title": "標題" * 11, "points": []}, "image_full", (1600, 900))[0]
    y, h = next(b["rect"] for b in boxes if b["kind"] == "title")[1::2]
    assert min(b["rect"][1] for b in boxes if b.get("fill") == "card") >= y + h + 91440   # 圖不能碰到標題
    assert office.clean_design({}, q)["look"] == office.clean_design({"look": "x"}, q)["look"] and office.clean_design({}, q)["look"] in range(12)   # 舊紀錄沒有 look，也不會每次變

    # 圖表、表格、時間軸：格式對才畫，不對就換成看得懂的版型；寫滿字也要放得下
    assert pick("cards", "甲：81.6%", "乙：12.2%", "丙：6.2%") == "pie" and pick("pie", "甲：30%", "乙：40%") == "bars" and pick("pie", "甲：好", "乙：壞") == "cards" and pick("steps", "甲：3 件", "乙：5 件") == "bars"
    assert pick("cards", "名稱｜一", "甲｜1", "乙｜2") == "table" and pick("table", "名稱｜一", "甲｜1｜多", "乙｜2") == "cards" and pick("timeline", "9 月：開始", "10 月：完成") == "timeline" and pick("timeline", "九月", "十月") == "cards" and office.clean_page({"points": ["名稱｜一", "甲｜1", "乙｜2"], "image": "圖"})["image"] == ""
    for name, pts in (("pie", ["名字很長的一種項目：95.5%", "乙：4.5%", "丙：0%"]), ("table", ["｜".join(["欄位名稱"] * 5)] + ["｜".join(["內容寫得比較長一點的格子"] * 5)] * 9), ("table", ["甲｜乙"] * 3), ("timeline", ["2026 年 12 月：" + "說" * 60] * 6), ("timeline", ["9 月：開始", "10 月：完成"])):
        q = office.clean_deck({"title": "a", "pages": [{"title": "標題", "lead": "說" * 40, "points": pts}]}); s = office.clean_design({"pages": [name]}, q)
        boxes = office._slide(q["pages"][0], name, None, (), 1)[0]
        assert s["pages"] == [name] and office.check(q, s, {}) == [] and all(b["rect"][0] >= 0 and b["rect"][0] + b["rect"][2] <= office._W and b["rect"][1] + b["rect"][3] <= office._H for b in boxes), (name, pts[1], office.check(q, s, {}))
        office.pptx(os.path.join(TMP, "v.pptx"), q, s, {}); x = package(os.path.join(TMP, "v.pptx"))["ppt/slides/slide2.xml"]
        assert "說" * 40 in "".join(x.itertext()) and (name != "table" or len(list(x.iter(A + "tr"))) == len(pts) and sum(int(r.get("h")) for r in x.iter(A + "tr")) <= office._BOTTOM - office._TOP) and (name != "pie" or len(list(x.iter(A + "avLst"))) > 2), name
        office.docx(os.path.join(TMP, "v.docx"), q, s, {}); w = package(os.path.join(TMP, "v.docx"))["word/document.xml"]
        assert ("｜" not in "".join(w.itertext())) and len([e for e in w.iter() if e.tag.endswith("}tbl")]) == (name == "table"), name

    nasty = "<>&\"' \x0b測試"
    layouts = list(office.LAYOUTS)
    deck = office.clean_deck({"title": nasty, "subtitle": nasty, "pages": [
        {"title": nasty, "points": [nasty, "第二點 second"] + ["第三點"] * (name != "statement"), "text": "說明\n\n" + nasty,
         "image": nasty if name.startswith("image") else ""} for name in layouts]})
    deck["pages"][layouts.index("image_full")].update(points=["一句說明"], text="")   # 大圖版型只放得下很少字
    assert "\x0b" not in str(deck["title"])
    design = office.clean_design({"bg": "#FAFAF7", "accent": "F2C94C", "font": "明體", "pages": layouts, "icons": [["鎖", "人", ""]] * len(layouts)}, deck)
    images = {i: pic for i, name in enumerate(layouts) if name.startswith("image")}
    assert office.check(deck, design, images) == [], office.check(deck, design, images)
    assert office.check(deck, design, {}) == [f"第 {i + 1} 頁：缺少圖片" for i in images]

    out = os.path.join(TMP, "a.pptx")
    office.pptx(out, deck, design, images)
    xml = package(out)
    slides = [r for n, r in xml.items() if n.startswith("ppt/slides/slide")]
    assert len(slides) == len(layouts) + 1
    pictures = 0
    P = "{http://schemas.openxmlformats.org/presentationml/2006/main}"
    for root in slides:
        rects = []
        for sp in [e for e in root.iter() if e.tag in (P + "sp", P + "pic")]:
            x = next(sp.iter(A + "xfrm"))
            off, ext = x.find(A + "off"), x.find(A + "ext")
            r = (int(off.get("x")), int(off.get("y")), int(ext.get("cx")), int(ext.get("cy")))
            assert r[0] >= 0 and r[1] >= 0 and r[2] > 0 and r[3] > 0 and r[0] + r[2] <= 12192000 and r[1] + r[3] <= 6858000, r
            if not next(sp.iter(P + "cNvPr")).get("name").startswith("圖形"):   # 色塊本來就在文字下面；文字和圖片不能互相重疊
                rects.append(r)
        for i, (x, y, w, h) in enumerate(rects):
            for x2, y2, w2, h2 in rects[i + 1:]:
                assert x + w <= x2 or x2 + w2 <= x or y + h <= y2 or y2 + h2 <= y, ("重疊", rects)
        assert [p.get("type") for p in root.iter("{http://schemas.openxmlformats.org/presentationml/2006/main}ph")] == ["title"]
        pictures += sum(e.get("name").startswith("圖片") for e in root.iter(P + "cNvPr"))
    assert pictures == len(images)
    notes = ["".join(r.itertext()) for n, r in xml.items() if n.startswith("ppt/notesSlides/notesSlide")]
    assert len(notes) == len(layouts) - 1 and all("說明" in x for x in notes), notes   # 講稿在備忘稿；大圖那頁沒有 text

    out = os.path.join(TMP, "a.docx")
    office.docx(out, deck, design, images)
    xml = package(out)
    words = "".join(xml["word/document.xml"].itertext())
    assert "<>&\"' 測試" in words and len(list(xml["word/document.xml"].iter(A + "blip"))) == len(images)

    one = office.clean_deck({"title": "t", "pages": [{"title": "a", "points": ["x"], "image": "圖"}]})
    for box in ((0, 0, 50, 80), (0, 50, 50, 3), (99.6, 0, 1, 99), (33.3, 1.7, 41.9, 77.7)):   # AI 自己擺的版面裡有圖：位置有小數或負數，PowerPoint 就打不開
        d = office.clean_design({"pages": [[{"image": True, **dict(zip("xywh", box))}, {"x": 60, "y": 9, "w": 30, "h": 9, "text": "字"}, {"x": 10 ** 400, "y": 0, "w": 1, "h": 1, "text": "a"}]]}, one)
        assert len(d["pages"][0]) == 2 and d["pages"][0][1]["fill"] is None and office.clean_design(d, one) == d, d   # 清理兩次結果要一樣
        office.pptx(out, one, d, {0: next(iter(images.values()))})
        for e in package(out)["ppt/slides/slide2.xml"].iter():
            if e.tag in (A + "off", A + "ext") and (e.get("x") or e.get("cx")):
                assert all(v.lstrip("-").isdigit() for v in e.attrib.values()) and (e.tag == A + "off" or min(map(int, e.attrib.values())) >= 0), (box, e.attrib)

    long = office.clean_deck({"title": "長", "pages": [{"title": "很長" * 60, "text": "很長的內容。" * 300}]})
    for name in ("bullets", "two_column", "statement", "section"):
        got = office.check(long, office.clean_design({"pages": [name]}, long), {})
        assert got == ["第 1 頁：文字太多，最小字級也放不下"], (name, got)
    print("PASS")
finally:
    shutil.rmtree(TMP, ignore_errors=True)
# 修正意見讓重點變少：舊排版還指著已經不在的那一點，要說重排，不能當掉
import office as _o; assert _o.flaws({"title": "甲", "points": ["速度：快"]}, [{"title": True, "x": 5, "y": 6, "w": 90, "h": 12, "size": 34}, {"point": 2, "x": 5, "y": 50, "w": 90, "h": 30}]) == ["重點變少了，要重新排版"]
